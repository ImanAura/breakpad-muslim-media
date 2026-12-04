"""HTTP API used by the PWA. Everything is public and the same for every visitor, so responses are cached
in memory and at Cloudflare's edge: thousands of readers cost the server almost nothing. Personal choices
(saved stories, muted topics) live on the reader's device."""
from __future__ import annotations

import asyncio
import json
import re
import time
import unicodedata
from collections import OrderedDict, defaultdict

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import config, db, geo, spiritual
from .catalog import (CATEGORIES, CATEGORY_LABELS, SOURCE_BY_KEY, SOURCES, SPIRIT, SPIRIT_FILTERS, TOPIC_LABELS,
                      TOPICS)
from .text import brainrot_penalty, host_of, is_matchup, is_tutorial

router = APIRouter(prefix="/api")


# ------------------------------------------------------------------ cache
class TTLCache:
    """Tiny in-process cache: identical requests within `ttl` seconds are served from memory."""

    def __init__(self, size: int = 3000):
        self.size = size
        self.data: OrderedDict[str, tuple[float, object]] = OrderedDict()

    def get(self, key: str):
        hit = self.data.get(key)
        if not hit:
            return None
        if hit[0] < time.time():
            self.data.pop(key, None)
            return None
        self.data.move_to_end(key)
        return hit[1]

    def put(self, key: str, value, ttl: float):
        self.data[key] = (time.time() + ttl, value)
        self.data.move_to_end(key)
        while len(self.data) > self.size:
            self.data.popitem(last=False)


CACHE = TTLCache()


def public(payload, max_age: int = 30, edge: int = 60) -> JSONResponse:
    """A response any visitor may share: browsers keep it briefly, Cloudflare a little longer, and both may
    serve a stale copy while a fresh one is fetched."""
    return JSONResponse(payload, headers={
        "Cache-Control": f"public, max-age={max_age}, s-maxage={edge}, stale-while-revalidate=300, stale-if-error=86400",
    })


def cached(key: str, ttl: float, build):
    hit = CACHE.get(key)
    if hit is None:
        hit = build()
        CACHE.put(key, hit, ttl)
    return hit


def csrf(request: Request):
    """Writes must carry a custom header: browsers cannot add it cross-site without a CORS preflight,
    which this server never grants, so forged requests from other sites fail."""
    if request.headers.get("x-breakpad") != "1":
        raise HTTPException(403, "missing request header")


# ------------------------------------------------------------------ helpers
def slug(title: str) -> str:
    t = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:80].rstrip("-") or "story"


def story_path(sid: int, title: str) -> str:
    return f"/story/{sid}/{slug(title)}"


def _why(sig: dict) -> list[str]:
    out = []
    n = sig.get("n_outlets", 0)
    rel = len(sig.get("related") or [])
    if n + rel >= 2:
        out.append(f"{n + rel} outlets")
    if sig.get("model_release"):
        out.insert(0, "New AI model")
    if sig.get("hn_points", 0) >= 100:
        out.append(f"{sig['hn_points']:,} on Hacker News")
    geos = [g for g in sig.get("trends", []) if g != "MASTODON"]
    if geos:
        out.append("Searched in " + ", ".join(geos[:3]))
    if "MASTODON" in sig.get("trends", []) or sig.get("bsky", 0) >= 5:
        out.append("Shared widely")
    if sig.get("yt_trending"):
        out.append("Trending on YouTube")
    if sig.get("stars", 0) >= 300:
        out.append(f"{sig['stars']:,} GitHub stars")
    if sig.get("official"):
        out.append("Official")
    return out[:3]


def _items_for(ids: list[int]) -> dict[int, list]:
    out: dict[int, list] = defaultdict(list)
    for chunk in range(0, len(ids), 500):
        part = ids[chunk:chunk + 500]
        marks = ",".join("?" * len(part))
        for r in db.q(f"SELECT id, story_id, source, family, outlet, kind, title, url, summary, image, published_at, "
                      f"meta, category FROM items WHERE story_id IN ({marks}) ORDER BY published_at", part):
            out[r["story_id"]].append(r)
    return out


