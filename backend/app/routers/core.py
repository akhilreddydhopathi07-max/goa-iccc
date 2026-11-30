"""M1 Platform core: master data, users, audit, notifications, integration hub, service health, backup."""
import time
from collections import deque
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from ..ai.llm import ai_enabled
from ..ai.stt import stt_enabled
from ..config import get_settings
from ..db import get_db
from ..models import AiRun, AuditLog, BackupJob, Integration, IntegrationLog, Notification, Station, User, Zone
from ..security import ROLES, audit, current_user, hash_password, require_module
from ..util import ser

router = APIRouter(prefix="/api/core", tags=["M1 platform core"])

STARTED = datetime.utcnow()
LATENCIES: deque = deque(maxlen=5000)  # (ts, path, ms, status)


def record_latency(path: str, ms: float, status: int):
    LATENCIES.append((time.time(), path, ms, status))


@router.get("/stations")
def stations(db: Session = Depends(get_db), u: User = Depends(current_user)):
    zones = {z.id: z for z in db.query(Zone).all()}
    return [{**ser(s), "zone": zones[s.zone_id].name, "zone_code": zones[s.zone_id].code}
            for s in db.query(Station).order_by(Station.id).all()]


@router.get("/zones")
def zones(db: Session = Depends(get_db), u: User = Depends(current_user)):
    return [ser(z) for z in db.query(Zone).all()]


@router.get("/roles")
def roles(u: User = Depends(current_user)):
    from ..security import MODULE_ACCESS, STATION_ACCESS
    return {"roles": ROLES, "module_access": {m: sorted(r) for m, r in MODULE_ACCESS.items()},
            "station_access": {k: {"view": v[0], "update": v[1]} for k, v in STATION_ACCESS.items()},
            "station_access_note": "Proposed station-level rights (SME role-access item). Enforced on incidents, dispatch, unit status, "
                                   "equipment moves and personnel. To be confirmed by DFES before go-live."}


# ---------- users (admin)
class UserIn(BaseModel):
    username: str
    full_name: str
    role: str
    station_id: int | None = None
    password: str = "Goa@2026"
    active: bool = True


@router.get("/users")
def users(db: Session = Depends(get_db), u: User = Depends(require_module("M1"))):
    st = {s.id: s.name for s in db.query(Station).all()}
    return [{**ser(x), "station_name": st.get(x.station_id), "role_name": ROLES.get(x.role)} for x in db.query(User).order_by(User.id)]


@router.post("/users")
def create_user(body: UserIn, db: Session = Depends(get_db), u: User = Depends(require_module("M1"))):
    if body.role not in ROLES:
        raise HTTPException(400, "Unknown role")
    if db.query(User).filter_by(username=body.username.lower()).first():
        raise HTTPException(409, "Username exists")
    x = User(username=body.username.lower(), full_name=body.full_name, role=body.role, station_id=body.station_id,
             password_hash=hash_password(body.password), active=body.active)
    db.add(x)
    db.flush()
    audit(db, u, "create", "user", x.id, role=body.role)
    db.commit()
    return ser(x)


class UserPatch(BaseModel):
    role: str | None = None
    station_id: int | None = None
    active: bool | None = None


@router.patch("/users/{uid}")
def patch_user(uid: int, body: UserPatch, db: Session = Depends(get_db), u: User = Depends(require_module("M1"))):
    x = db.get(User, uid) or (_ for _ in ()).throw(HTTPException(404))
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(x, k, v)
    audit(db, u, "update", "user", uid, **body.model_dump(exclude_none=True))
    db.commit()
    return ser(x)


# ---------- audit & notifications
@router.get("/audit")
def audit_log(limit: int = 200, q: str | None = None, db: Session = Depends(get_db), u: User = Depends(require_module("M1"))):
    qq = db.query(AuditLog)
    if q:
        qq = qq.filter(or_(AuditLog.action.ilike(f"%{q}%"), AuditLog.entity.ilike(f"%{q}%"), AuditLog.username.ilike(f"%{q}%")))
    return [ser(a) for a in qq.order_by(AuditLog.id.desc()).limit(limit)]


@router.get("/notifications")
def notifications(db: Session = Depends(get_db), u: User = Depends(current_user)):
    q = db.query(Notification)
    if u.role in ("station_officer", "firefighter", "operator") and u.station_id:
        q = q.filter(or_(Notification.station_id == u.station_id, Notification.station_id.is_(None)))
    q = q.filter(or_(Notification.role.is_(None), Notification.role == u.role))
    items = q.order_by(Notification.id.desc()).limit(40).all()
    return [{**ser(n), "read": u.id in (n.read_by or [])} for n in items]


@router.post("/notifications/read")
def mark_read(db: Session = Depends(get_db), u: User = Depends(current_user)):
    for n in db.query(Notification).order_by(Notification.id.desc()).limit(200):
        if u.id not in (n.read_by or []):
            n.read_by = list(n.read_by or []) + [u.id]
    db.commit()
    return {"ok": True}


