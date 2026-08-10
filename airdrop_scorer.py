"""
airdrop_scorer.py - Score curated airdrop candidates with the 7-metric rubric.

Loads candidates from airdrop_candidates.json, scores each on:
    raised $20M+ (3), top-VC backing (3), no token (3), mainnet live (2),
    real users (2), points program (2), active team (1)  -> max 16
Then categorizes by stage (testnet/mainnet), grind type and sector, optionally
enriches mainnet candidates with DefiLlama TVL, and pushes a daily digest to
Telegram.

Run standalone:  python3 airdrop_scorer.py        # prints + sends digest now
"""

import json
import os
import time
import urllib.request

import config
from notify import notify


def _load_candidates() -> list:
    with open(config.AIRDROP_CANDIDATES_FILE, "r", encoding="utf-8") as fh:
        return json.load(fh).get("candidates", [])


def _has_top_vc(backers) -> bool:
    if not backers:
        return False
    norm = {b.strip().lower() for b in backers}
    return bool(norm & config.TOP_VCS)


# Cache the full DefiLlama protocol list (fetched once per process).
_DEFILLAMA_CACHE = None


def _defillama_protocols() -> list:
    global _DEFILLAMA_CACHE
    if _DEFILLAMA_CACHE is not None:
        return _DEFILLAMA_CACHE
    url = "https://api.llama.fi/protocols"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "crypto-agent/0.1"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            _DEFILLAMA_CACHE = json.loads(resp.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        _DEFILLAMA_CACHE = []
    return _DEFILLAMA_CACHE


def _defillama_tvl(slug: str | None) -> float | None:
    """Return current TVL (USD) for a DefiLlama slug/name, or None."""
    if not slug:
        return None
    slug_l = slug.strip().lower()
    for p in _defillama_protocols():
        name = (p.get("name") or "").strip().lower()
        if name == slug_l or name.replace(" ", "-") == slug_l:
            tvl = p.get("tvl")
            try:
                return float(tvl) if tvl is not None else None
            except (TypeError, ValueError):
                return None
    return None


def score_one(c: dict) -> dict:
    pts = config.SCORE_POINTS
    raised = c.get("raised_usd") or 0
    top_vc = _has_top_vc(c.get("backers"))

    breakdown = {
        "raised_20m": raised >= 20_000_000,
        "top_vc": top_vc,
        "no_token": bool(c.get("no_token")),
        "mainnet_live": bool(c.get("mainnet_live")),
        "real_users": bool(c.get("real_users")),
        "points_program": bool(c.get("points_program")),
        "active_team": bool(c.get("active_team")),
    }
    score = sum(pts[k] for k, on in breakdown.items() if on)

    if score >= config.TIER_STRONG:
        tier = "GRIND"
    elif score >= config.TIER_WATCHLIST:
        tier = "WATCHLIST"
    else:
        tier = "SKIP"

    # Category labels.
    stage = c.get("stage", "unknown")            # testnet / mainnet
    grind = c.get("grind_type") or []            # onchain/testnet/points/...
    sector = c.get("sector", "unknown")

    result = dict(c)
    result["_breakdown"] = breakdown
    result["_score"] = score
    result["_tier"] = tier
    result["_stage"] = stage
    result["_grind"] = grind
    result["_sector"] = sector
    return result


def _flags_line(s: dict) -> str:
    """Compact badge line: testnet/mainnet, token status, points, TVL."""
    parts = []
    if s.get("_stage") == "testnet":
        parts.append("⏳ testnet")
    else:
        parts.append("✅ mainnet")
    parts.append("🔒 no-token" if s.get("no_token") else "💱 has-token")
    if s.get("points_program"):
        parts.append("⭐ points")
    tvl = s.get("_tvl")
    if isinstance(tvl, (int, float)):
        parts.append(f"📊 TVL ${tvl/1e6:.1f}M")
    return "  ".join(parts)


def _score_bar(score: int, max_score: int) -> str:
    filled = round(score / max_score * 10)
    return "█" * filled + "░" * (10 - filled)


def _fmt_project(idx: int, s: dict, max_score: int) -> str:
    grind = "/".join(s.get("_grind", [])) or "n/a"
    web = s.get("website")
    air = s.get("airdrop_url")
    links = []
    if air:
        links.append(f"🎯 airdrop: {air}")
    if web:
        links.append(f"🌐 site: {web}")
    link_line = "\n    " + "  ·  ".join(links) if links else ""
    return (
        f"{idx}. {s['name']}   {s['_score']}/{max_score}\n"
        f"    {_score_bar(s['_score'], max_score)}  [{s['_sector']}]\n"
        f"    {_flags_line(s)}\n"
        f"    grind: {grind}\n"
        f"    {s.get('notes','')}"
        f"{link_line}"
    )


def build_report(scored: list, suggestions: list | None = None) -> str:
    max_score = sum(config.SCORE_POINTS.values())
    by_tier = {"GRIND": [], "WATCHLIST": [], "SKIP": []}
    for s in scored:
        by_tier[s["_tier"]].append(s)

    lines = []
    lines.append("🪂 *AIRDROP INTEL — Daily Score*")
    lines.append(f"_Scored {len(scored)} projects · 7-metric rubric (max {max_score})_")
    lines.append("")

    tier_meta = {
        "GRIND": ("🔥 GRIND — do these now", "─" * 26),
        "WATCHLIST": ("👀 WATCHLIST — monitor", "─" * 26),
        "SKIP": ("💤 SKIP — low priority", "─" * 26),
    }
    for tier in ("GRIND", "WATCHLIST", "SKIP"):
        group = sorted(by_tier[tier], key=lambda x: x["_score"], reverse=True)
        if not group:
            continue
        title, rule = tier_meta[tier]
        lines.append(f"{title} ({len(group)})")
        lines.append(rule)
        for i, s in enumerate(group, 1):
            lines.append(_fmt_project(i, s, max_score))
            lines.append("")

    # Auto-suggested discoveries.
    if suggestions:
        lines.append("💡 NEW DISCOVERIES (auto-suggest)")
        lines.append("─" * 26)
        for s in suggestions:
            backers = ", ".join(s.get("backers", []) or []) or "n/a"
            links = []
            if s.get("airdrop_url"):
                links.append(f"🎯 {s['airdrop_url']}")
            if s.get("website"):
                links.append(f"🌐 {s['website']}")
            link_line = "\n    " + "  ·  ".join(links) if links else ""
            lines.append(
                f"• {s['name']}  {s['_score']}/{max_score}  [{s['_sector']} · {s['_stage']}]\n"
                f"    🔒 no-token · backers: {backers}\n"
                f"    {s.get('notes','')}"
                f"{link_line}"
            )
            lines.append("")

    return "\n".join(lines).strip()


def run_once(force_send: bool = False) -> int:
    candidates = _load_candidates()
    scored = [score_one(c) for c in candidates]

    if config.DEFILLAMA_ENRICH:
        for s in scored:
            s["_tvl"] = _defillama_tvl(s.get("defillama_slug"))

    # Auto-suggest discoveries (also fires immediate alert on new GRIND ones).
    import discovery
    suggestions = discovery.run_once()

    report = build_report(scored, suggestions)

    if force_send or not config.DRY_RUN:
        notify("Airdrop Digest", report)
    else:
        print(report)
        print("\n[airdrop_scorer] DRY_RUN — printed above (not sent).")
    return len(scored)


def main() -> None:
    print(f"[airdrop_scorer] DRY_RUN={config.DRY_RUN} "
          f"interval={config.AIRDROP_DIGEST_INTERVAL_SECONDS}s")
    while True:
        try:
            n = run_once()
            print(f"[airdrop_scorer] digest built for {n} candidates.")
        except Exception as exc:  # noqa: BLE001
            print(f"[airdrop_scorer] error: {exc}")
        time.sleep(config.AIRDROP_DIGEST_INTERVAL_SECONDS)


if __name__ == "__main__":
    n = run_once(force_send=not config.DRY_RUN)
    print(f"[airdrop_scorer] done, {n} candidates scored.")
