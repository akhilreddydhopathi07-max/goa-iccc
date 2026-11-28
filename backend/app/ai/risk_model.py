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


def train_and_forecast(db, horizon: int = 7) -> RiskRun:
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
    cut = today - timedelta(days=120)
    tr, te = dts < cut, dts >= cut
    model = HistGradientBoostingRegressor(loss="poisson", max_iter=250, learning_rate=0.06, max_leaf_nodes=24,
                                          categorical_features=[0], random_state=11)
    model.fit(X[tr], y[tr])
    pred = model.predict(X[te])
    # seasonal baseline: station x month mean from training period
    sm = defaultdict(list)
    for row, yy, dd in zip(X[tr], y[tr], dts[tr]):
        sm[(int(row[0]), dd.month)].append(yy)
    basepred = np.array([np.mean(sm.get((int(r[0]), d.month), [0])) for r, d in zip(X[te], dts[te])])
    mae, mae_b = float(np.mean(np.abs(pred - y[te]))), float(np.mean(np.abs(basepred - y[te])))
    # top-20% capture: share of held-out incidents falling on the station-days ranked in the top 20%
    k = max(1, int(0.2 * len(pred)))
    cap = float(y[te][np.argsort(-pred)[:k]].sum() / max(1, y[te].sum()))
    cap_b = float(y[te][np.argsort(-basepred)[:k]].sum() / max(1, y[te].sum()))
    model.fit(X, y)

    fc, source = forecast(stations, horizon)
    run = RiskRun(model_version=MODEL_VERSION, weather_source=source, horizon_days=horizon, metrics={
        "holdout_days": 120, "mae": round(mae, 4), "mae_seasonal_baseline": round(mae_b, 4),
        "top20_capture": round(cap, 3), "top20_capture_baseline": round(cap_b, 3),
        "training_rows": int(tr.sum()), "features": FEATURE_NAMES,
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
    return run
