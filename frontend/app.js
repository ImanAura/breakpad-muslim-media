/* Breakpad — the app. No build step, no framework, no tracking. Text is always set with textContent. */
"use strict";

/* ------------------------------------------------------------------ tiny DOM helpers */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "dataset") Object.assign(el.dataset, v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(3)) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const P = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const I = {
  home: P('<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/>'),
  bolt: P('<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8z"/>'),
  pulse: P('<path d="M3 12h4l2.5-6 4 12 2.5-6H21"/>'),
  search: P('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>'),
  bookmark: P('<path d="M6 3h12v18l-6-4-6 4z"/>'),
  bookmarkOn: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg>',
  sliders: P('<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>'),
  share: P('<path d="M12 3v12"/><path d="m7 8 5-5 5 5"/><path d="M5 13v7h14v-7"/>'),
  ext: P('<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M19 14v6H4V5h6"/>'),
  back: P('<path d="M15 5 8 12l7 7"/>'),
  play: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15l13-7.5z"/></svg>',
  up: P('<path d="M12 19V5"/><path d="m5 12 7-7 7 7"/>'),
  x: P('<path d="M6 6l12 12M18 6 6 18"/>'),
  sparkle: P('<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M18 6l-2.5 2.5M8.5 15.5 6 18"/>'),
  quote: P('<path d="M7 7h4v6H5V9a2 2 0 0 1 2-2zM17 7h4v6h-6V9a2 2 0 0 1 2-2z"/><path d="M5 13c0 3 1 4 3 5M15 13c0 3 1 4 3 5"/>'),
  book: P('<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5"/>'),
  moon: P('<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>'),
  refresh: P('<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 5v6h-6"/>'),
  chat: P('<path d="M4 5h16v11H9l-5 4z"/>'),
  down: P('<path d="m6 9 6 6 6-6"/>'),
  filter: P('<path d="M4 6h16M7 12h10M10 18h4"/>'),
  pin: P('<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>'),
  gift: P('<rect x="3" y="8" width="18" height="4" rx="1"/><path d="M12 8v13M19 12v9H5v-9"/><path d="M12 8S10.5 3 8 3a2.5 2.5 0 0 0 0 5M12 8s1.5-5 4-5a2.5 2.5 0 0 1 0 5"/>'),
  copy: P('<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>'),
  check: P('<path d="m5 12.5 4.5 4.5L19 7.5"/>'),
};
const ic = (n) => { const s = h("span", { class: "i", style: { display: "contents" } }); s.innerHTML = I[n] || ""; return s; };

/* ------------------------------------------------------------------ state, storage */
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* full or blocked */ } },
};
const CATS = [
  ["ai", "AI"], ["world", "World"], ["tech", "Tech"], ["science", "Science"], ["business", "Business"],
  ["spirituality", "Spirituality"], ["opportunity", "Opportunity"], ["health", "Health"], ["money", "Money"],
  ["climate", "Climate"], ["space", "Space"], ["culture", "Culture & education"], ["country", "Your country"],
];
const CAT_LABEL = Object.fromEntries(CATS);
// Spirituality holds three stored categories. Islam leads; there is no other-religion filter.
const SPIRIT = [["", "All · Islam first"], ["islam", "Islam"], ["mind", "Mind & philosophy"], ["universe", "Universe & science"]];
const SPIRIT_OF = { islamic: "islam", philosophy: "mind", cosmos: "universe" };
const topicOf = (c) => (c in SPIRIT_OF ? "spirituality" : c);
const SORTS = [["top", "Top"], ["hot", "Hot"], ["trending", "Trending"], ["latest", "Latest"]];
const TYPES = [["all", "Everything"], ["video", "Videos"], ["article", "Articles"]];
const S = {
  config: null,
  saved: store.get("bp.saved", []),        // [{id, path, title, outlet, category, url, at}]
  hidden: new Set(store.get("bp.hidden", [])),
  prefs: Object.assign({ mute: [], follow: [], words: [] }, store.get("bp.prefs", {})),
  views: new Map(),                        // url -> {node, y, data}
  boot: null,
  newTimer: null,
  installEvt: null,
};
// v8: Islam and Philosophy became Spirituality; old follows and mutes carry over.
for (const k of ["mute", "follow"]) S.prefs[k] = [...new Set(S.prefs[k].map(topicOf))];
const prayerPrefs = () => {
  const saved = store.get("bp.prayer", {});
  const p = Object.assign({ city: "Dhaka", country: "Bangladesh", method: 1, school: 1, lang: "en" }, saved);
  if (!saved.langSet) p.lang = "en"; // English (Saheeh International) unless the reader picked another in Settings
  return p;
};

/* ------------------------------------------------------------------ location (kept on this device only) */
// Countries Breakpad knows (same list as the server's "Your country") and their currency.
const CUR = {
  BD: "BDT", IN: "INR", PK: "PKR", AF: "AFN", LK: "LKR", NP: "NPR", US: "USD", CA: "CAD", GB: "GBP", IE: "EUR",
  AU: "AUD", NZ: "NZD", SA: "SAR", AE: "AED", QA: "QAR", KW: "KWD", BH: "BHD", OM: "OMR", YE: "YER", JO: "JOD",
  LB: "LBP", SY: "SYP", IQ: "IQD", IR: "IRR", PS: "ILS", IL: "ILS", TR: "TRY", EG: "EGP", MA: "MAD", DZ: "DZD",
  TN: "TND", LY: "LYD", SD: "SDG", NG: "NGN", GH: "GHS", KE: "KES", ET: "ETB", TZ: "TZS", UG: "UGX", SO: "SOS",
  ZA: "ZAR", ID: "IDR", MY: "MYR", SG: "SGD", PH: "PHP", TH: "THB", VN: "VND", MM: "MMK", CN: "CNY", HK: "HKD",
  TW: "TWD", JP: "JPY", KR: "KRW", RU: "RUB", UA: "UAH", DE: "EUR", FR: "EUR", IT: "EUR", ES: "EUR", PT: "EUR",
  NL: "EUR", BE: "EUR", CH: "CHF", AT: "EUR", SE: "SEK", NO: "NOK", DK: "DKK", FI: "EUR", PL: "PLN", GR: "EUR",
  BR: "BRL", MX: "MXN", AR: "ARS", CO: "COP", CL: "CLP", PE: "PEN", VE: "VES",
};
// Prayer-time convention most people in a country follow (changeable in Settings).
const methodFor = (cc) => (["BD", "PK", "IN", "AF"].includes(cc) ? 1 : ["US", "CA"].includes(cc) ? 2
  : ["SA", "AE", "QA", "KW", "BH", "OM"].includes(cc) ? 4 : cc === "EG" ? 5 : cc === "TR" ? 13 : 3);
const regionName = (cc) => { try { return new Intl.DisplayNames(["en"], { type: "region" }).of(cc) || cc; } catch { return cc; } };
const geoPrefs = () => store.get("bp.geo", null);
const homeRegion = () => { const cc = geoPrefs()?.cc; return ["BD", "US", "GB", "IN"].includes(cc) ? cc : "MASTODON"; };

// Location comes from the internet connection (IP address, as Cloudflare sees it), never from the device's GPS.
// Checked again every few hours, so a trip abroad or a new network is picked up; a country chosen in Settings sticks.
async function detectGeo(force = false) {
  const cur = geoPrefs();
  const fresh = cur && cur.v === 3 && Date.now() - (cur.at || 0) < 6 * 3600e3;
  if (!force && cur && (!cur.auto || fresh)) return cur;
  const ask = (async () => {
    let d = null;
    try { d = await Promise.race([api("/geo"), new Promise((_, no) => setTimeout(() => no(new Error("slow")), 3000))]); } catch { /* offline */ }
    if (!d?.country) return cur;
    const g = { cc: d.country, country: regionName(d.country), city: d.city || "", auto: true, v: 3, at: Date.now() };
    store.set("bp.geo", g);
    const pr = store.get("bp.prayer", null);
    if (!pr || pr.auto) {
      // Prayer times follow the connection's place too, unless the reader typed their own city.
      store.set("bp.prayer", { ...prayerPrefs(), city: d.city || "Dhaka", country: d.country, lat: d.lat ?? null, lon: d.lon ?? null,
        tz: d.tz || "", method: methodFor(d.country), auto: true });
    }
    return g;
  })();
  // Known visitors see the page at once; the check finishes in the background.
  return cur && cur.v === 3 ? cur : ask;
}

const isSaved = (id) => S.saved.some((x) => x.id === id);
function savePrefs() { store.set("bp.prefs", S.prefs); }

