from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import AuditLog, Discipline, Grade, Student, User
from app.db.session import transaction
from app.security import hash_password

pytestmark = pytest.mark.integration
PERIOD = {"academic_year": "2026/2027", "semester": "2", "value": "5"}


@pytest.fixture
def journal(database):
    with transaction(database) as db:
        roles = {"admin-journal": "administrator", "teacher-journal": "teacher",
                 "student-journal": "student", "other-journal": "student"}
        password_hash = hash_password("journal-test-2026")
        users = {login: User(login=login, role=role, password_hash=password_hash) for login, role in roles.items()}
        db.add_all(users.values())
        db.flush()
        own = Student(user_id=users["student-journal"].id, last_name="Учеников", first_name="Первый",
                      admission_year=2026, education_form="очная", group_name="Группа 1")
        other = Student(user_id=users["other-journal"].id, last_name="Проверочный", first_name="Второй",
                        admission_year=2026, education_form="очная", group_name="Группа 2")
        discipline = Discipline(name="Дисциплина журнала")
        db.add_all([own, other, discipline])
        db.flush()
        return own.id, other.id, discipline.id


def sign_in(client, login):
    response = client.post("/login", data={"login": login, "password": "journal-test-2026"}, follow_redirects=False)
    assert response.status_code == 303


def test_admin_saves_and_reads_grade_and_audit(client, database, journal):
    student_id, _, discipline_id = journal
    sign_in(client, "admin-journal")
    response = client.get("/grades/new")
    assert response.status_code == 200
    assert "Учеников Первый" in response.text and "Дисциплина журнала" in response.text

    response = client.post("/grades/new", data=PERIOD | {
        "student_id": str(student_id), "discipline_id": str(discipline_id),
    }, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/grades?saved=1"
    page = client.get(response.headers["location"])
    assert page.status_code == 200
    assert "Учеников Первый" in page.text and "Дисциплина журнала" in page.text
    assert "<td>2026/2027</td>" in page.text and "<td>5</td>" in page.text
    with transaction(database) as db:
        grade = db.scalars(select(Grade)).one()
        assert (grade.student_id, grade.discipline_id, grade.academic_year, grade.semester, grade.value) == (
            student_id, discipline_id, 2026, 2, 5,
        )
        audit = db.scalars(select(AuditLog).where(AuditLog.object_id == grade.id)).one()
        assert (audit.operation, audit.object_type, audit.result) == ("grade.create", "grade", "success")


def test_student_reads_only_own_grade_and_teacher_has_no_access(client, database, journal):
    student_id, other_id, discipline_id = journal
    with transaction(database) as db:
        for owner_id, value in ((student_id, 2), (other_id, 5)):
            db.add(Grade(student_id=owner_id, discipline_id=discipline_id, academic_year=2026, semester=1, value=value))

    sign_in(client, "student-journal")
    page = client.get(f"/grades?student_id={other_id}")
    assert page.status_code == 200
    assert "Учеников Первый" in page.text and "<td>2</td>" in page.text
    assert "Проверочный Второй" not in page.text and "<td>5</td>" not in page.text
    assert "/grades/new" not in page.text
    assert client.get("/grades/new").status_code == 403
    assert client.post("/grades/new", data=PERIOD | {
        "student_id": str(student_id), "discipline_id": str(discipline_id),
    }).status_code == 403

    sign_in(client, "teacher-journal")
    assert "/grades" not in client.get("/students").text
    assert client.get("/grades").status_code == 403
    assert client.get("/grades/new").status_code == 403
    assert client.post("/grades/new", data=PERIOD).status_code == 403


def test_post_rejects_bad_period_grade_and_relationships(client, database, journal):
    sign_in(client, "admin-journal")
    response = client.post("/grades/new", data={
        "academic_year": "2026/2028", "semester": "3", "value": "4.5",
        "student_id": str(uuid4()), "discipline_id": str(uuid4()),
    })
    assert response.status_code == 400
    assert set(response.context["errors"]) == {"academic_year", "semester", "value", "student_id", "discipline_id"}
    with transaction(database) as db:
        assert db.scalar(select(Grade.id)) is None
        assert db.scalar(select(AuditLog.id).where(AuditLog.object_type == "grade")) is None


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("student_id", uuid4(), "fk_grades_student_id_students"),
        ("discipline_id", uuid4(), "fk_grades_discipline_id_disciplines"),
        ("academic_year", 9999, "ck_grades_academic_year"),
        ("semester", 0, "ck_grades_semester"),
        ("value", 6, "ck_grades_value"),
    ],
)
def test_grade_database_constraints(database, journal, field, value, constraint):
    student_id, _, discipline_id = journal
    columns = {"student_id": student_id, "discipline_id": discipline_id, "academic_year": 2026,
               "semester": 1, "value": 2}
    with pytest.raises(IntegrityError) as error, transaction(database) as db:
        db.add(Grade(**(columns | {field: value})))
    assert error.value.orig.diag.constraint_name == constraint
