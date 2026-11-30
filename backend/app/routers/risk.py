"""M9 AI Fire Incident Prediction & Early Warning (RFP R01–R11, RA, ML, DI, DE)."""
from collections import defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..ai import risk_model
from ..db import get_db
from ..models import (EarlyWarning, Incident, Integration, IntegrationLog, NocAnalysis, NocApplication, NocFinding, RiskRun,
                      RiskScore, SocialSignal, Station, User)
from ..security import audit, current_user, notify, require_module
from ..util import ser

router = APIRouter(prefix="/api/risk", tags=["M9 prediction"])
M = require_module("M9")
LEVELS = ["very_low", "low", "moderate", "high", "very_high"]


def _run(db):
    r = db.query(RiskRun).order_by(RiskRun.id.desc()).first()
    if not r:
        raise HTTPException(404, "No risk run yet — run the model first")
    return r


@router.get("/latest")
def latest(db: Session = Depends(get_db), u: User = Depends(M)):
    r = _run(db)
    st = {s.id: s for s in db.query(Station).all()}
    scores = db.query(RiskScore).filter_by(run_id=r.id).order_by(RiskScore.day, RiskScore.station_id).all()
    by_station = defaultdict(list)
    for s in scores:
        by_station[s.station_id].append({**ser(s), "plain": risk_model.plain(s)})
    today = [s for s in scores if s.day == min(x.day for x in scores)]
    return {"run": ser(r), "days": sorted({s.day.isoformat() for s in scores}),
            "today": sorted([{**ser(s), "plain": risk_model.plain(s), "station": st[s.station_id].name, "lat": st[s.station_id].lat, "lon": st[s.station_id].lon}
                             for s in today], key=lambda x: -x["expected_incidents"]),
            "forecast": {st[sid].name: rows for sid, rows in by_station.items()}}


@router.post("/run")
def run(db: Session = Depends(get_db), u: User = Depends(M)):
    r = risk_model.train_and_forecast(db, user=u.username)
    i = db.query(Integration).filter_by(code="IMD").first()
    if i:
        i.last_sync, i.message = datetime.utcnow(), f"IMD access pending. Weather used: {r.weather_source}"
        db.add(IntegrationLog(integration_code="IMD", outcome="ok", records=16 * r.horizon_days, message=i.message))
    audit(db, u, "risk_run", "risk_model", r.id)
    db.commit()
    return ser(r)


@router.get("/seasonal")
def seasonal(db: Session = Depends(get_db), u: User = Depends(M)):
    since = datetime.utcnow() - timedelta(days=3 * 365)
    rows = db.query(func.extract("month", Incident.received_at), Incident.incident_type, func.count()).filter(
        Incident.received_at >= since).group_by(func.extract("month", Incident.received_at), Incident.incident_type).all()
    months = defaultdict(lambda: defaultdict(int))
    for m, t, n in rows:
        grp = "Grass / forest" if t in ("Grass / bush fire", "Forest fire") else "Structure fires" if "fire" in t.lower() else "Gas / LPG" if "gas" in t.lower() else "Rescue & other"
        months[int(m)][grp] += round(n / 3)
    hours = db.query(func.extract("hour", Incident.received_at), func.count()).filter(Incident.received_at >= since).group_by(
        func.extract("hour", Incident.received_at)).all()
    return {"monthly_avg": [{"month": m, **months[m]} for m in range(1, 13)],
            "hourly": [{"hour": int(h), "count": n} for h, n in sorted(hours)]}


