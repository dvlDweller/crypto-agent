# Crypto-Agent — Telegram Airdrop & Meme-Coin Tracker

A personal Telegram bot that hunts crypto airdrop opportunities and Solana
meme-coin pairs, scores them, and pushes alerts to one chat. Single-user,
zero-cost, and built to run 24/7 on a Windows machine (or any small Linux VPS).

## Features

- **Airdrop intel digest** — a curated candidate list scored on a 7-metric
  rubric (raise size, top-VC backing, token status, mainnet live, real users,
  points program, team activity) and grouped into GRIND / WATCHLIST / SKIP tiers.
- **Discovery auto-scorer** — paste raw findings from RootData/CryptoRank and
  they are scored automatically; strong finds alert immediately.
- **RSS airdrop radar** — scans crypto-news RSS feeds for airdrop keywords.
- **Solana meme-coin scanner** — polls DexScreener for young, liquid SOL pairs
  with liquidity/volume/age/txn filters.
- **Wallet transaction watcher** — optional EVM outbound-tx alerts via public
  JSON-RPC (best-effort; wire a keyed RPC + price feed for production use).
- **Interactive Telegram controls** — commands *and* inline buttons:
  `/drop` (airdrop digest), `/meme` (SOL scan), `/on` `/off` (power),
  `/status`, `/help` — plus a [🪂 Airdrops] [🚀 Memecoins] [🔌 ON/OFF] menu.

## Architecture

| Module | Responsibility |
|---|---|
| `bot_controller.py` | Telegram command + inline-button listener (long-polling) |
| `run_all.py` | Runs every monitor in its own thread |
| `launcher.py` | Start/stop the detached monitor process; pid-file tracking |
| `meme_monitor.py` | DexScreener polling, chain + liquidity filters, dedup |
| `wallet_monitor.py` | EVM wallet transaction watch via public RPC |
| `airdrop_monitor.py` | RSS keyword scanner for airdrop mentions |
| `airdrop_scorer.py` | 7-metric scoring + daily digest builder |
| `discovery.py` | Auto-score pasted / API findings into suggestions |
| `notify.py` | Single send-path to Telegram: chunking, retry, DRY_RUN |
| `config.py` | Central configuration + secret loading from `.env` |

State is kept in small JSON files under `.state/` (dedup caches, pid locks,
digest timestamps) — deliberately **no database**: this is a single-user tool,
and a DB would add complexity without benefit.

## Airdrop scoring

Seven binary metrics, weighted, max 16 points:

| Metric | Pts |
|---|---|
| Raised ≥ $20M | 3 |
| Top-VC backing | 3 |
| No token yet | 3 |
| Mainnet live | 2 |
| Real users | 2 |
| Points program | 2 |
| Active team | 1 |

Tiers: **GRIND** ≥ 12 · **WATCHLIST** 8–11 · **SKIP** < 8. The daily digest
groups candidates by tier and enriches mainnet projects with DefiLlama TVL.

## Setup

1. Create the venv and install dependencies:
   ```
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill in `TELEGRAM_BOT_TOKEN`,
   `TELEGRAM_CHAT_ID`, and set `DRY_RUN=false` once you've tested.
3. Run the controller and monitors:
   ```
   .venv\bin\python.exe bot_controller.py    # command listener
   .venv\bin\python.exe launcher.py start    # detached monitors
   ```
4. In Telegram: `/status` should show RUNNING.

## Deployment

- **Windows (zero-cost):** place a shortcut to `startup.vbs` in the Startup
  folder (`Win+R` → `shell:startup`). It launches the controller and monitors
  headless at every logon. `go_live.bat` does the same on demand. Note: this
  repo targets an MSYS-style venv (`bin/`, not `Scripts/`), so scripts call
  `.venv\bin\python.exe` explicitly.
- **Linux VPS (recommended for 24/7):** move the project to a small Ubuntu
  box, install deps, and run `bot_controller.py` + `run_all.py` as two
  `systemd` services with `Restart=always`. This removes the Windows process
  management entirely.

## Security

- All secrets live in `.env`, which is gitignored; only the placeholder
  `.env.example` is committed.
- Commands and callbacks are honored only from your `TELEGRAM_CHAT_ID`.
- No shell/SQL/HTML input surface; all monitoring is read-only polling.
- `DRY_RUN=true` prints alerts to the console instead of sending.

## Disclaimer

Educational tooling, not financial advice. Scores are estimates from public
data — verify everything on-chain before acting.
