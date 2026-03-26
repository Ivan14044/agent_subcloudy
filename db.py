import sqlite3
import os
from datetime import datetime, timedelta
from config import DB_PATH, DATA_DIR


def get_connection():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS raw_articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_url TEXT UNIQUE NOT NULL,
            source_name TEXT,
            title TEXT NOT NULL,
            summary TEXT,
            full_text TEXT,
            published_at DATETIME,
            collected_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            relevance_score REAL DEFAULT 0.0,
            status TEXT DEFAULT 'new',
            media_url TEXT,
            media_type TEXT DEFAULT 'none'
        );

        CREATE TABLE IF NOT EXISTS published_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            raw_article_id INTEGER,
            telegram_message_id INTEGER,
            rewritten_text TEXT,
            published_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (raw_article_id) REFERENCES raw_articles(id)
        );

        CREATE INDEX IF NOT EXISTS idx_articles_status ON raw_articles(status);
        CREATE INDEX IF NOT EXISTS idx_articles_collected ON raw_articles(collected_at);
        CREATE INDEX IF NOT EXISTS idx_published_date ON published_posts(published_at);
    """)
    conn.commit()

    # Migrate: add media columns if missing
    cols = [r[1] for r in conn.execute("PRAGMA table_info(raw_articles)").fetchall()]
    if "media_url" not in cols:
        conn.execute("ALTER TABLE raw_articles ADD COLUMN media_url TEXT")
        conn.execute("ALTER TABLE raw_articles ADD COLUMN media_type TEXT DEFAULT 'none'")
        conn.commit()

    conn.close()


def insert_article(source_url, source_name, title, summary, full_text, published_at,
                    media_url=None, media_type="none"):
    conn = get_connection()
    try:
        conn.execute(
            """INSERT OR IGNORE INTO raw_articles
               (source_url, source_name, title, summary, full_text, published_at,
                media_url, media_type)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (source_url, source_name, title, summary, full_text, published_at,
             media_url, media_type),
        )
        conn.commit()
        return conn.execute("SELECT changes()").fetchone()[0] > 0
    finally:
        conn.close()


def get_articles_by_status(status, limit=50):
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM raw_articles WHERE status = ? ORDER BY relevance_score DESC LIMIT ?",
            (status, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_new_articles(limit=50):
    return get_articles_by_status("new", limit)


def get_filtered_articles(limit=10):
    return get_articles_by_status("filtered", limit)


def get_rewritten_articles(limit=5):
    return get_articles_by_status("rewritten", limit)


def update_article_status(article_id, status, relevance_score=None):
    conn = get_connection()
    try:
        if relevance_score is not None:
            conn.execute(
                "UPDATE raw_articles SET status = ?, relevance_score = ? WHERE id = ?",
                (status, relevance_score, article_id),
            )
        else:
            conn.execute(
                "UPDATE raw_articles SET status = ? WHERE id = ?",
                (status, article_id),
            )
        conn.commit()
    finally:
        conn.close()


def save_rewritten_text(article_id, rewritten_text):
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE raw_articles SET status = 'rewritten' WHERE id = ?",
            (article_id,),
        )
        # Store rewritten text temporarily in summary field until published
        conn.execute(
            "UPDATE raw_articles SET summary = ? WHERE id = ?",
            (rewritten_text, article_id),
        )
        conn.commit()
    finally:
        conn.close()


