"""
WORKZONE - Route Protection Tests
Verifies the default-deny auth gate in app.py:
  - unauthenticated  -> login redirect (HTML) or 401 (XHR / JSON Accept)
  - supervisor-role  -> only the supervisor-safe endpoint set
  - admin-role       -> full access to admin modules
  - provision-demo   -> blocked outside local development (non-debug)
"""


def _configured(app):
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = None


def _login(client, role):
    with client.session_transaction() as sess:
        sess["user"] = {
            "id": "test-user-id",
            "email": f"{role}@example.com",
            "access_token": "test-access-token",
            "refresh_token": "test-refresh-token",
        }
        sess["user_role"] = role
        sess["user_email"] = f"{role}@example.com"
        sess["company_id"] = "test-company-id"
        sess.permanent = True


# ---------------------------------------------------------------------------
# Unauthenticated access
# ---------------------------------------------------------------------------

def test_unauthenticated_dashboard_redirects_to_login(client, app):
    _configured(app)
    response = client.get("/dashboard/")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_unauthenticated_supervisors_redirects_to_login(client, app):
    _configured(app)
    response = client.get("/supervisors/")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_unauthenticated_xhr_gets_json_401(client, app):
    _configured(app)
    response = client.get("/supervisors/", headers={"X-Requested-With": "XMLHttpRequest"})
    assert response.status_code == 401
    assert response.get_json()["error"] == "authentication required"


def test_unauthenticated_json_accept_gets_401(client, app):
    _configured(app)
    response = client.get("/employees/", headers={"Accept": "application/json"})
    assert response.status_code == 401


def test_unauthenticated_post_redirects_to_login(client, app):
    _configured(app)
    response = client.post("/supervisors/add", data={"full_name": "X"})
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_login_page_is_public(client, app):
    _configured(app)
    assert client.get("/auth/login").status_code == 200


def test_forgot_password_is_public(client, app):
    _configured(app)
    assert client.get("/auth/forgot-password").status_code == 200


def test_health_is_public(client, app):
    _configured(app)
    assert client.get("/health").status_code == 200


def test_profile_json_still_returns_401(client, app):
    """auth.profile self-authenticates - the gate must not turn it into a redirect."""
    _configured(app)
    response = client.get("/auth/profile")
    assert response.status_code == 401


def test_change_password_still_returns_401(client, app):
    _configured(app)
    response = client.post("/auth/change-password", json={})
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# Role separation
# ---------------------------------------------------------------------------

def test_supervisor_blocked_from_dashboard(client, app):
    _configured(app)
    _login(client, "supervisor")
    response = client.get("/dashboard/")
    assert response.status_code == 302
    assert "/notifications" in response.headers["Location"]


def test_supervisor_blocked_from_salary(client, app):
    _configured(app)
    _login(client, "supervisor")
    response = client.get("/salary/")
    assert response.status_code == 302
    assert "/notifications" in response.headers["Location"]


def test_supervisor_blocked_from_supervisor_management(client, app):
    _configured(app)
    _login(client, "supervisor")
    response = client.get("/supervisors/")
    assert response.status_code == 302
    assert "/notifications" in response.headers["Location"]


def test_supervisor_allowed_notifications(client, app):
    """Notification centre is user-scoped in notifications.py - supervisors may use it."""
    _configured(app)
    _login(client, "supervisor")
    response = client.get("/notifications/")
    assert response.status_code == 200


def test_admin_allowed_supervisors(client, app):
    _configured(app)
    _login(client, "admin")
    response = client.get("/supervisors/")
    assert response.status_code == 200


def test_admin_allowed_dashboard(client, app):
    """Admin session reaches the dashboard view (Supabase service client is None,
    so KPI queries fail soft and the page still renders)."""
    _configured(app)
    _login(client, "admin")
    response = client.get("/dashboard/")
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# Open-redirect protection on ?next=
# ---------------------------------------------------------------------------

def test_login_sanitizes_external_next(client, app):
    _configured(app)
    response = client.get("/auth/login?next=https://evil.example.com/steal")
    assert response.status_code == 200
    assert b"https://evil.example.com" not in response.data


def test_login_keeps_local_next(client, app):
    _configured(app)
    response = client.get("/auth/login?next=/supervisors/")
    assert response.status_code == 200
    assert b'value="/supervisors/"' in response.data


# ---------------------------------------------------------------------------
# provision-demo guard (was inverted before this change)
# ---------------------------------------------------------------------------

def test_provision_demo_blocked_outside_dev(client, app):
    _configured(app)
    response = client.post("/auth/provision-demo")
    assert response.status_code == 403
