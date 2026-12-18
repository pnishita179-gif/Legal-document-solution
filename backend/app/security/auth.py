"""Password hashing, JWT issuance/validation, refresh sessions, request dependencies and access checks."""
from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import Forbidden, NotFound
from app.models import Agreement, ApprovalTask, Obligation, ReviewAssignment, User, UserSession

bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(user: User) -> str:
    payload = {"sub": str(user.id), "type": "access", "tv": user.token_version,
               "exp": _now() + timedelta(minutes=settings.ACCESS_TOKEN_MINUTES), "iat": _now()}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(db: Session, user: User, request: Request | None = None) -> str:
    jti = secrets.token_hex(16)
    exp = _now() + timedelta(days=settings.REFRESH_TOKEN_DAYS)
    db.add(UserSession(user_id=user.id, jti=jti, expires_at=exp,
                       user_agent=(request.headers.get("user-agent", "")[:255] if request else ""),
                       ip_address=(request.client.host if request and request.client else "")))
    return jwt.encode({"sub": str(user.id), "type": "refresh", "jti": jti, "tv": user.token_version, "exp": exp},
                      settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str, expected: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Token expired")
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid token")
    if payload.get("type") != expected:
        raise HTTPException(401, "Invalid token type")
    return payload


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db),
                     request: Request = None) -> User:
    token = creds.credentials if creds else None
    if not token and request is not None:
        token = request.query_params.get("access_token")  # used only by EventSource/stream endpoints
    if not token:
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    payload = decode_token(token, "access")
    user = db.get(User, uuid.UUID(payload["sub"]))
    if not user or not user.is_active or payload.get("tv") != user.token_version:
        raise HTTPException(401, "Session is no longer valid")
    return user


def require(*perms: str):
    def dep(user: User = Depends(get_current_user)) -> User:
        missing = [p for p in perms if p not in user.permission_codes]
        if missing:
            raise Forbidden(f"Missing permission: {', '.join(missing)}")
        return user
    return dep


# ---------------------------------------------------------------- document-level access
def agreement_access_filter(user: User):
    """SQLAlchemy filter restricting agreements to those the user may see."""
    if "agreements.read_all" in user.permission_codes:
        return None
    assigned = select(ReviewAssignment.agreement_id).where(ReviewAssignment.reviewer_id == user.id)
    conds = [Agreement.owner_id == user.id, Agreement.assigned_reviewer_id == user.id, Agreement.id.in_(assigned),
             Agreement.id.in_(_signoff_agreements(user)), Agreement.id.in_(_owned_obligations(user))]
    if user.department_id:
        conds.append(Agreement.department_id == user.department_id)
    return or_(*conds)


def can_access_agreement(db: Session, user: User, agreement: Agreement) -> bool:
    if "agreements.read_all" in user.permission_codes:
        return True
    if agreement.owner_id == user.id or agreement.assigned_reviewer_id == user.id:
        return True
    if user.department_id and agreement.department_id == user.department_id:
        return True
    if db.scalar(select(ReviewAssignment.id).where(ReviewAssignment.agreement_id == agreement.id,
                                                   ReviewAssignment.reviewer_id == user.id).limit(1)) is not None:
        return True
    if db.scalar(_owned_obligations(user).where(Obligation.agreement_id == agreement.id).limit(1)) is not None:
        return True
    return db.scalar(_signoff_agreements(user).where(ApprovalTask.agreement_id == agreement.id).limit(1)) is not None


def _owned_obligations(user: User):
    """Contracts where the user is responsible for an obligation that is being tracked."""
    return select(Obligation.agreement_id).where(Obligation.owner_id == user.id, Obligation.status.in_(["open", "done"]))


def _signoff_agreements(user: User):
    """Agreements where the user is (or, for an open role-wide sign-off, may be) a Finance or business owner approver."""
    return select(ApprovalTask.agreement_id).where(or_(
        ApprovalTask.approver_id == user.id,
        and_(ApprovalTask.approver_id.is_(None), ApprovalTask.status == "pending", ApprovalTask.approver_role.in_(user.role_names),
             ApprovalTask.approver_role != "Department User")))  # business owners already see their department's agreements


def get_agreement_for(db: Session, user: User, agreement_id) -> Agreement:
    ag = db.get(Agreement, agreement_id)
    if not ag:
        raise NotFound("Agreement")
    if not can_access_agreement(db, user, ag):
        raise Forbidden("You do not have access to this agreement")
    return ag


# ---------------------------------------------------------------- rate limiting (per-process sliding window)
class RateLimiter:
    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str, limit: int, window: int = 60) -> bool:
        now = time.time()
        q = self.hits[key]
        while q and q[0] <= now - window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


rate_limiter = RateLimiter()
