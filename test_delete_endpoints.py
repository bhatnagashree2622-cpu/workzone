"""End-to-end tests for the new delete endpoints.

Creates only synthetic records (a throwaway department, a throwaway
attendance event) so no real user data is destroyed. The in-use department
is exercised through the GUARD, which must refuse rather than delete.
"""
import json
import http.cookiejar
import urllib.error
import urllib.parse
import urllib.request

from dotenv import load_dotenv

load_dotenv()

BASE = "http://127.0.0.1:5000"
BOGUS = "00000000-0000-0000-0000-000000000000"

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -> {detail}" if detail else ""))


def post(path, data=None):
    body = urllib.parse.urlencode(data or {}).encode()
    req = urllib.request.Request(BASE + path, data=body, method="POST")
    try:
        with opener.open(req, timeout=30) as r:
            raw = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(raw) if raw else {}
            except ValueError:
                return r.status, {"raw": raw[:200]}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw) if raw else {}
        except ValueError:
            return e.code, {"raw": raw[:200]}


def get(path):
    req = urllib.request.Request(BASE + path)
    with opener.open(req, timeout=30) as r:
        return r.status, r.read().decode("utf-8", "replace")


# --- login -----------------------------------------------------------------
print("== login ==")
code, _ = post("/auth/login", {"email": "admin@123.com", "password": "admin123", "role": "admin"})
# urllib follows the 302 -> /dashboard/ and hands back the final 200.
check("admin login", code in (200, 302), f"HTTP {code}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


# Prove the session actually authenticated: a protected page must answer 200
# rather than 302-bouncing to /auth/login.
_direct = urllib.request.build_opener(_NoRedirect,
                                      urllib.request.HTTPCookieProcessor(cj))
try:
    with _direct.open(urllib.request.Request(BASE + "/dashboard/"), timeout=30) as r:
        dcode = r.status
except urllib.error.HTTPError as e:
    dcode = e.code
check("session authenticated", dcode == 200, f"HTTP {dcode} (302 would mean logged out)")

# --- delete buttons present on every list page -----------------------------
print("== delete buttons ==")
for page in ("/supervisors/", "/departments/", "/assignments/", "/attendance/",
             "/salary/bill-history", "/reports/history"):
    try:
        code, html = get(page)
        n = html.count("data-delete-url")
        check(f"buttons on {page}", code == 200 and n > 0, f"HTTP {code}, {n} button(s)")
    except Exception as exc:
        check(f"buttons on {page}", False, str(exc))

# --- department: guard (in use) then real create/delete cycle ---------------
print("== departments ==")
from config.settings import SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY
from supabase import create_client

svc = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

# Guard: 'painting' has employees -> must refuse
depts = svc.table("departments").select("id, name").execute().data or []
in_use = next((d for d in depts if d["name"] == "painting"), None)
if in_use:
    code, payload = post(f"/departments/{in_use['id']}/delete")
    check("in-use department refused", code == 409 and not payload.get("success"),
          f"HTTP {code}: {payload.get('error', '')[:70]}")
else:
    check("in-use department refused", False, "'painting' not found")

# Real cycle: create a throwaway department, then delete it
created = svc.table("departments").insert({
    "name": "ZZ-DELETE-TEST", "description": "synthetic", "is_active": True,
}).execute().data
dept_id = created[0]["id"]
code, payload = post(f"/departments/{dept_id}/delete")
check("synthetic department deleted", code == 200 and payload.get("success"),
      f"HTTP {code}: {payload.get('error', '')}")
left = svc.table("departments").select("id").eq("id", dept_id).execute().data or []
check("department row gone", not left, f"{len(left)} row(s) remain")

# --- 404 on unknown ids (proves every route is wired) ----------------------
print("== unknown-id handling ==")
for name, path in (
    ("supervisors", f"/supervisors/{BOGUS}/delete"),
    ("assignments", f"/assignments/{BOGUS}/delete"),
    ("attendance", f"/attendance/{BOGUS}/delete"),
    ("salary", f"/salary/{BOGUS}/delete"),
    ("reports", f"/reports/{BOGUS}/delete"),
):
    code, payload = post(path)
    check(f"{name} 404 on unknown id", code == 404, f"HTTP {code}: {payload.get('error', '')[:60]}")

# --- attendance: create synthetic event, delete, verify session re-sync ----
print("== attendance + derived session sync ==")
emp = (svc.table("employees").select("id").limit(1).execute().data or [{}])[0].get("id")
if not emp:
    check("attendance fixture", False, "no employee to attach to")
else:
    before_sessions = len(svc.table("attendance_sessions").select("id").execute().data or [])
    ev = svc.table("attendance_events").insert({
        "employee_id": emp,
        "attendance_type": "login",
        "timestamp": "2026-11-19T02:00:00+00:00",
        "verification_status": "verified",
        "location": "synthetic-test",
    }).execute().data
    ev_id = ev[0]["id"]

    # the working-hours page syncs -> a session should appear for this login
    get("/working-hours/")
    after_insert = len(svc.table("attendance_sessions").select("id").execute().data or [])
    check("session derived from new event", after_insert == before_sessions + 1,
          f"{before_sessions} -> {after_insert}")

    code, payload = post(f"/attendance/{ev_id}/delete")
    check("attendance event deleted", code == 200 and payload.get("success"),
          f"HTTP {code}: {payload.get('error', '')}")

    gone = svc.table("attendance_events").select("id").eq("id", ev_id).execute().data or []
    check("event row gone", not gone, f"{len(gone)} row(s) remain")

    get("/working-hours/")
    after_delete = len(svc.table("attendance_sessions").select("id").execute().data or [])
    check("stale session removed too", after_delete == before_sessions,
          f"{before_sessions} -> {after_delete}")

# --- summary ---------------------------------------------------------------
print("\n== summary ==")
passed = sum(1 for _, ok, _ in results if ok)
print(f"{passed}/{len(results)} passed")
failed = [n for n, ok, _ in results if not ok]
if failed:
    print("FAILED:")
    for f in failed:
        print(f"  - {f}")
    raise SystemExit(1)
print("ALL PASS")
