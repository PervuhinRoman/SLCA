"""Administrator management of teacher discipline assignments."""

from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AuditLog, Discipline, Teacher, TeachingAssignment, User
from app.security import get_db, require_roles
from app.templating import templates

router = APIRouter(prefix="/assignments")
administrator = require_roles("administrator")


def _page(request: Request, db: Session, user: User, error: str = ""):
    teachers = db.scalars(select(User).join(Teacher).where(User.role == "teacher").order_by(User.login)).all()
    disciplines = db.scalars(select(Discipline).order_by(Discipline.name)).all()
    assignments = db.execute(
        select(TeachingAssignment, User.login, Discipline.name)
        .join(User, TeachingAssignment.teacher_id == User.id)
        .join(Discipline, TeachingAssignment.discipline_id == Discipline.id)
        .order_by(User.login, Discipline.name)
    ).all()
    return templates.TemplateResponse(request, "assignments/list.html", {
        "current_user": user, "teachers": teachers, "disciplines": disciplines,
        "assignments": assignments, "error": error,
    }, status_code=400 if error else 200)


@router.get("")
def assignment_list(request: Request, user: User = Depends(administrator), db: Session = Depends(get_db)):
    return _page(request, db, user)


@router.post("")
def add_assignment(
    request: Request, teacher_id: UUID = Form(), discipline_id: UUID = Form(),
    user: User = Depends(administrator), db: Session = Depends(get_db, scope="function"),
):
    teacher = db.get(User, teacher_id, with_for_update=True)
    if teacher is None or teacher.role != "teacher" or db.get(Teacher, teacher_id) is None:
        return _page(request, db, user, "Выберите преподавателя.")
    if db.get(Discipline, discipline_id) is None:
        return _page(request, db, user, "Выберите существующую дисциплину.")
    try:
        with db.begin_nested():
            assignment = TeachingAssignment(teacher_id=teacher_id, discipline_id=discipline_id)
            db.add(assignment)
            db.flush()
            db.add(AuditLog(user_id=user.id, object_type="teaching_assignment", object_id=assignment.id,
                            operation="teaching_assignment.create", result="success"))
    except IntegrityError as error:
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        if constraint != "uq_teaching_assignments_teacher_discipline":
            raise
        return _page(request, db, user, "Эта дисциплина уже назначена преподавателю.")
    return RedirectResponse("/assignments", status_code=303)


@router.post("/{assignment_id:uuid}/remove")
def remove_assignment(
    assignment_id: UUID, user: User = Depends(administrator), db: Session = Depends(get_db, scope="function"),
):
    assignment = db.get(TeachingAssignment, assignment_id, with_for_update=True)
    if assignment is None:
        raise HTTPException(status_code=404)
    db.delete(assignment)
    db.add(AuditLog(user_id=user.id, object_type="teaching_assignment", object_id=assignment_id,
                    operation="teaching_assignment.remove", result="success"))
    return RedirectResponse("/assignments", status_code=303)
