"""Make cards richer: article previews (og:image / description), top Hacker News comments, and
YouTube search for videos and tutorials about the biggest stories (only if YOUTUBE_API_KEY is set)."""
from __future__ import annotations

import asyncio
import datetime as dt
import html
import json
import logging
import re
import time

from . import config, db
from .embed import embed, from_blob
from .sources import client, hn_comments
from .text import STOP, clip, is_tutorial, safe_url, strip_html, tokens

log = logging.getLogger("breakpad.enrich")

_META = re.compile(r'<meta\s+[^>]*?(?:property|name)\s*=\s*["\']([^"\']+)["\'][^>]*?content\s*=\s*["\']([^"\']*)["\']',
                   re.I)
_META_REV = re.compile(r'<meta\s+[^>]*?content\s*=\s*["\']([^"\']*)["\'][^>]*?(?:property|name)\s*=\s*["\']([^"\']+)["\']',
                       re.I)


async def _preview(url: str) -> dict:
    try:
        async with client().stream("GET", url, timeout=8, headers={"Accept": "text/html"}) as r:
            if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
                return {}
            buf = b""
            async for chunk in r.aiter_bytes():
                buf += chunk
                if len(buf) > 300_000 or b"</head>" in buf:
                    break
    except Exception:
        return {}
    head = buf.decode("utf-8", "ignore")
    meta = {}
    for k, v in _META.findall(head):
        meta.setdefault(k.lower(), html.unescape(v))
    for v, k in _META_REV.findall(head):
        meta.setdefault(k.lower(), html.unescape(v))
    img = safe_url(meta.get("og:image") or meta.get("twitter:image") or "")
    desc = strip_html(meta.get("og:description") or meta.get("description") or meta.get("twitter:description") or "")
    return {"image": img, "summary": clip(desc, 400) if len(desc) > 50 else ""}


async def previews(limit: int = 12) -> set[int]:
    rows = db.q("SELECT id, image, summary FROM stories WHERE visible=1 AND enriched=0 AND score>=4.5 "
                "ORDER BY rank DESC LIMIT ?", (limit,))
    touched: set[int] = set()
    sem = asyncio.Semaphore(4)

    async def one(s):
        async with sem:
            items = db.q("SELECT url, kind, image, summary FROM items WHERE story_id=? AND kind IN ('article','hn','repo') "
                         "ORDER BY published_at", (s["id"],))
            need_img = not s["image"] and not any(i["image"] for i in items)
            need_sum = not any(i["summary"] and len(i["summary"]) > 60 for i in items)
            got = {}
            if need_img or need_sum:
                for i in items:
                    if "news.google.com" in i["url"] or "news.ycombinator.com" in i["url"]:
                        continue
                    got = await _preview(i["url"])
                    if got.get("image") or got.get("summary"):
                        break
            db.ex("UPDATE stories SET enriched=1, image=CASE WHEN image='' THEN ? ELSE image END, "
                  "summary=CASE WHEN summary='' THEN ? ELSE summary END WHERE id=?",
                  (got.get("image", "") if need_img else "", got.get("summary", "") if need_sum else "", s["id"]))
            touched.add(s["id"])

    await asyncio.gather(*[one(s) for s in rows])
    return touched


async def hn_discussions(limit: int = 15) -> None:
    """Top-ranked comments (Hacker News orders `kids` by rank) for HN posts in visible stories."""
    since = time.time() - 36 * 3600
    rows = db.q(
        "SELECT i.story_id, i.meta FROM items i JOIN stories s ON s.id=i.story_id WHERE i.kind='hn' AND s.visible=1 "
        "AND s.heat_at>? ORDER BY s.rank DESC LIMIT ?", (since, limit * 2))
    best: dict[int, dict] = {}
    for r in rows:
        m = json.loads(r["meta"] or "{}")
        if m.get("comments", 0) >= 5 and m.get("points", 0) > best.get(r["story_id"], {}).get("points", -1):
            best[r["story_id"]] = m
    last = db.kv_get("hn_comments_at", {})
    now = time.time()
    for sid, m in list(best.items())[:limit]:
        if now - last.get(str(sid), 0) < 20 * 60:
            continue
        last[str(sid)] = now
        try:
            comments = await hn_comments(m.get("kids", []), limit=6)
        except Exception:
            continue
        for pos, c in enumerate(comments):
            db.ex("INSERT INTO reactions(story_id,ukey,kind,author,author_id,text,url,weight,created_at) "
                  "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(ukey) DO UPDATE SET weight=excluded.weight, text=excluded.text",
                  (sid, f"hn:c:{c['id']}", "hn_comment", c["by"], c["by"], c["text"],
                   f"https://news.ycombinator.com/item?id={c['id']}", 10 - pos, c["time"]))
    db.kv_set("hn_comments_at", {k: v for k, v in last.items() if now - v < 86400})


