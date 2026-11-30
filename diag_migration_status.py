"""Read-only: report which migrations have already been applied, so the
SQL Editor run list is exactly what's still missing."""
import json
import os
from urllib.request import Request, urlopen

ROOT = os.path.dirname(os.path.abspath(__file__))
env = {}
for line in open(os.path.join(ROOT, ".env"), encoding="utf-8"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()

URL = env["SUPABASE_URL"].rstrip("/")
KEY = env["SUPABASE_SERVICE_ROLE_KEY"]
req = Request(f"{URL}/rest/v1/", headers={
    "apikey": KEY, "Authorization": f"Bearer {KEY}",
    "Accept": "application/openapi+json"})
with urlopen(req, timeout=60) as r:
    defs = json.loads(r.read().decode())["definitions"]

tables = set(defs)
print("=== migration checks ===")

# 20261117120000_drop_work_activity_logs
gone = "work_activity_logs" not in tables
print(f"  drop_work_activity_logs      : "
      f"{'APPLIED (table gone)' if gone else 'PENDING (table still exists)'}")

# 20261117130000_link_supervisor_company
if "supervisors" in tables:
    has_col = "company_id" in defs["supervisors"]["properties"]
    print(f"  link_supervisor_company      : "
          f"{'APPLIED (supervisors.company_id exists)' if has_col else 'PENDING (no company_id column)'}")

# 20261118160000_salary_bills_add_app_columns
sb = defs.get("salary_bills", {}).get("properties", {})
need = ["advance_payment", "start_date", "final_amount", "remarks", "status"]
missing = [c for c in need if c not in sb]
print(f"  salary_bills_add_app_columns : "
      f"{'APPLIED' if not missing else 'PENDING (missing: ' + ', '.join(missing) + ')'}")

# work_status_history (should already exist)
print(f"  work_status_history present  : "
      f"{'yes' if 'work_status_history' in tables else 'NO'}")

print(f"\n  total tables exposed: {len(tables)}")
