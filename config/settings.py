"""
RedForge settings — loads all config from .env and exposes as a typed object.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
_project_root = Path(__file__).resolve().parent.parent
load_dotenv(_project_root / ".env")


class _Settings:
    """Typed access to all environment config. Never hardcode credentials."""

    def __init__(self):
        # Reddit
        self.REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID", "")
        self.REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "")
        self.REDDIT_USER_AGENT = os.getenv("REDDIT_USER_AGENT", "RedForge/1.0")

        # Claude API
        self.ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

        # ElevenLabs
        self.ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
        self.ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "")

        # YouTube
        self.YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "")
        self.YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "")

        # ZapCap (captions)
        self.ZAPCAP_API_KEY = os.getenv("ZAPCAP_API_KEY", "")
        self.ZAPCAP_TEMPLATE_ID = os.getenv("ZAPCAP_TEMPLATE_ID", "")
        self.ZAPCAP_TEMPLATE_NAME = os.getenv("ZAPCAP_TEMPLATE_NAME", "")

        # Telegram
        self.TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

        # Portal
        self.PORTAL_HOST = os.getenv("PORTAL_HOST", "0.0.0.0")
        self.PORTAL_PORT = int(os.getenv("PORTAL_PORT", "5000"))
        self.PORTAL_SECRET_KEY = os.getenv("PORTAL_SECRET_KEY", "change-me-in-production")

        # Paths
        self.DB_PATH = os.getenv("DB_PATH", str(_project_root / "jobqueue" / "redforge.db"))
        self.OUTPUT_DIR = os.getenv("OUTPUT_DIR", str(_project_root / "output"))

        # Scout config
        self.SCOUT_INTERVAL_HOURS = int(os.getenv("SCOUT_INTERVAL_HOURS", "6"))
        self.SUBREDDIT = os.getenv("SUBREDDIT", "interestingasfuck")
        self.POST_LOOKBACK_HOURS = int(os.getenv("POST_LOOKBACK_HOURS", "72"))
        self.MAX_POSTS_PER_RUN = int(os.getenv("MAX_POSTS_PER_RUN", "50"))

        # Scoring thresholds
        self.SCORE_AUTO_QUEUE_THRESHOLD = int(os.getenv("SCORE_AUTO_QUEUE_THRESHOLD", "65"))
        self.SCORE_FLAG_THRESHOLD = int(os.getenv("SCORE_FLAG_THRESHOLD", "80"))

        # Claude model
        self.CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")


settings = _Settings()