@router.get("/buildings")
def buildings(db: Session = Depends(get_db), u: User = Depends(M)):
    """Building-specific risk (R10) from occupancy hazard, height, NOC findings and area risk."""
    r = db.query(RiskRun).order_by(RiskRun.id.desc()).first()
    area = {}
    if r:
        for s in db.query(RiskScore).filter_by(run_id=r.id).all():
            area[s.station_id] = max(area.get(s.station_id, 0), s.score)
    hazard = {"J": 30, "G": 22, "H": 18, "D": 18, "C": 20, "F": 16, "A": 10, "B": 12, "E": 8}
    out = []
    for a in db.query(NocApplication).all():
        an = db.query(NocAnalysis).filter_by(application_id=a.id, status="done").order_by(NocAnalysis.id.desc()).first()
        fails = db.query(NocFinding).filter_by(analysis_id=an.id, result="fail").all() if an else []
        hi = sum(f.severity == "high" for f in fails)
        score = hazard.get(a.occupancy_class[0], 10) + min(25, (a.height_m or 0) * 0.6) + hi * 9 + (len(fails) - hi) * 3 + 0.2 * area.get(a.station_id, 30)
        factors = [f"Occupancy {a.occupancy_class}", f"Height {a.height_m or 0:g} m"]
        # connection M8 -> M9: officer-approved plan review lowers, open 'needs information' raises building risk
        if a.status == "cleared_for_inspection":
            score -= 6
            factors.append("Plans cleared by the designated officer")
        elif an and (an.summary or {}).get("result_code") == "needs_information":
            score += 5
            factors.append("NOC: information still missing")
        if hi:
            factors.append(f"{hi} high-severity NOC deficiencies")
        if not an:
            factors.append("Plans not yet analysed")
        out.append({"application_id": a.id, "building": a.building_name, "address": a.address, "occupancy": a.occupancy_class,
                    "score": round(min(100, score), 1), "level": "high" if score >= 60 else "moderate" if score >= 40 else "low",
                    "factors": factors})
    return sorted(out, key=lambda x: -x["score"])


@router.get("/data-sources")
def data_sources(db: Session = Depends(get_db), u: User = Depends(M)):
    """Each RFP 2.1.4 data source, what the model uses from it and its status in this demo (SME risk-data item)."""
    r = db.query(RiskRun).order_by(RiskRun.id.desc()).first()
    n_inc = db.query(Incident).count()
    rows = [
        ("Historical incident records", "2.1.4 R01, DI", "Fire Department incident registers and this system's incident log",
         "Daily fire counts per station, fire type, time of day, season, recent-fire history (7/30 days)",
         f"Synthetic sample — {n_inc:,} incidents over 3 years", "Used in model", "Migration of real registers (M2) + live incidents (M5)"),
        ("Weather (temperature, humidity, rain, wind)", "2.1.4 R05", "IMD / State Meteorological Centre",
         "Max temperature, humidity, rainfall, wind speed, dry-day streak", f"Interim: {r.weather_source if r else 'Open-Meteo'}", "Used in model",
         "IMD API access to be arranged by DFES"),
        ("Building inspection & NOC data", "2.1.4 R10", "M8 AI Fire NOC and Fire Prevention inspection files",
         "Occupancy class, height, open NOC deficiencies, officer clearance", "Sample NOC applications", "Used in building risk", "Live from M8 once in use"),
        ("Maintenance & equipment readiness", "2.1.4 / 2.1.1", "M4 Fleet & Assets", "Appliances available and kit readiness per station (response capacity)",
         "Synthetic fleet", "Shown beside risk (readiness)", "Live from M4"),
        ("Urban data (land use, density, roads)", "2.1.4 R03", "TCP / municipal planning GIS", "Built-up density, road access, industrial estates",
         "Station base rates and industrial / forest flags (proxy)", "Proxy only", "GIS layers to be requested from TCP / municipalities"),
        ("Economic / activity data", "2.1.4 R03", "Tourism, industries and commerce departments", "Tourist season, festival days, industrial activity",
         "Festival calendar (Diwali, Christmas, Shigmo, Carnival) as a feature", "Partly used", "Seasonal tourism and industry data to be requested"),
        ("Public & emergency signals", "2.1.4 R06", "Approved public/social feeds and emergency agencies", "Early public reports of smoke/fire by area",
         "Simulated social signals with officer triage", "Shown, not in model", "Approved sources and permissions needed"),
    ]
    keys = ["source", "rfp", "owner", "used_for", "demo_status", "in_model", "next_step"]
    methods = {
        "model": "Poisson gradient-boosted regression (scikit-learn HistGradientBoostingRegressor) of daily fire count per station; 7-day horizon.",
        "features": "Station base rate, month/season, day of week, festival day, weather (max temp, humidity, rain, wind), dry-day streak, recent fires (7/30 d).",
        "benchmark": "Compared every run with a seasonal baseline (same station, same month average).",
        "metrics_now": (r.metrics if r else None),
        "validation_plan": [
            "Rolling-origin back-test: train on months 1..n, test on month n+1, repeated over the last 12 months.",
            "Report Poisson deviance, mean absolute error, and 'top-20% stations capture' versus the seasonal baseline.",
            "Calibration check: predicted vs observed fires by risk band; bands are adjusted if they drift.",
            "Officer review: Station Fire Officers mark each high-risk day as useful / not useful; results shown in the AI register.",
            "Re-train monthly and after any change in data sources; a model is promoted only if it beats the baseline on the hold-out month.",
            "Drift watch: alert if input weather or incident patterns move outside the training range.",
        ],
        "limits": "Demo uses synthetic incidents and interim weather. Real accuracy is measured only after real registers and IMD data are loaded.",
    }
    return {"sources": [dict(zip(keys, x)) for x in rows], "methods": methods}


