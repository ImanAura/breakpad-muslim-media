"""SQLite storage. One file, WAL mode, one connection per thread."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager

from . import config
from .text import redact

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    ukey TEXT NOT NULL UNIQUE,          -- normalized url or source-specific id
    source TEXT NOT NULL,               -- catalog key
    family TEXT NOT NULL,
    outlet TEXT NOT NULL,               -- canonical outlet / channel / site name
    kind TEXT NOT NULL,                 -- article video hn repo model job
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    summary TEXT DEFAULT '',
    image TEXT DEFAULT '',
    lang TEXT DEFAULT 'en',
    category TEXT NOT NULL,
    published_at REAL NOT NULL,
    fetched_at REAL NOT NULL,
    meta TEXT DEFAULT '{}',
    story_id INTEGER,
    processed INTEGER DEFAULT 0,
    emb BLOB
);
CREATE INDEX IF NOT EXISTS ix_items_story ON items(story_id);
CREATE INDEX IF NOT EXISTS ix_items_processed ON items(processed);
CREATE INDEX IF NOT EXISTS ix_items_published ON items(published_at);

CREATE TABLE IF NOT EXISTS stories (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    summary TEXT DEFAULT '',
    image TEXT DEFAULT '',
    category TEXT NOT NULL,
    first_seen REAL NOT NULL,
    updated_at REAL NOT NULL,
    heat_at REAL NOT NULL,              -- moves forward when the story grows; drives freshness
    centroid BLOB,
    n_items INTEGER DEFAULT 0,
    n_outlets INTEGER DEFAULT 0,
    families TEXT DEFAULT '[]',
    news_tab INTEGER DEFAULT 0,
    prov_score REAL DEFAULT 0,          -- deterministic importance
    ai_score REAL,                      -- AI importance (NULL until scored)
    ai_category TEXT,
    ai_summary TEXT,
    ai_title TEXT,
    ai_brainrot INTEGER DEFAULT 0,
    ai_scored_at REAL,
    ai_scored_items INTEGER DEFAULT 0,
    score REAL DEFAULT 0,               -- final importance 1..10
    rank REAL DEFAULT 0,
    spike INTEGER DEFAULT 0,            -- distinct signal families active in the last 90 minutes
    breaking_until REAL DEFAULT 0,
    signals TEXT DEFAULT '{}',          -- the real numbers behind the score, shown on the card
    enriched INTEGER DEFAULT 0,
    yt_searched INTEGER DEFAULT 0,
    notified INTEGER DEFAULT 0,
    is_job INTEGER DEFAULT 0,
    visible INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_stories_rank ON stories(visible, rank DESC);
CREATE INDEX IF NOT EXISTS ix_stories_updated ON stories(updated_at);

CREATE TABLE IF NOT EXISTS reactions (
    id INTEGER PRIMARY KEY,
    story_id INTEGER NOT NULL,
    ukey TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,                 -- hn_comment bsky_post
    author TEXT DEFAULT '',
    author_id TEXT DEFAULT '',
    avatar TEXT DEFAULT '',
    text TEXT NOT NULL,
    url TEXT DEFAULT '',
    weight REAL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_reactions_story ON reactions(story_id, kind);

CREATE TABLE IF NOT EXISTS trends (
    id INTEGER PRIMARY KEY,
    geo TEXT NOT NULL,
    term TEXT NOT NULL,
    traffic TEXT DEFAULT '',
    picture TEXT DEFAULT '',
    news TEXT DEFAULT '[]',
    story_id INTEGER,
    started_at REAL NOT NULL,
    fetched_at REAL NOT NULL,
    UNIQUE(geo, term)
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    google_sub TEXT UNIQUE NOT NULL,
    email TEXT NOT NULL,
    name TEXT DEFAULT '',
    picture TEXT DEFAULT '',
    created_at REAL NOT NULL,
    settings TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS feedback (
    user_id INTEGER NOT NULL,
    story_id INTEGER NOT NULL,
    action TEXT NOT NULL,               -- save useful not_useful hide
    category TEXT DEFAULT '',
    created_at REAL NOT NULL,
    PRIMARY KEY (user_id, story_id, action)
);

CREATE TABLE IF NOT EXISTS topics (
    user_id INTEGER NOT NULL,
    topic TEXT NOT NULL,                -- a category key or a keyword
    mode TEXT NOT NULL,                 -- follow mute
    PRIMARY KEY (user_id, topic)
);

-- Anonymous push alerts: a device subscribes with its browser keys and the topics it muted.
CREATE TABLE IF NOT EXISTS push_devices (
    endpoint TEXT PRIMARY KEY,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    mute TEXT NOT NULL DEFAULT '[]',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS push_subs (
    endpoint TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS source_status (
    key TEXT PRIMARY KEY,
    last_ok REAL,
    last_error TEXT,
    last_error_at REAL,
    last_count INTEGER DEFAULT 0,
    total INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS kv (
    k TEXT PRIMARY KEY,
    v TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS story_fts USING fts5(title, body, tokenize='porter unicode61');
"""

_local = threading.local()


def conn() -> sqlite3.Connection:
    c = getattr(_local, "c", None)
    if c is None:
        c = sqlite3.connect(config.DB_PATH, timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA foreign_keys=OFF")
        c.execute("PRAGMA busy_timeout=30000")
        _local.c = c
    return c


@contextmanager
def tx():
    c = conn()
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise


def init() -> None:
    conn().executescript(SCHEMA)


def q(sql: str, args=()) -> list[sqlite3.Row]:
    return conn().execute(sql, args).fetchall()


def q1(sql: str, args=()):
    return conn().execute(sql, args).fetchone()


def ex(sql: str, args=()) -> sqlite3.Cursor:
    return conn().execute(sql, args)


def kv_get(k: str, default=None):
    r = q1("SELECT v FROM kv WHERE k=?", (k,))
    return json.loads(r["v"]) if r else default


def kv_set(k: str, v) -> None:
    ex("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, json.dumps(v)))


def source_ok(key: str, count: int) -> None:
    ex(
        "INSERT INTO source_status(key,last_ok,last_count,total) VALUES(?,?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET last_ok=excluded.last_ok, last_count=excluded.last_count, "
        "total=source_status.total+excluded.total",
        (key, time.time(), count, count),
    )


def source_err(key: str, err: str) -> None:
    ex(
        "INSERT INTO source_status(key,last_error,last_error_at) VALUES(?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET last_error=excluded.last_error, last_error_at=excluded.last_error_at",
        (key, redact(err)[:300], time.time()),
    )


def daily_counter(name: str, inc: int = 0) -> int:
    """A counter that resets at UTC midnight (used for API budgets)."""
    day = time.strftime("%Y-%m-%d", time.gmtime())
    k = f"counter:{name}:{day}"
    v = kv_get(k, 0) + inc
    if inc:
        kv_set(k, v)
    return v