def record_publication(article_id, telegram_message_id, rewritten_text):
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO published_posts (raw_article_id, telegram_message_id, rewritten_text)
               VALUES (?, ?, ?)""",
            (article_id, telegram_message_id, rewritten_text),
        )
        conn.execute(
            "UPDATE raw_articles SET status = 'published' WHERE id = ?",
            (article_id,),
        )
        conn.commit()
    finally:
        conn.close()


def get_today_publish_count():
    conn = get_connection()
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        row = conn.execute(
            "SELECT COUNT(*) as cnt FROM published_posts WHERE date(published_at) = ?",
            (today,),
        ).fetchone()
        return row["cnt"]
    finally:
        conn.close()


def get_last_publish_time():
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT published_at FROM published_posts ORDER BY published_at DESC LIMIT 1"
        ).fetchone()
        if row and row["published_at"]:
            return datetime.fromisoformat(row["published_at"])
        return None
    finally:
        conn.close()


def title_exists_similar(title, threshold=0.8):
    """Check if a similar title already exists using simple comparison."""
    from difflib import SequenceMatcher

    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT title FROM raw_articles WHERE collected_at > datetime('now', '-7 days')"
        ).fetchall()
        for row in rows:
            ratio = SequenceMatcher(None, title.lower(), row["title"].lower()).ratio()
            if ratio >= threshold:
                return True
        return False
    finally:
        conn.close()


def cleanup_old_articles(days=7):
    conn = get_connection()
    try:
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        conn.execute(
            "DELETE FROM raw_articles WHERE collected_at < ? AND status != 'published'",
            (cutoff,),
        )
        conn.commit()
    finally:
        conn.close()


# ─── API Query Functions ────────────────────────────────────────────

def get_published_articles_paginated(page=1, per_page=20, since=None, source=None):
    """Get published articles with pagination and optional filters.
    Returns (articles, total_count)."""
    conn = get_connection()
    try:
        conditions = ["ra.status = 'published'"]
        params = []

        if since:
            conditions.append("pp.published_at > ?")
            params.append(since)
        if source:
            conditions.append("ra.source_name LIKE ?")
            params.append(f"%{source}%")

        where = " AND ".join(conditions)

        # Count total
        total = conn.execute(
            f"""SELECT COUNT(*) as c FROM published_posts pp
                JOIN raw_articles ra ON ra.id = pp.raw_article_id
                WHERE {where}""",
            params,
        ).fetchone()["c"]

        # Fetch page
        offset = (page - 1) * per_page
        rows = conn.execute(
            f"""SELECT
                    pp.id,
                    ra.title,
                    pp.rewritten_text as text,
                    ra.source_name,
                    ra.source_url,
                    ra.media_url,
                    ra.media_type,
                    pp.published_at,
                    pp.telegram_message_id
                FROM published_posts pp
                JOIN raw_articles ra ON ra.id = pp.raw_article_id
                WHERE {where}
                ORDER BY pp.published_at DESC
                LIMIT ? OFFSET ?""",
            params + [per_page, offset],
        ).fetchall()

        return [dict(r) for r in rows], total
    finally:
        conn.close()


def get_published_article_by_id(article_id):
    """Get a single published article by published_posts.id."""
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT
                    pp.id,
                    ra.title,
                    pp.rewritten_text as text,
                    ra.source_name,
                    ra.source_url,
                    ra.media_url,
                    ra.media_type,
                    pp.published_at,
                    pp.telegram_message_id
                FROM published_posts pp
                JOIN raw_articles ra ON ra.id = pp.raw_article_id
                WHERE pp.id = ?""",
            (article_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_publish_stats():
    """Get publishing statistics."""
    conn = get_connection()
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        week_ago = (datetime.now() - timedelta(days=7)).isoformat()
        month_ago = (datetime.now() - timedelta(days=30)).isoformat()

        today_count = conn.execute(
            "SELECT COUNT(*) as c FROM published_posts WHERE date(published_at) = ?",
            (today,),
        ).fetchone()["c"]

        week_count = conn.execute(
            "SELECT COUNT(*) as c FROM published_posts WHERE published_at > ?",
            (week_ago,),
        ).fetchone()["c"]

        month_count = conn.execute(
            "SELECT COUNT(*) as c FROM published_posts WHERE published_at > ?",
            (month_ago,),
        ).fetchone()["c"]

        total = conn.execute(
            "SELECT COUNT(*) as c FROM published_posts"
        ).fetchone()["c"]

        # Top sources
        sources = conn.execute(
            """SELECT ra.source_name as name, COUNT(*) as count
               FROM published_posts pp
               JOIN raw_articles ra ON ra.id = pp.raw_article_id
               GROUP BY ra.source_name
               ORDER BY count DESC LIMIT 10"""
        ).fetchall()

        return {
            "today": today_count,
            "this_week": week_count,
            "this_month": month_count,
            "total": total,
            "top_sources": [{"name": r["name"], "count": r["count"]} for r in sources],
        }
    finally:
        conn.close()


def get_last_published_time():
    """Get the timestamp of the most recent publication."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT published_at FROM published_posts ORDER BY published_at DESC LIMIT 1"
        ).fetchone()
        return row["published_at"] if row else None
    finally:
        conn.close()
