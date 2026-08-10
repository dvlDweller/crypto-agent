"""
notify.py - Send alerts to Telegram (with a DRY_RUN fallback).

All monitors call `notify(title, body)` so they never need to know about
Telegram internals. When config.DRY_RUN is True, the message is printed
to the console instead of being sent.
"""

import sys
import time
import urllib.parse
import urllib.request

import config


def _send_telegram(message: str) -> bool:
    """Send a markdown-formatted message via the Telegram Bot API.

    Telegram caps a single message at 4096 chars, so long digests are split
    into chunks (on line boundaries) and sent as separate messages.
    """
    chunks = _chunk(message, 4000)
    ok = True
    for i, chunk in enumerate(chunks):
        suffix = f"\n\n({i + 1}/{len(chunks)})" if len(chunks) > 1 else ""
        payload = urllib.parse.urlencode(
            {
                "chat_id": config.TELEGRAM_CHAT_ID,
                "text": chunk + suffix,
                "parse_mode": "Markdown",
                "disable_web_page_preview": "true",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage",
            data=payload, method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status != 200:
                    ok = False
        except Exception:  # noqa: BLE001
            ok = False
    return ok


def _chunk(text: str, limit: int) -> list:
    """Split text into chunks <= limit chars, preferring line breaks."""
    if len(text) <= limit:
        return [text]
    chunks = []
    cur = ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > limit and cur:
            chunks.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        chunks.append(cur)
    return chunks


def notify(title: str, body: str = "") -> None:
    """Send or print an alert. `title` should be short; `body` is details."""
    message = f"*{title}*"
    if body:
        message += f"\n\n{body}"

    if config.DRY_RUN:
        print("─── ALERT ───")
        print(message)
        print("─────────────")
        return

    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        print("[WARN] Telegram credentials missing; printing instead:")
        print(message)
        return

    # Retry a couple of times in case of transient network issues.
    for attempt in range(3):
        try:
            if _send_telegram(message):
                return
        except Exception as exc:  # noqa: BLE001 - we just retry
            print(f"[WARN] Telegram send failed ({exc}); retry {attempt + 1}/3")
        time.sleep(2)
    print("[ERROR] Failed to send Telegram alert. Message was:")
    print(message)


if __name__ == "__main__":
    # Quick self-test: `python3 notify.py`
    notify("Test Alert", "If you see this in Telegram, your bot works. ✅")
    sys.exit(0)
