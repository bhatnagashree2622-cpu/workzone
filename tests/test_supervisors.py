"""
WORKZONE - Supervisor Management Tests
Covers the Add Supervisor login-credential flow and the set/reset password route.
These tests exercise server-side validation without touching Supabase
(conftest disables the service client).
"""
import uuid


def _configured_client(client, app):
    """Enable routing past the 'Supabase configured' gate and open an admin session."""
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = None
    with client.session_transaction() as sess:
        sess["user"] = {
            "id": "test-user-id",
            "email": "admin@123.com",
            "access_token": "test-access-token",
            "refresh_token": "test-refresh-token",
        }
        sess["user_role"] = "admin"
        sess["user_email"] = "admin@123.com"
        sess["company_id"] = "test-company-id"
        sess.permanent = True
    return client


def test_supervisors_list_renders_login_column(client, app):
    _configured_client(client, app)
    response = client.get("/supervisors/")
    assert response.status_code == 200
    assert b"Login" in response.data
    assert b"No supervisors found" in response.data


def test_add_page_renders_login_credential_fields(client, app):
    _configured_client(client, app)
    response = client.get("/supervisors/add")
    assert response.status_code == 200
    assert b"login_email" in response.data
    assert b'name="password"' in response.data
    assert b"confirm_password" in response.data


def test_add_rejects_missing_full_name(client, app):
    _configured_client(client, app)
    response = client.post("/supervisors/add", data={
        "email": "sup@example.com",
        "mobile": "9000000001",
        "password": "secret123",
        "confirm_password": "secret123",
    })
    assert response.status_code == 200
    assert b"Full name is required" in response.data


def test_add_rejects_short_password(client, app):
    _configured_client(client, app)
    response = client.post("/supervisors/add", data={
        "full_name": "Test Supervisor",
        "email": "sup@example.com",
        "mobile": "9000000001",
        "password": "short",
        "confirm_password": "short",
    })
    assert response.status_code == 200
    assert b"at least 8 characters" in response.data


def test_add_rejects_password_mismatch(client, app):
    _configured_client(client, app)
    response = client.post("/supervisors/add", data={
        "full_name": "Test Supervisor",
        "email": "sup@example.com",
        "mobile": "9000000001",
        "password": "secret123",
        "confirm_password": "secret999",
    })
    assert response.status_code == 200
    assert b"do not match" in response.data


def test_add_never_reports_success_without_service_client(client, app):
    """No success message may appear when the auth account cannot be created."""
    _configured_client(client, app)
    response = client.post("/supervisors/add", data={
        "full_name": "Test Supervisor",
        "email": "sup@example.com",
        "mobile": "9000000001",
        "login_email": "sup@example.com",
        "password": "secret123",
        "confirm_password": "secret123",
    })
    assert response.status_code == 200
    assert b"added and login account created" not in response.data
    assert b"not configured" in response.data


def test_set_password_rejects_short_password_json(client, app):
    _configured_client(client, app)
    response = client.post(
        f"/supervisors/{uuid.uuid4()}/set-password",
        json={"password": "short"},
    )
    assert response.status_code == 400
    assert response.get_json()["success"] is False
    assert "at least 8 characters" in response.get_json()["error"]


def test_set_password_rejects_mismatch_json(client, app):
    _configured_client(client, app)
    response = client.post(
        f"/supervisors/{uuid.uuid4()}/set-password",
        json={"password": "secret123", "confirm_password": "secret999"},
    )
    assert response.status_code == 400
    assert response.get_json()["success"] is False
    assert "do not match" in response.get_json()["error"]


def test_set_password_without_service_client_returns_503(client, app):
    _configured_client(client, app)
    response = client.post(
        f"/supervisors/{uuid.uuid4()}/set-password",
        json={"password": "secret123"},
    )
    assert response.status_code == 503
    assert response.get_json()["success"] is False


def test_set_password_form_post_redirects_with_flash(client, app):
    """Plain HTML form posts get redirected back to the list, not raw JSON."""
    _configured_client(client, app)
    response = client.post(
        f"/supervisors/{uuid.uuid4()}/set-password",
        data={"password": "short", "confirm_password": "short"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"at least 8 characters" in response.data


def test_add_page_back_link_is_valid(client, app):
    """Regression: extra ')' in url_for caused TemplateSyntaxError."""
    _configured_client(client, app)
    response = client.get("/supervisors/add")
    assert response.status_code == 200
    assert b"url_for('supervisors.supervisors_list'))" not in response.data
    assert b"/supervisors/" in response.data
