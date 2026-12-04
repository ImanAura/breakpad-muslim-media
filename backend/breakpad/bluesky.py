"""Bluesky Jetstream listener: "what people are saying" and a live spike signal.

The firehose carries ~30 posts/second. Each post is checked cheaply (language, reply, labels, NSFW words)
and then matched against the stories currently in the feed, either by a link to one of the story's
articles or by shared names. Name matches are confirmed with embedding similarity before being stored.
Unmatched posts are never stored. Bluesky never creates a story.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import defaultdict

import numpy as np
import websockets

from . import config, db
from .embed import embed, from_blob
from .sources import client
from .text import COMMON_ENTITIES, NSFW, anchor_terms, clip, tokens, url_key

log = logging.getLogger("breakpad.bluesky")

touched: set[int] = set()          # stories that got new posts (read and cleared by the scheduler)
stats = {"connected": False, "seen": 0, "candidates": 0, "stored": 0, "since": 0.0}

_index_terms: dict[str, set[int]] = {}
_index_links: dict[str, int] = {}
_centroids: dict[int, np.ndarray] = {}
_story_terms: dict[int, set[str]] = {}
_queue: list[tuple[int, str, str, str, float]] = []   # (story_id, text, did, rkey, ts) awaiting confirmation
_COMMON = COMMON_ENTITIES


def rebuild_index() -> None:
    rows = db.q("SELECT id, centroid FROM stories WHERE visible=1 AND score>=4.5 AND heat_at>? AND is_job=0 "
                "ORDER BY rank DESC LIMIT 250", (time.time() - 36 * 3600,))
    terms: dict[str, set[int]] = defaultdict(set)
    links: dict[str, int] = {}
    cents: dict[int, np.ndarray] = {}
    story_terms: dict[int, set[str]] = {}
    for r in rows:
        sid = r["id"]
        c = from_blob(r["centroid"])
        if c is None:
            continue
        cents[sid] = c
        st: set[str] = set()
        for it in db.q("SELECT title, url, kind FROM items WHERE story_id=? LIMIT 30", (sid,)):
            st |= anchor_terms(it["title"])
            if "news.google.com" not in it["url"]:
                links[url_key(it["url"])] = sid
        st = {t for t in st if t not in _COMMON}
        story_terms[sid] = st
        for t in st:
            terms[t].add(sid)
    # A term used by many stories identifies none of them.
    terms = {t: s for t, s in terms.items() if len(s) <= 3}
    global _index_terms, _index_links, _centroids, _story_terms
    _index_terms, _index_links, _centroids, _story_terms = terms, links, cents, story_terms


def _links(rec: dict) -> list[str]:
    out = []
    emb = rec.get("embed") or {}
    ext = emb.get("external") or (emb.get("media") or {}).get("external") or {}
    if ext.get("uri"):
        out.append(ext["uri"])
    for f in rec.get("facets") or []:
        for feat in f.get("features") or []:
            if feat.get("$type") == "app.bsky.richtext.facet#link" and feat.get("uri"):
                out.append(feat["uri"])
    return out


def _store(sid: int, text: str, did: str, rkey: str, ts: float, weight: float) -> None:
    n = db.q1("SELECT COUNT(*) n FROM reactions WHERE story_id=? AND kind='bsky_post'", (sid,))["n"]
    if n >= 400:
        return
    cur = db.ex(
        "INSERT OR IGNORE INTO reactions(story_id,ukey,kind,author_id,text,url,weight,created_at) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (sid, f"bsky:{did}/{rkey}", "bsky_post", did, clip(text, 500),
         f"https://bsky.app/profile/{did}/post/{rkey}", weight, ts),
    )
    if cur.rowcount:
        touched.add(sid)
        stats["stored"] += 1


def handle(msg: dict) -> None:
    if msg.get("kind") != "commit":
        return
    cm = msg.get("commit") or {}
    if cm.get("operation") != "create" or cm.get("collection") != "app.bsky.feed.post":
        return
    rec = cm.get("record") or {}
    stats["seen"] += 1
    langs = rec.get("langs") or []
    if "en" not in langs or rec.get("reply") or rec.get("labels"):
        return
    text = (rec.get("text") or "").strip()
    if len(text) < 50 or NSFW.search(text):
        return
    did, rkey = msg.get("did", ""), cm.get("rkey", "")
    ts = msg.get("time_us", time.time() * 1e6) / 1e6
    for link in _links(rec):
        sid = _index_links.get(url_key(link))
        if sid:
            _store(sid, text, did, rkey, ts, 2.0)
            return
    toks = set(tokens(text))
    hits: dict[int, int] = defaultdict(int)
    for t in toks:
        for sid in _index_terms.get(t, ()):
            hits[sid] += 1
    if not hits:
        return
    sid, n = max(hits.items(), key=lambda kv: kv[1])
    if n >= 2 and len(_queue) < 2000:
        stats["candidates"] += 1
        _queue.append((sid, text, did, rkey, ts))


async def confirm_loop() -> None:
    """Confirm name matches with embedding similarity, in batches."""
    while True:
        await asyncio.sleep(15)
        if not _queue:
            continue
        batch = _queue[:256]
        del _queue[:256]
        try:
            vecs = await asyncio.to_thread(embed, [b[1] for b in batch])
            for (sid, text, did, rkey, ts), v in zip(batch, vecs):
                c = _centroids.get(sid)
                if c is None:
                    continue
                sim = float(v @ c)
                if sim >= 0.5:
                    _store(sid, text, did, rkey, ts, sim)
        except Exception:
            log.exception("bluesky confirm failed")


async def resolve_loop() -> None:
    """Fill in display names and avatars for stored posts (public API, no login)."""
    while True:
        await asyncio.sleep(30)
        try:
            rows = db.q("SELECT DISTINCT author_id FROM reactions WHERE kind='bsky_post' AND author='' LIMIT 25")
            dids = [r["author_id"] for r in rows]
            if not dids:
                continue
            r = await client().get("https://public.api.bsky.app/xrpc/app.bsky.actor.getProfiles",
                                   params=[("actors", d) for d in dids])
            found = set()
            if r.status_code == 200:
                for p in r.json().get("profiles", []):
                    found.add(p["did"])
                    db.ex("UPDATE reactions SET author=?, avatar=?, url=REPLACE(url, ?, ?) WHERE author_id=?",
                          (p.get("displayName") or p.get("handle", ""), p.get("avatar", ""),
                           f"/profile/{p['did']}/", f"/profile/{p.get('handle', p['did'])}/", p["did"]))
                    db.ex("UPDATE reactions SET author_id=? WHERE author_id=?", (p.get("handle", p["did"]), p["did"]))
            for d in set(dids) - found:  # deleted or suspended accounts
                db.ex("DELETE FROM reactions WHERE author_id=? AND kind='bsky_post'", (d,))
        except Exception:
            log.exception("bluesky resolve failed")


async def index_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(rebuild_index)
        except Exception:
            log.exception("bluesky index failed")
        await asyncio.sleep(120)


async def run() -> None:
    if not config.BLUESKY_ENABLED:
        return
    asyncio.create_task(index_loop())
    asyncio.create_task(confirm_loop())
    asyncio.create_task(resolve_loop())
    backoff = 2
    cursor = None
    while True:
        url = config.JETSTREAM_URL + (f"&cursor={cursor}" if cursor else "")
        try:
            async with websockets.connect(url, max_size=2 ** 22, ping_interval=30, open_timeout=20,
                                          proxy=config.OUTBOUND_PROXY or None) as ws:
                stats["connected"] = True
                stats["since"] = time.time()
                backoff = 2
                log.info("jetstream connected")
                async for raw in ws:
                    try:
                        msg = json.loads(raw)
                    except ValueError:
                        continue
                    cursor = msg.get("time_us", cursor)
                    try:
                        handle(msg)
                    except Exception:
                        log.debug("bad post", exc_info=True)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("jetstream disconnected: %s", e)
        stats["connected"] = False
        if cursor:
            cursor = int(cursor) - 5_000_000  # replay the last 5 seconds after reconnecting
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 120)
