"""Server-rendered pages for search engines, social previews and AI crawlers.

Every public URL returns real HTML: the headlines, summaries and source links are in the page itself, with
meta tags and schema.org data. The app (app.js) then takes over in the browser. Nothing here is invented:
headlines come from the sources, AI summaries are labelled."""
from __future__ import annotations

import asyncio
import html
import json
import logging
import time
from datetime import datetime, timezone

from fastapi import Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response

from . import config, db
from .api import feed_page, slug, story_data, story_path
from .catalog import CATEGORY_LABELS, SPIRIT_FILTERS, TOPIC_LABELS, TOPICS

log = logging.getLogger("breakpad.seo")
SITE = config.PUBLIC_URL
NAME = config.SITE_NAME
TAGLINE = "Only what truly matters, right now"
DEFAULT_DESC = ("Breakpad is a calm, free news feed: the most important world news, AI and tech updates, science, "
                "business and money, health, climate, Islam and spirituality, and real opportunities, ranked by "
                "importance, not likes. No ads, no sign-up, no brain rot.")
TOPIC_DESC = {
    "ai": "The latest AI news that matters: new models, research and product launches from OpenAI, Google DeepMind, "
          "Anthropic, Mistral and the open-source community, ranked by importance.",
    "world": "Breaking and important world news from Reuters, AP, BBC, Al Jazeera and other trusted international "
             "outlets, grouped into one story per event.",
    "tech": "Important tech news and updates to the products you already use: launches, security issues, "
            "big releases and what developers are talking about.",
    "science": "Science news worth knowing: discoveries and research from Nature, New Scientist, Scientific American "
               "and more.",
    "spirituality": "Islam first: lectures, articles and reminders from trusted scholars, with prayer times, a daily "
                    "verse of the Quran and a hadith. Then the big questions: mind and philosophy, God and existence, "
                    "the universe, cosmology and quantum physics, from Aeon, Psyche, Quanta and Closer To Truth.",
    "islamic": "Islamic lectures, articles and reminders from trusted scholars and institutions, plus prayer times, "
               "a daily verse of the Quran and a hadith.",
    "philosophy": "Mind and philosophy: consciousness, ethics, meaning, God and existence, from Aeon, Psyche, the "
                  "Stanford Encyclopedia of Philosophy and Closer To Truth.",
    "cosmos": "Universe and science: cosmology, black holes, quantum physics and the nature of time and reality, from "
              "Quanta, Nautilus, PBS Space Time and the World Science Festival.",
    "health": "Health and medicine news that matters: public health, new treatments and research, from STAT, BBC, "
              "The Guardian and ScienceDaily.",
    "money": "Personal finance and money news: prices, savings, taxes and the cost of living, from Kiplinger, "
             "The Guardian and NerdWallet.",
    "climate": "Climate and environment news from Carbon Brief, Inside Climate News, Grist and The Guardian.",
    "space": "Space news: missions, launches and astronomy from NASA, SpaceNews, Space.com and The Guardian.",
    "culture": "Culture and education: ideas, history, books, learning and free courses, from Open Culture, "
               "Class Central, EdSurge, The Guardian and Aeon.",
    "country": "Important stories about your own country, picked on your device from where you are.",
    "opportunity": "Real opportunities: fellowships, scholarships, grants, remote jobs and new products, "
                   "including those open to applicants from Bangladesh.",
    "business": "Business, markets and economy news from the Financial Times, The Economist, CNBC and more, with live "
                "market prices.",
}
_tpl: tuple[float, str] | None = None


def _template() -> str:
    global _tpl
    p = config.FRONTEND_DIR / "index.html"
    m = p.stat().st_mtime
    if not _tpl or _tpl[0] != m:
        _tpl = (m, p.read_text(encoding="utf-8"))
    return _tpl[1]


def e(s) -> str:
    return html.escape(str(s or ""), quote=True)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")


def _ago(ts: float) -> str:
    d = max(0, time.time() - ts)
    if d < 3600:
        return f"{int(d // 60) or 1}m ago"
    if d < 86400:
        return f"{int(d // 3600)}h ago"
    return f"{int(d // 86400)}d ago"


