"""M9 AI fire incident prediction (RFP 2.1.4).

Daily expected fire incidents per station jurisdiction from: historical incidents (DI1), weather (R03/DE1),
seasonality (R09/RA2), festivals/time patterns (RA5), recent activity, and inspection/NOC findings (DI2).
Poisson gradient boosting, validated on a later held-out period against a seasonal baseline (RA7).
"""
import math
from collections import defaultdict
from datetime import date, timedelta

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from ..models import Incident, RiskRun, RiskScore, Station
from .weather import climatology, forecast

MODEL_VERSION = "risk-hgb-poisson-1.0"
FIRE_TYPES = {"Building fire", "Residential fire", "Commercial fire", "Industrial fire", "Vehicle fire",
              "Grass / bush fire", "Forest fire", "LPG / gas leak", "Electrical fire"}


def festival(d: date) -> float:
    md = (d.month, d.day)
    if md in ((12, 24), (12, 25), (12, 31), (1, 1)):
        return 1.0
    if d.month == 11 and d.day <= 14 or d.month == 10 and d.day >= 20:  # Diwali / Narkasur window (approx.)
        return 0.8
    if d.month == 3 and 1 <= d.day <= 20:  # Shigmo (approx.)
        return 0.5
    if d.month == 2 and 10 <= d.day <= 20:  # Carnival (approx.)
        return 0.5
    return 0.0


def _rain_series(st: Station, start: date, end: date):
    s, d = {}, start
    while d <= end:
        s[d] = climatology(d, st.lat, st.lon)
        d += timedelta(days=1)
    return s


def _dry(series, d, wx_rain=None):
    n, k = 0, d - timedelta(days=1)
    while k in series and n < 90:
        if series[k]["rain_mm"] > 2.5:
            break
        n += 1
        k -= timedelta(days=1)
    return n


def _row(st_idx, base, d, wx, dry, recent7):
    doy = d.timetuple().tm_yday
    return [st_idx, base, math.sin(2 * math.pi * doy / 365), math.cos(2 * math.pi * doy / 365), d.weekday(),
            wx["temp_max_c"], wx["humidity_pct"], wx["wind_kmh"], wx["rain_mm"], min(dry, 90), festival(d), recent7]


FEATURE_NAMES = ["station", "station_base_rate", "season_sin", "season_cos", "weekday", "temp_max_c", "humidity_pct",
                 "wind_kmh", "rain_mm", "dry_spell_days", "festival", "incidents_last_7d"]


RISK_STAGES = [
    ("history", "Fire history loaded", "Three years of fire incidents for every station area are counted day by day."),
    ("weather", "Weather history matched", "Each day is matched with temperature, humidity, wind, rain and the number of dry days."),
    ("train", "Model learns the patterns", "The model learns how weather, season, festivals and recent fires change the number of fires."),
    ("validate", "Tested on the last 120 days", "Predictions for days the model did not learn from are compared with what actually happened."),
    ("forecast", "Next 7 days forecast", "The latest weather forecast is fed in to predict each station area's fire risk for the coming week."),
    ("explain", "Reasons written for each area", "Each area gets its risk level and the main reasons. Officers decide whether to warn the public."),
]


def plain(score) -> str:
    lv = score.level.replace("_", " ")
    why = ", ".join(f.lower() for f in (score.factors or [])) or "normal seasonal conditions"
    return (f"{lv.capitalize()} fire risk: about {score.expected_incidents:.1f} fire call(s) expected "
            f"({round(score.probability * 100)}% chance of at least one), mainly because of {why}.")


