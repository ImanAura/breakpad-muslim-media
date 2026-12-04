"""Countries a visitor can be in, and the words that say a story is about that country.

Used by the "Your country" topic. The visitor's country comes from their own device (time zone) or from
Cloudflare's CF-IPCountry header via /api/geo; nothing about the visitor is stored on the server.
"""
from __future__ import annotations

import re

# ISO code -> (name, words that mark a story as being about the country: name, demonym, capital, big cities)
COUNTRIES: dict[str, tuple[str, list[str]]] = {
    "BD": ("Bangladesh", ["Bangladesh", "Bangladeshi", "Dhaka", "Chittagong", "Chattogram", "Rohingya"]),
    "IN": ("India", ["India", "Indian", "New Delhi", "Delhi", "Mumbai", "Bengaluru", "Kolkata", "Modi"]),
    "PK": ("Pakistan", ["Pakistan", "Pakistani", "Islamabad", "Karachi", "Lahore"]),
    "AF": ("Afghanistan", ["Afghanistan", "Afghan", "Kabul", "Taliban"]),
    "LK": ("Sri Lanka", ["Sri Lanka", "Sri Lankan", "Colombo"]),
    "NP": ("Nepal", ["Nepal", "Nepali", "Nepalese", "Kathmandu"]),
    "US": ("United States", ["United States", "U.S.", "US", "American", "Washington", "White House", "Congress",
                             "Pentagon", "Trump"]),
    "CA": ("Canada", ["Canada", "Canadian", "Ottawa", "Toronto", "Carney"]),
    "GB": ("United Kingdom", ["United Kingdom", "UK", "U.K.", "Britain", "British", "England", "London",
                              "Scotland", "Wales", "Starmer"]),
    "IE": ("Ireland", ["Ireland", "Irish", "Dublin"]),
    "AU": ("Australia", ["Australia", "Australian", "Canberra", "Sydney", "Melbourne"]),
    "NZ": ("New Zealand", ["New Zealand", "Wellington", "Auckland"]),
    "SA": ("Saudi Arabia", ["Saudi Arabia", "Saudi", "Riyadh", "Jeddah", "Makkah", "Mecca", "Madinah", "Medina"]),
    "AE": ("United Arab Emirates", ["United Arab Emirates", "UAE", "Emirati", "Dubai", "Abu Dhabi"]),
    "QA": ("Qatar", ["Qatar", "Qatari", "Doha"]),
    "KW": ("Kuwait", ["Kuwait", "Kuwaiti"]),
    "BH": ("Bahrain", ["Bahrain", "Bahraini", "Manama"]),
    "OM": ("Oman", ["Oman", "Omani", "Muscat"]),
    "YE": ("Yemen", ["Yemen", "Yemeni", "Sanaa", "Houthi", "Houthis"]),
    "JO": ("Jordan", ["Jordan", "Jordanian", "Amman"]),
    "LB": ("Lebanon", ["Lebanon", "Lebanese", "Beirut", "Hezbollah"]),
    "SY": ("Syria", ["Syria", "Syrian", "Damascus", "Aleppo"]),
    "IQ": ("Iraq", ["Iraq", "Iraqi", "Baghdad"]),
    "IR": ("Iran", ["Iran", "Iranian", "Tehran"]),
    "PS": ("Palestine", ["Palestine", "Palestinian", "Palestinians", "Gaza", "West Bank", "Ramallah"]),
    "IL": ("Israel", ["Israel", "Israeli", "Jerusalem", "Tel Aviv", "Netanyahu"]),
    "TR": ("Türkiye", ["Turkey", "Türkiye", "Turkish", "Ankara", "Istanbul", "Erdogan", "Erdoğan"]),
    "EG": ("Egypt", ["Egypt", "Egyptian", "Cairo"]),
    "MA": ("Morocco", ["Morocco", "Moroccan", "Rabat", "Casablanca"]),
    "DZ": ("Algeria", ["Algeria", "Algerian", "Algiers"]),
    "TN": ("Tunisia", ["Tunisia", "Tunisian", "Tunis"]),
    "LY": ("Libya", ["Libya", "Libyan", "Tripoli"]),
    "SD": ("Sudan", ["Sudan", "Sudanese", "Khartoum", "Darfur"]),
    "NG": ("Nigeria", ["Nigeria", "Nigerian", "Abuja", "Lagos"]),
    "GH": ("Ghana", ["Ghana", "Ghanaian", "Accra"]),
    "KE": ("Kenya", ["Kenya", "Kenyan", "Nairobi"]),
    "ET": ("Ethiopia", ["Ethiopia", "Ethiopian", "Addis Ababa"]),
    "TZ": ("Tanzania", ["Tanzania", "Tanzanian", "Dodoma", "Dar es Salaam"]),
    "UG": ("Uganda", ["Uganda", "Ugandan", "Kampala"]),
    "SO": ("Somalia", ["Somalia", "Somali", "Mogadishu"]),
    "ZA": ("South Africa", ["South Africa", "South African", "Pretoria", "Johannesburg", "Cape Town"]),
    "ID": ("Indonesia", ["Indonesia", "Indonesian", "Jakarta"]),
    "MY": ("Malaysia", ["Malaysia", "Malaysian", "Kuala Lumpur"]),
    "SG": ("Singapore", ["Singapore", "Singaporean"]),
    "PH": ("Philippines", ["Philippines", "Philippine", "Filipino", "Manila"]),
    "TH": ("Thailand", ["Thailand", "Thai", "Bangkok"]),
    "VN": ("Vietnam", ["Vietnam", "Vietnamese", "Hanoi"]),
    "MM": ("Myanmar", ["Myanmar", "Burma", "Burmese", "Yangon", "Naypyidaw"]),
    "CN": ("China", ["China", "Chinese", "Beijing", "Shanghai", "Xi Jinping"]),
    "HK": ("Hong Kong", ["Hong Kong"]),
    "TW": ("Taiwan", ["Taiwan", "Taiwanese", "Taipei"]),
    "JP": ("Japan", ["Japan", "Japanese", "Tokyo"]),
    "KR": ("South Korea", ["South Korea", "South Korean", "Seoul"]),
    "RU": ("Russia", ["Russia", "Russian", "Moscow", "Kremlin", "Putin"]),
    "UA": ("Ukraine", ["Ukraine", "Ukrainian", "Kyiv", "Zelensky", "Zelenskyy"]),
    "DE": ("Germany", ["Germany", "German", "Berlin", "Merz"]),
    "FR": ("France", ["France", "French", "Paris", "Macron"]),
    "IT": ("Italy", ["Italy", "Italian", "Rome", "Meloni"]),
    "ES": ("Spain", ["Spain", "Spanish", "Madrid"]),
    "PT": ("Portugal", ["Portugal", "Portuguese", "Lisbon"]),
    "NL": ("Netherlands", ["Netherlands", "Dutch", "Amsterdam", "The Hague"]),
    "BE": ("Belgium", ["Belgium", "Belgian", "Brussels"]),
    "CH": ("Switzerland", ["Switzerland", "Swiss", "Geneva", "Zurich"]),
    "AT": ("Austria", ["Austria", "Austrian", "Vienna"]),
    "SE": ("Sweden", ["Sweden", "Swedish", "Stockholm"]),
    "NO": ("Norway", ["Norway", "Norwegian", "Oslo"]),
    "DK": ("Denmark", ["Denmark", "Danish", "Copenhagen"]),
    "FI": ("Finland", ["Finland", "Finnish", "Helsinki"]),
    "PL": ("Poland", ["Poland", "Polish", "Warsaw"]),
    "GR": ("Greece", ["Greece", "Greek", "Athens"]),
    "BR": ("Brazil", ["Brazil", "Brazilian", "Brasilia", "São Paulo", "Rio de Janeiro", "Lula"]),
    "MX": ("Mexico", ["Mexico", "Mexican", "Mexico City"]),
    "AR": ("Argentina", ["Argentina", "Argentine", "Buenos Aires", "Milei"]),
    "CO": ("Colombia", ["Colombia", "Colombian", "Bogotá", "Bogota"]),
    "CL": ("Chile", ["Chile", "Chilean", "Santiago"]),
    "PE": ("Peru", ["Peru", "Peruvian", "Lima"]),
    "VE": ("Venezuela", ["Venezuela", "Venezuelan", "Caracas", "Maduro"]),
}

