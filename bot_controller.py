"""
bot_controller.py - Telegram command listener for the crypto-agent.

Runs as its own process and polls Telegram for commands from YOUR chat id.
It does NOT run the monitors itself — it controls them via launcher.py,
so the monitors stay alive even when this listener is restarted.

Commands (send in Telegram to your bot):
    /start    launch all monitors (detached, survives terminal close)
    /stop     kill all monitors
    /status   show running/stopped + last digest time
    /digest   send the airdrop score digest now
    /help     list commands

Note: anyone who knows the bot token can send commands, but we only
honor messages from config.TELEGRAM_CHAT_ID (your chat).
"""

import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

import config
import launcher
import airdrop_scorer as sc
import discovery

STATE_FILE = os.path.join(config.STATE_DIR, "bot_state.json")
LAST_DIGEST_FILE = os.path.join(config.STATE_DIR, "last_digest.json")
LOCK_FILE = os.path.join(config.STATE_DIR, "controller.lock")
POLL_INTERVAL = 2  # seconds between getUpdates


def _pid_alive(pid: int) -> bool:
    if not pid:
        return False
    out = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}"],
        capture_output=True, text=True,
    ).stdout
    return str(pid) in out


def _ensure_singleton() -> None:
    """Refuse to start a second Telegram listener (would race + double-reply).

    Uses a pid lock file. Stale locks (dead pid) overwritten; a live
    foreign pid blocks this instance.
    """
    try:
        with open(LOCK_FILE, "r", encoding="utf-8") as fh:
            old = int(fh.read().strip())
    except (FileNotFoundError, ValueError):
        old = None
    if old and _pid_alive(old):
        print(f"[controller] already running as pid {old} — exiting.")
        sys.exit(0)
    with open(LOCK_FILE, "w", encoding="utf-8") as fh:
        fh.write(str(os.getpid()))


def _api(method: str, **params) -> dict:
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/{method}"
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _send(chat_id: int, text: str, markup: str | None = None) -> None:
    # Honor DRY_RUN by printing instead of sending.
    if config.DRY_RUN:
        print(f"[controller DRY_RUN] -> {chat_id}: {text[:120]}")
        return
    params = dict(
        chat_id=chat_id,
        text=text,
        parse_mode="Markdown",
        disable_web_page_preview="true",
    )
    if markup:
        params["reply_markup"] = markup
    _api("sendMessage", **params)


def _menu() -> str:
    """Inline keyboard attached to most replies."""
    return json.dumps({
        "inline_keyboard": [
            [
                {"text": "🪂 Airdrops", "callback_data": "drop"},
                {"text": "🚀 Memecoins", "callback_data": "meme"},
            ],
            [
                {"text": "🔌 ON/OFF", "callback_data": "power"},
            ],
        ]
    })