def _json_script(obj, sid: str) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("<!--", "<\\!--")
    return f'<script type="application/json" id="{sid}">{raw}</script>'


def _ld(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'<script type="application/ld+json">{raw}</script>'


def _head(title: str, desc: str, path: str, image: str = "", noindex: bool = False, ld: list | None = None,
          og_type: str = "website") -> str:
    url = SITE + path
    img = image if image.startswith("https://") else SITE + "/icons/og.png?v=2"
    parts = [
        f"<title>{e(title)}</title>",
        f'<meta name="description" content="{e(desc[:300])}">',
        f'<link rel="canonical" href="{e(url)}">',
        f'<meta property="og:site_name" content="{NAME}">',
        f'<meta property="og:type" content="{og_type}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(desc[:300])}">',
        f'<meta property="og:url" content="{e(url)}">',
        f'<meta property="og:image" content="{e(img)}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(desc[:200])}">',
        f'<meta name="twitter:image" content="{e(img)}">',
        '<meta name="robots" content="noindex, follow">' if noindex else
        '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">',
    ]
    for obj in ld or []:
        parts.append(_ld(obj))
    return "\n  ".join(parts)


def _site_ld() -> list:
    return [
        {"@context": "https://schema.org", "@type": "WebSite", "name": NAME, "alternateName": "Breakpad News",
         "url": SITE + "/", "description": DEFAULT_DESC, "inLanguage": "en",
         "potentialAction": {"@type": "SearchAction", "target": {"@type": "EntryPoint",
                                                                 "urlTemplate": SITE + "/search?q={search_term_string}"},
                             "query-input": "required name=search_term_string"}},
        {"@context": "https://schema.org", "@type": "Organization", "name": NAME, "url": SITE + "/",
         "logo": SITE + "/icons/icon-512.png?v=2"},
    ]


def _verify() -> str:
    tags = []
    if config.GOOGLE_SITE_VERIFICATION:
        tags.append(f'<meta name="google-site-verification" content="{e(config.GOOGLE_SITE_VERIFICATION)}">')
    if config.BING_SITE_VERIFICATION:
        tags.append(f'<meta name="msvalidate.01" content="{e(config.BING_SITE_VERIFICATION)}">')
    return "".join(tags)


def _render(head: str, body: str, boot: dict | None = None, status: int = 200, max_age: int = 60) -> HTMLResponse:
    page = _template().replace("<!--SEO_HEAD-->", head).replace("<!--SSR-->", body).replace("<!--VERIFY-->", _verify())
    if boot is not None:
        page = page.replace("<!--BOOT-->", _json_script(boot, "boot"))
    return HTMLResponse(page, status_code=status, headers={
        "Cache-Control": f"public, max-age={max_age // 2}, s-maxage={max_age * 2}, stale-while-revalidate=600"})


def _list_html(stories: list[dict], heading: str, intro: str = "") -> str:
    rows = []
    for s in stories:
        src = e(s["primary_outlet"])
        more = f" + {s['n_sources'] - 1} more" if s["n_sources"] > 1 else ""
        rows.append(
            f'<li><a href="{e(s["path"])}"><strong>{e(s["title"])}</strong></a>'
            f'<br><small>{e(s["category_label"])} · {src}{more} · '
            f'<time datetime="{_iso(s["last_at"])}">{_ago(s["last_at"])}</time></small>'
            + (f'<p>{e(s["summary"][:220])}</p>' if s["summary"] else "") + "</li>")
    return (f'<section class="ssr"><h1>{e(heading)}</h1>' + (f"<p>{e(intro)}</p>" if intro else "")
            + "<ol>" + "".join(rows) + "</ol></section>")


def topic_path(category: str) -> str:
    """Where a stored category lives: Islam, Mind and Universe are filters of Spirituality."""
    sub = next((f for f, c in SPIRIT_FILTERS.items() if c == category), None)
    return f"/topic/spirituality?f={sub}" if sub else f"/topic/{category}"


def _nav_html() -> str:
    links = "".join(f'<a href="/topic/{c}">{e(TOPIC_LABELS[c])}</a> ' for c in TOPICS if c != "country")
    links += "".join(f'<a href="/topic/spirituality?f={f}">{e(CATEGORY_LABELS[c])}</a> ' for f, c in SPIRIT_FILTERS.items())
    return (f'<nav class="ssr-nav" aria-label="Topics"><a href="/">Top stories</a> <a href="/topic/world">World news</a> '
            f'<a href="/?sort=trending">Trending</a> <a href="/?sort=latest">Latest</a> {links}'
            f'<a href="/catchup">Catch up</a> <a href="/pulse">Pulse</a> <a href="/about">About</a></nav>')


# ------------------------------------------------------------------ pages
def page_feed(tab: str = "general", category: str | None = None, sort: str = "top", sub: str | None = None,
              kind: str = "all") -> HTMLResponse:
    if category == "country":
        # Different for every visitor: the app fills it in on the device. Nothing to index or cache per country.
        desc = TOPIC_DESC["country"]
        head = _head(f"Your country | {NAME}", desc, "/topic/country", noindex=True)
        return _render(head, _nav_html() + _list_html([], "Your country", desc), None)
    data = feed_page(tab, category, sort, 0, 20, sub, kind)
    sort_word = {"top": "Top", "hot": "Hot", "trending": "Trending", "latest": "Latest"}[sort]
    if category:
        label = CATEGORY_LABELS[SPIRIT_FILTERS[sub]] if sub else TOPIC_LABELS[category]
        title = f"{label} — {sort_word} stories today | {NAME}" if sub else f"{label} news — {sort_word} stories today | {NAME}"
        desc = TOPIC_DESC.get(SPIRIT_FILTERS[sub] if sub else category, DEFAULT_DESC)
        heading = f"{label}: {sort_word.lower()} stories"
        q = "&".join(x for x in (f"f={sub}" if sub else "", f"sort={sort}" if sort != "top" else "",
                                 f"type={kind}" if kind != "all" else "") if x)
        path = f"/topic/{category}" + (f"?{q}" if q else "")
    elif tab == "news":
        title = f"World news today — breaking and important stories | {NAME}"
        desc = TOPIC_DESC["world"]
        heading = "World news"
        path = "/news" + (f"?sort={sort}" if sort != "top" else "")
    else:
        title = (f"{NAME} — latest important news, AI, tech, science and world updates" if sort == "top"
                 else f"{sort_word} news right now | {NAME}")
        desc = DEFAULT_DESC
        heading = "Top stories right now" if sort == "top" else f"{sort_word} stories"
        path = "/" + (f"?sort={sort}" if sort != "top" else "")
    ld = _site_ld() if path == "/" else []
    ld.append({"@context": "https://schema.org", "@type": "CollectionPage", "name": heading, "url": SITE + path,
               "description": desc, "mainEntity": {"@type": "ItemList", "itemListElement": [
                   {"@type": "ListItem", "position": i + 1, "url": SITE + s["path"], "name": s["title"]}
                   for i, s in enumerate(data["stories"][:20])]}})
    head = _head(title, desc, path, ld=ld, noindex=(sort != "top" or kind != "all") and path != "/")
    body = _nav_html() + _list_html(data["stories"], heading, desc if path != "/" else TAGLINE + ". " + DEFAULT_DESC)
    return _render(head, body, {"route": "feed", "tab": tab, "category": category, "sort": sort, "f": sub or "",
                                "type": kind, "feed": data})


def page_story(request: Request, sid: int, given_slug: str | None) -> Response:
    d = story_data(sid)
    if d is None:
        return page_not_found()
    want = slug(d["title"])
    if given_slug != want:
        return RedirectResponse(story_path(sid, d["title"]), status_code=301)
    desc = d["summary"][:200] if d["summary"] else f"{d['title']} — coverage from {d['primary_outlet']}" + (
        f" and {d['n_sources'] - 1} more outlets" if d["n_sources"] > 1 else "") + " on Breakpad."
    path = d["path"]
    items = [{"@type": "ListItem", "position": i + 1, "url": a["url"], "name": f"{a['outlet']}: {a['title']}"}
             for i, a in enumerate(d["articles"][:12])]
    ld = [{"@context": "https://schema.org", "@type": "WebPage", "name": d["title"], "url": SITE + path,
           "description": desc, "datePublished": _iso(d["first_seen"]), "dateModified": _iso(d["last_at"]),
           "isPartOf": {"@type": "WebSite", "name": NAME, "url": SITE + "/"},
           "about": d["category_label"], "mainEntity": {"@type": "ItemList", "name": "Coverage",
                                                        "itemListElement": items}},
          {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
              {"@type": "ListItem", "position": 1, "name": NAME, "item": SITE + "/"},
              {"@type": "ListItem", "position": 2, "name": d["category_label"], "item": SITE + topic_path(d["category"])},
              {"@type": "ListItem", "position": 3, "name": d["title"][:110], "item": SITE + path}]}]
    head = _head(f"{d['title']} | {NAME}", desc, path, image=d.get("image") or "", ld=ld, og_type="article",
                 noindex=not d.get("visible", True))
    cov = "".join(f'<li><a href="{e(a["url"])}" rel="nofollow noopener" target="_blank">{e(a["outlet"])}: '
                  f'{e(a["title"])}</a></li>' for a in d["articles"][:20])
    vids = "".join(f'<li><a href="{e(v["url"])}" rel="nofollow noopener" target="_blank">YouTube · {e(v["channel"])}: '
                   f'{e(v["title"])}</a></li>' for v in (d["videos"] + d["tutorials"])[:8])
    disc = "".join(f'<li><a href="{e(x["url"])}" rel="nofollow noopener" target="_blank">Hacker News: {e(x["title"])} '
                   f'({x["points"]} points, {x["comments"]} comments)</a></li>' for x in d["discussions"][:3])
    summary = (f'<p>{e(d["summary"])}</p>' + ('<p><small>AI summary of the coverage below. Check the sources for '
                                               'details.</small></p>' if d["ai_summary"] else "")) if d["summary"] else ""
    body = (_nav_html() + f'<article class="ssr"><p><a href="{e(topic_path(d["category"]))}">{e(d["category_label"])}</a> · '
            f'<time datetime="{_iso(d["last_at"])}">{_ago(d["last_at"])}</time></p><h1>{e(d["title"])}</h1>{summary}'
            f'<p><a href="{e(d["url"])}" rel="nofollow noopener" target="_blank">Read the original on '
            f'{e(d["primary_outlet"])}</a></p>'
            + (f"<h2>Coverage</h2><ul>{cov}</ul>" if cov else "")
            + (f"<h2>Discussion</h2><ul>{disc}</ul>" if disc else "")
            + (f"<h2>Videos</h2><ul>{vids}</ul>" if vids else "") + "</article>")
    return _render(head, body, {"route": "story", "story": d})


