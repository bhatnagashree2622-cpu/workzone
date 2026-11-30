"""Read-only: confirm no row still references the deleted super@123.com id."""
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
OLD = "37e16a37-e18f-4483-81c9-da9113e9ccb2"


def get(path, base=f"{URL}/rest/v1/"):
    req = Request(base + path, headers=H)
    try:
        with urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "null")
    except HTTPError as e:
        return e.code, e.read().decode()


st, users = get("auth/v1/admin/users?per_page=50", base=f"{URL}/")
print("AUTH USERS:",
      [u.get("email") for u in users.get("users", [])] if st == 200 else st)

print("\nDANGLING REFERENCES TO THE DELETED ID (should all be 0):")
for table, col in [
    ("profiles", "id"), ("supervisors", "profile_id"),
    ("notifications", "user_id"), ("audit_logs", "user_id"),
    ("work_assignments", "created_by"), ("employee_documents", "uploaded_by"),
    ("work_status_history", "updated_by"), ("admin_users", "profile_id"),
    ("work_assignment_employees", "assigned_by"),
    ("attendance_events", "recorded_by"), ("salary_bills", "approved_by"),
]:
    st, rows = get(f"{table}?{col}=eq.{OLD}&select=id")
    n = len(rows) if isinstance(rows, list) else f"ERR {rows}"
    flag = "OK " if n == 0 else "!!!"
    print(f"  {flag} {table}.{col}: {n}")

st, sups = get("supervisors?select=supervisor_id,full_name,email,profile_id,account_status,company_id")
print("\nSUP001:", sups)
st, profs = get("profiles?select=id,email,role,company_id&order=created_at")
print("PROFILES:", profs)
st, works = get("work_assignments?select=work_id,work_name,status,supervisor_id,work_date"
                "&order=created_at.desc&limit=5")
print("WORK:", works)
