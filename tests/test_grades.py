from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import AuditLog, Discipline, Grade, Student, Teacher, TeachingAssignment, User
from app.db.session import transaction
from app.main import app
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
        db.add(Teacher(user_id=users["teacher-journal"].id))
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


def test_student_reads_only_own_grade_and_unassigned_teacher_sees_no_rows(client, database, journal):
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
    page = client.get("/grades")
    assert page.status_code == 200 and "Учеников Первый" not in page.text
    assert client.get("/grades/new").status_code == 200
    assert client.post("/grades/new", data=PERIOD | {
        "student_id": str(student_id), "discipline_id": str(discipline_id),
    }).status_code == 403


def test_assignments_control_teacher_read_create_and_edit(client, database, journal):
    student_id, _, discipline_id = journal
    with transaction(database) as db:
        teacher_id = db.scalar(select(User.id).where(User.login == "teacher-journal"))
        other = Discipline(name="Другая дисциплина")
        db.add(other)
        db.flush()
        other_id = other.id
        grades = [Grade(student_id=student_id, discipline_id=target, academic_year=2026, semester=2, value=2)
                  for target in (discipline_id, other_id)]
        db.add_all(grades)
        db.flush()
        own_url, other_url = [f"/grades/{grade.id}/edit" for grade in grades]

    assignment = {"teacher_id": str(teacher_id), "discipline_id": str(discipline_id)}
    sign_in(client, "admin-journal")
    assert client.post("/assignments", data=assignment, follow_redirects=False).status_code == 303
    assert client.post("/assignments", data=assignment).status_code == 400
    assert client.post(other_url, data={"value": 4}, follow_redirects=False).status_code == 303
    with transaction(database) as db:
        assignment_id = db.scalars(select(TeachingAssignment.id)).one()
    remove_url = f"/assignments/{assignment_id}/remove"

    sign_in(client, "teacher-journal")
    token = client.cookies.get("access_token")
    journal_page = client.get("/grades")
    assert own_url in journal_page.text and other_url not in journal_page.text
    form_page = client.get("/grades/new")
    assert str(discipline_id) in form_page.text and str(other_id) not in form_page.text
    assert client.post("/assignments", data=assignment).status_code == 403
    assert client.post(remove_url).status_code == 403
    assert client.post("/grades/new", data=PERIOD | {
        "student_id": str(student_id), "discipline_id": str(discipline_id),
    }, follow_redirects=False).status_code == 303
    assert client.post("/grades/new", data=PERIOD | {
        "student_id": str(student_id), "discipline_id": str(other_id),
    }).status_code == 403
    assert client.get(other_url).status_code == 403
    assert client.post(other_url, data={"value": 5}).status_code == 403
    assert client.post(own_url, data={"value": 6}).status_code == 400
    assert client.post(own_url, data={"value": 3}, follow_redirects=False).status_code == 303

    sign_in(client, "admin-journal")

    async def observe_revoke_response(scope, receive, send):
        async def send_with_commit_check(message):
            if message["type"] == "http.response.start" and message["status"] == 303:
                with transaction(database) as db:
                    assert db.get(TeachingAssignment, assignment_id) is None
            await send(message)

        await app(scope, receive, send_with_commit_check)

    observer = TestClient(observe_revoke_response, cookies=client.cookies)
    try:
        assert observer.post(remove_url, follow_redirects=False).status_code == 303
    finally:
        observer.close()
    client.cookies.clear()
    client.cookies.set("access_token", token)
    assert own_url not in client.get("/grades").text
    assert client.post(own_url, data={"value": 5}).status_code == 403

    sign_in(client, "student-journal")
    assert client.get(own_url).status_code == 403
    assert client.post(own_url, data={"value": 5}).status_code == 403
    with transaction(database) as db:
        assert db.scalars(select(TeachingAssignment)).first() is None
        assert sorted(db.scalars(select(Grade.value))) == [3, 4, 5]
        assert sorted(db.scalars(select(AuditLog.operation))) == [
            "grade.create", "grade.update", "grade.update", "teaching_assignment.create", "teaching_assignment.remove",
        ]


@pytest.mark.parametrize("unknown", ["teacher_id", "discipline_id"])
def test_database_rejects_nonexistent_assignment_reference(database, journal, unknown):
    _, _, discipline_id = journal
    with transaction(database) as db:
        teacher_id = db.scalar(select(User.id).where(User.login == "teacher-journal"))
    columns = {"teacher_id": teacher_id, "discipline_id": discipline_id} | {unknown: uuid4()}
    with pytest.raises(IntegrityError), transaction(database) as db:
        db.add(TeachingAssignment(**columns))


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
