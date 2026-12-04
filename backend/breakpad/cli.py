"""Maintenance commands. Run with the server stopped:

    uv run python -m breakpad.cli recluster   # regroup every stored item into stories with the current rules
    uv run python -m breakpad.cli stats       # quick look at what the feed holds
    uv run python -m breakpad.cli migrate_v8  # one-off: re-label stored items with the v8 categories
"""
from __future__ import annotations

import asyncio
import json
import sys

from . import db, pipeline


def recluster() -> None:
    """Use after changing CLUSTER_THRESHOLD or the matching rules (tuning). Keeps items, saved
    stories' feedback and reactions are dropped with the old stories (reactions refill within minutes)."""
    db.init()
    with db.tx() as c:
        c.execute("UPDATE items SET story_id=NULL, processed=0 WHERE source!='yt_search'")
        c.execute("DELETE FROM items WHERE source='yt_search'")
        c.execute("DELETE FROM reactions")
        c.execute("UPDATE trends SET story_id=NULL")
        c.execute("DELETE FROM stories")
        c.execute("DELETE FROM story_fts")
    changed = asyncio.run(pipeline.process())
    pipeline.recompute(changed)
    r = db.q1("SELECT COUNT(*) n, SUM(visible) v FROM stories")
    print(f"regrouped into {r['n']} stories, {r['v']} visible")


def migrate_v8() -> None:
    """Spirituality (Islam + mind + universe) and the new topics: re-label stored items with today's source
    categories and topic checks, drop AI labels the old prompt chose without these options, recompute ranks."""
    from .catalog import SOURCE_BY_KEY
    from .text import guess_category
    db.init()
    changed = 0
    touched: set[int] = set()
    with db.tx() as c:
        for r in c.execute("SELECT id, source, title, summary, meta, category FROM items").fetchall():
            src = SOURCE_BY_KEY.get(r["source"])
            if not src or src.kind not in ("rss", "youtube"):
                continue
            check = src.extra.get("topic_check", False)
            if src.kind == "youtube":
                cat = guess_category(r["title"], r["summary"] or "", "cosmos", True) if src.category == "cosmos" else src.category
            else:
                cat = guess_category(r["title"], r["summary"] or "", src.category, check)
            meta = json.loads(r["meta"] or "{}")
            off = (1.5 if cat == "world" else 0.5) if check and cat != src.category else 0
            before = (r["category"], meta.get("offtopic"))
            if off:
                meta["offtopic"] = off
            else:
                meta.pop("offtopic", None)
            if (cat, meta.get("offtopic")) != before:
                c.execute("UPDATE items SET category=?, meta=? WHERE id=?", (cat, json.dumps(meta), r["id"]))
                changed += 1
                touched.add(r["id"])
        # Only stories whose items changed lose their AI label, so a second run keeps labels given since.
        ids = sorted(touched)
        n = 0
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            n += c.execute(f"UPDATE stories SET ai_category=NULL WHERE id IN (SELECT DISTINCT story_id FROM items "
                           f"WHERE id IN ({','.join('?' * len(chunk))}) AND story_id IS NOT NULL)", chunk).rowcount
    pipeline.refresh_ranks()
    print(f"re-labelled {changed} items, cleared {n} AI labels")
    stats()


def stats() -> None:
    db.init()
    for r in db.q("SELECT category, COUNT(*) n, SUM(visible) v, ROUND(MAX(score),1) top FROM stories GROUP BY category"):
        print(f"{r['category']:12} stories={r['n']:4} visible={r['v'] or 0:4} top={r['top']}")
    print("top 15 by rank:")
    for r in db.q("SELECT score, n_outlets, category, title FROM stories WHERE visible=1 ORDER BY rank DESC LIMIT 15"):
        print(f"  {r['score']:4.1f} {r['n_outlets']:2} {r['category']:11} {r['title'][:80]}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"recluster": recluster, "stats": stats, "migrate_v8": migrate_v8}.get(cmd, lambda: print(__doc__))()
