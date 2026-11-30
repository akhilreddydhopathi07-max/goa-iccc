from datetime import datetime, timedelta

import bcrypt
import pyotp
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AuditLog, Notification, User

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

ROLES = {
    "admin": "System administrator",
    "director": "Director, DFES",
    "zonal_officer": "Zonal officer (DO / Dy. Director)",
    "station_officer": "Station Fire Officer",
    "operator": "Control room / Watch room operator",
    "hr": "HR & Establishment",
    "stores": "Stores & Workshop",
    "noc_officer": "Designated officer, Fire Prevention (NOC)",
    "analyst": "Analyst / Planning",
    "firefighter": "Field crew",
}

# which roles may use which module (M1..M9)
MODULE_ACCESS = {
    "M1": {"admin"},
    "M2": {"admin", "director", "hr", "stores", "noc_officer", "station_officer", "zonal_officer"},
    "M3": {"admin", "director", "hr", "zonal_officer", "station_officer"},
    "M4": {"admin", "director", "stores", "zonal_officer", "station_officer"},
    "M5": {"admin", "director", "zonal_officer", "station_officer", "operator"},
    "M6": {"admin", "station_officer", "firefighter", "zonal_officer"},
    "M7": {"admin", "director", "zonal_officer", "station_officer", "analyst", "operator"},
    "M8": {"admin", "director", "noc_officer"},
    "M9": {"admin", "director", "zonal_officer", "analyst", "station_officer"},
}


def hash_password(p: str) -> str:
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()


def verify_password(p: str, h: str) -> bool:
    try:
        return bcrypt.checkpw(p.encode(), h.encode())
    except ValueError:
        return False


def make_token(user: User, scope: str = "access", minutes: int | None = None) -> str:
    s = get_settings()
    exp = datetime.utcnow() + timedelta(minutes=minutes or s.jwt_minutes)
    return jwt.encode({"sub": str(user.id), "role": user.role, "scope": scope, "exp": exp}, s.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])


def current_user(token: str | None = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = decode_token(token)
    except JWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    if payload.get("scope") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "MFA verification required")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User inactive")
    return user


def require_module(module: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in MODULE_ACCESS[module]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Role '{user.role}' has no access to {module}")
        return user
    return dep


def require_roles(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles and user.role != "admin":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not permitted for your role")
        return user
    return dep


def station_scope(user: User) -> int | None:
    """Station-level roles only see their station; zone/HQ roles see more."""
    if user.role in ("firefighter",) and user.station_id:
        return user.station_id
    if user.role == "operator" and user.station_id and not _is_hq_user(user):
        return user.station_id
    return None


# V2.1 (SME role-access item): which stations each role may VIEW and UPDATE. Proposed; to be confirmed by DFES.
STATION_ACCESS = {
    "admin": ("All stations", "All stations"),
    "director": ("All stations", "All stations"),
    "zonal_officer": ("All stations", "Stations in own zone"),
    "station_officer": ("All stations (read-only outside own station)", "Own station only"),
    "operator": ("All stations (HQ Control Room) / own station (station Watch Room)", "All stations (HQ) / own station (Watch Room)"),
    "stores": ("All stations — equipment and fleet", "Equipment moves and work orders at all stations"),
    "hr": ("All stations — personnel", "Personnel records only"),
    "noc_officer": ("NOC applications — all areas", "NOC applications only"),
    "analyst": ("All stations", "None (read-only)"),
    "firefighter": ("Own station and own calls", "Own calls and duty status"),
}


def _is_hq_user(user: User) -> bool:
    return bool(user.station and user.station.is_hq)


def can_update_station(user: User, station_id: int | None) -> bool:
    """Update rights by station: own station for station roles, own zone for zonal officers, all for HQ roles."""
    if user.role in ("admin", "director", "stores"):
        return True
    if user.role in ("analyst", "hr", "noc_officer"):
        return False
    if _is_hq_user(user):
        return True
    if user.role == "zonal_officer":
        if station_id is None:
            return True
        from .models import Station
        from .db import SessionLocal
        with SessionLocal() as db:
            st = db.get(Station, station_id)
            return bool(st and st.zone_id == user.zone_id)
    return station_id is not None and station_id == user.station_id


def personnel_scope(user: User) -> int | None:
    """Personnel data stays station-scoped for station roles (privacy)."""
    if user.role in ("station_officer", "firefighter", "operator") and user.station_id and not _is_hq_user(user):
        return user.station_id
    return None


def audit(db: Session, user: User | None, action: str, entity: str, entity_id=None, **detail):
    db.add(AuditLog(user_id=user.id if user else None, username=user.username if user else "system",
                    action=action, entity=entity, entity_id=str(entity_id) if entity_id is not None else None,
                    detail=detail or None))


def notify(db: Session, title: str, body: str = "", level: str = "info", module: str = "M1",
           station_id: int | None = None, role: str | None = None, link: str | None = None,
           channels: list | None = None):
    db.add(Notification(title=title, body=body, level=level, module=module, station_id=station_id,
                        role=role, link=link, channels=channels or ["in_app"], read_by=[]))


def totp_verify(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)
