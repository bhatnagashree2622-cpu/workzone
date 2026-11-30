"""Report (and optionally delete) the duplicate company row created by the
old provision-demo bug. Deletes only when NO table references it."""
import sys
from dotenv import load_dotenv

load_dotenv()

from config.settings import SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY as K
from supabase import create_client

c = create_client(SUPABASE_URL, K)

DUPLICATE = "b90520e3-e90a-4f8e-b33e-d5bff43e32d5"
do_delete = "--delete" in sys.argv

tables = [
    "profiles", "employees", "supervisors", "work_assignments",
    "attendance_events", "daily_work_conditions", "notifications",
    "employee_documents", "work_progress_updates",
]

total = 0
for t in tables:
    try:
        rows = c.table(t).select("id").eq("company_id", DUPLICATE).execute().data
        n = len(rows)
    except Exception:
        n = None  # table has no company_id column
    if n:
        print(f"  {t:24} -> {n} referencing rows")
    total += n or 0

print(f"total references: {total}")

if total:
    print("NOT deleting: the duplicate company is still referenced.")
    sys.exit(1)

if not do_delete:
    print("Safe to delete. Re-run with --delete to remove it.")
    sys.exit(0)

deleted = c.table("companies").delete().eq("id", DUPLICATE).execute().data
print(f"deleted: {deleted}")
print("companies now:")
for x in c.table("companies").select("id, name").execute().data:
    print(f"  {x}")
