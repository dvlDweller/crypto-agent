"""
config.py - Central configuration + secret loading for the crypto-agent.

Secrets (Telegram token, chat id, RPC URLs) are read from environment
variables. Put your real values in a `.env` file in this folder
(see `.env.example`). Never commit `.env` to git.
"""

import os
import ssl

import certifi
from dotenv import load_dotenv

# Some Python builds (notably git-bash/MSYS on Windows) can't find the
# system CA bundle, so urllib/ssl calls fail with CERTIFICATE_VERIFY_FAILED.
# Point the default HTTPS context at certifi's bundled CAs to fix it globally.
ssl._create_default_https_context = lambda *a, **kw: ssl.create_default_context(
    cafile=certifi.where()
)

# Load variables from a local .env file if present.
load_dotenv()

# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# ---------------------------------------------------------------------------
# Meme monitor (DexScreener)
# ---------------------------------------------------------------------------
# Search terms used against DexScreener's /search endpoint. Each is polled.
MEME_SEARCH_TERMS = ["SOL", "WIF", "BONK", "PEPE", "moon", "inu"]

# Filters applied to each returned pair.
MEME_MIN_LIQUIDITY_USD = 20_000      # liquidity floor
MEME_MIN_VOLUME_USD = 50_000         # 24h volume floor
MEME_MAX_PAIR_AGE_HOURS = 1          # only pairs younger than this
MEME_MIN_TXNS_24H = 50               # minimum 24h trades (anti-illiquid)

# Only scan pairs on these chains (DexScreener chainId). Empty = all chains.
MEME_CHAINS = ["solana"]

MEME_POLL_INTERVAL_SECONDS = 300     # 5 minutes
MEME_API_RATE_LIMIT = 0.25           # small sleep between search calls

# EVM chain ids DexScreener uses (for marketCap availability).
EVM_CHAINS = {"ethereum", "bsc", "base", "arbitrum", "polygon", "avalanche"}

# ---------------------------------------------------------------------------
# Wallet monitor (EVM transaction tracking via public RPC)
# ---------------------------------------------------------------------------
# Add addresses you want to watch. EVM chains only (ETH/BSC/Base/Arbitrum/...).
WATCHED_WALLETS = [
    # "0xYourWalletHere",
]

# Per-chain JSON-RPC endpoints. Public ones are rate-limited; for real use
# grab a free key from https://www.alchemy.com or https://rpc.ankr.com.
EVM_RPC_URLS = {
    "ethereum": os.getenv("ETH_RPC_URL", "https://ethereum-rpc.publicnode.com"),
    "bsc": os.getenv("BSC_RPC_URL", "https://bsc-rpc.publicnode.com"),
    "base": os.getenv("BASE_RPC_URL", "https://base-rpc.publicnode.com"),
    "arbitrum": os.getenv("ARB_RPC_URL", "https://arbitrum-rpc.publicnode.com"),
}

# Map a watched address' chain. Address -> chain key from EVM_RPC_URLS.
WALLET_CHAIN = {
    # "0x...": "ethereum",
}

# Notify for any tx whose USD value (gas + value) exceeds this.
TX_USD_ALERT_THRESHOLD = 5_000
WALLET_POLL_INTERVAL_SECONDS = 60

# ---------------------------------------------------------------------------
# Airdrop monitor (RSS + keyword scanning)
# ---------------------------------------------------------------------------
# RSS feeds to scan for "airdrop" / "retroactive" mentions.
# These crypto-news feeds return valid RSS from this environment. Swap in
# any project blog / Galxe / Layer3 feed you like.
AIRDROP_RSS_FEEDS = [
    "https://decrypt.co/feed",
    "https://cointelegraph.com/rss",
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
]

# X/Twitter accounts to scan via Nitter RSS (may be blocked; best-effort).
TWITTER_RSS = {
    "SafeSearchAirdrop": "https://nitter.net/SafeSearchAirdrop/rss",
}

# Keywords that flag a possible airdrop announcement. Require the strong
# terms; weaker words like "campaign"/"task" alone cause false positives on
# general crypto news.
AIRDROP_KEYWORDS = [
    "airdrop", "retroactive", "retropgf", "token distribution",
    "claim your", "eligibility", "snapshot", "points program",
]
AIRDROP_POLL_INTERVAL_SECONDS = 1800   # 30 minutes

# ---------------------------------------------------------------------------
# Airdrop scorer (curated high-probability candidates)
# ---------------------------------------------------------------------------
# Top-tier VCs — a backer from this list grants the "Top VC" 3 points.
TOP_VCS = {
    "a16z", "andreessen horowitz", "paradigm", "binance labs", "binance x",
    "dragonfly", "polychain capital", "polychain", "multicoin capital",
    "sequoia", "pantera capital", "coinbase ventures", "jump crypto",
    "wintermute", "founders fund", "variant", "theory ventures", "delphi",
}

# Point values per metric (sum = 16 max).
SCORE_POINTS = {
    "raised_20m": 3,
    "top_vc": 3,
    "no_token": 3,
    "mainnet_live": 2,
    "real_users": 2,
    "points_program": 2,
    "active_team": 1,
}
# Tier cutoffs.
TIER_STRONG = 12      # 12+ = grind
TIER_WATCHLIST = 8    # 8-11 = watchlist; <8 = skip

# File holding the curated candidate list (see airdrop_candidates.json).
AIRDROP_CANDIDATES_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "airdrop_candidates.json"
)

# When True, scorer tries to enrich mainnet candidates with DefiLlama TVL.
DEFILLAMA_ENRICH = True

# File for raw "discoveries" you paste from RootData/CryptoRank browsing.
# Each entry: {name, raised_usd, backers[], has_token, stage, sector, notes}
DISCOVERIES_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "discoveries.json"
)

# Optional RootData API key. If set, the scorer attempts to auto-pull the
# fundraising rank; if blocked/unset it silently falls back to discoveries.json.
ROOTDATA_API_KEY = os.getenv("ROOTDATA_API_KEY", "")

# How often to push the scored digest to Telegram.
AIRDROP_DIGEST_INTERVAL_SECONDS = 86400   # daily

# ---------------------------------------------------------------------------
# Global
# ---------------------------------------------------------------------------
# When True, alerts are printed to the terminal instead of sent to Telegram.
# Good for testing without a working bot token.
DRY_RUN = os.getenv("DRY_RUN", "true").lower() in ("1", "true", "yes")

STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".state")
os.makedirs(STATE_DIR, exist_ok=True)
