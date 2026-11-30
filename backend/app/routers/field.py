"""M6 Field mobile app API (RFP A09, S03, I03, I05, I08) — the mobile face of M3, M4, M5."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Asset, Deployment, Employee, Incident, LeaveRequest, Station, User
from ..security import current_user
from ..util import ser

router = APIRouter(prefix="/api/field", tags=["M6 field mobile"])
ACTIVE = ("received", "dispatched", "en_route", "on_scene", "under_control")


@router.get("/home")
def home(station_id: int | None = None, db: Session = Depends(get_db), u: User = Depends(current_user)):
    sid = u.station_id
    st = db.get(Station, sid) if sid else None
    if u.role in ("admin", "director", "zonal_officer") and (station_id or not st or st.is_hq):
        sid = station_id or db.query(Station).filter_by(code="PNJ").first().id  # preview a live station from HQ
        st = db.get(Station, sid)
    if not st:
        raise HTTPException(400, "User has no station")
    emp = db.get(Employee, u.employee_id) if u.employee_id else None
    incs = db.query(Incident).filter(Incident.status.in_(ACTIVE)).all()
    mine = []
    for i in incs:
        deps = db.query(Deployment).filter_by(incident_id=i.id, released_at=None).all()
        ours = [d for d in deps if d.asset.station_id == sid]
        if i.station_id == sid or ours:
            from .incidents import _dep
            stn = {x.id: x.name for x in db.query(Station).all()}
            mine.append({**ser(i), "our_appliances": [d.asset.code for d in ours], "acknowledged": all(d.acknowledged_at for d in ours),
                         "our_deployments": [_dep(d, stn) for d in ours]})
    assets = db.query(Asset).filter_by(station_id=sid, kind="vehicle").all()
    crew = db.query(Employee).filter_by(station_id=sid).all()
    leave = db.query(LeaveRequest).filter_by(employee_id=u.employee_id).order_by(LeaveRequest.id.desc()).limit(5).all() if u.employee_id else []
    return {"station": ser(st), "employee": ser(emp), "incidents": mine,
            "appliances": [ser(a) for a in assets],
            "crew": {"on_duty": sum(e.duty_status == "on_duty" for e in crew), "total": len(crew)},
            "leave": [ser(l) for l in leave]}


@router.post("/incidents/{iid}/ack")
def ack(iid: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    from datetime import datetime
    from ..models import IncidentEvent
    n = 0
    for d in db.query(Deployment).filter_by(incident_id=iid, released_at=None):
        if (d.asset.station_id == u.station_id or u.role in ("admin", "director", "zonal_officer")) and not d.acknowledged_at:
            d.acknowledged_at = datetime.utcnow()
            d.updates = list(d.updates or []) + [{"status": "acknowledged", "ts": d.acknowledged_at.isoformat(), "by": u.username, "channel": "app"}]
            inc = db.get(Incident, iid)
            inc.acknowledged_at = inc.acknowledged_at or d.acknowledged_at
            n += 1
    db.add(IncidentEvent(incident_id=iid, kind="status", text=f"Dispatch acknowledged by {u.full_name} (mobile)", by_user=u.username))
    db.commit()
    return {"acknowledged": n}
