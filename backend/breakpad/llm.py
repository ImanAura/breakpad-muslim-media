"""AI refinement: importance, category, neutral headline and a short summary.

Runs on the Gemini free tier (default ~20 requests/day) or any OpenAI-compatible endpoint (a local
Ollama, LM Studio, Groq, OpenRouter...). Each request carries up to AI_BATCH_SIZE stories that the
deterministic pipeline already found. The model only sees the headlines and snippets we collected and is
told to summarize those alone, never to add facts.
"""
from __future__ import annotations

import json
import logging
import time

from . import config, db
from .text import redact
from .catalog import CATEGORIES
from .sources import client

log = logging.getLogger("breakpad.llm")

GUIDE = """You rank news for a curious, practical reader in Bangladesh, a Muslim and a generalist (a jack of
all trades). They want to stay ahead in AI and technology, understand what is happening in the world, grow in
Islamic faith and think about the big questions (mind, meaning, God, the universe), look after health and
money, and find real opportunities to earn or learn. They quit social media because of brain rot.

Rate each story's importance from 1 to 10 for this reader:
10 = rare and history-making: a war starts or ends; a new generation of a frontier AI model (a new GPT,
     Claude or Gemini generation); a pandemic is declared; a major world leader dies or is removed; a market crash.
8  = big: a major open-weights or frontier model release; a landmark law or court ruling; a disaster with
     mass casualties; a major scientific breakthrough in a top journal; an acquisition above $10B.
6  = clearly worth knowing: a significant product launch or policy; important developments in an ongoing
     major conflict; big funding rounds in AI; a widely useful new developer tool.
5  = notable for an informed person: a solid research result; a useful library or tutorial; an
     insightful lecture or essay by a recognized scholar (Islamic or philosophical); a real opportunity
     (fellowship, grant, competition) open to people in Bangladesh.
3  = minor: routine politics, incremental updates, opinion pieces, company marketing, local incidents abroad.
1  = brain rot: celebrity, gossip, entertainment, sports results, memes, shopping deals, clickbait.
Islamic, philosophical and big-question content is rated by depth and lasting value, not by recency: a
substantive lesson from a known scholar or a serious essay is 5-6, a shallow motivational clip is 3.
News directly about Bangladesh gets +1.
Set brainrot=true for anything in the 1-2 band.

For each story also give:
- category: one of ai, world, tech, science, business, islamic, philosophy, cosmos, opportunity, health,
  money, climate, space, culture.
  islamic = Islamic faith, worship, Quran, hadith, scholarship and practice. Politics, elections, conflicts or
  crimes involving Muslims are world, not islamic.
  philosophy = mind, consciousness, ethics, meaning, God and existence, how to live.
  cosmos = the universe, cosmology, quantum physics, the nature of time and reality.
  science = other research (biology, chemistry, maths, medicine research); space = missions, launches, astronomy news;
  health = public health, medicine and wellbeing; money = personal finance, prices, savings, taxes;
  climate = climate change, energy transition, environment; culture = arts, history, books, education;
  business = companies, markets, economy; opportunity = jobs, scholarships, grants, fellowships, competitions.
- summary: 2 or 3 short plain sentences (under 60 words) saying what happened and why it matters,
  using ONLY facts present in the headlines and snippets given. Never add names, numbers, dates or
  claims that are not in the input. If the input is too thin, write one sentence.

Reply with JSON only: {"stories": [{"id": <id>, "importance": <1-10>, "category": "...", "brainrot": false,
"summary": "..."}]} with one entry per input story."""


def enabled() -> bool:
    return bool(config.GEMINI_API_KEY or (config.LLM_BASE_URL and config.LLM_MODEL))


def provider() -> str:
    if config.GEMINI_API_KEY:
        return "gemini"
    if config.LLM_BASE_URL and config.LLM_MODEL:
        return "openai-compatible"
    return "none"


async def _gemini_model() -> str:
    if config.GEMINI_MODEL:
        return config.GEMINI_MODEL if config.GEMINI_MODEL.startswith("models/") else f"models/{config.GEMINI_MODEL}"
    cached = db.kv_get("gemini_model")
    if cached and time.time() - cached["at"] < 86400:
        return cached["name"]
    r = await client().get("https://generativelanguage.googleapis.com/v1beta/models",
                           params={"pageSize": 200}, headers={"x-goog-api-key": config.GEMINI_API_KEY})
    r.raise_for_status()
    names = []
    for m in r.json().get("models", []):
        name = m.get("name", "")
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        low = name.lower()
        if "flash" not in low or any(x in low for x in ("image", "tts", "live", "audio", "embedding", "exp", "omni", "preview")):
            continue
        names.append(name)
    if not names:
        raise RuntimeError("no Flash model with generateContent found; set GEMINI_MODEL")
    # Prefer non-lite, non-preview, newest version (names sort by version number).
    names.sort(key=lambda n: ("lite" in n, "preview" in n, [-ord(c) for c in n]))
    db.kv_set("gemini_model", {"name": names[0], "at": time.time()})
    log.info("using Gemini model %s", names[0])
    return names[0]


