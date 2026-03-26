import httpx
import time
import os
from config import DATA_DIR, POYO_API_KEY
from utils.logger import setup_logger

logger = setup_logger("image_gen")
POYO_SUBMIT_URL = "https://api.poyo.ai/api/generate/submit"
POYO_STATUS_URL = "https://api.poyo.ai/api/generate/status/{task_id}"

HEADERS = {
    "Authorization": f"Bearer {POYO_API_KEY}",
    "Content-Type": "application/json",
}


def generate_image_prompt(article_title, rewritten_text):
    """Create an image generation prompt from article content."""
    # Strip HTML tags for cleaner prompt
    import re
    clean_text = re.sub(r"<[^>]+>", "", rewritten_text)
    # Take first 200 chars of the article for context
    context = clean_text[:200]

    prompt = (
        f"Photorealistic editorial photograph for a tech news article: {article_title}. "
        f"Context: {context}. "
        "Style: hyperrealistic, photojournalism, shot on Canon EOS R5, "
        "natural studio lighting, shallow depth of field, 8K ultra detailed, "
        "real-world setting, corporate tech environment, no text, no watermarks, "
        "no cartoons, no illustrations, no anime, no 3D renders."
    )
    # Max 1000 chars for API
    return prompt[:1000]


def submit_image_task(prompt):
    """Submit image generation task to Poyo API. Returns task_id or None."""
    payload = {
        "model": "nano-banana-2-new",
        "input": {
            "prompt": prompt,
            "size": "16:9",
            "resolution": "1K",
        },
    }

    try:
        with httpx.Client(timeout=15) as client:
            resp = client.post(POYO_SUBMIT_URL, json=payload, headers=HEADERS)
            data = resp.json()

            if data.get("code") == 200:
                task_id = data["data"]["task_id"]
                logger.info(f"Image task submitted: {task_id}")
                return task_id
            else:
                error = data.get("error", {}).get("message", str(data))
                logger.error(f"Poyo API submit error: {error}")
                return None
    except Exception as e:
        logger.error(f"Poyo API request failed: {e}")
        return None


def poll_task_status(task_id, max_wait=90, interval=4):
    """Poll for task completion. Returns image URL or None."""
    url = POYO_STATUS_URL.format(task_id=task_id)
    elapsed = 0

    while elapsed < max_wait:
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.get(url, headers=HEADERS)
                data = resp.json()

                if data.get("code") != 200:
                    logger.error(f"Poyo status error: {data}")
                    return None

                status = data["data"].get("status", "")
                progress = data["data"].get("progress", 0)

                if status == "finished":
                    files = data["data"].get("files", [])
                    if files:
                        image_url = files[0]["file_url"]
                        logger.info(f"Image generated: {image_url}")
                        return image_url
                    logger.warning("Task finished but no files returned")
                    return None

                if status == "failed":
                    error = data["data"].get("error_message", "Unknown")
                    logger.error(f"Image generation failed: {error}")
                    return None

                logger.debug(f"Image task {task_id}: {status} ({progress}%)")

        except Exception as e:
            logger.warning(f"Poll error: {e}")

        time.sleep(interval)
        elapsed += interval

    logger.warning(f"Image generation timed out after {max_wait}s")
    return None


def download_image(image_url, filename):
    """Download image to data directory. Returns local path or None."""
    images_dir = os.path.join(DATA_DIR, "images")
    os.makedirs(images_dir, exist_ok=True)
    local_path = os.path.join(images_dir, filename)

    try:
        with httpx.Client(timeout=30) as client:
            resp = client.get(image_url)
            resp.raise_for_status()
            with open(local_path, "wb") as f:
                f.write(resp.content)
            logger.info(f"Image downloaded: {local_path}")
            return local_path
    except Exception as e:
        logger.error(f"Image download failed: {e}")
        return None


def generate_image_for_article(article_title, rewritten_text, article_id):
    """Full pipeline: generate prompt -> submit -> poll -> download. Returns local path or None."""
    if not POYO_API_KEY:
        logger.warning("POYO_API_KEY not set, skipping image generation")
        return None

    prompt = generate_image_prompt(article_title, rewritten_text)
    logger.info(f"Generating image for: {article_title[:50]}...")

    task_id = submit_image_task(prompt)
    if not task_id:
        return None

    image_url = poll_task_status(task_id)
    if not image_url:
        return None

    filename = f"article_{article_id}.jpg"
    return download_image(image_url, filename)