def _counts(ids: list[int]) -> dict[int, dict]:
    out: dict[int, dict] = defaultdict(lambda: {"hn_comment": 0, "bsky_post": 0})
    if not ids:
        return out
    marks = ",".join("?" * len(ids))
    for r in db.q(f"SELECT story_id, kind, COUNT(*) n FROM reactions WHERE story_id IN ({marks}) GROUP BY story_id, kind",
                  ids):
        out[r["story_id"]][r["kind"]] = r["n"]
    return out


def _video(it) -> dict:
    m = json.loads(it["meta"] or "{}")
    return {"id": m.get("video_id"), "title": it["title"], "channel": it["outlet"], "url": it["url"],
            "platform": "YouTube", "short": bool(m.get("short")), "published_at": it["published_at"],
            "views": m.get("views", 0),
            "trending": m.get("trending", ""), "tutorial": bool(m.get("tutorial")) or is_tutorial(it["title"])}


def _trust(it) -> float:
    m = json.loads(it["meta"] or "{}")
    src = SOURCE_BY_KEY.get(it["source"])
    return float(m.get("trust", src.trust if src else 0.5))


def card(s, items: list, counts: dict) -> dict:
    sig = json.loads(s["signals"] or "{}")
    sources, seen = [], set()
    primary = None
    for it in sorted(items, key=lambda i: (-_trust(i), i["published_at"])):
        if it["kind"] in ("article", "job", "repo", "model") and it["outlet"] not in seen:
            seen.add(it["outlet"])
            sources.append({"name": it["outlet"], "url": it["url"], "host": host_of(it["url"]), "kind": it["kind"]})
        if it["title"] == s["title"] and primary is None:
            primary = it
    for it in items:
        if it["kind"] == "hn" and "Hacker News" not in seen:
            seen.add("Hacker News")
            m = json.loads(it["meta"] or "{}")
            sources.append({"name": "Hacker News", "url": m.get("discussion", it["url"]),
                            "host": "news.ycombinator.com", "kind": "hn"})
    primary = primary or items[0]
    videos = [it for it in items if it["kind"] == "video"]
    videos.sort(key=lambda v: (json.loads(v["meta"] or "{}").get("search", False), v["published_at"]))
    now = time.time()
    return {
        "id": s["id"], "path": story_path(s["id"], s["title"]), "title": s["title"], "summary": s["summary"] or "",
        "ai_summary": bool(s["ai_summary"]), "image": s["image"], "category": s["category"],
        "category_label": CATEGORY_LABELS.get(s["category"], s["category"]),
        "score": round(s["score"], 1), "first_seen": s["first_seen"],
        "last_at": sig.get("last_at") or s["updated_at"], "breaking": s["breaking_until"] > now,
        "is_job": bool(s["is_job"]), "url": primary["url"], "primary_outlet": primary["outlet"],
        "primary_host": host_of(primary["url"]), "primary_kind": primary["kind"],
        "sources": sources[:6], "n_sources": len(sources) + len(sig.get("related") or []),
        "video": _video(videos[0]) if videos else None, "video_led": primary["kind"] == "video",
        "n_videos": len(videos), "n_comments": counts.get("hn_comment", 0), "n_posts": counts.get("bsky_post", 0),
        "why": _why(sig), "news_tab": bool(s["news_tab"]),
    }


def _cards(rows) -> list[dict]:
    ids = [r["id"] for r in rows]
    items = _items_for(ids)
    counts = _counts(ids)
    return [card(r, items[r["id"]], counts[r["id"]]) for r in rows if items.get(r["id"])]


# ------------------------------------------------------------------ ordering
SORTS = ("top", "hot", "trending", "latest")


KINDS = ("all", "video", "article")
VIDEO_EDGE = 1.08  # a story with a video wins a near tie with a text-only story, never a clear gap


def _interleave(first: list, rest: list, take_first) -> list:
    """Merge two ranked lists: take_first(position) says whether a slot belongs to `first`."""
    out, a, b = [], 0, 0
    while a < len(first) or b < len(rest):
        if a < len(first) and (b >= len(rest) or take_first(len(out))):
            out.append(first[a]); a += 1
        else:
            out.append(rest[b]); b += 1
    return out


