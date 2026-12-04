"""Text helpers: cleaning, url keys, keyword extraction, brain-rot and tutorial detection."""
from __future__ import annotations

import html
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_BLOCK = re.compile(r"</?(p|br|div|li|h\d|blockquote)[^>]*>", re.I)


def strip_html(s: str | None, keep_paragraphs: bool = False) -> str:
    if not s:
        return ""
    if keep_paragraphs:
        s = _BLOCK.sub("\n", s)
    s = _TAG.sub(" ", s)
    s = html.unescape(s)
    if keep_paragraphs:
        lines = [_WS.sub(" ", ln).strip() for ln in s.split("\n")]
        return "\n".join(ln for ln in lines if ln)
    return _WS.sub(" ", s).strip()


def clip(s: str, n: int) -> str:
    s = s.strip()
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0].rstrip(",.;:-–—")
    return cut + "…"


_TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref", "cmpid", "at_medium",
             "at_campaign", "fbclid", "gclid", "ocid", "src", "smid"}


def url_key(url: str) -> str:
    """Normalize a url so the same article from two feeds gets one key."""
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    host = p.netloc.lower().removeprefix("www.").removeprefix("m.")
    qs = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=False) if k.lower() not in _TRACKING]
    path = p.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, urlencode(qs), ""))


# API keys and tokens that could ride along in an error message (a URL with ?key=..., a Google key, a bearer token).
_SECRET = re.compile(r"(?i)((?:[?&;]|\b)(?:key|api_key|apikey|access_token|token)=)[^&\s'\"]+"
                     r"|AIza[0-9A-Za-z_\-]{30,}|(bearer\s+)[A-Za-z0-9._\-]{8,}")


def redact(text: str) -> str:
    """Error text with any key or token replaced, so it can be logged or stored without leaking a secret."""
    return _SECRET.sub(lambda m: (m.group(1) or m.group(2) or "") + "REDACTED", text)


def safe_url(url: str | None) -> str:
    if not url:
        return ""
    url = url.strip()
    return url if url.startswith(("https://", "http://")) else ""


def host_of(url: str) -> str:
    try:
        return urlsplit(url).netloc.lower().removeprefix("www.")
    except ValueError:
        return ""


STOP = set("""
a an the and or but if of on in at to for from by with without about after before over under into onto up down out
is are was were be been being am do does did doing have has had having will would can could should may might must
this that these those it its it's he she they them his her their we our you your i me my mine not no yes as than then
so too very just also more most less least new news says said say amid after over vs via how why what when where who
which while up off says report reports reported update live latest watch video first last one two three year years
day days week weeks month months today yesterday tomorrow now here there get gets got make makes made take takes
""".split())

_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-\.\+']*[A-Za-z0-9+]|[A-Za-z0-9]")


def tokens(s: str) -> list[str]:
    return [t.lower().strip(".'") for t in _TOKEN.findall(s)]


def anchor_terms(title: str) -> set[str]:
    """Distinctive terms: capitalized words not at sentence start, and words with digits (model names, years)."""
    out: set[str] = set()
    words = _TOKEN.findall(title)
    for i, w in enumerate(words):
        lw = w.lower().strip(".'")
        if lw in STOP or len(lw) < 3:
            continue
        has_digit = any(ch.isdigit() for ch in w)
        if has_digit and not re.fullmatch(r"\d{1,2}", w):
            out.add(lw)
        elif w[0].isupper() and (i > 0 or w.isupper() or sum(c.isupper() for c in w) > 1):
            out.add(lw)
    return out


def keywords(title: str) -> set[str]:
    return {t for t in tokens(title) if t not in STOP and len(t) >= 3}


