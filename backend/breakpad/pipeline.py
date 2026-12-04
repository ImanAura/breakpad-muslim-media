"""Collect -> group into stories -> score -> rank.

Everything here is deterministic. AI scoring (llm.py) only refines stories that this pipeline already found,
so the feed works, and works fast, with no AI key at all.
"""
from __future__ import annotations

import json
import logging
import math
import re
import time
from collections import Counter, defaultdict

import numpy as np

from . import config, db
from .catalog import CATEGORIES, HALF_LIFE_HOURS, SOURCE_BY_KEY, SPIRIT
from .embed import embed, from_blob, to_blob
from .sources import RawItem
from .text import (COMMON_ENTITIES, MODEL_RELEASE, REPORTAGE_PREFIX, TOPIC_RX, anchor_terms, brainrot_penalty, clip,
                   topic_match)

log = logging.getLogger("breakpad.pipeline")

ARTICLE_FAMILIES = {"news", "blog", "jobs"}
EVERGREEN = {"islamic", "philosophy", "cosmos", "culture", "opportunity"}
# Topic pages: one trusted source of the topic itself is enough (General still needs MIN_SCORE).
TOPICAL = set(CATEGORIES) - {"world"}
UPDATABLE_KINDS = {"hn", "repo", "model", "video"}


def _src(key: str):
    return SOURCE_BY_KEY.get(key)


# ------------------------------------------------------------------ insert
def insert_items(items: list[RawItem]) -> tuple[int, set[int]]:
    """Insert new items. For items we already have, refresh live numbers (HN points, stars, views).
    Returns (number of new items, story ids whose numbers changed)."""
    new = 0
    touched: set[int] = set()
    now = time.time()
    with db.tx() as c:
        for it in items:
            meta = dict(it.meta)
            meta["seed"] = it.seed
            cur = c.execute(
                "INSERT INTO items(ukey,source,family,outlet,kind,title,url,summary,image,lang,category,published_at,"
                "fetched_at,meta) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(ukey) DO NOTHING",
                (it.ukey, it.source, it.family, it.outlet, it.kind, it.title, it.url, it.summary, it.image, it.lang,
                 it.category, it.published_at, now, json.dumps(meta)),
            )
            if cur.rowcount:
                new += 1
                continue
            if it.kind in UPDATABLE_KINDS:
                row = c.execute("SELECT id, story_id, processed, meta FROM items WHERE ukey=?", (it.ukey,)).fetchone()
                if not row:
                    continue
                old = json.loads(row["meta"] or "{}")
                # An HN post that was too small to start a story may have grown: give it another try.
                reprocess = row["story_id"] is None and it.seed and not old.get("seed")
                c.execute("UPDATE items SET meta=?, title=?, processed=CASE WHEN ? THEN 0 ELSE processed END WHERE id=?",
                          (json.dumps(meta), it.title, 1 if reprocess else 0, row["id"]))
                if row["story_id"]:
                    touched.add(row["story_id"])
    return new, touched


# ------------------------------------------------------------------ clustering
_WORD = re.compile(r"[A-Za-z][A-Za-z\-']+")


def lower_vocab() -> set[str]:
    """Words seen in lowercase in recent headlines. A capitalized word that also appears in lowercase
    ("Simulating", "Predicting") is an ordinary word in a title-case headline, not a name."""
    vocab: set[str] = set()
    for r in db.q("SELECT title FROM items WHERE published_at > ? AND source NOT LIKE 'yt_%'",
                  (time.time() - 7 * 86400,)):
        for w in _WORD.findall(r["title"]):
            if w.islower():
                vocab.add(w)
    return vocab


def names(title: str, vocab: set[str]) -> set[str]:
    return {a for a in anchor_terms(title) if a not in vocab or any(ch.isdigit() for ch in a)}


