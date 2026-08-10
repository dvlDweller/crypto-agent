"""
run_all.py - Run all monitors together as one process.

Each monitor runs in its own thread on its own interval. This is the
"coordinator" step: Hermes (later) can launch this, or you can just run
it directly with `python3 run_all.py`.

Ctrl+C to stop.
"""

import threading
import time

import meme_monitor
import wallet_monitor
import airdrop_monitor
import airdrop_scorer
import discovery


def _loop(name, scan_fn, interval):
    while True:
        try:
            scan_fn()
        except Exception as exc:  # noqa: BLE001
            print(f"[{name}] error: {exc}")
        time.sleep(interval)


def main() -> None:
    print("=== crypto-agent starting (all monitors) ===")
    threads = [
        threading.Thread(
            target=_loop, args=("meme", meme_monitor.scan_once,
                                meme_monitor.config.MEME_POLL_INTERVAL_SECONDS),
            daemon=True),
        threading.Thread(
            target=_loop, args=("wallet", wallet_monitor.scan_once,
                                wallet_monitor.config.WALLET_POLL_INTERVAL_SECONDS),
            daemon=True),
        threading.Thread(
            target=_loop, args=("airdrop-rss", airdrop_monitor.scan_once,
                                airdrop_monitor.config.AIRDROP_POLL_INTERVAL_SECONDS),
            daemon=True),
        threading.Thread(
            target=_loop, args=("airdrop-scorer", airdrop_scorer.run_once,
                                airdrop_scorer.config.AIRDROP_DIGEST_INTERVAL_SECONDS),
            daemon=True),
        # Discovery runs inside airdrop_scorer.run_once; no separate thread
        # needed, but expose it as its own loop too so new GRIND findings
        # alert immediately between digests.
        threading.Thread(
            target=_loop, args=("discovery", discovery.run_once, 3600),
            daemon=True),
    ]
    for t in threads:
        t.start()
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        print("\n=== stopped ===")


if __name__ == "__main__":
    main()
