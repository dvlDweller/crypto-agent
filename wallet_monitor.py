"""
wallet_monitor.py - Watch EVM wallets for new outbound transactions.

Uses a public JSON-RPC endpoint (eth_getTransactionCount + eth_getBlockByNumber)
to detect new transactions from watched addresses. This is best-effort and
rate-limited on free RPCs -- for production use an Alchemy/Ankr key.

Run standalone:  python3 wallet_monitor.py
"""

import json
import os
import time
import urllib.request

import config
from notify import notify


SEEN_FILE = os.path.join(config.STATE_DIR, "wallet_seen.json")


def _load_state() -> dict:
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save_state(state: dict) -> None:
    with open(SEEN_FILE, "w", encoding="utf-8") as fh:
        json.dump(state, fh)


def _rpc_call(rpc_url: str, method: str, params: list):
    payload = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    ).encode("utf-8")
    req = urllib.request.Request(
        rpc_url, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "error" in data:
        raise RuntimeError(data["error"])
    return data.get("result")


def _hex_to_int(value: str) -> int:
    return int(value, 16) if isinstance(value, str) else int(value or 0)


def _get_latest_block(rpc_url: str) -> int:
    result = _rpc_call(rpc_url, "eth_blockNumber", [])
    return _hex_to_int(result)


def _get_block_txs(rpc_url: str, block_hex: str) -> list:
    result = _rpc_call(
        rpc_url, "eth_getBlockByNumber", [block_hex, True]
    )
    return (result or {}).get("transactions", []) or []


def scan_once() -> int:
    state = _load_state()
    alerts = 0

    # Group watched wallets by chain.
    by_chain: dict[str, list[str]] = {}
    for addr in config.WATCHED_WALLETS:
        chain = config.WALLET_CHAIN.get(addr.lower(), "ethereum")
        by_chain.setdefault(chain, []).append(addr.lower())

    for chain, addresses in by_chain.items():
        rpc = config.EVM_RPC_URLS.get(chain)
        if not rpc:
            print(f"[wallet_monitor] no RPC for chain '{chain}', skipping")
            continue
        try:
            latest = _get_latest_block(rpc)
        except Exception as exc:  # noqa: BLE001
            print(f"[wallet_monitor] block fetch failed ({chain}): {exc}")
            continue

        block_hex = hex(latest)
        try:
            txs = _get_block_txs(rpc, block_hex)
        except Exception as exc:  # noqa: BLE001
            print(f"[wallet_monitor] tx fetch failed ({chain}): {exc}")
            continue

        state.setdefault(chain, {"last_block": latest, "seen_nonce": {}})

        for tx in txs:
            sender = (tx.get("from") or "").lower()
            if sender not in addresses:
                continue
            value_wei = _hex_to_int(tx.get("value", "0x0"))
            value_eth = value_wei / 1e18
            # Rough USD estimate using a static placeholder; replace with a
            # price feed (e.g. CoinGecko) if you want accurate USD values.
            est_usd = value_eth * 3000.0
            if est_usd < config.TX_USD_ALERT_THRESHOLD:
                continue
            tx_hash = tx.get("hash")
            seen_key = f"{chain}:{sender}"
            already = state[chain].get("seen_nonce", {}).get(seen_key, [])
            if tx_hash in already:
                continue

            body = (
                f"*Chain:* {chain}\n"
                f"*Wallet:* `{sender}`\n"
                f"*To:* `{tx.get('to')}`\n"
                f"*Value:* {value_eth:.4f} ETH (~${est_usd:,.0f})\n"
                f"*Tx:* `{tx_hash}`\n"
                f"*Block:* {latest}"
            )
            notify("🐋 Wallet Transaction Detected", body)
            already.append(tx_hash)
            state[chain].setdefault("seen_nonce", {})[seen_key] = already[-20:]
            alerts += 1

        state[chain]["last_block"] = latest

    _save_state(state)
    return alerts


def main() -> None:
    if not config.WATCHED_WALLETS:
        print("[wallet_monitor] No wallets configured (config.WATCHED_WALLETS). Sleeping loop does nothing.")
    print(f"[wallet_monitor] DRY_RUN={config.DRY_RUN}")
    while True:
        try:
            n = scan_once()
            if n:
                print(f"[wallet_monitor] {n} alert(s).")
        except Exception as exc:  # noqa: BLE001
            print(f"[wallet_monitor] error: {exc}")
        time.sleep(config.WALLET_POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    n = scan_once()
    print(f"[wallet_monitor] single scan done, {n} new alert(s).")
