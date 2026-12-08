import os
import shutil
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="lexora-test-"))
os.environ.update({
    "DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    "STORAGE_DIR": str(_TMP / "storage"), "RUN_JOBS_INLINE": "true", "RUN_SCHEDULER": "false",
    "WATSONX_API_KEY": "", "WATSONX_PROJECT_ID": "", "SMTP_HOST": "", "POSTGRES_HOST": "", "AI_DEMO_MODE": "true", "SEED_DEMO_DATA": "false",
    "RATE_LIMIT_PER_MINUTE": "100000", "LOGIN_RATE_LIMIT_PER_MINUTE": "1000", "ENVIRONMENT": "test",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
import app.models  # noqa: E402,F401
from app.main import app  # noqa: E402
from app.models import Department, Role, User, UserRole  # noqa: E402
from app.security.auth import hash_password  # noqa: E402
from app.seed import seed_config  # noqa: E402

PASSWORD = "Test-Password-123"
TEST_USERS = {
    "admin": ("admin@test.local", "Ada Admin", "Super Admin", "Legal"),
    "legal_admin": ("ladmin@test.local", "Kavita Rao", "Legal Admin", "Legal"),
    "reviewer": ("reviewer@test.local", "Arjun Mehta", "Legal Reviewer", "Legal"),
    "finance": ("finance@test.local", "Priya Sharma", "Finance Reviewer", "Finance"),
    "procurement": ("proc@test.local", "Rahul Verma", "Procurement Reviewer", "Procurement"),
    "approver": ("approver@test.local", "Sanjay Iyer", "Management Approver", "Management"),
    "dept_user": ("user@test.local", "Meera Joshi", "Department User", "Supply Chain"),
    "other_dept": ("other@test.local", "Omar Other", "Department User", "Information Technology"),
}


@pytest.fixture(scope="session", autouse=True)
def database():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_config(db)
        depts = {d.name: d for d in db.query(Department).all()}
        roles = {r.name: r for r in db.query(Role).all()}
        pw = hash_password(PASSWORD)
        for email, name, role, dept in TEST_USERS.values():
            u = User(email=email, full_name=name, hashed_password=pw, department_id=depts[dept].id)
            u.user_roles = [UserRole(role_id=roles[role].id, role=roles[role])]
            db.add(u)
        db.commit()
    yield
    engine.dispose()
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


_tokens: dict[str, str] = {}


def token(client, who: str) -> str:
    if who not in _tokens:
        r = client.post("/api/v1/auth/login", json={"email": TEST_USERS[who][0], "password": PASSWORD})
        assert r.status_code == 200, r.text
        _tokens[who] = r.json()["access_token"]
    return _tokens[who]


def auth(client, who: str) -> dict:
    return {"Authorization": f"Bearer {token(client, who)}"}
