"""
WORKZONE - Work Status History Tests
Covers the extended status set (accepted/rejected), the status endpoints,
and the record_status_change helper.
"""
import os
import uuid

from backend.utils.work_history import WORK_STATUSES, record_status_change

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
# Status contract
# ---------------------------------------------------------------------------

def test_work_statuses_match_spec():
    """Assigned / Accepted / In Progress / On Hold / Completed / Rejected."""
    required = {"draft", "assigned", "accepted", "in_progress", "on_hold",
                "completed", "rejected", "cancelled"}
    assert required.issubset(set(WORK_STATUSES))


# ---------------------------------------------------------------------------
# Status endpoints
# ---------------------------------------------------------------------------

def test_work_status_endpoint_rejects_unknown_status(client, app):
    _configured_admin(client, app)
    response = client.post(f"/work/{uuid.uuid4()}/status", json={"status": "bogus"})
    assert response.status_code == 400
    assert response.get_json()["success"] is False


def test_work_status_endpoint_accepts_accepted(client, app):
    """'accepted' passes validation; with no service client it fails soft (503)."""
    _configured_admin(client, app)
    response = client.post(f"/work/{uuid.uuid4()}/status",
                           json={"status": "accepted", "remarks": "supervisor confirmed"})
    assert response.status_code == 503
    assert response.get_json()["success"] is False


def test_work_status_endpoint_accepts_rejected(client, app):
    _configured_admin(client, app)
    response = client.post(f"/work/{uuid.uuid4()}/status",
                           json={"status": "rejected", "remarks": "wrong location"})
    assert response.status_code == 503


def test_assignments_status_endpoint_accepts_rejected(client, app):
    _configured_admin(client, app)
    response = client.post(f"/assignments/{uuid.uuid4()}/status",
                           json={"status": "rejected", "remarks": "duplicate"})
    assert response.status_code == 503


def test_work_status_endpoint_requires_login(client, app):
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = None
    response = client.post(f"/work/{uuid.uuid4()}/status", json={"status": "completed"})
    assert response.status_code in (302, 401)


# ---------------------------------------------------------------------------
# record_status_change helper
# ---------------------------------------------------------------------------

class _FakeTable:
    def __init__(self):
        self.payload = None

    def insert(self, payload):
        self.payload = payload
        return self

    def execute(self):
        return self


class _FakeService:
    def __init__(self):
        self.table_name = None
        self._table = _FakeTable()

    def table(self, name):
        self.table_name = name
        return self._table


def test_record_status_change_without_service_is_false(app):
    with app.test_request_context("/"):
        assert record_status_change(None, "wid", "assigned", "completed") is False


def test_record_status_change_skips_same_status(app):
    class _Boom:
        def table(self, name):
            raise AssertionError("must not touch the database when status is unchanged")
    with app.test_request_context("/"):
        assert record_status_change(_Boom(), "wid", "assigned", "assigned") is False


def test_record_status_change_requires_work_id(app):
    with app.test_request_context("/"):
        assert record_status_change(_FakeService(), None, None, "assigned") is False


def test_record_status_change_inserts_history_row(app):
    with app.test_request_context("/"):
        svc = _FakeService()
        ok = record_status_change(svc, "work-uuid", "assigned", "completed",
                                  remarks="all done")
    assert ok is True
    assert svc.table_name == "work_status_history"
    payload = svc._table.payload
    assert payload["work_id"] == "work-uuid"
    assert payload["previous_status"] == "assigned"
    assert payload["new_status"] == "completed"
    assert payload["remarks"] == "all done"
    assert payload["updated_by_type"] in ("admin", "supervisor")


# ---------------------------------------------------------------------------
# UI presence
# ---------------------------------------------------------------------------

def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def test_work_view_template_has_history_and_new_statuses():
    content = _read(os.path.join(TEMPLATES_DIR, "work", "view.html"))
    assert "Status History" in content
    assert 'value="accepted"' in content
    assert 'value="rejected"' in content
    assert 'name="remarks"' in content


def test_work_list_templates_offer_accepted_and_rejected_filter():
    for rel in ("work/list.html", "assignments/list.html"):
        content = _read(os.path.join(TEMPLATES_DIR, rel))
        assert 'value="accepted"' in content
        assert 'value="rejected"' in content


# ---------------------------------------------------------------------------
# SQL artifacts
# ---------------------------------------------------------------------------

def test_migration_file_defines_history_and_accepted_status():
    content = _read(os.path.join(SUPABASE_DIR, "migrations",
                                 "20261115120000_work_status_history.sql"))
    assert "work_status_history" in content
    assert "'accepted'" in content
    assert "'rejected'" in content
    assert "trg_work_status_history" in content
    assert "enable row level security" in content


def test_setup_sql_contains_extended_status_contract():
    content = _read(os.path.join(SUPABASE_DIR, "workzone_complete_setup.sql"))
    assert "'accepted'" in content
    assert "'rejected'" in content
    assert "create table if not exists work_status_history" in content
    assert "log_work_status_change" in content
