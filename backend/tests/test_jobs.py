"""Background work that runs inside the API process (replaces Celery worker and beat)."""
from app.core.database import SessionLocal
from app.models import DocumentProcessingJob
from app.services.jobs import escalate_overdue, fail_interrupted_jobs, run_in_background, send_due_reminders


def test_interrupted_jobs_are_marked_failed_so_they_can_be_retried():
    with SessionLocal() as db:
        running = DocumentProcessingJob(status="analyzing", stage="analyzing")
        done = DocumentProcessingJob(status="completed", stage="completed")
        db.add_all([running, done])
        db.commit()
        running_id, done_id = running.id, done.id
    assert fail_interrupted_jobs() >= 1
    with SessionLocal() as db:
        r, d = db.get(DocumentProcessingJob, running_id), db.get(DocumentProcessingJob, done_id)
        assert r.status == "failed" and "Retry" in r.error
        assert d.status == "completed"


def test_scheduled_tasks_run_and_are_repeatable():
    send_due_reminders()
    escalate_overdue()
    # a second run must not fail or duplicate escalations
    assert escalate_overdue() == 0


def test_inline_mode_runs_immediately():
    seen = []
    assert run_in_background(seen.append, 1) is None
    assert seen == [1]
