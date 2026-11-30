"""Read-only: row counts for salary tables + does any row already carry a
payment_status the new vocabulary would need to preserve?"""
import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError

HERE = os.path.dirname(os.path.abspath(__file__))
env = {}
for line in open(os.path.join(HERE, ".env"), encoding="utf-8"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()

URL = env["SUPABASE_URL"].rstrip("/")
KEY = env["SUPABASE_SERVICE_ROLE_KEY"]


def count(tbl):
    req = Request(f"{URL}/rest/v1/{tbl}?select=id&limit=1", headers={
        "apikey": KEY, "Authorization": f"Bearer {KEY}",
        "Prefer": "count=exact",
    })
    try:
        with urlopen(req, timeout=30) as r:
            n = r.headers.get("content-range", "?")
            return n.split("/")[0] if "/" in n else n
    except HTTPError as e:
        return f"ERR {e.code} {e.read().decode()[:200]}"


print("=== row counts (exact) ===")
for t in ("salary_bills", "salary_bill_items", "salary_payments",
          "salary_rates", "employees"):
    print(f"  {t:22} {count(t)}")

# Distinct payment_status values actually present (if any rows exist)
req = Request(f"{URL}/rest/v1/salary_bills?select=payment_status", headers={
    "apikey": KEY, "Authorization": f"Bearer {KEY}"})
with urlopen(req, timeout=30) as r:
    rows = json.loads(r.read().decode() or "[]")
vals = sorted({(x.get("payment_status") or "<null>") for x in rows})
print(f"\n  distinct payment_status in live rows: {vals if vals else '(table empty)'}")

# Would 'pending' / 'partial' be rejected by the current CHECK?
allowed = {"unpaid", "partially_paid", "paid", "cancelled"}
bad = [v for v in vals if v not in allowed]
print(f"  values violating current CHECK: {bad if bad else '(none)'}")
