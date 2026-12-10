"""Student list, creation, editing and count (FR-01–FR-04, SEC-09, SEC-10)."""
import json
import re
from hashlib import sha256
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from app.db.models import AuditLog, Student, User
from app.security import (
    BCRYPT_LENGTH_MESSAGE,
    LOGIN_ERROR,
    LOGIN_RE,
    get_db,
    hash_password,
    require_roles,
    valid_new_password,
)
from app.templating import EDUCATION_FORMS, templates

router = APIRouter()

def _values(form) -> dict[str, str]:
    return {
        "last_name": str(form.get("last_name", "")).strip(),
        "first_name": str(form.get("first_name", "")).strip(),
        "patronymic": str(form.get("patronymic", "")).strip(),
        "admission_year": str(form.get("admission_year", "")).strip(),
        "education_form": str(form.get("education_form", "")).strip(),
        "group_name": str(form.get("group_name", "")).strip(),
        "login": str(form.get("login", "")).strip(),
        "password": str(form.get("password", "")),
    }


def validate(values: dict[str, str], *, with_account: bool = True) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not values["last_name"]:
        errors["last_name"] = "Укажите фамилию."
    elif len(values["last_name"]) > 100:
        errors["last_name"] = "Фамилия: не более 100 символов."
    if not values["first_name"]:
        errors["first_name"] = "Укажите имя."
    elif len(values["first_name"]) > 100:
        errors["first_name"] = "Имя: не более 100 символов."
    if len(values["patronymic"]) > 100:
        errors["patronymic"] = "Отчество: не более 100 символов."

    year = values["admission_year"]
    if not re.fullmatch(r"\d{4}", year):
        errors["admission_year"] = "Год поступления: четыре цифры, например 2024."
    elif not 1900 <= int(year) <= 2100:
        errors["admission_year"] = "Год поступления: от 1900 до 2100."

    if values["education_form"] not in EDUCATION_FORMS:
        errors["education_form"] = "Выберите форму обучения из списка."
    if not values["group_name"]:
        errors["group_name"] = "Укажите группу."
    elif len(values["group_name"]) > 64:
        errors["group_name"] = "Группа: не более 64 символов."

    if with_account:
        if not LOGIN_RE.fullmatch(values["login"]):
            errors["login"] = LOGIN_ERROR
        if not valid_new_password(values["password"]):
            errors["password"] = BCRYPT_LENGTH_MESSAGE
    return errors


@router.get("/students")
def students_list(request: Request, user: User = Depends(require_roles(
        "administrator", "teacher", "student")), db: Session = Depends(get_db)):
    if user.role == "student":
        rows = db.scalars(select(Student).where(Student.user_id == user.id)).all()
    else:
        rows = db.scalars(
            select(Student).order_by(Student.last_name, Student.first_name)
        ).all()
    return templates.TemplateResponse(request, "students/list.html", {
        "current_user": user,
        "students": rows,
        "created": request.query_params.get("created") == "1",
        "updated": request.query_params.get("updated") == "1",
    })


@router.get("/students/count")
def student_count(
    request: Request,
    education_form: str | None = None,
    user: User = Depends(require_roles("administrator", "teacher")),
    db: Session = Depends(get_db),
):
    counts = dict(db.execute(
        select(Student.education_form, func.count()).group_by(Student.education_form)
    ).all())
    # Keep stored forms selectable, including values from before form validation.
    forms = (*EDUCATION_FORMS, *sorted(counts.keys() - EDUCATION_FORMS))
    invalid_form = education_form is not None and education_form not in forms
    return templates.TemplateResponse(request, "students/count.html", {
        "current_user": user,
        "forms": forms,
        "education_form": education_form,
        "count": counts.get(education_form, 0) if education_form in forms else None,
        "invalid_form": invalid_form,
    }, status_code=400 if invalid_form else 200)


@router.get("/students/new")
def student_form(request: Request, account: UUID | None = None,
                 user: User = Depends(require_roles("administrator")), db: Session = Depends(get_db)):
    existing = db.get(User, account) if account is not None else None
    if account is not None and not _available_student_account(db, existing):
        raise HTTPException(status_code=404)
    return templates.TemplateResponse(request, "students/new.html", {
        "current_user": user,
        "values": {},
        "errors": {},
        "account": existing,
    })