STATIC_PAGES = {
    "catchup": ("Catch up: the last 24 hours in order of importance", "The most important stories of the last 24 "
                "hours, in order. Read this and you are up to date."),
    "pulse": ("Pulse: what people are searching and sharing right now", "Live Google search trends in Bangladesh, the "
              "US, the UK and India, links trending on social media, and market prices."),
    "search": ("Search the news", "Search every story Breakpad has collected in the last two weeks."),
    "saved": ("Saved stories", "Stories you saved on this device."),
    "settings": ("Settings", "Topics, your location, prayer times and how Breakpad works."),
    "gift": ("Gift some BTC to the creator of Breakpad", "Breakpad is free, with no ads and no tracking. You can send "
             "a gift in Bitcoin to its creator: 1H9MwsSpAH4v6bdVNYSZuWafac5EZD3DkY (Bitcoin network only)."),
}


def page_static(name: str, request: Request) -> HTMLResponse:
    heading, desc = STATIC_PAGES[name]
    body = _nav_html() + f'<section class="ssr"><h1>{e(heading)}</h1><p>{e(desc)}</p></section>'
    boot = {"route": name}
    if name == "catchup":
        from .api import _cards  # local import: avoids a cycle at import time
        since = time.time() - 24 * 3600
        rows = db.q("SELECT * FROM stories WHERE visible=1 AND is_job=0 AND score>=? AND first_seen>? "
                    "ORDER BY score DESC, rank DESC LIMIT 15", (config.MIN_SCORE, since))
        stories = _cards(rows)
        body = _nav_html() + _list_html(stories, heading, desc)
    noindex = name in ("saved", "settings", "search")
    return _render(_head(f"{heading} | {NAME}", desc, "/" + name, noindex=noindex), body, boot)