# ---------- early warnings (R08)
class WarningIn(BaseModel):
    station_id: int | None = None
    area: str
    level: str
    message: str
    valid_from: date
    valid_to: date
    channels: list[str] = ["in_app", "sms"]


@router.get("/warnings")
def warnings(db: Session = Depends(get_db), u: User = Depends(current_user)):
    return [ser(w) for w in db.query(EarlyWarning).order_by(EarlyWarning.id.desc()).limit(50)]


@router.post("/warnings/draft-from-model")
def draft(db: Session = Depends(get_db), u: User = Depends(M)):
    r = _run(db)
    st = {s.id: s for s in db.query(Station).all()}
    made = []
    for s in db.query(RiskScore).filter(RiskScore.run_id == r.id, RiskScore.level.in_(("high", "very_high"))).order_by(RiskScore.day):
        if db.query(EarlyWarning).filter_by(station_id=s.station_id, valid_from=s.day, source_run_id=r.id).first():
            continue
        msg = (f"Elevated fire risk ({s.level.replace('_', ' ')}) in {st[s.station_id].name} jurisdiction on {s.day:%d %b}. "
               f"Drivers: {', '.join(s.factors or [])}. Advise: avoid burning dry vegetation/waste; keep access routes clear; "
               f"report fires on 101 / 112.")
        w = EarlyWarning(station_id=s.station_id, area=f"{st[s.station_id].name} jurisdiction", level=s.level, message=msg,
                         valid_from=s.day, valid_to=s.day, channels=["in_app", "sms"], source_run_id=r.id)
        db.add(w)
        made.append(w)
    audit(db, u, "draft_warnings", "early_warning", None, n=len(made))
    db.commit()
    return {"drafted": len(made)}


@router.post("/warnings")
def create_warning(body: WarningIn, db: Session = Depends(get_db), u: User = Depends(M)):
    w = EarlyWarning(**body.model_dump())
    db.add(w)
    audit(db, u, "create", "early_warning", None, area=body.area)
    db.commit()
    return ser(w)


class Act(BaseModel):
    action: str  # approve|send|cancel


@router.post("/warnings/{wid}")
def act(wid: int, body: Act, db: Session = Depends(get_db), u: User = Depends(M)):
    w = db.get(EarlyWarning, wid)
    if not w:
        raise HTTPException(404)
    if body.action == "approve":
        if u.role not in ("director", "zonal_officer", "admin"):
            raise HTTPException(403, "Only Director or zonal officers approve public warnings")
        w.status, w.approved_by = "approved", u.username
    elif body.action == "send":
        if w.status != "approved":
            raise HTTPException(409, "A warning must be approved by an authorised officer before it is sent")
        w.status, w.sent_at = "sent", datetime.utcnow()
        notify(db, f"Fire risk warning — {w.area}", w.message, "warning", "M9", station_id=w.station_id, channels=w.channels)
        db.add(IntegrationLog(integration_code="SMS", outcome="ok", records=1, message=f"Warning #{w.id} queued to {', '.join(w.channels or [])} (simulated gateway)"))
    elif body.action == "cancel":
        w.status = "cancelled"
    audit(db, u, f"warning_{body.action}", "early_warning", wid)
    db.commit()
    return ser(w)


# ---------- social signals (DE4)
@router.get("/signals")
def signals(db: Session = Depends(get_db), u: User = Depends(M)):
    st = {s.id: s.name for s in db.query(Station).all()}
    return [{**ser(s), "station": st.get(s.station_id)} for s in db.query(SocialSignal).order_by(SocialSignal.id.desc()).limit(50)]


class Verify(BaseModel):
    verification: str


@router.post("/signals/{sid}")
def verify_signal(sid: int, body: Verify, db: Session = Depends(get_db), u: User = Depends(M)):
    s = db.get(SocialSignal, sid)
    if not s:
        raise HTTPException(404)
    s.verification = body.verification
    audit(db, u, "signal_verify", "social_signal", sid, v=body.verification)
    db.commit()
    return ser(s)