class StoryIndex:
    """Centroids and anchor terms of recent stories, held in memory for one processing run."""

    def __init__(self):
        self.vocab = lower_vocab()
        since = time.time() - 96 * 3600
        rows = db.q("SELECT id, centroid, n_items, updated_at, category FROM stories WHERE updated_at > ? "
                    "AND centroid IS NOT NULL AND is_job=0", (since,))
        self.ids: list[int] = []
        self.n: list[int] = []
        self.updated: list[float] = []
        vecs = []
        for r in rows:
            v = from_blob(r["centroid"])
            if v is None:
                continue
            self.ids.append(r["id"])
            self.n.append(r["n_items"])
            self.updated.append(r["updated_at"])
            vecs.append(v)
        self.C = np.array(vecs, dtype=np.float32) if vecs else np.zeros((0, 384), dtype=np.float32)
        self.pos = {sid: i for i, sid in enumerate(self.ids)}
        self.anchors: dict[int, set[str]] = defaultdict(set)
        self.links: dict[str, int] = {}
        if self.ids:
            marks = ",".join("?" * len(self.ids))
            for r in db.q(f"SELECT story_id, title, ukey, meta FROM items WHERE story_id IN ({marks})", self.ids):
                self.anchors[r["story_id"]] |= names(r["title"], self.vocab)
                self.links[r["ukey"]] = r["story_id"]
                lk = json.loads(r["meta"] or "{}").get("link_key")
                if lk:
                    self.links[lk] = r["story_id"]
        # How many stories use each anchor: a name only one or two stories mention ("CellGemma", "Eisenkot")
        # is strong evidence that two headlines are about the same thing.
        self.df: Counter = Counter()
        for a in self.anchors.values():
            self.df.update(a)

    def best(self, v: np.ndarray, anchors: set[str], kind: str, published: float) -> tuple[int | None, float]:
        if not self.ids:
            return None, 0.0
        sims = self.C @ v
        order = np.argsort(-sims)[:5]
        for j in order:
            sim = float(sims[j])
            sid = self.ids[j]
            if abs(published - self.updated[j]) > 60 * 3600:
                continue
            story_anchors = self.anchors.get(sid, set())
            common = anchors & story_anchors
            shared = len(common)
            rare = any(self.df.get(t, 0) <= 2 and len(t) >= 5 and t not in COMMON_ENTITIES for t in common)
            # Same template, different subject ("OpenAI and Salesforce..." vs "OpenAI and AWS..."):
            # both sides name something specific the other side does not.
            mine = {t for t in anchors - story_anchors if self.df.get(t, 0) <= 1 and t not in COMMON_ENTITIES}
            theirs = {t for t in story_anchors - anchors if self.df.get(t, 0) <= 1 and t not in COMMON_ENTITIES}
            # A long name only this one story uses ("cellgemma", "eisenkot") outweighs differing words.
            unique = any(self.df.get(t, 0) <= 1 and len(t) >= 6 and t not in COMMON_ENTITIES for t in common)
            conflict = bool(mine) and bool(theirs) and not unique
            delta = 0.0
            if rare:
                delta = -0.15
            elif shared >= 2:
                delta = -0.12
            elif shared == 1:
                delta = -0.07
            if conflict:  # distinct subjects on both sides override any shared-name bonus
                delta = max(delta, 0.0) + 0.08
            thr = config.CLUSTER_THRESHOLD + delta
            if kind == "video" and shared == 0:
                thr += 0.04  # video titles are loose; demand more without a shared name
            if sim >= thr:
                return sid, sim
        return None, float(sims[order[0]])

    def add(self, sid: int, v: np.ndarray, anchors: set[str], updated: float):
        self.ids.append(sid)
        self.n.append(1)
        self.updated.append(updated)
        self.C = np.vstack([self.C, v[None, :]]) if len(self.C) else v[None, :].copy()
        self.pos[sid] = len(self.ids) - 1
        self.anchors[sid] = set(anchors)
        self.df.update(anchors)

    def grow(self, sid: int, v: np.ndarray, anchors: set[str], updated: float):
        i = self.pos[sid]
        n = self.n[i]
        if n < 12:  # freeze the centroid once a story is well established, so it cannot drift
            c = self.C[i] * n + v
            self.C[i] = c / (np.linalg.norm(c) or 1)
        self.n[i] = n + 1
        self.updated[i] = max(self.updated[i], updated)
        self.df.update(anchors - self.anchors[sid])
        self.anchors[sid] |= anchors


def _embed_text(r) -> str:
    if r["kind"] == "model":
        meta = json.loads(r["meta"] or "{}")
        return f"{meta.get('model', r['title'])} {meta.get('task', '')} AI model".strip()
    return r["title"]


