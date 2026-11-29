"""M4 Equipment, Assets & AI Predictive Maintenance (RFP E01–E08)."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..ai import pdm
from ..db import get_db
from ..models import Asset, AssetPrediction, Inspection, MaintenanceRecord, ProcurementRequest, Station, User, WorkOrder
from ..security import audit, current_user, notify, require_module, station_scope
from ..util import page, ser

router = APIRouter(prefix="/api/assets", tags=["M4 assets"])
M = require_module("M4")
PROC_FLOW = ["indent", "approved", "ordered", "delivered", "received"]
_last_training: dict = {}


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
    return {"total": total, "items": [{**ser(a), "station_name": st.get(a.station_id),
                                       "risk_level": preds[a.id].level if a.id in preds else None,
                                       "risk_30d": preds[a.id].risk_30d if a.id in preds else None} for a in items]}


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
    return {**ser(a), "station_name": a.station.name, "prediction": {**ser(pred), "plain": pdm.plain(pred, a)} if pred else None,
            "maintenance": [ser(m) for m in db.query(MaintenanceRecord).filter_by(asset_id=aid).order_by(MaintenanceRecord.day.desc()).limit(60)],
            "inspections": [ser(i) for i in db.query(Inspection).filter_by(asset_id=aid).order_by(Inspection.day.desc())],
            "work_orders": [ser(w) for w in db.query(WorkOrder).filter_by(asset_id=aid).order_by(WorkOrder.id.desc())]}
