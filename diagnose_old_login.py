"""Read-only: everything that references the super@123.com profile."""
import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError

HERE = os.path.dirname(os.path.abspath(__file__))
env = {}
with open(os.path.join(HERE, ".env"), encoding="utf-8") as fh:
    for line in fh:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()

URL = env["SUPABASE_URL"].rstrip("/")
KEY = env["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}",
     "Content-Type": "application/json"}
OLD = "37e16a37-e18f-4483-81c9-da9113e9ccb2"   # super@123.com
GMAIL = "5cf4b23d-2b70-4a74-a40b-27da2fe9c9ef"  # nagashreebhat242903@gmail.com


def get(path, base=f"{URL}/rest/v1/"):
    req = Request(base + path, headers=H)
    try:
        with urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "null")
    except HTTPError as e:
        return e.code, e.read().decode()


checks = [
    ("profiles", f"id=eq.{OLD}", "select=id,email,role,company_id"),
    ("supervisors", f"profile_id=eq.{OLD}", "select=id,supervisor_id,full_name,email,profile_id"),
    ("notifications", f"user_id=eq.{OLD}", "select=id,title,created_at"),
    ("audit_logs", f"user_id=eq.{OLD}", "select=id,action,created_at"),
    ("work_assignments", f"created_by=eq.{OLD}", "select=id,work_id,work_name"),
    ("employee_documents", f"uploaded_by=eq.{OLD}", "select=id,file_name"),
    ("work_status_history", f"updated_by=eq.{OLD}", "select=id,work_id,new_status"),
    ("admin_users", f"profile_id=eq.{OLD}", "select=id,is_active"),
    ("daily_work_conditions", f"supervisor_id=eq.{OLD}", "select=id"),
]
print("REFERENCES TO super@123.com PROFILE:")
for table, filt, sel in checks:
    st, rows = get(f"{table}?{filt}&{sel}")
    n = len(rows) if isinstance(rows, list) else rows
    print(f"  {table:24} -> {n}")

print("\nGMAIL PROFILE + ITS REFERENCES:")
for table, filt, sel in [
    ("profiles", f"id=eq.{GMAIL}", "select=id,email,role,company_id"),
    ("supervisors", f"profile_id=eq.{GMAIL}", "select=id,supervisor_id,full_name"),
    ("notifications", f"user_id=eq.{GMAIL}", "select=id,title"),
]:
    st, rows = get(f"{table}?{filt}&{sel}")
    print(f"  {table:24} -> {rows if not isinstance(rows, list) or len(rows) < 4 else str(len(rows)) + ' rows'}")

print("\nFK DEFINITIONS (information_schema via PostgREST is unavailable; "
      "reporting expected behaviour from supabase/*.sql instead):")
st, cols = get("supervisors?select=profile_id&id=not.is.null&limit=1")
print(f"  supervisors.profile_id sample: {cols}")
