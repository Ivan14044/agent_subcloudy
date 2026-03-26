"""
Preview mode: sends posts to admin for approval before publishing.
Admin receives the post with Approve/Reject buttons.
"""
import json
import httpx
import time
import os
import db
from config import (
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHANNEL_ID,
    ADMIN_TELEGRAM_ID,
)
from pipeline.image_gen import generate_image_for_article
from utils.telegram import send_message, send_photo
from utils.logger import setup_logger

logger = setup_logger("preview")

BASE_URL = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"


def send_preview_to_admin(article, rewritten_text, image_path=None):
    """Send a preview post to admin with Approve/Reject buttons."""
    # Prepare inline keyboard
    callback_data_approve = json.dumps({"a": "ok", "id": article["id"]})
    callback_data_reject = json.dumps({"a": "no", "id": article["id"]})

    keyboard = {
        "inline_keyboard": [
            [
                {"text": "Опубликовать", "callback_data": callback_data_approve},
                {"text": "Отклонить", "callback_data": callback_data_reject},
            ]
        ]
    }

    header = f"📋 <b>Превью поста</b>\nИсточник: {article['source_name']}\nScore: {article.get('relevance_score', 0):.2f}\n\n"

    if image_path:
        caption = header + rewritten_text
        if len(caption) > 1024:
            caption = caption[:1020] + "..."
        try:
            with httpx.Client(timeout=30) as client:
                with open(image_path, "rb") as f:
                    resp = client.post(
                        f"{BASE_URL}/sendPhoto",
                        data={
                            "chat_id": ADMIN_TELEGRAM_ID,
                            "caption": caption,
                            "parse_mode": "HTML",
                            "reply_markup": json.dumps(keyboard),
                        },
                        files={"photo": ("image.jpg", f, "image/jpeg")},
                    )
                data = resp.json()
                if data.get("ok"):
                    logger.info(f"Preview with image sent to admin for article #{article['id']}")
                    return data["result"]["message_id"]
                else:
                    logger.error(f"Failed to send preview photo: {data.get('description')}")
        except Exception as e:
            logger.error(f"Error sending preview photo: {e}")
    else:
        text = header + rewritten_text
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.post(
                    f"{BASE_URL}/sendMessage",
                    json={
                        "chat_id": ADMIN_TELEGRAM_ID,
                        "text": text,
                        "parse_mode": "HTML",
                        "reply_markup": keyboard,
                    },
                )
                data = resp.json()
                if data.get("ok"):
                    logger.info(f"Preview sent to admin for article #{article['id']}")
                    return data["result"]["message_id"]
                else:
                    logger.error(f"Failed to send preview: {data.get('description')}")
        except Exception as e:
            logger.error(f"Error sending preview: {e}")

    return None


def publish_approved(article_id, rewritten_text, image_path=None):
    """Publish an approved article to the channel."""
    if image_path and os.path.exists(image_path):
        caption = rewritten_text
        if len(caption) > 1024:
            caption = caption[:1020]
            nl = caption.rfind("\n\n")
            if nl > 400:
                caption = caption[:nl]
            else:
                caption = caption[:1020] + "..."
        message_id = send_photo(TELEGRAM_CHANNEL_ID, image_path, caption)
    else:
        message_id = send_message(TELEGRAM_CHANNEL_ID, rewritten_text)

    if message_id:
        db.record_publication(article_id, message_id, rewritten_text)
        logger.info(f"Approved article #{article_id} published to {TELEGRAM_CHANNEL_ID}")
        return True
    return False


