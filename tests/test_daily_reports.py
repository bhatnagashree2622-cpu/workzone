"""
WORKZONE - Daily Report Approval + Scheduler Tests
Covers the /work/daily-reports listing, the report review endpoint,
and the background scheduler (deadline alerts / missing-report reminders).
The service client is None under pytest, so DB-touching paths fail soft.
"""
import os
import uuid

from backend.services import scheduler as sched

TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
SUPABASE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "supabase")


def _configured_admin(client, app):
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = None
    with client.session_transaction() as sess:
        sess["user"] = {
            "id": "test-user-id",
            "email": "admin@123.com",
            "access_token": "t",
            "refresh_token": "r",
        }
        sess["user_role"] = "admin"
        sess.permanent = True
    return client


# ---------------------------------------------------------------------------
# Daily reports listing
# ---------------------------------------------------------------------------

def test_daily_reports_page_renders(client, app):
    _configured_admin(client, app)
    response = client.get("/work/daily-reports")
    assert response.status_code == 200
    assert b"Daily Work Reports" in response.data
    assert b"Review Status" in response.data
    assert b"No daily reports found" in response.data


def test_daily_reports_page_requires_login(client, app):
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = None
    response = client.get("/work/daily-reports")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_daily_reports_page_rejects_supervisor_role(client, app):
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = None
    with client.session_transaction() as sess:
        sess["user"] = {"id": "sup-id", "email": "sup@example.com",
                        "access_token": "t", "refresh_token": "r"}
        sess["user_role"] = "supervisor"
        sess.permanent = True
    response = client.get("/work/daily-reports")
    assert response.status_code == 302
    assert "/notifications" in response.headers["Location"]


def test_daily_reports_page_filters_are_echoed(client, app):
    _configured_admin(client, app)
    response = client.get("/work/daily-reports?approval=pending&date_from=2026-11-01&search=site")
    assert response.status_code == 200
    assert b'value="pending"' in response.data
    assert b'value="2026-11-01"' in response.data
    assert b'value="site"' in response.data


# ---------------------------------------------------------------------------
# Review endpoint
# ---------------------------------------------------------------------------

def test_review_rejects_invalid_decision(client, app):
    _configured_admin(client, app)
    response = client.post(f"/work/{uuid.uuid4()}/conditions/{uuid.uuid4()}/review",
                           json={"decision": "maybe"})
    assert response.status_code == 400
    assert response.get_json()["success"] is False


def test_review_reject_requires_remarks(client, app):
    _configured_admin(client, app)
    response = client.post(f"/work/{uuid.uuid4()}/conditions/{uuid.uuid4()}/review",
                           json={"decision": "rejected"})
    assert response.status_code == 400
    assert "reason" in response.get_json()["error"].lower()


def test_review_without_service_fails_soft(client, app):
    _configured_admin(client, app)
    response = client.post(f"/work/{uuid.uuid4()}/conditions/{uuid.uuid4()}/review",
                           json={"decision": "approved"})
    assert response.status_code == 503
    assert response.get_json()["success"] is False


def test_review_reject_with_remarks_without_service_fails_soft(client, app):
    _configured_admin(client, app)
    response = client.post(f"/work/{uuid.uuid4()}/conditions/{uuid.uuid4()}/review",
                           json={"decision": "rejected", "remarks": "photos missing"})
    assert response.status_code == 503


def test_review_workless_route_without_service_fails_soft(client, app):
    """Reports whose work was deleted are reviewed without a work_id segment."""
    _configured_admin(client, app)
    response = client.post(f"/work/conditions/{uuid.uuid4()}/review",
                           json={"decision": "approved"})
    assert response.status_code == 503


def test_review_requires_login(client, app):
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = None
    response = client.post(f"/work/{uuid.uuid4()}/conditions/{uuid.uuid4()}/review",
                           json={"decision": "approved"})
    assert response.status_code in (302, 401)


def test_review_requires_login_json(client, app):
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = None
    response = client.post(f"/work/{uuid.uuid4()}/conditions/{uuid.uuid4()}/review",
                           json={"decision": "approved"},
                           headers={"Accept": "application/json"})
    assert response.status_code == 401


def test_review_accepts_form_encoded_payload(client, app):
    _configured_admin(client, app)
    response = client.post(f"/work/{uuid.uuid4()}/conditions/{uuid.uuid4()}/review",
                           data={"decision": "approved", "remarks": "ok"})
    assert response.status_code == 503  # validation passed, no service client


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------

def test_scheduler_disabled_during_tests(app):
    """conftest exports WORKZONE_DISABLE_SCHEDULER=1 before create_app()."""
    assert os.environ.get("WORKZONE_DISABLE_SCHEDULER") == "1"
    assert sched.scheduler_disabled(app) is True
    assert sched.start_scheduler(app) is None


def test_scheduler_disabled_by_testing_flag(app, monkeypatch):
    monkeypatch.delenv("WORKZONE_DISABLE_SCHEDULER", raising=False)
    app.config["TESTING"] = True
    assert sched.scheduler_disabled(app) is True
    assert sched.start_scheduler(app) is None


def test_scans_return_zero_without_service(app):
    app.supabase_service = None
    assert sched.scan_deadlines(app) == 0
    assert sched.scan_missing_reports(app) == 0


