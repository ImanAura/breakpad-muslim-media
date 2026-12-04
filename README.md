<div align="center">

<img src="docs/images/banner.png" alt="Breakpad Muslim Media: calm world news for Muslims, without social media. World, AI, Tech, Science, Islam, Opportunity, Markets." width="100%">

# Breakpad Muslim Media

**Calm world news for Muslims, without social media.**<br>
Only what matters, ranked by importance and never by likes. Free, open source, and it runs on your own computer.

[![CI](https://github.com/ImanAura/breakpad-muslim-media/actions/workflows/ci.yml/badge.svg)](https://github.com/ImanAura/breakpad-muslim-media/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-79a17c)](LICENSE)
![Windows, macOS, Linux](https://img.shields.io/badge/runs%20on-Windows%20%7C%20macOS%20%7C%20Linux-167361)
![No ads, no tracking](https://img.shields.io/badge/no%20ads-no%20tracking-ccaf72)
![Python 3.12](https://img.shields.io/badge/python-3.12-5fa79a)

[**Start it**](#start-it-in-3-steps) ·
[Screenshots](#screenshots) ·
[Features](#features) ·
[Privacy](#privacy-and-security) ·
[How it ranks news](#how-breakpad-decides-what-matters) ·
[Gift the creator](#gift-the-creator)

</div>

---

**Breakpad Muslim Media** (Breakpad for short) is a free, open-source news reader for Muslims who have left social
media, or never wanted it, but still want to know what is happening in the world. It replaces Facebook, Instagram,
YouTube and TikTok feeds with one calm page:

|   |   |
|---|---|
| 🌍 **Only what matters** | World news, AI and tech, science, business and markets, Islam, and real opportunities such as scholarships, fellowships and remote jobs. |
| ⚖️ **Ranked by importance** | Never by likes, views or "engagement". Every story shows the numbers behind its score. |
| 🚫 **No brain rot** | No entertainment, celebrity gossip, sports scores or memes. |
| 🔒 **No ads, no accounts, no tracking** | No endless scroll either: the feed ends when you are caught up. |
| 🕌 **Every day** | Prayer times for your city, a verse of the Quran in Arabic and English (Saheeh International), and a hadith. |

## Screenshots

<table>
  <tr>
    <td width="66%"><img src="docs/images/desktop-home.png" alt="Breakpad on a computer: the feed ranked by importance, with prayer times and the verse of the day on the right"></td>
    <td width="34%"><img src="docs/images/mobile-today.png" alt="Breakpad on a phone: prayer times, verse of the day and hadith, followed by Islamic talks"></td>
  </tr>
  <tr>
    <td><img src="docs/images/desktop-story.png" alt="A story page: every outlet that covered the event, the discussion and a timeline"></td>
    <td><img src="docs/images/mobile-home.png" alt="Breakpad on a phone: the main feed"></td>
  </tr>
</table>

<sub>Screenshots taken with images switched off. Breakpad shows each publisher's own photos when you run it.</sub>

## Who it is for

- **Muslims who quit social media** for their deen, their time or their peace of mind, and do not want to fall
  behind on world events.
- **Anyone on a digital detox** who wants news without addictive design.
- **Students and professionals** who want AI, tech and science news, scholarships and opportunities, without doom
  scrolling.
- **Families** who want a clean news source at home: no ads, no comment sections, no trending gossip.

## Start it in 3 steps

Works on **Windows, macOS and Linux**. Nothing to configure, no account, no API key.

**1. Download.** Click the green **Code** button at the top of this page, then **Download ZIP**, and unzip it.
(Or, if you use git: `git clone https://github.com/ImanAura/breakpad-muslim-media.git`.)

**2. Double-click the starter** in the unzipped folder:

| Your computer | Double-click |
|---|---|
| 🪟 Windows | `start-breakpad.bat` |
| 🍎 macOS | `start-breakpad.command` |
| 🐧 Linux | `start-breakpad.sh` (or run `bash start-breakpad.sh` in a terminal) |

**3. Wait for your browser to open.** The first start takes a few minutes: the starter installs
[uv](https://docs.astral.sh/uv/) (a free tool that sets up the right Python by itself), then Breakpad downloads a
small AI model (about 90 MB) that runs on your own computer. Later starts take seconds.

Keep the starter's window open while you use Breakpad, and close it to stop Breakpad. Breakpad is always at
**http://localhost:8000**, and only your own computer can open it. For your own prayer times, open **Settings** once
and type your city.

> [!NOTE]
> Windows and macOS may warn you the first time you open a file downloaded from the internet. On Windows choose
> **More info**, then **Run anyway**. On macOS, right-click the file and choose **Open**. If a starter does not
> open at all, use the terminal commands below instead.

<details>
<summary><b>Start it from a terminal instead</b></summary>

Install uv once:

- Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- macOS or Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`

Then:

```bash
cd breakpad-muslim-media/backend
uv run uvicorn breakpad.main:app --port 8000
```

Open http://localhost:8000. Press Ctrl+C to stop.

</details>

<details>
<summary><b>Start it with Docker</b></summary>

```bash
git clone https://github.com/ImanAura/breakpad-muslim-media.git
cd breakpad-muslim-media
docker compose up -d
```

Open http://localhost:8000. Stories are kept in a Docker volume between restarts.

</details>

## Features

- **Feed**: the most important stories across every topic, with Islam always near the top.
- **Topics**: World, AI, Tech, Science, Business, Money, Health, Climate, Space, Culture & education, Opportunity,
  Your country, and **Spirituality** (Islam, Mind & philosophy, Universe & science).
- **Sorts**: Top (importance), Hot (important *and* moving now), Trending (fastest-growing coverage) and Latest.
- **Story pages**: one event per page, with every outlet that covered it, the Hacker News discussion, related
  videos from trusted channels, search trends and a timeline.
- **Today card**: prayer times, a verse of the Quran and a hadith, all from public sources and never generated by
  AI. The verse is open by default, a different one appears each time you open Breakpad, and **Another verse**
  shows a new one. Translation: English (Saheeh International) by default, with Bangla in Settings. Prayer times are
  worked out on your computer if the online service is down.
- **Catch up**: the last 24 hours in order of importance.
- **Pulse**: what the world is searching for, and markets (S&P 500, Nasdaq, Dow Jones, gold, Brent oil, Bitcoin,
  Ethereum, US dollar to Bangladeshi taka).
- **Trusted sources only**: 168 sources, including about 100 news feeds (BBC, Al Jazeera, Reuters, AP, UN News, DW,
  The Guardian, Nature and more) and 48 YouTube channels.
- **Islamic channels chosen for teaching, not debate**: Yaqeen Institute, Yasir Qadhi, Nouman Ali Khan, Omar
  Suleiman, Safina Society, Qalam Institute, OnePath Network and others.
- **Install it like an app** on your phone or computer (PWA), dark theme, and stories you have read work offline.
- Saved stories, muted topics and prayer settings stay on your own device.

## Settings and API keys (all optional)

Breakpad works with **no settings at all**. To add more, copy `backend/.env.example` to `backend/.env` and fill
in only what you want. Your keys stay in `backend/.env` on your computer: that file is never uploaded (it is in
`.gitignore`), keys go in request headers rather than URLs, and they are removed from logs.

| Setting | What it adds | Where to get it (free) |
|---|---|---|
| `GEMINI_API_KEY` | An AI importance check and a short, labelled summary for each story | [Google AI Studio](https://aistudio.google.com), then **Get API key** |
| `LLM_BASE_URL`, `LLM_MODEL` | The same with any OpenAI-compatible server instead, for example a local [Ollama](https://ollama.com) | |
| `YOUTUBE_API_KEY` | Videos from trusted channels about the biggest stories | Google Cloud Console: enable *YouTube Data API v3*, then create an API key |
| `GITHUB_TOKEN` | A higher limit for GitHub's trending repositories | GitHub: Settings, Developer settings |
| `OUTBOUND_PROXY` | Sends Breakpad's requests through a proxy, so news sites do not see your home address. **Not needed**: leave it empty and Breakpad uses your normal connection. | For example the free Cloudflare WARP app in proxy mode: `socks5h://127.0.0.1:40000` |
| `PUBLIC_URL` | Your https address, only if you put Breakpad online | |

Restart Breakpad after changing `.env`.

## Privacy and security

- **No accounts and no tracking.** Breakpad keeps no record of who reads what. Saved stories and settings live in
  your browser.
- **It only listens on your own computer** (`127.0.0.1`), so other devices cannot open it unless you choose to put
  it online.
- It only fetches public internet addresses. Links that point at your computer or home network are refused, on
  every redirect.
- Requests to news sites use a plain, generic user agent. If you set a proxy and it goes down, Breakpad stops
  fetching instead of falling back to your home connection.
- Found a security problem? Please report it privately, as described in [SECURITY.md](SECURITY.md).

## How Breakpad decides what matters

Nothing reaches the feed as a raw post:

1. **Collect**: about 100 news feeds and APIs plus 48 trusted YouTube channels, each one line in
   `backend/breakpad/catalog.py`. Shorts, unknown or local outlets and old items are dropped.
2. **Group**: each headline becomes an embedding (all-MiniLM-L6-v2, on your computer). Headlines join one story
   when they mean the same thing *and* name the same people, places or products.
3. **Score (1 to 10)**: from real signals only: how many independent trusted outlets cover it (one outlet alone
   adds nothing), Hacker News discussion, Bluesky posts, Google searches, trusted videos, GitHub stars and
   first-hand announcements. Celebrity, gossip, sports, deals and memes are pushed down.
4. **AI check** (only if you add a key): the AI sees only the collected headlines and is told never to add facts.
   Headlines on cards are always the publishers' own, and AI summaries are labelled.
5. **Rank**: importance squared times freshness. Growing stories stay fresh. Lasting topics such as Islam,
   philosophy and opportunities fade slowly, and world news fades fast.

Search trends and social posts never create a story on their own: they only add weight to stories that a trusted
source started. That is the main gate against brain rot.

<details>
<summary><b>Tuning</b></summary>

The thresholds in `backend/.env.example` (`MIN_SCORE`, `CLUSTER_THRESHOLD` and others) are starting values. After
changing how headlines are grouped, stop Breakpad and regroup everything:

```bash
cd backend
uv run python -m breakpad.cli recluster
uv run python -m breakpad.cli stats
```

</details>

<details>
<summary><b>Put it online (optional)</b></summary>

Breakpad is one Python process with a SQLite database, so a small server or an old PC is enough. Run it as above,
then either:

- use a free [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/),
  which needs no open ports, and set `TRUST_PROXY=true`; or
- put it behind a reverse proxy with HTTPS, such as [Caddy](https://caddyserver.com), and set
  `FORWARDED_ALLOW_IPS` to the proxy's address.

Set `PUBLIC_URL` to your https address so the sitemap and links are correct. Run **one** worker only: the
collectors, the live stream and SQLite live in that one process.

</details>

<details>
<summary><b>Project layout</b></summary>

```
start-breakpad.bat / .command / .sh   double-click starters for Windows, macOS and Linux
backend/breakpad/
  catalog.py    every source (checked by hand), categories, half-lives
  sources.py    collectors: RSS, Google News, YouTube feeds, Hacker News, GitHub, Hugging Face, Google Trends
  pipeline.py   grouping into stories, scoring, ranking, cleanup
  bluesky.py    live stream of public posts, matched to stories
  llm.py        optional AI check (Gemini or OpenAI-compatible) and the scoring guide
  enrich.py     article previews, top Hacker News comments, YouTube search
  spiritual.py  prayer times, Quran verse, hadith (prayercalc.py works them out offline if the service is down)
  seo.py        server-rendered pages, sitemap, robots.txt, llms.txt, IndexNow
  api.py        HTTP API
  main.py       the app and its scheduler
frontend/       the app in the browser (no build step): index.html, app.js, styles.css, sw.js, icons
docs/images/    screenshots and the banner
```

</details>

## Known limits

- "Within minutes" means 2 to 5 minutes: feeds are checked on a timer.
- X, Reddit, Facebook and Instagram have no free way to read them, so Bluesky, Mastodon, Hacker News and YouTube
  stand in.
- Free sources can change or close. Each is one line in `catalog.py`. A failing source is skipped and listed under
  Settings, About, Sources and their health.
- Some Bangladesh-specific extras are built in (Bangla translations, Google Trends for Bangladesh, US dollar to
  taka). Pull requests that add other countries and languages are welcome.

## Contributing

Suggestions for trusted sources (especially Islamic scholars, non-English outlets and regional news), bug reports
and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) to get started.

## Gift the creator

Breakpad is free, with no ads and no tracking, and it will stay that way. If it helps you, you can send a gift in
Bitcoin to the person who made it. Jazakallahu khayran. You can also open this page inside the app: **Gift some
BTC**.

<table>
  <tr>
    <td><img src="frontend/icons/gift-btc-qr.svg" alt="QR code of the Bitcoin address" width="180"></td>
    <td>
      <b>Bitcoin (BTC) address</b><br><br>
      <code>1H9MwsSpAH4v6bdVNYSZuWafac5EZD3DkY</code><br><br>
      Send only Bitcoin, on the Bitcoin network.<br>
      Check that the address starts with <b>1H9M</b> and ends with <b>DkY</b>.<br>
      Every gift is voluntary. Nothing in Breakpad is locked behind it.
    </td>
  </tr>
</table>

## Licence

[MIT](LICENSE), © 2026 ImanAura Studio. Headlines and links belong to their publishers. Breakpad shows short
excerpts and always links to the original.
