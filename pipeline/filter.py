import re
from difflib import SequenceMatcher
from config import BOOST_KEYWORDS, PENALTY_KEYWORDS, MIN_RELEVANCE_SCORE
import db
from utils.logger import setup_logger
from utils.text import strip_tags

logger = setup_logger("filter")


def compute_relevance_score(title, text):
    """Compute a relevance score (0-1) based on keyword matching."""
    combined = f"{title} {text}".lower()
    combined = strip_tags(combined)

    score = 0.3  # Base score for any AI-related article

    # Boost for relevant keywords
    boost_hits = 0
    for kw in BOOST_KEYWORDS:
        count = combined.count(kw.lower())
        if count > 0:
            boost_hits += 1
            score += min(count * 0.05, 0.15)

    if boost_hits >= 3:
        score += 0.1
    if boost_hits >= 5:
        score += 0.1

    # Penalty for irrelevant content
    for kw in PENALTY_KEYWORDS:
        if kw.lower() in combined:
            score -= 0.15

    # Bonus for article length
    text_len = len(combined)
    if text_len > 2000:
        score += 0.05
    if text_len > 4000:
        score += 0.05

    return max(0.0, min(1.0, score))


def extract_topic_keywords(title):
    """Extract key entities/words from title for topic matching."""
    # Remove common filler words
    stopwords = {
        "the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "to",
        "for", "of", "with", "and", "or", "but", "not", "its", "it", "by",
        "from", "as", "how", "why", "what", "new", "says", "could", "will",
        "has", "have", "had", "can", "may", "just", "now", "more", "than",
        "that", "this", "into", "about", "after", "before", "over", "up",
        "out", "all", "get", "gets", "got", "being", "been", "your", "you",
    }
    words = re.findall(r"[a-zA-Z0-9]+", title.lower())
    return set(w for w in words if w not in stopwords and len(w) > 2)


def is_topic_duplicate(title, existing_titles):
    """Check if an article covers the same topic as any recently published/filtered article.
    Uses keyword overlap — if 60%+ of key words match, it's the same topic."""
    new_keywords = extract_topic_keywords(title)
    if not new_keywords:
        return False

    for existing_title in existing_titles:
        existing_keywords = extract_topic_keywords(existing_title)
        if not existing_keywords:
            continue

        # Jaccard similarity on keywords
        intersection = new_keywords & existing_keywords
        union = new_keywords | existing_keywords
        similarity = len(intersection) / len(union) if union else 0

        if similarity >= 0.5:
            logger.debug(
                f"Topic duplicate: '{title[:40]}' ~= '{existing_title[:40]}' "
                f"(similarity={similarity:.2f}, shared={intersection})"
            )
            return True

        # Also check title string similarity
        ratio = SequenceMatcher(None, title.lower(), existing_title.lower()).ratio()
        if ratio >= 0.6:
            return True

    return False


def get_recent_titles():
    """Get titles of recently filtered/published/rewritten articles (last 3 days)."""
    conn = db.get_connection()
    try:
        rows = conn.execute(
            """SELECT title FROM raw_articles
               WHERE status IN ('filtered', 'rewritten', 'published', 'pending_approval')
               AND collected_at > datetime('now', '-3 days')"""
        ).fetchall()
        return [r["title"] for r in rows]
    finally:
        conn.close()


def filter_and_score(limit=20):
    """Filter new articles, deduplicate by topic, assign relevance scores."""
    articles = db.get_new_articles(limit=150)
    filtered_count = 0
    rejected_count = 0
    dedup_count = 0

    # Get existing titles for topic dedup
    existing_titles = get_recent_titles()

    for article in articles:
        title = article["title"] or ""
        text = article["full_text"] or article["summary"] or ""

        # Basic validation
        if len(text) < 200:
            db.update_article_status(article["id"], "rejected", relevance_score=0.0)
            rejected_count += 1
            continue

        # Topic deduplication — same news from different sources
        if is_topic_duplicate(title, existing_titles):
            db.update_article_status(article["id"], "rejected", relevance_score=0.0)
            dedup_count += 1
            continue

        # Compute relevance
        score = compute_relevance_score(title, text)

        if score >= MIN_RELEVANCE_SCORE:
            db.update_article_status(article["id"], "filtered", relevance_score=score)
            existing_titles.append(title)  # Add to dedup list for this batch
            filtered_count += 1
            logger.debug(f"Filtered (score={score:.2f}): {title[:60]}")
        else:
            db.update_article_status(article["id"], "rejected", relevance_score=score)
            rejected_count += 1

    logger.info(
        f"Filtering done: {filtered_count} passed, {rejected_count} rejected, "
        f"{dedup_count} topic duplicates removed"
    )

    return db.get_filtered_articles(limit=limit)
