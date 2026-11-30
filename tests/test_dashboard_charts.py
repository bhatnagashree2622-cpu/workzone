"""
WORKZONE - Dashboard chart regression tests.

The dashboard draws its charts from data-* attributes filled with
`| tojson`. When those attributes were DOUBLE-quoted, the JSON string
delimiters terminated the attribute early:

    data-wz-labels="["Jan", "Feb"]"   ->  attribute value is "["

JSON.parse("[") then threw inside initCharts(), the exception escaped the
forEach, and EVERY chart on the page disappeared (empty boxes, no console
output the user would notice). The attributes must be single-quoted so the
JSON survives HTML parsing.

These tests are deliberately fed non-empty STRING labels - an empty chart
renders `[]`, which contains no quotes and hides the bug (which is exactly
why the existing suite stayed green).
"""
import json
import re
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

# The buggy pattern: tojson output trapped in a double-quoted attribute.
BAD_ATTR = re.compile(r'data-wz-(?:labels|data)="[^"]*\|\s*tojson')


# ---------------------------------------------------------------------------
# Fake Supabase service - returns canned rows with string labels
# ---------------------------------------------------------------------------

class _Result:
    def __init__(self, data):
        self.data = data
        self.count = len(data)


class _Query:
    """Minimal PostgREST-style query builder: chainable, filter-ignoring."""

    def __init__(self, db, table):
        self._db = db
        self._table = table
        self._insert = None
        self._select = None

    def select(self, *cols, **kw):
        self._select = cols
        return self

    def insert(self, row):
        self._insert = row
        return self

    def update(self, changes):
        return self

    def delete(self):
        return self

    def eq(self, *a, **k):
        return self

    def gte(self, *a, **k):
        return self

    def lte(self, *a, **k):
        return self

    def in_(self, *a, **k):
        return self

    def order(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    def execute(self):
        if self._insert is not None:
            self._db.setdefault(self._table, []).append(self._insert)
            return _Result([])
        return _Result(list(self._db.get(self._table, [])))


class FakeSupabase:
    """Serves canned rows so the dashboard builds real (string) chart labels."""

    def __init__(self):
        now = datetime.utcnow()
        today = now.isoformat() + "Z"
        self._db = {
            "employees": [
                {"id": "e1", "employee_id": "EMP001", "full_name": "Asha Rao",
                 "department": "Electrical", "employment_status": "active",
                 "joining_date": "2026-01-05", "created_at": today},
                {"id": "e2", "employee_id": "EMP002", "full_name": "Ravi Kumar",
                 "department": "Civil", "employment_status": "active",
                 "joining_date": "2026-02-10", "created_at": today},
                {"id": "e3", "employee_id": "EMP003", "full_name": "Meera Joshi",
                 "department": "Electrical", "employment_status": "active",
                 "joining_date": "2026-03-15", "created_at": today},
            ],
            "supervisors": [
                {"id": "s1", "full_name": "Suresh Patil", "account_status": "active"},
            ],
            "work_assignments": [
                {"id": "w1", "work_id": "WRK-001", "work_name": "Panel wiring",
                 "work_location": "Site A", "work_date": today[:10],
                 "status": "in_progress", "created_at": today},
                {"id": "w2", "work_id": "WRK-002", "work_name": "Cable laying",
                 "work_location": "Site B", "work_date": today[:10],
                 "status": "completed", "created_at": today},
            ],
            "attendance_events": [
                {"id": "a1", "employee_id": "e1", "work_id": None,
                 "supervisor_id": "s1", "attendance_type": "login",
                 "timestamp": today, "verification_status": "verified",
                 "employees": {"full_name": "Asha Rao"}},
                {"id": "a2", "employee_id": "e1", "work_id": None,
                 "supervisor_id": "s1", "attendance_type": "logout",
                 "timestamp": today, "verification_status": "verified",
                 "employees": {"full_name": "Asha Rao"}},
            ],
            "attendance_sessions": [],
            "salary_bills": [
                {"id": "b1", "bill_number": "BILL-001", "final_amount": 25000.0,
                 "payment_status": "paid", "created_at": today,
                 "employees": {"full_name": "Asha Rao"}},
                {"id": "b2", "bill_number": "BILL-002", "final_amount": 18000.0,
                 "payment_status": "pending", "created_at": today,
                 "employees": {"full_name": "Ravi Kumar"}},
            ],
        }

    def table(self, name):
        return _Query(self._db, name)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _CanvasProbe(HTMLParser):
    """Collects every <canvas> and its data-wz-* attributes."""

    def __init__(self):
        super().__init__()
        self.canvases = []

    def handle_starttag(self, tag, attrs):
        if tag != "canvas":
            return
        data = dict(attrs)
        if "data-wz-chart" in data:
            self.canvases.append(data)


def _login_as_admin(client):
    with client.session_transaction() as sess:
        sess["user"] = {
            "id": "test-user-id",
            "email": "admin@example.com",
            "access_token": "test-access-token",
            "refresh_token": "test-refresh-token",
        }
        sess["user_role"] = "admin"
        sess["user_email"] = "admin@example.com"
        sess["company_id"] = "test-company-id"
        sess.permanent = True


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_dashboard_renders_with_data(client, app):
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = FakeSupabase()
    _login_as_admin(client)

    response = client.get("/dashboard/")
    assert response.status_code == 200


def test_dashboard_chart_attributes_survive_html_parsing(client, app):
    """Every data-wz-labels/data-wz-data attribute must be valid JSON.

    This is the regression test for the missing-charts bug: with a
    double-quoted attribute the browser hands JS "[" instead of the array,
    JSON.parse throws, and no chart is drawn.
    """
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = FakeSupabase()
    _login_as_admin(client)

    html = client.get("/dashboard/").get_data(as_text=True)

    probe = _CanvasProbe()
    probe.feed(html)

    assert len(probe.canvases) >= 4, "dashboard should expose its chart canvases"

    parsed_any = False
    for canvas in probe.canvases:
        for attr in ("data-wz-labels", "data-wz-data"):
            if attr not in canvas:
                continue
            value = canvas[attr]
            try:
                parsed = json.loads(value)
            except (ValueError, TypeError) as exc:
                raise AssertionError(
                    f"{attr}={value!r} is not valid JSON - the browser would "
                    f"hand JS a truncated string and every chart would fail "
                    f"to draw ({exc})"
                )
            assert isinstance(parsed, list), f"{attr} should be a JSON array"
            if parsed:
                parsed_any = True

    # Guard against a vacuous pass: the fixture must actually produce labels.
    labels = [json.loads(c["data-wz-labels"])
              for c in probe.canvases if "data-wz-labels" in c]
    assert any(labels), "fixture produced no labels - test proves nothing"
    assert parsed_any


def test_attendance_chart_spans_12_months_not_just_today(client, app):
    """range=today must not empty the monthly attendance line.

    The chart is a 12-month trend, but it used to be filtered by the page
    range selector (default: Today), so on any day without a login it showed
    "No attendance data yet" even though history existed. All of this
    fixture's attendance is 300 days old.
    """
    app.config["SUPABASE_CONFIGURED"] = True
    fake = FakeSupabase()
    old = (datetime.utcnow() - timedelta(days=300)).isoformat() + "Z"
    for event in fake._db["attendance_events"]:
        event["timestamp"] = old
    app.supabase_service = fake
    _login_as_admin(client)

    html = client.get("/dashboard/?range=today").get_data(as_text=True)

    assert "No attendance data yet" not in html, (
        "12-month attendance chart fell back to the empty placeholder "
        "even though attendance history exists")

    probe = _CanvasProbe()
    probe.feed(html)
    line_charts = [c for c in probe.canvases
                   if c.get("data-wz-chart") == "line"]
    assert line_charts, "attendance line chart missing"
    labels = json.loads(line_charts[0].get("data-wz-labels", "[]"))
    assert labels, "attendance line chart has no month buckets"


def test_work_status_doughnut_has_data(client, app):
    """The Work Assignment doughnut must receive real labels/data."""
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = FakeSupabase()
    _login_as_admin(client)

    html = client.get("/dashboard/").get_data(as_text=True)
    probe = _CanvasProbe()
    probe.feed(html)

    doughnuts = [c for c in probe.canvases
                 if c.get("data-wz-chart") == "doughnut"]
    assert doughnuts, "work status doughnut missing"
    labels = json.loads(doughnuts[0]["data-wz-labels"])
    data = json.loads(doughnuts[0]["data-wz-data"])
    assert labels and data and len(labels) == len(data)


def test_workzone_js_is_syntactically_valid():
    """A single syntax error kills the WHOLE file - charts, delete dialogs,
    status toggles - and fails silently in the browser (no chart, no error
    the user would see). confirmDelete once had a line-continuation backslash
    after its closing quote, which made every function here unreachable."""
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        import pytest
        pytest.skip("node not installed - cannot syntax-check JS")

    js_path = TEMPLATES_DIR.parent / "static" / "js" / "workzone.js"
    result = subprocess.run([node, "--check", str(js_path)],
                            capture_output=True, text=True)
    assert result.returncode == 0, (
        f"workzone.js has a syntax error, so NO chart or button handler "
        f"works:\n{result.stderr}")


def test_dashboard_kpi_cards_render_their_labels(client, app):
    """stat-card must show label/value, not blank tiles.

    The templates passed bare dict keys (`{label: '...'}`) which Jinja parses
    as a name lookup -> `{Undefined: ...}`, so all 8 KPI cards rendered with
    empty text.
    """
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = FakeSupabase()
    _login_as_admin(client)

    html = client.get("/dashboard/").get_data(as_text=True)

    for label in ("Total Employees", "Present Today", "Active Supervisors",
                  "Assigned Works", "Monthly Salary"):
        assert f'>{label}<' in html, f"KPI card '{label}' rendered blank"
    # The value cell must be populated too (stats.total_employees = 2 here).
    assert '<div class="stat-value">2</div>' in html


def test_stat_card_accent_is_not_painted_over_by_background():
    """bg-* on a stat card must accent the value, not the tile.

    Bootstrap's .bg-success also sets the card background, and the value was
    then coloured with the SAME variable - green number on green card. The
    white-background override must stay present for every accent class.
    """
    css = (TEMPLATES_DIR.parent / "static" / "css" / "workzone.css").read_text(
        encoding="utf-8")
    for cls in ("bg-blue", "bg-success", "bg-danger", "bg-warning",
                "bg-info", "bg-navy"):
        # one rule colours the value, a second keeps the card white
        assert css.count(f".stat-card.{cls}") >= 2, (
            f".stat-card.{cls} lost its white-background override - KPI "
            f"values would be painted in the card's own background colour")


def test_no_template_puts_tojson_in_double_quoted_attribute():
    """Static guard across ALL templates: | tojson must not sit inside a
    double-quoted attribute (single quotes are safe - tojson escapes ' and ")."""
    offenders = []
    for path in TEMPLATES_DIR.rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            if BAD_ATTR.search(line):
                offenders.append(f"{path.relative_to(TEMPLATES_DIR)}:{lineno}")
    assert not offenders, (
        "tojson output inside a double-quoted attribute breaks HTML parsing: "
        + ", ".join(offenders)
    )


def test_workzone_js_initialises_every_chart_independently():
    """One bad chart must not abort the whole init loop (it used to)."""
    js = (TEMPLATES_DIR.parent / "static" / "js" / "workzone.js").read_text(
        encoding="utf-8"
    )
    # The per-canvas try/catch that keeps a single failure local...
    assert "catch" in js.split("initCharts()")[1][:1500]
    # ...and a visible fallback when Chart.js itself never loads.
    assert 'typeof Chart === "undefined"' in js