_RX: dict[str, re.Pattern] = {}


def country_rx(cc: str) -> re.Pattern | None:
    """Case-sensitive on purpose: "US" the country, not "us" the pronoun; "Turkey" the country, not the bird."""
    if cc not in COUNTRIES:
        return None
    if cc not in _RX:
        words = sorted(COUNTRIES[cc][1], key=len, reverse=True)
        _RX[cc] = re.compile(r"(?<![\w.])(" + "|".join(re.escape(w) for w in words) + r")(?![\w])")
    return _RX[cc]


def normalize(cc: str | None) -> str | None:
    cc = (cc or "").strip().upper()
    return cc if re.fullmatch(r"[A-Z]{2}", cc) and cc not in ("XX", "T1") else None


# Main city per country (a key of prayercalc.CITIES): the place used when the connection only tells the country.
MAIN_CITY = {
    "BD": "dhaka", "IN": "new delhi", "PK": "karachi", "AF": "kabul", "LK": "colombo", "NP": "kathmandu",
    "US": "new york", "CA": "toronto", "GB": "london", "IE": "dublin", "AU": "sydney", "NZ": "auckland",
    "SA": "riyadh", "AE": "dubai", "QA": "doha", "KW": "kuwait city", "BH": "manama", "OM": "muscat", "YE": "aden",
    "JO": "amman", "LB": "beirut", "SY": "damascus", "IQ": "baghdad", "IR": "tehran", "PS": "hebron",
    "IL": "jerusalem", "TR": "istanbul", "EG": "cairo", "MA": "casablanca", "DZ": "algiers", "TN": "tunis",
    "LY": "tripoli", "SD": "khartoum", "NG": "lagos", "GH": "accra", "KE": "nairobi", "ET": "addis ababa",
    "TZ": "dar es salaam", "UG": "kampala", "SO": "mogadishu", "ZA": "johannesburg", "ID": "jakarta",
    "MY": "kuala lumpur", "SG": "singapore", "PH": "manila", "TH": "bangkok", "VN": "ho chi minh", "MM": "yangon",
    "CN": "beijing", "HK": "hong kong", "TW": "taipei", "JP": "tokyo", "KR": "seoul", "RU": "moscow", "UA": "kyiv",
    "DE": "berlin", "FR": "paris", "IT": "rome", "ES": "madrid", "PT": "lisbon", "NL": "amsterdam",
    "BE": "brussels", "CH": "zurich", "AT": "vienna", "SE": "stockholm", "NO": "oslo", "DK": "copenhagen",
    "FI": "helsinki", "PL": "warsaw", "GR": "athens", "BR": "sao paulo", "MX": "mexico city",
    "AR": "buenos aires", "CO": "bogota", "CL": "santiago", "PE": "lima", "VE": "caracas",
}


