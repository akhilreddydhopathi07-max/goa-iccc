"""M5 Incident Management & AI Call Logger (RFP I01–I08, S02)."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..ai import call_extract
from ..ai.llm import AIUnavailable
from ..ai.tracker import Tracker
from ..config import get_settings
from ..ai.stt import transcribe
from ..db import get_db
from ..models import (AiRun, Asset, CallRecord, Deployment, Employee, Incident, IncidentEvent, Media, NocAnalysis, NocApplication,
                      Premises, Station, User, WaterPoint)
from ..security import audit, can_update_station, current_user, notify, require_module, station_scope
from ..util import km, page, ser, sha256

router = APIRouter(prefix="/api/incidents", tags=["M5 incidents"])
M = require_module("M5")
ACTIVE = ("received", "dispatched", "en_route", "on_scene", "under_control")
FLOW = {"received": "dispatched", "dispatched": "en_route", "en_route": "on_scene", "on_scene": "under_control", "under_control": "closed"}
TS = {"dispatched": "dispatched_at", "on_scene": "arrived_at", "under_control": "controlled_at", "closed": "closed_at"}


def _inc(db, iid) -> Incident:
    i = db.get(Incident, iid)
    if not i:
        raise HTTPException(404, "Incident not found")
    return i


def _guard(u: User, i: Incident):
    if not can_update_station(u, i.station_id):
        raise HTTPException(403, f"View only — your role can update incidents of your own station/zone; this one belongs to {i.station.name}")


def _event(db, inc, kind, text, user, channel=None):
    db.add(IncidentEvent(incident_id=inc.id, kind=kind, text=text, by_user=user.username if user else "system", channel=channel))


def _summary(i: Incident, st: dict):
    d = ser(i)
    d["station_name"] = st.get(i.station_id)
    if i.arrived_at and i.received_at:
        d["response_min"] = round((i.arrived_at - i.received_at).total_seconds() / 60, 1)
    return d


@router.get("")
def list_incidents(status: str | None = None, station_id: int | None = None, incident_type: str | None = None,
                   q: str | None = None, days: int | None = None, p: int = 1, db: Session = Depends(get_db),
                   u: User = Depends(current_user)):
    qq = db.query(Incident)
    sc = station_scope(u)
    if sc and u.role != "operator":
        qq = qq.filter(Incident.station_id == sc)
    if status == "active":
        qq = qq.filter(Incident.status.in_(ACTIVE))
    elif status:
        qq = qq.filter(Incident.status == status)
    if station_id:
        qq = qq.filter(Incident.station_id == station_id)
    if incident_type:
        qq = qq.filter(Incident.incident_type == incident_type)
    if days:
        qq = qq.filter(Incident.received_at >= datetime.utcnow() - timedelta(days=days))
    if q:
        qq = qq.filter(or_(Incident.number.ilike(f"%{q}%"), Incident.location.ilike(f"%{q}%"), Incident.incident_type.ilike(f"%{q}%")))
    total, items = page(qq.order_by(Incident.received_at.desc()), p, 30)
    st = {s.id: s.name for s in db.query(Station).all()}
    return {"total": total, "items": [_summary(i, st) for i in items]}


@router.get("/types")
def types(u: User = Depends(current_user)):
    return call_extract.INCIDENT_TYPES


class IncidentIn(BaseModel):
    incident_type: str
    severity: str = "medium"
    location: str
    landmark: str | None = None
    station_id: int
    lat: float | None = None
    lon: float | None = None
    caller_name: str | None = None
    caller_phone: str | None = None
    description: str | None = None
    persons_trapped: int | None = None
    call_id: int | None = None
    ref_112: str | None = None
    call_language: str | None = None


@router.post("")
def create(body: IncidentIn, db: Session = Depends(get_db), u: User = Depends(M)):
    st = db.get(Station, body.station_id)
    if not st:
        raise HTTPException(400, "Unknown station")
    seq = (db.query(func.max(Incident.id)).scalar() or 0) + 1
    data = body.model_dump(exclude={"call_id"})
    data["lat"] = data["lat"] or st.lat
    data["lon"] = data["lon"] or st.lon
    i = Incident(number=f"GFS-{date.today().year}-{seq:06d}", **data, status="received", created_by=u.username,
                 level=2 if body.severity in ("high", "critical") else 1)
    db.add(i)
    db.flush()
    _event(db, i, "status", f"Incident logged by {u.full_name}", u)
    if body.call_id:
        c = db.get(CallRecord, body.call_id)
        if c:
            c.incident_id = i.id
            i.ref_112 = i.ref_112 or c.ref_112
            i.call_language = i.call_language or c.language
            _event(db, i, "system", f"Linked to recorded call #{c.id}; AI transcript retained", u)
    if i.ref_112:
        _event(db, i, "system", f"112 reference carried from the call: {i.ref_112}", u)
    zone_note = f"Auto-alert to {st.zone.name} Zonal Control Room and HQ Control Room (replaces phone relay)"
    _event(db, i, "comm", zone_note, None, channel="system")
    notify(db, f"New {body.incident_type} — {st.name}", body.location, "critical" if body.severity in ("high", "critical") else "warning",
           "M5", station_id=st.id, link=f"/incidents/{i.id}", channels=["in_app", "sms"])
    audit(db, u, "create", "incident", i.id, type=body.incident_type)
    db.commit()
    return ser(i)


@router.get("/{iid}")
def detail(iid: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    i = _inc(db, iid)
    st = {s.id: s.name for s in db.query(Station).all()}
    deps = db.query(Deployment).filter_by(incident_id=iid).all()
    return {**_summary(i, st), "can_update": can_update_station(u, i.station_id),
            "events": [ser(e) for e in db.query(IncidentEvent).filter_by(incident_id=iid).order_by(IncidentEvent.ts)],
            "deployments": [_dep(d, st) for d in deps],
            "media": [ser(m) for m in db.query(Media).filter_by(incident_id=iid).order_by(Media.id)],
            "calls": [ser(c) for c in db.query(CallRecord).filter_by(incident_id=iid)]}


class Patch(BaseModel):
    incident_type: str | None = None
    severity: str | None = None
    location: str | None = None
    landmark: str | None = None
    description: str | None = None
    cause: str | None = None
    casualties: int | None = None
    injuries: int | None = None
    rescues: int | None = None
    property_loss: float | None = None
    property_saved: float | None = None
    persons_trapped: int | None = None


@router.patch("/{iid}")
def patch(iid: int, body: Patch, db: Session = Depends(get_db), u: User = Depends(current_user)):
    i = _inc(db, iid)
    _guard(u, i)
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(i, k, v)
    _event(db, i, "note", "Details updated: " + ", ".join(changes), u)
    audit(db, u, "update", "incident", iid, **{k: str(v) for k, v in changes.items()})
    db.commit()
    return ser(i)


class StatusIn(BaseModel):
    status: str
    note: str | None = None


@router.post("/{iid}/status")
def set_status(iid: int, body: StatusIn, db: Session = Depends(get_db), u: User = Depends(current_user)):
    i = _inc(db, iid)
    _guard(u, i)
    if body.status not in FLOW.values() and body.status != "received":
        raise HTTPException(400, "Invalid status")
    if i.status == "closed":
        raise HTTPException(409, "Incident already closed")
    order = list(FLOW.keys()) + ["closed"]
    if order.index(body.status) < order.index(i.status):
        raise HTTPException(409, "Status cannot move backwards")
    i.status = body.status
    col = TS.get(body.status)
    if col and not getattr(i, col):
        setattr(i, col, datetime.utcnow())
    if body.status == "closed":
        for d in db.query(Deployment).filter_by(incident_id=iid, released_at=None):
            d.released_at = datetime.utcnow()
            d.asset.status = "available"
        i.report_status = "provisional" if i.report_status == "none" else i.report_status
        notify(db, f"Closed: {i.incident_type} — {i.station.name}", i.location, "info", "M5", station_id=i.station_id, link=f"/incidents/{iid}")
    _event(db, i, "status", f"Status → {body.status.replace('_', ' ')}" + (f": {body.note}" if body.note else ""), u)
    audit(db, u, "status", "incident", iid, status=body.status)
    db.commit()
    return ser(i)


ALERT_STEPS = ["sent", "acknowledged", "en_route", "on_scene", "released"]
NO_REPLY_SEC = 60


def _dep(d: Deployment, st: dict) -> dict:
    now = datetime.utcnow()
    state = "released" if d.released_at else "on_scene" if d.onscene_at else "en_route" if d.enroute_at else "acknowledged" if d.acknowledged_at else "sent"
    waited = (now - d.dispatched_at).total_seconds()
    return {**ser(d), "asset_code": d.asset.code, "asset_category": d.asset.category, "asset_station": st.get(d.asset.station_id),
            "state": state, "no_reply": state == "sent" and waited > NO_REPLY_SEC, "waiting_sec": round(waited) if state == "sent" else None}


class DepStatusIn(BaseModel):
    status: str  # acknowledged|en_route|on_scene|released
    channel: str = "app"  # app|radio|phone
    note: str | None = None


@router.post("/{iid}/deployments/{did}/status")
def deployment_status(iid: int, did: int, body: DepStatusIn, db: Session = Depends(get_db), u: User = Depends(current_user)):
    """Station acknowledgement and unit status. Operators can record radio/phone updates when the app or network is down."""
    i = _inc(db, iid)
    d = db.get(Deployment, did)
    if not d or d.incident_id != iid:
        raise HTTPException(404)
    if body.status not in ALERT_STEPS[1:]:
        raise HTTPException(400, "Unknown status")
    if not (can_update_station(u, i.station_id) or can_update_station(u, d.asset.station_id)):
        raise HTTPException(403, "View only for your role")
    now = datetime.utcnow()
    col = {"acknowledged": "acknowledged_at", "en_route": "enroute_at", "on_scene": "onscene_at", "released": "released_at"}[body.status]
    if getattr(d, col):
        raise HTTPException(409, f"Already recorded as {body.status.replace('_', ' ')}")
    for prev in ALERT_STEPS[1:ALERT_STEPS.index(body.status)]:  # fill skipped steps (e.g. radio says 'on scene' directly)
        pc = {"acknowledged": "acknowledged_at", "en_route": "enroute_at", "on_scene": "onscene_at"}.get(prev)
        if pc and not getattr(d, pc):
            setattr(d, pc, now)
    setattr(d, col, now)
    d.updates = list(d.updates or []) + [{"status": body.status, "ts": now.isoformat(), "by": u.username, "channel": body.channel, "note": body.note}]
    if body.status == "acknowledged" and not i.acknowledged_at:
        i.acknowledged_at = now
    if body.status in ("en_route", "on_scene") and not i.enroute_at:
        i.enroute_at = d.enroute_at
    if body.status == "on_scene":
        if not i.arrived_at:
            i.arrived_at = now
        if i.status in ("received", "dispatched", "en_route"):
            i.status = "on_scene"
    elif body.status == "en_route" and i.status in ("received", "dispatched"):
        i.status = "en_route"
    if body.status == "released":
        d.asset.status = "available"
    via = {"radio": " (radio update recorded by operator)", "phone": " (phone update recorded by operator)"}.get(body.channel, "")
    _event(db, i, "comm", f"{d.asset.code}: {body.status.replace('_', ' ')}{via}" + (f" — {body.note}" if body.note else ""), u,
           channel=body.channel.upper() if body.channel != "app" else "APP")
    audit(db, u, "unit_status", "deployment", did, status=body.status, channel=body.channel)
    db.commit()
    return _dep(d, {s.id: s.name for s in db.query(Station).all()})


# what each incident type needs: preferred appliance types and the tool that must be on board
NEEDS = {
    "Road accident rescue": (["Emergency Rescue Tender", "Quick Response Vehicle"], "Hydraulic rescue cutter"),
    "Building collapse": (["Emergency Rescue Tender"], "Hydraulic rescue cutter"),
    "Landslide": (["Emergency Rescue Tender"], "Chain saw"),
    "Tree fall": (["Emergency Rescue Tender", "Quick Response Vehicle"], "Chain saw"),
    "Water rescue": (["Emergency Rescue Tender", "Quick Response Vehicle"], "Inflatable rescue boat"),
    "LPG / gas leak": (["Quick Response Vehicle", "Emergency Rescue Tender", "Fire Tender"], "Gas leak detector"),
    "Industrial fire": (["Foam Tender", "Water Tender", "Fire Tender"], "Breathing apparatus set"),
    "Forest fire": (["Water Tender", "Water Bowser", "Fire Tender"], None),
    "Grass / bush fire": (["Water Tender", "Fire Motor Cycle", "Fire Tender"], None),
    "Animal rescue": (["Quick Response Vehicle", "Emergency Rescue Tender"], None),
}
FIRE_DEFAULT = (["Water Tender", "Fire Tender"], "Breathing apparatus set")


@router.get("/{iid}/recommend")
def recommend(iid: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    """Dispatch suggestions: capability, kit on board, crew on duty, road ETA and station cover. The operator decides."""
    from .assets import readiness_map
    i = _inc(db, iid)
    prefer, tool = NEEDS.get(i.incident_type, FIRE_DEFAULT if "fire" in i.incident_type.lower() else (["Quick Response Vehicle", "Emergency Rescue Tender"], None))
    rd = readiness_map(db)
    crew = dict(db.query(Employee.station_id, func.count()).filter(Employee.duty_status == "on_duty").group_by(Employee.station_id).all())
    avail_by_station = dict(db.query(Asset.station_id, func.count()).filter(Asset.kind == "vehicle", Asset.status == "available").group_by(Asset.station_id).all())
    st = {s.id: s for s in db.query(Station).all()}
    onboard = {}
    for e in db.query(Asset).filter(Asset.kind == "equipment", Asset.parent_id.isnot(None), Asset.status == "available"):
        onboard.setdefault(e.parent_id, set()).add(e.category)
    store_tools = {e.station_id for e in db.query(Asset).filter(Asset.kind == "equipment", Asset.location_type == "store", Asset.category == (tool or "-"), Asset.status == "available")}
    already = {d.asset_id for d in db.query(Deployment).filter_by(incident_id=iid, released_at=None)}
    out = []
    for a in db.query(Asset).filter(Asset.kind == "vehicle", Asset.status == "available"):
        if a.id in already:
            continue
        s0 = st[a.station_id]
        dist = km(i.lat or s0.lat, i.lon or s0.lon, s0.lat, s0.lon)
        eta = round(1.5 + dist * 1.35 / 35 * 60, 0)  # turnout + road distance at 35 km/h average
        reasons, warn, score = [f"{dist:.1f} km away — about {eta:.0f} min by road"], [], eta
        if a.category in prefer:
            reasons.append(f"{a.category} suits a {i.incident_type.lower()}")
            score -= 3 * (len(prefer) - prefer.index(a.category))
        else:
            warn.append(f"{a.category} is not the usual appliance for this incident")
            score += 8
        k = rd.get(a.id, {})
        if k and not k.get("ready"):
            warn.append(k["label"]); score += 6
        elif k and not k.get("complete"):
            warn.append(k["label"]); score += 2
        if tool:
            if tool in onboard.get(a.id, set()):
                reasons.append(f"Carries {tool.lower()}")
            elif a.station_id in store_tools:
                reasons.append(f"{tool} available in {s0.name} store — collect before turnout"); score += 2
            else:
                warn.append(f"No {tool.lower()} on board"); score += 9
        c = crew.get(a.station_id, 0)
        if c < 5:
            warn.append(f"Only {c} crew on duty at {s0.name}"); score += 5
        else:
            reasons.append(f"{c} crew on duty at {s0.name}")
        left = avail_by_station.get(a.station_id, 0) - 1
        if left <= 0 and not s0.is_hq:
            warn.append(f"{s0.name} would have no appliance left for cover"); score += 4
        else:
            reasons.append(f"{s0.name} keeps {left} appliance(s) for cover")
        out.append({"asset_id": a.id, "code": a.code, "category": a.category, "registration": a.registration, "station": s0.name,
                    "distance_km": round(dist, 1), "eta_min": eta, "score": round(score, 1), "reasons": reasons, "warnings": warn, "kit": k.get("label")})
    out.sort(key=lambda x: x["score"])
    n = 2 if i.severity in ("high", "critical") else 1
    for r in out[:n]:
        r["suggested"] = True
    return {"suggest_count": n, "needs": {"appliances": prefer, "tool": tool}, "items": out[:8],
            "method": "Ranked by road ETA, then adjusted for appliance type, tool on board, essential kit, crew on duty and station cover. "
                      "The operator confirms or changes the choice; ETA is distance-based until a GPS/AVL and routing feed is agreed."}


@router.get("/{iid}/briefing")
def briefing(iid: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    """Crew briefing card: verified entrance, hazards, access, water points and approved-plan details."""
    i = _inc(db, iid)
    text = f"{i.location} {i.landmark or ''}".lower()
    best = None
    for p in db.query(Premises).filter_by(station_id=i.station_id):
        if any(k.strip() and k.strip() in text for k in p.keywords.split("|")):
            best = p
            break
    plan = None
    if best and best.noc_application_id:
        app = db.get(NocApplication, best.noc_application_id)
        an = db.query(NocAnalysis).filter_by(application_id=app.id, status="done").order_by(NocAnalysis.id.desc()).first()
        ex = (an.extracted if an else None) or {}
        val = lambda k: (ex.get(k) or {}).get("value")
        plan = {"ref": app.portal_ref, "status": app.status, "occupancy": app.establishment_category, "height_m": app.height_m,
                "floors": app.floors, "basements": app.basements, "staircases": val("num_staircases"), "fire_lift": val("fire_lift_provided"),
                "wet_riser": val("wet_riser_provided"), "sprinklers": val("sprinklers_provided"), "terrace_tank_l": val("terrace_tank_litres"),
                "ug_tank_l": val("underground_tank_litres"), "link": f"/noc/{app.id}"}
    wps = sorted(db.query(WaterPoint).filter_by(station_id=i.station_id).all(), key=lambda w: km(i.lat or 0, i.lon or 0, w.lat, w.lon))[:4]
    return {"premises": ser(best) if best else None, "approved_plan": plan,
            "water_points": [{**ser(w), "distance_m": round(km(i.lat or 0, i.lon or 0, w.lat, w.lon) * 1000)} for w in wps],
            "note": None if best else "No verified premises record for this address — crew to confirm entrance and hazards on arrival.",
            "owners": "Premises: Station Fire Officer / Fire Prevention Wing · Water points: owner to be agreed with PWD · Plans: NOC file"}


@router.get("/console/live")
def console(db: Session = Depends(get_db), u: User = Depends(M)):
    """Watch Room Console feed: active incidents with unit states, recent calls and the units board in one call."""
    from .assets import readiness_map
    st = {s.id: s.name for s in db.query(Station).all()}
    active = db.query(Incident).filter(Incident.status.in_(ACTIVE)).order_by(Incident.received_at.desc()).all()
    rd = readiness_map(db)
    units = []
    for a in db.query(Asset).filter_by(kind="vehicle").order_by(Asset.station_id, Asset.id):
        units.append({"id": a.id, "code": a.code, "category": a.category, "station": st.get(a.station_id), "status": a.status,
                      "kit_ready": rd[a.id]["ready"], "kit_label": rd[a.id]["label"]})
    incs = []
    for i in active:
        deps = [_dep(d, st) for d in db.query(Deployment).filter_by(incident_id=i.id)]
        incs.append({**_summary(i, st), "deployments": deps, "no_reply": sum(d["no_reply"] for d in deps),
                     "last_event": ser(db.query(IncidentEvent).filter_by(incident_id=i.id).order_by(IncidentEvent.ts.desc()).first())})
    calls = [ser(c) for c in db.query(CallRecord).order_by(CallRecord.id.desc()).limit(8)]
    for c in calls:
        c.pop("audio", None)
    return {"incidents": incs, "units": units, "calls": calls, "no_reply_after_sec": NO_REPLY_SEC}


@router.get("/{iid}/resources")
def resources(iid: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    """Nearest stations with available appliances and on-duty crew (uses M3 + M4)."""
    i = _inc(db, iid)
    out = []
    crew = dict(db.query(Employee.station_id, func.count()).filter(Employee.duty_status == "on_duty").group_by(Employee.station_id).all())
    for s in db.query(Station).all():
        avail = db.query(Asset).filter_by(station_id=s.id, kind="vehicle", status="available").all()
        dist = km(i.lat or s.lat, i.lon or s.lon, s.lat, s.lon)
        out.append({"station_id": s.id, "station": s.name, "distance_km": round(dist, 1), "eta_min": round(dist / 0.55 + 2, 0),
                    "crew_on_duty": crew.get(s.id, 0),
                    "available": [{"id": a.id, "code": a.code, "category": a.category, "registration": a.registration} for a in avail]})
    return sorted(out, key=lambda x: x["distance_km"])


class DispatchIn(BaseModel):
    asset_ids: list[int]
    crew: list[str] = []
    override_reason: str | None = None
    recommended_ids: list[int] = []


@router.post("/{iid}/dispatch")
def dispatch(iid: int, body: DispatchIn, db: Session = Depends(get_db), u: User = Depends(M)):
    i = _inc(db, iid)
    _guard(u, i)
    out = []
    for aid in body.asset_ids:
        a = db.get(Asset, aid)
        if not a:
            raise HTTPException(404, f"Asset {aid} not found")
        if a.status != "available":
            if not body.override_reason or u.role not in ("station_officer", "zonal_officer", "director", "admin"):
                raise HTTPException(409, f"{a.code} is {a.status.replace('_', ' ')} — an authorised officer must give an override reason")
            _event(db, i, "note", f"OVERRIDE: {a.code} dispatched while {a.status} — {body.override_reason}", u)
            audit(db, u, "dispatch_override", "asset", aid, reason=body.override_reason)
        a.status = "in_use"
        db.add(Deployment(incident_id=iid, asset_id=aid, crew=body.crew or None, recommended=aid in body.recommended_ids,
                          updates=[{"status": "sent", "ts": datetime.utcnow().isoformat(), "by": u.username, "channel": "system"}]))
        notify(db, f"Turn out: {a.code} to {i.incident_type}", f"{i.location} — acknowledge in the field app or by radio", "critical", "M5",
               station_id=a.station_id, link=f"/incidents/{iid}", channels=["in_app", "sms"])
        cross = a.station_id != i.station_id
        _event(db, i, "dispatch", f"{a.code} {a.category} dispatched from {a.station.name}" + (" (cross-station)" if cross else ""), u)
        out.append(a.code)
    n = db.query(Deployment).filter_by(incident_id=iid, released_at=None).count()
    new_level = 1 if n <= 1 else 2 if n <= 3 else 3
    if new_level > i.level:
        i.level = new_level
        _event(db, i, "escalation", f"Escalated to Level {['I', 'II', 'III', 'IV'][new_level - 1]} — {n} appliances engaged; senior officers alerted", u)
        notify(db, f"Level {new_level} incident — {i.station.name}", i.location, "critical", "M5", link=f"/incidents/{iid}")
    if i.status == "received":
        i.status, i.dispatched_at = "dispatched", datetime.utcnow()
    audit(db, u, "dispatch", "incident", iid, assets=out)
    db.commit()
    return {"dispatched": out, "level": i.level}


class LevelIn(BaseModel):
    level: int
    reason: str


@router.post("/{iid}/escalate")
def escalate(iid: int, body: LevelIn, db: Session = Depends(get_db), u: User = Depends(M)):
    i = _inc(db, iid)
    _guard(u, i)
    if not 1 <= body.level <= 4:
        raise HTTPException(400)
    i.level = body.level
    _event(db, i, "escalation", f"Level set to {['I', 'II', 'III', 'IV'][body.level - 1]}: {body.reason}", u)
    if body.level == 4:
        _event(db, i, "comm", "HQ Control Room nodal; District Disaster Management control rooms alerted", None, "system")
    notify(db, f"Level {body.level}: {i.incident_type} — {i.station.name}", body.reason, "critical", "M5", link=f"/incidents/{iid}")
    audit(db, u, "escalate", "incident", iid, level=body.level)
    db.commit()
    return ser(i)


class EventIn(BaseModel):
    kind: str = "comm"
    text: str
    channel: str | None = None


@router.post("/{iid}/events")
def add_event(iid: int, body: EventIn, db: Session = Depends(get_db), u: User = Depends(current_user)):
    i = _inc(db, iid)
    _event(db, i, body.kind, body.text, u, body.channel)
    db.commit()
    return {"ok": True}


@router.post("/{iid}/media")
async def upload_media(iid: int, file: UploadFile = File(...), kind: str = Form("photo"), caption: str | None = Form(None),
                       captured_at: str | None = Form(None), db: Session = Depends(get_db), u: User = Depends(current_user)):
    i = _inc(db, iid)
    data = await file.read()
    if len(data) > 60 * 1024 * 1024:
        raise HTTPException(413, "Max 60 MB per file")
    m = Media(incident_id=iid, kind=kind, filename=file.filename, mime=file.content_type or "application/octet-stream",
              size=len(data), checksum=sha256(data), content=data, caption=caption, uploaded_by=u.username,
              captured_at=datetime.fromisoformat(captured_at) if captured_at else None)
    db.add(m)
    _event(db, i, "media", f"{kind.title()} uploaded: {file.filename}" + (f" — {caption}" if caption else ""), u)
    db.commit()
    return ser(m)


@router.get("/media/{mid}")
def get_media(mid: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    m = db.get(Media, mid)
    if not m:
        raise HTTPException(404)
    return Response(m.content or b"", media_type=m.mime)


@router.post("/{iid}/report")
def report(iid: int, stage: str = "provisional", db: Session = Depends(get_db), u: User = Depends(current_user)):
    i = _inc(db, iid)
    if stage == "validated" and u.role not in ("station_officer", "zonal_officer", "director", "admin"):
        raise HTTPException(403, "Only a supervising officer can validate the final report")
    if stage in ("final", "validated") and i.status != "closed":
        raise HTTPException(409, "Close the incident before the final report")
    i.report_status = stage
    _event(db, i, "system", f"{stage.title()} incident report recorded", u)
    audit(db, u, "report", "incident", iid, stage=stage)
    db.commit()
    return ser(i)


# ---------------- AI call logger
def _stations(db):
    return [s.name for s in db.query(Station).filter(Station.is_hq.is_(False))]


def _station_id(db, name):
    if not name:
        return None
    s = db.query(Station).filter(Station.name.ilike(name)).first()
    return s.id if s else None


LANG_NAMES = {"en": "English", "kok": "Konkani", "mr": "Marathi", "hi": "Hindi", "mixed": "Mixed", "english": "English",
              "hindi": "Hindi", "marathi": "Marathi", "konkani": "Konkani"}

CALL_STAGES = [
    ("receive", "Call received", "The recording or typed transcript is saved, unchanged, as the original record."),
    ("transcribe", "Speech turned into text", "The recording is converted to text. Konkani, Marathi, Hindi and English are supported."),
    ("extract", "Details picked out", "AI picks out the incident type, location, people trapped and hazards, quoting the caller's words for each."),
    ("check", "Gaps flagged for the operator", "Anything the caller did not say is listed so the operator can ask for it."),
    ("ready", "Ready for operator confirmation", "The operator checks and corrects the draft. Nothing is dispatched until the operator confirms."),
]


def _run_extract(db, c: CallRecord, tr: Tracker):
    tr.start("extract")
    ex = call_extract.extract(c.transcript, _stations(db))
    ex["station_id"] = _station_id(db, ex.get("nearest_station"))
    filled = {k: ex.get(k) for k in ("incident_type", "severity", "location", "landmark", "persons_trapped", "caller_name", "nearest_station")}
    if ex.get("language") and (not c.language or c.language in ("text",)):
        c.language = ex["language"]
    tr.done("extract", {**{k.replace("_", " ").capitalize(): ("—" if v in (None, "") else v) for k, v in filled.items()},
                        "Caller's language": LANG_NAMES.get(ex.get("language") or "", ex.get("language") or "—"),
                        "English translation": "provided" if ex.get("translation_en") else "not needed", "Reader": ex.get("engine")})
    tr.step("check", {"Still to ask": "; ".join(ex.get("missing_details") or []) or "Nothing", "Hazards heard": ", ".join(ex.get("hazards") or []) or "None",
                      "AI confidence": f"{round((ex.get('confidence') or 0) * 100)}%"})
    tr.step("ready", {"Next step": "Operator confirms location and type, then creates the incident"})
    c.extracted, c.ai_status = ex, "done"
    tr.finish("done", summary=f"{ex.get('incident_type')} · {ex.get('location') or 'location to confirm'}", model=ex.get("engine"))


@router.post("/calls/audio")
async def call_audio(file: UploadFile = File(...), caller_phone: str | None = Form(None), language: str | None = Form(None),
                     ref_112: str | None = Form(None), db: Session = Depends(get_db), u: User = Depends(M)):
    data = await file.read()
    c = CallRecord(caller_phone=caller_phone, station_id=u.station_id, audio=data, mime=file.content_type, ai_status="transcribing",
                   language_hint=language or None, ref_112=(ref_112 or "").strip() or None)
    db.add(c)
    db.flush()
    tr = Tracker(db, "M5", "call_logger", f"Emergency call #{c.id}", CALL_STAGES, entity="call", entity_id=c.id, user=u.username)
    c.ai_run_id = tr.id
    tr.step("receive", {"Type": "Audio recording", "Size": f"{len(data) / 1024:.0f} KB", "Caller phone": caller_phone or "—",
                        "112 reference": c.ref_112 or "—", "Language chosen by operator": LANG_NAMES.get(language or "", "Auto-detect")})
    tr.start("transcribe")
    try:
        t = transcribe(data, file.filename or "call.webm", file.content_type, language=language or None)
        c.transcript, c.language, c.duration_s = t["text"], t.get("language"), t.get("duration")
        tr.done("transcribe", {"Model": get_settings().stt_model, "Characters": len(c.transcript or ""),
                               "Language": LANG_NAMES.get(t.get("language") or "", t.get("language") or "auto-detected")})
        _run_extract(db, c, tr)
    except AIUnavailable as e:
        c.ai_status = "stt_unavailable"
        c.extracted = {"error": str(e)}
        tr.fail("transcribe", str(e))
    audit(db, u, "call_logged", "call", c.id)
    db.commit()
    return {**ser(c), "run": ser(tr.run)}


class TranscriptIn(BaseModel):
    transcript: str
    caller_phone: str | None = None
    language: str | None = None
    ref_112: str | None = None


@router.post("/calls/text")
def call_text(body: TranscriptIn, db: Session = Depends(get_db), u: User = Depends(M)):
    c = CallRecord(caller_phone=body.caller_phone, station_id=u.station_id, transcript=body.transcript, ai_status="analysing",
                   language=body.language or None, language_hint=body.language or None, ref_112=(body.ref_112 or "").strip() or None)
    db.add(c)
    db.flush()
    tr = Tracker(db, "M5", "call_logger", f"Emergency call #{c.id}", CALL_STAGES, entity="call", entity_id=c.id, user=u.username)
    c.ai_run_id = tr.id
    tr.step("receive", {"Type": "Typed / pasted transcript", "Characters": len(body.transcript), "Caller phone": body.caller_phone or "—",
                        "112 reference": c.ref_112 or "—"})
    tr.skip("transcribe", "Not needed — the operator typed the transcript.")
    _run_extract(db, c, tr)
    audit(db, u, "call_logged", "call", c.id)
    db.commit()
    return {**ser(c), "run": ser(tr.run)}


@router.get("/calls/recent")
def recent_calls(db: Session = Depends(get_db), u: User = Depends(M)):
    return [ser(c) for c in db.query(CallRecord).order_by(CallRecord.id.desc()).limit(20)]


@router.get("/calls/{cid}/audio")
def call_audio_file(cid: int, db: Session = Depends(get_db), u: User = Depends(M)):
    c = db.get(CallRecord, cid)
    if not c or not c.audio:
        raise HTTPException(404)
    return Response(c.audio, media_type=c.mime or "audio/webm")
