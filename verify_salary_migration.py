"""Verify the new migration makes salary.py's insert valid.

Takes the LIVE column set, adds every column the migration creates, then
checks that (a) every key in the salary_bills INSERT exists and (b) every
column referenced by a SELECT exists. Reports any leftover gap.
"""
import json
import os
import re
from urllib.request import Request, urlopen

ROOT = os.path.dirname(os.path.abspath(__file__))
MIG = os.path.join(ROOT, "supabase", "migrations",
                   "20261118160000_salary_bills_add_app_columns.sql")
SALARY = os.path.join(ROOT, "backend", "routes", "salary.py")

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
    doc = json.loads(r.read().decode())

live = set(doc["definitions"]["salary_bills"]["properties"])

# --- columns the migration adds -------------------------------------------
sql = open(MIG, encoding="utf-8").read()
added = set(re.findall(r"add column if not exists\s+(\w+)", sql, re.I))
final = live | added

print(f"live columns     : {len(live)}")
print(f"migration adds   : {len(added)} -> {sorted(added)}")
print(f"final column set : {len(final)}\n")

# --- INSERT keys -----------------------------------------------------------
code = open(SALARY, encoding="utf-8").read()
m = re.search(r'table\("salary_bills"\)\.insert\(\{(.*?)\}\)', code, re.S)
if not m:
    raise SystemExit("could not locate the salary_bills insert block")
insert_keys = set(re.findall(r'"(\w+)"\s*:', m.group(1)))

missing_insert = sorted(insert_keys - final)
print(f"INSERT keys checked: {len(insert_keys)}")
print(f"  missing after migration: {missing_insert if missing_insert else 'NONE  <-- insert will succeed'}")

# --- SELECT / update columns ----------------------------------------------
# Every string literal passed to .select(...) or .update({...}) on salary_bills
sel_cols = set()
for sm in re.finditer(r'table\("salary_bills"\)\.select\("([^"]+)"', code):
    for part in sm.group(1).split(","):
        part = part.split("(")[0].strip().rstrip(")").strip()
        if part and part != "*" and part != "employees":
            sel_cols.add(part)
for um in re.finditer(r'table\("salary_bills"\)\.update\(\{([^}]*)\}', code):
    sel_cols |= set(re.findall(r'"(\w+)"\s*:', um.group(1)))
sel_cols.add("final_amount")   # dashboard.py + pdf_service.py

missing_sel = sorted(sel_cols - final)
print(f"\nSELECT/UPDATE columns checked: {len(sel_cols)}")
print(f"  missing after migration: {missing_sel if missing_sel else 'NONE  <-- all reads resolve'}")

# --- templates / pdf reads -------------------------------------------------
tpl_reads = set()
for f in ("templates/salary/view.html", "templates/salary/generate.html",
          "backend/services/pdf_service.py"):
    text = open(os.path.join(ROOT, f), encoding="utf-8").read()
    tpl_reads |= set(re.findall(r"bill\.get\(['\"](\w+)['\"]", text))
    tpl_reads |= set(re.findall(r"\bbill\.(\w+)", text))
tpl_reads.discard("get")
missing_tpl = sorted(t for t in tpl_reads if t not in final
                     and t not in ("employees", "payment_status"))
print(f"\ntemplate/pdf reads checked: {len(tpl_reads)}")
print(f"  missing after migration: {missing_tpl if missing_tpl else 'NONE  <-- templates render'}")

ok = not (missing_insert or missing_sel or missing_tpl)
print("\n" + ("PASS - migration covers every column the app touches"
              if ok else "FAIL - gaps remain"))
