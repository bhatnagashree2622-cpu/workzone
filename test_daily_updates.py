"""End-to-end tests for the new Daily Work Updates page (/work/updates).

Creates only a synthetic progress update row (and deletes it again), so no
real data is touched. Status-history and daily-report rows are read-only on
this page, so they are only asserted for presence/filtering.
"""
import json
import re
import http.cookiejar
import urllib.error
import urllib.parse
import urllib.request

from dotenv import load_dotenv

load_dotenv()

BASE = "http://127.0.0.1:5000"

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
check("admin login", code in (200, 302), f"HTTP {code}")

# --- the page renders ------------------------------------------------------
print("== page ==")
code, html = get("/work/updates")
check("GET /work/updates", code == 200, f"HTTP {code}")
check("page titled Daily Work Updates", "Daily Work Updates" in html)
check("no error flash", "alert-danger" not in html and "could not be loaded" not in html)
check("feed has rows", "System record" in html or "Progress" in html)


def sidebar_href(page_html, label):
    """href of the sidebar anchor whose span text is exactly `label`."""
    idx = page_html.find(">" + label + "</span>")
    if idx < 0:
        return None
    start = page_html.rfind("<a ", 0, idx)
    m = re.search(r'href="([^"]+)"', page_html[start:idx])
    return m.group(1) if m else None


# --- sidebar points at the new route --------------------------------------
print("== sidebar ==")
code, dash = get("/dashboard/")
check("sidebar links to /work/updates", sidebar_href(dash, "Daily Work Updates") == "/work/updates",
      str(sidebar_href(dash, "Daily Work Updates")))
check("Attendance Management still links to /attendance/",
      sidebar_href(dash, "Attendance Management") == "/attendance/",
      str(sidebar_href(dash, "Attendance Management")))
check("sidebar has one entry per label",
      dash.count(">Daily Work Updates<") == 1, str(dash.count(">Daily Work Updates<")))

# --- filters ---------------------------------------------------------------
print("== filters ==")
code, all_html = get("/work/updates")
counts = {}
for label in ("All", "Progress", "Status", "Reports"):
    m = re.search(label + r" \((\d+)\)", all_html)
    counts[label] = int(m.group(1)) if m else -1
check("count pills parsed", all(v >= 0 for v in counts.values()), str(counts))
check("status + report rows counted", counts["Status"] + counts["Reports"] >= 1, str(counts))

for kind in ("status", "report", "progress"):
    c, h = get(f"/work/updates?kind={kind}")
    body = h.split("<tbody>")[1].split("</tbody>")[0]
    empty = "No updates found" in body
    # progress is expected to be empty here (the row is added later in this test)
    ok = c == 200 and (empty if kind == "progress" else not empty)
    check(f"kind={kind} filters", ok, f"HTTP {c}, {'empty' if empty else 'has rows'}")

for extra in ("date_from=2020-01-01", "date_to=2099-12-31",
              "search=zzz-no-such-text", "supervisor=231ed1ae-cd46-43e5-8374-c157a42c7a0f",
              "page=1", "kind=bogus"):
    c, h = get("/work/updates?" + extra)
    check(f"GET ?{extra}", c == 200 and "Internal Server Error" not in h, f"HTTP {c}")

# --- progress update create/delete cycle -----------------------------------
print("== progress update lifecycle ==")
from config.settings import SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY
from supabase import create_client

svc = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
before = len(svc.table("work_progress_updates").select("id").execute().data or [])
sup = (svc.table("supervisors").select("id").limit(1).execute().data or [{}])[0].get("id")
work = (svc.table("work_assignments").select("id").limit(1).execute().data or [{}])[0].get("id")

row = svc.table("work_progress_updates").insert({
    "work_id": work, "supervisor_id": sup, "update_text": "synthetic feed test",
    "progress_percentage": 42,
}).execute().data
row_id = row[0]["id"]

c, h = get("/work/updates")
check("new update appears in feed", "synthetic feed test" in h and "42%" in h)
check("delete button rendered", f"/work/progress-updates/{row_id}/delete" in h)

c, payload = post(f"/work/progress-updates/{row_id}/delete")
check("delete endpoint succeeds", c == 200 and payload.get("success"),
      f"HTTP {c}: {payload.get('error', '')}")

left = svc.table("work_progress_updates").select("id").eq("id", row_id).execute().data or []
check("row gone", not left, f"{len(left)} row(s) remain")
after = len(svc.table("work_progress_updates").select("id").execute().data or [])
check("table back to baseline", after == before, f"{before} -> {after}")

c, payload = post("/work/progress-updates/00000000-0000-0000-0000-000000000000/delete")
check("404 on unknown id", c == 404, f"HTTP {c}")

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
