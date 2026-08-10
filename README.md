# crypto-agent

A set of small Python monitors for crypto hunting: meme-coin discovery,
wallet transaction alerts, and airdrop/campaign scanning. Alerts go to
Telegram (or print to terminal in DRY_RUN mode).

## Files
- `config.py`        - all settings + secret loading from `.env`
- `notify.py`        - Telegram sender (with DRY_RUN console fallback)
- `meme_monitor.py`  - DexScreener: new liquid/young pairs
- `wallet_monitor.py`- EVM wallet transaction watcher (via public RPC)
- `airdrop_monitor.py`- RSS + X keyword scanner for airdrop mentions
- `run_all.py`       - runs all three monitors in threads

## Setup
1. Create a venv and install deps:
   ```
   python3 -m venv .venv
   source .venv/bin/activate      # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill in your Telegram token + chat id
   (get them from @BotFather and by messaging @userinfobot).
3. Test the bot connection (prints to Telegram if credentials are valid):
   ```
   python3 notify.py
   ```
4. Run a single meme scan to confirm the API works (DRY_RUN prints to console):
   ```
   python3 meme_monitor.py
   ```
5. Run everything:
   ```
   python3 run_all.py
   ```

## Tuning
Edit `config.py`:
- `MEME_SEARCH_TERMS`      - what to search DexScreener for
- `MEME_MIN_LIQUIDITY_USD` - liquidity floor
- `MEME_MIN_VOLUME_USD`    - 24h volume floor
- `MEME_MAX_PAIR_AGE_HOURS`- only pairs younger than this
- `WATCHED_WALLETS` + `WALLET_CHAIN` - addresses to watch
- `AIRDROP_RSS_FEEDS`      - feeds to scan

## Notes / caveats
- Wallet monitoring uses free public RPCs and a static ETH price for the
  USD estimate. For accurate USD values and reliability, add an Alchemy or
  Ankr key in `.env` and wire a price feed into `wallet_monitor.py`.
- The airdrop scanner is best-effort: Nitter/RSS hosts sometimes block
  bots. For reliable X monitoring consider the official API or a paid feed.
- This is educational tooling, not financial advice. Verify everything
  on-chain before trading.