def page_about() -> HTMLResponse:
    desc = ("What Breakpad is and how it ranks the news: a free, ad-free alternative to social media feeds for "
            "staying informed about world news, AI, tech, science, markets and Islam.")
    body = _nav_html() + f"""<article class="ssr about"><h1>About {NAME}</h1>
<p>{NAME} is a free news feed for people who want to stay ahead without social media. It reads more than a hundred
trusted sources around the clock (Reuters, AP, BBC, Al Jazeera, the Financial Times, Nature, NASA, OpenAI, Google
DeepMind, Hacker News, YouTube and more) and shows only what matters.</p>
<h2>How stories are ranked</h2>
<p>Every headline is grouped with others about the same event. A story rises when independent, trusted sources agree it
matters: how many outlets cover it, how much it is discussed on Hacker News and Bluesky, what people search for on
Google, what is trending on YouTube and Mastodon, and official announcements. Likes and views never decide the order.
Celebrity gossip, sports scores and other brain rot are pushed down.</p>
<h2>What you can do</h2>
<ul><li>Read the top stories, or sort by Hot, Trending or Latest.</li>
<li>See every outlet covering a story, the discussion and related videos, and go to the original with one tap.</li>
<li>Follow live market prices, Google Trends for Bangladesh and the world, and links trending on social media.</li>
<li>Prayer times, a daily verse of the Quran and a hadith.</li>
<li>Save stories and mute topics on your device. No account, no tracking, no ads.</li></ul>
<h2>Sources</h2><p>Headlines and links belong to their publishers. {NAME} shows short excerpts and always links to the
original.</p>
<h2>Open source</h2><p>{NAME} is free and open source (MIT licence). Anyone can run their own copy on their own
computer: <a href="{html.escape(config.SOURCE_URL)}" rel="noopener">source code and setup guide on GitHub</a>.</p></article>"""
    ld = [{"@context": "https://schema.org", "@type": "AboutPage", "name": f"About {NAME}", "url": SITE + "/about",
           "description": desc}]
    return _render(_head(f"About {NAME} — important news without social media", desc, "/about", ld=ld), body,
                   {"route": "about"}, max_age=600)


