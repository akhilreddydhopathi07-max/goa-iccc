"""M7 Command Dashboard & Performance Analytics (RFP A04, A08, K01–K04, S06, S07)."""
from collections import defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Asset, EarlyWarning, Employee, Incident, NocApplication, RiskScore, RiskRun, Station, User, Zone
from ..security import current_user

router = APIRouter(prefix="/api/dashboard", tags=["M7 dashboard"])
ACTIVE = ("received", "dispatched", "en_route", "on_scene", "under_control")


@router.get("/overview")
def overview(db: Session = Depends(get_db), u: User = Depends(current_user)):
    st = db.query(Station).order_by(Station.id).all()
    zones = {z.id: z.code for z in db.query(Zone).all()}
    active = db.query(Incident).filter(Incident.status.in_(ACTIVE)).order_by(Incident.received_at.desc()).all()
    veh = db.query(Asset.station_id, Asset.status, func.count()).filter(Asset.kind == "vehicle").group_by(Asset.station_id, Asset.status).all()
    crew = db.query(Employee.station_id, func.count()).filter(Employee.duty_status == "on_duty").group_by(Employee.station_id).all()
    vmap = defaultdict(lambda: {"available": 0, "in_use": 0, "maintenance": 0})
    for sid, s, n in veh:
        vmap[sid][s] = n
    cmap = dict(crew)
    ist_today = (datetime.utcnow() + timedelta(hours=5, minutes=30)).date()
    today0 = datetime.combine(ist_today, datetime.min.time()) - timedelta(hours=5, minutes=30)  # IST midnight in UTC
    run = db.query(RiskRun).order_by(RiskRun.id.desc()).first()
    risk = {}
    if run:
        for r in db.query(RiskScore).filter_by(run_id=run.id, day=date.today()).all():
            risk[r.station_id] = r.level
    from .assets import readiness_map
    rd = readiness_map(db)
    kit_short = defaultdict(list)
    for a in db.query(Asset).filter(Asset.kind == "vehicle", Asset.status == "available"):
        if not rd[a.id]["ready"]:
            kit_short[a.station_id].append(a.code)
    stations = []
    for s in st:
        act = [i for i in active if i.station_id == s.id]
        v = vmap[s.id]
        readiness = "red" if v["available"] == 0 and not s.is_hq else "amber" if v["available"] <= 1 or cmap.get(s.id, 0) < 5 or kit_short.get(s.id) else "green"
        stations.append({"id": s.id, "name": s.name, "code": s.code, "zone": zones[s.zone_id], "lat": s.lat, "lon": s.lon,
                         "is_hq": s.is_hq, "vehicles": v, "crew_on_duty": cmap.get(s.id, 0), "active_incidents": len(act),
                         "readiness": readiness, "risk_today": risk.get(s.id), "kit_short": kit_short.get(s.id, [])})
    totals = {k: sum(x["vehicles"][k] for x in stations) for k in ("available", "in_use", "maintenance")}
    return {
        "as_of": datetime.utcnow().isoformat(),
        "active_incidents": [{"id": i.id, "number": i.number, "type": i.incident_type, "severity": i.severity, "level": i.level,
                              "status": i.status, "location": i.location, "station": i.station.name, "lat": i.lat, "lon": i.lon,
                              "received_at": i.received_at.isoformat()} for i in active],
        "by_level": {lvl: sum(1 for i in active if i.level == lvl) for lvl in (1, 2, 3, 4)},
        "today": {"calls": db.query(Incident).filter(Incident.received_at >= today0).count(),
                  "closed": db.query(Incident).filter(Incident.closed_at >= today0).count()},
        "vehicles": totals, "crew_on_duty": sum(cmap.values()),
        "noc_pending": db.query(NocApplication).filter(NocApplication.status.in_(("received", "pre_screened", "under_review"))).count(),
        "warnings_active": db.query(EarlyWarning).filter(EarlyWarning.status.in_(("approved", "sent")), EarlyWarning.valid_to >= date.today()).count(),
        "stations": stations,
    }


def _mins(a, b):
    return (b - a).total_seconds() / 60 if a and b else None