def _ordered_ids(tab: str, category: str | None, sort: str, sub: str | None = None, kind: str = "all",
                 cc: str | None = None) -> list[int]:
    where, args = ["visible=1"], []
    if tab == "news":
        where.append("news_tab=1 AND is_job=0")
    if category in CATEGORIES:
        where.append("category=?")
        args.append(category)
    elif category == "spirituality":
        cats = [SPIRIT_FILTERS[sub]] if sub in SPIRIT_FILTERS else SPIRIT
        where.append(f"category IN ({','.join('?' * len(cats))})")
        args += cats
    elif category == "country":
        rx = geo.country_rx(cc or "")
        if not rx:
            return []
        words = geo.COUNTRIES[cc][1]
        where.append("is_job=0 AND (" + " OR ".join(["title LIKE ? OR summary LIKE ?"] * len(words)) + ")")
        for w in words:
            args += [f"%{w}%", f"%{w}%"]
    elif tab == "general":
        # General is the best of everything: world news needs to be big; single-outlet items stay in News.
        where.append("is_job=0 AND score>=? AND (category!='world' OR score>=?)")
        args += [config.MIN_SCORE, config.GENERAL_WORLD_MIN]
    rows = db.q(f"SELECT id, category, score, rank, heat_at, spike, signals, title, summary, n_items FROM stories "
                f"WHERE {' AND '.join(where)} ORDER BY rank DESC LIMIT 600", args)
    now = time.time()
    sigs = {r["id"]: json.loads(r["signals"] or "{}") for r in rows}
    if category == "country":
        rows = [r for r in rows if rx.search(f"{r['title']} {r['summary'] or ''}")]
    if kind == "video":
        rows = [r for r in rows if sigs[r["id"]].get("videos")]
    elif kind == "article":
        # Something to read: any item that is not a video (an article, a Hacker News thread, a repo, a job).
        rows = [r for r in rows if (r["n_items"] or 0) > (sigs[r["id"]].get("videos") or 0)]
    edge = {r["id"]: VIDEO_EDGE if sigs[r["id"]].get("videos") else 1.0 for r in rows}

    if sort == "latest":
        rows = sorted(rows, key=lambda r: -(sigs[r["id"]].get("last_at") or r["heat_at"]))
    elif sort == "top":
        rows = sorted(rows, key=lambda r: -r["rank"] * edge[r["id"]])
    elif sort == "hot":
        # What is moving right now: importance still matters, but freshness decays in hours, not days.
        def hot(r):
            age = max(0.0, (now - (sigs[r["id"]].get("last_at") or r["heat_at"])) / 3600)
            return (r["score"] ** 1.6) * (0.5 ** (age / 5)) * (1 + 0.25 * r["spike"]) * edge[r["id"]]
        rows = sorted(rows, key=lambda r: -hot(r))
    elif sort == "trending":
        # Growing fast: new coverage in the last three hours and people searching or sharing it.
        def trend(r):
            g = sigs[r["id"]]
            social = 2.0 * bool(g.get("trends")) + 1.5 * bool(g.get("yt_trending")) + 0.3 * min(10, g.get("bsky_1h", 0))
            return (g.get("n_recent", 0) + social) * (0.6 + r["score"] / 10)
        rows = [r for r in rows if trend(r) >= 1.5]
        rows = sorted(rows, key=lambda r: -trend(r))
    if tab == "general" and not category and sort in ("top", "hot"):
        # General is not a world-news feed: at most every other card is world news, unless nothing else is left.
        world = [r for r in rows if r["category"] == "world"]
        other = [r for r in rows if r["category"] != "world"]
        pos = {r["id"]: i for i, r in enumerate(rows)}
        mixed, wi, oi = [], 0, 0
        while wi < len(world) or oi < len(other):
            recent = sum(1 for r in mixed[-3:] if r["category"] == "world")
            take_world = wi < len(world) and (oi >= len(other) or (pos[world[wi]["id"]] < pos[other[oi]["id"]] and recent < 2))
            if take_world:
                mixed.append(world[wi]); wi += 1
            else:
                mixed.append(other[oi]); oi += 1
        rows = mixed
    ids = [r["id"] for r in rows]
    if category == "spirituality" and sub not in SPIRIT_FILTERS and sort != "latest":
        # Muslim priority: Islam leads and holds two of every three places; mind and universe fill the third.
        isl = [r["id"] for r in rows if r["category"] == "islamic"]
        rest = [r["id"] for r in rows if r["category"] != "islamic"]
        ids = _interleave(isl, rest, lambda p: p % 3 != 2)
    # Islam keeps a place near the top of General (Top): one story at position 3, then every 8 cards.
    if sort == "top" and tab == "general" and not category and kind != "video":
        isl = [r["id"] for r in rows if r["category"] == "islamic"]
        rest = [r["id"] for r in rows if r["category"] != "islamic"]
        ids = _interleave(isl, rest, lambda p: p == 2 or (p > 2 and (p - 2) % 8 == 0))
    return ids


