"""Create the missing supervisor profile and report duplicate-company refs.

The provision-demo endpoint inserted a second company with the same name, so
its .single() company lookup failed and no profile row was written for
super@123.com. This script:
  1. inserts the missing profile (linked to the ORIGINAL company, the same
     one the admin profile uses),
  2. reports any rows referencing the duplicate company before cleanup.
"""
from dotenv import load_dotenv

load_dotenv()

from config.settings import SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY as K
from supabase import create_client

c = create_client(SUPABASE_URL, K)

ORIGINAL_COMPANY = "11111111-1111-1111-1111-111111111111"
DUPLICATE_COMPANY = "b90520e3-e90a-4f8e-b33e-d5bff43e32d5"

# 1. Find the super@123.com auth user
users = c.auth.admin.list_users()
super_user = next((u for u in users if u.email == "super@123.com"), None)
if super_user is None:
    raise SystemExit("super@123.com auth user not found")
print(f"auth user: {super_user.email} id={super_user.id}")

# 2. Insert the missing profile if absent
existing = (
    c.table("profiles").select("*").eq("id", super_user.id).execute().data
)
if existing:
    print(f"profile already exists: {existing[0]}")
else:
    row = (
        c.table("profiles")
        .insert({
            "id": super_user.id,
            "email": "super@123.com",
            "full_name": "Field Supervisor",
            "role": "supervisor",
            "mobile": "+91 90000 00002",
            "company_id": ORIGINAL_COMPANY,
            "is_active": True,
        })
        .execute()
        .data
    )
    print(f"profile created: {row}")

# 3. Report references to the duplicate company (for cleanup decision)
print("\nreferences to duplicate company:")
total = 0
for table in ("profiles", "employees", "companies"):
    try:
        rows = (
            c.table(table)
            .select("id")
            .eq("company_id", DUPLICATE_COMPANY)
            .execute()
            .data
        )
        print(f"  {table}: {len(rows)}")
        total += len(rows)
    except Exception as exc:
        print(f"  {table}: n/a ({exc})")
print(f"  total refs: {total}")

# 4. Final verification
print("\nprofiles now:")
for p in c.table("profiles").select("email, role, is_active, company_id").execute().data:
    print(f"  {p}")
