"""
discovery.py - Auto-suggest airdrop candidates from raw findings.

Two input paths:
  1. discoveries.json  - you paste projects you find on RootData/CryptoRank.
     Entry shape: {name, raised_usd, backers[], has_token, stage,
                   sector, real_users, points_program, active_team, notes}
  2. RootData API      - if config.ROOTDATA_API_KEY is set, we attempt to pull
     the fundraising rank. Blocked captchas / missing key -> gracefully ignored.

Each raw finding is scored with the same 7-metric rubric as curated
candidates, then surfaced as a suggestion (WATCHLIST+) inside the digest.
New findings that score GRIND trigger an immediate Telegram alert.
"""

import json
import os
import time
import urllib.request

import config
from notify import notify


SEEN_FILE = os.path.join(config.STATE_DIR, "discovery_seen.json")


def _load_seen() -> set:
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as fh:
            return set(json.load(fh))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def _save_seen(seen: set) -> None:
    with open(SEEN_FILE, "w", encoding="utf-8") as fh:
        json.dump(sorted(seen), fh)


def _load_discoveries() -> list:
    try:
        with open(config.DISCOVERIES_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh).get("discoveries", [])
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _fetch_rootdata() -> list:
    """Best-effort RootData fundraising pull. Returns [] if unavailable."""
    if not config.ROOTDATA_API_KEY:
        return []
    url = "https://api.rootdata.com/rank/fundraising"
    try:
        req = urllib.request.Request(
            url,
            headers={"apikey": config.ROOTDATA_API_KEY, "User-Agent": "crypto-agent/0.1"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        # Shape varies by RootData version; normalize defensively.
        items = data.get("data", {}).get("list") or data.get("data") or []
        out = []
        for it in items:
            out.append({
                "name": it.get("name") or it.get("project_name"),
                "raised_usd": (it.get("amount") or 0),
                "backers": [b.get("name") for b in (it.get("investors") or []) if isinstance(b, dict)],
                "has_token": bool(it.get("token")),
                "stage": "mainnet" if it.get("mainnet") else "testnet",
                "sector": it.get("category") or "unknown",
                "real_users": True,
                "points_program": False,
                "active_team": True,
                "notes": f"Auto-pulled from RootData (raised ${ (it.get('amount') or 0)/1e6:.0f}M)",
            })
        return out
    except Exception:  # noqa: BLE001 - never let discovery break the digest
        return []


def collect() -> list:
    """Return normalized raw findings from all available sources."""
    found = _load_discoveries() + _fetch_rootdata()
    # Normalize field names to match airdrop_scorer.score_one expectations.
    norm = []
    for d in found:
        norm.append({
            "name": d.get("name", "unknown"),
            "sector": d.get("sector", "unknown"),
            "stage": d.get("stage", "unknown"),
            "grind_type": d.get("grind_type", []),
            "raised_usd": d.get("raised_usd") or 0,
            "backers": d.get("backers", []),
            "no_token": not d.get("has_token", False),
            "mainnet_live": d.get("stage") == "mainnet",
            "real_users": d.get("real_users", False),
            "points_program": d.get("points_program", False),
            "active_team": d.get("active_team", False),
            "defillama_slug": d.get("defillama_slug"),
            "website": d.get("website"),
            "airdrop_url": d.get("airdrop_url"),
            "notes": d.get("notes", ""),
        })
    return norm


def run_once() -> list:
    """Score discoveries, alert new GRIND ones, return suggestions (WATCHLIST+)."""
    raw = collect()
    if not raw:
        return []

    import airdrop_scorer as sc
    scored = [sc.score_one(c) for c in raw]

    seen = _load_seen()
    new_alerts = 0
    for s in scored:
        key = s["name"].lower()
        if key in seen:
            continue
        seen.add(key)
        if s["_tier"] == "GRIND":
            body = (
                f"*Auto-suggest score:* {s['_score']}/{sum(config.SCORE_POINTS.values())}\n"
                f"*Sector:* {s['_sector']}\n*Stage:* {s['_stage']}\n"
                f"*Grind:* {'/'.join(s['_grind']) or 'n/a'}\n"
                f"*Backers:* {', '.join(s.get('backers', [])) or 'n/a'}\n"
                f"{s.get('notes','')}"
            )
            notify("🆕 New Airdrop Candidate (GRIND)", body)
            new_alerts += 1

    _save_seen(seen)

    # Suggestions worth showing = everything WATCHLIST or better.
    suggestions = [s for s in scored if s["_tier"] in ("GRIND", "WATCHLIST")]
    return sorted(suggestions, key=lambda x: x["_score"], reverse=True)


if __name__ == "__main__":
    res = run_once()
    print(f"[discovery] {len(res)} suggestion(s) from {len(collect())} raw findings.")