def _rows_by_ids(ids: list[int]) -> list:
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    by = {r["id"]: r for r in db.q(f"SELECT * FROM stories WHERE id IN ({marks})", ids)}
    return [by[i] for i in ids if i in by]


def feed_page(tab: str, category: str | None, sort: str, offset: int, limit: int, sub: str | None = None,
              kind: str = "all", cc: str | None = None) -> dict:
    sub = sub if category == "spirituality" and sub in SPIRIT_FILTERS else None
    cc = cc if category == "country" else None
    k = f"{tab}:{category}:{sort}:{sub}:{kind}:{cc}"

    def build():
        ids = cached(f"ids:{k}", 60, lambda: _ordered_ids(tab, category, sort, sub, kind, cc))
        page = ids[offset:offset + limit]
        return {"stories": _cards(_rows_by_ids(page)),
                "next": offset + limit if offset + limit < len(ids) else None,
                "total": len(ids), "generated_at": time.time()}

    return cached(f"feed:{k}:{offset}:{limit}", 45, build)


# ------------------------------------------------------------------ routes
@router.get("/config")
def get_config():
    return public(cached("config", 300, lambda: {
        "categories": [{"key": c, "label": TOPIC_LABELS[c]} for c in TOPICS],
        "spirit_filters": [{"key": "", "label": "All (Islam first)"}] + [
            {"key": f, "label": CATEGORY_LABELS[c]} for f, c in SPIRIT_FILTERS.items()],
        "sorts": list(SORTS),
    }), 300, 600)


@router.get("/feed")
def feed(tab: str = Query("general", pattern="^(general|news)$"),
         category: str | None = Query(None, max_length=20),
         sort: str = Query("top", pattern="^(top|hot|trending|latest)$"),
         offset: int = Query(0, ge=0, le=600), limit: int = Query(20, ge=1, le=30),
         f: str | None = Query(None, max_length=10), type: str = Query("all", pattern="^(all|video|article)$"),
         cc: str | None = Query(None, max_length=2)):
    # Old app versions still ask for category=islamic|philosophy: those stay valid.
    category = category if category in CATEGORIES or category in TOPICS else None
    cc = geo.normalize(cc)
    if category == "country" and cc not in geo.COUNTRIES:
        return public({"stories": [], "next": None, "total": 0, "generated_at": time.time()})
    return public(feed_page(tab, category, sort, offset, limit, f, type, cc))


@router.get("/geo")
def get_geo(request: Request):
    """The visitor's place from their internet connection (IP address, via Cloudflare), used by the app to pick
    country, currency, Pulse region and prayer times. Never cached anywhere: it differs per visitor."""
    # The server listens on 127.0.0.1 only, so with TRUST_PROXY every request came through the local Cloudflare
    # tunnel (uvicorn has already swapped the loopback peer for the visitor's address).
    trusted = config.TRUST_PROXY and request.headers.get("cf-ray")
    out = geo.locate(request.headers if trusted else {})
    return JSONResponse(out, headers={"Cache-Control": "private, no-store", "Vary": "*"})


@router.get("/cards")
def cards(ids: str = Query(..., max_length=1200)):
    """Fresh cards for stories saved on the device."""
    wanted = [int(x) for x in re.findall(r"\d{1,9}", ids)][:100]
    return public({"stories": _cards(_rows_by_ids(wanted))}, 60, 120)