async def _call(prompt: str) -> dict:
    if config.GEMINI_API_KEY:
        model = await _gemini_model()
        r = await client().post(
            f"https://generativelanguage.googleapis.com/v1beta/{model}:generateContent",
            headers={"x-goog-api-key": config.GEMINI_API_KEY},
            json={
                "systemInstruction": {"parts": [{"text": GUIDE}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
            },
            timeout=120,
        )
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts)
    else:
        headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"} if config.LLM_API_KEY else {}
        r = await client().post(
            f"{config.LLM_BASE_URL}/chat/completions", headers=headers, timeout=300,
            json={"model": config.LLM_MODEL, "temperature": 0.2, "response_format": {"type": "json_object"},
                  "messages": [{"role": "system", "content": GUIDE}, {"role": "user", "content": prompt}]},
        )
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    return json.loads(text)


def candidates(limit: int) -> list[dict]:
    rows = db.q(
        "SELECT * FROM stories WHERE heat_at > ? AND prov_score >= 3.5 AND "
        "(ai_score IS NULL OR (n_items >= 2*ai_scored_items AND n_items - ai_scored_items >= 3)) "
        "ORDER BY (ai_score IS NULL) DESC, spike DESC, prov_score DESC LIMIT ?",
        (time.time() - 36 * 3600, limit),
    )
    out = []
    for s in rows:
        items = db.q("SELECT outlet, title, summary FROM items WHERE story_id=? ORDER BY published_at LIMIT 6",
                     (s["id"],))
        sig = json.loads(s["signals"] or "{}")
        out.append({
            "id": s["id"],
            "headlines": [f"{i['outlet']}: {i['title']}" for i in items],
            "snippets": [i["summary"][:300] for i in items if i["summary"]][:3],
            "coverage": {"outlets": sig.get("n_outlets", 0), "hacker_news_points": sig.get("hn_points", 0),
                         "trending_searches": sig.get("trends", [])},
            "_n_items": s["n_items"],
        })
    return out


async def score_once() -> int:
    """One AI request if the daily budget allows. Returns number of stories scored."""
    if not enabled():
        return 0
    if db.daily_counter("ai") >= config.AI_DAILY_LIMIT:
        return 0
    batch = candidates(config.AI_BATCH_SIZE)
    if not batch:
        return 0
    db.daily_counter("ai", 1)
    payload = [{k: v for k, v in b.items() if not k.startswith("_")} for b in batch]
    try:
        res = await _call("Stories:\n" + json.dumps(payload, ensure_ascii=False))
    except Exception as e:
        log.warning("AI scoring failed: %s", e)
        db.kv_set("ai_last_error", {"at": time.time(), "error": redact(str(e))[:300]})
        return 0
    by_id = {b["id"]: b for b in batch}
    n = 0
    now = time.time()
    with db.tx() as c:
        items = res if isinstance(res, list) else (res.get("stories") if isinstance(res, dict) else None)
        for s in items if isinstance(items, list) else []:
            if not isinstance(s, dict):
                continue
            try:
                sid = int(s["id"])
                imp = float(s["importance"])
            except (KeyError, TypeError, ValueError):
                continue
            if sid not in by_id:
                continue
            cat = s.get("category") if s.get("category") in CATEGORIES else None
            summary = str(s.get("summary") or "").strip()[:600] or None
            c.execute(
                "UPDATE stories SET ai_score=?, ai_category=?, ai_summary=?, ai_brainrot=?, "
                "ai_scored_at=?, ai_scored_items=? WHERE id=?",
                (max(1.0, min(10.0, imp)), cat, summary, int(bool(s.get("brainrot"))), now,
                 by_id[sid]["_n_items"], sid),
            )
            n += 1
    db.kv_set("ai_last_run", {"at": now, "scored": n})
    log.info("AI scored %d stories", n)
    from .pipeline import recompute

    recompute(list(by_id))
    return n


def urgent_needed() -> bool:
    """A fast-growing story nobody has scored yet: spend a request now if the budget allows (keep 3 spare)."""
    if not enabled() or db.daily_counter("ai") >= config.AI_DAILY_LIMIT - 3:
        return False
    last = (db.kv_get("ai_last_run") or {}).get("at", 0)
    if time.time() - last < 600:
        return False
    r = db.q1("SELECT 1 FROM stories WHERE ai_score IS NULL AND spike >= 3 AND prov_score >= 6 AND heat_at > ?",
              (time.time() - 3 * 3600,))
    return r is not None
