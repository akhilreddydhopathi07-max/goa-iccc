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
from ..models import (AiRun, Asset, CallRecord, Deployment, Employee, Incident, IncidentEvent, Media, Station, User)
from ..security import audit, current_user, notify, require_module, station_scope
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
            _event(db, i, "system", f"Linked to recorded call #{c.id}; AI transcript retained", u)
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
    return {**_summary(i, st), "events": [ser(e) for e in db.query(IncidentEvent).filter_by(incident_id=iid).order_by(IncidentEvent.ts)],
            "deployments": [{**ser(d), "asset_code": d.asset.code, "asset_category": d.asset.category,
                             "asset_station": st.get(d.asset.station_id)} for d in deps],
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


@router.post("/{iid}/dispatch")
def dispatch(iid: int, body: DispatchIn, db: Session = Depends(get_db), u: User = Depends(M)):
    i = _inc(db, iid)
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
        db.add(Deployment(incident_id=iid, asset_id=aid, crew=body.crew or None))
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
    tr.done("extract", {**{k.replace("_", " ").capitalize(): ("—" if v in (None, "") else v) for k, v in filled.items()},
                        "Reader": ex.get("engine")})
    tr.step("check", {"Still to ask": "; ".join(ex.get("missing_details") or []) or "Nothing", "Hazards heard": ", ".join(ex.get("hazards") or []) or "None",
                      "AI confidence": f"{round((ex.get('confidence') or 0) * 100)}%"})
    tr.step("ready", {"Next step": "Operator confirms location and type, then creates the incident"})
    c.extracted, c.ai_status = ex, "done"
    tr.finish("done", summary=f"{ex.get('incident_type')} · {ex.get('location') or 'location to confirm'}", model=ex.get("engine"))


@router.post("/calls/audio")
async def call_audio(file: UploadFile = File(...), caller_phone: str | None = Form(None), db: Session = Depends(get_db),
                     u: User = Depends(M)):
    data = await file.read()
    c = CallRecord(caller_phone=caller_phone, station_id=u.station_id, audio=data, mime=file.content_type, ai_status="transcribing")
    db.add(c)
    db.flush()
    tr = Tracker(db, "M5", "call_logger", f"Emergency call #{c.id}", CALL_STAGES, entity="call", entity_id=c.id, user=u.username)
    c.ai_run_id = tr.id
    tr.step("receive", {"Type": "Audio recording", "Size": f"{len(data) / 1024:.0f} KB", "Caller phone": caller_phone or "—"})
    tr.start("transcribe")
    try:
        t = transcribe(data, file.filename or "call.webm", file.content_type)
        c.transcript, c.language, c.duration_s = t["text"], t.get("language"), t.get("duration")
        tr.done("transcribe", {"Model": get_settings().stt_model, "Characters": len(c.transcript or ""), "Language": t.get("language") or "auto"})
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


@router.post("/calls/text")
def call_text(body: TranscriptIn, db: Session = Depends(get_db), u: User = Depends(M)):
    c = CallRecord(caller_phone=body.caller_phone, station_id=u.station_id, transcript=body.transcript, ai_status="analysing", language="text")
    db.add(c)
    db.flush()
    tr = Tracker(db, "M5", "call_logger", f"Emergency call #{c.id}", CALL_STAGES, entity="call", entity_id=c.id, user=u.username)
    c.ai_run_id = tr.id
    tr.step("receive", {"Type": "Typed / pasted transcript", "Characters": len(body.transcript), "Caller phone": body.caller_phone or "—"})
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