def _story(sid: int) -> dict | None:
    s = db.q1("SELECT * FROM stories WHERE id=?", (sid,))
    if not s:
        return None
    items = _items_for([sid])[sid]
    if not items:
        return None
    c = card(s, items, _counts([sid])[sid])
    articles, discussions, videos, tutorials, resources = [], [], [], [], []
    for it in sorted(items, key=lambda i: (-_trust(i), i["published_at"])):
        m = json.loads(it["meta"] or "{}")
        if it["kind"] in ("article", "job"):
            articles.append({"outlet": it["outlet"], "title": it["title"], "url": it["url"], "summary": it["summary"],
                             "published_at": it["published_at"], "via": m.get("via", ""), "host": host_of(it["url"])})
        elif it["kind"] == "hn":
            discussions.append({"title": it["title"], "url": m.get("discussion", it["url"]), "link": it["url"],
                                "points": m.get("points", 0), "comments": m.get("comments", 0),
                                "published_at": it["published_at"]})
        elif it["kind"] == "video":
            v = _video(it)
            (tutorials if v["tutorial"] else videos).append(v)
        elif it["kind"] in ("repo", "model"):
            resources.append({"title": it["title"], "url": it["url"], "outlet": it["outlet"],
                              "stars": m.get("stars"), "likes": m.get("likes"), "summary": it["summary"]})
    comments = [dict(r) for r in db.q(
        "SELECT author, text, url, created_at FROM reactions WHERE story_id=? AND kind='hn_comment' "
        "ORDER BY weight DESC LIMIT 8", (sid,))]
    posts = [dict(r) for r in db.q(
        "SELECT author, author_id, avatar, text, url, created_at FROM reactions WHERE story_id=? AND kind='bsky_post' "
        "AND author!='' ORDER BY weight DESC, created_at DESC LIMIT 12", (sid,))]
    trends = [dict(r) for r in db.q("SELECT geo, term, traffic FROM trends WHERE story_id=?", (sid,))]
    sig = json.loads(s["signals"] or "{}")
    return {**c, "articles": articles, "discussions": discussions, "videos": videos, "tutorials": tutorials,
            "resources": resources, "comments": comments, "posts": posts, "trends": trends,
            "related_outlets": sig.get("related", []), "visible": bool(s["visible"]), "timeline": [
                {"t": it["published_at"], "outlet": it["outlet"], "title": it["title"], "kind": it["kind"],
                 "url": it["url"]} for it in sorted(items, key=lambda i: -i["published_at"])[:15]]}


def story_data(sid: int) -> dict | None:
    if sid <= 0 or sid > 10 ** 9:
        return None
    return cached(f"story:{sid}", 60, lambda: _story(sid))


@router.get("/story/{sid}")
def story(sid: int):
    d = story_data(sid)
    if d is None:
        raise HTTPException(404, "Story not found")
    return public(d)


@router.get("/catchup")
def catchup():
    def build():
        since = time.time() - 24 * 3600
        rows = db.q("SELECT * FROM stories WHERE visible=1 AND is_job=0 AND score>=? AND first_seen>? "
                    "ORDER BY score DESC, rank DESC LIMIT 15", (config.MIN_SCORE, since))
        return {"stories": _cards(rows), "since": since}
    return public(cached("catchup", 120, build), 60, 120)


# Bangla sports and film words: Google Trends BD headlines are mostly Bangla, which the English filter cannot read.
_BN_LIGHT = re.compile(unicodedata.normalize("NFC", "সেঞ্চুরি|উইকেট|ক্রিকেট|ফুটবল|টেস্টে|ওয়ানডে|টি-টোয়েন্টি|ম্যাচ|ব্যাটিং|বোলিং|গোলে|সিনেমা|ছবির|"
                                                    "সিনেদুনিয়া|চলচ্চিত্র|নায়িকা|নায়ক|অভিনেত্রী|অভিনেতা|তারকা|প্রযোজক|বলিউড|ঢালিউড|"
                                                    "century|wicket|innings|bollywood|actress"))


