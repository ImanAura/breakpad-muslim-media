"""Runtime settings, read from environment variables (and an optional .env file)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None or v == "":
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    v = os.getenv(name, "").strip()
    return int(v) if v else default


def _float(name: str, default: float) -> float:
    v = os.getenv(name, "").strip()
    return float(v) if v else default


DATA_DIR = Path(os.getenv("DATA_DIR", str(BACKEND_DIR / "data"))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "breakpad.db"
FRONTEND_DIR = Path(os.getenv("FRONTEND_DIR", str(BACKEND_DIR.parent / "frontend"))).resolve()

PUBLIC_URL = os.getenv("PUBLIC_URL", "http://localhost:8000").rstrip("/")
# Where the open-source code lives (linked from the About page and llms.txt)
SOURCE_URL = os.getenv("SOURCE_URL", "https://github.com/ImanAura/breakpad-muslim-media").strip()
HTTPS = PUBLIC_URL.startswith("https://")
SITE_NAME = "Breakpad"

# Behind Cloudflare (tunnel or proxy) the visitor's IP is in CF-Connecting-IP. Only trust it when the
# request comes from the local tunnel / reverse proxy, never from the open internet.
TRUST_PROXY = _bool("TRUST_PROXY", False)
GOOGLE_SITE_VERIFICATION = os.getenv("GOOGLE_SITE_VERIFICATION", "").strip()  # Search Console meta tag content
BING_SITE_VERIFICATION = os.getenv("BING_SITE_VERIFICATION", "").strip()      # Bing Webmaster meta tag content
RATE_LIMIT_PER_MIN = _int("RATE_LIMIT_PER_MIN", 600)  # API requests per visitor IP per minute


def _key_file(name: str, nbytes: int = 24) -> str:
    f = DATA_DIR / name
    if f.exists():
        return f.read_text().strip()
    s = secrets.token_hex(nbytes)
    f.write_text(s)
    try:
        f.chmod(0o600)
    except OSError:
        pass
    return s


INDEXNOW_KEY = os.getenv("INDEXNOW_KEY", "").strip() or _key_file("indexnow.key", 16)

# --- AI scoring -----------------------------------------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip()  # empty = pick a Flash model from ListModels
# Any OpenAI-compatible endpoint (Ollama, LM Studio, Groq, OpenRouter...). Used if GEMINI_API_KEY is empty.
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
AI_DAILY_LIMIT = _int("AI_DAILY_LIMIT", 20)
AI_BATCH_SIZE = _int("AI_BATCH_SIZE", 60)

# --- YouTube search (optional) -------------------------------------------
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "").strip()
YT_SEARCH_DAILY_LIMIT = _int("YT_SEARCH_DAILY_LIMIT", 90)  # each search costs 100 of 10,000 daily units
YT_SEARCH_MIN_SCORE = _float("YT_SEARCH_MIN_SCORE", 7.0)

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()

# --- Ranking thresholds (starting values; tune to taste) ----------------
MIN_SCORE = _float("MIN_SCORE", 4.0)                  # below this a story is not shown
MIN_SCORE_OPPORTUNITY = _float("MIN_SCORE_OPPORTUNITY", 3.0)
GENERAL_WORLD_MIN = _float("GENERAL_WORLD_MIN", 6.0)  # pure world news needs this to enter General
NEWS_MIN_SCORE = _float("NEWS_MIN_SCORE", 3.0)        # News tab: one trusted outlet's report is enough
TOPIC_MIN_SCORE = _float("TOPIC_MIN_SCORE", 3.0)      # AI/Tech/Science/Business pages: one trusted outlet is enough
CLUSTER_THRESHOLD = _float("CLUSTER_THRESHOLD", 0.72)
FEED_WINDOW_HOURS = _int("FEED_WINDOW_HOURS", 72)
RETENTION_DAYS = _int("RETENTION_DAYS", 14)

# Score at which a story counts as "breaking" (Breakpad sends no notifications; this only marks such stories)
NOTIFY_MIN_SCORE = _float("NOTIFY_MIN_SCORE", 8.5)

BLUESKY_ENABLED = _bool("BLUESKY_ENABLED", True)
JETSTREAM_URL = os.getenv(
    "JETSTREAM_URL",
    "wss://jetstream2.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post",
)

# The user agent is generic on purpose: sites this server reads see the server's internet address, so requests
# should not also name the site that address hosts.
# When OUTBOUND_PROXY is set, every outbound request (feeds, previews, APIs, Bluesky) goes through that proxy, e.g.
# Cloudflare WARP in proxy mode: socks5h://127.0.0.1:40000 (the h makes the proxy look up names too), so the sites
# Breakpad reads see the proxy's address instead of yours. If the proxy is down, fetching stops; it never falls
# back to a direct connection.
OUTBOUND_PROXY = os.getenv("OUTBOUND_PROXY", "").strip()
USER_AGENT = os.getenv("USER_AGENT", "NewsReader/1.0 (RSS reader)")  # honest, not a browser: some sites refuse fake browsers
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