async def process() -> set[int]:
    """Group unprocessed items into stories. Returns ids of stories that changed."""
    import asyncio

    now = time.time()
    rows = db.q("SELECT id, title, kind, family, source, meta, published_at, emb, processed, ukey, category FROM items "
                "WHERE processed=0 OR (processed=2 AND published_at > ?) ORDER BY published_at", (now - 12 * 3600,))
    if not rows:
        return set()
    need = [r for r in rows if r["emb"] is None]
    vecs: dict[int, np.ndarray] = {}
    if need:
        arr = await asyncio.to_thread(embed, [_embed_text(r) for r in need])
        with db.tx() as c:
            for r, v in zip(need, arr):
                vecs[r["id"]] = v
                c.execute("UPDATE items SET emb=? WHERE id=?", (to_blob(v), r["id"]))
    for r in rows:
        if r["id"] not in vecs:
            vecs[r["id"]] = from_blob(r["emb"])

    idx = await asyncio.to_thread(StoryIndex)
    touched: set[int] = set()
    with db.tx() as c:
        for r in rows:
            v = vecs[r["id"]]
            meta = json.loads(r["meta"] or "{}")
            anchors = names(r["title"], idx.vocab)
            is_job = r["kind"] == "job"
            sid = None
            if not is_job:  # each job post is its own card; nothing merges into a job
                sid = idx.links.get(meta.get("link_key") or "") or idx.links.get(r["ukey"])
                if sid is None:
                    sid, _ = idx.best(v, anchors, r["kind"], r["published_at"])
            if sid is not None:
                c.execute("UPDATE items SET story_id=?, processed=1 WHERE id=?", (sid, r["id"]))
                if sid in idx.pos:
                    idx.grow(sid, v, anchors, max(r["published_at"], now - 3600))
                    c.execute("UPDATE stories SET centroid=?, updated_at=? WHERE id=?",
                              (to_blob(idx.C[idx.pos[sid]]), now, sid))
                touched.add(sid)
                idx.links[r["ukey"]] = sid
                continue
            if r["processed"] == 0 and meta.get("seed"):
                ts = min(r["published_at"], now)
                cur = c.execute(
                    "INSERT INTO stories(title,category,first_seen,updated_at,heat_at,centroid,n_items,is_job) "
                    "VALUES(?,?,?,?,?,?,1,?)",
                    (r["title"], r["category"], ts, now, max(ts, now - 6 * 3600), to_blob(v), int(is_job)),
                )
                sid = cur.lastrowid
                c.execute("UPDATE items SET story_id=?, processed=1 WHERE id=?", (sid, r["id"]))
                if not is_job:
                    idx.add(sid, v, anchors, now)
                idx.links[r["ukey"]] = sid
                touched.add(sid)
            else:
                c.execute("UPDATE items SET processed=2 WHERE id=?", (r["id"],))
    await match_trends(idx)
    return touched


async def match_trends(idx: StoryIndex | None = None) -> None:
    """Attach Google Trends searches to stories. Trends never create stories; they only add weight."""
    import asyncio

    rows = db.q("SELECT id, term, news FROM trends WHERE story_id IS NULL AND fetched_at > ?", (time.time() - 3 * 3600,))
    if not rows:
        return
    idx = idx or await asyncio.to_thread(StoryIndex)
    if not idx.ids:
        return
    texts, owners = [], []
    for r in rows:
        news = json.loads(r["news"] or "[]")
        for n in news[:3]:
            texts.append(n["title"])
            owners.append((r["id"], r["term"]))
    if not texts:
        return
    arr = await asyncio.to_thread(embed, texts)
    best: dict[int, tuple[int, float]] = {}
    for (tid, term), v, t in zip(owners, arr, texts):
        sid, sim = idx.best(v, names(t, idx.vocab) | names(term.title(), idx.vocab), "article", time.time())
        if sid is not None and sim > best.get(tid, (0, 0))[1]:
            best[tid] = (sid, sim)
    if best:
        with db.tx() as c:
            for tid, (sid, _) in best.items():
                c.execute("UPDATE trends SET story_id=? WHERE id=?", (sid, tid))


# ------------------------------------------------------------------ scoring
def _log_bonus(x: float, start: float, per_decade: float, cap: float) -> float:
    if x <= 0:
        return 0.0
    return max(0.0, min(cap, (math.log10(x) - start) * per_decade))


