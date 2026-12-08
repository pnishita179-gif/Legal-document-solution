import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import BadRequest
from app.models import PasswordResetToken, User, UserSession
from app.schemas.requests import ChangePasswordIn, ForgotIn, LoginIn, PrefsIn, RefreshIn, ResetIn
from app.schemas.serializers import iso, user_out
from app.security.auth import (create_access_token, create_refresh_token, decode_token, get_current_user, hash_password,
                               hash_reset_token, rate_limiter, verify_password)
from app.services.common import audit, send_email

router = APIRouter(prefix="/auth", tags=["auth"])


def _tokens(db, user, request):
    return {"access_token": create_access_token(user), "refresh_token": create_refresh_token(db, user, request),
            "token_type": "bearer", "expires_in": settings.ACCESS_TOKEN_MINUTES * 60, "user": user_out(user, full=True)}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "?"
    if not rate_limiter.check(f"login:{ip}", settings.LOGIN_RATE_LIMIT_PER_MINUTE):
        raise HTTPException(429, "Too many login attempts. Try again in a minute.")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.hashed_password) or not user.is_active:
        audit(db, None, "auth.login_failed", "user", None, {"email_domain": body.email.split("@")[-1]}, ip)
        db.commit()
        raise HTTPException(401, "Invalid email or password")
    user.last_login_at = datetime.now(timezone.utc)
    out = _tokens(db, user, request)
    audit(db, user, "auth.login", "user", user.id, ip=ip)
    db.commit()
    return out


@router.post("/refresh")
def refresh(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    p = decode_token(body.refresh_token, "refresh")
    sess = db.scalar(select(UserSession).where(UserSession.jti == p.get("jti")))
    user = db.get(User, uuid.UUID(p["sub"]))
    if not sess or sess.revoked_at or not user or not user.is_active or p.get("tv") != user.token_version:
        raise HTTPException(401, "Session expired — please sign in again")
    sess.revoked_at = datetime.now(timezone.utc)  # rotate
    out = _tokens(db, user, request)
    db.commit()
    return out


@router.post("/logout")
def logout(body: RefreshIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        p = decode_token(body.refresh_token, "refresh")
        sess = db.scalar(select(UserSession).where(UserSession.jti == p.get("jti"), UserSession.user_id == user.id))
        if sess:
            sess.revoked_at = datetime.now(timezone.utc)
    except HTTPException:
        pass
    audit(db, user, "auth.logout", "user", user.id)
    db.commit()
    return {"ok": True}


@router.post("/logout-all")
def logout_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.token_version += 1
    for s in db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))).all():
        s.revoked_at = datetime.now(timezone.utc)
    audit(db, user, "auth.logout_all", "user", user.id)
    db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user, full=True)


@router.put("/me/preferences")
def prefs(body: PrefsIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.notification_prefs = body.notification_prefs
    db.commit()
    return user_out(user, full=True)


@router.get("/sessions")
def sessions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(UserSession).where(UserSession.user_id == user.id).order_by(UserSession.created_at.desc()).limit(20)).all()
    return [{"id": str(s.id), "created_at": iso(s.created_at), "expires_at": iso(s.expires_at), "revoked": bool(s.revoked_at),
             "user_agent": s.user_agent, "ip_address": s.ip_address} for s in rows]


@router.post("/forgot-password")
def forgot(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "?"
    if not rate_limiter.check(f"forgot:{ip}", 5):
        raise HTTPException(429, "Too many requests")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    resp = {"ok": True, "message": "If the account exists, a reset link has been sent."}
    if user and user.is_active:
        token = secrets.token_urlsafe(32)
        db.add(PasswordResetToken(user_id=user.id, token_hash=hash_reset_token(token),
                                  expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.PASSWORD_RESET_MINUTES)))
        link = f"{settings.FRONTEND_URL}/reset-password?token={token}"
        status = send_email(user.email, "Password reset", f"Reset your Legal Document Intelligence Solution password: {link}\nThis link expires in {settings.PASSWORD_RESET_MINUTES} minutes.")
        audit(db, user, "auth.password_reset_requested", "user", user.id, {"email_status": status})
        if status == "smtp_not_configured" and settings.ENVIRONMENT == "development":
            resp["dev_reset_link"] = link  # local development only: SMTP not configured
    db.commit()
    return resp


@router.post("/reset-password")
def reset(body: ResetIn, db: Session = Depends(get_db)):
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_reset_token(body.token)))
    now = datetime.now(timezone.utc)
    if not row or row.used_at or (row.expires_at.replace(tzinfo=timezone.utc) if row.expires_at.tzinfo is None else row.expires_at) < now:
        raise BadRequest("Reset link is invalid or has expired")
    user = db.get(User, row.user_id)
    user.hashed_password = hash_password(body.new_password)
    user.token_version += 1
    row.used_at = now
    audit(db, user, "auth.password_reset", "user", user.id)
    db.commit()
    return {"ok": True}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not verify_password(body.current_password, user.hashed_password):
        raise BadRequest("Current password is incorrect")
    user.hashed_password = hash_password(body.new_password)
    user.token_version += 1
    audit(db, user, "auth.password_changed", "user", user.id)
    db.commit()
    return {"ok": True, "message": "Password changed. Please sign in again."}