def _minutes_until_digest() -> str:
    """Human ETA to the next periodic airdrop digest.

    The scored digest runs every AIRDROP_DIGEST_INTERVAL_SECONDS, measured
    from the last digest timestamp. Returns a short string like '~42m' or
    '~11h 3m'. If no prior digest recorded yet, counts from now.
    """
    interval = config.AIRDROP_DIGEST_INTERVAL_SECONDS
    try:
        ts = json.load(open(LAST_DIGEST_FILE, encoding="utf-8")).get("ts", 0)
    except (FileNotFoundError, json.JSONDecodeError, AttributeError):
        ts = 0
    if not ts:
        secs = interval
    else:
        secs = max(0, interval - (time.time() - ts))
    m = int(secs // 60)
    if m >= 60:
        return f"~{m // 60}h {m % 60}m"
    return f"~{m}m"


def _eta_line() -> str:
    rss = config.AIRDROP_POLL_INTERVAL_SECONDS // 60
    return (
        f"⏱ Next airdrop digest in {_minutes_until_digest()} "
        f"(RSS alerts as they break, every ~{rss}m)"
    )


def _send_digest() -> str:
    """Build + send the scored airdrop digest now. Updates last-digest ts."""
    import notify
    scored = [sc.score_one(c) for c in sc._load_candidates()]
    for s in scored:
        s["_tvl"] = sc._defillama_tvl(s.get("defillama_slug"))
    sugg = discovery.run_once()
    report = sc.build_report(scored, sugg)
    notify.notify("Airdrop Digest", report)
    json.dump({"ts": time.time()}, open(LAST_DIGEST_FILE, "w"))
    return "📤 Digest sent."


def _cmd_meme() -> str:
    import meme_monitor
    n = meme_monitor.scan_once()
    chains = ", ".join(config.MEME_CHAINS) or "all chains"
    terms = ", ".join(config.MEME_SEARCH_TERMS)
    return (
        f"🔍 Meme scan ({chains} only): {n} new.\n"
        f"Terms: {terms}\n"
        f"Filters: liq ≥${config.MEME_MIN_LIQUIDITY_USD} · "
        f"vol ≥${config.MEME_MIN_VOLUME_USD} · age ≤{config.MEME_MAX_PAIR_AGE_HOURS}h"
    )


def _handle(text: str, chat_id: int) -> tuple[str | None, str | None]:
    cmd = text.strip().lower().split()[0] if text.strip() else ""
    if cmd == "/start":
        started = launcher.start()
        digest = _send_digest()
        return started + "\n" + digest + "\n" + _eta_line(), _menu()
    if cmd == "/on":
        return launcher.start(), _menu()
    if cmd == "/stop":
        return launcher.stop(), None
    if cmd == "/off":
        return launcher.stop(), _menu()
    if cmd == "/status":
        s = launcher.status()
        try:
            st = json.load(open(STATE_FILE, encoding="utf-8"))
            extra = " · digest enabled" if st.get("running") else ""
        except (FileNotFoundError, json.JSONDecodeError):
            extra = ""
        return s + extra + "\n" + _eta_line(), _menu()
    if cmd in ("/digest", "/drop"):
        if not launcher.is_running():
            return None, None  # fully off: no reply
        return _send_digest() + "\n" + _eta_line(), _menu()
    if cmd == "/meme":
        if not launcher.is_running():
            return None, None  # fully off: no reply
        return _cmd_meme(), _menu()
    if cmd in ("/help", "/start@"):
        return (
            "*Crypto-Agent controls*\n"
            "/start — launch all monitors (live, 24/7)\n"
            "/stop — stop all monitors\n"
            "/on — start monitors\n"
            "/off — stop monitors\n"
            "/status — running or stopped?\n"
            "/drop — airdrop score digest now\n"
            "/meme — scan Solana meme pairs now\n"
            "/digest — same as /drop\n"
            "/help — this message"
        ), _menu()
    return "Unknown command. Send /help.", _menu()


def _handle_callback(cq: dict) -> None:
    chat = (cq.get("message") or {}).get("chat") or {}
    if chat.get("id") != int(config.TELEGRAM_CHAT_ID):
        return
    try:
        _api("answerCallbackQuery", callback_query_id=cq["id"])
    except Exception:  # noqa: BLE001
        pass
    data = cq.get("data", "")
    if data == "drop":
        if not launcher.is_running():
            return  # fully off: no reply
        msg = _send_digest() + "\n" + _eta_line()
        _send(chat["id"], msg, _menu())
    elif data == "meme":
        if not launcher.is_running():
            return  # fully off: no reply
        _send(chat["id"], _cmd_meme(), _menu())
    elif data == "power":
        if launcher.is_running():
            msg = launcher.stop()
        else:
            msg = launcher.start()
        _send(chat["id"], msg, _menu())


def _poll() -> None:
    last_update = 0
    while True:
        try:
            resp = _api("getUpdates", offset=last_update + 1, timeout=30)
            for upd in resp.get("result", []):
                last_update = upd["update_id"]
                cq = upd.get("callback_query")
                if cq:
                    _handle_callback(cq)
                    continue
                msg = upd.get("message") or upd.get("edited_message") or {}
                chat = msg.get("chat") or {}
                if chat.get("id") != int(config.TELEGRAM_CHAT_ID):
                    continue  # ignore other chats
                text = msg.get("text", "")
                reply, markup = _handle(text, chat["id"])
                if reply:
                    _send(chat["id"], reply, markup)
        except Exception as exc:  # noqa: BLE001
            print(f"[controller] poll error: {exc}")
            time.sleep(5)


def main() -> None:
    _ensure_singleton()
    print(f"[controller] DRY_RUN={config.DRY_RUN} listening for commands...")
    _poll()


if __name__ == "__main__":
    main()
