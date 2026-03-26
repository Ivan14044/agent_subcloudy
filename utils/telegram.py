import httpx
import time
from config import TELEGRAM_BOT_TOKEN
from utils.logger import setup_logger

logger = setup_logger("telegram")

BASE_URL = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"


def send_message(chat_id, text, parse_mode="HTML", disable_web_page_preview=False):
    """Send a message to a Telegram chat/channel. Returns message_id or None."""
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": disable_web_page_preview,
    }

    for attempt in range(3):
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.post(f"{BASE_URL}/sendMessage", json=payload)
                data = resp.json()

                if data.get("ok"):
                    msg_id = data["result"]["message_id"]
                    logger.info(f"Message sent to {chat_id}, message_id={msg_id}")
                    return msg_id

                # Rate limited
                if resp.status_code == 429:
                    retry_after = data.get("parameters", {}).get("retry_after", 30)
                    logger.warning(f"Rate limited. Retry after {retry_after}s")
                    time.sleep(retry_after)
                    continue

                logger.error(f"Telegram API error: {data.get('description', 'Unknown')}")
                return None

        except httpx.TimeoutException:
            logger.warning(f"Timeout sending message (attempt {attempt + 1}/3)")
            time.sleep(2 ** attempt)
        except Exception as e:
            logger.error(f"Error sending message: {e}")
            return None

    return None


def send_photo_url(chat_id, photo_url, caption, parse_mode="HTML"):
    """Send a photo by URL to a Telegram chat/channel. Returns message_id or None."""
    payload = {
        "chat_id": chat_id,
        "photo": photo_url,
        "caption": caption,
        "parse_mode": parse_mode,
    }
    for attempt in range(3):
        try:
            with httpx.Client(timeout=20) as client:
                resp = client.post(f"{BASE_URL}/sendPhoto", json=payload)
                data = resp.json()
                if data.get("ok"):
                    msg_id = data["result"]["message_id"]
                    logger.info(f"Photo (URL) sent to {chat_id}, message_id={msg_id}")
                    return msg_id
                if resp.status_code == 429:
                    retry_after = data.get("parameters", {}).get("retry_after", 30)
                    time.sleep(retry_after)
                    continue
                logger.error(f"Telegram API error (photo URL): {data.get('description')}")
                return None
        except httpx.TimeoutException:
            time.sleep(2 ** attempt)
        except Exception as e:
            logger.error(f"Error sending photo URL: {e}")
            return None
    return None


def send_video(chat_id, video_url, caption, parse_mode="HTML"):
    """Send a video by URL to a Telegram chat/channel. Returns message_id or None."""
    payload = {
        "chat_id": chat_id,
        "video": video_url,
        "caption": caption,
        "parse_mode": parse_mode,
    }
    for attempt in range(3):
        try:
            with httpx.Client(timeout=30) as client:
                resp = client.post(f"{BASE_URL}/sendVideo", json=payload)
                data = resp.json()
                if data.get("ok"):
                    msg_id = data["result"]["message_id"]
                    logger.info(f"Video sent to {chat_id}, message_id={msg_id}")
                    return msg_id
                if resp.status_code == 429:
                    retry_after = data.get("parameters", {}).get("retry_after", 30)
                    time.sleep(retry_after)
                    continue
                logger.error(f"Telegram API error (video): {data.get('description')}")
                return None
        except httpx.TimeoutException:
            time.sleep(2 ** attempt)
        except Exception as e:
            logger.error(f"Error sending video: {e}")
            return None
    return None


def send_photo(chat_id, photo_path, caption, parse_mode="HTML"):
    """Send a photo with caption to a Telegram chat/channel. Returns message_id or None."""
    for attempt in range(3):
        try:
            with httpx.Client(timeout=30) as client:
                with open(photo_path, "rb") as f:
                    resp = client.post(
                        f"{BASE_URL}/sendPhoto",
                        data={
                            "chat_id": chat_id,
                            "caption": caption,
                            "parse_mode": parse_mode,
                        },
                        files={"photo": ("image.jpg", f, "image/jpeg")},
                    )
                data = resp.json()

                if data.get("ok"):
                    msg_id = data["result"]["message_id"]
                    logger.info(f"Photo sent to {chat_id}, message_id={msg_id}")
                    return msg_id

                if resp.status_code == 429:
                    retry_after = data.get("parameters", {}).get("retry_after", 30)
                    logger.warning(f"Rate limited. Retry after {retry_after}s")
                    time.sleep(retry_after)
                    continue

                logger.error(f"Telegram API error (photo): {data.get('description', 'Unknown')}")
                return None

        except httpx.TimeoutException:
            logger.warning(f"Timeout sending photo (attempt {attempt + 1}/3)")
            time.sleep(2 ** attempt)
        except Exception as e:
            logger.error(f"Error sending photo: {e}")
            return None

    return None
