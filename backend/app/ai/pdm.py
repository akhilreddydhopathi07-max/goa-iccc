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


PDM_STAGES = [
    ("load", "Maintenance history loaded", "Every service, breakdown and repair record for each appliance is collected."),
    ("features", "History summarised per month", "For each appliance and month: age, usage, days since service, recent breakdowns and cost."),
    ("train", "Model learns from the past", "The model learns which patterns came before a breakdown in the following 30 days."),
    ("validate", "Tested on recent months", "The model is tested on the last 7 months it did not learn from, to check it is useful."),
    ("score", "Every appliance scored", "Each appliance gets a 30-day breakdown risk and the reasons behind it. The workshop officer decides what to do."),
]


def plain(p, asset) -> str:
    lvl = {"high": "High", "medium": "Medium", "low": "Low"}[p.level]
    reasons = []
    for f in (p.factors or [])[:3]:
        u = f" {f['unit']}" if f.get("unit") else ""
        reasons.append(f"{f['factor'].lower()} ({f['value']:,}{u} against a fleet typical {f['fleet_median']:,}{u})")
    why = "; ".join(reasons) if reasons else "nothing unusual in its history"
    act = {"high": "Inspect this week.", "medium": "Include in the next scheduled service.", "low": "No action needed now."}[p.level]
    return f"{lvl} chance ({round(p.risk_30d * 100)}%) of a breakdown in the next 30 days because of {why}. {act}"


def train_and_predict(db, user: str | None = None) -> dict:
    from .tracker import Tracker
    tr = Tracker(db, "M4", "pdm_training", "Predictive maintenance — retrain and score fleet", PDM_STAGES, user=user or "system", model=MODEL_VERSION)
    tr.start("load")
    assets = db.query(Asset).filter(Asset.kind == "vehicle").all()
    recs_by = {}
    for r in db.query(MaintenanceRecord).all():
        recs_by.setdefault(r.asset_id, []).append(r)
    today = date.today()
    tr.done("load", {"Appliances": len(assets), "Maintenance records": sum(len(v) for v in recs_by.values())})
    tr.start("features")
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
    tr.done("features", {"Monthly snapshots": int(len(y)), "Signals per snapshot": ", ".join(FEATURES)})
    tr.start("train")
    cut = today - timedelta(days=210)
    trm, te = tt < cut, tt >= cut
    model = GradientBoostingClassifier(n_estimators=160, max_depth=3, learning_rate=0.06, random_state=7)
    model.fit(X[trm], y[trm])
    tr.done("train", {"Method": "Gradient boosting (160 small decision trees)", "Learning rows": int(trm.sum())})
    tr.start("validate")
    auc = float(roc_auc_score(y[te], model.predict_proba(X[te])[:, 1])) if len(set(y[te])) > 1 else None
    base_rate = float(y.mean())
    tr.done("validate", {"Test months": 7, "Ranking quality (AUC, 0.5 = guessing, 1 = perfect)": round(auc, 3) if auc else "n/a",
                         "Typical 30-day breakdown rate": f"{round(base_rate * 100, 1)}%"})
    tr.start("score")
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
    lv = [p.level for p in db.query(AssetPrediction).all()]
    tr.done("score", {"High": lv.count("high"), "Medium": lv.count("medium"), "Low": lv.count("low")})
    tr.finish("done", summary=f"{len(assets)} appliances scored; hold-out AUC {round(auc, 3) if auc else 'n/a'}")
    return {"model_version": MODEL_VERSION, "ai_run_id": tr.id, "training_rows": int(len(y)), "holdout_auc": round(auc, 3) if auc else None,
            "base_breakdown_rate_30d": round(base_rate, 3), "assets_scored": len(assets),
            "method": "Gradient boosting on monthly snapshots of maintenance history; time-based holdout (last 7 months)."}
