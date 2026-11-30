"""Read-only: dump the LIVE column set of salary_bills from PostgREST's
OpenAPI document, so we can see exactly which columns the table has."""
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
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}"}

# Root OpenAPI doc = every table + column PostgREST currently knows about.
req = Request(f"{URL}/rest/v1/", headers={**H, "Accept": "application/openapi+json"})
try:
    with urlopen(req, timeout=60) as r:
        doc = json.loads(r.read().decode())
except HTTPError as e:
    print(f"HTTP {e.code}: {e.read().decode()[:500]}")
    raise SystemExit(1)

defs = doc.get("definitions", {})
print(f"tables exposed: {len(defs)}\n")

if "salary_bills" not in defs:
    print("!! salary_bills is NOT exposed by PostgREST at all")
    print("   known tables containing 'salary':",
          [k for k in defs if "salary" in k.lower()])
    raise SystemExit(0)

props = defs["salary_bills"].get("properties", {})
required = set(defs["salary_bills"].get("required", []))
print(f"salary_bills has {len(props)} columns:\n")
for name, spec in props.items():
    typ = spec.get("type", spec.get("format", "?"))
    flag = "  <-- REQUIRED by insert" if name in required else ""
    print(f"  {name:28} {typ}{flag}")

print("\n--- does the code's expected column exist? ---")
for col in ("advance_payment",):
    print(f"  {col:24} {'PRESENT' if col in props else 'MISSING  <-- PGRST204'}")

# Any other salary-related tables?
print("\n--- other salary tables ---")
for k in sorted(defs):
    if "salary" in k.lower() or "payroll" in k.lower():
        print(f"  {k} ({len(defs[k].get('properties', {}))} cols)")
