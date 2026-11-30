"""Read-only: auth accounts, sign-in audit trail, supervisor notifications."""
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
H = {"apikey": KEY, "Authorization": f"Bearer {KEY}",
     "Content-Type": "application/json"}


def get(path, base=f"{URL}/rest/v1/"):
    req = Request(base + path, headers=H)
    try:
        with urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "null")
    except HTTPError as e:
        return e.code, e.read().decode()


print("AUTH ACCOUNTS (auth.users via admin API):")
st, users = get("auth/v1/admin/users?per_page=50", base=f"{URL}/")
if st == 200:
    for u in users.get("users", []):
        print(f"  {u.get('email')} | created={u.get('created_at')} "
              f"| last_sign_in={u.get('last_sign_in_at')} | id={u.get('id')}")
else:
    print(f"  HTTP {st}: {users}")

print("\nAUDIT LOGS (latest 15):")
st, logs = get("audit_logs?select=*&order=created_at.desc&limit=15")
if st == 200:
    for l in logs:
        print(f"  {l.get('created_at')} | {l.get('user_type')} | "
              f"{l.get('action')} | {l.get('entity_type') or l.get('entity_id')} "
              f"| {str(l.get('details'))[:90]}")
else:
    print(f"  HTTP {st}: {logs}")

print("\nNOTIFICATIONS (latest 10):")
st, ns = get("notifications?select=*&order=created_at.desc&limit=10")
if st == 200:
    for n in ns:
        print(f"  {n.get('created_at')} | user={n.get('user_id')} | "
              f"{n.get('title')} | {str(n.get('message'))[:70]} | "
              f"is_read={n.get('is_read')}")
else:
    print(f"  HTTP {st}: {ns}")