def prepare_and_preview(articles):
    """Rewrite articles, generate images, and send previews to admin."""
    from pipeline.rewriter import rewrite_article

    previewed = 0
    for article in articles:
        # Rewrite
        text = rewrite_article(article)
        if not text:
            db.update_article_status(article["id"], "failed")
            continue

        db.save_rewritten_text(article["id"], text)

        # Generate image
        image_path = generate_image_for_article(article["title"], text, article["id"])

        # Store image path in db for later publishing
        conn = db.get_connection()
        try:
            conn.execute(
                "UPDATE raw_articles SET source_name = source_name || ? WHERE id = ?",
                (f"|IMG:{image_path}" if image_path else "", article["id"]),
            )
            conn.commit()
        finally:
            conn.close()

        # Send preview to admin
        msg_id = send_preview_to_admin(article, text, image_path)
        if msg_id:
            db.update_article_status(article["id"], "pending_approval")
            previewed += 1

    logger.info(f"Sent {previewed} previews to admin")
    return previewed


def poll_for_approvals(timeout=300):
    """Poll Telegram for callback queries (button presses) from admin."""
    last_update_id = 0
    start = time.time()

    logger.info(f"Waiting for admin approvals (timeout: {timeout}s)...")

    while time.time() - start < timeout:
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.get(
                    f"{BASE_URL}/getUpdates",
                    params={
                        "offset": last_update_id + 1,
                        "timeout": 10,
                        "allowed_updates": '["callback_query"]',
                    },
                )
                data = resp.json()

                if not data.get("ok"):
                    time.sleep(2)
                    continue

                for update in data.get("result", []):
                    last_update_id = update["update_id"]
                    callback = update.get("callback_query")

                    if not callback:
                        continue

                    user_id = callback["from"]["id"]
                    if user_id != ADMIN_TELEGRAM_ID:
                        continue

                    try:
                        cb_data = json.loads(callback["data"])
                    except (json.JSONDecodeError, KeyError):
                        continue

                    action = cb_data.get("a")
                    article_id = cb_data.get("id")

                    # Answer callback to remove loading indicator
                    client.post(
                        f"{BASE_URL}/answerCallbackQuery",
                        json={"callback_query_id": callback["id"]},
                    )

                    if action == "ok":
                        handle_approve(article_id, callback.get("message", {}).get("message_id"))
                    elif action == "no":
                        handle_reject(article_id, callback.get("message", {}).get("message_id"))

        except Exception as e:
            logger.error(f"Poll error: {e}")
            time.sleep(2)

    logger.info("Approval polling finished")


def handle_approve(article_id, preview_message_id=None):
    """Handle admin approval."""
    conn = db.get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM raw_articles WHERE id = ?", (article_id,)
        ).fetchone()
        if not row:
            logger.warning(f"Article #{article_id} not found")
            return

        article = dict(row)
        rewritten_text = article["summary"]

        # Extract image path from source_name if stored
        image_path = None
        if "|IMG:" in article["source_name"]:
            parts = article["source_name"].split("|IMG:")
            image_path = parts[-1]
            if not os.path.exists(image_path):
                image_path = None
    finally:
        conn.close()

    success = publish_approved(article_id, rewritten_text, image_path)

    # Update preview message
    if preview_message_id:
        status = "Опубликовано" if success else "Ошибка публикации"
        try:
            with httpx.Client(timeout=10) as client:
                client.post(
                    f"{BASE_URL}/editMessageReplyMarkup",
                    json={
                        "chat_id": ADMIN_TELEGRAM_ID,
                        "message_id": preview_message_id,
                        "reply_markup": {"inline_keyboard": [[
                            {"text": f"✅ {status}", "callback_data": "done"}
                        ]]},
                    },
                )
        except Exception:
            pass

    logger.info(f"Article #{article_id} approved and {'published' if success else 'failed'}")


def handle_reject(article_id, preview_message_id=None):
    """Handle admin rejection."""
    db.update_article_status(article_id, "rejected")

    if preview_message_id:
        try:
            with httpx.Client(timeout=10) as client:
                client.post(
                    f"{BASE_URL}/editMessageReplyMarkup",
                    json={
                        "chat_id": ADMIN_TELEGRAM_ID,
                        "message_id": preview_message_id,
                        "reply_markup": {"inline_keyboard": [[
                            {"text": "❌ Отклонено", "callback_data": "done"}
                        ]]},
                    },
                )
        except Exception:
            pass

    logger.info(f"Article #{article_id} rejected by admin")