# --- brain rot -------------------------------------------------------------------
_BRAINROT = re.compile(
    r"\b(kardashian|celebrity|celebrities|gossip|red carpet|reality (tv|show)|love island|bachelor(ette)?|"
    r"horoscope|zodiac|astrology|tiktok trend|viral video|went viral|goes viral|meme|memes|influencer|"
    r"onlyfans|dating app|breakup|boyfriend|girlfriend|wardrobe malfunction|outfit|fashion week|met gala|"
    r"box office|trailer|teaser|netflix series|season finale|spoilers?|rapper|pop star|grammy|oscars?|emmy|"
    r"wwe|royal baby|prince harry|meghan markle|taylor swift|beyonc[eé]|lottery|jackpot|powerball|"
    r"black friday deals?|cyber monday|best deals|deal alert|% off|coupon|gift guide|wordle|nyt connections|"
    r"crossword|quiz|spotify wrapped|wrapped 20\d\d)\b",
    re.I,
)
_SPORTS = re.compile(
    r"\b(premier league|la liga|serie a|bundesliga|champions league|nfl|nba|mlb|nhl|ufc|f1 |formula one|"
    r"cricket score|ipl|bpl|goal of the|transfer news|match report|vs\.? .* (live|score)|fixture|"
    r"quarterback|touchdown|striker|midfielder|playoffs?|grand slam|wimbledon|world series|super bowl|"
    r"ballon d'or|player of the year|hat-trick|derby|man utd|manchester united|manchester city|arsenal|chelsea|"
    r"liverpool fc|tottenham|real madrid|barcelona|bayern|psg|messi|ronaldo|world cup qualif\w*|test match|odi|t20)\b",
    re.I,
)


def brainrot_penalty(title: str, summary: str = "") -> float:
    t = f"{title} {summary[:200]}"
    p = 0.0
    if _BRAINROT.search(t):
        p += 2.5
    if _SPORTS.search(t):
        p += 2.0
    if _ROUNDUP.match(title.strip()):
        p += 2.0
    if _BAIT.search(title):
        p += 2.0
    return p


# Newsletter shells with no news of their own ("Morning recap", "Daily briefing", "Bartleby newsletter: ...").
# Debate and outrage bait ("Atheist Confronts Muslim!", "Gets DESTROYED") and channel fundraising appeals.
_BAIT = re.compile(
    r"\b(confronts?|confronted|destroy(s|ed)|humiliat\w*|gets? (humbled|schooled|owned|exposed)|left speechless|"
    r"leaves? \w+ speechless|unexpected answers?|close-minded|triggered|owns? (an? )?(atheist|christian|muslim)|"
    r"(atheist|christian|muslim|jew|hindu) (vs\.?|versus) |please watch this|support (us|our channel)|donate now)\b",
    re.I,
)
_ROUNDUP = re.compile(
    r"^(?:(?:the\s+)?(?:morning|evening|afternoon|daily|weekly|weekend|today'?s)\s+(?:recap|briefing|brief|digest|roundup|round-up|"
    r"update|wrap|newsletter|headlines)\b|[\w' ]{0,30}\bnewsletter:|(?:live|as it happened):?\s*$)", re.I)


_TUTORIAL = re.compile(
    r"\b(tutorial|how to|how-to|guide|getting started|walkthrough|walk-through|hands[- ]on|step[- ]by[- ]step|"
    r"crash course|course|explained|beginner'?s?|setup|set up|install|build (a|an|your)|learn|deep dive|"
    r"in \d+ minutes|full course|demo)\b",
    re.I,
)


def is_tutorial(title: str) -> bool:
    return bool(_TUTORIAL.search(title))


# --- category hints from text (used when AI has not scored a story) -------------
_CAT_RULES = [
    ("ai", re.compile(r"\b(ai|a\.i\.|artificial intelligence|llm|llms|gpt[\w\-\.]*|chatgpt|openai|anthropic|claude|gemini|"
                      r"deepmind|mistral|llama|qwen|deepseek|grok|xai|hugging ?face|machine learning|neural|"
                      r"transformer|diffusion|agi|chatbot|copilot|agentic|ai agents?|inference|fine-?tun\w*|"
                      r"foundation model|language model|reasoning model|nvidia)\b", re.I)),
    ("tech", re.compile(r"\b(apple|google|microsoft|amazon|meta|tesla|software|hardware|chip|chips|semiconductor|"
                        r"smartphone|iphone|android|linux|windows|open source|github|programming|developer|"
                        r"cyber|hack|hackers|vulnerability|encryption|cryptography|post-quantum|quantum computing|browser|cloud)\b", re.I)),
    ("islamic", re.compile(r"\b(islam|islamic|muslim|muslims|quran|qur'an|hadith|sunnah|prophet muhammad|ramadan|eid|"
                           r"hajj|umrah|mosque|masjid|imam|salah|dua|ummah|sharia|fiqh|tafsir|seerah|allah|jummah|"
                           r"zakat|sadaqah|tawheed|iman)\b", re.I)),
    ("science", re.compile(r"\b(scientists?|researchers?|study finds|physics|quantum physics|astronom\w*|nasa|esa|telescope|"
                           r"spacecraft|galaxy|planet|asteroid|genome|gene|dna|protein|vaccine|virus|quantum physics|"
                           r"climate|fossil|species|mathematician|theorem|biology|chemistry|neuroscience)\b", re.I)),
    ("business", re.compile(r"\b(stocks?|shares|markets?|economy|economic|inflation|interest rates?|fed|central bank|"
                            r"gdp|ipo|earnings|revenue|bitcoin|crypto|oil prices|tariffs?|trade deal|acquisition|"
                            r"merger|valuation|startup|funding round|raises \$)\b", re.I)),
    ("philosophy", re.compile(r"\b(philosophy|philosopher|ethics|metaphysics|epistemology|stoic\w*|existential\w*|"
                              r"consciousness|free will|morality|meaning of life|virtue|kant|plato|aristotle|"
                              r"nietzsche|socrates|wittgenstein)\b", re.I)),
]

