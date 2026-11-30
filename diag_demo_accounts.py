"""Verify both demo accounts sign in and report their profile role."""
from dotenv import load_dotenv

load_dotenv()

from config.settings import SUPABASE_URL, SUPABASE_ANON_KEY
from supabase import create_client

client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)

ACCOUNTS = [
    ("admin@123.com", "admin123"),
    ("super@123.com", "super123"),
]

for email, password in ACCOUNTS:
    try:
        resp = client.auth.sign_in_with_password(
            {"email": email, "password": password}
        )
        user = resp.user
        if not user:
            print(f"{email:20} -> SIGN-IN OK but no user object")
            continue
        prof = (
            client.table("profiles")
            .select("role, full_name, is_active")
            .eq("id", user.id)
            .execute()
            .data
        )
        role = (prof[0].get("role") if prof else None) or "(no profile row)"
        active = (prof[0].get("is_active") if prof else None)
        print(f"{email:20} -> OK  role={role}  active={active}")
    except Exception as exc:
        print(f"{email:20} -> FAIL {type(exc).__name__}: {exc}")
