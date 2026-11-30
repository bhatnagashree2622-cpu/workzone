"""
WORKZONE - Repair only (non-destructive, idempotent). Run after backup script.
"""
import json
import os
import urllib.request
import urllib.error

# Credentials come from the environment / .env - never from source control.
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
except Exception:
    pass

URL = os.environ.get("SUPABASE_URL", "")
SRK = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
if not URL or not SRK:
    raise SystemExit("Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the environment (or .env) first.")

COMPANY_ID = "11111111-1111-1111-1111-111111111111"
ADMIN_AUTH_ID = "0669c9a7-49d9-4a30-ae47-4995cc02b0ba"      # admin@123.com
SUPER_AUTH_ID = "37e16a37-e18f-4483-81c9-da9113e9ccb2"      # super@123.com
SUPERVISOR_ROW_ID = "77777777-7777-7777-7777-777777777777"  # SUP001

BUCKETS = [
    "company-assets", "employee-photos", "employee-documents", "work-documents",
    "attendance-photos", "work-condition-photos", "generated-reports", "salary-bills",
]

HDRS = {"apikey": SRK, "Authorization": f"Bearer {SRK}", "Content-Type": "application/json"}


def req(method, path, body=None, headers=None):
    """body is the JSON payload; headers are EXTRA headers."""
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(URL + path, data=data, method=method,
                               headers={**HDRS, **(headers or {})})
    try:
        with urllib.request.urlopen(r) as resp:
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


print("== REPAIR (additive, idempotent) ==")

# 2a. profiles rows for the two existing auth users (id = auth user id)
profiles = [
    {"id": ADMIN_AUTH_ID, "company_id": COMPANY_ID, "email": "admin@123.com",
     "full_name": "Administrator", "role": "admin", "is_active": True},
    {"id": SUPER_AUTH_ID, "company_id": COMPANY_ID, "email": "super@123.com",
     "full_name": "Field Supervisor", "role": "supervisor", "is_active": True},
]
status, body = req("POST", "/rest/v1/profiles?on_conflict=id", profiles,
                   {"Prefer": "resolution=merge-duplicates,return=representation"})
print(f"  profiles upsert: HTTP {status} -> {len(body) if isinstance(body, list) else body}")

# 2b. admin_users row for the admin profile (only if absent)
status, existing = req("GET", f"/rest/v1/admin_users?select=id&profile_id=eq.{ADMIN_AUTH_ID}")
if isinstance(existing, list) and not existing:
    status, body = req("POST", "/rest/v1/admin_users",
                       {"profile_id": ADMIN_AUTH_ID, "is_active": True,
                        "permissions": {"all": True}},
                       {"Prefer": "return=representation"})
    print(f"  admin_users insert: HTTP {status} -> {body}")
else:
    print("  admin_users row already present - skipped")

# 2c. Link the supervisor record to its profile
status, body = req("PATCH", f"/rest/v1/supervisors?id=eq.{SUPERVISOR_ROW_ID}",
                   {"profile_id": SUPER_AUTH_ID},
                   {"Prefer": "return=representation"})
print(f"  supervisors.profile_id link: HTTP {status} "
      f"-> profile_id={body[0]['profile_id'] if isinstance(body, list) and body else body}")

# 2d. Backfill NULL company_id
for t in ("employees", "work_assignments", "departments"):
    status, body = req("PATCH", f"/rest/v1/{t}?company_id=is.null", {"company_id": COMPANY_ID},
                       {"Prefer": "return=representation"})
    n = len(body) if isinstance(body, list) else 0
    print(f"  {t}.company_id backfill: HTTP {status} ({n} rows)")

# 2e. Storage buckets (private)
print("\n== STORAGE BUCKETS ==")
for b in BUCKETS:
    status, body = req("POST", "/storage/v1/bucket", {"name": b, "public": False})
    if status in (200, 201):
        print(f"  created: {b}")
    else:
        print(f"  {b}: HTTP {status} ({'already exists' if status == 409 else body})")

print("\n== VERIFY ==")
for t, q in [("profiles", ""), ("admin_users", ""),
             ("supervisors", "select=id,profile_id,account_status"),
             ("employees", "select=id,company_id,assigned_supervisor"),
             ("work_assignments", "select=id,company_id,supervisor_id,status")]:
    status, rows = req("GET", f"/rest/v1/{t}?select=*{('&' + q) if q else ''}")
    print(f"  {t}: {json.dumps(rows)[:300] if isinstance(rows, list) else rows}")
status, body = req("GET", "/storage/v1/bucket")
print(f"  buckets: {[b['name'] for b in body] if isinstance(body, list) else body}")
print("\nDONE.")