def test_deadline_scan_notifies_due_today(app):
    """End-to-end scan against a fake service: one due-today notification."""
    class _Res:
        def __init__(self, data=None):
            self.data = data

    class _Table:
        def __init__(self, name, rows):
            self.name = name
            self.rows = rows
            self.inserted = []

        def select(self, *a, **k):
            return self

        def in_(self, *a, **k):
            return self

        def not_(self):
            return self

        def is_(self, *a, **k):
            return self

        def eq(self, *a, **k):
            return self

        def gte(self, *a, **k):
            return self

        def limit(self, *a, **k):
            return self

        def single(self):
            return self

        def execute(self):
            if self.name == "notifications":
                # dedupe query: no prior notification today
                return _Res([])
            if self.name == "supervisors":
                return _Res({"profile_id": "profile-1"})
            return _Res(self.rows)

        def insert(self, payload):
            self.inserted.append(payload)
            return self

    from datetime import date, timedelta
    today = date.today()
    work = {
        "id": "w-1",
        "work_id": "WK1",
        "work_name": "Painting",
        "supervisor_id": "s-1",
        "status": "assigned",
        "work_date": today.isoformat(),
        "start_date": None,
        "end_date": None,
    }

    class _Svc:
        def __init__(self):
            self.tables = {
                "work_assignments": _Table("work_assignments", [work]),
                "supervisors": _Table("supervisors", None),
                "notifications": _Table("notifications", None),
            }
            self.inserted = self.tables["notifications"].inserted

        def table(self, name):
            return self.tables[name]

    app.supabase_service = _Svc()
    created = sched.scan_deadlines(app)
    assert created == 1
    assert app.supabase_service.inserted[0]["type"] == "deadline_due_today"
    assert app.supabase_service.inserted[0]["user_id"] == "profile-1"


def test_deadline_scan_skips_far_future_work(app):
    from datetime import date, timedelta
    class _Res:
        def __init__(self, data=None):
            self.data = data

    class _Table:
        def __init__(self, name, rows):
            self.name = name
            self.rows = rows
            self.inserted = []

        def select(self, *a, **k): return self
        def in_(self, *a, **k): return self
        def not_(self): return self
        def is_(self, *a, **k): return self
        def eq(self, *a, **k): return self
        def gte(self, *a, **k): return self
        def limit(self, *a, **k): return self
        def single(self): return self
        def insert(self, payload):
            self.inserted.append(payload)
            return self
        def execute(self):
            if self.name == "notifications":
                return _Res([])
            if self.name == "supervisors":
                return _Res({"profile_id": "profile-1"})
            return _Res(self.rows)

    future = (date.today() + timedelta(days=10)).isoformat()
    work = {"id": "w-2", "work_id": "WK2", "work_name": "Roofing",
            "supervisor_id": "s-1", "status": "assigned",
            "work_date": future, "start_date": None, "end_date": None}

    class _Svc:
        def __init__(self):
            self.tables = {
                "work_assignments": _Table("work_assignments", [work]),
                "supervisors": _Table("supervisors", None),
                "notifications": _Table("notifications", None),
            }
            self.inserted = self.tables["notifications"].inserted

        def table(self, name):
            return self.tables[name]

    app.supabase_service = _Svc()
    assert sched.scan_deadlines(app) == 0
    assert app.supabase_service.inserted == []


# ---------------------------------------------------------------------------
# UI presence
# ---------------------------------------------------------------------------

def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def test_daily_reports_template_has_review_ui():
    content = _read(os.path.join(TEMPLATES_DIR, "work", "daily_reports.html"))
    assert "reviewModal" in content
    assert "openReview" in content
    assert 'name="approval"' in content
    assert "Approve" in content and "Reject" in content


def test_work_view_template_has_report_review_ui():
    content = _read(os.path.join(TEMPLATES_DIR, "work", "view.html"))
    assert "reviewModal" in content
    assert "openReview" in content
    assert "admin_remarks" in content
    assert "approval_status" in content or "appr" in content


def test_sidebar_links_to_daily_reports():
    content = _read(os.path.join(TEMPLATES_DIR, "components", "sidebar.html"))
    assert "work.daily_reports" in content
    assert "Daily Reports" in content


# ---------------------------------------------------------------------------
# SQL artifacts
# ---------------------------------------------------------------------------

def test_migration_defines_approval_columns():
    content = _read(os.path.join(SUPABASE_DIR, "migrations",
                                 "20261115140000_daily_report_approval.sql"))
    assert "approval_status" in content
    assert "admin_remarks" in content
    assert "approved_by" in content
    assert "approved_at" in content
    assert "'pending','approved','rejected'" in content


def test_setup_sql_contains_approval_workflow():
    content = _read(os.path.join(SUPABASE_DIR, "workzone_complete_setup.sql"))
    assert "approval_status text default 'pending'" in content
    assert "idx_daily_conditions_approval" in content


def test_scheduler_module_has_both_jobs():
    assert callable(sched.scan_deadlines)
    assert callable(sched.scan_missing_reports)
    assert callable(sched.start_scheduler)
    assert "deadline_overdue" in _read(
        os.path.join("backend", "services", "scheduler.py"))
    assert "daily_report_reminder" in _read(
        os.path.join("backend", "services", "scheduler.py"))


def test_requirements_include_apscheduler():
    content = _read(os.path.join(os.path.dirname(TEMPLATES_DIR), "requirements.txt"))
    assert "apscheduler" in content.lower()
