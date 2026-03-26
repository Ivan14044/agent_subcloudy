import re
import feedparser
import httpx
from datetime import datetime, timedelta, timezone
from newspaper import Article as NewsArticle

import db
from config import RSS_SOURCES
from utils.logger import setup_logger

logger = setup_logger("collector")

HEADERS = {
    "User-Agent": "SubCloudy-NewsBot/1.0 (https://subcloudy.com)"
}

# Minimum image size to be considered useful (skip tiny icons/trackers)
MIN_IMAGE_WIDTH = 400

# Video hosting patterns
VIDEO_PATTERNS = [
    r"youtube\.com/watch\?v=[\w-]+",
    r"youtu\.be/[\w-]+",
    r"youtube\.com/embed/[\w-]+",
    r"vimeo\.com/\d+",
]


def parse_date(entry):
    """Extract published date from feed entry."""
    for field in ("published_parsed", "updated_parsed"):
        parsed = getattr(entry, field, None) or entry.get(field)
        if parsed:
            try:
                from time import mktime
                return datetime.fromtimestamp(mktime(parsed))
            except Exception:
                pass
    return datetime.now()


def extract_media_from_feed(entry):
    """Extract the best media (image/video) from an RSS feed entry.
    Returns (media_url, media_type) or (None, 'none')."""

    # 1. Check media:content (common in RSS 2.0 / Media RSS)
    media_contents = entry.get("media_content", [])
    for mc in media_contents:
        url = mc.get("url", "")
        medium = mc.get("medium", "")
        mtype = mc.get("type", "")

        if medium == "video" or "video" in mtype:
            return url, "video"
        if medium == "image" or "image" in mtype:
            width = int(mc.get("width", 0) or 0)
            if width == 0 or width >= MIN_IMAGE_WIDTH:
                return url, "image"

    # 2. Check media:thumbnail
    media_thumb = entry.get("media_thumbnail", [])
    if media_thumb:
        url = media_thumb[0].get("url", "")
        width = int(media_thumb[0].get("width", 0) or 0)
        if url and (width == 0 or width >= MIN_IMAGE_WIDTH):
            return url, "image"

    # 3. Check enclosures
    enclosures = entry.get("enclosures", [])
    for enc in enclosures:
        url = enc.get("href", "") or enc.get("url", "")
        etype = enc.get("type", "")
        if "video" in etype:
            return url, "video"
        if "image" in etype:
            return url, "image"

    # 4. Check for og:image or image in summary/content HTML
    content = ""
    if hasattr(entry, "content") and entry.content:
        content = entry.content[0].get("value", "")
    elif entry.get("summary"):
        content = entry.summary

    # Look for video embeds
    for pattern in VIDEO_PATTERNS:
        match = re.search(pattern, content)
        if match:
            video_url = match.group(0)
            if not video_url.startswith("http"):
                video_url = "https://" + video_url
            return video_url, "video"

    # Look for large images in HTML
    img_matches = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', content)
    for img_url in img_matches:
        # Skip tracking pixels, icons, avatars
        if any(skip in img_url.lower() for skip in [
            "gravatar", "avatar", "icon", "logo", "pixel", "tracking",
            "1x1", "badge", "button", "banner-ad", "sponsor",
        ]):
            continue
        if img_url.startswith("http"):
            return img_url, "image"

    return None, "none"


def extract_media_from_article(article_obj):
    """Extract top image from a newspaper3k Article object.
    Returns (media_url, media_type) or (None, 'none')."""
    if article_obj.top_image:
        return article_obj.top_image, "image"

    # Check for video in article
    if article_obj.movies:
        return article_obj.movies[0], "video"

    return None, "none"


def fetch_full_text(url):
    """Try to extract full article text and media using newspaper3k.
    Returns (text, media_url, media_type)."""
    try:
        article = NewsArticle(url)
        article.download()
        article.parse()
        text = article.text[:5000] if article.text else ""
        media_url, media_type = extract_media_from_article(article)
        return text, media_url, media_type
    except Exception as e:
        logger.debug(f"Could not extract full text from {url}: {e}")
        return "", None, "none"


def collect_from_feed(source):
    """Collect articles from a single RSS feed."""
    name = source["name"]
    url = source["url"]
    collected = 0

    try:
        feed = feedparser.parse(url, agent=HEADERS["User-Agent"])

        if feed.bozo and not feed.entries:
            logger.warning(f"[{name}] Feed parsing error: {feed.bozo_exception}")
            return 0

        cutoff = datetime.now() - timedelta(hours=48)

        for entry in feed.entries[:20]:
            try:
                link = entry.get("link", "")
                title = entry.get("title", "").strip()

                if not link or not title:
                    continue

                pub_date = parse_date(entry)
                if pub_date < cutoff:
                    continue

                if db.title_exists_similar(title):
                    logger.debug(f"[{name}] Skipping similar title: {title[:50]}")
                    continue

                # Get summary from feed
                summary = ""
                if "summary" in entry:
                    summary = entry.summary[:1000]
                elif "description" in entry:
                    summary = entry.description[:1000]

                # Extract media from feed entry first
                feed_media_url, feed_media_type = extract_media_from_feed(entry)

                # Try to get full text + article media
                full_text, article_media_url, article_media_type = fetch_full_text(link)
                if not full_text:
                    full_text = summary

                # Skip very short articles
                if len(full_text) < 200:
                    continue

                # Pick best media: prefer feed media (usually higher quality og:image),
                # fallback to article-extracted media
                media_url = feed_media_url or article_media_url
                media_type = feed_media_type if feed_media_url else article_media_type

                # Validate media URL
                if media_url and not media_url.startswith("http"):
                    media_url = None
                    media_type = "none"

                inserted = db.insert_article(
                    source_url=link,
                    source_name=name,
                    title=title,
                    summary=summary,
                    full_text=full_text,
                    published_at=pub_date.isoformat(),
                    media_url=media_url,
                    media_type=media_type or "none",
                )

                if inserted:
                    collected += 1
                    if media_url:
                        logger.debug(
                            f"[{name}] +media ({media_type}): {title[:40]}"
                        )

            except Exception as e:
                logger.debug(f"[{name}] Error processing entry: {e}")
                continue

    except Exception as e:
        logger.error(f"[{name}] Failed to fetch feed: {e}")

    return collected


def collect_all():
    """Collect articles from all configured RSS sources."""
    total = 0
    for source in RSS_SOURCES:
        count = collect_from_feed(source)
        if count > 0:
            logger.info(f"[{source['name']}] Collected {count} new articles")
        total += count

    db.cleanup_old_articles(days=7)

    logger.info(f"Total collected: {total} new articles")
    return total
