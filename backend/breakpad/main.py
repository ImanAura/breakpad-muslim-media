"""Breakpad server: the API, the static PWA, and the always-on collection loops (run ONE worker)."""
from __future__ import annotations

import asyncio
import logging
import random
import sys
import time
from contextlib import asynccontextmanager

from urllib.parse import urlparse

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.staticfiles import StaticFiles

from . import bluesky, config, db, enrich, llm, pipeline, seo
from .api import router
from .catalog import SOURCES, SPIRIT_FILTERS, TOPICS
from .sources import COLLECTORS
from .text import redact

def _name_process() -> None:
    """Show up as "breakpad" in Mission Center / System Monitor instead of a nameless "python"."""
    try:
        import setproctitle
        setproctitle.setproctitle("breakpad (news site server)")
    except ImportError:
        pass
    if not sys.platform.startswith("linux"):
        return  # prctl is Linux-only (on Windows ctypes.CDLL(None) even raises TypeError)
    try:
        import ctypes
        ctypes.CDLL(None).prctl(15, b"breakpad", 0, 0, 0)  # PR_SET_NAME: the short name task managers show
    except (OSError, AttributeError, TypeError):
        pass


_name_process()
logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class _RedactSecrets(logging.Filter):
    """Last line of defence: no API key or token reaches the log, even inside an error or traceback."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        clean = redact(msg)
        if clean != msg:
            record.msg, record.args = clean, None
        if record.exc_info and not record.exc_text:
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        return True


for _h in logging.getLogger().handlers:
    _h.addFilter(_RedactSecrets())
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("breakpad")

_wake = asyncio.Event()
_touched: set[int] = set()
_gnews_lock = asyncio.Lock()       # Google News rate-limits bursts: one request at a time, spaced out
_yt_sem = asyncio.Semaphore(4)


async def _collect(src) -> None:
    fn = COLLECTORS[src.kind]
    try:
        if src.kind == "gnews":
            async with _gnews_lock:
                items = await fn(src)
                await asyncio.sleep(4)
        elif src.kind == "youtube":
            async with _yt_sem:
                items = await fn(src)
        else:
            items = await fn(src)
        if src.kind != "trends":
            new, touched = pipeline.insert_items(items)
            db.source_ok(src.key, new)
            _touched.update(touched)
            if new or touched:
                _wake.set()
        else:
            _wake.set()
    except Exception as e:
        log.warning("source %s failed: %s", src.key, e)
        db.source_err(src.key, f"{type(e).__name__}: {e}")


async def source_loop(src) -> None:
    await asyncio.sleep(random.uniform(0, min(60, src.every / 4)))  # spread the first round
    while True:
        await _collect(src)
        await asyncio.sleep(src.every * random.uniform(0.9, 1.1))


async def process_loop() -> None:
    """Group new items into stories and rescore whatever changed. Wakes on new items or every 60s."""
    while True:
        try:
            await asyncio.wait_for(_wake.wait(), timeout=60)
        except asyncio.TimeoutError:
            pass
        _wake.clear()
        await asyncio.sleep(3)  # let a burst of sources land together
        try:
            t = time.time()
            changed = await pipeline.process()
            changed |= _touched
            _touched.clear()
            changed |= bluesky.touched
            bluesky.touched.clear()
            if changed:
                await asyncio.to_thread(pipeline.recompute, changed)  # Breakpad sends no push alerts
            db.kv_set("last_cycle", {"at": time.time(), "changed": len(changed), "secs": round(time.time() - t, 2)})
            if llm.urgent_needed():
                asyncio.create_task(llm.score_once())
        except Exception:
            log.exception("processing failed")


async def periodic(name: str, every: float, fn, initial_delay: float = 30) -> None:
    await asyncio.sleep(initial_delay)
    while True:
        try:
            res = fn()
            if asyncio.iscoroutine(res):
                res = await res
            if isinstance(res, set) and res:
                _touched.update(res)
                _wake.set()
        except Exception:
            log.exception("%s failed", name)
        await asyncio.sleep(every)


def _ai_interval() -> float:
    return max(15 * 60, 86400 / max(1, config.AI_DAILY_LIMIT - 2))


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    tasks = [asyncio.create_task(source_loop(s)) for s in SOURCES]
    tasks += [
        asyncio.create_task(process_loop()),
        asyncio.create_task(periodic("ranks", 300, lambda: asyncio.to_thread(pipeline.refresh_ranks), 120)),
        asyncio.create_task(periodic("previews", 120, enrich.previews, 90)),
        asyncio.create_task(periodic("hn comments", 180, enrich.hn_discussions, 120)),
        asyncio.create_task(periodic("youtube search", 600, enrich.youtube_search, 300)),
        asyncio.create_task(periodic("ai", _ai_interval(), llm.score_once, 240)),
        asyncio.create_task(periodic("indexnow", 900, seo.indexnow_ping, 900)),
        asyncio.create_task(periodic("cleanup", 6 * 3600, lambda: asyncio.to_thread(pipeline.cleanup), 600)),
        asyncio.create_task(bluesky.run()),
    ]
    log.info("Breakpad started: %d sources, AI=%s, YouTube API=%s, site=%s", len(SOURCES), llm.provider(),
             bool(config.YOUTUBE_API_KEY), config.PUBLIC_URL)
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="Breakpad", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(router)
app.add_middleware(GZipMiddleware, minimum_size=800)

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
       "frame-src https://www.youtube-nocookie.com; connect-src 'self'; font-src 'self'; object-src 'none'; "
       "base-uri 'self'; form-action 'self'; frame-ancestors 'none'; upgrade-insecure-requests")
ALLOWED_HOSTS = {urlparse(config.PUBLIC_URL).hostname, "localhost", "127.0.0.1"}


# ------------------------------------------------------------------ rate limiting
class RateLimiter:
    """Per-visitor token bucket. Cloudflare absorbs floods first; this stops anything that gets through
    (or a single abusive visitor) from tiring out the server."""

    def __init__(self, per_min: int, burst: int):
        self.rate = per_min / 60.0
        self.burst = burst
        self.buckets: dict[str, tuple[float, float]] = {}
        self.swept = time.monotonic()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        tokens, last = self.buckets.get(key, (self.burst, now))
        tokens = min(self.burst, tokens + (now - last) * self.rate)
        if tokens < 1:
            self.buckets[key] = (tokens, now)
            return False
        self.buckets[key] = (tokens - 1, now)
        if now - self.swept > 300:  # forget idle visitors every few minutes, never per request
            self.swept = now
            cutoff = now - 600
            self.buckets = {k: v for k, v in self.buckets.items() if v[1] > cutoff}
        return True


# Generous: in Bangladesh many phones share one carrier IP (CGNAT), and Cloudflare serves most reads from cache anyway.
_api_limit = RateLimiter(config.RATE_LIMIT_PER_MIN, burst=150)
_page_limit = RateLimiter(300, burst=100)
_write_limit = RateLimiter(10, burst=5)


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "?"
    if config.TRUST_PROXY and peer in ("127.0.0.1", "::1"):
        return request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", peer).split(",")[0].strip()
    return peer


@app.middleware("http")
async def guard(request: Request, call_next):
    host = (request.headers.get("host") or "").split(":")[0].lower()
    if host not in ALLOWED_HOSTS:
        return PlainTextResponse("Unknown host", status_code=421)
    path = request.url.path
    if config.HTTPS and config.TRUST_PROXY and '"scheme":"http"' in request.headers.get("cf-visitor", "").replace(" ", ""):
        # Visitor reached Cloudflare over plain http: send them to https (only this site, not the whole zone).
        target = config.PUBLIC_URL + path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(target, status_code=301, headers={"Cache-Control": "public, max-age=86400"})
    ip = client_ip(request)
    if request.method not in ("GET", "HEAD", "POST"):
        return PlainTextResponse("Method not allowed", status_code=405)
    head = request.method == "HEAD"
    if head:
        # Route HEAD like GET (uptime checkers, crawlers), then restore it so the server sends no body.
        request.scope["method"] = "GET"
    if request.method == "POST":
        # Writes are tiny JSON bodies: refuse anything without a declared small size (no endless chunked uploads).
        size = request.headers.get("content-length", "")
        if not size.isdigit() or int(size) > 4096 or "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
        if not _write_limit.allow(ip):
            return JSONResponse({"detail": "Too many requests"}, status_code=429, headers={"Retry-After": "60"})
    elif path.startswith("/api/"):
        if not _api_limit.allow(ip):
            return JSONResponse({"detail": "Too many requests"}, status_code=429, headers={"Retry-After": "30"})
    elif not path.startswith(("/icons/", "/app.js", "/styles.css", "/sw.js", "/manifest")):
        if not _page_limit.allow(ip):
            return PlainTextResponse("Too many requests", status_code=429, headers={"Retry-After": "30"})
    resp = await call_next(request)
    if head:
        request.scope["method"] = "HEAD"
    h = resp.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["Referrer-Policy"] = "strict-origin-when-cross-origin"
    h["X-Frame-Options"] = "DENY"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"
    if config.HTTPS:
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if not path.startswith("/api/"):
        h.setdefault("Content-Security-Policy", CSP)
    if "cache-control" not in h:
        if path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
        elif path.startswith("/icons/"):
            h["Cache-Control"] = "public, max-age=604800"
        else:
            # App files revalidate (cheap with ETag), so an update shows on the next load.
            h["Cache-Control"] = "no-cache"
    return resp


# ------------------------------------------------------------------ pages (server-rendered for search engines)
SORT_Q = Query("top", pattern="^(top|hot|trending|latest)$")


@app.get("/", include_in_schema=False)
def home(sort: str = SORT_Q):
    return seo.page_feed("general", None, sort)


@app.get("/news", include_in_schema=False)
def news(sort: str = SORT_Q):
    # The separate News tab is gone: world news lives in the one feed and on its World topic page.
    return RedirectResponse("/topic/world" + (f"?sort={sort}" if sort != "top" else ""), status_code=301)


# Islam and Philosophy became filters of Spirituality.
_MOVED = {"islamic": "", "philosophy": "mind", "cosmos": "universe"}


@app.get("/topic/{cat}", include_in_schema=False)
def topic(cat: str, sort: str = SORT_Q, f: str | None = Query(None, max_length=10),
          type: str = Query("all", pattern="^(all|video|article)$")):
    if cat in _MOVED:
        q = "&".join(x for x in (f"f={_MOVED[cat]}" if _MOVED[cat] else "", f"sort={sort}" if sort != "top" else "") if x)
        return RedirectResponse("/topic/spirituality" + (f"?{q}" if q else ""), status_code=301)
    if cat not in TOPICS:
        return seo.page_not_found()
    return seo.page_feed("general", cat, sort, f if f in SPIRIT_FILTERS else None, type)


@app.get("/story/{sid}", include_in_schema=False)
def story_short(sid: int, request: Request):
    return seo.page_story(request, sid, None)


@app.get("/story/{sid}/{slug}", include_in_schema=False)
def story_page(sid: int, slug: str, request: Request):
    return seo.page_story(request, sid, slug)


@app.get("/about", include_in_schema=False)
def about():
    return seo.page_about()


for _name in seo.STATIC_PAGES:
    def _make(name):
        def handler(request: Request):
            return seo.page_static(name, request)
        return handler
    app.add_api_route(f"/{_name}", _make(_name), methods=["GET"], include_in_schema=False)


@app.get("/index.html", include_in_schema=False)
def index_html():
    return RedirectResponse("/", status_code=301)


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return seo.robots()


@app.get("/llms.txt", include_in_schema=False)
def llms():
    return seo.llms()


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap():
    return seo.sitemap()


@app.get(f"/{config.INDEXNOW_KEY}.txt", include_in_schema=False)
def indexnow_key():
    return seo.indexnow_key()


@app.get("/BingSiteAuth.xml", include_in_schema=False)
def bing_site_auth():
    if not config.BING_SITE_VERIFICATION:
        raise StarletteHTTPException(404)
    body = f'<?xml version="1.0"?>\n<users>\n\t<user>{config.BING_SITE_VERIFICATION}</user>\n</users>'
    return Response(body, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})


@app.get("/.well-known/security.txt", include_in_schema=False)
def security_txt():
    return PlainTextResponse(f"Contact: {config.PUBLIC_URL}/about\nExpires: 2027-12-31T00:00:00Z\n"
                             f"Preferred-Languages: en\n")


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


@app.exception_handler(404)
async def not_found(request: Request, exc):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": getattr(exc, "detail", "Not found")}, status_code=404)
    return seo.page_not_found()


@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, exc):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Invalid request"}, status_code=422)
    return seo.page_not_found()


@app.exception_handler(Exception)
async def server_error(request: Request, exc):
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Something went wrong"}, status_code=500)


app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=False), name="static")
