"""Administrator-only user management and audit (FR-14, SEC-07/09/10)."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.db.models import AuditLog, Student, Teacher, User
from app.security import (
    BCRYPT_LENGTH_MESSAGE,
    LOGIN_ERROR,
    LOGIN_RE,
    Forbidden,
    get_db,
    hash_password,
    invalidate_sessions,
    require_roles,
    valid_new_password,
    verify_password,
)
from app.templating import templates

router = APIRouter()
administrator = require_roles("administrator")
Role = Literal["administrator", "teacher", "student"]
AccountStatus = Literal["active", "blocked"]


@router.get("/users")
def user_list(request: Request, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    accounts = db.execute(
        select(User.id, User.login, User.role, User.is_active).order_by(User.login)
    ).all()
    return templates.TemplateResponse(request, "users/list.html", {
        "current_user": actor, "accounts": accounts,
    })


@router.get("/users/new")
def user_form(request: Request, actor: User = Depends(administrator)):
    return templates.TemplateResponse(request, "users/new.html", {"current_user": actor})


@router.post("/users/new")
def user_create(request: Request, login: str = Form(), role: Role = Form(), password: str = Form(),
                actor: User = Depends(administrator), db: Session = Depends(get_db)):
    login = login.strip()
    errors = {}
    if not LOGIN_RE.fullmatch(login):
        errors["login"] = LOGIN_ERROR
    if not valid_new_password(password):
        errors["password"] = BCRYPT_LENGTH_MESSAGE

    if not errors:
        _lock_accounts(db, actor)
        try:
            with db.begin_nested():
                account = User(login=login, role=role, password_hash=hash_password(password))
                db.add(account)
                db.flush()
        except IntegrityError as error:
            if getattr(getattr(error.orig, "diag", None), "constraint_name", None) != "uq_users_login":
                raise
            errors["login"] = "Логин уже занят. Укажите другой логин."
        else:
            _ensure_teacher_profile(db, account)
            _audit(db, actor, account, "user.create")
            return _account_redirect(account)

    return templates.TemplateResponse(request, "users/new.html", {
        "current_user": actor, "login": login, "role": role, "errors": errors,
    }, status_code=400)


@router.get("/users/{account_id}")
def user_detail(account_id: UUID, request: Request,
                actor: User = Depends(administrator), db: Session = Depends(get_db)):
    account = db.get(User, account_id)
    if account is None:
        raise HTTPException(status_code=404)
    return _detail(request, db, actor, account)


@router.post("/users/{account_id}/role")
def user_role(account_id: UUID, request: Request, role: Role = Form(),
              actor: User = Depends(administrator), db: Session = Depends(get_db)):
    account = _lock_accounts(db, actor, account_id)
    if account.role != role:
        if account.id == actor.id:
            return _detail(request, db, actor, account, "Попросите другого администратора изменить вашу роль.")
        account.role = role
        _ensure_teacher_profile(db, account)
        _audit(db, actor, account, "user.role_change")
    return _account_redirect(account)


@router.post("/users/{account_id}/status")
def user_status(account_id: UUID, request: Request, status: AccountStatus = Form(),
                actor: User = Depends(administrator), db: Session = Depends(get_db)):
    account = _lock_accounts(db, actor, account_id)
    active = status == "active"
    if account.is_active != active:
        if account.id == actor.id:
            return _detail(request, db, actor, account, "Попросите другого администратора заблокировать ваш вход.")
        account.is_active = active
        if not active:
            invalidate_sessions(db, account)
        _audit(db, actor, account, "user.unblock" if active else "user.block")
    return _account_redirect(account)


@router.post("/users/{account_id}/password-reset")
def user_password_reset(account_id: UUID, request: Request, temporary_password: str = Form(),
                        actor: User = Depends(administrator), db: Session = Depends(get_db)):
    account = _lock_accounts(db, actor, account_id)
    if account.id == actor.id:
        return _detail(request, db, actor, account, "Попросите другого администратора сбросить ваш пароль.")
    if not valid_new_password(temporary_password):
        return _detail(request, db, actor, account, BCRYPT_LENGTH_MESSAGE)
    if verify_password(temporary_password, account.password_hash):
        return _detail(request, db, actor, account, "Укажите временный пароль, который отличается от текущего.")

    account.password_hash = hash_password(temporary_password)
    account.password_reset_pending = True
    invalidate_sessions(db, account)
    _audit(db, actor, account, "user.password_reset")
    return _account_redirect(account)


@router.get("/audit")
def audit_list(request: Request, page: int = Query(1, ge=1, le=1_000_000),
               actor: User = Depends(administrator), db: Session = Depends(get_db)):
    author = aliased(User)
    page_size = 50
    rows = db.execute(
        select(AuditLog, author.login)
        .join(author, AuditLog.user_id == author.id)
        .order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size + 1)
    ).all()
    return templates.TemplateResponse(request, "users/audit.html", {
        "current_user": actor, "rows": rows[:page_size], "page": page,
        "has_next": len(rows) > page_size and page < 1_000_000,
    })


def _lock_accounts(db: Session, actor: User, account_id: UUID | None = None) -> User:
    # Lock both accounts in one consistent order and recheck the actor after waiting.
    auth_version = actor.auth_version
    ids = {actor.id} if account_id is None else {actor.id, account_id}
    accounts = {entry.id: entry for entry in db.scalars(
        select(User).where(User.id.in_(ids)).order_by(User.id)
        .with_for_update().execution_options(populate_existing=True)
    )}
    if (actor.role != "administrator" or not actor.is_active
            or actor.password_reset_pending or actor.auth_version != auth_version):
        raise Forbidden
    account = accounts.get(actor.id if account_id is None else account_id)
    if account is None:
        raise HTTPException(status_code=404)
    return account


def _ensure_teacher_profile(db: Session, account: User) -> None:
    if account.role == "teacher" and db.get(Teacher, account.id) is None:
        db.add(Teacher(user_id=account.id))


def _audit(db: Session, actor: User, account: User, operation: str) -> None:
    db.add(AuditLog(user_id=actor.id, object_id=account.id, object_type="user",
                    operation=operation, result="success"))
    db.flush()


def _account_redirect(account: User) -> RedirectResponse:
    return RedirectResponse(f"/users/{account.id}", status_code=303)


def _detail(request: Request, db: Session, actor: User, account: User, error: str | None = None):
    student_id = db.scalar(select(Student.id).where(Student.user_id == account.id))
    return templates.TemplateResponse(request, "users/detail.html", {
        "current_user": actor, "account": account, "student_id": student_id, "error": error,
    }, status_code=400 if error else 200)
