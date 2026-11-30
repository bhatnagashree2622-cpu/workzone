"""Read-only diagnostic: why assigned work does not appear in the Supervisor App.

Prints, from the LIVE Supabase project:
  1. supervisors rows (id, SUP code, profile_id, status, company)
  2. profiles (id, email, role, company)
  3. latest work_assignments (supervisor_id, status, work_date, company_id)
  4. the match between each assignment's supervisor and the supervisors table
Nothing is written.
"""
import os
import sys
from datetime import datetime, timezone

try:
    import requests  # noqa: F401
except ImportError:
    requests = None
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def _get(url):
    req = Request(url, headers=H)
    try:
        with urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8")
    except HTTPError as e:
        return e.code, e.read().decode("utf-8")

# --- load .env ---------------------------------------------------------------
env = {}
with open(os.path.join(os.path.dirname(__file__), ".env"), encoding="utf-8") as fh:
    for line in fh:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()

URL = env.get("SUPABASE_URL", "").rstrip("/")
KEY = env.get("SUPABASE_SERVICE_ROLE_KEY") or env.get("SUPABASE_ANON_KEY")
if not URL or not KEY:
    sys.exit("SUPABASE_URL / key missing from .env")

H = {"apikey": KEY, "Authorization": f"Bearer {KEY}",
     "Content-Type": "application/json"}


def q(table, select="*", order=None, limit=50, extra=None):
    url = f"{URL}/rest/v1/{table}?select={select}&limit={limit}"
    if order:
        url += f"&order={order}"
    if extra:
        url += extra
    status, body = _get(url)
    if status != 200:
        print(f"  !! {table}: HTTP {status} {body[:300]}")
        return []
    return json.loads(body)


print("=" * 78)
print("1) SUPERVISORS")
sups = q("supervisors", "id,supervisor_id,full_name,email,profile_id,"
                         "account_status,company_id,created_at",
         order="created_at.asc")
for s in sups:
    print(f"  {s.get('supervisor_id')} | {s.get('full_name')} "
          f"| id={s.get('id')}\n"
          f"      profile_id={s.get('profile_id')} "
          f"| status={s.get('account_status')} | company={s.get('company_id')}")

print("\n2) PROFILES (auth-linked)")
profs = q("profiles", "id,email,role,company_id,created_at",
          order="created_at.asc", limit=100)
for p in profs:
    print(f"  {p.get('email')} | role={p.get('role')} | id={p.get('id')} "
          f"| company={p.get('company_id')}")

print("\n3) WORK ASSIGNMENTS (latest 20)")
works = q("work_assignments",
          "id,work_id,work_name,status,supervisor_id,company_id,work_date,"
          "start_date,end_date,created_at",
          order="created_at.desc", limit=20)
sup_by_id = {s["id"]: s for s in sups}
for w in works:
    sid = w.get("supervisor_id")
    s = sup_by_id.get(sid)
    print(f"  {w.get('work_id')} | {w.get('work_name')} | status={w.get('status')}")
    print(f"      supervisor_id={sid}")
    if s:
        print(f"      -> {s.get('supervisor_id')} ({s.get('full_name')}) "
              f"profile_id={s.get('profile_id')} status={s.get('account_status')}")
    else:
        print("      -> NO SUCH SUPERVISORS ROW (dangling/none)")
    print(f"      company={w.get('company_id')} date={w.get('work_date')} "
          f"created={w.get('created_at')}")

print("\n4) CROSS-CHECK")
prof_ids = {p["id"] for p in profs}
for s in sups:
    pid = s.get("profile_id")
    if not pid:
        print(f"  [!] {s.get('supervisor_id')}: profile_id IS NULL -> the app "
              f"cannot resolve this supervisor (resolveSupervisor fails, and "
              f"current_supervisor_id() returns NULL -> RLS hides all work).")
    elif pid not in prof_ids:
        print(f"  [!] {s.get('supervisor_id')}: profile_id {pid} does not "
              f"exist in profiles.")
    else:
        p = next(x for x in profs if x["id"] == pid)
        print(f"  [OK] {s.get('supervisor_id')} <- {p.get('email')} "
              f"(role={p.get('role')})")

unassigned_sup = [w for w in works if not w.get("supervisor_id")]
if unassigned_sup:
    print(f"  [!] {len(unassigned_sup)} assignment(s) have supervisor_id NULL "
          f"(created as draft) - invisible to any app user.")
print("=" * 78)
