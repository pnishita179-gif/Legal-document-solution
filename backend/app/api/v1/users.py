from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BadRequest, Conflict, NotFound
from app.models import Department, Permission, Role, User, UserRole
from app.schemas.requests import DepartmentIn, RolePermsIn, UserCreate, UserUpdate
from app.schemas.serializers import page, user_out
from app.security.auth import get_current_user, hash_password, require
from app.security.permissions import PERMISSIONS
from app.services.common import audit

router = APIRouter(tags=["users"])


@router.get("/users")
def list_users(q: str = "", role: str = "", department_id: str = "", active: bool | None = None, page_no: int = Query(1, alias="page", ge=1),
               page_size: int = Query(25, ge=1, le=200), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(User)
    if q:
        stmt = stmt.where(or_(User.full_name.ilike(f"%{q}%"), User.email.ilike(f"%{q}%")))
    if department_id:
        stmt = stmt.where(User.department_id == department_id)
    if active is not None:
        stmt = stmt.where(User.is_active.is_(active))
    rows = db.scalars(stmt.order_by(User.full_name)).all()
    if role:
        rows = [u for u in rows if role in u.role_names]
    total = len(rows)
    full = "users.manage" in user.permission_codes
    return page([user_out(u, full=full) for u in rows[(page_no - 1) * page_size: page_no * page_size]], total, page_no, page_size)


def _set_roles(db: Session, u: User, roles: list[str]):
    found = {r.name: r for r in db.scalars(select(Role).where(Role.name.in_(roles))).all()}
    missing = set(roles) - set(found)
    if missing:
        raise BadRequest(f"Unknown roles: {', '.join(missing)}")
    u.user_roles = [UserRole(role_id=found[n].id, role=found[n]) for n in roles]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), admin: User = Depends(require("users.manage"))):
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise Conflict("A user with this email already exists")
    u = User(email=body.email.lower(), full_name=body.full_name, hashed_password=hash_password(body.password),
             department_id=body.department_id, job_title=body.job_title)
    db.add(u)
    _set_roles(db, u, body.roles)
    db.flush()
    audit(db, admin, "user.created", "user", u.id, {"roles": body.roles})
    db.commit()
    return user_out(u, full=True)


@router.patch("/users/{user_id}")
def update_user(user_id: str, body: UserUpdate, db: Session = Depends(get_db), admin: User = Depends(require("users.manage"))):
    u = db.get(User, user_id)
    if not u:
        raise NotFound("User")
    changes = body.model_dump(exclude_unset=True)
    if "roles" in changes:
        if u.id == admin.id and "Super Admin" not in changes["roles"]:
            raise BadRequest("You cannot remove your own Super Admin role")
        _set_roles(db, u, changes.pop("roles"))
        u.token_version += 1
        audit(db, admin, "user.roles_changed", "user", u.id, {"roles": body.roles})
    if changes.get("is_active") is False:
        if u.id == admin.id:
            raise BadRequest("You cannot deactivate yourself")
        u.token_version += 1
    for k, v in changes.items():
        setattr(u, k, v)
    audit(db, admin, "user.updated", "user", u.id, {"fields": sorted(changes)})
    db.commit()
    return user_out(u, full=True)


@router.get("/roles")
def list_roles(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    counts = dict(db.execute(select(UserRole.role_id, func.count()).group_by(UserRole.role_id)).all())
    return [{"id": str(r.id), "name": r.name, "description": r.description, "permissions": sorted(p.code for p in r.permissions),
             "user_count": counts.get(r.id, 0)} for r in db.scalars(select(Role).order_by(Role.name)).all()]


@router.get("/permissions")
def list_permissions(user: User = Depends(get_current_user)):
    return [{"code": k, "description": v} for k, v in PERMISSIONS.items()]


@router.put("/roles/{role_id}/permissions")
def set_role_permissions(role_id: str, body: RolePermsIn, db: Session = Depends(get_db), admin: User = Depends(require("roles.manage"))):
    r = db.get(Role, role_id)
    if not r:
        raise NotFound("Role")
    if r.name == "Super Admin":
        raise BadRequest("Super Admin permissions cannot be reduced")
    perms = db.scalars(select(Permission).where(Permission.code.in_(body.permissions))).all()
    before = sorted(p.code for p in r.permissions)
    r.permissions = list(perms)
    for ur in db.scalars(select(UserRole).where(UserRole.role_id == r.id)).all():
        ur.user.token_version += 1
    audit(db, admin, "role.permissions_changed", "role", r.id, {"before": before, "after": sorted(p.code for p in perms)})
    db.commit()
    return {"id": str(r.id), "name": r.name, "permissions": sorted(p.code for p in r.permissions)}


@router.get("/departments")
def list_departments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [{"id": str(d.id), "name": d.name, "code": d.code} for d in db.scalars(select(Department).order_by(Department.name)).all()]


@router.post("/departments", status_code=201)
def create_department(body: DepartmentIn, db: Session = Depends(get_db), admin: User = Depends(require("users.manage"))):
    if db.scalar(select(Department).where(or_(Department.name == body.name, Department.code == body.code))):
        raise Conflict("Department already exists")
    d = Department(name=body.name, code=body.code.upper())
    db.add(d)
    audit(db, admin, "department.created", "department", None, {"name": body.name})
    db.commit()
    return {"id": str(d.id), "name": d.name, "code": d.code}
