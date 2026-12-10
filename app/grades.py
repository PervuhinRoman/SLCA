"""Grade journal with discipline-scoped teacher access."""

import re
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AuditLog, Discipline, Grade, Student, TeachingAssignment, User
from app.security import Forbidden, get_db, require_roles
from app.templating import templates

router = APIRouter(prefix="/grades")
YEAR_FORMAT = re.compile(r"([0-9]{4})/([0-9]{4})")
SEMESTERS = ("1", "2")
GRADES = ("2", "3", "4", "5")
STUDENT_ERROR = "Выберите существующего студента."
DISCIPLINE_ERROR = "Выберите существующую дисциплину."
GRADE_ERROR = "Выберите целую оценку от 2 до 5."
grade_writer = require_roles("administrator", "teacher")


def _assigned_disciplines(user: User):
    return select(TeachingAssignment.discipline_id).where(TeachingAssignment.teacher_id == user.id)


def _require_discipline(db: Session, user: User, discipline_id: UUID, *, lock: bool) -> None:
    if user.role == "teacher":
        assignment = _assigned_disciplines(user).where(TeachingAssignment.discipline_id == discipline_id)
        if lock:
            assignment = assignment.with_for_update()
        if db.scalar(assignment) is None:
            raise Forbidden


@router.get("")
def grade_list(
    request: Request,
    page: int = Query(1, ge=1, le=1_000_000),
    user: User = Depends(require_roles("administrator", "student", "teacher")),
    db: Session = Depends(get_db),
):
    page_size = 50
    statement = select(Grade, Student, Discipline).join(Student).join(Discipline).order_by(
        Grade.academic_year.desc(), Grade.semester.desc(),
        Student.last_name, Student.first_name, Discipline.name, Grade.id,
    )
    if user.role == "student":
        statement = statement.where(Student.user_id == user.id)
    if user.role == "teacher":
        statement = statement.where(Grade.discipline_id.in_(_assigned_disciplines(user)))
    rows = db.execute(statement.offset((page - 1) * page_size).limit(page_size + 1)).all()
    return templates.TemplateResponse(request, "grades/list.html", {
        "current_user": user,
        "rows": rows[:page_size],
        "page": page,
        "has_next": len(rows) > page_size and page < 1_000_000,
        "saved": user.role != "student" and request.query_params.get("saved") == "1",
    })


def _existing_id(db: Session, model: type[Student] | type[Discipline], value: str) -> UUID | None:
    try:
        candidate = UUID(value)
    except ValueError:
        return None
    return candidate if db.get(model, candidate) is not None else None


def _start_year(value: str) -> int | None:
    if match := YEAR_FORMAT.fullmatch(value):
        first, second = map(int, match.groups())
        if 1 <= first < 9999 and second == first + 1:
            return first
    return None


@router.api_route("/new", methods=["GET", "POST"])
async def grade_form(
    request: Request,
    user: User = Depends(grade_writer),
    db: Session = Depends(get_db),
):
    errors = {}
    form = await request.form() if request.method == "POST" else {}
    values = {field: str(form.get(field, "")).strip()
              for field in ("student_id", "discipline_id", "academic_year", "semester", "value")}

    if request.method == "POST":
        student_id = _existing_id(db, Student, values["student_id"])
        discipline_id = _existing_id(db, Discipline, values["discipline_id"])
        academic_year = _start_year(values["academic_year"])
        if student_id is None:
            errors["student_id"] = STUDENT_ERROR
        if discipline_id is None:
            errors["discipline_id"] = DISCIPLINE_ERROR
        else:
            _require_discipline(db, user, discipline_id, lock=True)
        if academic_year is None:
            errors["academic_year"] = "Укажите два последовательных года в формате 2026/2027."
        if values["semester"] not in SEMESTERS:
            errors["semester"] = "Выберите 1-й или 2-й семестр."
        if values["value"] not in GRADES:
            errors["value"] = GRADE_ERROR
        if not errors:
            grade = Grade(student_id=student_id, discipline_id=discipline_id, academic_year=academic_year,
                          semester=int(values["semester"]), value=int(values["value"]))
            try:
                with db.begin_nested():
                    db.add(grade)
                    db.flush()
                    db.add(AuditLog(user_id=user.id, object_type="grade", object_id=grade.id,
                                    operation="grade.create", result="success"))
            except IntegrityError as error:
                constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
                if constraint == "fk_grades_student_id_students":
                    errors["student_id"] = STUDENT_ERROR
                elif constraint == "fk_grades_discipline_id_disciplines":
                    errors["discipline_id"] = DISCIPLINE_ERROR
                else:
                    raise
            else:
                return RedirectResponse("/grades?saved=1", status_code=303)

    students = db.scalars(select(Student).order_by(Student.last_name, Student.first_name, Student.id)).all()
    options = select(Discipline).order_by(Discipline.name, Discipline.id)
    if user.role == "teacher":
        options = options.where(Discipline.id.in_(_assigned_disciplines(user)))
    return templates.TemplateResponse(request, "grades/form.html", {
        "current_user": user,
        "students": students,
        "disciplines": db.scalars(options).all(),
        "semesters": SEMESTERS,
        "grades": GRADES,
        "values": values,
        "errors": errors,
    }, status_code=400 if errors else 200)


def _grade_to_edit(db: Session, user: User, grade_id: UUID, *, lock: bool) -> Grade:
    grade = db.get(Grade, grade_id, with_for_update=lock)
    if grade is None:
        raise HTTPException(status_code=404)
    _require_discipline(db, user, grade.discipline_id, lock=lock)
    return grade


def _edit_page(request: Request, db: Session, user: User, grade: Grade, error: str = ""):
    return templates.TemplateResponse(request, "grades/edit.html", {
        "current_user": user, "grade": grade, "grades": GRADES, "error": error,
        "student": db.get(Student, grade.student_id), "discipline": db.get(Discipline, grade.discipline_id),
    }, status_code=400 if error else 200)


@router.get("/{grade_id:uuid}/edit")
def edit_grade(
    grade_id: UUID, request: Request, user: User = Depends(grade_writer), db: Session = Depends(get_db),
):
    return _edit_page(request, db, user, _grade_to_edit(db, user, grade_id, lock=False))


@router.post("/{grade_id:uuid}/edit")
def update_grade(
    grade_id: UUID, request: Request, value: str = Form(),
    user: User = Depends(grade_writer), db: Session = Depends(get_db),
):
    grade = _grade_to_edit(db, user, grade_id, lock=True)
    if value not in GRADES:
        return _edit_page(request, db, user, grade, GRADE_ERROR)
    grade.value = int(value)
    db.add(AuditLog(user_id=user.id, object_type="grade", object_id=grade.id,
                    operation="grade.update", result="success"))
    return RedirectResponse("/grades?saved=1", status_code=303)