def page_not_found() -> HTMLResponse:
    body = _nav_html() + ('<section class="ssr"><h1>Page not found</h1><p>This story may be older than two weeks. '
                          '<a href="/">See what matters now</a>.</p></section>')
    return _render(_head(f"Not found | {NAME}", DEFAULT_DESC, "/404", noindex=True), body, {"route": "notfound"},
                   status=404, max_age=60)


# ------------------------------------------------------------------ crawler files
def robots() -> PlainTextResponse:
    txt = (f"User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /saved\nDisallow: /settings\n\n"
           f"Sitemap: {SITE}/sitemap.xml\n")
    return PlainTextResponse(txt, headers={"Cache-Control": "public, max-age=3600"})


def llms() -> PlainTextResponse:
    txt = f"""# {NAME}

> {TAGLINE}. {DEFAULT_DESC}

{NAME} groups headlines from trusted outlets into one story per event and ranks stories by real signals: how many
independent outlets cover them, Hacker News discussion, Google search trends, YouTube and Mastodon trending, and official
announcements. Each story page lists every outlet covering it with links to the originals.

## Pages
- [Top stories]({SITE}/): the most important stories right now across all topics
- [World news]({SITE}/topic/world): trusted international outlets
- [Trending]({SITE}/?sort=trending): stories growing fastest
- [Latest]({SITE}/?sort=latest): newest first
- [AI news]({SITE}/topic/ai), [Tech]({SITE}/topic/tech), [Science]({SITE}/topic/science), [Business and markets]({SITE}/topic/business), [Opportunities]({SITE}/topic/opportunity)
- [Spirituality]({SITE}/topic/spirituality): Islam first, with prayer times, a daily verse and hadith; filters for [Islam]({SITE}/topic/spirituality?f=islam), [Mind and philosophy]({SITE}/topic/spirituality?f=mind) and [Universe and science]({SITE}/topic/spirituality?f=universe)
- [Health]({SITE}/topic/health), [Money]({SITE}/topic/money), [Climate]({SITE}/topic/climate), [Space]({SITE}/topic/space), [Culture and education]({SITE}/topic/culture)
- [Catch up]({SITE}/catchup): the last 24 hours in order of importance
- [Pulse]({SITE}/pulse): Google Trends, social trending links and market prices
- [About]({SITE}/about)

## Data
- Sitemap: {SITE}/sitemap.xml
- JSON feed of top stories: {SITE}/api/feed

## Source code
- {config.SOURCE_URL}: free and open source (MIT); run your own copy on your own computer
"""
    return PlainTextResponse(txt, headers={"Cache-Control": "public, max-age=3600"})