@router.post("/students/new")
async def student_create(request: Request,
                         user: User = Depends(require_roles("administrator")),
                         db: Session = Depends(get_db)):
    form = await request.form()
    values = _values(form)
    account_id = form.get("account_id")
    existing = None
    if account_id:
        try:
            existing = db.get(User, UUID(str(account_id)), with_for_update=True)
        except ValueError:
            raise HTTPException(status_code=400, detail="Проверьте выбранную учётную запись.") from None
        if not _available_student_account(db, existing):
            raise HTTPException(status_code=409, detail=(
                "Учётная запись уже связана с профилем или её роль изменилась. Выберите другую запись."
            ))
    errors = validate(values, with_account=existing is None)
    if not errors and existing is None:
        login_taken = db.scalar(select(User.id).where(User.login == values["login"]))
        if login_taken is not None:
            errors["login"] = "Логин уже занят."
    if errors:
        values["password"] = ""
        return templates.TemplateResponse(request, "students/new.html", {
            "current_user": user,
            "values": values,
            "errors": errors,
            "account": existing,
        }, status_code=400)

    try:
        with db.begin_nested():
            account = existing
            if account is None:
                account = User(login=values["login"],
                               password_hash=hash_password(values["password"]),
                               role="student")
                db.add(account)
                db.flush()
            student = Student(
                user_id=account.id,
                last_name=values["last_name"],
                first_name=values["first_name"],
                patronymic=values["patronymic"] or None,
                admission_year=int(values["admission_year"]),
                education_form=values["education_form"],
                group_name=values["group_name"],
            )
            db.add(student)
            db.flush()
            db.add(AuditLog(user_id=user.id, operation="student.create",
                            object_type="student", object_id=student.id,
                            result="success"))
            db.flush()
    except IntegrityError as error:
        if getattr(getattr(error.orig, "diag", None), "constraint_name", None) != "uq_users_login":
            raise
        values["password"] = ""
        return templates.TemplateResponse(request, "students/new.html", {
            "current_user": user,
            "values": values,
            "errors": {"login": "Логин уже занят."},
        }, status_code=400)

    return RedirectResponse("/students?created=1", status_code=303)


def _available_student_account(db: Session, account: User | None) -> bool:
    return (
        account is not None and account.role == "student"
        and db.scalar(select(Student.id).where(Student.user_id == account.id)) is None
    )


def _edit_context(user: User, student: Student) -> dict[str, object]:
    values = {
        "last_name": student.last_name,
        "first_name": student.first_name,
        "patronymic": student.patronymic or "",
        "admission_year": str(student.admission_year),
        "education_form": student.education_form,
        "group_name": student.group_name,
    }
    snapshot = json.dumps([str(student.id), values], sort_keys=True).encode("utf-8")
    return {
        "current_user": user,
        "student_id": student.id,
        "values": values,
        "edit_version": sha256(snapshot).hexdigest(),
        "errors": {},
    }


async def _read_edit_form(request: Request) -> FormData:
    return await request.form()


@router.get("/students/{student_id}/edit")
def student_edit_form(student_id: UUID, request: Request,
                      user: User = Depends(require_roles("administrator")),
                      db: Session = Depends(get_db)):
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse(request, "students/edit.html", _edit_context(user, student))


@router.post("/students/{student_id}/edit")
def student_update(student_id: UUID, request: Request,
                   user: User = Depends(require_roles("administrator")),
                   db: Session = Depends(get_db),
                   form: FormData = Depends(_read_edit_form)):
    # Hold the row lock from the version check through the write and audit.
    student = db.get(Student, student_id, with_for_update=True)
    if student is None:
        raise HTTPException(status_code=404)
    context = _edit_context(user, student)
    if form.get("edit_version") != context["edit_version"]:
        return templates.TemplateResponse(
            request, "students/edit.html", context | {"conflict": True}, status_code=409
        )

    values = _values(form)
    errors = validate(values, with_account=False)
    if errors:
        return templates.TemplateResponse(
            request, "students/edit.html", context | {"values": values, "errors": errors},
            status_code=400,
        )

    student.last_name = values["last_name"]
    student.first_name = values["first_name"]
    student.patronymic = values["patronymic"] or None
    student.admission_year = int(values["admission_year"])
    student.education_form = values["education_form"]
    student.group_name = values["group_name"]
    db.add(AuditLog(user_id=user.id, operation="student.update",
                    object_type="student", object_id=student.id,
                    result="success"))
    db.flush()
    return RedirectResponse("/students?updated=1", status_code=303)