/* ------------------------------------------------------------------ network */
async function api(path, opts = {}) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), 20000);
  try {
    const r = await fetch("/api" + path, { ...opts, signal: ctrl.signal, headers: { "Content-Type": "application/json", "X-Breakpad": "1", ...(opts.headers || {}) } });
    if (!r.ok) {
      let detail = r.status === 429 ? "Too many requests — try again in a minute." : r.statusText;
      try { detail = (await r.json()).detail || detail; } catch { /* not json */ }
      const e = new Error(detail); e.status = r.status; throw e;
    }
    return await r.json();
  } catch (e) {
    if (e.name === "AbortError") throw new Error("The server took too long to answer.");
    if (e instanceof TypeError) throw new Error(navigator.onLine ? "Couldn't reach Breakpad." : "You're offline.");
    throw e;
  } finally { clearTimeout(t); }
}
const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body || {}) });

/* ------------------------------------------------------------------ formatting */
function ago(ts) {
  const d = Math.max(0, Date.now() / 1000 - ts);
  if (d < 60) return "now";
  if (d < 3600) return `${Math.floor(d / 60)}m`;
  if (d < 86400) return `${Math.floor(d / 3600)}h`;
  return `${Math.floor(d / 86400)}d`;
}
const fmtNum = (n) => n >= 1e6 ? (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M" : n >= 1e3 ? Math.round(n / 1e3) + "K" : String(n);
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => t.classList.remove("show"), 2400);
}
const catStyle = (c) => ({ "--cat": `var(--c-${c})` });
const safeHttp = (u) => typeof u === "string" && /^https?:\/\//i.test(u) ? u : null;

/* ------------------------------------------------------------------ actions */
function toggleSave(s, btn) {
  if (isSaved(s.id)) {
    S.saved = S.saved.filter((x) => x.id !== s.id);
    toast("Removed from saved");
  } else {
    S.saved.unshift({ id: s.id, path: s.path, title: s.title, outlet: s.primary_outlet, category: s.category, url: s.url, at: Date.now() / 1000 });
    S.saved = S.saved.slice(0, 300);
    toast("Saved on this device");
  }
  store.set("bp.saved", S.saved);
  if (btn) paintSave(btn, s.id);
}
function paintSave(btn, id) {
  const on = isSaved(id);
  btn.classList.toggle("on", on);
  btn.setAttribute("aria-label", on ? "Remove from saved" : "Save");
  btn.setAttribute("aria-pressed", on);
  btn.replaceChildren(ic(on ? "bookmarkOn" : "bookmark"));
}
async function share(s) {
  const url = location.origin + s.path;
  try {
    if (navigator.share) { await navigator.share({ title: s.title, url }); return; }
    await navigator.clipboard.writeText(url);
    toast("Link copied");
  } catch (e) {
    if (e && e.name === "AbortError") return;
    prompt("Copy this link", url);
  }
}

/* ------------------------------------------------------------------ cards */
function videoBlock(v, opts = {}) {
  if (!v || !v.id || !/^[\w-]{6,20}$/.test(v.id)) return null;
  const box = h("div", { class: "video" });
  if (v.short) box.classList.add("short");
  const label = h("span", { class: "plat" }, h("b", null, v.short ? "▶ Short" : "▶ YouTube"), v.short ? " · YouTube · " : " · ", v.channel || "");
  const start = (e) => {
    e.preventDefault(); e.stopPropagation();
    box.replaceChildren(h("iframe", {
      src: `https://www.youtube-nocookie.com/embed/${v.id}?autoplay=1&rel=0&modestbranding=1`, title: v.title,
      allow: "accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture; fullscreen", allowfullscreen: true, loading: "lazy",
      referrerpolicy: "strict-origin-when-cross-origin",
    }));
  };
  box.append(
    h("img", { src: `https://i.ytimg.com/vi/${v.id}/hqdefault.jpg`, alt: "", loading: "lazy", decoding: "async" }),
    h("button", { class: "play", "aria-label": `Play on YouTube: ${v.title}`, onclick: start }, h("span", null, ic("play"))),
    label,
  );
  if (opts.caption) return h("div", null, box, h("div", { class: "vcap" }, v.title, v.views ? ` · ${fmtNum(v.views)} views` : ""));
  return box;
}

function card(s, opts = {}) {
  const showVideo = s.video && (s.video_led || opts.video);
  const img = !showVideo && safeHttp(s.image);
  const saveBtn = h("button", { class: "act", onclick: (e) => { e.preventDefault(); toggleSave(s, saveBtn); } });
  paintSave(saveBtn, s.id);
  const meta = h("div", { class: "meta", style: catStyle(s.category) },
    h("span", { class: "cat" }, s.category_label),
    h("span", { class: "sep" }), h("span", { class: "src" }, s.video_led && s.video ? `${s.video.short ? "Short · " : ""}${s.video.platform || "YouTube"} · ${s.video.channel}` : s.primary_outlet),
    h("span", { class: "sep" }), h("time", { datetime: new Date(s.last_at * 1000).toISOString() }, ago(s.last_at)),
    s.breaking ? h("span", { class: "badge breaking" }, "BREAKING") : (s.score >= 8 ? h("span", { class: "badge major" }, "MAJOR") : null),
  );
  const body = h("div", { class: "cbody" + (img ? "" : " noimg") },
    h("div", null,
      h("h2", { class: "ctitle" }, h("a", { href: s.path }, s.title)),
      s.summary ? h("p", { class: "csum" }, s.summary) : null),
    img ? h("img", { class: "thumb", src: img, alt: "", loading: "lazy", decoding: "async", referrerpolicy: "no-referrer", onerror: (e) => e.target.remove() }) : null,
  );
  const why = [...(s.why || [])];
  if (s.n_comments) why.push(`${s.n_comments} comments`);
  return h("article", { class: "card", dataset: { id: s.id } },
    meta, body,
    showVideo ? videoBlock(s.video) : null,
    h("div", { class: "foot" },
      h("span", { class: "why" }, why.join(" · ")),
      saveBtn,
      h("button", { class: "act", "aria-label": "Share", onclick: (e) => { e.preventDefault(); share(s); } }, ic("share")),
      safeHttp(s.url) ? h("a", { class: "act", href: s.url, target: "_blank", rel: "noopener nofollow", "aria-label": `Open original on ${s.video_led ? "YouTube" : s.primary_outlet}` }, ic("ext")) : null,
    ),
  );
}

function visibleForUser(s, category) {
  if (S.hidden.has(s.id)) return false;
  if (!category && S.prefs.mute.includes(topicOf(s.category))) return false;
  const low = s.title.toLowerCase();
  return !S.prefs.words.some((w) => low.includes(w));
}
const skeleton = (n = 4) => Array.from({ length: n }, () => h("div", { class: "skel" }, h("i", { style: { width: "30%" } }), h("i", { style: { width: "92%" } }), h("i", { style: { width: "70%" } })));

/* ------------------------------------------------------------------ router */
function parse(url = location.href) {
  const u = new URL(url, location.origin);
  const p = u.pathname.replace(/\/+$/, "") || "/";
  const q = u.searchParams;
  const sort = SORTS.some(([k]) => k === q.get("sort")) ? q.get("sort") : "top";
  const type = TYPES.some(([k]) => k === q.get("type")) ? q.get("type") : "all";
  let m;
  if (p === "/") return { name: "feed", tab: "general", cat: null, sort, f: "", type };
  if (p === "/news") return { name: "feed", tab: "general", cat: "world", sort, f: "", type, moved: true };  // old News tab
  if ((m = p.match(/^\/topic\/([a-z]+)$/))) {
    // Islam and Philosophy became Spirituality filters (old links and installed apps).
    if (m[1] in SPIRIT_OF) return { name: "feed", tab: "general", cat: "spirituality", sort, f: m[1] === "islamic" ? "" : SPIRIT_OF[m[1]], type, moved: true };
    const f = m[1] === "spirituality" && SPIRIT.some(([k]) => k && k === q.get("f")) ? q.get("f") : "";
    if (CAT_LABEL[m[1]]) return { name: "feed", tab: "general", cat: m[1], sort, f, type };
  }
  if ((m = p.match(/^\/story\/(\d+)(?:\/[\w-]*)?$/))) return { name: "story", id: +m[1] };
  if (p === "/search") return { name: "search", q: q.get("q") || "" };
  if (["/catchup", "/pulse", "/saved", "/settings", "/about", "/gift"].includes(p)) return { name: p.slice(1) };
  return { name: "notfound" };
}
function feedUrl({ cat = null, sort = "top", f = "", type = "all" } = {}) {
  const q = new URLSearchParams();
  if (cat === "spirituality" && f) q.set("f", f);
  if (sort && sort !== "top") q.set("sort", sort);
  if (type && type !== "all") q.set("type", type);
  const qs = q.toString();
  return (cat ? `/topic/${cat}` : "/") + (qs ? `?${qs}` : "");
}
const feedParams = (r, off, lim) => `/feed?tab=general&sort=${r.sort}${r.cat ? `&category=${r.cat}` : ""}${r.f ? `&f=${r.f}` : ""}` +
  `${r.type !== "all" ? `&type=${r.type}` : ""}${r.cat === "country" ? `&cc=${geoPrefs()?.cc || ""}` : ""}&offset=${off}&limit=${lim}`;
