import os
import anthropic
import db
from config import ANTHROPIC_API_KEY, CLAUDE_MODEL, SERVICE_PROMOTIONS, DEFAULT_CTA
from utils.logger import setup_logger
from utils.text import has_cyrillic, strip_tags

logger = setup_logger("rewriter")

PROMPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prompts")


def load_prompt(filename):
    path = os.path.join(PROMPTS_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def get_cta_for_article(title, text):
    """Pick relevant CTA only if article is about a SubCloudy service. Returns CTA or None."""
    combined = f"{title} {text}".lower()
    for keyword, cta in SERVICE_PROMOTIONS.items():
        if keyword in combined:
            return cta
    # No matching service — no CTA (don't force irrelevant promotion)
    return None


def rewrite_article(article):
    """Rewrite a single article using Claude API. Returns rewritten text or None."""
    title = article["title"]
    source_name = article["source_name"]
    content = article["full_text"] or article["summary"] or ""

    # Truncate content to avoid token limits
    content = content[:3000]

    system_prompt = load_prompt("rewrite_system.txt")
    user_template = load_prompt("rewrite_user.txt")
    user_prompt = user_template.format(
        title=title,
        source_name=source_name,
        content=content,
    )

    try:
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=2000,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )

        rewritten = response.content[0].text.strip()

        # Validation
        if not rewritten or len(rewritten) < 200:
            logger.warning(f"Rewrite too short for: {title[:50]}")
            return None

        if len(rewritten) > 4000:
            rewritten = rewritten[:4000]

        if not has_cyrillic(rewritten):
            logger.warning(f"Rewrite has no Cyrillic text for: {title[:50]}")
            return None

        # Add CTA only if article is about a SubCloudy service
        cta = get_cta_for_article(title, content)
        if cta:
            rewritten = f"{rewritten}\n\n{cta}"

        logger.info(f"Rewritten ({len(rewritten)} chars): {title[:50]}")
        return rewritten

    except anthropic.RateLimitError:
        logger.warning("Claude API rate limit hit, will retry later")
        return None
    except Exception as e:
        logger.error(f"Claude API error: {e}")
        return None


def rewrite_batch(articles):
    """Rewrite a batch of filtered articles."""
    rewritten_count = 0

    for article in articles:
        result = rewrite_article(article)
        if result:
            db.save_rewritten_text(article["id"], result)
            rewritten_count += 1
        else:
            db.update_article_status(article["id"], "failed")

    logger.info(f"Rewriting done: {rewritten_count}/{len(articles)} successful")
    return rewritten_count
