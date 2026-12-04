"""Prayer times calculated on the server: the fallback when the Aladhan API is down.

Standard astronomical formulas (sun declination and equation of time from the Julian day), with the
same method angles as Aladhan's method ids. Results match Aladhan within a minute or two.
"""
from __future__ import annotations

import datetime as dt
import math
from zoneinfo import ZoneInfo

# Aladhan method id -> (Fajr angle, Isha angle or minutes after Maghrib as "+90")
METHOD_ANGLES = {
    1: (18, 18), 2: (15, 15), 3: (18, 17), 4: (18.5, "+90"), 5: (19.5, 17.5), 8: (19.5, "+90"),
    9: (18, 17.5), 10: (18, "+90"), 11: (20, 18), 12: (12, 12), 13: (18, 17), 14: (18, 17), 15: (18, 18),
}

# Cities the app can pick from the device's time zone, plus big cities: (lat, lon, IANA time zone).
CITIES = {
    "dhaka": (23.81, 90.41, "Asia/Dhaka"), "chittagong": (22.36, 91.78, "Asia/Dhaka"),
    "chattogram": (22.36, 91.78, "Asia/Dhaka"), "sylhet": (24.90, 91.87, "Asia/Dhaka"),
    "khulna": (22.85, 89.54, "Asia/Dhaka"), "rajshahi": (24.37, 88.60, "Asia/Dhaka"),
    "kolkata": (22.57, 88.36, "Asia/Kolkata"), "delhi": (28.61, 77.21, "Asia/Kolkata"),
    "new delhi": (28.61, 77.21, "Asia/Kolkata"), "mumbai": (19.08, 72.88, "Asia/Kolkata"),
    "karachi": (24.86, 67.01, "Asia/Karachi"), "lahore": (31.55, 74.34, "Asia/Karachi"),
    "islamabad": (33.68, 73.05, "Asia/Karachi"), "kabul": (34.53, 69.17, "Asia/Kabul"),
    "colombo": (6.93, 79.85, "Asia/Colombo"), "kathmandu": (27.72, 85.32, "Asia/Kathmandu"),
    "riyadh": (24.71, 46.68, "Asia/Riyadh"), "jeddah": (21.49, 39.19, "Asia/Riyadh"),
    "makkah": (21.42, 39.83, "Asia/Riyadh"), "mecca": (21.42, 39.83, "Asia/Riyadh"),
    "madinah": (24.47, 39.61, "Asia/Riyadh"), "medina": (24.47, 39.61, "Asia/Riyadh"),
    "dubai": (25.20, 55.27, "Asia/Dubai"), "abu dhabi": (24.45, 54.38, "Asia/Dubai"),
    "doha": (25.29, 51.53, "Asia/Qatar"), "qatar": (25.29, 51.53, "Asia/Qatar"),
    "kuwait": (29.38, 47.99, "Asia/Kuwait"), "kuwait city": (29.38, 47.99, "Asia/Kuwait"),
    "bahrain": (26.23, 50.59, "Asia/Bahrain"), "manama": (26.23, 50.59, "Asia/Bahrain"),
    "muscat": (23.59, 58.41, "Asia/Muscat"), "aden": (12.79, 45.02, "Asia/Aden"),
    "amman": (31.95, 35.93, "Asia/Amman"), "beirut": (33.89, 35.50, "Asia/Beirut"),
    "damascus": (33.51, 36.29, "Asia/Damascus"), "baghdad": (33.31, 44.36, "Asia/Baghdad"),
    "tehran": (35.69, 51.39, "Asia/Tehran"), "gaza": (31.50, 34.47, "Asia/Gaza"),
    "hebron": (31.53, 35.10, "Asia/Hebron"), "jerusalem": (31.77, 35.21, "Asia/Jerusalem"),
    "istanbul": (41.01, 28.98, "Europe/Istanbul"), "ankara": (39.93, 32.86, "Europe/Istanbul"),
    "cairo": (30.04, 31.24, "Africa/Cairo"), "casablanca": (33.57, -7.59, "Africa/Casablanca"),
    "algiers": (36.75, 3.06, "Africa/Algiers"), "tunis": (36.81, 10.18, "Africa/Tunis"),
    "tripoli": (32.89, 13.19, "Africa/Tripoli"), "khartoum": (15.50, 32.56, "Africa/Khartoum"),
    "lagos": (6.52, 3.38, "Africa/Lagos"), "abuja": (9.08, 7.40, "Africa/Lagos"),
    "accra": (5.60, -0.19, "Africa/Accra"), "nairobi": (-1.29, 36.82, "Africa/Nairobi"),
    "addis ababa": (9.03, 38.74, "Africa/Addis_Ababa"), "dar es salaam": (-6.79, 39.21, "Africa/Dar_es_Salaam"),
    "kampala": (0.35, 32.58, "Africa/Kampala"), "mogadishu": (2.05, 45.32, "Africa/Mogadishu"),
    "johannesburg": (-26.20, 28.05, "Africa/Johannesburg"), "cape town": (-33.92, 18.42, "Africa/Johannesburg"),
    "jakarta": (-6.21, 106.85, "Asia/Jakarta"), "kuala lumpur": (3.14, 101.69, "Asia/Kuala_Lumpur"),
    "singapore": (1.35, 103.82, "Asia/Singapore"), "manila": (14.60, 120.98, "Asia/Manila"),
    "bangkok": (13.76, 100.50, "Asia/Bangkok"), "ho chi minh": (10.82, 106.63, "Asia/Ho_Chi_Minh"),
    "yangon": (16.87, 96.20, "Asia/Yangon"), "shanghai": (31.23, 121.47, "Asia/Shanghai"),
    "beijing": (39.90, 116.41, "Asia/Shanghai"), "hong kong": (22.32, 114.17, "Asia/Hong_Kong"),
    "taipei": (25.03, 121.57, "Asia/Taipei"), "tokyo": (35.68, 139.69, "Asia/Tokyo"),
    "seoul": (37.57, 126.98, "Asia/Seoul"), "moscow": (55.76, 37.62, "Europe/Moscow"),
    "kyiv": (50.45, 30.52, "Europe/Kyiv"), "london": (51.51, -0.13, "Europe/London"),
    "birmingham": (52.49, -1.89, "Europe/London"), "manchester": (53.48, -2.24, "Europe/London"),
    "dublin": (53.35, -6.26, "Europe/Dublin"), "berlin": (52.52, 13.40, "Europe/Berlin"),
    "paris": (48.86, 2.35, "Europe/Paris"), "rome": (41.90, 12.50, "Europe/Rome"),
    "madrid": (40.42, -3.70, "Europe/Madrid"), "lisbon": (38.72, -9.14, "Europe/Lisbon"),
    "amsterdam": (52.37, 4.90, "Europe/Amsterdam"), "brussels": (50.85, 4.35, "Europe/Brussels"),
    "zurich": (47.38, 8.54, "Europe/Zurich"), "vienna": (48.21, 16.37, "Europe/Vienna"),
    "stockholm": (59.33, 18.07, "Europe/Stockholm"), "oslo": (59.91, 10.75, "Europe/Oslo"),
    "copenhagen": (55.68, 12.57, "Europe/Copenhagen"), "helsinki": (60.17, 24.94, "Europe/Helsinki"),
    "warsaw": (52.23, 21.01, "Europe/Warsaw"), "athens": (37.98, 23.73, "Europe/Athens"),
    "new york": (40.71, -74.01, "America/New_York"), "chicago": (41.88, -87.63, "America/Chicago"),
    "denver": (39.74, -104.99, "America/Denver"), "los angeles": (34.05, -118.24, "America/Los_Angeles"),
    "phoenix": (33.45, -112.07, "America/Phoenix"), "detroit": (42.33, -83.05, "America/Detroit"),
    "anchorage": (61.22, -149.90, "America/Anchorage"), "honolulu": (21.31, -157.86, "Pacific/Honolulu"),
    "toronto": (43.65, -79.38, "America/Toronto"), "vancouver": (49.28, -123.12, "America/Vancouver"),
    "edmonton": (53.55, -113.49, "America/Edmonton"), "winnipeg": (49.90, -97.14, "America/Winnipeg"),
    "halifax": (44.65, -63.57, "America/Halifax"), "sydney": (-33.87, 151.21, "Australia/Sydney"),
    "melbourne": (-37.81, 144.96, "Australia/Melbourne"), "brisbane": (-27.47, 153.03, "Australia/Brisbane"),
    "perth": (-31.95, 115.86, "Australia/Perth"), "adelaide": (-34.93, 138.60, "Australia/Adelaide"),
    "auckland": (-36.85, 174.76, "Pacific/Auckland"), "sao paulo": (-23.55, -46.63, "America/Sao_Paulo"),
    "mexico city": (19.43, -99.13, "America/Mexico_City"), "buenos aires": (-34.60, -58.38, "America/Argentina/Buenos_Aires"),
    "bogota": (4.71, -74.07, "America/Bogota"), "santiago": (-33.45, -70.67, "America/Santiago"),
    "lima": (-12.05, -77.04, "America/Lima"), "caracas": (10.48, -66.90, "America/Caracas"),
}