# Topic checks for mixed sources (an Islamic blog's politics post, an Aeon essay on cement, a Quanta piece on cells).
TOPIC_RX = {
    # Faith and practice, not just the word "Muslim": "Muslim voters" is politics, "Ramadan" is not.
    "islamic": re.compile(
        r"\b(islam|islamic|quran|qur'an|qur.an|hadith|hadiths|sunnah|prophet|prophets|ramadan|eid|hajj|umrah|mosque|"
        r"mosques|masjid|imam|salah|salat|prayer|prayers|dua|duas|sharia|shariah|fiqh|tafsir|seerah|sirah|allah|"
        r"jummah|jumu.ah|zakat|zakah|sadaqah|charity|tawheed|tawhid|iman|taqwa|dhikr|sabr|tawbah|repentance|ihsan|"
        r"akhirah|jannah|paradise|hereafter|angels?|surah|ayah|ayat|verse|verses|revelation|halal|haram|sahaba|"
        r"companions|scholar|scholars|sheikh|shaykh|ustadh|faith|worship|spiritual\w*|soul|heart|ummah|sins?|"
        r"fasting|ibadah|adhkar|khutbah|sermon|seekers|knowledge)\b", re.I),
    "philosophy": re.compile(
        r"\b(philosoph\w*|metaphysic\w*|epistemolog\w*|ethic\w*|moral\w*|virtue\w*|wisdom|stoic\w*|existential\w*|"
        r"free will|meaning|purpose|consciousness|conscious|mind|minds|mental|thought|thoughts|thinking|reason|"
        r"reasoning|logic|self|selves|identity|soul|souls|god|gods|divine|faith|belief|beliefs|religio\w*|spiritual\w*|"
        r"afterlife|mortality|death|dying|grief|happiness|wellbeing|love|loneliness|attention|emotion\w*|psycholog\w*|"
        r"memory|memories|dream\w*|meditat\w*|kant|plato|aristotle|nietzsche|socrates|wittgenstein|descartes|spinoza|"
        r"hume|confucius|buddh\w*|sufi\w*|rumi|ghazali|avicenna|ibn sina|averroes|ibn rushd)\b", re.I),
    # Strong words count anywhere; looser ones (gravity, reality) only in the headline. Plain "physics" is not
    # enough: "Can physics help you avoid getting sick" is not about the universe.
    "cosmos": re.compile(
        r"\b(universe|universes|cosmos|cosmic|cosmolog\w*|big bang|black holes?|dark matter|dark energy|quantum|"
        r"spacetime|space-time|relativity|einstein|multiverse|string theory|particle physics|theoretical physics|"
        r"fundamental physics|laws of physics|entropy|arrow of time|nature of time|time travel|galax\w*|neutrinos?|"
        r"quarks?|gluons?|higgs|wormholes?|cosmic inflation|fine-tuned universe|origin of life|nature of reality|"
        r"consciousness|exoplanets?|alien life|extraterrestrial|gravitational waves?)\b", re.I),
}
_COSMOS_TITLE = re.compile(r"\b(gravity|reality|infinity|simulation hypothesis|physicists?|photons?|electrons?|"
                           r"antimatter|spacetime|the stars)\b", re.I)
# Where an off-topic item from a mixed source goes instead.
TOPIC_FALLBACK = {"islamic": "world", "philosophy": "culture", "cosmos": "science"}
# Topical feeds keep their own category (a Kiplinger piece on stocks is Money, not Business).
_REFINABLE = {"world", "ai", "tech", "science", "business"}


def topic_match(category: str, text: str, title: str = "") -> bool:
    rx = TOPIC_RX.get(category)
    if not rx:
        return False
    return bool(rx.search(text) or (category == "cosmos" and _COSMOS_TITLE.search(title or text[:120])))