def _representative(articles: list, centroid):
    """The headline to show: among the most trusted outlets, the one closest to the story's centre,
    skipping 'Watch:' / 'Live:' style titles when there is a choice."""
    if not articles:
        return None
    top = max(t for t, _ in articles)
    pool = [it for t, it in articles if t >= top - 0.05]
    plain = [it for it in pool if not REPORTAGE_PREFIX.match(it["title"])] or pool
    if centroid is None or len(plain) == 1:
        return plain[0]

    def closeness(it):
        v = from_blob(it["emb"])
        return float(v @ centroid) if v is not None else 0.0

    return max(plain, key=closeness)


# Journal feeds (Nature, etc.) start every summary with "Nature, Published online: 02 December 2026; doi:10.1038/…".
_JOURNAL_PREFIX = re.compile(r"^[\w .&-]{2,60}, Published online: [^;]{4,40};\s*doi:\S+\s*", re.I)


def recompute(story_ids: set[int] | list[int]) -> list[int]:
    """Recompute signals, importance and rank. Returns ids that just crossed the notification bar."""
    now = time.time()
    alerts: list[int] = []
    for sid in story_ids:
        s = db.q1("SELECT * FROM stories WHERE id=?", (sid,))
        if not s:
            continue
        items = db.q("SELECT * FROM items WHERE story_id=? ORDER BY published_at", (sid,))
        if not items:
            db.ex("UPDATE stories SET visible=0 WHERE id=?", (sid,))
            continue
        outlets: dict[str, float] = {}
        families: set[str] = set()
        related: set[str] = set()
        cat_votes: Counter = Counter()
        base = 0.0
        official = False
        news_tab = False
        hn_points = hn_comments = 0
        hn_url = ""
        views = stars = likes = 0
        videos = 0
        yt_trending: set[str] = set()
        last_at = 0.0
        n_recent = 0
        recent_families: set[str] = set()
        recent_outlets = 0
        articles: list = []
        for it in items:
            src = _src(it["source"])
            meta = json.loads(it["meta"] or "{}")
            trust = float(meta.get("trust", src.trust if src else 0.5))
            fam = it["family"]
            families.add(fam)
            last_at = max(last_at, min(it["published_at"], now))
            if now - it["published_at"] < 3 * 3600:
                n_recent += 1
            if now - it["published_at"] < 90 * 60:  # publish time only: on first start everything was "fetched" now
                recent_families.add(fam)
            if src:
                # A Short or an off-topic post from a mixed source starts lower than the source's usual piece.
                base = max(base, src.base - float(meta.get("offtopic") or 0) - (0.5 if meta.get("short") else 0))
                official = official or src.official
                if src.news_tab and src.kind != "gnews":  # Google News items decide per outlet (meta.news_tab)
                    news_tab = True
            if meta.get("news_tab"):
                news_tab = True
            if fam in ARTICLE_FAMILIES:
                if it["outlet"] not in outlets:
                    outlets[it["outlet"]] = trust
                    if now - it["published_at"] < 2 * 3600:
                        recent_outlets += 1
                else:
                    outlets[it["outlet"]] = max(outlets[it["outlet"]], trust)
                related.update(meta.get("related", []))
                articles.append((trust, it))
            cat_votes[it["category"]] += trust * (1.5 if fam in ARTICLE_FAMILIES else 1.0)
            if it["kind"] == "hn":
                if meta.get("points", 0) > hn_points:
                    hn_points = meta.get("points", 0)
                    hn_comments = meta.get("comments", 0)
                    hn_url = meta.get("discussion", "")
            elif it["kind"] == "video":
                videos += 1
                views = max(views, int(meta.get("views") or 0))
                if meta.get("trending"):
                    yt_trending.add(meta["trending"])
            elif it["kind"] == "repo":
                stars = max(stars, int(meta.get("stars") or 0))
            elif it["kind"] == "model":
                likes = max(likes, int(meta.get("likes") or 0))

        related -= set(outlets)
        best_article = _representative(articles, from_blob(s["centroid"]))
        trends = db.q("SELECT geo, term FROM trends WHERE story_id=?", (sid,))
        if trends:
            families.add("trends")
        bsky_total = db.q1("SELECT COUNT(*) n FROM reactions WHERE story_id=? AND kind='bsky_post'", (sid,))["n"]
        bsky_1h = db.q1("SELECT COUNT(*) n FROM reactions WHERE story_id=? AND kind='bsky_post' AND created_at>?",
                        (sid, now - 3600))["n"]
        if bsky_total >= 3:
            families.add("bluesky")
        if bsky_1h >= 3:
            recent_families.add("bluesky")

        # --- deterministic importance (1..10) -----------------------------------
        # One outlet adds nothing: importance comes from independent outlets agreeing.
        # 2 outlets ≈ +2.2, 4 ≈ +4.4, 8 ≈ +6.6. Outlets Google News groups under the same story count half each.
        breadth = sum(outlets.values()) + min(3.0, 0.5 * len(related))
        imp = base + 2.2 * math.log2(breadth) if breadth > 1 else base
        imp += _log_bonus(hn_points, 1.5, 2.2, 3.5)          # 100 pts ≈ +1.1, 300 ≈ +2.1, 1000 ≈ +3.3
        imp += _log_bonus(hn_comments, 2.0, 0.8, 0.8)
        imp += min(1.5, math.log2(1 + bsky_total) / 3) if bsky_total else 0
        search_geos = {t["geo"] for t in trends if t["geo"] != "MASTODON"}
        imp += (1.0 + 0.5 * ("BD" in search_geos)) if search_geos else 0
        imp += 0.75 if any(t["geo"] == "MASTODON" for t in trends) else 0
        imp += min(1.0, 0.5 * len(yt_trending))
        imp += min(1.0, 0.35 * videos)
        imp += _log_bonus(views, 4.5, 0.7, 1.0)                # 300k views ≈ +0.6, 3M ≈ +1
        imp += _log_bonus(stars, 2.0, 1.0, 2.0)
        imp += _log_bonus(likes, 1.5, 1.0, 2.5)
        if official and (len(outlets) > 1 or hn_points >= 50):
            imp += 0.5  # a first-hand announcement that others picked up
        model_release = any(MODEL_RELEASE.search(it["title"]) for it in items if it["kind"] != "video")
        if model_release:
            imp += 2.0  # a new frontier-model version: surface it fast, AI scoring refines later
        title_item = best_article or items[0]
        penalty = brainrot_penalty(title_item["title"], title_item["summary"] or "")
        imp -= penalty
        prov = max(1.0, min(10.0, imp))

        voted = cat_votes.most_common(1)[0][0] if cat_votes else s["category"]
        ai_cat = s["ai_category"]
        text = f"{title_item['title']} {title_item['summary'] or ''}"
        if ai_cat in TOPIC_RX and not topic_match(ai_cat, text, title_item["title"]):
            ai_cat = None  # the model called politics involving Muslims "Islam": the subject decides, not the people
        if voted in SPIRIT and ai_cat not in SPIRIT:
            ai_cat = None  # a checked Islamic or philosophical source outranks a generic "science"/"world" label
        category = ai_cat or ("ai" if model_release else voted)
        if s["ai_score"] is not None:
            score = 0.65 * s["ai_score"] + 0.35 * prov
        else:
            score = prov
        score = round(max(1.0, min(10.0, score)), 2)

        # --- freshness --------------------------------------------------------
        prev_fams = set(json.loads(s["families"] or "[]"))
        heat_at = s["heat_at"]
        grew = len(outlets) > s["n_outlets"] or bool(families - prev_fams)
        if grew and now - heat_at > 600:
            heat_at = (heat_at + now) / 2
        hl = HALF_LIFE_HOURS.get(category, 12)
        age_h = max(0.0, (now - heat_at) / 3600)
        rank = (score ** 2) * (0.5 ** (age_h / hl))

        spike = len(recent_families) + (1 if recent_outlets >= 3 else 0)
        breaking_until = s["breaking_until"]
        if score >= 6 and (spike >= 3 or recent_outlets >= 4):
            breaking_until = now + 3 * 3600
            rank *= 1.25

        min_score = config.MIN_SCORE_OPPORTUNITY if category == "opportunity" else config.MIN_SCORE
        if news_tab and category == "world":
            min_score = min(min_score, config.NEWS_MIN_SCORE)  # one trusted outlet's report is news in the News tab
        if category in TOPICAL and any(
                (src := _src(it["source"])) and (src.category == category or
                                                 (src.extra.get("topic_check") and it["category"] == category))
                for it in items):
            # A trusted outlet of this very topic (FT for business, Nature for science) is enough for the topic
            # page; a world outlet's piece that merely looks like science still needs MIN_SCORE. General needs MIN_SCORE.
            min_score = min(min_score, config.TOPIC_MIN_SCORE)
        window = (7 * 24 if category in EVERGREEN else config.FEED_WINDOW_HOURS) * 3600
        visible = int(score >= min_score and not s["ai_brainrot"] and now - heat_at < window)

        # --- what the card shows -----------------------------------------------
        title = title_item["title"]  # always a real headline from a source, never AI-written
        summary = s["ai_summary"] or ""
        if not summary:
            for it in sorted(items, key=lambda i: -float(json.loads(i["meta"] or "{}").get("trust", 0.7))):
                text = _JOURNAL_PREFIX.sub("", it["summary"] or "").strip()
                if len(text) > 60 and it["kind"] != "job":
                    summary = text
                    break
            summary = summary or (s["summary"] if s["enriched"] else "")
        image = ""
        for it in ([best_article] if best_article else []) + list(items):
            if it and it["image"] and it["kind"] != "video":
                image = it["image"]
                break
        if not image and s["image"]:
            image = s["image"]
        signals = {
            "outlets": sorted(outlets, key=lambda o: -outlets[o])[:12], "n_outlets": len(outlets),
            "related": sorted(related)[:10], "hn_points": hn_points, "hn_comments": hn_comments, "hn_url": hn_url,
            "videos": videos, "views": views, "stars": stars, "likes": likes, "bsky": bsky_total, "bsky_1h": bsky_1h,
            "trends": sorted({t["geo"] for t in trends}), "trend_terms": [t["term"] for t in trends][:4],
            "official": official, "model_release": model_release, "prov": round(prov, 2), "penalty": penalty,
            "yt_trending": sorted(yt_trending), "last_at": last_at, "n_recent": n_recent,
        }
        crossed = (score >= config.NOTIFY_MIN_SCORE and not s["notified"] and visible
                   and now - s["first_seen"] < 12 * 3600)
        db.ex(
            "UPDATE stories SET title=?, summary=?, image=?, category=?, heat_at=?, n_items=?, n_outlets=?, "
            "families=?, news_tab=?, prov_score=?, score=?, rank=?, spike=?, breaking_until=?, signals=?, visible=? "
            "WHERE id=?",
            (title, clip(summary, 600) if not s["ai_summary"] else summary, image, category, heat_at, len(items),
             len(outlets), json.dumps(sorted(families)), int(news_tab), round(prov, 2), score, rank, spike,
             breaking_until, json.dumps(signals), visible, sid),
        )
        db.ex("DELETE FROM story_fts WHERE rowid=?", (sid,))
        db.ex("INSERT INTO story_fts(rowid,title,body) VALUES(?,?,?)",
              (sid, title, summary + " " + " ".join(i["title"] for i in items[:15])))
        if crossed:
            alerts.append(sid)
    return alerts