_d = math.radians
_r = math.degrees


def _sun(jd: float) -> tuple[float, float]:
    """Sun declination (degrees) and equation of time (hours) for a Julian day."""
    d = jd - 2451545.0
    g = _d((357.529 + 0.98560028 * d) % 360)
    q = (280.459 + 0.98564736 * d) % 360
    lam = _d((q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) % 360)
    e = _d(23.439 - 0.00000036 * d)
    ra = (_r(math.atan2(math.cos(e) * math.sin(lam), math.cos(lam))) / 15) % 24
    decl = _r(math.asin(math.sin(e) * math.sin(lam)))
    eqt = q / 15 - ra
    eqt = (eqt + 12) % 24 - 12
    return decl, eqt


def _hour_angle(angle: float, lat: float, decl: float) -> float | None:
    """Hours between noon and the moment the sun is `angle` degrees below the horizon."""
    x = (-math.sin(_d(angle)) - math.sin(_d(lat)) * math.sin(_d(decl))) / (math.cos(_d(lat)) * math.cos(_d(decl)))
    if abs(x) > 1:
        return None  # the sun never gets that low (high latitudes in summer)
    return _r(math.acos(x)) / 15


def times(day: dt.date, lat: float, lon: float, tz: str, method: int = 3, school: int = 0) -> dict[str, str]:
    zone = ZoneInfo(tz)
    noon_local = dt.datetime(day.year, day.month, day.day, 12, tzinfo=zone)
    offset = noon_local.utcoffset().total_seconds() / 3600
    jd = day.toordinal() + 1721424.5 - lon / 360  # Julian day at local midnight, nudged to the place
    decl, eqt = _sun(jd + 0.5)
    dhuhr = 12 + offset - lon / 15 - eqt
    fajr_a, isha_a = METHOD_ANGLES.get(method, METHOD_ANGLES[3])
    out: dict[str, float | None] = {}
    rise = _hour_angle(0.833, lat, decl)
    fajr = _hour_angle(fajr_a, lat, decl)
    out["Fajr"] = dhuhr - fajr if fajr is not None else None
    out["Sunrise"] = dhuhr - rise if rise is not None else None
    out["Dhuhr"] = dhuhr
    shadow = 2 if school == 1 else 1
    a = _r(math.atan(1 / (shadow + math.tan(_d(abs(lat - decl))))))
    asr = _hour_angle(-a, lat, decl)
    out["Asr"] = dhuhr + asr if asr is not None else None
    out["Maghrib"] = dhuhr + rise if rise is not None else None
    if isinstance(isha_a, str):
        out["Isha"] = out["Maghrib"] + int(isha_a[1:]) / 60 if out["Maghrib"] is not None else None
    else:
        isha = _hour_angle(isha_a, lat, decl)
        out["Isha"] = dhuhr + isha if isha is not None else None

    # High latitudes (the sun never gets low enough): the angle-based rule Aladhan uses by default.
    if out["Sunrise"] is not None and out["Maghrib"] is not None:
        night = 24 - (out["Maghrib"] - out["Sunrise"])
        if out["Fajr"] is None or out["Sunrise"] - out["Fajr"] > fajr_a / 60 * night:
            out["Fajr"] = out["Sunrise"] - fajr_a / 60 * night
        if not isinstance(isha_a, str) and (out["Isha"] is None or out["Isha"] - out["Maghrib"] > isha_a / 60 * night):
            out["Isha"] = out["Maghrib"] + isha_a / 60 * night

    def hm(h: float | None) -> str:
        if h is None:
            return "--:--"
        m = int(round((h % 24) * 60)) % 1440
        return f"{m // 60:02d}:{m % 60:02d}"

    return {k: hm(v) for k, v in out.items()}


def lookup(city: str) -> tuple[float, float, str] | None:
    return CITIES.get(city.strip().lower())
