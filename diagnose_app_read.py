"""Read-only end-to-end check of the Supervisor App's exact read path.

Signs in exactly like the Flutter app does (anon key + email/password), then
runs the SAME queries WorkProvider.loadWorks() runs. Prints what the app would
see, plus what blocks it when nothing comes back. Nothing is written.
"""
import json
import os
import sys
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
ANON = env["SUPABASE_ANON_KEY"]
SERVICE = env.get("SUPABASE_SERVICE_ROLE_KEY", "")


def call(method, url, headers=None, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "null")
    except HTTPError as e:
        body = e.read().decode()
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, body


def sign_in(email, password):
    st, res = call(
        "POST", f"{URL}/auth/v1/token?grant_type=password",
        {"apikey": ANON, "Content-Type": "application/json"},
        {"email": email, "password": password})
    if st != 200:
        return None, f"HTTP {st}: {res}"
    return res.get("access_token"), res.get("user", {}).get("id")


def app_queries(jwt, label):
    H = {"apikey": ANON, "Authorization": f"Bearer {jwt}",
         "Content-Type": "application/json"}
    print("\n" + "-" * 78)
    print(f"LOGIN AS {label}")
    uid = call("GET", f"{URL}/auth/v1/user", H)[1].get("id")
    print(f"  auth.uid = {uid}")

    st, prof = call(
        "GET", f"{URL}/rest/v1/profiles?select=id,role,company_id&id=eq.{uid}", H)
    print(f"  profiles lookup        -> HTTP {st} {prof}")

    st, sup = call(
        "GET", f"{URL}/rest/v1/supervisors?select=id,supervisor_id,full_name,"
               f"profile_id,account_status&profile_id=eq.{uid}", H)
    print(f"  supervisors by profile -> HTTP {st} {sup}")
    if not sup:
        print("  [X] resolveSupervisor() FAILS here -> app shows")
        print("      'No active supervisor profile linked to this account.'")
        return
    sid = sup[0]["id"]

    # Exact query from WorkProvider.loadWorks()
    q = (f"{URL}/rest/v1/work_assignments"
         f"?select=*,work_assignment_employees(employee_id,employees(*))"
         f"&supervisor_id=eq.{sid}"
         f"&status=in.(pending,assigned,accepted,in_progress,completed,"
         f"on_hold,cancelled,rejected)"
         f"&order=created_at.desc")
    st, works = call("GET", q, H)
    print(f"  loadWorks() query      -> HTTP {st} -> {len(works) if isinstance(works, list) else works} row(s)")
    if isinstance(works, list):
        for w in works:
            print(f"      {w.get('work_id')} | {w.get('work_name')} | "
                  f"{w.get('status')} | {w.get('work_date')}")
        if not works:
            # RLS returned nothing: probe without the status filter, then with
            # the service role to prove the row exists and who it belongs to.
            st2, allw = call(
                "GET", f"{URL}/rest/v1/work_assignments"
                       f"?select=work_id,status,supervisor_id&supervisor_id=eq.{sid}", H)
            print(f"      (no status filter) -> HTTP {st2} {allw}")
            HS = {"apikey": SERVICE, "Authorization": f"Bearer {SERVICE}"}
            st3, svcw = call(
                "GET", f"{URL}/rest/v1/work_assignments"
                       f"?select=work_id,status,supervisor_id&order=created_at.desc&limit=10", HS)
            print(f"      service-role view   -> HTTP {st3} {svcw}")
            print("  [X] rows exist but RLS filtered them out =>")
            print("      public.current_supervisor_id() is not resolving.")


token, err = sign_in("super@123.com", "super123")
if token:
    app_queries(token, "super@123.com (SUP001)")
else:
    print(f"super@123.com sign-in failed: {err}")

print("\n" + "=" * 78)
print("Second supervisor profile found earlier: nagashreebhat242903@gmail.com")
print("(password unknown here - if the APP is logged in as this account, that")
print(" alone explains the empty list: it has no supervisors row.)")
