"""Audit logging, notifications and system settings helpers."""
from __future__ import annotations

import logging
import smtplib
import uuid
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AuditLog, Notification, SystemSetting, User
from app.services.taxonomy import ALL_TYPES

log = logging.getLogger(__name__)

DEFAULT_SETTINGS: dict[str, tuple[object, str]] = {
    "risk.thresholds": ({"high": 60, "medium": 30}, "Risk score thresholds for High / Medium (0-100)"),
    "risk.severity_multipliers": ({"High": 1.0, "Medium": 0.6, "Low": 0.3}, "Multiplier applied to a rule's weight by severity"),
    "reminders.days_before": ([90, 60, 30, 15, 7], "Days before expiry / renewal / notice deadline to send reminders"),
    "reminders.obligation_days_before": ([30, 7, 1], "Days before an obligation is due to remind its owner"),
    "renewal.review_lead_days": (60, "Days before a renewal must be decided to send the contract back into review"),
    "company.name": ("Corona Remedies", "Company name used in AI prompts and reports"),
    "agreement.types": (list(ALL_TYPES), "Document types (pharma taxonomy). Families are fixed in app/services/taxonomy.py"),
    "notifications.email_enabled": (False, "Send email copies of notifications via SMTP"),
    "review.default_sla_days": (5, "Default review deadline in days"),
}


def get_setting(db: Session, key: str):
    row = db.get(SystemSetting, key)
    if row is not None:
        return row.value
    return DEFAULT_SETTINGS.get(key, (None, ""))[0]


def audit(db: Session, actor: User | None, action: str, entity_type: str, entity_id=None, details: dict | None = None,
          ip: str | None = None) -> None:
    """Record an audit event. `details` must contain identifiers and metadata only — never document content."""
    db.add(AuditLog(actor_id=actor.id if actor else None, actor_name=actor.full_name if actor else "System",
                    action=action, entity_type=entity_type, entity_id=str(entity_id) if entity_id else None,
                    details=details or {}, ip_address=ip))


def notify(db: Session, user_id: uuid.UUID | None, type_: str, title: str, message: str = "", link: str | None = None,
           dedupe_key: str | None = None) -> Notification | None:
    if not user_id:
        return None
    user = db.get(User, user_id)
    if not user or not user.is_active:
        return None
    prefs = user.notification_prefs or {}
    if prefs.get(type_, {}).get("in_app") is False:
        return None
    if dedupe_key and db.scalar(select(Notification.id).where(Notification.user_id == user_id,
                                                              Notification.dedupe_key == dedupe_key)):
        return None
    n = Notification(user_id=user_id, type=type_, title=title, message=message, link=link, dedupe_key=dedupe_key)
    want_email = prefs.get(type_, {}).get("email", False) and get_setting(db, "notifications.email_enabled")
    if want_email:
        n.email_status = send_email(user.email, title, f"{message}\n\n{settings.FRONTEND_URL}{link or ''}")
    db.add(n)
    return n


def send_email(to: str, subject: str, body: str) -> str:
    if not settings.SMTP_HOST:
        return "smtp_not_configured"
    if to.lower().endswith((".demo", ".local", ".test", ".example")):
        return "skipped_fictional_address"  # demo users have made-up addresses; never email them
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.SMTP_FROM, to, f"[Legal Document Intelligence Solution] {subject}"
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as s:
            if settings.SMTP_TLS:
                s.starttls()
            if settings.SMTP_USER:
                s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            s.send_message(msg)
        return "sent"
    except (OSError, smtplib.SMTPException) as exc:
        log.warning("SMTP send failed: %s", type(exc).__name__)
        return "failed"


def users_with_role(db: Session, role_name: str) -> list[User]:
    return [u for u in db.scalars(select(User).where(User.is_active.is_(True))).all() if role_name in u.role_names]