def _trends():
    rows = db.q("SELECT geo, term, traffic, picture, news, story_id, started_at FROM trends WHERE fetched_at>? "
                "ORDER BY geo='BD' DESC, started_at DESC", (time.time() - 3 * 3600,))
    out = []
    for r in rows:
        news = json.loads(r["news"] or "[]")
        heads = " ".join(n.get("title", "") for n in news[:3])
        if (is_matchup(r["term"]) or brainrot_penalty(r["term"], heads[:200]) >= 2
                or sum(1 for n in news[:3] if _BN_LIGHT.search(unicodedata.normalize("NFC", n.get("title", "")))) >= 2):
            continue  # sports fixtures and gossip are searched a lot but are not what Breakpad is for
        path = None
        if r["story_id"]:
            s = db.q1("SELECT title FROM stories WHERE id=? AND visible=1", (r["story_id"],))
            path = story_path(r["story_id"], s["title"]) if s else None
        out.append({"geo": r["geo"], "term": r["term"], "traffic": r["traffic"], "picture": r["picture"],
                    "news": news[:3], "story_path": path, "started_at": r["started_at"]})
    return {"trends": out}


@router.get("/trends")
def trends():
    return public(cached("trends", 120, _trends), 60, 180)


# ------------------------------------------------------------------ markets
MARKET_SYMBOLS = [("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq"), ("^DJI", "Dow Jones"), ("GC=F", "Gold"),
                  ("BZ=F", "Brent oil")]


async def _fetch_markets() -> dict:
    from .sources import client
    out, errors = [], []
    try:
        r = await client().get("https://query2.finance.yahoo.com/v7/finance/spark",
                               params={"symbols": ",".join(s for s, _ in MARKET_SYMBOLS), "range": "1d",
                                       "interval": "1d"}, timeout=15)
        r.raise_for_status()
        data = {x["symbol"]: x for x in (r.json().get("spark") or {}).get("result") or []}
        for sym, label in MARKET_SYMBOLS:
            meta = ((data.get(sym) or {}).get("response") or [{}])[0].get("meta") or {}
            price, prev = meta.get("regularMarketPrice"), meta.get("chartPreviousClose") or meta.get("previousClose")
            if price and prev:
                out.append({"key": sym, "label": label, "value": round(price, 2),
                            "unit": "$" if sym in ("GC=F", "BZ=F") else "",
                            "change": round((price - prev) / prev * 100, 2), "source": "Yahoo Finance"})
    except Exception as e:  # noqa: BLE001
        errors.append(f"indices: {type(e).__name__}")
    try:
        r = await client().get("https://api.coingecko.com/api/v3/simple/price",
                               params={"ids": "bitcoin,ethereum", "vs_currencies": "usd", "include_24hr_change": "true"},
                               timeout=15)
        r.raise_for_status()
        j = r.json()
        for cid, label in (("bitcoin", "Bitcoin"), ("ethereum", "Ethereum")):
            if cid in j:
                out.append({"key": cid, "label": label, "value": round(j[cid]["usd"]), "unit": "$",
                            "change": round(j[cid].get("usd_24h_change") or 0, 2), "source": "CoinGecko"})
    except Exception as e:  # noqa: BLE001
        errors.append(f"crypto: {type(e).__name__}")
    try:
        r = await client().get("https://open.er-api.com/v6/latest/USD", timeout=15)
        r.raise_for_status()
        rates = r.json().get("rates") or {}
        if rates.get("BDT"):
            out.append({"key": "USDBDT", "label": "USD → BDT", "value": round(rates["BDT"], 2), "unit": "৳",
                        "change": None, "source": "ExchangeRate-API"})
        if rates.get("EUR"):
            out.append({"key": "EURUSD", "label": "EUR → USD", "value": round(1 / rates["EUR"], 4), "unit": "$",
                        "change": None, "source": "ExchangeRate-API"})
        # The app shows the visitor's own currency against the dollar, picked on the device.
        fx = {c: round(float(v), 4) for c, v in rates.items() if re.fullmatch(r"[A-Z]{3}", c) and v}
    except Exception as e:  # noqa: BLE001
        fx = {}
        errors.append(f"fx: {type(e).__name__}")
    return {"markets": out, "fx": fx, "updated_at": time.time(), "errors": errors}


_markets_lock = asyncio.Lock()


@router.get("/markets")
async def markets():
    hit = CACHE.get("markets")
    if hit is None:
        async with _markets_lock:
            hit = CACHE.get("markets")
            if hit is None:
                hit = await _fetch_markets()
                CACHE.put("markets", hit, 300 if hit["markets"] else 60)
    return public(hit, 120, 300)


