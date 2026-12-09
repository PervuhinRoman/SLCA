"""APP-05 acceptance tests for FR-14, access restrictions and audit."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import AuditLog, RefreshSession, Student, Teacher, User
from app.db.session import transaction
from app.main import app
from app.security import hash_password, token_digest, valid_new_password, verify_password

ADMIN_PASSWORD = "fixture-admin-05"
USER_PASSWORD = "fixture-user-05"
TEMPORARY_PASSWORD = "fixture-temporary-05"
NEW_PASSWORD = "fixture-new-05"


@pytest.fixture
def operator(client, database):
    with transaction(database) as session:
        admin = User(login="operator", role="administrator", password_hash=hash_password(ADMIN_PASSWORD))
        session.add(admin)
        session.flush()
        admin_id = admin.id
    assert sign_in(client, "operator", ADMIN_PASSWORD).status_code == 303
    return client, admin_id


@pytest.fixture
def browser(client):
    with TestClient(app, follow_redirects=False) as other:
        yield other


def sign_in(browser, login, password=USER_PASSWORD):
    return browser.post("/login", data={"login": login, "password": password}, follow_redirects=False)


def create_account(admin, role):
    response = admin.post("/users/new", data={
        "login": "new-user", "role": role, "password": USER_PASSWORD,
    }, follow_redirects=False)
    assert response.status_code == 303
    return response.headers["location"]


def account_id(path):
    return UUID(path.rsplit("/", 1)[-1])


@pytest.mark.parametrize(("password", "valid"), [
    ("x" * 7, False), ("x" * 8, True), ("я" * 36, True),
    ("я" * 37, False), ("x" * 8 + "\0", False),
])
def test_password_validation_respects_bcrypt_byte_limit(password, valid):
    assert valid_new_password(password) is valid


@pytest.mark.integration
def test_admin_creates_teacher_who_can_sign_in(operator, browser, database):
    admin, admin_id = operator
    assert admin.get("/users/new").status_code == 200
    path = create_account(admin, "teacher")
    user_id = account_id(path)

    with transaction(database) as session:
        user = session.get(User, user_id)
        assert session.get(Teacher, user_id) is not None
        assert user.role == "teacher" and user.is_active
        assert user.password_hash != USER_PASSWORD and verify_password(USER_PASSWORD, user.password_hash)
        audit = session.scalar(select(AuditLog).where(AuditLog.object_id == user_id))
        assert (audit.user_id, audit.operation, audit.result) == (admin_id, "user.create", "success")

    assert "new-user" in admin.get("/users").text
    assert sign_in(browser, "new-user").status_code == 303
    assert browser.get("/students").status_code == 200


@pytest.mark.integration
def test_role_change_applies_to_the_next_request(operator, browser, database):
    admin, _ = operator
    path = create_account(admin, "student")
    assert sign_in(browser, "new-user").status_code == 303
    access = browser.cookies["access_token"]
    assert browser.get("/audit").status_code == 403

    assert admin.post(f"{path}/role", data={"role": "administrator"}, follow_redirects=False).status_code == 303
    assert browser.get("/audit").status_code == 200
    assert browser.cookies["access_token"] == access
    assert admin.post(f"{path}/role", data={"role": "teacher"}, follow_redirects=False).status_code == 303
    assert browser.get("/audit").status_code == 403
    assert browser.get("/users").status_code == 403
    with transaction(database) as session:
        assert session.get(Teacher, account_id(path)) is not None
    assert "user.role_change" in admin.get("/audit").text


@pytest.mark.integration
def test_block_revokes_all_refresh_sessions_and_unblock_requires_new_login(operator, browser, database):
    admin, _ = operator
    path = create_account(admin, "student")
    assert sign_in(browser, "new-user").status_code == 303
    first_refresh = browser.cookies["refresh_token"]
    assert sign_in(browser, "new-user").status_code == 303
    access, refresh = browser.cookies["access_token"], browser.cookies["refresh_token"]

    assert admin.post(f"{path}/status", data={"status": "blocked"}, follow_redirects=False).status_code == 303
    assert browser.get("/students").headers["location"] == "/login"
    assert browser.post("/refresh").headers["location"] == "/login"
    assert sign_in(browser, "new-user").status_code == 403
    with transaction(database) as session:
        rows = session.scalars(select(RefreshSession).where(RefreshSession.user_id == account_id(path))).all()
        assert {row.token_digest for row in rows} == {token_digest(first_refresh), token_digest(refresh)}
        assert all(row.revoked_at is not None for row in rows)

    assert admin.post(f"{path}/status", data={"status": "active"}, follow_redirects=False).status_code == 303
    assert browser.get("/students", headers={"Cookie": f"access_token={access}"}).headers["location"] == "/login"
    assert browser.post("/refresh", headers={"Cookie": f"refresh_token={refresh}"}).headers["location"] == "/login"
    assert sign_in(browser, "new-user").status_code == 303
    assert browser.get("/students").status_code == 200
    audit = admin.get("/audit").text
    assert "user.block" in audit and "user.unblock" in audit


@pytest.mark.integration
def test_admin_initiates_reset_and_temporary_password_is_single_use(operator, browser, database):
    admin, _ = operator
    path = create_account(admin, "student")
    assert sign_in(browser, "new-user").status_code == 303
    access = browser.cookies["access_token"]
    refresh = browser.cookies["refresh_token"]
    reset = admin.post(f"{path}/password-reset", data={"temporary_password": TEMPORARY_PASSWORD},
                       follow_redirects=False)
    assert reset.status_code == 303 and TEMPORARY_PASSWORD not in admin.get(path).text
    assert sign_in(browser, "new-user").status_code == 401
    assert browser.get("/students").headers["location"] == "/login"
    assert browser.post("/refresh").headers["location"] == "/login"
    assert sign_in(browser, "new-user", TEMPORARY_PASSWORD).headers["location"] == "/password-reset"
    assert not browser.cookies.get("access_token")
    assert browser.get("/password-reset").status_code == 200

    form = {"login": "new-user", "temporary_password": TEMPORARY_PASSWORD, "new_password": NEW_PASSWORD}
    assert browser.post("/password-reset", data=form | {"temporary_password": "wrong"}).status_code == 400
    assert browser.post("/password-reset", data=form).headers["location"] == "/login?password_changed=1"
    assert browser.post("/password-reset", data=form).status_code == 400
    assert sign_in(browser, "new-user", TEMPORARY_PASSWORD).status_code == 401
    assert browser.get("/students", headers={"Cookie": f"access_token={access}"}).headers["location"] == "/login"
    assert browser.post("/refresh", headers={"Cookie": f"refresh_token={refresh}"}).headers["location"] == "/login"
    assert sign_in(browser, "new-user", NEW_PASSWORD).status_code == 303
    assert browser.get("/students").status_code == 200
    with transaction(database) as session:
        account = session.get(User, account_id(path))
        assert not account.password_reset_pending
        assert account.password_hash != NEW_PASSWORD and verify_password(NEW_PASSWORD, account.password_hash)
    audit = admin.get("/audit").text
    assert "user.password_reset" in audit
    assert TEMPORARY_PASSWORD not in audit and NEW_PASSWORD not in audit


@pytest.mark.integration
@pytest.mark.parametrize("role", ["student", "teacher"])
def test_non_admin_cannot_reach_admin_pages_or_submit_changes(operator, browser, role):
    admin, admin_id = operator
    path = create_account(admin, role)
    assert sign_in(browser, "new-user").status_code == 303

    for url in ("/users", "/users/new", path, "/audit"):
        assert browser.get(url).status_code == 403
    for url, data in (
        ("/users/new", {"login": "unauthorized", "role": "administrator", "password": USER_PASSWORD}),
        (f"/users/{admin_id}/role", {"role": "student"}),
        (f"/users/{admin_id}/status", {"status": "blocked"}),
        (f"/users/{admin_id}/password-reset", {"temporary_password": TEMPORARY_PASSWORD}),
    ):
        assert browser.post(url, data=data).status_code == 403
    assert admin.get("/audit").status_code == 200


@pytest.mark.integration
def test_student_profile_links_once_to_existing_account(operator, browser, database):
    admin, _ = operator
    path = create_account(admin, "student")
    user_id = account_id(path)
    assert f"/students/new?account={user_id}" in admin.get(path).text
    form = admin.get(f"/students/new?account={user_id}")
    assert f'name="account_id" value="{user_id}"' in form.text
    data = {"account_id": str(user_id), "last_name": "Иванов", "first_name": "Иван",
            "admission_year": "2025", "education_form": "очная", "group_name": "TEST-05"}
    assert admin.post("/students/new", data=data, follow_redirects=False).status_code == 303
    assert admin.post("/students/new", data=data, follow_redirects=False).status_code == 409
    with transaction(database) as session:
        profiles = session.scalars(select(Student).where(Student.user_id == user_id)).all()
        assert len(profiles) == 1
        assert profiles[0].last_name == "Иванов"
    assert sign_in(browser, "new-user").status_code == 303
    assert "Иванов" in browser.get("/students").text


@pytest.mark.integration
def test_invalid_or_duplicate_account_and_self_lock_leave_state_unchanged(operator, database):
    admin, admin_id = operator
    path = create_account(admin, "student")
    candidate = {"login": "new-user", "role": "teacher", "password": USER_PASSWORD}
    assert admin.post("/users/new", data=candidate).status_code == 400
    assert admin.post("/users/new", data=candidate | {"login": "bad login"}).status_code == 400
    assert admin.post("/users/new", data=candidate | {"login": "other", "role": "root"}).status_code == 400
    assert admin.post(f"/users/{admin_id}/status", data={"status": "blocked"}).status_code == 400
    assert admin.post(f"/users/{admin_id}/role", data={"role": "student"}).status_code == 400
    with transaction(database) as session:
        assert session.scalars(select(AuditLog.operation)).all() == ["user.create"]
        assert session.get(User, admin_id).is_active
        assert session.get(User, account_id(path)).role == "student"
