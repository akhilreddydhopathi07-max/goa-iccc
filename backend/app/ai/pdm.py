"""M4 AI predictive maintenance (RFP E05): learns breakdown risk from maintenance history."""
from collections import Counter
from datetime import date, timedelta

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import roc_auc_score

from ..models import Asset, AssetPrediction, MaintenanceRecord

MODEL_VERSION = "pdm-gbc-1.0"
FEATURES = ["age_years", "km_per_year", "days_since_service", "breakdowns_12m", "repairs_12m", "breakdowns_lifetime",
            "cost_12m_lakh", "is_heavy"]
UNITS = {"age_years": "years", "km_per_year": "km/yr", "days_since_service": "days", "breakdowns_12m": "", "repairs_12m": "",
         "breakdowns_lifetime": "", "cost_12m_lakh": "lakh ₹", "is_heavy": ""}
HEAVY = {"Water Tender", "Fire Tender", "Turntable Ladder", "Hydraulic Platform", "Foam Tender", "Water Bowser"}


def _features(asset: Asset, recs: list[MaintenanceRecord], t: date) -> list[float]:
    past = [r for r in recs if r.day <= t]
    last12 = [r for r in past if r.day > t - timedelta(days=365)]
    services = [r.day for r in past if r.kind == "preventive"]
    last_service = max(services) if services else date(asset.year or 2015, 6, 1)
    age = max(0.1, (t - date(asset.year or 2015, 6, 1)).days / 365)
    km_per_year = (asset.odometer_km or 0) / max(1.0, (date.today() - date(asset.year or 2015, 6, 1)).days / 365)
    return [age, km_per_year, (t - last_service).days, sum(r.kind == "breakdown" for r in last12),
            sum(r.kind == "repair" for r in last12), sum(r.kind == "breakdown" for r in past),
            sum(r.cost for r in last12) / 1e5, 1.0 if asset.category in HEAVY else 0.0]


def train_and_predict(db) -> dict:
    assets = db.query(Asset).filter(Asset.kind == "vehicle").all()
    recs_by = {}
    for r in db.query(MaintenanceRecord).all():
        recs_by.setdefault(r.asset_id, []).append(r)
    today = date.today()
    X, y, tt = [], [], []
    for a in assets:
        recs = recs_by.get(a.id, [])
        t = today - timedelta(days=3 * 365)
        while t < today - timedelta(days=30):
            if t.year >= (a.year or 2015):
                X.append(_features(a, recs, t))
                y.append(int(any(r.kind == "breakdown" and t < r.day <= t + timedelta(days=30) for r in recs)))
                tt.append(t)
            t += timedelta(days=30)
    X, y, tt = np.array(X), np.array(y), np.array(tt)
    cut = today - timedelta(days=210)
    tr, te = tt < cut, tt >= cut
    model = GradientBoostingClassifier(n_estimators=160, max_depth=3, learning_rate=0.06, random_state=7)
    model.fit(X[tr], y[tr])
    auc = float(roc_auc_score(y[te], model.predict_proba(X[te])[:, 1])) if len(set(y[te])) > 1 else None
    base_rate = float(y.mean())
    model.fit(X, y)
    med = np.median(X, axis=0)
    imp = model.feature_importances_
    db.query(AssetPrediction).delete()
    labels = {"age_years": "Vehicle age", "km_per_year": "High annual usage", "days_since_service": "Overdue service",
              "breakdowns_12m": "Breakdowns in last 12 months", "repairs_12m": "Repairs in last 12 months",
              "breakdowns_lifetime": "Breakdown history", "cost_12m_lakh": "Rising maintenance cost", "is_heavy": "Heavy appliance"}
    for a in assets:
        recs = recs_by.get(a.id, [])
        f = _features(a, recs, today)
        p = float(model.predict_proba([f])[0, 1])
        factors = []
        for i, name in sorted(enumerate(FEATURES), key=lambda x: -imp[x[0]]):
            if f[i] > med[i] and name != "is_heavy":
                unit = UNITS[name]
                nd = 0 if unit in ("km/yr", "days") else 1
                factors.append({"factor": labels[name], "value": round(f[i], nd), "fleet_median": round(float(med[i]), nd), "unit": unit})
        sys_counts = Counter(r.system for r in recs if r.kind in ("breakdown", "repair") and r.day > today - timedelta(days=730))
        level = "high" if p >= 0.35 else "medium" if p >= 0.18 else "low"
        db.add(AssetPrediction(asset_id=a.id, risk_30d=round(p, 3), level=level,
                               likely_system=sys_counts.most_common(1)[0][0] if sys_counts else None,
                               factors=factors[:3], model_version=MODEL_VERSION))
    db.commit()
    return {"model_version": MODEL_VERSION, "training_rows": int(len(y)), "holdout_auc": round(auc, 3) if auc else None,
            "base_breakdown_rate_30d": round(base_rate, 3), "assets_scored": len(assets),
            "method": "Gradient boosting on monthly snapshots of maintenance history; time-based holdout (last 7 months)."}
