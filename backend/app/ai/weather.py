"""Weather feed for M9 (RFP R03/R05).

The RFP requires IMD / State Meteorological Centre API integration. Until GFS obtains IMD access, the
interim provider is Open-Meteo (no key). If the live call fails, a Goa climatology model is used and the
data is clearly flagged as climatology, never shown as live.
"""
import math
import random
from datetime import date, timedelta

import httpx


def climatology(d: date, lat: float = 15.4, lon: float = 73.9, seed_extra: int = 0) -> dict:
    """Deterministic Goa-like daily weather (used for synthetic history and as fallback)."""
    rnd = random.Random(d.toordinal() * 1000 + int(lat * 100) + int(lon * 10) + seed_extra)
    doy = d.timetuple().tm_yday
    m = d.month
    monsoon = m in (6, 7, 8, 9)
    temp = 31.0 + 2.2 * math.sin(2 * math.pi * (doy - 60) / 365) - (2.5 if monsoon else 0) + rnd.gauss(0, 0.9)
    if m in (6, 7, 8):
        rain = max(0, rnd.gauss(28, 18))
    elif m in (9, 10):
        rain = max(0, rnd.gauss(9, 10)) if rnd.random() < 0.6 else 0
    elif m in (5,):
        rain = max(0, rnd.gauss(4, 6)) if rnd.random() < 0.25 else 0
    else:
        rain = max(0, rnd.gauss(2, 3)) if rnd.random() < 0.05 else 0
    hum = (88 if monsoon else 72 if m in (4, 5, 10) else 60) + rnd.gauss(0, 5)
    wind = (22 if monsoon else 14) + rnd.gauss(0, 4)
    inland = max(0.0, (lon - 73.85) * 8)  # hinterland (Valpoi, Canacona hills) hotter, drier
    return {"temp_max_c": round(temp + inland, 1), "humidity_pct": round(min(99, max(30, hum - inland * 3)), 0),
            "wind_kmh": round(max(2, wind), 1), "rain_mm": round(rain, 1)}


def dry_spell(d: date, lat: float, lon: float, cap: int = 60) -> int:
    n = 0
    for i in range(1, cap + 1):
        if climatology(d - timedelta(days=i), lat, lon)["rain_mm"] > 2.5:
            break
        n += 1
    return n


def forecast(stations: list, days: int = 7) -> tuple[dict, str]:
    """Return ({station_id: [ {day, temp_max_c, humidity_pct, wind_kmh, rain_mm} ]}, source_label)."""
    try:
        lats = ",".join(f"{s.lat:.4f}" for s in stations)
        lons = ",".join(f"{s.lon:.4f}" for s in stations)
        r = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=12, params={
            "latitude": lats, "longitude": lons, "forecast_days": days, "timezone": "Asia/Kolkata",
            "daily": "temperature_2m_max,relative_humidity_2m_mean,wind_speed_10m_max,precipitation_sum"})
        r.raise_for_status()
        payload = r.json()
        payload = payload if isinstance(payload, list) else [payload]
        out = {}
        for s, p in zip(stations, payload):
            dd = p["daily"]
            out[s.id] = [{"day": dd["time"][i], "temp_max_c": dd["temperature_2m_max"][i],
                          "humidity_pct": dd["relative_humidity_2m_mean"][i], "wind_kmh": dd["wind_speed_10m_max"][i],
                          "rain_mm": dd["precipitation_sum"][i]} for i in range(len(dd["time"]))]
        return out, "Open-Meteo live forecast (interim until IMD API access)"
    except Exception:  # noqa: BLE001
        today = date.today()
        return ({s.id: [{"day": (today + timedelta(days=i)).isoformat(), **climatology(today + timedelta(days=i), s.lat, s.lon)}
                         for i in range(days)] for s in stations},
                "Goa climatology fallback (live weather feed unavailable)")