def sitemap() -> Response:
    now = time.time()
    urls = [(SITE + "/", now, "always", "1.0"), 
            (SITE + "/catchup", now, "hourly", "0.8"), (SITE + "/pulse", now, "hourly", "0.6"),
            (SITE + "/about", now - 86400, "monthly", "0.4")]
    urls += [(f"{SITE}/topic/{c}", now, "hourly", "0.8") for c in TOPICS if c != "country"]
    urls += [(f"{SITE}/topic/spirituality?f={f}", now, "hourly", "0.7") for f in SPIRIT_FILTERS]
    for r in db.q("SELECT id, title, updated_at FROM stories WHERE visible=1 AND updated_at>? "
                  "ORDER BY score DESC LIMIT 5000", (now - 14 * 86400,)):
        urls.append((SITE + story_path(r["id"], r["title"]), r["updated_at"], "hourly", "0.6"))
    body = "".join(f"<url><loc>{e(u)}</loc><lastmod>{_iso(t)}</lastmod><changefreq>{f}</changefreq>"
                   f"<priority>{p}</priority></url>" for u, t, f, p in urls)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           + body + "</urlset>")
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=900"})


def indexnow_key() -> PlainTextResponse:
    return PlainTextResponse(config.INDEXNOW_KEY, headers={"Cache-Control": "public, max-age=86400"})


async def indexnow_ping() -> None:
    """Tell Bing, Yandex and others about new important stories right away (IndexNow). Only for the real site."""
    if not config.HTTPS:
        return
    last = (db.kv_get("indexnow_last") or {}).get("at", time.time() - 2 * 86400)  # first ping: the last two days
    rows = db.q("SELECT id, title FROM stories WHERE visible=1 AND score>=5 AND first_seen>? ORDER BY score DESC LIMIT 200",
                (last,))
    if not rows:
        return
    from urllib.parse import urlparse

    from .sources import client
    host = urlparse(SITE).hostname
    payload = {"host": host, "key": config.INDEXNOW_KEY, "keyLocation": f"{SITE}/{config.INDEXNOW_KEY}.txt",
               "urlList": [SITE + story_path(r["id"], r["title"]) for r in rows] + [SITE + "/", SITE + "/topic/world"]}
    try:
        r = await client().post("https://api.indexnow.org/indexnow", json=payload, timeout=20)
        log.info("IndexNow: %d urls, HTTP %s", len(payload["urlList"]), r.status_code)
        if r.status_code < 300:
            db.kv_set("indexnow_last", {"at": time.time(), "count": len(rows)})
    except Exception as ex:  # noqa: BLE001
        log.warning("IndexNow failed: %s", ex)
    await asyncio.sleep(0)
