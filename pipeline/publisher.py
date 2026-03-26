from datetime import datetime, timedelta
import db
from config import TELEGRAM_CHANNEL_ID, DAILY_POST_LIMIT, MIN_POST_INTERVAL_HOURS
from utils.telegram import send_message, send_photo, send_photo_url, send_video
from pipeline.image_gen import generate_image_for_article
from utils.logger import setup_logger

logger = setup_logger("publisher")


def can_publish():
    """Check if we can publish right now (limits & intervals)."""
    today_count = db.get_today_publish_count()
    if today_count >= DAILY_POST_LIMIT:
        logger.info(f"Daily limit reached ({today_count}/{DAILY_POST_LIMIT})")
        return False

    last_time = db.get_last_publish_time()
    if last_time:
        min_interval = timedelta(hours=MIN_POST_INTERVAL_HOURS)
        if datetime.now() - last_time < min_interval:
            next_allowed = last_time + min_interval
            logger.info(f"Too soon. Next post allowed at {next_allowed.strftime('%H:%M')}")
            return False

    return True


def validate_media_url(url):
    """Quick HEAD check to see if media URL is accessible and reasonable size."""
    if not url or not url.startswith("http"):
        return False
    try:
        import httpx
        with httpx.Client(timeout=8, follow_redirects=True) as client:
            resp = client.head(url)
            if resp.status_code != 200:
                return False
            content_type = resp.headers.get("content-type", "")
            # Must be image or video
            if not any(t in content_type for t in ["image/", "video/"]):
                return False
            # Skip tiny images (< 10KB — probably icons/trackers)
            content_length = int(resp.headers.get("content-length", 0) or 0)
            if "image/" in content_type and 0 < content_length < 10_000:
                logger.debug(f"Skipping tiny image ({content_length}B): {url[:60]}")
                return False
            return True
    except Exception as e:
        logger.debug(f"Media URL validation failed: {e}")
        return False


def truncate_caption(text, limit=1024):
    """Smartly truncate text to fit Telegram caption limit."""
    if len(text) <= limit:
        return text
    truncated = text[:limit - 3]
    # Try to break at a double newline
    last_break = truncated.rfind("\n\n")
    if last_break > limit // 2:
        return truncated[:last_break]
    # Try to break at a sentence
    last_period = truncated.rfind(". ")
    if last_period > limit // 2:
        return truncated[:last_period + 1]
    return truncated + "..."


def send_with_media(chat_id, article, rewritten_text):
    """Send article to Telegram with the best available media.

    Priority:
    1. Source video (YouTube, etc.) → send as video
    2. Source image (og:image, media:content) → send as photo by URL
    3. Generated image (Poyo.ai) → send as photo file
    4. Text-only fallback

    Returns message_id or None.
    """
    media_url = article.get("media_url")
    media_type = article.get("media_type", "none")
    caption = truncate_caption(rewritten_text)

    # ── Step 1: Try source video ──
    if media_type == "video" and media_url:
        logger.info(f"Using source video: {media_url[:60]}")
        # YouTube links can't be sent as video files, send as text with preview
        if "youtube" in media_url or "youtu.be" in media_url:
            text_with_video = f"{rewritten_text}\n\n🎬 <a href=\"{media_url}\">Смотреть видео</a>"
            msg_id = send_message(chat_id, text_with_video, disable_web_page_preview=False)
            if msg_id:
                return msg_id
        else:
            msg_id = send_video(chat_id, media_url, caption)
            if msg_id:
                return msg_id
            logger.warning("Source video failed, trying image fallback...")

    # ── Step 2: Try source image ──
    if media_url and media_type == "image":
        if validate_media_url(media_url):
            logger.info(f"Using source image: {media_url[:60]}")
            msg_id = send_photo_url(chat_id, media_url, caption)
            if msg_id:
                return msg_id
            logger.warning("Source image URL failed, generating...")
        else:
            logger.debug(f"Source image invalid/tiny, generating instead")

    # ── Step 3: Generate image via Poyo.ai ──
    logger.info(f"Generating image for article #{article['id']}...")
    image_path = generate_image_for_article(
        article["title"], rewritten_text, article["id"]
    )
    if image_path:
        msg_id = send_photo(chat_id, image_path, caption)
        if msg_id:
            return msg_id
        logger.warning("Generated image send failed, text-only fallback")

    # ── Step 4: Text only ──
    logger.warning("All media failed, sending text-only")
    return send_message(chat_id, rewritten_text)


def publish_next(dry_run=False):
    """Publish the next rewritten article to Telegram with smart media."""
    if not can_publish() and not dry_run:
        return False

    articles = db.get_rewritten_articles(limit=1)
    if not articles:
        logger.info("No rewritten articles to publish")
        return False

    article = articles[0]
    rewritten_text = article["summary"]

    if not rewritten_text:
        logger.warning(f"Empty rewritten text for article {article['id']}")
        db.update_article_status(article["id"], "failed")
        return False

    if dry_run:
        logger.info("=" * 60)
        logger.info("DRY RUN -- Would publish:")
        logger.info(f"Title: {article['title']}")
        logger.info(f"Source: {article['source_name']}")
        media_url = article.get("media_url")
        media_type = article.get("media_type", "none")
        if media_url:
            logger.info(f"Media: [{media_type}] {media_url[:80]}")
        else:
            logger.info("Media: [none] → will generate via Poyo.ai")
        logger.info("-" * 60)
        import sys
        sys.stdout.buffer.write(rewritten_text.encode("utf-8", errors="replace"))
        sys.stdout.buffer.write(b"\n")
        logger.info("=" * 60)
        db.update_article_status(article["id"], "filtered", article["relevance_score"])
        return True

    # Publish with smart media selection
    message_id = send_with_media(TELEGRAM_CHANNEL_ID, article, rewritten_text)

    if message_id:
        media_type = article.get("media_type", "none")
        media_url = article.get("media_url")
        source = "source" if media_url and media_type != "none" else "generated"
        db.record_publication(article["id"], message_id, rewritten_text)
        logger.info(
            f"Published article #{article['id']} ({source} media) "
            f"to {TELEGRAM_CHANNEL_ID}"
        )
        return True
    else:
        db.update_article_status(article["id"], "failed")
        logger.error(f"Failed to publish article #{article['id']}")
        return False


def publish_batch(dry_run=False):
    """Try to publish multiple articles respecting limits."""
    published = 0
    max_per_batch = 2

    for _ in range(max_per_batch):
        if publish_next(dry_run=dry_run):
            published += 1
        else:
            break

    return published
