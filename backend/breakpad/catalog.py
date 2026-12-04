"""The trusted source list.

Every URL and YouTube channel ID here was fetched and its feed title confirmed on 2026-12-03.
To add a source: fetch the URL, confirm the feed title, then add a line. Each source is a plug-in:
removing a line removes the source and nothing else breaks.

Fields
  key        unique id
  name       display name (the outlet for RSS sources)
  kind       rss | gnews | youtube | hn | trends | github | hf
  url        feed / API url (or channel id for youtube)
  category   default category: one of CATEGORIES at the bottom of this file
  family     signal family used for spike detection: news blog hn youtube trends github hf jobs
  trust      0..1 how much one item from here counts as corroboration
  base       base importance for a story this source starts (see scoring.py)
  every      poll interval in seconds
  news_tab   items from this source make a story eligible for the News tab
  seed       items can start a new story (False = only joins existing stories)
  lang       content language
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    kind: str
    url: str
    category: str
    family: str
    trust: float = 0.8
    base: float = 2.0
    every: int = 300
    news_tab: bool = False
    seed: bool = True
    lang: str = "en"
    official: bool = False  # first-hand announcements (AI labs)
    extra: dict = field(default_factory=dict)


GN = "https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
GN_TOPIC = "https://news.google.com/rss/headlines/section/topic/{t}?hl=en-US&gl=US&ceid=US:en"

SOURCES: list[Source] = [
    # ---------------- World news (News tab) ----------------
    Source("bbc", "BBC News", "rss", "https://feeds.bbci.co.uk/news/world/rss.xml", "world", "news", 1.0, 3.0, 180, True),
    Source("aljazeera", "Al Jazeera", "rss", "https://www.aljazeera.com/xml/rss/all.xml", "world", "news", 0.95, 3.0, 180, True),
    Source("dw", "DW", "rss", "https://rss.dw.com/rdf/rss-en-world", "world", "news", 0.95, 3.0, 240, True),
    Source("guardian", "The Guardian", "rss", "https://www.theguardian.com/world/rss", "world", "news", 0.95, 3.0, 240, True),
    Source("npr", "NPR", "rss", "https://feeds.npr.org/1004/rss.xml", "world", "news", 0.95, 3.0, 300, True),
    Source("france24", "France 24", "rss", "https://www.france24.com/en/rss", "world", "news", 0.9, 3.0, 300, True),
    # Reuters and AP have no working public feeds; Google News search feeds carry them.
    Source("gn_reuters", "Reuters", "gnews", GN.format(q="when:1d+site:reuters.com"), "world", "news", 1.0, 3.0, 720, True),
    Source("gn_ap", "AP", "gnews", GN.format(q="when:1d+site:apnews.com"), "world", "news", 1.0, 3.0, 720, True),
    Source("gn_world", "Google News World", "gnews", GN_TOPIC.format(t="WORLD"), "world", "news", 0.9, 3.0, 720, True),
    Source("gn_top", "Google News Top stories", "gnews", "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en", "world", "news", 0.9, 3.0, 720, True),
    Source("gn_world_gb", "Google News World (UK)", "gnews", "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-GB&gl=GB&ceid=GB:en", "world", "news", 0.9, 3.0, 900, True),
    Source("gn_world_in", "Google News World (India)", "gnews", "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-IN&gl=IN&ceid=IN:en", "world", "news", 0.9, 3.0, 900, True),
    Source("un_news", "UN News", "rss", "https://news.un.org/feed/subscribe/en/news/all/rss.xml", "world", "news", 0.9, 3.0, 900, True),
    Source("nyt_world", "The New York Times", "rss", "https://www.nytimes.com/services/xml/rss/nyt/World.xml", "world", "news", 0.9, 3.0, 300, True),
    Source("wapo_world", "The Washington Post", "rss", "https://feeds.washingtonpost.com/rss/world", "world", "news", 0.9, 3.0, 600, True),
    Source("cbs_world", "CBS News", "rss", "https://www.cbsnews.com/latest/rss/world", "world", "news", 0.85, 3.0, 600, True),
    Source("sky_world", "Sky News", "rss", "https://feeds.skynews.com/feeds/rss/world.xml", "world", "news", 0.85, 3.0, 600, True),
    Source("mee", "Middle East Eye", "rss", "https://www.middleeasteye.net/rss", "world", "news", 0.8, 3.0, 300, True),
    Source("dawn", "Dawn", "rss", "https://www.dawn.com/feeds/home", "world", "news", 0.75, 2.0, 600),
    Source("thehindu", "The Hindu", "rss", "https://www.thehindu.com/news/international/feeder/default.rss", "world", "news", 0.75, 2.0, 600),
    Source("prothomalo", "Prothom Alo", "rss", "https://en.prothomalo.com/feed/", "world", "news", 0.8, 3.0, 600, True, extra={"region": "BD"}),
    # Bangladesh, but only as covered by international outlets (filtered by TRUSTED_OUTLETS)
    Source("gn_bangladesh", "Google News Bangladesh", "gnews", GN.format(q="Bangladesh+when:1d"), "world", "news", 0.9, 4.0, 900, True),

    # ---------------- AI: official, first-hand ----------------
    Source("openai", "OpenAI", "rss", "https://openai.com/news/rss.xml", "ai", "blog", 1.0, 4.0, 180, official=True),
    Source("deepmind", "Google DeepMind", "rss", "https://deepmind.google/blog/rss.xml", "ai", "blog", 1.0, 4.0, 300, official=True),
    Source("googleai", "Google AI", "rss", "https://blog.google/technology/ai/rss/", "ai", "blog", 0.9, 3.5, 600, official=True),
    Source("hf_blog", "Hugging Face Blog", "rss", "https://huggingface.co/blog/feed.xml", "ai", "blog", 0.8, 2.5, 900),
    Source("nvidia", "NVIDIA Blog", "rss", "https://blogs.nvidia.com/feed/", "ai", "blog", 0.8, 2.5, 900),
    # Labs without their own feed, via Google News restricted to their news paths (whole-site search
    # returns help pages and docs). Meta AI, xAI, Qwen and DeepSeek news paths are not indexed there;
    # their releases reach the feed through Hacker News and press coverage.
    Source("gn_ailabs", "AI labs", "gnews",
           GN.format(q="when:3d+(site:anthropic.com/news+OR+site:anthropic.com/research+OR+site:mistral.ai/news)"),
           "ai", "blog", 1.0, 4.0, 600, official=True),
    Source("mistral", "Mistral AI", "rss", "https://mistral.ai/rss.xml", "ai", "blog", 1.0, 4.0, 600, official=True),
    # The Decoder and Scholars4Dev refuse Cloudflare WARP (which hides the server's address), so they are read
    # through Google News, like Reuters and AP.
    Source("decoder", "The Decoder", "gnews", GN.format(q="when:3d+site:the-decoder.com"), "ai", "news", 0.8, 2.5, 900,
           extra={"trust": 0.8}),
    Source("tc_ai", "TechCrunch AI", "rss", "https://techcrunch.com/category/artificial-intelligence/feed/", "ai", "news", 0.8, 2.5, 600),
    Source("marktechpost", "MarkTechPost", "rss", "https://www.marktechpost.com/feed/", "ai", "news", 0.65, 2.0, 900),
    Source("latent_space", "Latent Space", "rss", "https://www.latent.space/feed", "ai", "blog", 0.8, 2.0, 1800, seed=False),
    Source("importai", "Import AI", "rss", "https://importai.substack.com/feed", "ai", "blog", 0.8, 2.0, 3600, seed=False),
    Source("simonw", "Simon Willison", "rss", "https://simonwillison.net/atom/everything/", "ai", "blog", 0.8, 2.0, 900, seed=False),

    # ---------------- Tech ----------------
    Source("hn", "Hacker News", "hn", "https://hacker-news.firebaseio.com/v0", "tech", "hn", 0.9, 2.0, 120),
    Source("verge", "The Verge", "rss", "https://www.theverge.com/rss/index.xml", "tech", "news", 0.8, 2.0, 300),
    Source("ars", "Ars Technica", "rss", "https://feeds.arstechnica.com/arstechnica/index", "tech", "news", 0.85, 2.0, 300),
    Source("techcrunch", "TechCrunch", "rss", "https://techcrunch.com/feed/", "tech", "news", 0.8, 2.0, 300),
    Source("mittr", "MIT Technology Review", "rss", "https://www.technologyreview.com/feed/", "tech", "news", 0.9, 2.5, 600),
    Source("google_blog", "Google", "rss", "https://blog.google/rss/", "tech", "blog", 0.95, 3.0, 900, official=True),
    Source("apple_news", "Apple Newsroom", "rss", "https://www.apple.com/newsroom/rss-feed.rss", "tech", "blog", 0.95, 3.0, 1800, official=True),
    Source("github_blog", "GitHub Blog", "rss", "https://github.blog/feed/", "tech", "blog", 0.85, 2.5, 1800, official=True),
    Source("engadget", "Engadget", "rss", "https://www.engadget.com/rss.xml", "tech", "news", 0.75, 2.0, 600),
    Source("wired", "WIRED", "rss", "https://www.wired.com/feed/rss", "tech", "news", 0.85, 2.0, 600),
    Source("register", "The Register", "rss", "https://www.theregister.com/headlines.atom", "tech", "news", 0.8, 2.0, 600),
    Source("bleeping", "BleepingComputer", "rss", "https://www.bleepingcomputer.com/feed/", "tech", "news", 0.85, 2.5, 600),
    Source("9to5google", "9to5Google", "rss", "https://9to5google.com/feed/", "tech", "news", 0.7, 1.5, 900),
    Source("9to5mac", "9to5Mac", "rss", "https://9to5mac.com/feed/", "tech", "news", 0.7, 1.5, 900),
    Source("gn_tech", "Google News Tech", "gnews", GN_TOPIC.format(t="TECHNOLOGY"), "tech", "news", 0.8, 2.0, 900),
    Source("github", "GitHub", "github", "https://api.github.com/search/repositories", "tech", "github", 0.6, 2.5, 3600),
    Source("hf", "Hugging Face", "hf", "https://huggingface.co/api/models?sort=trendingScore&limit=20", "ai", "hf", 0.7, 2.5, 1800),
    Source("arxiv_ai", "arXiv cs.AI", "rss", "https://rss.arxiv.org/rss/cs.AI", "ai", "blog", 0.5, 1.0, 3600, seed=False),

    # ---------------- Science ----------------
    Source("nature", "Nature", "rss", "https://www.nature.com/nature.rss", "science", "news", 1.0, 4.0, 900),
    Source("quanta", "Quanta Magazine", "rss", "https://www.quantamagazine.org/feed/", "cosmos", "news", 0.95, 4.0, 1800, extra={"topic_check": True}),
    Source("sciencedaily", "ScienceDaily", "rss", "https://www.sciencedaily.com/rss/top/science.xml", "science", "news", 0.75, 2.5, 1800),
    Source("nasa", "NASA", "rss", "https://www.nasa.gov/news-release/feed/", "space", "news", 0.95, 4.0, 1800),
    Source("phys", "Phys.org", "rss", "https://phys.org/rss-feed/breaking/", "science", "news", 0.7, 1.5, 1800),
    Source("newscientist", "New Scientist", "rss", "https://www.newscientist.com/feed/home/", "science", "news", 0.85, 3.0, 900),
    Source("sciam", "Scientific American", "rss", "https://www.scientificamerican.com/platform/syndication/rss/", "science", "news", 0.9, 3.0, 1200),
    Source("ars_science", "Ars Technica", "rss", "https://feeds.arstechnica.com/arstechnica/science", "science", "news", 0.85, 2.5, 1200),
    Source("sciencealert", "ScienceAlert", "rss", "https://www.sciencealert.com/feed", "science", "news", 0.7, 2.0, 1200),
    Source("livescience", "Live Science", "rss", "https://www.livescience.com/feeds/all", "science", "news", 0.7, 2.0, 1200),
    Source("spacecom", "Space.com", "rss", "https://www.space.com/feeds/all", "space", "news", 0.75, 2.5, 1200),
    Source("gn_science", "Google News Science", "gnews", GN_TOPIC.format(t="SCIENCE"), "science", "news", 0.8, 2.0, 1200),

    # ---------------- Business / markets ----------------
    Source("cnbc", "CNBC", "rss", "https://www.cnbc.com/id/100003114/device/rss/rss.html", "business", "news", 0.85, 2.5, 600),
    Source("cnbc_economy", "CNBC", "rss", "https://www.cnbc.com/id/20910258/device/rss/rss.html", "business", "news", 0.85, 2.5, 900),
    Source("marketwatch", "MarketWatch", "rss", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "business", "news", 0.8, 2.0, 900),
    Source("ft", "Financial Times", "rss", "https://www.ft.com/rss/home", "business", "news", 0.95, 3.0, 600),
    Source("economist_fin", "The Economist", "rss", "https://www.economist.com/finance-and-economics/rss.xml", "business", "news", 0.95, 3.0, 1800),
    Source("economist_biz", "The Economist", "rss", "https://www.economist.com/business/rss.xml", "business", "news", 0.95, 3.0, 1800),
    Source("coindesk", "CoinDesk", "rss", "https://www.coindesk.com/arc/outboundfeeds/rss/", "business", "news", 0.7, 1.5, 900),
    Source("gn_business", "Google News Business", "gnews", GN_TOPIC.format(t="BUSINESS"), "business", "news", 0.8, 2.0, 900),

    # ---------------- Islam ----------------
    Source("muslimmatters", "MuslimMatters", "rss", "https://muslimmatters.org/feed/", "islamic", "blog", 0.85, 4.0, 1800, extra={"topic_check": True}),
    Source("islam21c", "Islam21c", "rss", "https://www.islam21c.com/feed/", "islamic", "blog", 0.85, 4.0, 1800, extra={"topic_check": True}),
    Source("seekers", "SeekersGuidance", "rss", "https://seekersguidance.org/feed/", "islamic", "blog", 0.85, 3.5, 3600),
    Source("aboutislam", "About Islam", "rss", "https://aboutislam.net/feed/", "islamic", "blog", 0.75, 3.5, 3600, extra={"topic_check": True}),
    # Muslim community news is news, not teaching: it joins World stories that news outlets started.
    Source("5pillars", "5Pillars", "rss", "https://5pillarsuk.com/feed/", "world", "news", 0.75, 2.5, 1800),

    # ---------------- Spirituality: mind & philosophy ----------------
    # Essays without a philosophical subject (gold, cement, history) are moved to Culture by text.guess_category.
    Source("aeon", "Aeon", "rss", "https://aeon.co/feed.rss", "philosophy", "blog", 0.9, 4.0, 1800, extra={"topic_check": True}),
    Source("psyche", "Psyche", "rss", "https://psyche.co/feed", "philosophy", "blog", 0.85, 3.5, 1800, extra={"topic_check": True}),
    Source("sep", "Stanford Encyclopedia of Philosophy", "rss", "https://plato.stanford.edu/rss/sep.xml", "philosophy", "blog", 1.0, 3.5, 7200),

    # ---------------- Spirituality: universe & science (cosmology, quantum, consciousness) ----------------
    # Pieces on other subjects fall back to Science, where one magazine alone is not enough for General.
    Source("nautilus", "Nautilus", "rss", "https://nautil.us/feed/", "cosmos", "blog", 0.85, 3.5, 3600, extra={"topic_check": True}),
    Source("bigthink", "Big Think", "rss", "https://bigthink.com/feed/", "cosmos", "blog", 0.75, 3.0, 3600, extra={"topic_check": True}),

    # ---------------- Health ----------------
    Source("stat", "STAT", "rss", "https://www.statnews.com/feed/", "health", "news", 0.9, 3.0, 1200),
    Source("bbc_health", "BBC News", "rss", "https://feeds.bbci.co.uk/news/health/rss.xml", "health", "news", 0.9, 2.5, 1200),
    Source("guardian_health", "The Guardian", "rss", "https://www.theguardian.com/society/health/rss", "health", "news", 0.85, 2.5, 1800),
    Source("sd_health", "ScienceDaily", "rss", "https://www.sciencedaily.com/rss/health_medicine.xml", "health", "news", 0.7, 2.5, 1800, extra={"max_items": 20}),

    # ---------------- Money (personal finance) ----------------
    Source("kiplinger", "Kiplinger", "rss", "https://www.kiplinger.com/feeds/all", "money", "news", 0.8, 3.0, 1800, extra={"max_items": 20}),
    Source("guardian_money", "The Guardian", "rss", "https://www.theguardian.com/money/rss", "money", "news", 0.85, 2.5, 1800),
    Source("nerdwallet", "NerdWallet", "rss", "https://www.nerdwallet.com/blog/feed/", "money", "blog", 0.7, 2.5, 3600),

    # ---------------- Climate ----------------
    Source("carbonbrief", "Carbon Brief", "rss", "https://www.carbonbrief.org/feed/", "climate", "news", 0.95, 3.5, 3600),
    Source("insideclimate", "Inside Climate News", "rss", "https://insideclimatenews.org/feed/", "climate", "news", 0.85, 3.0, 1800),
    Source("grist", "Grist", "rss", "https://grist.org/feed/", "climate", "news", 0.8, 3.0, 1800),
    Source("guardian_env", "The Guardian", "rss", "https://www.theguardian.com/environment/rss", "climate", "news", 0.9, 3.0, 1800),

    # ---------------- Space ----------------
    Source("nasa_all", "NASA", "rss", "https://www.nasa.gov/feed/", "space", "news", 0.9, 2.5, 1800),
    Source("spacenews", "SpaceNews", "rss", "https://spacenews.com/feed/", "space", "news", 0.85, 3.0, 1800),
    Source("guardian_space", "The Guardian", "rss", "https://www.theguardian.com/science/space/rss", "space", "news", 0.9, 3.0, 3600),

    # ---------------- Culture & education ----------------
    Source("openculture", "Open Culture", "rss", "https://www.openculture.com/feed", "culture", "blog", 0.8, 3.5, 3600),
    Source("guardian_edu", "The Guardian", "rss", "https://www.theguardian.com/education/rss", "culture", "news", 0.85, 2.5, 1800),
    Source("edsurge", "EdSurge", "rss", "https://www.edsurge.com/articles_rss", "culture", "news", 0.75, 3.0, 3600, extra={"max_items": 15}),
    Source("classcentral", "Class Central", "rss", "https://www.classcentral.com/report/feed/", "culture", "blog", 0.75, 3.0, 3600),

    # ---------------- Opportunities ----------------
    Source("opportunitydesk", "Opportunity Desk", "rss", "https://opportunitydesk.org/feed/", "opportunity", "jobs", 0.7, 4.0, 3600),
    Source("opp_circle", "Opportunities Circle", "rss", "https://opportunitiescircle.com/feed/", "opportunity", "jobs", 0.65, 3.5, 3600),
    Source("scholars4dev", "Scholars4Dev", "gnews", GN.format(q="when:14d+site:scholars4dev.com"), "opportunity", "jobs",
           0.65, 3.5, 7200, extra={"trust": 0.65}),
    # Work anyone can do: support, sales, marketing, design, operations, writing, freelance. Newest few per fetch.
    Source("wwr_support", "We Work Remotely", "rss", "https://weworkremotely.com/categories/remote-customer-support-jobs.rss", "opportunity", "jobs", 0.6, 3.0, 10800, extra={"max_items": 6, "generalist": True}),
    Source("wwr_sales", "We Work Remotely", "rss", "https://weworkremotely.com/categories/remote-sales-and-marketing-jobs.rss", "opportunity", "jobs", 0.6, 3.0, 10800, extra={"max_items": 6, "generalist": True}),
    Source("wwr_design", "We Work Remotely", "rss", "https://weworkremotely.com/categories/remote-design-jobs.rss", "opportunity", "jobs", 0.6, 3.0, 10800, extra={"max_items": 6, "generalist": True}),
    Source("wwr_ops", "We Work Remotely", "rss", "https://weworkremotely.com/categories/remote-management-and-finance-jobs.rss", "opportunity", "jobs", 0.6, 3.0, 10800, extra={"max_items": 6, "generalist": True}),
    Source("wwr_other", "We Work Remotely", "rss", "https://weworkremotely.com/categories/all-other-remote-jobs.rss", "opportunity", "jobs", 0.6, 3.0, 10800, extra={"max_items": 6, "generalist": True}),
    Source("remotive", "Remotive", "rss", "https://remotive.com/remote-jobs/feed", "opportunity", "jobs", 0.6, 3.0, 7200, extra={"max_items": 10, "generalist": True}),
    Source("opp_africans", "Opportunities for Africans", "rss", "https://www.opportunitiesforafricans.com/feed/", "opportunity", "jobs", 0.65, 3.5, 7200),
    Source("hn_show", "Show HN", "rss", "https://hnrss.org/show?points=150", "tech", "hn", 0.7, 3.0, 1800, extra={"via": "Hacker News"}),
    Source("yc_blog", "Y Combinator", "rss", "https://www.ycombinator.com/blog/rss/", "business", "blog", 0.8, 3.5, 3600),
    Source("producthunt", "Product Hunt", "rss", "https://www.producthunt.com/feed", "tech", "blog", 0.6, 2.5, 3600),

    # ---------------- Google Trends (signal only, never starts a story) ----------------
    Source("mastodon", "Mastodon trending", "mastodon", "https://mastodon.social/api/v1/trends/links?limit=40", "world", "trends", 0.5, 0, 900, seed=False, extra={"geo": "MASTODON"}),
    Source("yt_trending", "YouTube trending", "yt_trending", "https://www.googleapis.com/youtube/v3/videos", "world", "youtube", 0.6, 2.5, 1800, extra={"regions": ["US", "GB", "IN", "BD"], "cats": {"25": "world", "28": "tech"}}),
    Source("trends_bd", "Google Trends BD", "trends", "https://trends.google.com/trending/rss?geo=BD", "world", "trends", 0.5, 0, 900, seed=False, extra={"geo": "BD"}),
    Source("trends_us", "Google Trends US", "trends", "https://trends.google.com/trending/rss?geo=US", "world", "trends", 0.5, 0, 900, seed=False, extra={"geo": "US"}),
    Source("trends_gb", "Google Trends UK", "trends", "https://trends.google.com/trending/rss?geo=GB", "world", "trends", 0.5, 0, 900, seed=False, extra={"geo": "GB"}),
    Source("trends_in", "Google Trends India", "trends", "https://trends.google.com/trending/rss?geo=IN", "world", "trends", 0.5, 0, 900, seed=False, extra={"geo": "IN"}),
]

# YouTube channels: (channel_id, name, category, base importance, lang)
# Channel ids resolved from their @handles and confirmed against the feed title.
YOUTUBE_CHANNELS: list[tuple[str, str, str, float, str]] = [
    # AI and tech
    ("UCbfYPyITQ-7l4upoX8nvctg", "Two Minute Papers", "ai", 4.0, "en"),
    ("UCsBjURrPoezykLs9EqgamOA", "Fireship", "tech", 4.0, "en"),
    ("UCXUPKJO5MZQN11PqgIvyuvQ", "Andrej Karpathy", "ai", 5.0, "en"),
    ("UCNJ1Ymd5yFuUPtn21xtRbbw", "AI Explained", "ai", 4.0, "en"),
    ("UCZHmQk67mSJgfCCTn7xBfew", "Yannic Kilcher", "ai", 3.5, "en"),
    ("UCawZsQWqfGSbCI5yjkdVkTA", "Matthew Berman", "ai", 3.0, "en"),
    ("UCXl4i9dYBrFOabk0xGmbkRA", "Dwarkesh Patel", "ai", 4.0, "en"),
    ("UCP7jMXSY2xbc3KCAE0MHQ-A", "Google DeepMind", "ai", 3.0, "en"),
    ("UCXZCJLdBC09xxGZ6gcdrc6A", "OpenAI", "ai", 3.0, "en"),
    ("UCrDwWp7EBBv4NwvScIpBDOA", "Anthropic", "ai", 3.0, "en"),
    ("UCHlNU7kIZhRgSbhHvFoy72w", "Hugging Face", "ai", 3.0, "en"),
    ("UCgfe2ooZD3VJPB6aJAnuQng", "bycloud", "ai", 3.0, "en"),
    ("UC9-y-6csu5WGm29I7JiwpnA", "Computerphile", "tech", 3.5, "en"),
    ("UC4QZ_LsYcvcq7qOsOhpAX4A", "ColdFusion", "tech", 3.5, "en"),
    ("UCKWaEZ-_VweaEx1j62do_vQ", "IBM Technology", "tech", 3.0, "en"),
    ("UC_x5XG1OV2P6uZZ5FSM9Ttw", "Google for Developers", "tech", 3.0, "en"),
    ("UC8butISFwT-Wl7EV0hUK0BQ", "freeCodeCamp.org", "tech", 3.0, "en"),
    ("UCSHZKyawb77ixDdsGog4iWA", "Lex Fridman", "tech", 3.5, "en"),
    # Science
    ("UCYO_jab_esuFRV4b17AJtAw", "3Blue1Brown", "science", 4.5, "en"),
    ("UCHnyfMqiRRG1u-2MsSQLbXA", "Veritasium", "science", 4.0, "en"),
    ("UCsXVk37bltHxD1rDPwtNM8Q", "Kurzgesagt", "science", 4.0, "en"),
    ("UC1yNl2E66ZzKApQdRuTQ4tw", "Sabine Hossenfelder", "science", 3.5, "en"),
    ("UC7_gcs09iThXybpVgjHZ_7g", "PBS Space Time", "cosmos", 4.0, "en"),
    ("UCTpmmkp1E4nmZqWPS-dl5bg", "Quanta Magazine", "science", 4.0, "en"),
    ("UCZYTClx2T1of7BRZ86-8fow", "SciShow", "science", 3.0, "en"),
    ("UCShHFwKyhcDo3g7hr4f1R8A", "World Science Festival", "cosmos", 3.5, "en"),
    ("UCoxcjq-8xIDTYp3uz647V5A", "Numberphile", "science", 3.0, "en"),
    # Islam: scholars and institutes (teaching, not debate or polemics)
    ("UCLrUV5FkWV8lm9omd5vQApQ", "Yaqeen Institute", "islamic", 4.5, "en"),
    ("UClUa7-iHJNKEM2e_zWYSPQg", "Yasir Qadhi", "islamic", 4.5, "en"),
    ("UCRtiU-lpcBSi-ipFKyfIkug", "Nouman Ali Khan (Bayyinah)", "islamic", 4.5, "en"),
    ("UCB7q05fFj34cOhHDQ2EI_Bg", "Omar Suleiman", "islamic", 4.5, "en"),
    ("UCQHRLH8RQIrdGWMhf5heWiA", "OnePath Network", "islamic", 4.0, "en"),
    ("UC2cX3SmsdWsrRS8t_5zvzEw", "Safina Society", "islamic", 4.0, "en"),
    ("UCVp5Ze24V2iFiUY1y0WtRaA", "Qalam Institute", "islamic", 4.0, "en"),
    ("UCeZBhrU8xHcik0ZgtDwjsdA", "Sapience Institute", "islamic", 4.0, "en"),
    ("UCWJPKXhkcMGXafdtqGx1mEw", "The Thinking Muslim", "islamic", 4.0, "en"),
    ("UCoM0X7GzMIr9tTDIgFoPuuw", "Islam21c", "islamic", 3.5, "en"),
    ("UCz4AXmFeSbi-0vPXI102Q5w", "Muslim Central", "islamic", 3.5, "en"),
    ("UCeCAQhKbU2ETNWxWxB94HgA", "The Muslim Lantern", "islamic", 3.5, "en"),
    ("UC10tjNLZTa3S3u36z13zIWw", "Sheikh Ahmadullah", "islamic", 4.0, "bn"),
    # Mind & philosophy
    ("UCl9StMQ79LtEvlrskzjoYbQ", "Closer To Truth", "philosophy", 4.0, "en"),
    ("UCpvhlSLzg2LT89FNUuN-Sig", "Wireless Philosophy", "philosophy", 3.5, "en"),
    ("UCiRiQGCHGjDLT9FQXFW0I3A", "Academy of Ideas", "philosophy", 3.5, "en"),
    # Opportunity and money
    ("UCcefcZRL2oaA_uBNeo5UOWg", "Y Combinator", "business", 3.5, "en"),
    ("UCLvnJL8htRR1T9cbSccaoVw", "Aswath Damodaran", "business", 4.0, "en"),
    # World news video (joins news stories as videos)
    ("UCNye-wNBqNL5ZzHSJj3l8Bg", "Al Jazeera English", "world", 2.0, "en"),
    ("UC16niRr50-MSBwiO3YDb3RA", "BBC News", "world", 2.0, "en"),
    ("UCW39zufHfsuGgpLviKh297Q", "DW Documentary", "world", 3.5, "en"),
]

for cid, name, cat, base, lang in YOUTUBE_CHANNELS:
    # News channels publish many clips; they only join stories that a news outlet started.
    seed = cat != "world"
    SOURCES.append(Source(f"yt_{cid}", name, "youtube", cid, cat, "youtube", 0.7, base, 900, seed=seed, lang=lang))

SOURCE_BY_KEY = {s.key: s for s in SOURCES}

# Google News carries every outlet; only these are accepted. Value = trust, news_tab membership.
TRUSTED_OUTLETS: dict[str, tuple[float, bool]] = {
    "Reuters": (1.0, True), "AP News": (1.0, True), "Associated Press": (1.0, True), "AP": (1.0, True),
    "BBC": (1.0, True), "BBC News": (1.0, True), "Al Jazeera": (0.95, True), "Al Jazeera English": (0.95, True),
    "DW": (0.95, True), "DW.com": (0.95, True), "Deutsche Welle": (0.95, True), "The Guardian": (0.95, True),
    "NPR": (0.95, True), "France 24": (0.9, True), "FRANCE 24 English": (0.9, True), "AFP": (0.95, True),
    "Bloomberg": (0.95, False), "Bloomberg.com": (0.95, False), "Financial Times": (0.95, False),
    "The Economist": (0.95, False), "The New York Times": (0.9, False), "The Washington Post": (0.9, False),
    "The Wall Street Journal": (0.9, False), "WSJ": (0.9, False), "CNBC": (0.85, False), "CNN": (0.85, False),
    "NBC News": (0.85, False), "ABC News": (0.85, False), "CBS News": (0.85, False), "Axios": (0.85, False),
    "Politico": (0.85, False), "POLITICO": (0.85, False), "The Verge": (0.8, False), "TechCrunch": (0.8, False),
    "Ars Technica": (0.85, False), "WIRED": (0.85, False), "Wired": (0.85, False),
    "MIT Technology Review": (0.9, False), "Nature": (1.0, False), "Science": (1.0, False),
    "Scientific American": (0.9, False), "New Scientist": (0.85, False), "Space.com": (0.75, False),
    "Anthropic": (1.0, False), "Meta AI": (1.0, False), "Mistral AI": (1.0, False), "xAI": (1.0, False),
    "Qwen": (1.0, False), "DeepSeek": (1.0, False), "The Hill": (0.8, False), "Fortune": (0.8, False),
    "Forbes": (0.7, False), "Business Insider": (0.7, False), "Nikkei Asia": (0.9, False),
    "South China Morning Post": (0.85, False), "The Times of India": (0.7, False), "Hindustan Times": (0.7, False),
    "UN News": (0.9, True), "Middle East Eye": (0.8, True), "Sky News": (0.85, True), "CBS News": (0.85, True),
    "The Independent": (0.8, False), "Independent": (0.8, False), "Anadolu Ajansı": (0.75, False), "Anadolu Agency": (0.75, False),
    "Dawn": (0.75, False), "The Hindu": (0.75, False), "Prothom Alo": (0.8, True), "The Daily Star": (0.8, False),
    "MarketWatch": (0.8, False), "Yahoo Finance": (0.7, False), "Barron's": (0.85, False), "CoinDesk": (0.7, False),
    "Engadget": (0.75, False), "The Register": (0.8, False), "BleepingComputer": (0.85, False), "The Decoder": (0.8, False),
    "9to5Google": (0.7, False), "9to5Mac": (0.7, False), "Live Science": (0.7, False), "ScienceAlert": (0.7, False),
}
# Canonical names so "AP News" and "Associated Press" count as one outlet.
OUTLET_ALIASES = {
    "AP News": "AP", "Associated Press": "AP", "BBC News": "BBC", "Al Jazeera English": "Al Jazeera",
    "DW.com": "DW", "Deutsche Welle": "DW", "FRANCE 24 English": "France 24", "Bloomberg.com": "Bloomberg",
    "WSJ": "The Wall Street Journal", "POLITICO": "Politico", "Wired": "WIRED",
    "the-decoder.com": "The Decoder", "Scholars4DeV": "Scholars4Dev",
}

# Stored categories. Islam, Mind & philosophy and Universe & science are shown together as Spirituality.
CATEGORIES = ["ai", "world", "tech", "science", "business", "islamic", "philosophy", "cosmos", "opportunity",
              "health", "money", "climate", "space", "culture"]
CATEGORY_LABELS = {
    "ai": "AI", "world": "World", "tech": "Tech", "science": "Science", "business": "Business", "islamic": "Islam",
    "philosophy": "Mind & philosophy", "cosmos": "Universe & science", "opportunity": "Opportunity",
    "health": "Health", "money": "Money", "climate": "Climate", "space": "Space", "culture": "Culture & education",
}
# Spirituality: Muslim priority first, then the big questions. Filter key -> stored category.
SPIRIT = ["islamic", "philosophy", "cosmos"]
SPIRIT_FILTERS = {"islam": "islamic", "mind": "philosophy", "universe": "cosmos"}
# What a visitor can pick: real categories plus the two groups ("country" is computed per visitor).
TOPICS = ["ai", "world", "tech", "science", "business", "spirituality", "opportunity", "health", "money",
          "climate", "space", "culture", "country"]
TOPIC_LABELS = {**CATEGORY_LABELS, "spirituality": "Spirituality", "country": "Your country"}
# Evergreen categories sink slower.
HALF_LIFE_HOURS = {
    "world": 9, "ai": 12, "tech": 12, "business": 12, "science": 20, "health": 20, "climate": 20, "space": 20,
    "money": 24, "culture": 36, "opportunity": 36, "islamic": 48, "philosophy": 48, "cosmos": 48,
}