def refresh_ranks() -> None:
    """Freshness changes with time even when nothing new arrives; recompute everything in the window."""
    since = time.time() - 8 * 86400
    ids = [r["id"] for r in db.q("SELECT id FROM stories WHERE updated_at > ? OR visible=1", (since,))]
    recompute(ids)


def cleanup() -> None:
    cutoff = time.time() - config.RETENTION_DAYS * 86400
    # Saved stories live on readers' devices with their headline and links, so the server keeps nothing extra.
    with db.tx() as c:
        c.execute("DELETE FROM items WHERE published_at < ?", (cutoff,))
        c.execute("DELETE FROM reactions WHERE created_at < ?", (cutoff,))
        c.execute("DELETE FROM stories WHERE updated_at < ? AND id NOT IN (SELECT DISTINCT story_id FROM items "
                  "WHERE story_id IS NOT NULL)", (cutoff,))
        c.execute("DELETE FROM story_fts WHERE rowid NOT IN (SELECT id FROM stories)")
        c.execute("DELETE FROM trends WHERE fetched_at < ?", (time.time() - 3 * 86400,))
        today = time.strftime("%Y-%m-%d", time.gmtime())
        yesterday = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400))
        c.execute("DELETE FROM kv WHERE (k LIKE 'counter:%' AND k NOT LIKE ? AND k NOT LIKE ?) "
                  "OR k LIKE 'spiritual:%' OR k LIKE 'yt_search_at:%'", (f"%{today}", f"%{yesterday}"))
    db.ex("PRAGMA optimize")
