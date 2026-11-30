"""Read-only: dump live columns for every salary_* table, and list the
.env keys (names only, never values) to see if a direct DB URL exists."""
import json
import os
from urllib.request import Request, urlopen

HERE = os.path.dirname(os.path.abspath(__file__))
env = {}
with open(os.path.join(HERE, ".env"), encoding="utf-8") as fh:
    for line in fh:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()

print("=== .env key NAMES (values hidden) ===")
for k in sorted(env):
    print(f"  {k}")

URL = env["SUPABASE_URL"].rstrip("/")
KEY = env["SUPABASE_SERVICE_ROLE_KEY"]
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}",
     "Accept": "application/openapi+json"}

req = Request(f"{URL}/rest/v1/", headers=H)
with urlopen(req, timeout=60) as r:
    doc = json.loads(r.read().decode())

defs = doc.get("definitions", {})
for tbl in ("salary_bills", "salary_bill_items", "salary_payments",
            "salary_rates"):
    if tbl not in defs:
        print(f"\n=== {tbl}: NOT EXPOSED ===")
        continue
    props = defs[tbl].get("properties", {})
    print(f"\n=== {tbl} ({len(props)} cols) ===")
    for i, (name, spec) in enumerate(props.items(), 1):
        print(f"   {name:24} {spec.get('type', '?')}", end="")
        if i % 2 == 0:
            print()
    print()
