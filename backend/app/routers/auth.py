from datetime import datetime

import pyotp
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Station, User
from ..security import MODULE_ACCESS, ROLES, audit, current_user, decode_token, make_token, totp_verify, verify_password
from ..util import ser

router = APIRouter(prefix="/api/auth", tags=["M1 auth"])


class LoginIn(BaseModel):
    username: str
    password: str


class MfaIn(BaseModel):
    mfa_token: str
    code: str


def profile(u: User, db: Session):
    st = db.get(Station, u.station_id) if u.station_id else None
    return {**ser(u), "role_name": ROLES.get(u.role), "station_name": st.name if st else None,
            "modules": sorted(m for m, roles in MODULE_ACCESS.items() if u.role in roles)}


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    u = db.query(User).filter_by(username=body.username.strip().lower()).first()
    if not u or not u.active or not verify_password(body.password, u.password_hash):
        audit(db, None, "login_failed", "user", body.username)
        db.commit()
        raise HTTPException(401, "Invalid username or password")
    if u.mfa_enabled and u.mfa_secret:
        return {"mfa_required": True, "mfa_token": make_token(u, scope="mfa", minutes=5)}
    u.last_login = datetime.utcnow()
    audit(db, u, "login", "user", u.id)
    db.commit()
    return {"access_token": make_token(u), "user": profile(u, db)}


@router.post("/mfa")
def mfa(body: MfaIn, db: Session = Depends(get_db)):
    try:
        p = decode_token(body.mfa_token)
    except Exception:
        raise HTTPException(401, "MFA session expired")
    u = db.get(User, int(p["sub"]))
    if p.get("scope") != "mfa" or not u or not totp_verify(u.mfa_secret, body.code):
        raise HTTPException(401, "Invalid verification code")
    u.last_login = datetime.utcnow()
    audit(db, u, "login_mfa", "user", u.id)
    db.commit()
    return {"access_token": make_token(u), "user": profile(u, db)}


@router.get("/me")
def me(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return profile(u, db)


class Prefs(BaseModel):
    language: str


@router.patch("/me")
def prefs(body: Prefs, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.language not in ("en", "hi", "mr", "kok"):
        raise HTTPException(400, "Unsupported language")
    u.language = body.language
    db.commit()
    return profile(u, db)


@router.post("/mfa/setup")
def mfa_setup(u: User = Depends(current_user), db: Session = Depends(get_db)):
    u.mfa_secret = pyotp.random_base32()
    db.commit()
    return {"secret": u.mfa_secret, "otpauth_uri": pyotp.TOTP(u.mfa_secret).provisioning_uri(u.username, issuer_name="Goa Agni Rakhonn")}


class Code(BaseModel):
    code: str


@router.post("/mfa/enable")
def mfa_enable(body: Code, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if not u.mfa_secret or not totp_verify(u.mfa_secret, body.code):
        raise HTTPException(400, "Code does not match — check your authenticator app")
    u.mfa_enabled = True
    audit(db, u, "mfa_enabled", "user", u.id)
    db.commit()
    return {"ok": True}


@router.get("/demo-users")
def demo_users(db: Session = Depends(get_db)):
    if not get_settings().demo_mode:
        return []
    return [{"username": u.username, "role": u.role, "role_name": ROLES[u.role], "full_name": u.full_name}
            for u in db.query(User).order_by(User.id).all()]
