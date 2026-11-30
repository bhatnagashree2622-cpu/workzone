"""Read-only: confirm assigned employees expose a usable employees-table id
(the field the attendance picker converts into Employee.id)."""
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


def get(path):
    req = Request(f"{URL}/rest/v1/{path}", headers=H)
    try:
        with urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "null")
    except HTTPError as e:
        return e.code, e.read().decode()


# Exact query the app runs for a work assignment
st, rows = get(
    "work_assignments?select=work_id,work_name,"
    "work_assignment_employees(employee_id,employees(*))"
    "&order=created_at.desc&limit=5"
)
print(f"HTTP {st}\n")
for w in rows if isinstance(rows, list) else []:
    print(f"{w.get('work_id')} | {w.get('work_name')}")
    links = w.get("work_assignment_employees") or []
    if not links:
        print("   (no employee links)")
    for link in links:
        emp = link.get("employees")
        if not isinstance(emp, dict):
            print(f"   !! employees is {type(emp).__name__} -> row filtered out in app")
            continue
        print(f"   id={emp.get('id')}")
        print(f"   employee_id={emp.get('employee_id')} | "
              f"full_name={emp.get('full_name')} | "
              f"designation={emp.get('designation')}")
        ok = bool(emp.get("id"))
        print(f"   -> usable Employee.id: {'OK' if ok else 'EMPTY (attendance would fail)'}")
    print()