# ------------------------------------------------------------------ search, faith, status
@router.get("/search")
def search(q: str = Query(..., min_length=2, max_length=100)):
    words = re.findall(r"[\w\-]+", q)[:8]
    if not words:
        return public({"stories": []})

    def build():
        fts = " ".join('"' + w.replace('"', "") + '"' for w in words)
        ids = [r["rowid"] for r in db.q("SELECT rowid FROM story_fts WHERE story_fts MATCH ? ORDER BY rank LIMIT 60",
                                        (fts,))]
        if not ids:
            return {"stories": []}
        marks = ",".join("?" * len(ids))
        rows = db.q(f"SELECT * FROM stories WHERE id IN ({marks}) AND score>=3", ids)
        rows.sort(key=lambda r: (-(r["visible"]), -r["score"] * (0.5 ** ((time.time() - r["heat_at"]) / 86400 / 3))))
        return {"stories": _cards(rows[:30])}

    return public(cached("search:" + " ".join(w.lower() for w in words), 120, build), 60, 120)


@router.get("/spiritual")
async def get_spiritual(city: str = Query("Dhaka", max_length=60), country: str = Query("Bangladesh", max_length=60),
                        method: int = Query(1, ge=0, le=23), school: int = Query(1, ge=0, le=1),
                        date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
                        lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180),
                        tz: str | None = Query(None, max_length=40, pattern=r"^[A-Za-z_]+(/[A-Za-z0-9_+\-]+){0,2}$")):
    if not re.fullmatch(r"[\w .,'\-]{1,60}", city) or not re.fullmatch(r"[\w .,'\-]{1,60}", country):
        raise HTTPException(400, "Invalid place name")
    if (lat is None) != (lon is None):
        raise HTTPException(400, "Give both lat and lon")
    if lat is not None:
        # About 10 km: enough for prayer times, and never a precise position in any cache or log.
        lat, lon = round(lat, 1), round(lon, 1)
    tz = tz if lat is not None else None  # only needed to work out times for coordinates if Aladhan is down
    key = f"spiritual:{city.lower()}:{country.lower()}:{method}:{school}:{date}:{lat}:{lon}:{tz}"
    hit = CACHE.get(key)
    if hit is None:
        hit = await spiritual.daily(city, country, method, school, date, lat, lon, tz)
        good = hit.get("timings") and not hit.get("stale_from") and not hit.get("computed")
        CACHE.put(key, hit, 900 if good else 120)
    if not hit.get("timings") or hit.get("stale_from") or hit.get("computed"):
        return public(hit, 60, 60)  # a failed or stand-in answer is retried soon, not kept at the edge for half an hour
    return public(hit, 600, 1800)


@router.get("/verse")
async def get_verse(i: int = Query(0, ge=0, le=9999)):
    """One verse from the reflection list, by its place in the list. The app picks a different one each visit."""
    n = len(spiritual.VERSES)
    try:
        ayah = await spiritual.verse(spiritual.VERSES[i % n])
    except Exception:
        raise HTTPException(503, "The Quran service is unavailable right now") from None
    return public({"ayah": ayah, "i": i % n, "count": n}, 86400, 86400)


@router.get("/status")
def status():
    """Which sources are working, by name only: the Settings page lists them. No times, counts or error details,
    which would tell an outsider how and when the server works."""
    def build():
        st = {r["key"]: dict(r) for r in db.q("SELECT key, last_ok, last_error_at FROM source_status")}
        groups: dict[str, list] = defaultdict(list)
        for s in SOURCES:
            r = st.get(s.key, {})
            ok = bool(r.get("last_ok")) and (not r.get("last_error_at") or r["last_ok"] >= r["last_error_at"])
            groups[s.kind if s.kind in ("youtube", "trends") else s.category].append({"name": s.name, "ok": ok})
        return {"sources": groups}
    return public(cached("status", 120, build), 60, 120)


# ------------------------------------------------------------------ push alerts: removed
# Breakpad sends no notifications. Devices that subscribed earlier call this once to forget their subscription.
class PushEnd(BaseModel):
    endpoint: str = Field(..., max_length=800)


@router.post("/push/remove")
def push_remove(body: PushEnd, request: Request):
    csrf(request)
    db.ex("DELETE FROM push_devices WHERE endpoint=?", (body.endpoint,))
    return {"ok": True}
