import re


def clean_html(text):
    """Remove HTML tags except Telegram-supported ones."""
    # Keep only <b>, <i>, <a>, <code>, <pre>
    allowed = re.compile(r"<(?!/?(b|i|a|code|pre)[ >])[^>]+>")
    return allowed.sub("", text)


def truncate(text, max_length=4096):
    """Truncate text to max_length, respecting word boundaries."""
    if len(text) <= max_length:
        return text
    truncated = text[: max_length - 3]
    last_space = truncated.rfind(" ")
    if last_space > max_length * 0.8:
        truncated = truncated[:last_space]
    return truncated + "..."


def has_cyrillic(text):
    """Check if text contains Cyrillic characters."""
    return bool(re.search("[а-яА-ЯёЁ]", text))


def strip_tags(html):
    """Remove all HTML tags."""
    return re.sub(r"<[^>]+>", "", html)


def escape_html(text):
    """Escape HTML special characters for Telegram."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
