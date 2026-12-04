"""The daily spiritual card: prayer times, a verse of the Quran and a hadith.

All text comes from free public APIs, never from memory or an AI:
  - Prayer times and Hijri date: Aladhan (api.aladhan.com)
  - Quran: alquran.cloud — Arabic (Uthmani), English (Saheeh International), Bangla (Muhiuddin Khan, bn.bengali)
  - Hadith: fawazahmed0/hadith-api on jsDelivr — An-Nawawi's Forty (English + Bangla) and Forty Hadith Qudsi (English)
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re

from . import db
from .sources import client

log = logging.getLogger("breakpad.spiritual")

# Verses chosen for daily reflection (surah:ayah). The text itself is fetched from the API.
VERSES = [
    "2:152", "2:153", "2:186", "2:201", "2:255", "2:286", "3:8", "3:26", "3:139", "3:159", "3:173", "3:190",
    "3:200", "4:28", "6:162", "7:56", "8:46", "9:51", "10:57", "11:88", "12:87", "13:11", "13:28", "14:7",
    "15:49", "16:97", "16:128", "17:80", "18:46", "20:25", "20:114", "21:87", "24:35", "25:63", "28:24",
    "29:45", "29:69", "31:17", "33:41", "35:15", "39:10", "39:53", "40:60", "41:30", "42:36", "49:10",
    "49:13", "50:16", "51:56", "57:4", "57:20", "59:18", "62:10", "64:11", "65:2", "65:3", "67:2", "73:20",
    "93:5", "94:5", "94:6",
]
# Hadith collections that are short, complete teachings: (edition, bangla edition or None, size, label)
HADITH = [("eng-nawawi", "ben-nawawi", 42, "An-Nawawi's Forty Hadith"), ("eng-qudsi", None, 40, "Forty Hadith Qudsi")]
METHODS = {1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23}
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


async def _verse(key: str) -> dict | None:
    cached = db.kv_get(f"ayah:{key}")
    if cached:
        return cached
    r = await client().get(f"https://api.alquran.cloud/v1/ayah/{key}/editions/quran-uthmani,en.sahih,bn.bengali")
    r.raise_for_status()
    data = {d["edition"]["identifier"]: d for d in r.json()["data"]}
    ar = data["quran-uthmani"]
    out = {
        "key": key, "arabic": ar["text"], "en": data["en.sahih"]["text"], "bn": data["bn.bengali"]["text"],
        "surah": ar["surah"]["englishName"], "surah_meaning": ar["surah"]["englishNameTranslation"],
        "ref": f"{ar['surah']['englishName']} {ar['surah']['number']}:{ar['numberInSurah']}",
        "url": f"https://quran.com/{ar['surah']['number']}/{ar['numberInSurah']}",
        "translation": "Saheeh International",
    }
    db.kv_set(f"ayah:{key}", out)
    return out


async def _hadith(edition: str, bn_edition: str | None, n: int, label: str) -> dict | None:
    k = f"hadith:{edition}:{n}"
    cached = db.kv_get(k)
    if cached:
        return cached
    base = "https://cdn.jsdelivr.net/gh/fawazahmed0/hadith-api@1/editions"
    r = await client().get(f"{base}/{edition}/{n}.min.json")
    r.raise_for_status()
    h = r.json()["hadiths"][0]
    out = {"en": h["text"].strip(), "bn": "", "ref": f"{label} #{h['hadithnumber']}"}
    if bn_edition:
        try:
            rb = await client().get(f"{base}/{bn_edition}/{n}.min.json")
            rb.raise_for_status()
            out["bn"] = rb.json()["hadiths"][0]["text"].strip()
        except Exception:
            pass
    db.kv_set(k, out)
    return out


def _calculate(out: dict, day: dt.date, city: str, lat: float | None, lon: float | None, tz: str | None,
               method: int, school: int) -> None:
    """Aladhan is down: work the times out here, from the coordinates or from a known city."""
    from zoneinfo import ZoneInfo

    from . import prayercalc
    place = (lat, lon, tz) if lat is not None and lon is not None else prayercalc.lookup(city)
    if not place or not place[2]:
        return
    try:
        ZoneInfo(place[2])
        out["timings"] = prayercalc.times(day, place[0], place[1], place[2], method, school)
        out["timezone"] = place[2]
        out["computed"] = True
    except Exception as e:  # noqa: BLE001 - unknown time zone name
        log.warning("prayer calculation failed: %s", e)


def _last_good(out: dict, city: str, country: str, method: int, school: int) -> None:
    """Aladhan is down: reuse the latest stored day for the same place (times move about a minute a day)."""
    from .geo import COUNTRIES
    names = {country.lower()}
    for cc, (name, _) in COUNTRIES.items():
        if country.lower() in (cc.lower(), name.lower()):
            names |= {cc.lower(), name.lower()}
    for n in names:
        r = db.q1("SELECT v FROM kv WHERE k LIKE ? ORDER BY rowid DESC LIMIT 1",
                  (f"spiritual:%:{city.lower()}:{n}:{method}:{school}",))
        if r:
            old = json.loads(r["v"])
            if old.get("timings"):
                out.update({k: old[k] for k in ("timings", "timezone", "method_name") if k in old})
                out["stale_from"] = old.get("date")
                return


async def daily(city: str, country: str, method: int, school: int, date: str | None,
                lat: float | None = None, lon: float | None = None, tz: str | None = None) -> dict:
    today = dt.date.today()
    if date and _DATE.match(date):
        y, m, d = (int(x) for x in date.split("-"))  # the visitor's own date, YYYY-MM-DD
        try:
            today = dt.date(y, m, d)
        except ValueError:
            pass
    date_s = today.strftime("%d-%m-%Y")
    method = method if method in METHODS else 1
    school = 1 if school == 1 else 0
    city = city.strip()[:60] or "Dhaka"
    country = country.strip()[:60] or "Bangladesh"
    by_coords = lat is not None and lon is not None
    ck = f"spiritual:{date_s}:{city.lower()}:{country.lower()}:{method}:{school}"
    cached = None if by_coords else db.kv_get(ck)
    if cached:
        return cached

    out: dict = {"date": date_s, "city": city, "country": country, "method": method, "school": school,
                 "precise": by_coords}
    try:
        if by_coords:
            r = await client().get(f"https://api.aladhan.com/v1/timings/{date_s}",
                                   params={"latitude": lat, "longitude": lon, "method": method, "school": school})
        else:
            r = await client().get(f"https://api.aladhan.com/v1/timingsByCity/{date_s}",
                                   params={"city": city, "country": country, "method": method, "school": school})
        r.raise_for_status()
        j = r.json()["data"]
        t = j["timings"]
        out["timings"] = {k: t[k] for k in ("Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha")}
        hj = j["date"]["hijri"]
        out["hijri"] = f"{int(hj['day'])} {hj['month']['en']} {hj['year']} AH"
        out["timezone"] = j["meta"].get("timezone", "")
        out["method_name"] = j["meta"].get("method", {}).get("name", "")
    except Exception as e:
        log.warning("prayer times failed: %s", e)
        out["timings"] = None
        _calculate(out, today, city, lat, lon, tz, method, school)
        if not out["timings"] and not by_coords:
            _last_good(out, city, country, method, school)

    doy = today.toordinal()
    try:
        out["ayah"] = await _verse(VERSES[doy % len(VERSES)])
    except Exception as e:
        log.warning("verse failed: %s", e)
        out["ayah"] = None
    try:
        ed, bn, size, label = HADITH[doy % len(HADITH)]
        out["hadith"] = await _hadith(ed, bn, (doy // len(HADITH)) % size + 1, label)
    except Exception as e:
        log.warning("hadith failed: %s", e)
        out["hadith"] = None
    if out.get("timings") and out.get("ayah") and out.get("hadith") and not by_coords and not out.get("stale_from") \
            and not out.get("computed"):
        db.kv_set(ck, out)  # coordinates are not stored: any pair is valid and the table would grow without end
    return out
