from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import AuditLog, CurriculumItem, Discipline, User
from app.db.session import transaction
from app.security import hash_password

pytestmark = pytest.mark.integration
PLAN = {
    "specialty": "Информационные системы",
    "semester": "3",
    "hours": "72",
    "reporting_form": "Экзамен",
}


def sign_in(client, database, role):
    with transaction(database) as db:
        db.add(User(login=f"plan-{role}", password_hash=hash_password("plan-test-2026"), role=role))
    response = client.post(
        "/login", data={"login": f"plan-{role}", "password": "plan-test-2026"}, follow_redirects=False
    )
    assert response.status_code == 303


def seed_discipline(database, name="Базы данных"):
    with transaction(database) as db:
        discipline = Discipline(name=name)
        db.add(discipline)
        db.flush()
        return discipline.id


def test_administrator_creates_and_renames_discipline(client, database):
    sign_in(client, database, "administrator")
    response = client.post("/curriculum/disciplines/new", data={"name": "  Базы данных  "}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/curriculum?saved=1"
    duplicate = client.post("/curriculum/disciplines/new", data={"name": "Базы данных"})
    assert duplicate.status_code == 400
    assert "Дисциплина с таким названием уже есть" in duplicate.text
    with transaction(database) as db:
        discipline_id = db.scalar(select(Discipline.id).where(Discipline.name == "Базы данных"))

    url = f"/curriculum/disciplines/{discipline_id}/edit"
    assert 'value="Базы данных"' in client.get(url).text
    renamed = client.post(url, data={"name": "Проектирование баз данных"}, follow_redirects=False)
    assert renamed.status_code == 303
    with transaction(database) as db:
        assert db.get(Discipline, discipline_id).name == "Проектирование баз данных"
        assert set(db.scalars(select(AuditLog.operation).where(AuditLog.object_id == discipline_id))) == {
            "discipline.create", "discipline.update"
        }


def test_curriculum_create_update_and_filter_by_discipline(client, database):
    sign_in(client, database, "administrator")
    discipline_id = seed_discipline(database)
    other_id = seed_discipline(database, "Математика")
    data = PLAN | {"discipline_id": str(discipline_id)}
    for form in (
        data,
        data | {"specialty": "Прикладная информатика", "hours": "36", "reporting_form": "Зачёт"},
        data | {"discipline_id": str(other_id), "specialty": "Другая специальность"},
    ):
        response = client.post("/curriculum/items/new", data=form, follow_redirects=False)
        assert response.status_code == 303

    with transaction(database) as db:
        item_id = db.scalar(select(CurriculumItem.id).where(
            CurriculumItem.discipline_id == discipline_id, CurriculumItem.specialty == data["specialty"],
        ))
    url = f"/curriculum/items/{item_id}/edit"
    assert 'value="72"' in client.get(url).text
    edited = client.post(url, data=data | {"hours": "60", "reporting_form": "Дифзачёт"}, follow_redirects=False)
    assert edited.status_code == 303

    page = client.get("/curriculum", params={"discipline_id": str(discipline_id)})
    assert page.status_code == 200
    assert "Информационные системы" in page.text and "Прикладная информатика" in page.text
    assert "<td>60</td>" in page.text and "<td>36</td>" in page.text
    assert "<td>Дифзачёт</td>" in page.text and "<td>Зачёт</td>" in page.text
    assert "Другая специальность" not in page.text
    assert "Другая специальность" in client.get("/curriculum").text

    with transaction(database) as db:
        item = db.get(CurriculumItem, item_id)
        assert (item.discipline_id, item.semester, item.hours, item.reporting_form) == (
            discipline_id, 3, 60, "Дифзачёт",
        )
        assert set(db.scalars(select(AuditLog.operation).where(AuditLog.object_id == item_id))) == {
            "curriculum_item.create", "curriculum_item.update"
        }


@pytest.mark.parametrize("role", ["student", "teacher"])
def test_reader_can_view_curriculum_but_cannot_write(client, database, role):
    discipline_id = seed_discipline(database)
    with transaction(database) as db:
        item = CurriculumItem(
            specialty=PLAN["specialty"], discipline_id=discipline_id, semester=3, hours=72,
            reporting_form=PLAN["reporting_form"],
        )
        db.add(item)
        db.flush()
        item_id = item.id
    sign_in(client, database, role)
    listing = client.get("/curriculum", params={"discipline_id": str(discipline_id)})
    assert listing.status_code == 200
    assert "<td>72</td>" in listing.text
    assert "Добавить элемент плана" not in listing.text
    for url in (
        "/curriculum/disciplines/new", f"/curriculum/disciplines/{discipline_id}/edit",
        "/curriculum/items/new", f"/curriculum/items/{item_id}/edit",
    ):
        assert client.get(url).status_code == 403
        assert client.post(url, data=PLAN).status_code == 403


def test_invalid_plan_does_not_write(client, database):
    sign_in(client, database, "administrator")
    response = client.post("/curriculum/items/new", data={
        "discipline_id": str(uuid4()), "specialty": " ", "semester": "0",
        "hours": "2147483648", "reporting_form": "",
    })
    assert response.status_code == 400
    assert set(response.context["errors"]) == {"discipline_id", "specialty", "semester", "hours", "reporting_form"}
    assert client.get("/curriculum", params={"discipline_id": "invalid"}).status_code == 400
    with transaction(database) as db:
        assert db.scalar(select(CurriculumItem.id)) is None
        assert db.scalar(select(AuditLog.id)) is None


def test_database_rejects_missing_discipline(database):
    with pytest.raises(IntegrityError), transaction(database) as db:
        db.add(CurriculumItem(
            discipline_id=uuid4(), specialty=PLAN["specialty"], semester=3, hours=72,
            reporting_form=PLAN["reporting_form"],
        ))
