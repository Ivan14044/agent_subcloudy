"""Daily summary report sent to admin via Telegram."""
from datetime import datetime
import db
from config import ADMIN_TELEGRAM_ID
from utils.telegram import send_message
from utils.logger import setup_logger

logger = setup_logger("summary")


def get_daily_stats():
    """Gather statistics for today."""
    conn = db.get_connection()
    try:
        today = datetime.now().strftime("%Y-%m-%d")

        # Articles collected today
        collected = conn.execute(
            "SELECT COUNT(*) as c FROM raw_articles WHERE date(collected_at) = ?",
            (today,),
        ).fetchone()["c"]

        # By status
        statuses = conn.execute(
            """SELECT status, COUNT(*) as c FROM raw_articles
               WHERE date(collected_at) = ? GROUP BY status""",
            (today,),
        ).fetchall()
        status_map = {r["status"]: r["c"] for r in statuses}

        # Published today
        published = conn.execute(
            "SELECT COUNT(*) as c FROM published_posts WHERE date(published_at) = ?",
            (today,),
        ).fetchone()["c"]

        # Published titles
        published_titles = conn.execute(
            """SELECT ra.title FROM published_posts pp
               JOIN raw_articles ra ON ra.id = pp.raw_article_id
               WHERE date(pp.published_at) = ?""",
            (today,),
        ).fetchall()

        # Top sources today
        sources = conn.execute(
            """SELECT source_name, COUNT(*) as c FROM raw_articles
               WHERE date(collected_at) = ? GROUP BY source_name
               ORDER BY c DESC LIMIT 5""",
            (today,),
        ).fetchall()

        # Total in DB
        total = conn.execute("SELECT COUNT(*) as c FROM raw_articles").fetchone()["c"]

        return {
            "date": today,
            "collected": collected,
            "filtered": status_map.get("filtered", 0),
            "rejected": status_map.get("rejected", 0),
            "rewritten": status_map.get("rewritten", 0),
            "published": published,
            "pending": status_map.get("pending_approval", 0),
            "failed": status_map.get("failed", 0),
            "published_titles": [r["title"][:60] for r in published_titles],
            "top_sources": [(r["source_name"], r["c"]) for r in sources],
            "total_in_db": total,
        }
    finally:
        conn.close()


def format_summary(stats):
    """Format stats into a Telegram message."""
    lines = [
        f"<b>📊 Дневная сводка — {stats['date']}</b>",
        "",
        f"📥 Собрано статей: <b>{stats['collected']}</b>",
        f"✅ Прошло фильтр: <b>{stats['filtered']}</b>",
        f"🚫 Отклонено: <b>{stats['rejected']}</b>",
        f"✍️ Переписано: <b>{stats['rewritten']}</b>",
        f"📤 Опубликовано: <b>{stats['published']}</b>",
    ]

    if stats["pending"]:
        lines.append(f"⏳ Ожидает одобрения: <b>{stats['pending']}</b>")
    if stats["failed"]:
        lines.append(f"❌ Ошибки: <b>{stats['failed']}</b>")

    if stats["published_titles"]:
        lines.append("")
        lines.append("<b>Опубликованные посты:</b>")
        for i, title in enumerate(stats["published_titles"], 1):
            lines.append(f"  {i}. {title}")

    if stats["top_sources"]:
        lines.append("")
        lines.append("<b>Топ источники:</b>")
        for name, count in stats["top_sources"]:
            lines.append(f"  • {name}: {count}")

    lines.append("")
    lines.append(f"📦 Всего в базе: {stats['total_in_db']} статей")

    return "\n".join(lines)


def send_daily_summary():
    """Send daily summary to admin."""
    stats = get_daily_stats()
    text = format_summary(stats)
    msg_id = send_message(ADMIN_TELEGRAM_ID, text)
    if msg_id:
        logger.info(f"Daily summary sent to admin (published: {stats['published']})")
    else:
        logger.error("Failed to send daily summary")
    return msg_id