function feedTitle(r) {
  if (!r.cat) return r.type === "video" ? "Videos" : null;
  if (r.cat === "spirituality" && r.f) return SPIRIT.find(([k]) => k === r.f)[1];
  if (r.cat === "country") return geoPrefs()?.country ? `${geoPrefs().country} news` : "Your country";
  return `${CAT_LABEL[r.cat]} news`;
}
const keyOf = (url = location.href) => { const u = new URL(url, location.origin); return u.pathname + u.search; };

function go(url, { replace = false } = {}) {
  const cur = S.views.get(keyOf());
  if (cur) cur.y = scrollY;
  if (replace) history.replaceState({}, "", url); else history.pushState({}, "", url);
  render();
}
document.addEventListener("click", (e) => {
  const a = e.target.closest("a[href]");
  if (!a || a.target === "_blank" || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const u = new URL(a.href, location.href);
  if (u.origin !== location.origin || /\.(txt|xml|png|json)$/.test(u.pathname) || u.pathname.startsWith("/api/")) return;
  e.preventDefault();
  if (keyOf(u.href) === keyOf()) {           // tapping the current tab: back to top and refresh
    if (scrollY > 200) scrollTo({ top: 0, behavior: "smooth" }); else { S.views.delete(keyOf()); render(); }
    return;
  }
  go(u.pathname + u.search + u.hash);
});
addEventListener("popstate", () => render(true));

function setNav(name) {
  $$("[data-nav]").forEach((a) => a.classList.toggle("on", a.dataset.nav === name));
}
function setTitle(t) { document.title = t ? `${t} | Breakpad` : "Breakpad — only what truly matters, right now"; }

async function render(isPop = false) {
  clearInterval(S.newTimer);
  $(".pill")?.remove();
  $$("details.dd[open]").forEach((d) => { d.open = false; });
  const r = parse();
  if (r.moved) history.replaceState({}, "", feedUrl(r));
  const view = $("#view");
  const key = keyOf();
  if (r.name === "feed") {
    setNav("feed");
    const cached = S.views.get(key);
    if (cached && (isPop || Date.now() - cached.at < 5 * 60e3)) {
      view.replaceChildren(cached.node);
      requestAnimationFrame(() => scrollTo(0, isPop ? cached.y : 0));
      watchNew(r, cached);
      setTitle(feedTitle(r));
      return;
    }
    scrollTo(0, 0);
    return renderFeed(r);
  }
  scrollTo(0, 0);
  if (r.name === "story") { setNav(null); return renderStory(r.id); }
  if (r.name === "catchup") { setNav("catchup"); return renderCatchup(); }
  if (r.name === "pulse") { setNav("pulse"); return renderPulse(); }
  if (r.name === "search") { setNav("search"); return renderSearch(r.q); }
  if (r.name === "saved") { setNav("saved"); return renderSaved(); }
  if (r.name === "gift") { setNav("gift"); return renderGift(); }
  if (r.name === "settings" || r.name === "about") {
    setNav("settings");
    await renderSettings(r.name === "about");
    if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: "start" });
    return;
  }
  setNav(null);
  setTitle("Not found");
  view.replaceChildren(h("div", { class: "empty" }, h("h3", null, "Page not found"), h("p", null, "This story may be older than two weeks."), h("a", { class: "btn primary", href: "/" }, "See what matters now")));
}

function takeBoot(route, match) {
  const b = S.boot;
  if (!b || b.route !== route) return null;
  if (match && !match(b)) return null;
  S.boot = null;
  return b;
}