def train_and_forecast(db, horizon: int = 7, user: str | None = None) -> RiskRun:
    from .tracker import Tracker
    tr = Tracker(db, "M9", "risk_forecast", "Fire risk — retrain and 7-day forecast", RISK_STAGES, user=user or "system", model=MODEL_VERSION)
    tr.start("history")
    stations = db.query(Station).filter(Station.is_hq.is_(False)).order_by(Station.id).all()
    today = date.today()
    start = today - timedelta(days=3 * 365)
    counts = defaultdict(int)
    types = defaultdict(lambda: defaultdict(int))
    for inc in db.query(Incident).filter(Incident.received_at >= start).all():
        if inc.incident_type in FIRE_TYPES:
            counts[(inc.station_id, inc.received_at.date())] += 1
            types[(inc.station_id, inc.received_at.month)][inc.incident_type] += 1
    days = (today - start).days
    tr.done("history", {"Station areas": len(stations), "Fire incidents counted": sum(counts.values()), "Period": f"{start} to {today}"})
    tr.start("weather")
    base = {s.id: sum(v for (sid, _), v in counts.items() if sid == s.id) / days for s in stations}
    X, y, dts = [], [], []
    series = {}
    for i, s in enumerate(stations):
        series[s.id] = _rain_series(s, start - timedelta(days=95), today + timedelta(days=horizon))
        d = start + timedelta(days=14)
        while d < today:
            recent = sum(counts.get((s.id, d - timedelta(days=k)), 0) for k in range(1, 8))
            X.append(_row(i, base[s.id], d, series[s.id][d], _dry(series[s.id], d), recent))
            y.append(counts.get((s.id, d), 0))
            dts.append(d)
            d += timedelta(days=1)
    X, y, dts = np.array(X, dtype=float), np.array(y, dtype=float), np.array(dts)
    tr.done("weather", {"Station-days prepared": int(len(y)), "Weather history": "Goa climatology model (until IMD history is provided)"})
    tr.start("train")
    cut = today - timedelta(days=120)
    trm, te = dts < cut, dts >= cut
    model = HistGradientBoostingRegressor(loss="poisson", max_iter=250, learning_rate=0.06, max_leaf_nodes=24,
                                          categorical_features=[0], random_state=11)
    model.fit(X[trm], y[trm])
    tr.done("train", {"Method": "Poisson gradient boosting", "Signals": ", ".join(FEATURE_NAMES), "Learning rows": int(trm.sum())})
    tr.start("validate")
    pred = model.predict(X[te])
    # seasonal baseline: station x month mean from training period
    sm = defaultdict(list)
    for row, yy, dd in zip(X[trm], y[trm], dts[trm]):
        sm[(int(row[0]), dd.month)].append(yy)
    basepred = np.array([np.mean(sm.get((int(r[0]), d.month), [0])) for r, d in zip(X[te], dts[te])])
    mae, mae_b = float(np.mean(np.abs(pred - y[te]))), float(np.mean(np.abs(basepred - y[te])))
    # top-20% capture: share of held-out incidents falling on the station-days ranked in the top 20%
    k = max(1, int(0.2 * len(pred)))
    cap = float(y[te][np.argsort(-pred)[:k]].sum() / max(1, y[te].sum()))
    cap_b = float(y[te][np.argsort(-basepred)[:k]].sum() / max(1, y[te].sum()))
    tr.done("validate", {"Busiest 20% of days caught": f"{round(cap * 100)}% of fires (simple seasonal average: {round(cap_b * 100)}%)",
                         "Average error per station-day": f"{mae:.3f} fires (seasonal average: {mae_b:.3f})"})
    model.fit(X, y)
    tr.start("forecast")
    fc, source = forecast(stations, horizon)
    run = RiskRun(model_version=MODEL_VERSION, weather_source=source, horizon_days=horizon, metrics={
        "holdout_days": 120, "mae": round(mae, 4), "mae_seasonal_baseline": round(mae_b, 4),
        "top20_capture": round(cap, 3), "top20_capture_baseline": round(cap_b, 3),
        "training_rows": int(trm.sum()), "features": FEATURE_NAMES,
        "method": "Poisson gradient boosting per station-day; held-out last 120 days vs station-month seasonal baseline."})
    db.add(run)
    db.flush()
    allp = []
    rows = []
    for i, s in enumerate(stations):
        hist = sum(counts.get((s.id, today - timedelta(days=k)), 0) for k in range(1, 8))
        for wx in fc[s.id]:
            d = date.fromisoformat(wx["day"])
            ser = series[s.id]
            dry = _dry(ser, d) if (wx.get("rain_mm") or 0) <= 2.5 else 0
            lam = float(model.predict(np.array([_row(i, base[s.id], d, wx, dry, hist)], dtype=float))[0])
            allp.append(lam)
            rows.append((s, d, wx, dry, lam, hist))
    tr.done("forecast", {"Weather source": source, "Days ahead": horizon, "Area-days forecast": len(rows)})
    tr.start("explain")
    q = np.quantile(allp, [0.5, 0.75, 0.9, 0.97]) if allp else [0, 0, 0, 0]
    for s, d, wx, dry, lam, hist in rows:
        prob = 1 - math.exp(-lam)
        level = "very_high" if lam >= q[3] else "high" if lam >= q[2] else "moderate" if lam >= q[1] else "low" if lam >= q[0] else "very_low"
        factors = []
        if dry >= 20:
            factors.append(f"{dry} dry days")
        if (wx.get("temp_max_c") or 0) >= 34:
            factors.append(f"High temperature {wx['temp_max_c']}°C")
        if (wx.get("humidity_pct") or 100) <= 55:
            factors.append(f"Low humidity {wx['humidity_pct']:.0f}%")
        if (wx.get("wind_kmh") or 0) >= 22:
            factors.append(f"Strong wind {wx['wind_kmh']} km/h")
        if festival(d):
            factors.append("Festival / celebration period")
        if base[s.id] > np.mean(list(base.values())) * 1.3:
            factors.append("Historically busy jurisdiction")
        if hist >= 3:
            factors.append(f"{hist} fires in last 7 days")
        tm = types[(s.id, d.month)]
        lt = max(tm.items(), key=lambda kv: kv[1])[0] if tm else None
        db.add(RiskScore(run_id=run.id, station_id=s.id, day=d, expected_incidents=round(lam, 3),
                         probability=round(prob, 3), score=round(min(100, 100 * lam / max(q[3], 1e-6) * 0.9), 1),
                         level=level, weather=wx, factors=factors or ["Seasonal baseline"], likely_type=lt))
    db.commit()
    hi = db.query(RiskScore).filter(RiskScore.run_id == run.id, RiskScore.level.in_(("high", "very_high"))).count()
    tr.done("explain", {"High / very high area-days": hi, "Next step": "Officers review and may draft a warning (needs Director / zonal approval)"})
    tr.finish("done", summary=f"7-day forecast for {len(stations)} areas; {hi} high-risk area-days", model=MODEL_VERSION)
    run.metrics = {**run.metrics, "ai_run_id": tr.id}
    db.commit()
    return run
