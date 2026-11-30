"""M3 Personnel Management (RFP P01–P08)."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Attendance, DutyEvent, Employee, Integration, IntegrationLog, LeaveRequest, Station, TrainingRecord, User
from ..security import audit, current_user, require_module, personnel_scope
from ..util import page, ser

router = APIRouter(prefix="/api/personnel", tags=["M3 personnel"])
M = require_module("M3")
STATUSES = ("on_duty", "off_duty", "under_training", "on_leave")


def _emp(db, eid):
    e = db.get(Employee, eid)
    if not e:
        raise HTTPException(404, "Employee not found")
    return e


@router.get("/employees")
def employees(q: str | None = None, station_id: int | None = None, rank: str | None = None, status: str | None = None,
              p: int = 1, db: Session = Depends(get_db), u: User = Depends(M)):
    qq = db.query(Employee)
    sc = personnel_scope(u)
    if sc:
        qq = qq.filter(Employee.station_id == sc)
    if station_id:
        qq = qq.filter(Employee.station_id == station_id)
    if rank:
        qq = qq.filter(Employee.rank == rank)
    if status:
        qq = qq.filter(Employee.duty_status == status)
    if q:
        qq = qq.filter(or_(Employee.name.ilike(f"%{q}%"), Employee.emp_code.ilike(f"%{q}%")))
    total, items = page(qq.order_by(Employee.station_id, Employee.id), p, 40)
    st = {s.id: s.name for s in db.query(Station).all()}
    return {"total": total, "items": [{**ser(e), "station_name": st.get(e.station_id)} for e in items]}


@router.get("/employees/{eid}")
def employee(eid: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    e = _emp(db, eid)
    return {**ser(e), "station_name": e.station.name,
            "training": [ser(t) for t in db.query(TrainingRecord).filter_by(employee_id=eid).order_by(TrainingRecord.held_on.desc())],
            "leave": [ser(l) for l in db.query(LeaveRequest).filter_by(employee_id=eid).order_by(LeaveRequest.id.desc())],
            "duty_events": [ser(d) for d in db.query(DutyEvent).filter_by(employee_id=eid).order_by(DutyEvent.id.desc()).limit(20)],
            "attendance": [ser(a) for a in db.query(Attendance).filter_by(employee_id=eid).order_by(Attendance.day.desc()).limit(14)]}


class DutyIn(BaseModel):
    status: str


@router.post("/employees/{eid}/duty")
def set_duty(eid: int, body: DutyIn, db: Session = Depends(get_db), u: User = Depends(current_user)):
    if body.status not in STATUSES:
        raise HTTPException(400, "Invalid status")
    e = _emp(db, eid)
    if u.role not in ("admin", "hr", "station_officer", "zonal_officer", "director") and u.employee_id != eid:
        raise HTTPException(403)
    e.duty_status = body.status
    db.add(DutyEvent(employee_id=eid, status=body.status, by_user=u.username))
    if body.status == "on_duty":
        today = date.today()
        if not db.query(Attendance).filter_by(employee_id=eid, day=today).first():
            db.add(Attendance(employee_id=eid, day=today, check_in=datetime.utcnow(), method="mobile" if u.role == "firefighter" else "web"))
    elif body.status == "off_duty":
        a = db.query(Attendance).filter_by(employee_id=eid, day=date.today()).first()
        if a and not a.check_out:
            a.check_out = datetime.utcnow()
    audit(db, u, "duty_status", "employee", eid, status=body.status)
    db.commit()
    return ser(e)


@router.get("/roster")
def roster(db: Session = Depends(get_db), u: User = Depends(current_user)):
    """Real-time crew availability by station (P05) — also feeds M5 dispatch and M7."""
    rows = db.query(Employee.station_id, Employee.duty_status, func.count()).group_by(Employee.station_id, Employee.duty_status).all()
    st = db.query(Station).order_by(Station.id).all()
    out = {s.id: {"station_id": s.id, "station": s.name, "code": s.code, **{k: 0 for k in STATUSES}} for s in st}
    for sid, stt, n in rows:
        out[sid][stt] = n
    for v in out.values():
        v["strength"] = sum(v[k] for k in STATUSES)
    return list(out.values())


@router.get("/stats")
def stats(db: Session = Depends(get_db), u: User = Depends(M)):
    today = date.today()
    by_rank = dict(db.query(Employee.rank, func.count()).group_by(Employee.rank).all())
    drills = db.query(TrainingRecord).filter(TrainingRecord.kind == "drill", TrainingRecord.held_on >= today - timedelta(days=365))
    n_emp = db.query(Employee).count()
    drilled = drills.with_entities(func.count(func.distinct(TrainingRecord.employee_id))).scalar()
    avg = db.query(func.avg(TrainingRecord.score)).filter(TrainingRecord.held_on >= today - timedelta(days=365)).scalar()
    expiring = db.query(TrainingRecord).filter(TrainingRecord.valid_until.between(today, today + timedelta(days=60))).count()
    expired = db.query(TrainingRecord).filter(TrainingRecord.valid_until < today).count()
    pending = db.query(LeaveRequest).filter_by(status="pending").count()
    by_course = db.query(TrainingRecord.course, func.count(), func.avg(TrainingRecord.score)).filter(
        TrainingRecord.held_on >= today - timedelta(days=365)).group_by(TrainingRecord.course).all()
    hr = db.query(Integration).filter_by(code="HRMS").first()
    return {"employees": n_emp, "sanctioned_strength": 1106, "by_rank": by_rank,
            "drill_completion_pct": round(100 * drilled / max(1, n_emp), 1), "avg_assessment_score": round(avg or 0, 1),
            "certs_expiring_60d": expiring, "certs_expired": expired, "leave_pending": pending,
            "by_course": [{"course": c, "sessions": n, "avg_score": round(s or 0, 1)} for c, n, s in by_course],
            "hrms": ser(hr)}


# ---------- leave
@router.get("/leave")
def leave(status: str | None = None, db: Session = Depends(get_db), u: User = Depends(current_user)):
    q = db.query(LeaveRequest)
    if status:
        q = q.filter_by(status=status)
    if u.role == "firefighter":
        q = q.filter_by(employee_id=u.employee_id)
    elif personnel_scope(u):
        q = q.join(Employee).filter(Employee.station_id == personnel_scope(u))
    return [{**ser(l), "employee_name": l.employee.name, "rank": l.employee.rank, "station": l.employee.station.name}
            for l in q.order_by(LeaveRequest.id.desc()).limit(200)]


class LeaveIn(BaseModel):
    employee_id: int | None = None
    leave_type: str
    start: date
    end: date
    reason: str | None = None


@router.post("/leave")
def apply_leave(body: LeaveIn, db: Session = Depends(get_db), u: User = Depends(current_user)):
    eid = body.employee_id or u.employee_id
    if not eid:
        raise HTTPException(400, "employee_id required")
    if body.end < body.start:
        raise HTTPException(400, "End date before start date")
    overlap = db.query(LeaveRequest).filter(LeaveRequest.employee_id == eid, LeaveRequest.status != "rejected",
                                            LeaveRequest.start <= body.end, LeaveRequest.end >= body.start).first()
    if overlap:
        raise HTTPException(409, "Overlaps an existing leave request")
    l = LeaveRequest(employee_id=eid, leave_type=body.leave_type, start=body.start, end=body.end, reason=body.reason)
    db.add(l)
    audit(db, u, "apply", "leave", eid)
    db.commit()
    return ser(l)


class Decision(BaseModel):
    decision: str  # approved|rejected


@router.post("/leave/{lid}/decide")
def decide(lid: int, body: Decision, db: Session = Depends(get_db), u: User = Depends(M)):
    l = db.get(LeaveRequest, lid)
    if not l:
        raise HTTPException(404)
    if body.decision not in ("approved", "rejected"):
        raise HTTPException(400)
    l.status, l.approver = body.decision, u.username
    if body.decision == "approved" and l.start <= date.today() <= l.end:
        l.employee.duty_status = "on_leave"
        db.add(DutyEvent(employee_id=l.employee_id, status="on_leave", by_user=u.username))
    audit(db, u, body.decision, "leave", lid)
    db.commit()
    return ser(l)


# ---------- training
class TrainingIn(BaseModel):
    employee_ids: list[int]
    course: str
    kind: str
    held_on: date
    score: float | None = None
    valid_until: date | None = None


@router.post("/training")
def add_training(body: TrainingIn, db: Session = Depends(get_db), u: User = Depends(M)):
    for eid in body.employee_ids:
        db.add(TrainingRecord(employee_id=eid, course=body.course, kind=body.kind, held_on=body.held_on, score=body.score,
                              passed=(body.score or 100) >= 60, valid_until=body.valid_until))
    audit(db, u, "record_training", "training", None, course=body.course, n=len(body.employee_ids))
    db.commit()
    return {"recorded": len(body.employee_ids)}


@router.post("/hrms/sync")
def hrms_sync(db: Session = Depends(get_db), u: User = Depends(M)):
    n = db.query(Employee).update({Employee.hrms_synced_at: datetime.utcnow()})
    i = db.query(Integration).filter_by(code="HRMS").first()
    i.last_sync, i.records_last_sync = datetime.utcnow(), n
    i.message = f"{n} records reconciled; 0 new, 0 conflicts (simulated connector)"
    db.add(IntegrationLog(integration_code="HRMS", outcome="ok", records=n, message=i.message))
    audit(db, u, "hrms_sync", "integration", "HRMS")
    db.commit()
    return {"reconciled": n, "message": i.message}