def _header(headers, name: str) -> str:
    """A Cloudflare header as text. Cloudflare sends UTF-8 (a city like "Joypur Hāt"), but HTTP servers hand
    header bytes over as Latin-1, so re-read them as UTF-8 when they are valid UTF-8."""
    value = (headers.get(name) or "").strip()
    try:
        return value.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value


def locate(headers) -> dict:
    """Where a visitor's connection comes from, as Cloudflare sees their IP address. City-level headers
    (cf-ipcity, cf-iplatitude, ...) arrive only when Cloudflare's "visitor location headers" are on;
    otherwise the country's main city stands in. Coordinates are rounded to about 10 km."""
    from zoneinfo import ZoneInfo

    from .prayercalc import CITIES
    cc = normalize(headers.get("cf-ipcountry"))
    out = {"country": cc, "name": COUNTRIES.get(cc, (None,))[0] if cc else None, "known": cc in COUNTRIES,
           "city": None, "lat": None, "lon": None, "tz": None, "source": None}
    if not cc:
        return out
    city = _header(headers, "cf-ipcity")
    tz = _header(headers, "cf-timezone")
    try:
        lat, lon = float(headers.get("cf-iplatitude") or "x"), float(headers.get("cf-iplongitude") or "x")
        ZoneInfo(tz)
        if city and re.fullmatch(r"[\w .,'\-]{1,60}", city) and -90 <= lat <= 90 and -180 <= lon <= 180:
            out.update(city=city, lat=round(lat, 1), lon=round(lon, 1), tz=tz, source="ip-city")
            return out
    except Exception:  # noqa: BLE001 - headers missing or malformed: fall back to the country
        pass
    key = MAIN_CITY.get(cc)
    if key and key in CITIES:
        lat, lon, tz = CITIES[key]
        out.update(city=key.title(), lat=lat, lon=lon, tz=tz, source="ip-country")
    return out
