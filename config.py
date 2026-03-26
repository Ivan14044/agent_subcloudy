import os
from dotenv import load_dotenv

load_dotenv(override=True)

# API Keys
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
POYO_API_KEY = os.getenv("POYO_API_KEY", "")

# Telegram
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "@subcloudy_news")

# SubCloudy
SUBCLOUDY_URL = os.getenv("SUBCLOUDY_URL", "https://subcloudy.com")

# Agent Settings
DAILY_POST_LIMIT = int(os.getenv("DAILY_POST_LIMIT", "5"))
MIN_POST_INTERVAL_HOURS = int(os.getenv("MIN_POST_INTERVAL_HOURS", "2"))
MIN_RELEVANCE_SCORE = float(os.getenv("MIN_RELEVANCE_SCORE", "0.4"))
ADMIN_TELEGRAM_ID = int(os.getenv("ADMIN_TELEGRAM_ID", "0"))
POST_SCHEDULE_HOURS = [
    int(h.strip()) for h in os.getenv("POST_SCHEDULE_HOURS", "9,13,17,20").split(",")
]
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# REST API
API_KEY = os.getenv("API_KEY", "")
API_PORT = int(os.getenv("API_PORT", "8000"))

# Claude model
CLAUDE_MODEL = "claude-sonnet-4-20250514"

# Data paths
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
DB_PATH = os.path.join(DATA_DIR, "agent.db")
LOG_DIR = os.path.join(DATA_DIR, "logs")

# RSS Sources for AI news
RSS_SOURCES = [
    # --- Tier 1: Major tech news ---
    {"name": "TechCrunch AI", "url": "https://techcrunch.com/category/artificial-intelligence/feed/"},
    {"name": "VentureBeat AI", "url": "https://venturebeat.com/category/ai/feed/"},
    {"name": "The Verge AI", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"},
    {"name": "Ars Technica", "url": "https://feeds.arstechnica.com/arstechnica/technology-lab"},
    {"name": "Wired AI", "url": "https://www.wired.com/feed/tag/ai/latest/rss"},
    {"name": "MIT Tech Review", "url": "https://www.technologyreview.com/feed/"},
    # --- Tier 2: AI-focused outlets ---
    {"name": "The Decoder", "url": "https://the-decoder.com/feed/"},
    {"name": "MarktechPost", "url": "https://www.marktechpost.com/feed/"},
    {"name": "AI News", "url": "https://www.artificialintelligence-news.com/feed/"},
    {"name": "AI Business", "url": "https://aibusiness.com/rss.xml"},
    # --- Tier 3: Company blogs ---
    {"name": "OpenAI Blog", "url": "https://openai.com/blog/rss.xml"},
    {"name": "Google AI Blog", "url": "https://blog.google/technology/ai/rss/"},
    {"name": "Microsoft AI Blog", "url": "https://blogs.microsoft.com/ai/feed/"},
    {"name": "NVIDIA AI Blog", "url": "https://blogs.nvidia.com/feed/"},
    # --- Tier 4: Community / aggregators ---
    {"name": "Hacker News AI", "url": "https://hnrss.org/newest?q=AI+OR+LLM+OR+GPT+OR+machine+learning&points=50"},
    {"name": "Reddit r/artificial", "url": "https://www.reddit.com/r/artificial/top/.rss?t=day"},
    {"name": "Reddit r/ChatGPT", "url": "https://www.reddit.com/r/ChatGPT/top/.rss?t=day"},
    {"name": "Reddit r/LocalLLaMA", "url": "https://www.reddit.com/r/LocalLLaMA/top/.rss?t=day"},
    {"name": "Lobsters AI", "url": "https://lobste.rs/t/ai.rss"},
    # --- Tier 5: Research & deep tech ---
    {"name": "Hugging Face Blog", "url": "https://huggingface.co/blog/feed.xml"},
    {"name": "Towards Data Science", "url": "https://towardsdatascience.com/feed"},
    {"name": "ZDNet AI", "url": "https://www.zdnet.com/topic/artificial-intelligence/rss.xml"},
]

# Keywords for relevance scoring
BOOST_KEYWORDS = [
    "chatgpt", "gpt-4", "gpt-5", "openai", "midjourney", "dall-e", "canva",
    "claude", "anthropic", "gemini", "copilot", "github copilot", "ai tool",
    "ai assistant", "ai subscription", "artificial intelligence", "machine learning",
    "deep learning", "neural network", "llm", "large language model", "generative ai",
    "stable diffusion", "flux", "deepseek", "grok", "sora", "kling", "veo",
    "ai agent", "ai model", "transformer", "diffusion model",
]

PENALTY_KEYWORDS = [
    "stock price", "shares", "lawsuit", "layoffs", "fired",
    "quarterly earnings", "ipo", "valuation",
]

# SubCloudy service promotions
SERVICE_PROMOTIONS = {
    "chatgpt": '🔥 Подписка на ChatGPT Plus со скидкой до 80% — <a href="https://subcloudy.com">subcloudy.com</a>',
    "openai": '🔥 Доступ к OpenAI сервисам дешевле — <a href="https://subcloudy.com">subcloudy.com</a>',
    "midjourney": '🎨 Попробуй Midjourney по выгодной цене — <a href="https://subcloudy.com">subcloudy.com</a>',
    "canva": '✨ Canva Pro дешевле на <a href="https://subcloudy.com">subcloudy.com</a>',
    "claude": '🧠 Подпишись на Claude Pro выгодно — <a href="https://subcloudy.com">subcloudy.com</a>',
    "copilot": '💻 GitHub Copilot со скидкой — <a href="https://subcloudy.com">subcloudy.com</a>',
    "gemini": '💎 Gemini Advanced дешевле — <a href="https://subcloudy.com">subcloudy.com</a>',
    "deepseek": '🚀 DeepSeek Pro по лучшей цене — <a href="https://subcloudy.com">subcloudy.com</a>',
    "grok": '⚡ Grok со скидкой — <a href="https://subcloudy.com">subcloudy.com</a>',
}

DEFAULT_CTA = '📡 Следи за новостями AI: @subcloudy_news | <a href="https://subcloudy.com">subcloudy.com</a>'
