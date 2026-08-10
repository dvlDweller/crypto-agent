"""
airdrop_monitor.py - Scan RSS feeds + X accounts for airdrop mentions.

Best-effort: many RSS hosts block automated requests or Nitter is
unavailable. The monitor simply flags recent posts containing airdrop
keywords and de-duplicates by link/guid so you only get each once.

Run standalone:  python3 airdrop_monitor.py
"""

import json
import os
import re
import time
import urllib.request

import config
from notify import notify

SEEN_FILE = os.path.join(config.STATE_DIR, "airdrop_seen.json")
RSS_NS = re.compile(r"\{.*\}")


def _load_seen() -> set:
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as fh:
            return set(json.load(fh))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def _save_seen(seen: set) -> None:
    with open(SEEN_FILE, "w", encoding="utf-8") as fh:
        json.dump(sorted(seen), fh)


def _fetch(url: str) -> str | None:
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
            # Handle gzip-compressed responses.
            if resp.headers.get("Content-Encoding") == "gzip":
                import gzip
                raw = gzip.decompress(raw)
            return raw.decode("utf-8", errors="ignore")
    except Exception as exc:  # noqa: BLE001
        print(f"[airdrop_monitor] fetch failed {url}: {exc}")
        return None


def _strip_tags(xml: str) -> str:
    # Remove CDATA wrappers first, then strip HTML tags.
    xml = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", xml, flags=re.S)
    return re.sub(r"<[^>]+>", " ", xml)


def _extract(tag: str, block: str) -> str:
    m = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", block, re.S | re.I)
    return _strip_tags(m.group(1)).strip() if m else ""


def _parse_rss(xml_text: str) -> list[dict]:
    items = []
    for block in re.findall(r"<item[ >].*?</item>", xml_text, re.S | re.I):
        title = _extract("title", block)
        link = _extract("link", block)
        desc = _extract("description", block)
        pub = _extract("pubDate", block)
        items.append({"title": title, "link": link, "desc": desc, "date": pub})
    return items


def _matches(text: str) -> bool:
    low = text.lower()
    return any(k in low for k in config.AIRDROP_KEYWORDS)


def scan_once() -> int:
    seen = _load_seen()
    alerts = 0
    sources = {"rss": config.AIRDROP_RSS_FEEDS, "twitter": list(config.TWITTER_RSS.values())}

    for label, feeds in sources.items():
        for feed in feeds:
            xml = _fetch(feed)
            if not xml:
                continue
            for item in _parse_rss(xml):
                guid = item["link"] or item["title"]
                if not guid or guid in seen:
                    continue
                combined = f"{item['title']} {item['desc']}"
                if not _matches(combined):
                    continue
                body = (
                    f"*Source:* {label}\n"
                    f"*Title:* {item['title']}\n"
                    f"*When:* {item['date']}\n"
                    f"*Link:* {item['link']}"
                )
                notify("🪂 Possible Airdrop / Campaign", body)
                seen.add(guid)
                alerts += 1
            time.sleep(0.5)

    _save_seen(seen)
    return alerts


def main() -> None:
    print(f"[airdrop_monitor] DRY_RUN={config.DRY_RUN} feeds={len(config.AIRDROP_RSS_FEEDS)}")
    while True:
        try:
            n = scan_once()
            if n:
                print(f"[airdrop_monitor] {n} alert(s).")
        except Exception as exc:  # noqa: BLE001
            print(f"[airdrop_monitor] error: {exc}")
        time.sleep(config.AIRDROP_POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    n = scan_once()
    print(f"[airdrop_monitor] single scan done, {n} new alert(s).")
