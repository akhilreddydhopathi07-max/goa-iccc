"""M4 Equipment, Assets & AI Predictive Maintenance (RFP E01–E08)."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..ai import pdm
from ..db import get_db
from ..models import (Asset, AssetPrediction, AssetTransfer, Inspection, KitRequirement, MaintenanceRecord, ProcurementRequest, Station,
                      User, WorkOrder)
from ..security import audit, can_update_station, current_user, notify, require_module, station_scope
from ..util import page, ser

router = APIRouter(prefix="/api/assets", tags=["M4 assets"])
M = require_module("M4")
PROC_FLOW = ["indent", "approved", "ordered", "delivered", "received"]
_last_training: dict = {}


LOC_LABEL = {"vehicle": "on vehicle", "station": "at station", "store": "station store", "workshop": "Central Workshop (repair)"}


def where(db, a: Asset, st: dict | None = None) -> str:
    st = st or {s.id: s.name for s in db.query(Station).all()}
    if a.location_type == "vehicle" and a.parent_id:
        v = db.get(Asset, a.parent_id)
        return f"On {v.code} {v.category} ({st.get(v.station_id)})"
    if a.location_type == "workshop":
        return "Central Workshop — under repair" if a.status == "maintenance" else "Central Workshop"
    return f"{st.get(a.station_id)} {'store' if a.location_type == 'store' else 'station'}"


def readiness(db, v: Asset, kit: dict | None = None) -> dict:
    """Is this appliance carrying everything it must carry? (SME critical 1: vehicle available but kit missing)."""
    if kit is None:
        kit = {}
        for k in db.query(KitRequirement).filter_by(vehicle_category=v.category):
            kit.setdefault(v.category, []).append(k)
    lines = kit.get(v.category, [])
    onboard = db.query(Asset).filter_by(parent_id=v.id, kind="equipment").all()
    away = db.query(Asset).filter(Asset.home_vehicle_id == v.id, Asset.kind == "equipment", or_(Asset.parent_id.is_(None), Asset.parent_id != v.id)).all()
    out, short = [], []
    for k in lines:
        ok = [e for e in onboard if e.category == k.item_category and e.status == "available"]
        rep = [e for e in away if e.category == k.item_category and e.status == "maintenance"]
        miss = max(0, k.qty - len(ok))
        row = {"item": k.item_category, "required": k.qty, "on_board": len(ok), "missing": miss, "essential": k.essential,
               "under_repair": [e.code for e in rep][:miss], "items": [e.code for e in ok]}
        out.append(row)
        if miss:
            why = f"{len(row['under_repair'])} under repair" if row["under_repair"] else "not on board"
            short.append({"item": k.item_category, "missing": miss, "essential": k.essential, "why": why})
    ess = [x for x in short if x["essential"]]
    label = "Kit complete" if not short else ("Essential kit missing: " if ess else "Kit short: ") + \
        ", ".join(f"{x['item']} ×{x['missing']} ({x['why']})" for x in (ess or short))
    return {"ready": not ess, "complete": not short, "label": label, "lines": out, "shortages": short,
            "extra_on_board": [e.code for e in onboard if e.category not in {k.item_category for k in lines}]}


def readiness_map(db) -> dict:
    kit = {}
    for k in db.query(KitRequirement).all():
        kit.setdefault(k.vehicle_category, []).append(k)
    eq = db.query(Asset).filter_by(kind="equipment").all()
    by_parent, by_home = {}, {}
    for e in eq:
        if e.parent_id:
            by_parent.setdefault(e.parent_id, []).append(e)
        if e.home_vehicle_id and e.parent_id != e.home_vehicle_id:
            by_home.setdefault(e.home_vehicle_id, []).append(e)
    out = {}
    for v in db.query(Asset).filter_by(kind="vehicle").all():
        short = []
        for k in kit.get(v.category, []):
            ok = sum(1 for e in by_parent.get(v.id, []) if e.category == k.item_category and e.status == "available")
            if ok < k.qty:
                rep = sum(1 for e in by_home.get(v.id, []) if e.category == k.item_category and e.status == "maintenance")
                short.append({"item": k.item_category, "missing": k.qty - ok, "essential": k.essential,
                              "why": f"{min(rep, k.qty - ok)} under repair" if rep else "not on board"})
        ess = [x for x in short if x["essential"]]
        out[v.id] = {"ready": not ess, "complete": not short, "shortages": short,
                     "label": "Kit complete" if not short else ("Essential kit missing: " if ess else "Kit short: ") +
                     ", ".join(f"{x['item']} ×{x['missing']}" for x in (ess or short))}
    return out


def _asset(db, aid):
    a = db.get(Asset, aid)
    if not a:
        raise HTTPException(404, "Asset not found")
    return a


@router.get("")
def list_assets(kind: str | None = None, status: str | None = None, station_id: int | None = None, category: str | None = None,
                q: str | None = None, p: int = 1, db: Session = Depends(get_db), u: User = Depends(current_user)):
    qq = db.query(Asset)
    sc = station_scope(u)
    if sc:
        qq = qq.filter(Asset.station_id == sc)
    for col, val in ((Asset.kind, kind), (Asset.status, status), (Asset.station_id, station_id), (Asset.category, category)):
        if val:
            qq = qq.filter(col == val)
    if q:
        qq = qq.filter(or_(Asset.code.ilike(f"%{q}%"), Asset.name.ilike(f"%{q}%"), Asset.registration.ilike(f"%{q}%")))
    total, items = page(qq.order_by(Asset.kind.desc(), Asset.id), p, 50)
    st = {s.id: s.name for s in db.query(Station).all()}
    preds = {x.asset_id: x for x in db.query(AssetPrediction).all()}
    rd = readiness_map(db) if kind != "equipment" else {}
    return {"total": total, "items": [{**ser(a), "station_name": st.get(a.station_id), "where": where(db, a, st) if a.kind == "equipment" else None,
                                       "kit": rd.get(a.id),
                                       "risk_level": preds[a.id].level if a.id in preds else None,
                                       "risk_30d": preds[a.id].risk_30d if a.id in preds else None} for a in items]}


@router.get("/readiness")
def readiness_list(db: Session = Depends(get_db), u: User = Depends(current_user)):
    """Appliances that are available for dispatch but short of carried kit (shown in readiness and dispatch)."""
    st = {s.id: s.name for s in db.query(Station).all()}
    rd = readiness_map(db)
    out = []
    for v in db.query(Asset).filter_by(kind="vehicle").order_by(Asset.id):
        r = rd[v.id]
        if not r["complete"]:
            out.append({"id": v.id, "code": v.code, "category": v.category, "station": st.get(v.station_id), "status": v.status, **r})
    return {"vehicles_short": len(out), "essential_short": sum(1 for x in out if not x["ready"]), "items": out}


class TransferIn(BaseModel):
    to_type: str  # vehicle|station|store|workshop
    to_vehicle_id: int | None = None
    to_station_id: int | None = None
    reason: str


@router.post("/{aid}/transfer")
def transfer(aid: int, body: TransferIn, db: Session = Depends(get_db), u: User = Depends(M)):
    """Attach, remove or transfer a carried item. The item keeps its own ID and maintenance history."""
    e = _asset(db, aid)
    if e.kind != "equipment":
        raise HTTPException(400, "Only equipment items can be attached or transferred")
    if not body.reason or len(body.reason.strip()) < 3:
        raise HTTPException(400, "Give a reason for the move")
    st = {s.id: s.name for s in db.query(Station).all()}
    src_vehicle = db.get(Asset, e.parent_id) if e.parent_id else None
    if src_vehicle and src_vehicle.status == "in_use":
        raise HTTPException(409, f"{src_vehicle.code} is deployed on an incident — move the item after the vehicle returns")
    to_v = None
    if body.to_type == "vehicle":
        to_v = db.get(Asset, body.to_vehicle_id or 0)
        if not to_v or to_v.kind != "vehicle":
            raise HTTPException(400, "Choose the destination vehicle")
        if to_v.id == e.parent_id:
            raise HTTPException(400, "The item is already on this vehicle")
        dest_station = to_v.station_id
    elif body.to_type in ("station", "store"):
        dest_station = body.to_station_id or e.station_id
    elif body.to_type == "workshop":
        dest_station = db.query(Station).filter_by(is_hq=True).first().id
    else:
        raise HTTPException(400, "Unknown destination")
    for sid in {e.station_id, dest_station}:
        if not can_update_station(u, sid):
            raise HTTPException(403, f"Your role can only move items at your own station; {st.get(sid)} needs a stores or zonal officer")
    frm = where(db, e, st)
    action = ("attach" if not src_vehicle else "transfer") if to_v else ("to_workshop" if body.to_type == "workshop" else "remove")
    e.location_type, e.parent_id, e.station_id = body.to_type, (to_v.id if to_v else None), dest_station
    if to_v:
        e.home_vehicle_id = to_v.id
        if e.status == "maintenance":
            raise HTTPException(409, "This item is under repair; close its work order before putting it on a vehicle")
    if body.to_type == "workshop":
        e.status = "maintenance"
        db.add(WorkOrder(asset_id=e.id, source="manual", title=f"{e.category} sent to Central Workshop", notes=body.reason))
    to = where(db, e, st)
    db.add(AssetTransfer(asset_id=e.id, action=action, from_label=frm, to_label=to, from_vehicle_id=src_vehicle.id if src_vehicle else None,
                         to_vehicle_id=to_v.id if to_v else None, from_station_id=src_vehicle.station_id if src_vehicle else None,
                         to_station_id=dest_station, reason=body.reason.strip(), by_user=u.username))
    audit(db, u, action, "asset", e.id, frm=frm, to=to, reason=body.reason)
    for v in (src_vehicle, to_v):
        if v:
            r = readiness(db, v)
            if not r["ready"]:
                notify(db, f"{v.code} essential kit missing", r["label"], "warning", "M4", station_id=v.station_id)
    db.commit()
    return {"asset": ser(e), "from": frm, "to": to, "action": action}


@router.get("/stats")
def stats(db: Session = Depends(get_db), u: User = Depends(current_user)):
    by = db.query(Asset.kind, Asset.status, func.count()).group_by(Asset.kind, Asset.status).all()
    out = {}
    for k, s, n in by:
        out.setdefault(k, {})[s] = n
    cats = db.query(Asset.category, func.count()).filter(Asset.kind == "vehicle").group_by(Asset.category).all()
    return {"by_kind_status": out, "vehicle_categories": dict(cats),
            "open_work_orders": db.query(WorkOrder).filter(WorkOrder.status != "closed").count(),
            "inspections_due_30d": db.query(Inspection).filter(Inspection.next_due.between(date.today(), date.today() + timedelta(days=30))).count(),
            "high_risk_predictions": db.query(AssetPrediction).filter_by(level="high", review_status="new").count()}


@router.get("/heatmap")
def heatmap(db: Session = Depends(get_db), u: User = Depends(current_user)):
    """Resource allocation heat map by station/region (E08)."""
    rows = db.query(Asset.station_id, Asset.status, func.count()).filter(Asset.kind == "vehicle").group_by(Asset.station_id, Asset.status).all()
    data = {}
    for sid, stt, n in rows:
        data.setdefault(sid, {"available": 0, "in_use": 0, "maintenance": 0})[stt] = n
    out = []
    for s in db.query(Station).order_by(Station.id):
        d = data.get(s.id, {"available": 0, "in_use": 0, "maintenance": 0})
        tot = sum(d.values())
        out.append({"station_id": s.id, "station": s.name, "code": s.code, "lat": s.lat, "lon": s.lon, "zone_id": s.zone_id,
                    **d, "total": tot, "availability_pct": round(100 * d["available"] / tot, 0) if tot else 0})
    return out


@router.get("/predictions")
def predictions(db: Session = Depends(get_db), u: User = Depends(current_user)):
    st = {s.id: s.name for s in db.query(Station).all()}
    rows = db.query(AssetPrediction, Asset).join(Asset, Asset.id == AssetPrediction.asset_id).order_by(AssetPrediction.risk_30d.desc()).all()
    return {"model": _last_training or {"model_version": pdm.MODEL_VERSION},
            "items": [{**ser(p), "plain": pdm.plain(p, a), "asset": {"id": a.id, "code": a.code, "category": a.category, "registration": a.registration,
                                           "station": st.get(a.station_id), "year": a.year, "status": a.status}} for p, a in rows]}


@router.post("/predictions/retrain")
def retrain(db: Session = Depends(get_db), u: User = Depends(M)):
    global _last_training
    _last_training = pdm.train_and_predict(db, user=u.username)
    audit(db, u, "retrain", "pdm_model", None, **{k: v for k, v in _last_training.items() if k != "method"})
    db.commit()
    return _last_training


class Review(BaseModel):
    action: str  # schedule|dismiss
    note: str | None = None


@router.post("/predictions/{pid}/review")
def review(pid: int, body: Review, db: Session = Depends(get_db), u: User = Depends(M)):
    p = db.get(AssetPrediction, pid)
    if not p:
        raise HTTPException(404)
    p.review_status, p.reviewed_by = ("scheduled" if body.action == "schedule" else "dismissed"), u.username
    if body.action == "schedule":
        db.add(WorkOrder(asset_id=p.asset_id, source="ai", title=f"AI-predicted maintenance: inspect {p.likely_system or 'vehicle'}",
                         notes=body.note or f"Predicted 30-day breakdown risk {p.risk_30d:.0%}. Factors: " +
                         ", ".join(f['factor'] for f in (p.factors or []))))
    audit(db, u, "pdm_review", "asset_prediction", pid, action=body.action)
    db.commit()
    return ser(p)


@router.get("/work-orders")
def work_orders(status: str | None = None, db: Session = Depends(get_db), u: User = Depends(current_user)):
    q = db.query(WorkOrder)
    if status == "open":
        q = q.filter(WorkOrder.status != "closed")
    return [{**ser(w), "asset_code": w.asset.code, "asset_category": w.asset.category, "station": w.asset.station.name}
            for w in q.order_by(WorkOrder.id.desc()).limit(200)]


class WOIn(BaseModel):
    asset_id: int
    title: str
    notes: str | None = None
    source: str = "manual"
    take_out_of_service: bool = True


@router.post("/work-orders")
def create_wo(body: WOIn, db: Session = Depends(get_db), u: User = Depends(current_user)):
    a = _asset(db, body.asset_id)
    if a.status == "in_use" and body.take_out_of_service:
        raise HTTPException(409, "Asset is deployed on an incident; raise the work order after it is released")
    w = WorkOrder(asset_id=a.id, title=body.title, notes=body.notes, source=body.source)
    if body.take_out_of_service:
        a.status = "maintenance"
        notify(db, f"{a.code} taken out of service", body.title, "warning", "M4", station_id=a.station_id)
    db.add(w)
    audit(db, u, "create", "work_order", a.id, title=body.title)
    db.commit()
    return ser(w)


class WOClose(BaseModel):
    status: str  # in_progress|closed
    notes: str | None = None
    cost: float = 0
    system: str = "engine"


@router.post("/work-orders/{wid}")
def update_wo(wid: int, body: WOClose, db: Session = Depends(get_db), u: User = Depends(M)):
    w = db.get(WorkOrder, wid)
    if not w:
        raise HTTPException(404)
    w.status = body.status
    if body.notes:
        w.notes = (w.notes or "") + f"\n[{u.username}] {body.notes}"
    if body.status == "closed":
        w.closed_at, w.return_approved_by = datetime.utcnow(), u.username
        w.asset.status = "available"
        db.add(MaintenanceRecord(asset_id=w.asset_id, day=date.today(), kind="repair" if w.source != "manual" else "breakdown",
                                 system=body.system, description=w.title, cost=body.cost,
                                 downtime_days=max(0, (datetime.utcnow() - w.opened_at).days)))
        notify(db, f"{w.asset.code} returned to service", w.title, "info", "M4", station_id=w.asset.station_id)
    audit(db, u, "update", "work_order", wid, status=body.status)
    db.commit()
    return ser(w)


@router.get("/procurement")
def procurement(db: Session = Depends(get_db), u: User = Depends(current_user)):
    st = {s.id: s.name for s in db.query(Station).all()}
    return [{**ser(p), "station": st.get(p.station_id)} for p in db.query(ProcurementRequest).order_by(ProcurementRequest.id.desc())]


class ProcIn(BaseModel):
    item: str
    qty: int
    est_cost: float
    station_id: int | None = None


@router.post("/procurement")
def create_proc(body: ProcIn, db: Session = Depends(get_db), u: User = Depends(current_user)):
    n = db.query(ProcurementRequest).count() + 101
    pr = ProcurementRequest(ref=f"GFS/PROC/{date.today().year}/{n}", **body.model_dump(),
                            history=[{"status": "indent", "on": date.today().isoformat(), "by": u.username}])
    db.add(pr)
    audit(db, u, "create", "procurement", None, item=body.item)
    db.commit()
    return ser(pr)


@router.post("/procurement/{pid}/advance")
def advance(pid: int, db: Session = Depends(get_db), u: User = Depends(M)):
    pr = db.get(ProcurementRequest, pid)
    if not pr:
        raise HTTPException(404)
    i = PROC_FLOW.index(pr.status)
    if i == len(PROC_FLOW) - 1:
        raise HTTPException(400, "Already received")
    pr.status = PROC_FLOW[i + 1]
    pr.history = list(pr.history or []) + [{"status": pr.status, "on": date.today().isoformat(), "by": u.username}]
    audit(db, u, "advance", "procurement", pid, status=pr.status)
    db.commit()
    return ser(pr)


class InspIn(BaseModel):
    asset_id: int
    result: str
    checklist: dict
    notes: str | None = None


@router.post("/inspections")
def inspect_asset(body: InspIn, db: Session = Depends(get_db), u: User = Depends(current_user)):
    a = _asset(db, body.asset_id)
    i = Inspection(asset_id=a.id, day=date.today(), inspector=u.full_name, result=body.result, checklist=body.checklist,
                   notes=body.notes, next_due=date.today() + timedelta(days=180))
    db.add(i)
    if body.result == "fail" and a.status != "in_use":
        a.status = "maintenance"
        failed = [k for k, v in body.checklist.items() if not v]
        db.add(WorkOrder(asset_id=a.id, source="inspection", title=f"Inspection failed: {', '.join(failed) or 'see notes'}", notes=body.notes))
        notify(db, f"{a.code} failed inspection", ", ".join(failed), "warning", "M4", station_id=a.station_id)
    audit(db, u, "inspect", "asset", a.id, result=body.result)
    db.commit()
    return ser(i)


@router.get("/{aid}")
def asset(aid: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    a = _asset(db, aid)
    pred = db.query(AssetPrediction).filter_by(asset_id=aid).first()
    st = {s.id: s.name for s in db.query(Station).all()}
    extra = {}
    if a.kind == "vehicle":
        extra["kit"] = readiness(db, a)
        extra["carried"] = [{**ser(e), "where": where(db, e, st)} for e in db.query(Asset).filter_by(parent_id=a.id).order_by(Asset.category)]
        extra["away"] = [{**ser(e), "where": where(db, e, st)} for e in db.query(Asset).filter(Asset.home_vehicle_id == a.id, or_(Asset.parent_id.is_(None), Asset.parent_id != a.id))]
    else:
        extra["where"] = where(db, a, st)
        extra["holder"] = ser(db.get(Asset, a.parent_id)) if a.parent_id else None
    extra["transfers"] = [ser(t) for t in db.query(AssetTransfer).filter_by(asset_id=aid).order_by(AssetTransfer.ts.desc())]
    extra["can_update"] = can_update_station(u, a.station_id)
    return {**ser(a), **extra, "station_name": a.station.name, "prediction": {**ser(pred), "plain": pdm.plain(pred, a)} if pred else None,
            "maintenance": [ser(m) for m in db.query(MaintenanceRecord).filter_by(asset_id=aid).order_by(MaintenanceRecord.day.desc()).limit(60)],
            "inspections": [ser(i) for i in db.query(Inspection).filter_by(asset_id=aid).order_by(Inspection.day.desc())],
            "work_orders": [ser(w) for w in db.query(WorkOrder).filter_by(asset_id=aid).order_by(WorkOrder.id.desc())]}