def guess_category(title: str, summary: str, default: str, strict: bool = False) -> str:
    """Refine a source's default category from the headline. World news about AI becomes AI, etc.

    strict: the source mixes subjects, so an item stays in its spiritual default only if it is about it.
    """
    t = f"{title} {summary[:300]}"
    if strict and default in TOPIC_RX:
        if topic_match(default, t, title):
            return default
        if default == "philosophy" and topic_match("cosmos", t, title):
            return "cosmos"
        if default == "cosmos" and topic_match("philosophy", title):
            return "philosophy"
        return TOPIC_FALLBACK[default]
    if default not in _REFINABLE:
        return default
    for cat, rx in _CAT_RULES:
        if cat in ("islamic", "philosophy"):
            # Only Islamic or philosophical sources fill those: news involving Muslims is still news.
            continue
        if rx.search(t):
            if default == "world" and cat in ("tech", "business"):
                # World news mentioning "markets" or "cyber" stays World unless it is clearly about it.
                if len(rx.findall(t)) < 2:
                    continue
            return cat
    return default


NSFW = re.compile(
    r"\b(porn|nsfw|nude|nudes|sex|sexy|horny|onlyfans|dildo|xxx|fetish|cum|cock|pussy|boobs|hentai|"
    r"escort|camgirl|18\+)\b",
    re.I,
)


# Feed entries that are never stories.
SKIP_TITLE = re.compile(
    r"^(APOD:|Author Correction|Publisher Correction|Correction|Retraction|Expression of Concern|Matters Arising|"
    r"Reply to|News - |Daily briefing|Sponsored|Podcast:|Quiz:|Crossword)",
    re.I,
)
REPORTAGE_PREFIX = re.compile(r"^(Watch|Live|Video|In pictures|Listen|Photos|LIVE|Live updates)\s*[:|-]\s*", re.I)


# Names too common to identify one story (used by clustering and Bluesky matching).
COMMON_ENTITIES = {
    "trump", "biden", "us", "uk", "usa", "china", "russia", "israel", "ukraine", "gaza", "ai", "google", "apple",
    "microsoft", "amazon", "meta", "openai", "anthropic", "nvidia", "president", "government", "elon", "musk",
    "india", "iran", "eu", "europe", "america", "american", "chatgpt", "claude", "gemini", "congress", "senate",
    "white", "house", "pentagon", "un", "nato", "bbc", "reuters", "tesla", "spacex", "x", "github", "hugging",
    "face", "netanyahu", "putin", "zelensky", "xi", "london", "washington", "beijing", "moscow", "new", "york",
}


# A new version of a frontier model family being released: the core "within minutes" case.
MODEL_RELEASE = re.compile(
    r"\b(gpt[- ]?\d[\w.\-]*|o\d(?:-\w+)?|claude[\w ]{0,12}\d[\d.]*|gemini[\w ]{0,6}\d[\d.]*|gemma[- ]?\d[\w.]*|"
    r"llama[- ]?\d[\w.]*|grok[- ]?\d[\w.]*|qwen[- ]?\d[\w.\-]*|deepseek[- ]?[vr]\d[\w.]*|mistral[\w ]{0,10}\d[\w.]*|"
    r"phi[- ]?\d[\w.]*|kimi[- ]?k?\d[\w.]*|sora[- ]?\d|veo[- ]?\d|imagen[- ]?\d|midjourney v\d)\b"
    r".{0,80}\b(launch\w*|release\w*|reveal\w*|unveil\w*|introduc\w*|announc\w*|debut\w*|rolls? out|now available|ships?)\b"
    r"|\b(launch\w*|release\w*|reveal\w*|unveil\w*|introduc\w*|announc\w*|debut\w*|rolls? out)\b.{0,60}"
    r"\b(gpt[- ]?\d[\w.\-]*|claude[\w ]{0,12}\d[\d.]*|gemini[\w ]{0,6}\d[\d.]*|llama[- ]?\d[\w.]*|grok[- ]?\d[\w.]*|"
    r"qwen[- ]?\d[\w.\-]*|deepseek[- ]?[vr]\d[\w.]*|mistral[\w ]{0,10}\d[\w.]*)\b",
    re.I,
)
_MATCHUP = re.compile(r"^[\w .'\-]{2,30} vs\.? [\w .'\-]{2,30}$", re.I)


def is_matchup(term: str) -> bool:
    """'bochum vs augsburg': a sports fixture search."""
    return bool(_MATCHUP.match(term.strip()))