/* ------------------------------------------------------------------ feed */
// A calm dropdown built on <details>: works with keyboard and screen readers without script, never scrolls sideways.
function menu(label, valueNode, sections, cls = "") {
  const d = h("details", { class: "dd " + cls });
  const sum = h("summary", { "aria-label": label }, valueNode, ic("down"));
  const panel = h("div", { class: "ddp" }, sections.map((sec) => h("div", { class: "ddsec", role: "group", "aria-label": sec.title || label },
    sec.title ? h("div", { class: "ddt", "aria-hidden": "true" }, sec.title) : null,
    h("div", { class: "ddl" + (sec.grid ? " grid" : "") }, sec.items.map((it) =>
      h("a", { href: it.href, class: it.on ? "on" : "", "aria-current": it.on ? "page" : null, style: it.style || null }, it.dot ? h("span", { class: "dot" }) : null, it.label))))));
  d.append(sum, panel);
  d.addEventListener("toggle", () => { if (d.open) $$("details.dd[open]").forEach((o) => { if (o !== d) o.open = false; }); });
  d.addEventListener("keydown", (e) => {
    if (!d.open) return;
    if (e.key === "Escape") { d.open = false; sum.focus(); e.preventDefault(); return; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      const links = $$("a", panel);
      const i = links.indexOf(document.activeElement);
      links[(i + (e.key === "ArrowDown" ? 1 : -1) + links.length + (i < 0 && e.key === "ArrowUp" ? 1 : 0)) % links.length]?.focus();
      e.preventDefault();
    }
  });
  return d;
}
document.addEventListener("click", (e) => { $$("details.dd[open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; }); });

function feedHead(r) {
  const follow = S.prefs.follow.filter((c) => CAT_LABEL[c]);
  const cats = [...CATS.filter(([k]) => follow.includes(k)), ...CATS.filter(([k]) => !follow.includes(k) && !(S.prefs.mute.includes(k) && r.cat !== k))];
  const country = geoPrefs()?.country;
  const topic = menu(`Topic: ${r.cat ? CAT_LABEL[r.cat] : "All topics"}`,
    h("span", { class: "ddv", style: r.cat ? catStyle(r.cat) : null }, r.cat ? h("span", { class: "dot" }) : null, r.cat ? CAT_LABEL[r.cat] : "All topics"),
    [{ grid: true, items: [{ href: feedUrl({ ...r, cat: null, f: "" }), label: "All topics", on: !r.cat },
      ...cats.map(([k, l]) => ({ href: feedUrl({ ...r, cat: k, f: "" }), label: k === "country" && country ? country : l, on: r.cat === k, dot: true, style: catStyle(k) }))] }]);
  const sections = [
    { title: "Sort", items: SORTS.map(([k, l]) => ({ href: feedUrl({ ...r, sort: k }), label: l, on: r.sort === k })) },
    { title: "Show", items: TYPES.map(([k, l]) => ({ href: feedUrl({ ...r, type: k }), label: l, on: r.type === k })) },
  ];
  if (r.cat === "spirituality") sections.unshift({ title: "Spirituality", items: SPIRIT.map(([k, l]) => ({ href: feedUrl({ ...r, f: k }), label: l, on: r.f === k })) });
  const bits = [r.cat === "spirituality" ? (r.f ? SPIRIT.find(([k]) => k === r.f)[1] : "Islam first") : null, SORTS.find(([k]) => k === r.sort)[1],
    r.type !== "all" ? TYPES.find(([k]) => k === r.type)[1] : null].filter(Boolean);
  const filter = menu(`Filter: ${bits.join(", ")}`, h("span", { class: "ddv" }, ic("filter"), bits.join(" · ")), sections, "right");
  return h("div", { class: "feedhead" }, h("div", { class: "ddrow" }, topic, filter));
}

async function renderFeed(r) {
  const view = $("#view");
  const key = keyOf();
  setTitle(feedTitle(r));
  const list = h("div", { class: "list" }, skeleton());
  const end = h("div", { class: "end" });
  const sentinel = h("div", { style: { height: "1px" } });
  const top = [];
  const plain = r.type === "all";
  if ((!r.cat && r.sort === "top" && plain) || (r.cat === "spirituality" && (!r.f || r.f === "islam") && plain)) top.push(todayCard("feed-today"));
  if ((r.cat === "business" || r.cat === "money" || (!r.cat && r.sort === "top" && innerWidth < 1100)) && plain) top.push(marketStrip());
  if (r.cat === "country") {
    const g = geoPrefs();
    top.push(h("p", { class: "note" }, g?.cc ? `Stories that mention ${g.country}. ` : "Breakpad doesn't know your country yet. ",
      h("a", { href: "/settings#location" }, g?.cc ? "Change country" : "Set it in Settings")));
  }
  const node = h("div", { class: "feed" }, feedHead(r), top, list, sentinel, end);
  view.replaceChildren(node);
  const st = { next: 0, loading: false, ids: new Set(), at: Date.now(), node, first: null };
  S.views.set(key, st);

  const params = (off) => feedParams(r, off, 20);
  async function more() {
    if (st.loading || st.next == null) return;
    st.loading = true;
    try {
      let data;
      const b = st.next === 0 && takeBoot("feed", (b) => b.tab === r.tab && (b.category || null) === r.cat && b.sort === r.sort &&
        (b.f || "") === r.f && (b.type || "all") === r.type);
      data = b ? b.feed : await api(params(st.next));
      if (st.next === 0) { list.replaceChildren(); st.first = data.stories[0]?.id ?? null; }
      for (const s of data.stories) {
        if (st.ids.has(s.id) || !visibleForUser(s, r.cat)) continue;
        st.ids.add(s.id);
        list.append(card(s, { video: r.type === "video" }));
      }
      st.next = data.next;
      if (st.next == null) {
        end.replaceChildren(list.children.length ? h("span", null, "You're all caught up. ", h("a", { href: "/catchup", style: { color: "var(--sage)" } }, "See the last 24 hours")) :
          h("div", { class: "empty" }, h("h3", null, "Nothing here yet"), h("p", null, r.sort === "trending" ? "Nothing is growing fast right now. Try Top." :
            r.cat === "country" ? "No important story mentions your country right now." : "New stories arrive every few minutes.")));
      } else if (list.children.length < 8) {
        st.loading = false; return more();
      }
    } catch (e) {
      if (st.next === 0) list.replaceChildren();
      end.replaceChildren(h("div", { class: "empty" }, h("h3", null, "Couldn't load stories"), h("p", null, e.message), h("button", { class: "btn", onclick: () => { end.replaceChildren(); st.loading = false; more(); } }, ic("refresh"), "Try again")));
    } finally { st.loading = false; }
  }
  const io = new IntersectionObserver((ents) => { if (ents.some((x) => x.isIntersecting)) more(); }, { rootMargin: "900px" });
  io.observe(sentinel);
  await more();
  watchNew(r, st);
}

function watchNew(r, st) {
  clearInterval(S.newTimer);
  S.newTimer = setInterval(async () => {
    if (document.hidden || r.sort === "latest" && scrollY < 300) return;
    try {
      const d = await api(feedParams(r, 0, 5));
      const fresh = d.stories.filter((s) => !st.ids.has(s.id) && visibleForUser(s, r.cat));
      if (fresh.length && !$(".pill")) {
        const pill = h("button", { class: "pill", onclick: () => { pill.remove(); S.views.delete(keyOf()); scrollTo({ top: 0 }); render(); } }, ic("up"), `${fresh.length} new ${fresh.length === 1 ? "story" : "stories"}`);
        document.body.append(pill);
      }
    } catch { /* quiet */ }
  }, 150000);
}

/* ------------------------------------------------------------------ story */
async function renderStory(id) {
  const view = $("#view");
  const backBtn = h("button", { class: "back", onclick: () => (history.length > 1 && S.cameFromApp ? history.back() : go("/")) }, ic("back"), "Back");
  view.replaceChildren(h("div", { class: "story" }, backBtn, skeleton(3)));
  let d;
  try {
    const b = takeBoot("story", (b) => b.story && b.story.id === id);
    d = b ? b.story : await api(`/story/${id}`);
  } catch (e) {
    view.replaceChildren(h("div", { class: "story" }, backBtn, h("div", { class: "empty" }, h("h3", null, e.status === 404 ? "This story is gone" : "Couldn't load the story"), h("p", null, e.status === 404 ? "Stories older than two weeks are removed." : e.message), h("a", { class: "btn primary", href: "/" }, "Back to the feed"))));
    return;
  }
  setTitle(d.title);
  if (location.pathname !== d.path) history.replaceState({}, "", d.path);
  const saveBtn = h("button", { class: "btn", onclick: () => { toggleSave(d, null); saveBtn.lastChild.textContent = isSaved(d.id) ? "Saved" : "Save"; } }, ic("bookmark"), isSaved(d.id) ? "Saved" : "Save");
  const img = !d.video_led && safeHttp(d.image);
  const lead = d.video_led ? videoBlock(d.video) : img ? h("img", { class: "hero", src: img, alt: "", referrerpolicy: "no-referrer", onerror: (e) => e.target.remove() }) : null;
  const n = d.n_sources;
  const parts = [
    backBtn,
    h("div", { class: "meta", style: catStyle(d.category) },
      h("a", { class: "cat", href: feedUrl({ cat: topicOf(d.category), f: SPIRIT_OF[d.category] || "" }) }, d.category_label), h("span", { class: "sep" }),
      h("time", null, ago(d.last_at) + " ago"), n > 1 ? [h("span", { class: "sep" }), h("span", null, `${n} outlets`)] : null,
      d.breaking ? h("span", { class: "badge breaking" }, "BREAKING") : null),
    h("h1", null, d.title),
    lead,
    d.summary ? h("p", { class: "lede" }, d.summary) : null,
    d.summary && d.ai_summary ? h("p", { class: "note" }, ic("sparkle"), "AI summary of the coverage below — check the sources for details.") : null,
    h("div", { class: "cta" },
      safeHttp(d.url) ? h("a", { class: "btn primary", href: d.url, target: "_blank", rel: "noopener nofollow" }, `Read on ${d.video_led ? "YouTube" : d.primary_outlet}`, ic("ext")) : null,
      saveBtn,
      h("button", { class: "btn", onclick: () => share(d) }, ic("share"), "Share")),
  ];
  if (d.articles.length > 1 || d.related_outlets.length) {
    parts.push(h("section", { class: "sec" }, h("h2", null, `Coverage · ${d.articles.length} ${d.articles.length === 1 ? "article" : "articles"}`),
      h("div", { class: "cov" }, d.articles.slice(0, 15).map((a) => safeHttp(a.url) && h("a", { href: a.url, target: "_blank", rel: "noopener nofollow" },
        h("b", null, a.outlet), h("span", null, a.title), h("small", null, ago(a.published_at) + " ago" + (a.via ? ` · via ${a.via}` : ""))))),
      d.related_outlets.length ? h("p", { class: "also" }, "Also covering: " + d.related_outlets.join(", ")) : null));
  }
  const vids = d.videos.filter((v) => !d.video || v.id !== d.video.id || !d.video_led);
  if (vids.length) parts.push(h("section", { class: "sec" }, h("h2", null, "Videos"), h("div", { class: "vids" }, vids.slice(0, 4).map((v) => videoBlock(v, { caption: true })))));
  if (d.tutorials.length) parts.push(h("section", { class: "sec" }, h("h2", null, "Learn more"), h("div", { class: "vids" }, d.tutorials.slice(0, 3).map((v) => videoBlock(v, { caption: true })))));
  if (d.discussions.length || d.comments.length) {
    const top = d.discussions[0];
    parts.push(h("section", { class: "sec" }, h("h2", null, "Discussion"),
      top && safeHttp(top.url) ? h("a", { class: "btn small", href: top.url, target: "_blank", rel: "noopener nofollow", style: { marginBottom: "10px" } }, ic("chat"), `Hacker News · ${top.points} points · ${top.comments} comments`) : null,
      d.comments.slice(0, 5).map((c) => h("div", { class: "cmt" }, h("div", { class: "by" }, h("b", null, c.author), "on Hacker News"), h("p", null, c.text.slice(0, 700))))));
  }
  if (d.posts.length) {
    parts.push(h("section", { class: "sec" }, h("h2", null, "People are saying"),
      d.posts.slice(0, 6).map((p) => h("div", { class: "cmt" }, h("div", { class: "by" }, h("b", null, p.author), "on Bluesky", safeHttp(p.url) ? h("a", { href: p.url, target: "_blank", rel: "noopener nofollow", style: { marginLeft: "auto", color: "var(--sage)" } }, "Open") : null), h("p", null, p.text.slice(0, 500))))));
  }
  if (d.resources.length) {
    parts.push(h("section", { class: "sec" }, h("h2", null, "Resources"), h("div", { class: "cov" }, d.resources.slice(0, 5).map((x) => safeHttp(x.url) && h("a", { href: x.url, target: "_blank", rel: "noopener nofollow" },
      h("b", null, x.outlet), h("span", null, x.title), h("small", null, [x.stars ? `${fmtNum(x.stars)} stars` : "", x.likes ? `${fmtNum(x.likes)} likes` : "", x.summary || ""].filter(Boolean).join(" · ")))))));
  }
  if (d.trends.length) {
    parts.push(h("section", { class: "sec" }, h("h2", null, "Searched and shared"), h("p", { class: "also", style: { marginTop: 0 } },
      d.trends.map((t) => t.geo === "MASTODON" ? `Trending on Mastodon (${t.traffic})` : `“${t.term}” searched in ${t.geo}${t.traffic ? ` (${t.traffic})` : ""}`).join(" · "))));
  }
  if (d.timeline.length > 2) {
    parts.push(h("section", { class: "sec" }, h("h2", null, "Timeline"), h("ul", { class: "tl" }, d.timeline.slice(0, 8).map((t) => h("li", null, h("small", null, `${ago(t.t)} · ${t.outlet}`), h("div", null, t.title))))));
  }
  view.replaceChildren(h("article", { class: "story" }, parts));
}

/* ------------------------------------------------------------------ today (prayer, verse, hadith) */
const PRAYERS = [["Fajr", "Fajr"], ["Sunrise", "Rise"], ["Dhuhr", "Dhuhr"], ["Asr", "Asr"], ["Maghrib", "Maghrib"], ["Isha", "Isha"]];
function nowIn(tz) {
  try {
    const p = new Intl.DateTimeFormat("en-GB", { timeZone: tz, hour: "2-digit", minute: "2-digit", hour12: false, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
    const g = (t) => +p.find((x) => x.type === t).value;
    return { mins: (g("hour") % 24) * 60 + g("minute"), date: `${g("year")}-${String(g("month")).padStart(2, "0")}-${String(g("day")).padStart(2, "0")}` };
  } catch { const d = new Date(); return { mins: d.getHours() * 60 + d.getMinutes(), date: d.toISOString().slice(0, 10) }; }
}
const to12 = (hm) => { const [H, M] = hm.split(":").map(Number); return `${((H + 11) % 12) + 1}:${String(M).padStart(2, "0")}`; };

function todayCard(cls) {
  const box = h("section", { class: "today " + (cls || ""), "aria-label": "Today" }, h("div", { class: "head" }, h("span", { class: "lbl" }, "Today")));
  const p = prayerPrefs();
  const dd = new Date(), pad = (n) => String(n).padStart(2, "0");
  const byIp = p.auto && p.lat != null && p.lon != null;
  const loc = byIp ? `&lat=${p.lat}&lon=${p.lon}${p.tz ? `&tz=${encodeURIComponent(p.tz)}` : ""}` : "";
  api(`/spiritual?city=${encodeURIComponent(p.city)}&country=${encodeURIComponent(p.country)}&method=${p.method}&school=${p.school}` +
    `&date=${dd.getFullYear()}-${pad(dd.getMonth() + 1)}-${pad(dd.getDate())}${loc}&v=8`).then((d) => {
    const lang = p.lang;
    const place = /^[A-Z]{2}$/.test(p.country) ? `${p.city}, ${regionName(p.country)}` : p.city;
    const parts = [h("div", { class: "head" }, h("span", { class: "lbl" }, "Today"), h("span", { class: "hijri" }, [d.hijri, place].filter(Boolean).join(" · ")))];
    if (d.timings) {
      const now = nowIn(d.timezone);
      const mins = PRAYERS.map(([k]) => { const [H, M] = (d.timings[k] || "0:0").split(":").map(Number); return H * 60 + M; });
      let idx = mins.findIndex((m, i) => m > now.mins && PRAYERS[i][0] !== "Sunrise");
      const tomorrow = idx === -1;
      if (tomorrow) idx = 0;
      const left = (mins[idx] - now.mins + (tomorrow ? 1440 : 0));
      const leftTxt = left >= 60 ? `${Math.floor(left / 60)}h ${left % 60}m` : `${left}m`;
      parts.push(
        h("p", { class: "next" }, `${PRAYERS[idx][0]} in ${leftTxt} `, h("small", null, `at ${to12(d.timings[PRAYERS[idx][0]])}`)),
        h("div", { class: "times" }, PRAYERS.map(([k, label], i) => h("div", { class: i === idx ? "now" : "" }, h("span", null, label), to12(d.timings[k] || "0:00")))));
      if (d.computed) parts.push(h("p", { class: "cite" }, "Worked out by Breakpad while the prayer-time service is down; may differ by a minute or two."));
      if (d.stale_from) parts.push(h("p", { class: "cite" }, `The prayer-time service is down; these are the times for ${d.stale_from} and may be a minute or two off.`));
    } else {
      parts.push(h("p", { class: "cite" }, "Prayer times are unavailable right now (the prayer-time service is down). ", h("a", { href: "/settings#prayer", style: { color: "var(--sage)" } }, "Check your city")));
    }
    const typed = store.get("bp.prayer", null);
    if (!geoPrefs()?.cc && !(typed && !typed.auto)) {
      // No location from the connection (for example Breakpad running on your own computer) and no city typed yet.
      parts.push(h("p", { class: "cite" }, `Showing times for ${p.city}. `,
        h("a", { href: "/settings#prayer", style: { color: "var(--sage)" } }, "Set your city"), " to see your own prayer times."));
    } else if (p.auto) {
      // An IP address only roughly says where someone is (often just the country's main city): say so, offer a fix.
      parts.push(h("p", { class: "cite" }, `Times for ${p.city}, from your internet connection. `,
        h("a", { href: "/settings#prayer", style: { color: "var(--sage)" } }, "Change city")));
    }
    parts.push(verseBox(lang, d.ayah));
    if (d.hadith) {
      parts.push(h("details", null, h("summary", null, ic("quote"), "Hadith", h("span", { class: "ref" }, d.hadith.ref)),
        lang !== "bn" ? h("p", { class: "tr" }, d.hadith.en) : null,
        lang !== "en" && d.hadith.bn ? h("p", { class: "tr bn", lang: "bn" }, d.hadith.bn) : null));
    }
    box.replaceChildren(...parts);
  }).catch(() => box.append(h("p", { class: "cite" }, "Prayer times couldn't load. ", h("a", { href: "/settings", style: { color: "var(--sage)" } }, "Check your city"))));
  return box;
}

// The verse: open by default, a different one each time Breakpad is opened, and another one on request.
// Verses come in a shuffled order and none repeats until all have been shown.
const VERSE_COUNT_DEFAULT = 61;
function nextVerse() {
  const count = store.get("bp.verseCount", VERSE_COUNT_DEFAULT);
  let seen = store.get("bp.verseSeen", []).filter((x) => Number.isInteger(x) && x >= 0 && x < count);
  if (seen.length >= count) seen = seen.slice(-1); // all shown: start again, but not with the one just read
  const left = [];
  for (let i = 0; i < count; i++) if (!seen.includes(i)) left.push(i);
  const i = left[Math.floor(Math.random() * left.length)];
  store.set("bp.verseSeen", [...seen, i]);
  try { sessionStorage.setItem("bp.verse", String(i)); } catch { /* private mode */ }
  return i;
}
function visitVerse() {
  try { const v = sessionStorage.getItem("bp.verse"); if (v !== null && /^\d+$/.test(v)) return +v; } catch { /* blocked */ }
  return nextVerse(); // a new visit (new tab or app start): a new verse
}
function verseBox(lang, fallback) {
  const ref = h("span", { class: "ref" });
  const body = h("div", { class: "verse-body", "aria-live": "polite" });
  const more = h("button", { class: "verse-more", type: "button" }, ic("refresh"), h("span", null, "Another verse"));
  const show = (a) => {
    ref.textContent = a.ref;
    body.replaceChildren(...[
      h("p", { class: "ar", lang: "ar", dir: "rtl" }, a.arabic),
      lang !== "bn" ? h("p", { class: "tr" }, a.en) : null,
      lang !== "en" && a.bn ? h("p", { class: "tr bn", lang: "bn" }, a.bn) : null,
      h("p", { class: "cite" }, h("a", { href: a.url, target: "_blank", rel: "noopener" }, `${a.surah} ${a.key}`),
        a.translation && lang !== "bn" ? ` · ${a.translation}` : "")].filter(Boolean));
  };
  const load = (i) => api(`/verse?i=${i}`).then((d) => {
    store.set("bp.verseCount", d.count);
    show(d.ayah);
    return true;
  });
  if (fallback) show(fallback);
  else body.append(h("p", { class: "cite" }, "Loading a verse…"));
  load(visitVerse()).catch(() => { if (!fallback) body.replaceChildren(h("p", { class: "cite" }, "The verse couldn't load right now.")); });
  more.onclick = () => {
    more.disabled = true; more.classList.add("spin");
    body.classList.add("fade");
    load(nextVerse())
      .catch(() => toast("Couldn't load another verse. Try again in a moment."))
      .finally(() => { more.disabled = false; more.classList.remove("spin"); body.classList.remove("fade"); });
  };
  return h("details", { class: "verse", open: "" },
    h("summary", null, ic("book"), "Verse of the day", ref),
    body, h("div", { class: "verse-foot" }, more));
}

/* ------------------------------------------------------------------ markets */
function fmtMarket(m) {
  if (/^[A-Z]{3}$/.test(m.unit || "")) {
    try { return new Intl.NumberFormat("en", { style: "currency", currency: m.unit, currencyDisplay: "narrowSymbol", maximumFractionDigits: m.value < 10 ? 4 : 2 }).format(m.value); } catch { /* unknown code */ }
  }
  const v = m.value >= 1000 ? m.value.toLocaleString("en-US", { maximumFractionDigits: 0 }) : m.value.toLocaleString("en-US", { maximumFractionDigits: m.value < 10 ? 4 : 2 });
  return (m.unit === "$" ? "$" : m.unit === "৳" ? "৳" : "") + v;
}
const chg = (m) => m.change == null ? null : h("i", { class: m.change >= 0 ? "up" : "down" }, `${m.change >= 0 ? "+" : ""}${m.change.toFixed(2)}%`);
// The visitor's own currency against the dollar replaces the fixed USD → BDT row.
function localMarkets(d) {
  const cur = CUR[geoPrefs()?.cc] || "BDT";
  if (!d.fx) return d.markets;
  const rows = d.markets.filter((m) => m.key !== "USDBDT");
  if (cur !== "USD" && d.fx[cur]) rows.push({ key: `USD${cur}`, label: `USD → ${cur}`, value: d.fx[cur], unit: cur, change: null });
  return rows;
}
function marketGrid() {
  const box = h("div", { class: "mk" }, skeleton(1));
  api("/markets").then((d) => {
    box.replaceChildren(...localMarkets(d).map((m) => h("div", null, h("span", null, m.label), h("b", null, fmtMarket(m)), chg(m))));
    if (!d.markets.length) box.replaceChildren(h("p", { class: "cite" }, "Market data is unavailable right now."));
  }).catch(() => box.replaceChildren(h("p", { class: "cite" }, "Market data is unavailable right now.")));
  return box;
}
function marketStrip() {
  const box = h("div", { class: "strip", "aria-label": "Markets" });
  api("/markets").then((d) => box.replaceChildren(...localMarkets(d).map((m) => h("div", null, h("span", null, m.label), h("b", null, fmtMarket(m)), chg(m))))).catch(() => box.remove());
  return box;
}

/* ------------------------------------------------------------------ catch-up, pulse, search, saved */
async function renderCatchup() {
  setTitle("Catch up");
  const view = $("#view");
  const list = h("div", { class: "list rank" }, skeleton());
  view.replaceChildren(h("div", { class: "page" }, h("h1", null, "Your last 24 hours"), h("p", { class: "sub" }, "The most important stories since yesterday, in order. Read these and you're up to date.")), list);
  try {
    const d = await api("/catchup");
    const items = d.stories.filter((s) => visibleForUser(s));
    list.replaceChildren(...items.map(card));
    if (!items.length) list.replaceChildren(h("div", { class: "empty" }, h("h3", null, "Quiet day so far"), h("p", null, "Nothing big has happened in the last 24 hours.")));
  } catch (e) { list.replaceChildren(h("div", { class: "empty" }, h("h3", null, "Couldn't load"), h("p", null, e.message))); }
}

const GEO = { BD: "Bangladesh", US: "United States", GB: "United Kingdom", IN: "India", MASTODON: "World · shared on social" };
async function renderPulse() {
  setTitle("Pulse");
  const view = $("#view");
  const q = new URLSearchParams(location.search);
  const geo = GEO[q.get("geo")] ? q.get("geo") : homeRegion();
  const list = h("div", null, skeleton(3));
  view.replaceChildren(h("div", { class: "page" },
    h("h1", null, "Pulse"),
    h("p", { class: "sub" }, "What people are searching and sharing right now, and the markets. Searches are a signal, not news — open a story to see trusted coverage."),
    h("div", { class: "box" }, h("h3", null, "Markets"), h("p", null, "Prices from Yahoo Finance, CoinGecko and ExchangeRate-API. Delayed, for information only."), marketGrid()),
    h("div", { class: "chips", style: { margin: "4px 0 12px", padding: 0 } }, Object.entries(GEO).map(([k, label]) => h("a", { class: "chip" + (k === geo ? " on" : ""), href: `/pulse?geo=${k}` }, label))),
    list));
  try {
    const d = await api("/trends");
    const rows = d.trends.filter((t) => t.geo === geo);
    list.replaceChildren(...rows.map((t) => h("div", { class: "trend" },
      h("h3", null, geo === "MASTODON" ? (t.news[0]?.source || "Link") : t.term),
      h("div", { class: "tmeta" }, [t.traffic && (geo === "MASTODON" ? t.traffic : `${t.traffic} searches`), `started ${ago(t.started_at)} ago`].filter(Boolean).join(" · ")),
      t.news.map((n) => safeHttp(n.url) && h("a", { class: "n", href: n.url, target: "_blank", rel: "noopener nofollow" }, n.title, n.source && geo !== "MASTODON" ? h("b", null, n.source) : null)),
      t.story_path ? h("a", { class: "btn small", href: t.story_path, style: { marginTop: "8px" } }, "Open the story") : null)));
    if (!rows.length) list.replaceChildren(h("div", { class: "empty" }, h("p", null, "Nothing trending here right now.")));
  } catch (e) { list.replaceChildren(h("div", { class: "empty" }, h("h3", null, "Couldn't load"), h("p", null, e.message))); }
}

async function renderSearch(q) {
  setTitle(q ? `Search: ${q}` : "Search");
  const view = $("#view");
  const input = h("input", { class: "input", type: "search", name: "q", value: q, placeholder: "Search stories, people, places…", autocomplete: "off", "aria-label": "Search", maxlength: 100 });
  const list = h("div", { class: "list" });
  const form = h("form", { role: "search", onsubmit: (e) => { e.preventDefault(); const v = input.value.trim(); if (v.length >= 2) go(`/search?q=${encodeURIComponent(v)}`, { replace: true }); } }, input);
  view.replaceChildren(h("div", { class: "page" }, h("h1", null, "Search"), form), list);
  if (!q) { setTimeout(() => input.focus(), 50); list.replaceChildren(h("div", { class: "empty" }, h("p", null, "Search every story from the last two weeks."))); return; }
  list.replaceChildren(...skeleton(3));
  try {
    const d = await api(`/search?q=${encodeURIComponent(q)}`);
    list.replaceChildren(...d.stories.map(card));
    if (!d.stories.length) list.replaceChildren(h("div", { class: "empty" }, h("h3", null, "No stories found"), h("p", null, "Try fewer or different words.")));
  } catch (e) { list.replaceChildren(h("div", { class: "empty" }, h("h3", null, "Couldn't search"), h("p", null, e.message))); }
}

/* ------------------------------------------------------------------ gift the creator */
// The creator's Bitcoin address. Checked: valid mainnet address (Base58Check), and the QR code in
// /icons/gift-btc-qr.svg decodes to exactly "bitcoin:" + this address.
const BTC_ADDRESS = "1H9MwsSpAH4v6bdVNYSZuWafac5EZD3DkY";

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* older browsers: select and copy */ }
  const t = h("textarea", { readonly: "", style: { position: "fixed", opacity: "0" } }, text);
  document.body.append(t); t.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch { ok = false; }
  t.remove();
  return ok;
}

function renderGift() {
  setTitle("Gift some BTC");
  const label = h("span", null, "Copy address");
  const icon = h("span", { class: "gift-ico" }, ic("copy"));
  const copyBtn = h("button", { class: "btn primary gift-copy", type: "button" }, icon, label);
  copyBtn.onclick = async () => {
    if (await copyText(BTC_ADDRESS)) {
      copyBtn.classList.add("done"); icon.replaceChildren(ic("check")); label.textContent = "Copied";
      toast("Bitcoin address copied");
      clearTimeout(copyBtn.t);
      copyBtn.t = setTimeout(() => { copyBtn.classList.remove("done"); icon.replaceChildren(ic("copy")); label.textContent = "Copy address"; }, 2400);
    } else {
      const sel = window.getSelection(); sel.removeAllRanges(); sel.selectAllChildren(addr);
      toast("The address is selected. Copy it with your device's copy command.");
    }
  };
  const addr = h("code", { class: "gift-addr" }, BTC_ADDRESS);
  const page = h("div", { class: "page gift" },
    h("section", { class: "gift-hero" },
      h("div", { class: "gift-orb", "aria-hidden": "true" },
        h("span", { class: "gift-ring" }), h("span", { class: "gift-ring r2" }), h("span", { class: "gift-ring r3" }),
        h("span", { class: "gift-coin" }, "₿")),
      h("h1", null, "Gift the creator"),
      h("p", { class: "sub" }, "Breakpad is free, with no ads and no tracking, and it will stay that way. If it helps you keep up with the world without social media, you can send a gift in Bitcoin to the person who made it. Jazakallahu khayran.")),
    h("section", { class: "gift-card" },
      h("div", { class: "gift-qr" }, h("img", { src: "/icons/gift-btc-qr.svg", alt: "QR code of the Bitcoin address", width: "220", height: "220" })),
      h("div", { class: "gift-info" },
        h("span", { class: "gift-label" }, "Bitcoin (BTC) address"),
        addr,
        h("div", { class: "gift-actions" }, copyBtn,
          h("a", { class: "btn", href: `bitcoin:${BTC_ADDRESS}` }, ic("ext"), h("span", null, "Open in wallet"))),
        h("p", { class: "gift-hint" }, "Scan the code with your wallet app, or copy the address."))),
    h("ul", { class: "gift-notes" },
      h("li", null, "Send only Bitcoin (BTC), on the Bitcoin network. Other coins, or Bitcoin sent on another network, cannot be recovered."),
      h("li", null, "After pasting, check that the address starts with ", h("b", null, "1H9M"), " and ends with ", h("b", null, "DkY"), "."),
      h("li", null, "Every gift is voluntary. Nothing in Breakpad is locked behind it.")));
  $("#view").replaceChildren(page);
}

async function renderSaved() {
  setTitle("Saved");
  const view = $("#view");
  const list = h("div", { class: "list" });
  view.replaceChildren(h("div", { class: "page" }, h("h1", null, "Saved"), h("p", { class: "sub" }, "Kept on this device only. No account needed.")), list);
  if (!S.saved.length) { list.replaceChildren(h("div", { class: "empty" }, h("h3", null, "Nothing saved yet"), h("p", null, "Tap the bookmark on any story to keep it here."))); return; }
  const fallback = (x) => h("article", { class: "card" }, h("div", { class: "meta", style: catStyle(x.category) }, h("span", { class: "cat" }, CAT_LABEL[x.category] || ""), h("span", { class: "sep" }), h("span", { class: "src" }, x.outlet)),
    h("div", { class: "cbody noimg" }, h("div", null, h("h2", { class: "ctitle" }, safeHttp(x.url) ? h("a", { href: x.url, target: "_blank", rel: "noopener nofollow" }, x.title) : x.title))),
    h("div", { class: "foot" }, h("span", { class: "why" }, "Older than two weeks — opens the original"), h("button", { class: "act", "aria-label": "Remove", onclick: (e) => { S.saved = S.saved.filter((y) => y.id !== x.id); store.set("bp.saved", S.saved); e.target.closest(".card").remove(); } }, ic("x"))));
  list.replaceChildren(...skeleton(2));
  try {
    const d = await api(`/cards?ids=${S.saved.map((x) => x.id).slice(0, 100).join(",")}`);
    const by = new Map(d.stories.map((s) => [s.id, s]));
    list.replaceChildren(...S.saved.map((x) => by.has(x.id) ? card(by.get(x.id)) : fallback(x)));
  } catch { list.replaceChildren(...S.saved.map(fallback)); }
}

/* ------------------------------------------------------------------ settings */
const METHODS = [[1, "Karachi (Univ. of Islamic Sciences)"], [2, "ISNA (North America)"], [3, "Muslim World League"], [4, "Umm al-Qura, Makkah"], [5, "Egyptian General Authority"], [8, "Gulf Region"], [9, "Kuwait"], [10, "Qatar"], [11, "Singapore"], [13, "Diyanet, Turkey"], [15, "Moonsighting Committee"]];
async function renderSettings(focusAbout) {
  setTitle(focusAbout ? "About" : "Settings");
  const view = $("#view");
  const page = h("div", { class: "page" }, h("h1", null, "Settings"), h("p", { class: "sub" }, "Everything here stays on this device. Breakpad has no accounts and no tracking."),
    h("a", { class: "gift-banner", href: "/gift" }, h("span", { class: "gift-mini", "aria-hidden": "true" }, "₿"),
      h("span", null, h("b", null, "Gift some BTC"), h("small", null, "Breakpad is free. A gift to its creator keeps it going.")), ic("gift")));

  // topics
  const topics = h("div");
  const drawTopics = () => topics.replaceChildren(...CATS.filter(([k]) => k !== "country").map(([k, label]) => {
    const mode = S.prefs.follow.includes(k) ? "follow" : S.prefs.mute.includes(k) ? "mute" : "normal";
    const set = (m) => {
      S.prefs.follow = S.prefs.follow.filter((x) => x !== k); S.prefs.mute = S.prefs.mute.filter((x) => x !== k);
      if (m === "follow") S.prefs.follow.push(k); if (m === "mute") S.prefs.mute.push(k);
      savePrefs(); S.views.clear(); drawTopics();
    };
    return h("div", { class: "topic", style: catStyle(k) }, h("span", { class: "name" }, h("span", { class: "dot" }), label),
      h("div", { class: "seg", role: "radiogroup", "aria-label": label }, [["normal", "Normal"], ["follow", "Follow"], ["mute", "Mute"]].map(([m, t]) =>
        h("button", { class: mode === m ? "on" : "", role: "radio", "aria-checked": mode === m, onclick: () => set(m) }, t))));
  }));
  drawTopics();
  const wordInput = h("input", { class: "input", placeholder: "Mute a word or name", maxlength: 40, "aria-label": "Word to mute" });
  const words = h("div", { class: "words" });
  const drawWords = () => words.replaceChildren(...S.prefs.words.map((w) => h("button", { class: "chip", onclick: () => { S.prefs.words = S.prefs.words.filter((x) => x !== w); savePrefs(); S.views.clear(); drawWords(); } }, w, " ×")));
  drawWords();
  page.append(h("div", { class: "box" }, h("h3", null, "Topics"), h("p", null, "Follow puts a topic first in the topic menu. Mute hides it from All topics."), topics,
    h("form", { class: "row", style: { marginTop: "12px" }, onsubmit: (e) => { e.preventDefault(); const v = wordInput.value.trim().toLowerCase(); if (v.length >= 2 && !S.prefs.words.includes(v)) { S.prefs.words.push(v); savePrefs(); S.views.clear(); drawWords(); } wordInput.value = ""; } },
      wordInput, h("button", { class: "btn small", type: "submit" }, "Mute")), words));

  // location
  const g = geoPrefs() || {};
  const ccSel = h("select", { class: "input", "aria-label": "Your country" },
    h("option", { value: "", disabled: "", selected: !g.cc }, "Choose your country"),
    Object.keys(CUR).map((cc) => [cc, regionName(cc)]).sort((a, b) => a[1].localeCompare(b[1])).map(([cc, n]) => h("option", { value: cc, selected: g.cc === cc }, n)));
  page.append(h("div", { class: "box", id: "location" }, h("h3", null, "Your location"),
    h("p", null, "Picks Your country, the Pulse region, your currency in Markets and prayer times. Breakpad works it out from your internet connection (IP address, via Cloudflare), never from your device's GPS. It is kept only on this device."),
    g.cc ? h("p", { class: "note", style: { margin: "0 0 10px" } }, g.auto ? `From your connection: ${[g.city, g.country].filter(Boolean).join(", ")}.` : `Set by you: ${g.country}.`) : null,
    h("label", { class: "field" }, h("span", null, "Country"), ccSel),
    h("div", { class: "row", style: { flexWrap: "wrap" } },
      h("button", { class: "btn primary small", onclick: () => {
        const cc = ccSel.value;
        if (!cc) { toast("Choose your country first"); return; }
        store.set("bp.geo", { ...g, cc, country: regionName(cc), auto: false });
        const pr = prayerPrefs();
        if (pr.auto) store.set("bp.prayer", { ...pr, method: methodFor(cc) });
        S.views.clear(); paintSide(); toast("Saved");
      } }, "Save"),
      h("button", { class: "btn small", onclick: async () => {
        localStorage.removeItem("bp.geo");
        const pr = store.get("bp.prayer", null);
        if (pr) store.set("bp.prayer", { ...pr, auto: true });
        await detectGeo(true); S.views.clear(); paintSide(); renderSettings();
        toast(geoPrefs()?.cc ? "Location updated from your connection" : "Your connection gives no location here. Choose your country above.");
      } }, "Detect again"))));

  // prayer
  const p = prayerPrefs();
  const city = h("input", { class: "input", value: p.city, maxlength: 60, "aria-label": "City" });
  const country = h("input", { class: "input", value: /^[A-Z]{2}$/.test(p.country) ? regionName(p.country) : p.country, maxlength: 60, "aria-label": "Country" });
  const method = h("select", { class: "input", "aria-label": "Calculation method" }, METHODS.map(([v, n]) => h("option", { value: v, selected: +p.method === v }, n)));
  const school = h("select", { class: "input", "aria-label": "Asr" }, h("option", { value: 1, selected: +p.school === 1 }, "Hanafi (later Asr)"), h("option", { value: 0, selected: +p.school === 0 }, "Shafi'i, Maliki, Hanbali"));
  const lang = h("select", { class: "input", "aria-label": "Translation" }, [["en", "English (Saheeh International)"], ["both", "English + বাংলা"], ["bn", "বাংলা"]].map(([v, n]) => h("option", { value: v, selected: p.lang === v }, n)));
  page.append(h("div", { class: "box", id: "prayer" }, h("h3", null, "Prayer times & Quran"),
    h("p", null, "For the Today card. Times from Aladhan; verses from alquran.cloud; hadith from An-Nawawi's Forty and Hadith Qudsi."),
    h("p", { class: "note", style: { margin: "0 0 10px" } }, p.auto ? "City from your internet connection. Type your own city to change it." : "Using the city you set."),
    h("div", { class: "grid2" }, h("label", { class: "field" }, h("span", null, "City"), city), h("label", { class: "field" }, h("span", null, "Country"), country)),
    h("label", { class: "field" }, h("span", null, "Calculation method"), method),
    h("div", { class: "grid2" }, h("label", { class: "field" }, h("span", null, "Asr"), school), h("label", { class: "field" }, h("span", null, "Translation"), lang)),
    h("button", { class: "btn primary small", onclick: () => {
      const cv = country.value.trim();
      // Typing a city means the reader wants that city, not the device's position.
      store.set("bp.prayer", { lat: null, lon: null, tz: "", city: city.value.trim() || "Dhaka", country: cv === regionName(p.country) ? p.country : cv || "Bangladesh", method: +method.value, school: +school.value, lang: lang.value, langSet: true, auto: false });
      S.views.clear(); paintSide(); toast("Saved");
    } }, "Save")));

  // install
  const standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  if (!standalone) {
    const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
    page.append(h("div", { class: "box" }, h("h3", null, "Install Breakpad"),
      h("p", null, ios ? "In Safari, tap Share, then “Add to Home Screen”." : "Add Breakpad to your home screen or desktop. It opens like a normal app."),
      S.installEvt ? h("button", { class: "btn primary small", onclick: async () => { S.installEvt.prompt(); await S.installEvt.userChoice; S.installEvt = null; renderSettings(); } }, "Install") : null));
  }

  // about + sources
  const statusBox = h("div", { class: "srcs" }, "Loading…");
  const about = h("div", { class: "box", id: "about" }, h("h3", null, "How Breakpad decides"),
    h("p", null, "Nothing is ranked by likes or views. Headlines from over a hundred trusted sources are grouped into one story per event. A story rises when independent outlets agree it matters, when it is discussed on Hacker News and Bluesky, searched on Google, or trending on YouTube and Mastodon. Gossip, sports scores and other brain rot are pushed down. AI summaries are labelled; headlines are always the publishers' own."),
    h("details", null, h("summary", { style: { cursor: "pointer", color: "var(--sage)", fontWeight: 600 } }, "Sources and their health"), statusBox));
  if (focusAbout) {
    // /about is its own short page: what Breakpad is and how it ranks, plus source health.
    const pg = h("div", { class: "page" }, h("h1", null, "About Breakpad"),
      h("p", { class: "sub" }, "A calm, free news reader. Only what truly matters, ranked by importance — never by likes or views. No accounts, no ads, no tracking."),
      about,
      h("p", { class: "foot-links" }, h("a", { href: "/settings" }, "Settings"), h("a", { href: "/topic/world" }, "World news"), h("a", { href: "/sitemap.xml" }, "Sitemap"), h("a", { href: "https://github.com/ImanAura/breakpad-muslim-media", target: "_blank", rel: "noopener" }, "Source code"), h("a", { href: "/gift" }, "Gift some BTC")));
    about.querySelector("details").open = true;
    view.replaceChildren(pg);
  }
  else page.append(about,
    h("div", { class: "box" }, h("h3", null, "Your data"), h("p", null, `${S.saved.length} saved stories, ${S.hidden.size} hidden, ${S.prefs.mute.length + S.prefs.words.length} mutes — all on this device.`),
      h("button", { class: "btn small", onclick: () => { if (confirm("Clear saved stories, mutes and settings on this device?")) { localStorage.clear(); location.href = "/"; } } }, "Clear this device")),
    h("p", { class: "foot-links" }, h("a", { href: "/about" }, "About"), h("a", { href: "/gift" }, "Gift some BTC"), h("a", { href: "/sitemap.xml" }, "Sitemap"), "Breakpad · no ads, no tracking"));
  if (!focusAbout) view.replaceChildren(page);
  api("/status").then((d) => {
    const all = Object.values(d.sources).flat();
    statusBox.replaceChildren(...all.map((s) => h("div", null, h("span", { class: s.ok ? "ok" : "bad" }, s.ok ? "● " : "○ "), s.name)));
  }).catch(() => statusBox.replaceChildren("Unavailable"));
}
// Breakpad no longer sends alerts: a device that subscribed earlier quietly unsubscribes once.
async function dropOldAlerts() {
  try {
    const reg = await navigator.serviceWorker?.getRegistration();
    const sub = reg && await reg.pushManager?.getSubscription();
    if (sub) { await post("/push/remove", { endpoint: sub.endpoint }).catch(() => {}); await sub.unsubscribe(); }
  } catch { /* not supported */ }
}

/* ------------------------------------------------------------------ side panel (desktop) */
let sideAt = 0;
function paintSide() {
  const side = $("#side");
  if (!side || getComputedStyle(side).display === "none") return;
  sideAt = Date.now();
  const trends = h("div", null, skeleton(1));
  side.replaceChildren(
    todayCard(),
    h("div", { class: "box" }, h("h3", null, "Markets", h("a", { href: "/pulse" }, "More")), marketGrid()),
    h("div", { class: "box" }, h("h3", null, homeRegion() === "MASTODON" ? "Shared around the world" : `Trending in ${GEO[homeRegion()]}`, h("a", { href: "/pulse" }, "Pulse")), trends),
    h("p", { class: "foot-links" }, h("a", { href: "/about" }, "About"), h("a", { href: "/settings" }, "Settings"), h("a", { href: "/topic/world" }, "World news"), h("br"), "Breakpad · only what truly matters"));
  api("/trends").then((d) => {
    const rg = homeRegion();
    const rows = d.trends.filter((t) => t.geo === rg).slice(0, 6);
    trends.replaceChildren(...rows.map((t) => rg === "MASTODON"
      ? h("a", { class: "mini", href: t.story_path || safeHttp(t.news[0]?.url) || "/pulse", ...(t.story_path ? {} : { target: "_blank", rel: "noopener nofollow" }) }, t.news[0]?.title || t.term, h("small", null, t.news[0]?.source || ""))
      : h("a", { class: "mini", href: t.story_path || `/search?q=${encodeURIComponent(t.term)}` }, t.term, h("small", null, `${t.traffic || ""} searches`))));
    if (!rows.length) trends.replaceChildren(h("p", { class: "cite" }, "Nothing trending right now."));
  }).catch(() => trends.replaceChildren(h("p", { class: "cite" }, "Unavailable.")));
}
addEventListener("resize", () => { if (Date.now() - sideAt > 1000 && !$("#side").children.length) paintSide(); });
setInterval(() => { if (!document.hidden) paintSide(); }, 10 * 60e3);

/* ------------------------------------------------------------------ boot */
addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); S.installEvt = e; });
addEventListener("offline", () => toast("You're offline"));
document.addEventListener("click", (e) => { if (e.target.closest('a[href^="/story/"]')) S.cameFromApp = true; }, true);

async function boot() {
  $$("[data-icon]").forEach((el) => { el.replaceWith(ic(el.dataset.icon)); });
  try { S.boot = JSON.parse($("#boot")?.textContent || "null"); } catch { S.boot = null; }
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  const [cfg] = await Promise.all([api("/config").catch(() => null), detectGeo().catch(() => null)]);
  S.config = cfg || { categories: [] };
  await render();
  dropOldAlerts();
  paintSide();
}
boot();
