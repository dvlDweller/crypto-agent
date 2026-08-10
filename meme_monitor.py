"""
meme_monitor.py - Poll DexScreener for fresh, liquid meme-coin pairs.

For each search term in config.MEME_SEARCH_TERMS we hit the DexScreener
/search endpoint, filter pairs by liquidity, volume, pair age and trade
count, de-duplicate against what we already alerted on, then push a
Telegram alert.

Run standalone:  python3 meme_monitor.py
"""

import json
import os
import time
import urllib.parse
import urllib.request

import config
from notify import notify

DEXSEARCH_URL = "https://api.dexscreener.com/latest/dex/search/"

# Persist already-alerted pair addresses here so we don't spam repeats.
SEEN_FILE = os.path.join(config.STATE_DIR, "meme_seen.json")


def _load_seen() -> set:
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as fh:
            return set(json.load(fh))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def _save_seen(seen: set) -> None:
    with open(SEEN_FILE, "w", encoding="utf-8") as fh:
        json.dump(sorted(seen), fh)


def _fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "crypto-agent/0.1"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _pair_age_hours(pair: dict) -> float | None:
    created = pair.get("pairCreatedAt")
    if not created:
        return None
    return (time.time() * 1000 - created) / 3_600_000


def _fmt_usd(value) -> str:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if v >= 1_000_000:
        return f"${v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"${v / 1_000:.1f}k"
    return f"${v:.2f}"


def _passes_filters(pair: dict) -> tuple[bool, str]:
    """Return (ok, reason) for why a pair did/didn't pass."""
    liq = (pair.get("liquidity") or {}).get("usd") or 0
    if liq < config.MEME_MIN_LIQUIDITY_USD:
        return False, f"low liquidity {_fmt_usd(liq)}"

    vol = (pair.get("volume") or {}).get("h24") or 0
    if vol < config.MEME_MIN_VOLUME_USD:
        return False, f"low volume {_fmt_usd(vol)}"

    age = _pair_age_hours(pair)
    if age is None:
        return False, "unknown pair age"
    if age > config.MEME_MAX_PAIR_AGE_HOURS:
        return False, f"pair too old ({age:.1f}h)"

    txns = (pair.get("txns") or {}).get("h24") or {}
    buys = int(txns.get("buys", 0) or 0)
    sells = int(txns.get("sells", 0) or 0)
    if (buys + sells) < config.MEME_MIN_TXNS_24H:
        return False, "low activity"

    return True, ""


def scan_once() -> int:
    """Scan all search terms once. Returns number of alerts sent."""
    seen = _load_seen()
    new_alerts = 0

    for term in config.MEME_SEARCH_TERMS:
        url = DEXSEARCH_URL + "?" + urllib.parse.urlencode({"q": term})
        try:
            data = _fetch_json(url)
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] DexScreener fetch failed for '{term}': {exc}")
            continue

        for pair in data.get("pairs") or []:
            if config.MEME_CHAINS and pair.get("chainId") not in config.MEME_CHAINS:
                continue
            addr = pair.get("pairAddress")
            if not addr or addr in seen:
                continue

            ok, reason = _passes_filters(pair)
            if not ok:
                continue

            base = pair.get("baseToken") or {}
            quote = pair.get("quoteToken") or {}
            age = _pair_age_hours(pair)
            liq = (pair.get("liquidity") or {}).get("usd") or 0
            vol = (pair.get("volume") or {}).get("h24") or 0
            mcap = pair.get("marketCap") or pair.get("fdv") or 0
            change = (pair.get("priceChange") or {}).get("h1")
            txns = (pair.get("txns") or {}).get("h24") or {}

            body = (
                f"*Chain:* {pair.get('chainId')} ({pair.get('dexId')})\n"
                f"*Token:* {base.get('symbol')} / {base.get('name')}\n"
                f"*Pair:* `{addr}`\n"
                f"*Price:* ${pair.get('priceUsd')}\n"
                f"*Liquidity:* {_fmt_usd(liq)}\n"
                f"*24h Volume:* {_fmt_usd(vol)}\n"
                f"*Market Cap:* {_fmt_usd(mcap)}\n"
                f"*Pair age:* {age:.1f}h\n"
                f"*1h change:* {change}%\n"
                f"*24h txns:* {txns.get('buys', 0)} buys / {txns.get('sells', 0)} sells\n"
                f"*Link:* {pair.get('url')}"
            )
            notify("🚀 New Meme Coin Detected", body)
            seen.add(addr)
            new_alerts += 1

        time.sleep(config.MEME_API_RATE_LIMIT)

    _save_seen(seen)
    return new_alerts


def main() -> None:
    print(f"[meme_monitor] DRY_RUN={config.DRY_RUN} "
          f"terms={config.MEME_SEARCH_TERMS}")
    while True:
        try:
            n = scan_once()
            print(f"[meme_monitor] scan complete, {n} new alert(s).")
        except Exception as exc:  # noqa: BLE001
            print(f"[meme_monitor] error: {exc}")
        time.sleep(config.MEME_POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    # Single scan (no infinite loop) when run directly.
    n = scan_once()
    print(f"[meme_monitor] single scan done, {n} new alert(s).")