@router.get("/kpis")
def kpis(days: int = 365, station_id: int | None = None, zone: str | None = None, db: Session = Depends(get_db),
         u: User = Depends(current_user)):
    since = datetime.utcnow() - timedelta(days=days)
    q = db.query(Incident).filter(Incident.received_at >= since)
    st = {s.id: s for s in db.query(Station).all()}
    zones = {z.id: z.code for z in db.query(Zone).all()}
    if station_id:
        q = q.filter(Incident.station_id == station_id)
    rows = q.all()
    if zone:
        rows = [i for i in rows if zones[st[i.station_id].zone_id] == zone]
    resp = [m for m in (_mins(i.received_at, i.arrived_at) for i in rows) if m is not None]
    ctrl = [m for m in (_mins(i.arrived_at, i.controlled_at) for i in rows if "fire" in i.incident_type.lower() or "gas" in i.incident_type.lower()) if m is not None]
    closed = [i for i in rows if i.status == "closed"]
    by_station = defaultdict(lambda: {"incidents": 0, "resp": [], "ctrl": [], "casualty_free": 0})
    by_type = defaultdict(int)
    monthly = defaultdict(lambda: {"fire": 0, "rescue": 0})
    for i in rows:
        b = by_station[i.station_id]
        b["incidents"] += 1
        r = _mins(i.received_at, i.arrived_at)
        if r is not None:
            b["resp"].append(r)
        c = _mins(i.arrived_at, i.controlled_at)
        if c is not None:
            b["ctrl"].append(c)
        b["casualty_free"] += int((i.casualties or 0) == 0 and (i.injuries or 0) == 0)
        by_type[i.incident_type] += 1
        key = i.received_at.strftime("%Y-%m")
        fire = any(w in i.incident_type.lower() for w in ("fire", "gas"))
        monthly[key]["fire" if fire else "rescue"] += 1
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None

    def pct(xs, q):
        if not xs:
            return None
        xs = sorted(xs)
        return round(xs[min(len(xs) - 1, int(q * (len(xs) - 1) + 0.5))], 1)
    stat = lambda xs: {"n": len(xs), "avg": avg(xs), "median": pct(xs, .5), "p90": pct(xs, .9)}
    TARGET = 15
    cas_free = [i for i in closed if (i.casualties or 0) == 0 and (i.injuries or 0) == 0]
    parts = [("call_processing", "Call processing", "Call received → appliance dispatched", lambda i: _mins(i.received_at, i.dispatched_at)),
             ("acknowledgement", "Station acknowledgement", "Dispatched → station acknowledges the alert", lambda i: _mins(i.dispatched_at, i.acknowledged_at)),
             ("turnout", "Turnout", "Acknowledged → first appliance leaves the station", lambda i: _mins(i.acknowledged_at, i.enroute_at)),
             ("travel", "Travel", "Appliance leaves → first appliance on scene", lambda i: _mins(i.enroute_at, i.arrived_at))]
    breakdown = []
    for key, label, formula, fn in parts:
        xs = [m for m in (fn(i) for i in rows) if m is not None and m >= 0]
        breakdown.append({"key": key, "label": label, "formula": formula, **stat(xs)})
    required = [
        {"key": "response", "label": "Response time", "unit": "min", **stat(resp),
         "formula": "First appliance on scene time − call received time, per incident. Incidents with a missing time are left out (never counted as zero).",
         "within_target_pct": round(100 * sum(m <= TARGET for m in resp) / max(1, len(resp)), 1), "target_min": TARGET,
         "target_note": f"{TARGET} min is a placeholder until DFES approves its response standard (urban/rural)."},
        {"key": "control", "label": "Fire-control time", "unit": "min", **stat(ctrl),
         "formula": "Fire declared under control time − first appliance on scene time. Fire and gas incidents only."},
        {"key": "casualty_free", "label": "Casualty-free incident rate", "unit": "%", "n": len(closed),
         "value": round(100 * len(cas_free) / max(1, len(closed)), 1),
         "formula": "Closed incidents with no person killed and no person injured ÷ all closed incidents in the period × 100."},
    ]
    return {
        "period_days": days, "incidents": len(rows), "required": required, "breakdown": breakdown,
        "kpi": {"avg_response_min": avg(resp), "avg_time_to_control_min": avg(ctrl),
                "pct_without_casualties": round(100 * sum(i.casualties == 0 for i in closed) / max(1, len(closed)), 1),
                "definitions": {"response": "Call received → first appliance on scene (missing times excluded, not zeroed)",
                                "control": "On scene → fire under control (fire incidents only)",
                                "casualty_free": "Closed incidents with zero fatalities"}},
        "outcomes": {"casualties": sum(i.casualties for i in rows), "injuries": sum(i.injuries for i in rows),
                     "rescues": sum(i.rescues for i in rows), "property_loss_inr": round(sum(i.property_loss for i in rows)),
                     "property_saved_inr": round(sum(i.property_saved for i in rows))},
        "by_station": sorted([{"station_id": sid, "station": st[sid].name, "zone": zones[st[sid].zone_id], "incidents": v["incidents"],
                               "avg_response_min": avg(v["resp"]), "avg_control_min": avg(v["ctrl"]),
                               "pct_casualty_free": round(100 * v["casualty_free"] / max(1, v["incidents"]), 1)}
                              for sid, v in by_station.items()], key=lambda x: -x["incidents"]),
        "by_type": sorted([{"type": k, "count": v} for k, v in by_type.items()], key=lambda x: -x["count"]),
        "monthly": [{"month": k, **v} for k, v in sorted(monthly.items())],
    }


@router.get("/report")
def report(days: int = 30, db: Session = Depends(get_db), u: User = Depends(current_user)):
    k = kpis(days=days, db=db, u=u)
    prev = kpis(days=days * 2, db=db, u=u)
    return {"title": f"GFS operational report — last {days} days", "generated_at": datetime.utcnow().isoformat(),
            "generated_by": u.full_name, "current": k,
            "comparison_note": "Previous-period values are derived from the preceding window of equal length.",
            "previous_incidents": prev["incidents"] - k["incidents"]}