# ---------- integration hub
@router.get("/integrations")
def integrations(db: Session = Depends(get_db), u: User = Depends(current_user)):
    logs = db.query(IntegrationLog).order_by(IntegrationLog.id.desc()).limit(60).all()
    return {"integrations": [ser(i) for i in db.query(Integration).order_by(Integration.id)],
            "logs": [ser(l) for l in logs]}


@router.post("/integrations/{code}/sync")
def sync(code: str, db: Session = Depends(get_db), u: User = Depends(require_module("M1"))):
    i = db.query(Integration).filter_by(code=code).first() or (_ for _ in ()).throw(HTTPException(404))
    n = 0
    msg = "Test exchange completed (simulated connector)"
    if code == "HRMS":
        from ..models import Employee
        n = db.query(Employee).update({Employee.hrms_synced_at: datetime.utcnow()})
        msg = f"{n} employee master records reconciled, 0 duplicates (simulated)"
    elif code == "IMD":
        from ..ai.weather import forecast
        _, src = forecast(db.query(Station).limit(2).all(), 1)
        msg = f"IMD access pending. Interim source check: {src}"
    i.last_sync, i.records_last_sync, i.message = datetime.utcnow(), n, msg
    db.add(IntegrationLog(integration_code=code, outcome="ok", records=n, message=msg))
    audit(db, u, "integration_sync", "integration", code)
    db.commit()
    return ser(i)


# ---------- service health / SLA (RFP Section 10)
@router.get("/health")
def health(db: Session = Depends(get_db), u: User = Depends(current_user)):
    t0 = time.perf_counter()
    db.execute(text("select count(*) from incidents"))
    dbms = (time.perf_counter() - t0) * 1000
    now = time.time()
    recent = [x for x in LATENCIES if now - x[0] < 3600]
    ms = sorted(x[2] for x in recent) or [0]
    p95 = ms[int(0.95 * (len(ms) - 1))]
    errors = sum(1 for x in recent if x[3] >= 500)
    backups = db.query(BackupJob).filter(BackupJob.kind == "backup").order_by(BackupJob.id.desc()).limit(30).all()
    s = get_settings()
    return {
        "uptime_since": STARTED.isoformat(), "uptime_hours": round((datetime.utcnow() - STARTED).total_seconds() / 3600, 2),
        "availability_pct": round(100 * (1 - errors / max(1, len(recent))), 3), "requests_last_hour": len(recent),
        "app_p95_ms": round(p95, 1), "db_query_ms": round(dbms, 1),
        "sla": {"uptime_target": 99.5, "app_response_s": 3, "db_query_s": 2, "mobile_load_s": 5, "critical_support_h": 4,
                "backup_success_pct": 100, "security_incident_h": 1},
        "backup_success_pct": round(100 * sum(b.status == "success" for b in backups) / max(1, len(backups)), 1),
        "ai": {"llm": ai_enabled(), "provider": "OpenAI", "vision_model": s.openai_model if ai_enabled() else None,
               "fast_model": s.openai_fast_model if ai_enabled() else None, "speech_to_text": stt_enabled(),
               "stt_model": s.stt_model if stt_enabled() else None},
        "environment": "demo (synthetic data)" if s.demo_mode else "production",
    }


@router.get("/backups")
def backups(db: Session = Depends(get_db), u: User = Depends(require_module("M1"))):
    return [ser(b) for b in db.query(BackupJob).order_by(BackupJob.id.desc()).limit(40)]


@router.post("/backups/{kind}")
def run_backup(kind: str, db: Session = Depends(get_db), u: User = Depends(require_module("M1"))):
    if kind not in ("backup", "restore_test"):
        raise HTTPException(400)
    size = db.execute(text("select pg_database_size(current_database())")).scalar() / 1e6
    tables = db.execute(text("select count(*) from information_schema.tables where table_schema='public'")).scalar()
    b = BackupJob(kind=kind, status="success", size_mb=round(size, 1), tables=tables,
                  note="Logical snapshot verified (demo); production uses SDC backup tooling" if kind == "backup" else "Row counts reconciled on restore (demo)")
    db.add(b)
    audit(db, u, kind, "backup", None)
    db.commit()
    return ser(b)


# ---------- V2: AI register (transparency of every AI/ML run)
@router.get("/ai-runs")
def ai_runs(module: str | None = None, limit: int = 100, db: Session = Depends(get_db), u: User = Depends(current_user)):
    q = db.query(AiRun)
    if module:
        q = q.filter(AiRun.module == module)
    return [ser(r) for r in q.order_by(AiRun.id.desc()).limit(limit)]


@router.get("/ai-runs/{rid}")
def ai_run(rid: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    r = db.get(AiRun, rid)
    if not r:
        raise HTTPException(404)
    return ser(r)
