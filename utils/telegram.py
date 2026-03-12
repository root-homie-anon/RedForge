"""
RedForge Telegram notifications — send milestone, module, blocker, start, end messages.
"""

import requests
from config.settings import settings
from utils.logger import get_logger

log = get_logger("telegram")

_BASE_URL = "https://api.telegram.org/bot{token}/sendMessage"


def send_message(text: str) -> bool:
    """Send a message to the configured Telegram chat. Returns True on success."""
    token = settings.TELEGRAM_BOT_TOKEN
    chat_id = settings.TELEGRAM_CHAT_ID

    if not token or not chat_id:
        log.warning("Telegram not configured — skipping message")
        return False

    try:
        resp = requests.post(
            _BASE_URL.format(token=token),
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
            timeout=10,
        )
        resp.raise_for_status()
        return True
    except requests.RequestException as e:
        log.error(f"Telegram send failed: {e}")
        return False


def notify(tag: str, body: str, next_step: str = ""):
    """Send a formatted RedForge notification.

    tag: MILESTONE | MODULE | BLOCKER | START | END
    body: what happened or what's needed
    next_step: what's coming next (optional)
    """
    lines = [
        "\U0001f534 RedForge [@lead]",
        f"[{tag}]",
        "",
        body,
    ]
    if next_step:
        lines += ["", f"Next: {next_step}"]

    send_message("\n".join(lines))