# ---------------------------------------------------------------- YouTube Data API search
def _query(title: str) -> str:
    words = [w for w in re.split(r"\s+", re.sub(r"[^\w\s\-\.]", " ", title)) if w and w.lower() not in STOP]
    return " ".join(words[:8])


async def youtube_search() -> set[int]:
    if not config.YOUTUBE_API_KEY:
        return set()
    touched: set[int] = set()
    now = time.time()
    rows = db.q("SELECT id, title, first_seen, centroid, yt_searched, signals FROM stories WHERE visible=1 AND score>=? "
                "AND yt_searched<2 AND heat_at>? ORDER BY rank DESC LIMIT 4",
                (config.YT_SEARCH_MIN_SCORE, now - 24 * 3600))
    for s in rows:
        if db.daily_counter("yt_search") >= config.YT_SEARCH_DAILY_LIMIT:
            break
        last = db.kv_get(f"yt_search_at:{s['id']}", 0)
        # First pass: reactions and explainers. Second pass, 4h later: tutorials.
        if s["yt_searched"] == 1 and now - last < 4 * 3600:
            continue
        tutorial = s["yt_searched"] == 1
        q = _query(s["title"]) + (" tutorial how to" if tutorial else "")
        params = {
            "part": "snippet", "type": "video", "q": q, "maxResults": 8, "order": "relevance",
            "relevanceLanguage": "en", "safeSearch": "strict",
            "publishedAfter": dt.datetime.fromtimestamp(s["first_seen"] - 86400, dt.timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ"),
            "videoDuration": "medium" if not tutorial else "any",
        }
        db.daily_counter("yt_search", 1)
        db.ex("UPDATE stories SET yt_searched=yt_searched+1 WHERE id=?", (s["id"],))
        db.kv_set(f"yt_search_at:{s['id']}", now)
        try:
            r = await client().get("https://www.googleapis.com/youtube/v3/search", params=params,
                                   headers={"x-goog-api-key": config.YOUTUBE_API_KEY})  # key never in the URL
            r.raise_for_status()
            results = r.json().get("items", [])
        except Exception as e:
            log.warning("youtube search failed: %s", e)
            db.kv_set("yt_last_error", {"at": now, "error": str(e)[:200]})
            continue
        vids = []
        for x in results:
            vid = (x.get("id") or {}).get("videoId")
            sn = x.get("snippet") or {}
            title = strip_html(sn.get("title", ""))
            if not vid or "#short" in title.lower() or sn.get("liveBroadcastContent") not in (None, "none"):
                continue
            vids.append((vid, title, sn))
        if not vids:
            continue
        centroid = from_blob(s["centroid"])
        vecs = await asyncio.to_thread(embed, [v[1] for v in vids])
        for (vid, title, sn), v in zip(vids, vecs):
            if centroid is not None and float(v @ centroid) < 0.45:
                continue  # not actually about this story
            ts = dt.datetime.fromisoformat(sn.get("publishedAt", "").replace("Z", "+00:00")).timestamp() \
                if sn.get("publishedAt") else now
            db.ex(
                "INSERT OR IGNORE INTO items(ukey,source,family,outlet,kind,title,url,summary,image,lang,category,"
                "published_at,fetched_at,meta,story_id,processed) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
                (f"yt:{vid}", "yt_search", "youtube", strip_html(sn.get("channelTitle", "YouTube")), "video", title,
                 f"https://www.youtube.com/watch?v={vid}", clip(strip_html(sn.get("description", "")), 300),
                 f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", "en", "tech", ts, now,
                 json.dumps({"video_id": vid, "channel": sn.get("channelTitle", ""), "seed": False,
                             "tutorial": tutorial or is_tutorial(title), "search": True}), s["id"]),
            )
            touched.add(s["id"])
    return touched
