"""Collectors. Each takes a catalog Source and returns RawItems (or writes trends). No collector ranks anything."""
from __future__ import annotations

import asyncio
import calendar
import datetime as dt
import email.utils
import ipaddress
import json
import logging
import re
import socket
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import feedparser
import httpx

from . import config, db
from .catalog import OUTLET_ALIASES, TRUSTED_OUTLETS, Source
from .text import SKIP_TITLE, brainrot_penalty, clip, guess_category, host_of, safe_url, strip_html, url_key

log = logging.getLogger("breakpad.sources")

_client: httpx.AsyncClient | None = None
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
# A local AI server configured on purpose (LLM_BASE_URL) is the only private address allowed.
_ALLOWED_PRIVATE = {h for h in [urlsplit(config.LLM_BASE_URL).hostname] if h}


def is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """True only for addresses on the open internet: not this PC, the home network, link-local, carrier NAT or
    reserved ranges, also when an IPv4 address hides inside an IPv6 one."""
    if ip.version == 6:
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip in _NAT64:
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        elif ip.sixtofour:
            ip = ip.sixtofour
        elif ip.teredo:
            return False
    return ip.is_global and not ip.is_multicast


class PublicOnly(httpx.AsyncHTTPTransport):
    """Connects only to the public internet, on every hop of a redirect. Links in feeds can be posted by anyone
    (Hacker News, for one), so a link must never make this server open pages on this PC (127.0.0.1) or on the
    home network (192.168.x.x, the router) and then publish what it read."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        host = url.host
        if host not in _ALLOWED_PRIVATE:
            if url.scheme not in ("http", "https") or url.port not in (None, 80, 443):
                raise httpx.ConnectError("blocked: not an ordinary web address", request=request)
            try:
                ips = [ipaddress.ip_address(host)]
            except ValueError:
                try:
                    infos = await asyncio.get_running_loop().getaddrinfo(
                        host, url.port or (443 if url.scheme == "https" else 80), type=socket.SOCK_STREAM)
                except OSError as e:
                    raise httpx.ConnectError(f"cannot resolve {host}", request=request) from e
                ips = [ipaddress.ip_address(str(i[4][0]).split("%")[0]) for i in infos]
            if not ips or not all(is_public_ip(ip) for ip in ips):
                raise httpx.ConnectError(f"blocked: {host} is not on the public internet", request=request)
        return await super().handle_async_request(request)


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        limits = httpx.Limits(max_connections=30, max_keepalive_connections=10)
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=10.0),
            follow_redirects=True,
            max_redirects=5,
            trust_env=False,  # no proxy from the environment can route around the guard
            headers={"User-Agent": config.USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
            # Through WARP when OUTBOUND_PROXY is set; a local AI server you configured is reached directly.
            transport=PublicOnly(proxy=config.OUTBOUND_PROXY or None, limits=limits),
            mounts={f"all://{h}": PublicOnly(limits=limits) for h in _ALLOWED_PRIVATE} or None,
        )
    return _client


@dataclass
class RawItem:
    ukey: str
    source: str
    family: str
    outlet: str
    kind: str
    title: str
    url: str
    category: str
    published_at: float
    summary: str = ""
    image: str = ""
    lang: str = "en"
    meta: dict = field(default_factory=dict)
    seed: bool = True


def _ts(entry) -> float:
    for k in ("published_parsed", "updated_parsed"):
        v = entry.get(k)
        if v:
            return float(calendar.timegm(v))
    return time.time()


def _image(entry) -> str:
    for k in ("media_thumbnail", "media_content"):
        for m in entry.get(k) or []:
            u = safe_url(m.get("url"))
            if u and (m.get("medium") in (None, "image") or k == "media_thumbnail"):
                if not re.search(r"\.(mp4|mp3|m4a|webm)(\?|$)", u):
                    return u
    for enc in entry.get("enclosures") or []:
        if str(enc.get("type", "")).startswith("image/"):
            u = safe_url(enc.get("href") or enc.get("url"))
            if u:
                return u
    raw = ""
    if entry.get("content"):
        raw = entry["content"][0].get("value", "")
    raw = raw or entry.get("summary", "")
    m = re.search(r'<img[^>]+src="([^"]+)"', raw or "")
    if m:
        return safe_url(html_unescape(m.group(1)))
    return ""


def html_unescape(s: str) -> str:
    import html

    return html.unescape(s)


# Essays and lectures stay worth reading longer than news.
MAX_AGE = {"islamic": 7 * 86400, "philosophy": 10 * 86400, "cosmos": 14 * 86400, "culture": 5 * 86400,
           "opportunity": 5 * 86400}


def _too_old(ts: float, category: str) -> bool:
    return time.time() - ts > MAX_AGE.get(category, 3 * 86400)


async def _get(url: str, **kw) -> httpx.Response:
    try:
        r = await client().get(url, **kw)
    except httpx.ProxyError:
        # WARP sometimes fails one connection while many open at once (as after a restart): try once more.
        await asyncio.sleep(3)
        r = await client().get(url, **kw)
    r.raise_for_status()
    return r


# ---------------------------------------------------------------- RSS
_PAYWALL = re.compile(r"^(STAT\+|FT Premium|Subscriber only)\s*:", re.I)
_SENIOR = re.compile(r"\b(senior|sr\.?|staff|principal|lead|director|head of|vp|vice president|chief|architect)\b", re.I)


async def collect_rss(src: Source) -> list[RawItem]:
    r = await _get(src.url)
    feed = feedparser.parse(r.content)
    out: list[RawItem] = []
    for e in feed.entries[: src.extra.get("max_items", 40)]:
        if src.extra.get("generalist") and _SENIOR.search(e.get("title", "")):
            continue  # senior-only roles are not opportunities for most people
        link = safe_url(e.get("link"))
        title = strip_html(e.get("title"))
        if not link or not title or SKIP_TITLE.search(title) or _PAYWALL.match(title):
            continue
        ts = _ts(e)
        if _too_old(ts, src.category):
            continue
        summary = strip_html(e.get("summary") or (e.get("content") or [{}])[0].get("value", ""))
        # Some feeds repeat the title as the summary or end with boilerplate.
        summary = re.sub(r"\s*(The post .* appeared first on .*|Continue reading.*|Read more.*)$", "", summary)
        if summary.lower().startswith(title.lower()[:40]):
            summary = summary[len(title):].strip(" -:|")
        kind = "job" if src.family == "jobs" and "weworkremotely" in src.url else "article"
        category = guess_category(title, summary, src.category, strict=src.extra.get("topic_check", False))
        # An off-topic post from a mixed source (an Islamic blog's politics piece) only joins stories others started.
        # Politics from an Islamic blog weighs much less; an Aeon essay on gold still counts as Culture.
        offtopic = (1.5 if category == "world" else 0.5) if category != src.category and src.extra.get("topic_check") else 0
        out.append(RawItem(
            ukey=url_key(link), source=src.key, family=src.family, outlet=src.name, kind=kind, title=title,
            url=link, category=category, published_at=min(ts, time.time()),
            summary=clip(summary, 420), image=_image(e), lang=src.lang, seed=src.seed,
            meta={"offtopic": offtopic} if offtopic else {},
        ))
    return out


# ---------------------------------------------------------------- Google News
_RELATED = re.compile(r'<font color="#6f6f6f">([^<]+)</font>')


async def collect_gnews(src: Source) -> list[RawItem]:
    r = await _get(src.url)
    feed = feedparser.parse(r.content)
    site_query = "site%3A" in src.url or "site:" in src.url
    out: list[RawItem] = []
    for e in feed.entries[:60]:
        outlet_raw = ((e.get("source") or {}).get("title") or "").strip()
        title = strip_html(e.get("title"))
        link = safe_url(e.get("link"))
        if not outlet_raw or not title or not link:
            continue
        if title.endswith(" - " + outlet_raw):
            title = title[: -len(outlet_raw) - 3].strip()
        if len(title) < 15 or SKIP_TITLE.search(title):
            continue
        trust_tab = TRUSTED_OUTLETS.get(outlet_raw)
        if trust_tab is None and not site_query:
            continue  # unknown or local outlet: dropped (brief: no local outlets)
        trust, outlet_news_tab = trust_tab or (src.extra.get("trust", 1.0), False)  # a site: query keeps its outlet's trust
        outlet = OUTLET_ALIASES.get(outlet_raw, outlet_raw)
        ts = _ts(e)
        if _too_old(ts, src.category):
            continue
        related = [OUTLET_ALIASES.get(o, o) for o in _RELATED.findall(e.get("summary", ""))]
        related = sorted({o for o in related if o in TRUSTED_OUTLETS or OUTLET_ALIASES.get(o) is not None} - {outlet})
        out.append(RawItem(
            ukey="gn:" + (e.get("id") or link), source=src.key, family=src.family, outlet=outlet, kind="article",
            title=title, url=link, category=guess_category(title, "", src.category), published_at=min(ts, time.time()),
            meta={"trust": trust, "news_tab": bool(src.news_tab and outlet_news_tab), "related": related[:8],
                  "via": "Google News"},
            seed=src.seed,
        ))
    return out


# ---------------------------------------------------------------- YouTube channel feed
_URLS = re.compile(r"https?://\S+")


async def collect_youtube(src: Source) -> list[RawItem]:
    r = await _get(f"https://www.youtube.com/feeds/videos.xml?channel_id={src.url}")
    feed = feedparser.parse(r.content)
    out: list[RawItem] = []
    shorts = 0
    for e in feed.entries:
        link = e.get("link", "")
        vid = e.get("yt_videoid")
        title = strip_html(e.get("title"))
        if not vid:
            continue
        # Shorts from these hand-picked channels are kept (a scholar's one-minute reminder, a lab's demo), a few per
        # fetch, and only when the title is not bait. Shorts from trending lists stay out.
        is_short = "/shorts/" in link or "#shorts" in title.lower()
        if is_short:
            if shorts >= 2 or brainrot_penalty(title, "") > 0:
                continue
            shorts += 1
            title = re.sub(r"\s*#shorts?\b", "", title, flags=re.I).strip() or title
        ts = _ts(e)
        if _too_old(ts, src.category if src.category in MAX_AGE else "world"):
            continue
        desc = strip_html(e.get("summary", ""))
        desc = _URLS.sub("", desc.split("\n")[0])
        views = 0
        try:
            views = int((e.get("media_statistics") or {}).get("views") or 0)
        except ValueError:
            pass
        out.append(RawItem(
            ukey=f"yt:{vid}", source=src.key, family="youtube", outlet=src.name, kind="video", title=title,
            url=f"https://www.youtube.com/watch?v={vid}", published_at=ts,
            # Universe & science channels also post about AI or maths: those go to Science.
            category=guess_category(title, desc, src.category, strict=True) if src.category == "cosmos" else src.category,
            summary=clip(desc, 300), image=f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", lang=src.lang,
            meta={"video_id": vid, "channel": src.name, "views": views, **({"short": True} if is_short else {})},
            seed=src.seed,
        ))
    return out


# ---------------------------------------------------------------- Hacker News
_hn_cache: dict[int, tuple[float, dict]] = {}


async def _hn_item(i: int) -> dict | None:
    hit = _hn_cache.get(i)
    if hit and time.time() - hit[0] < 100:
        return hit[1]
    try:
        r = await _get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json")
        j = r.json()
    except Exception:
        return None
    if j:
        _hn_cache[i] = (time.time(), j)
    return j


async def collect_hn(src: Source) -> list[RawItem]:
    top = (await _get(f"{src.url}/topstories.json")).json()[:90]
    sem = asyncio.Semaphore(12)

    async def one(i):
        async with sem:
            return await _hn_item(i)

    items = await asyncio.gather(*[one(i) for i in top])
    if len(_hn_cache) > 3000:
        for k in sorted(_hn_cache, key=lambda k: _hn_cache[k][0])[:1500]:
            _hn_cache.pop(k, None)
    out: list[RawItem] = []
    now = time.time()
    for j in items:
        if not j or j.get("type") != "story" or j.get("dead") or j.get("deleted"):
            continue
        title = strip_html(j.get("title"))
        points = int(j.get("score") or 0)
        comments = int(j.get("descendants") or 0)
        age_h = max(0.25, (now - j.get("time", now)) / 3600)
        discussion = f"https://news.ycombinator.com/item?id={j['id']}"
        url = safe_url(j.get("url")) or discussion
        seed = points >= 60 or points / age_h >= 40
        out.append(RawItem(
            ukey=f"hn:{j['id']}", source=src.key, family="hn", outlet="Hacker News", kind="hn", title=title,
            url=url, category=guess_category(title, "", "tech"), published_at=float(j.get("time", now)),
            summary=clip(strip_html(j.get("text", "")), 300) if j.get("text") else "",
            meta={"hn_id": j["id"], "points": points, "comments": comments, "discussion": discussion,
                  "kids": (j.get("kids") or [])[:8], "by": j.get("by", ""), "link_key": url_key(url)},
            seed=seed,
        ))
    return out


async def hn_comments(kids: list[int], limit: int = 5) -> list[dict]:
    res = await asyncio.gather(*[_hn_item(k) for k in kids[: limit + 3]])
    out = []
    for c in res:
        if not c or c.get("deleted") or c.get("dead") or not c.get("text"):
            continue
        text = strip_html(c["text"], keep_paragraphs=True)
        if len(text) < 40:
            continue
        out.append({"id": c["id"], "by": c.get("by", ""), "text": clip(text, 700), "time": c.get("time", time.time())})
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- GitHub (new repos gaining stars fast)
async def collect_github(src: Source) -> list[RawItem]:
    since = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    headers = {"Accept": "application/vnd.github+json"}
    if config.GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {config.GITHUB_TOKEN}"
    r = await _get(src.url, params={"q": f"created:>{since}", "sort": "stars", "order": "desc", "per_page": 15},
                   headers=headers)
    out = []
    for x in r.json().get("items", []):
        stars = int(x.get("stargazers_count") or 0)
        desc = strip_html(x.get("description") or "")
        name = x["full_name"]
        created = dt.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")).timestamp()
        out.append(RawItem(
            ukey=url_key(x["html_url"]), source=src.key, family="github", outlet="GitHub", kind="repo",
            title=f"{name}: {clip(desc, 120)}" if desc else name, url=x["html_url"],
            category=guess_category(desc, "", "tech"), published_at=created, summary=clip(desc, 300),
            meta={"stars": stars, "language": x.get("language") or "", "repo": name}, seed=stars >= 400,
        ))
    return out


# ---------------------------------------------------------------- Hugging Face (trending models)
async def collect_hf(src: Source) -> list[RawItem]:
    r = await _get(src.url)
    out = []
    for m in r.json():
        mid = m.get("id") or m.get("modelId")
        if not mid:
            continue
        likes = int(m.get("likes") or 0)
        created = m.get("createdAt")
        ts = dt.datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp() if created else time.time()
        if time.time() - ts > 21 * 86400:
            continue  # only new models
        task = (m.get("pipeline_tag") or "").replace("-", " ")
        out.append(RawItem(
            ukey=url_key(f"https://huggingface.co/{mid}"), source=src.key, family="hf", outlet="Hugging Face", kind="model",
            title=f"{mid} — new {task} model trending on Hugging Face" if task else f"{mid} trending on Hugging Face",
            url=f"https://huggingface.co/{mid}", category="ai", published_at=ts,
            meta={"likes": likes, "downloads": m.get("downloads", 0), "task": task, "model": mid},
            seed=likes >= 150,
        ))
    return out


# ---------------------------------------------------------------- Google Trends (written straight to the trends table)
HT = "{https://trends.google.com/trending/rss}"


async def collect_trends(src: Source) -> list[RawItem]:
    r = await _get(src.url)
    root = ET.fromstring(r.content)
    geo = src.extra["geo"]
    now = time.time()
    n = 0
    with db.tx() as c:
        for it in root.iter("item"):
            term = (it.findtext("title") or "").strip()
            if not term:
                continue
            news = []
            for ni in it.findall(f"{HT}news_item"):
                t = strip_html(ni.findtext(f"{HT}news_item_title"))
                u = safe_url(ni.findtext(f"{HT}news_item_url"))
                if t and u:
                    news.append({"title": t, "url": u, "source": (ni.findtext(f"{HT}news_item_source") or "").strip(),
                                 "picture": safe_url(ni.findtext(f"{HT}news_item_picture"))})
            pub = it.findtext("pubDate")
            try:
                started = email.utils.parsedate_to_datetime(pub).timestamp() if pub else now
            except (TypeError, ValueError):
                started = now
            c.execute(
                "INSERT INTO trends(geo,term,traffic,picture,news,started_at,fetched_at) VALUES(?,?,?,?,?,?,?) "
                "ON CONFLICT(geo,term) DO UPDATE SET traffic=excluded.traffic, news=excluded.news, "
                "picture=excluded.picture, fetched_at=excluded.fetched_at",
                (geo, term, it.findtext(f"{HT}approx_traffic") or "", safe_url(it.findtext(f"{HT}picture")),
                 json.dumps(news[:4]), started, now),
            )
            n += 1
    db.source_ok(src.key, n)
    return []


# ---------------------------------------------------------------- Mastodon trending links (signal only)
async def collect_mastodon(src: Source) -> list[RawItem]:
    """Links many people are sharing on Mastodon right now. Stored like a search trend: they only add weight
    to stories that trusted sources started, and never create a story on their own."""
    r = await _get(src.url)
    now = time.time()
    n = 0
    with db.tx() as c:
        for link in r.json()[:40]:
            title = strip_html(link.get("title"))
            url = safe_url(link.get("url"))
            if not title or not url or len(title) < 15:
                continue
            accounts = 0
            for h in (link.get("history") or [])[:2]:  # today and yesterday
                try:
                    accounts += int(h.get("accounts") or 0)
                except ValueError:
                    pass
            if accounts < 20:
                continue
            news = [{"title": title, "url": url, "source": strip_html(link.get("provider_name")) or host_of(url),
                     "picture": safe_url(link.get("image"))}]
            c.execute(
                "INSERT INTO trends(geo,term,traffic,picture,news,started_at,fetched_at) VALUES(?,?,?,?,?,?,?) "
                "ON CONFLICT(geo,term) DO UPDATE SET traffic=excluded.traffic, news=excluded.news, "
                "fetched_at=excluded.fetched_at",
                (src.extra["geo"], clip(title, 200), f"{accounts:,} people sharing", news[0]["picture"],
                 json.dumps(news), now, now),
            )
            n += 1
    db.source_ok(src.key, n)
    return []


# ---------------------------------------------------------------- YouTube trending (needs YOUTUBE_API_KEY)
async def collect_yt_trending(src: Source) -> list[RawItem]:
    """Most-watched News & Politics and Science & Technology videos per region (1 quota unit per call)."""
    if not config.YOUTUBE_API_KEY:
        return []
    out: list[RawItem] = []
    seen: set[str] = set()
    for region in src.extra["regions"]:
        for cat_id, category in src.extra["cats"].items():
            # The key goes in a header, never the URL, so it cannot show up in an error message or log.
            r = await _get(src.url, params={"part": "snippet,statistics", "chart": "mostPopular", "regionCode": region,
                                            "videoCategoryId": cat_id, "maxResults": 15},
                           headers={"x-goog-api-key": config.YOUTUBE_API_KEY})
            db.daily_counter("yt_api", 1)
            for v in r.json().get("items", []):
                vid = v.get("id")
                sn = v.get("snippet") or {}
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                title = strip_html(sn.get("title"))
                try:
                    ts = dt.datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00")).timestamp()
                    views = int((v.get("statistics") or {}).get("viewCount") or 0)
                except (KeyError, ValueError):
                    continue
                if not title or "#shorts" in title.lower() or time.time() - ts > 3 * 86400:
                    continue
                lang = (sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "en")[:2]
                out.append(RawItem(
                    ukey=f"yt:{vid}", source=src.key, family="youtube", outlet=strip_html(sn.get("channelTitle")) or "YouTube",
                    kind="video", title=title, url=f"https://www.youtube.com/watch?v={vid}",
                    category=guess_category(title, "", category), published_at=ts,
                    summary=clip(_URLS.sub("", strip_html(sn.get("description", "")).split("\n")[0]), 300),
                    image=f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", lang=lang,
                    meta={"video_id": vid, "channel": sn.get("channelTitle", ""), "views": views,
                          "trending": region, "trust": 0.5},
                    # Only big, English videos can start a story; the rest join stories trusted sources started.
                    seed=views >= 300_000 and lang == "en",
                ))
    db.source_ok(src.key, len(out))
    return out


COLLECTORS = {
    "rss": collect_rss, "gnews": collect_gnews, "youtube": collect_youtube, "hn": collect_hn,
    "github": collect_github, "hf": collect_hf, "trends": collect_trends,
    "mastodon": collect_mastodon, "yt_trending": collect_yt_trending,
}
