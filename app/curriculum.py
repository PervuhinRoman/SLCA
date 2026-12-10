"""Discipline catalog and curriculum pages (FR-05–FR-07)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AuditLog, CurriculumItem, Discipline, User
from app.security import get_db, require_roles
from app.templating import templates

router = APIRouter(prefix="/curriculum")
PLAN_FIELDS = {
    "specialty": ("Специальность", 128),
    "reporting_form": ("Форма отчётности", 64),
}
INTEGER_FIELDS = {
    "semester": "Семестр",
    "hours": "Количество часов",
}


def _disciplines(db: Session):
    return db.scalars(select(Discipline).order_by(Discipline.name, Discipline.id)).all()


def _uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None


def _add_audit(db: Session, user: User, object_type: str, object_id: UUID, operation: str) -> None:
    db.add(AuditLog(
        user_id=user.id,
        object_type=object_type,
        object_id=object_id,
        operation=f"{object_type}.{operation}",
        result="success",
    ))


@router.get("")
def curriculum_list(
    request: Request,
    discipline_id: str = "",
    user: User = Depends(require_roles("administrator", "teacher", "student")),
    db: Session = Depends(get_db),
):
    disciplines = _disciplines(db)
    selected = _uuid(discipline_id) if discipline_id else None
    invalid = bool(discipline_id) and all(discipline.id != selected for discipline in disciplines)
    statement = select(CurriculumItem, Discipline).join(Discipline).order_by(
        CurriculumItem.specialty, CurriculumItem.semester, Discipline.name, CurriculumItem.id
    )
    if selected is not None:
        statement = statement.where(CurriculumItem.discipline_id == selected)
    return templates.TemplateResponse(request, "curriculum/list.html", {
        "current_user": user,
        "disciplines": disciplines,
        "selected": selected,
        "invalid_selection": invalid,
        "items": [] if invalid else db.execute(statement).all(),
        "saved": request.query_params.get("saved") == "1",
    }, status_code=400 if invalid else 200)


@router.api_route("/disciplines/new", methods=["GET", "POST"])
@router.api_route("/disciplines/{discipline_id:uuid}/edit", methods=["GET", "POST"])
async def discipline_form(
    request: Request,
    user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    discipline_id = request.path_params.get("discipline_id")
    writing = request.method == "POST"
    discipline = db.get(Discipline, discipline_id, with_for_update=writing) if discipline_id else None
    if discipline_id and discipline is None:
        raise HTTPException(status_code=404)
    context = {
        "current_user": user,
        "editing": discipline is not None,
        "name": discipline.name if discipline else "",
        "error": "",
    }
    if not writing:
        return templates.TemplateResponse(request, "curriculum/discipline-form.html", context)

    form = await request.form()
    name = str(form.get("name", "")).strip()
    context["name"] = name
    if not 1 <= len(name) <= 128 or "\x00" in name:
        context["error"] = "Укажите название дисциплины длиной до 128 символов."
        return templates.TemplateResponse(request, "curriculum/discipline-form.html", context, status_code=400)

    operation = "update" if discipline is not None else "create"
    try:
        with db.begin_nested():
            if discipline is None:
                discipline = Discipline(name=name)
                db.add(discipline)
            else:
                discipline.name = name
            db.flush()
            _add_audit(db, user, "discipline", discipline.id, operation)
    except IntegrityError as error:
        if getattr(getattr(error.orig, "diag", None), "constraint_name", None) != "uq_disciplines_name":
            raise
        context["error"] = "Дисциплина с таким названием уже есть. Укажите другое название."
        return templates.TemplateResponse(request, "curriculum/discipline-form.html", context, status_code=400)
    return RedirectResponse("/curriculum?saved=1", status_code=303)


@router.api_route("/items/new", methods=["GET", "POST"])
@router.api_route("/items/{item_id:uuid}/edit", methods=["GET", "POST"])
async def item_form(
    request: Request,
    user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    item_id = request.path_params.get("item_id")
    writing = request.method == "POST"
    item = db.get(CurriculumItem, item_id, with_for_update=writing) if item_id else None
    if item_id and item is None:
        raise HTTPException(status_code=404)

    fields = (*PLAN_FIELDS, *INTEGER_FIELDS, "discipline_id")
    disciplines = _disciplines(db)
    form = await request.form() if writing else {}
    values = {
        field: str(form.get(field, "")).strip() if writing else str(getattr(item, field, ""))
        for field in fields
    }
    errors = {}
    context = {
        "current_user": user,
        "editing": item is not None,
        "disciplines": disciplines,
        "values": values,
        "errors": errors,
    }
    if not writing:
        return templates.TemplateResponse(request, "curriculum/item-form.html", context)

    for field, (label, limit) in PLAN_FIELDS.items():
        if not 1 <= len(values[field]) <= limit or "\x00" in values[field]:
            errors[field] = f"{label}: введите от 1 до {limit} символов."
    numbers = {}
    for field, label in INTEGER_FIELDS.items():
        raw = values[field]
        if raw.isascii() and raw.isdecimal() and len(raw) <= 10 and 1 <= int(raw) <= 2_147_483_647:
            numbers[field] = int(raw)
        else:
            errors[field] = f"{label}: введите целое число от 1 до 2 147 483 647."
    discipline_id = _uuid(values["discipline_id"])
    if all(discipline.id != discipline_id for discipline in disciplines):
        errors["discipline_id"] = "Выберите дисциплину из списка."
    if errors:
        return templates.TemplateResponse(request, "curriculum/item-form.html", context, status_code=400)

    operation = "update" if item is not None else "create"
    if item is None:
        item = CurriculumItem()
        db.add(item)
    item.discipline_id = discipline_id
    item.specialty = values["specialty"]
    item.reporting_form = values["reporting_form"]
    item.semester = numbers["semester"]
    item.hours = numbers["hours"]
    db.flush()
    _add_audit(db, user, "curriculum_item", item.id, operation)
    return RedirectResponse("/curriculum?saved=1", status_code=303)
