"""Background work, run inside the API process. No Redis, Celery or separate worker container is needed.

* Uploads and knowledge-base documents are processed on a background thread, so the request returns immediately.
* A small scheduler thread runs once an hour: contract and obligation reminders, overdue reviews, and renewals that are due.
* If the server restarts mid-job, the job is marked failed on startup so the user can click Retry.

Set RUN_JOBS_INLINE=true (used by the tests) to run jobs synchronously instead.
"""
from __future__ import annotations

import logging
import threading
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import Agreement, AgreementVersion, ContractReminder, DocumentProcessingJob, ReviewAssignment
from app.services.common import notify, users_with_role

log = logging.getLogger(__name__)

ACTIVE_JOB_STATUSES = ["queued", "extracting", "ocr_processing", "analyzing"]


def run_in_background(fn, *args) -> str | None:
    """Run fn(*args) on a daemon thread (or inline when RUN_JOBS_INLINE is set). Returns a job reference."""
    if settings.RUN_JOBS_INLINE:
        fn(*args)
        return None
    t = threading.Thread(target=_safe, args=(fn, *args), daemon=True)
    t.start()
    return f"thread-{t.ident}"


def _safe(fn, *args):
    try:
        fn(*args)
    except Exception:  # noqa: BLE001 - failures are recorded on the job by the pipeline itself
        log.exception("Background job %s failed", getattr(fn, "__name__", fn))


# ---------------------------------------------------------------- document processing

def _process_version(job_id: str) -> None:
    from app.services.processing import process_version
    with SessionLocal() as db:
        process_version(db, uuid.UUID(job_id))


def enqueue_job(db, job: DocumentProcessingJob) -> None:
    """Queue a document for processing (extraction, AI analysis, risk scoring, comparison)."""
    job.status, job.stage = "queued", "queued"
    db.commit()
    ref = run_in_background(_process_version, str(job.id))
    if ref:
        with SessionLocal() as s:
            j = s.get(DocumentProcessingJob, job.id)
            if j and not j.task_id:
                j.task_id = ref
                s.commit()


def _index_knowledge(doc_id: str) -> None:
    from app.services.knowledge import index_knowledge_document
    with SessionLocal() as db:
        index_knowledge_document(db, uuid.UUID(doc_id))


def index_knowledge_in_background(doc_id) -> None:
    run_in_background(_index_knowledge, str(doc_id))


def fail_interrupted_jobs() -> int:
    """Jobs that were running when the server stopped can't resume; mark them failed so Retry is offered."""
    n = 0
    with SessionLocal() as db:
        for job in db.scalars(select(DocumentProcessingJob).where(DocumentProcessingJob.status.in_(ACTIVE_JOB_STATUSES))).all():
            job.status, job.stage, job.finished_at = "failed", "failed", datetime.now(timezone.utc)
            job.error = "Processing was interrupted because the server restarted. Click Retry to run it again."
            v = db.get(AgreementVersion, job.version_id) if job.version_id else None
            if v:
                v.processing_status = "failed"
            n += 1
        db.commit()
    if n:
        log.warning("Marked %d interrupted processing job(s) as failed", n)
    return n


# ---------------------------------------------------------------- reminders and escalations

def send_due_reminders(today: date | None = None) -> int:
    today = today or date.today()
    sent = 0
    with SessionLocal() as db:
        due = db.scalars(select(ContractReminder).where(ContractReminder.remind_on <= today,
                                                        ContractReminder.status.in_(["scheduled", "needs_review"]),
                                                        ContractReminder.target_date >= today)).all()
        for r in due:
            ag = db.get(Agreement, r.agreement_id)
            if not ag or ag.is_archived:
                continue
            label = {"expiry": "expires", "renewal": "renews", "notice_deadline": "termination notice deadline is"}[r.reminder_type]
            caveat = " (date extracted by AI and not yet verified)" if r.status == "needs_review" else ""
            ntype = "contract_expiry" if r.reminder_type == "expiry" else "renewal_deadline"
            for uid in {ag.owner_id, ag.assigned_reviewer_id} - {None}:
                notify(db, uid, ntype, f"{ag.title} {label} {r.target_date.isoformat()}",
                       f"{(r.target_date - today).days} days remaining{caveat}.", f"/agreements/{ag.id}",
                       dedupe_key=f"rem:{r.id}")
            r.status, r.sent_at = "sent", datetime.now(timezone.utc)
            sent += 1
        # review deadlines
        for a in db.scalars(select(ReviewAssignment).where(ReviewAssignment.status.in_(["pending", "in_progress"]),
                                                           ReviewAssignment.due_date.is_not(None))).all():
            days = (a.due_date - today).days
            if 0 <= days <= 2:
                notify(db, a.reviewer_id, "review_deadline", f"Review due in {days} day(s): {a.agreement.title}",
                       f"Your {a.role} task is due {a.due_date.isoformat()}.", f"/agreements/{a.agreement_id}",
                       dedupe_key=f"due:{a.id}:{a.due_date.isoformat()}")
        db.commit()
    return sent


def escalate_overdue(today: date | None = None) -> int:
    today = today or date.today()
    n = 0
    with SessionLocal() as db:
        admins = users_with_role(db, "Legal Admin")
        for a in db.scalars(select(ReviewAssignment).where(ReviewAssignment.status.in_(["pending", "in_progress"]),
                                                           ReviewAssignment.due_date < today, ReviewAssignment.escalated.is_(False))).all():
            a.escalated = True
            for adm in admins:
                notify(db, adm.id, "review_overdue", f"Overdue review escalated: {a.agreement.title}",
                       f"{a.reviewer.full_name}'s {a.role} task was due {a.due_date.isoformat()}.", f"/agreements/{a.agreement_id}",
                       dedupe_key=f"esc:{a.id}")
            n += 1
        db.commit()
    return n


def remind_obligations(today: date | None = None) -> int:
    from app.services.obligations import remind
    with SessionLocal() as db:
        n = remind(db, today)
        db.commit()
    return n


def start_due_renewals(today: date | None = None) -> int:
    """SOW: when a renewal is due, the agreement re-enters the review cycle."""
    from app.services.lifecycle import open_due_renewals
    with SessionLocal() as db:
        n = open_due_renewals(db, today)
        db.commit()
    return n


class HourlyScheduler:
    """Runs reminders and escalations at startup and then every hour. Both are safe to repeat (deduplicated)."""

    def __init__(self, interval_seconds: int = 3600):
        self.interval = interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _loop(self):
        while not self._stop.is_set():
            for task in (send_due_reminders, escalate_overdue, remind_obligations, start_due_renewals):
                try:
                    task()
                except Exception:  # noqa: BLE001
                    log.exception("Scheduled task %s failed", task.__name__)
            self._stop.wait(self.interval)

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="lexora-scheduler", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()


scheduler = HourlyScheduler()
