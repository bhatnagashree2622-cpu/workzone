"""Delete the seeded super@123.com login, safely.

Order matters:
  1. BACKUP the profile + notifications to a local JSON file.
  2. Relink supervisors.profile_id -> the Gmail profile FIRST, because
     supervisors.profile_id is ON DELETE CASCADE: deleting the profile while
     it still owns SUP001 would delete the supervisor row and orphan every
     assignment pointing at it.
  3. Delete the old profile's notifications (FK is ON DELETE SET NULL, which
     would otherwise leave unreadable user_id=NULL rows).
  4. Delete the profiles row.
  5. Delete the auth user.
  6. Verify SUP001, its assignment and the surviving links.

Aborts before any write if the precondition checks fail.
"""
import json
import os
from datetime import datetime, timezone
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

OLD = "37e16a37-e18f-4483-81c9-da9113e9ccb2"    # super@123.com
GMAIL = "5cf4b23d-2b70-4a74-a40b-27da2fe9c9ef"   # nagashreebhat242903@gmail.com


def call(method, path, payload=None, base=f"{URL}/rest/v1/"):
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(base + path, data=data, headers=H, method=method)
    try:
        with urlopen(req, timeout=30) as r:
            body = r.read().decode()
            return r.status, json.loads(body) if body else None
    except HTTPError as e:
        return e.code, e.read().decode()


def fail(msg):
    print(f"[ABORT] {msg}")
    raise SystemExit(1)


# --- 0. Preconditions --------------------------------------------------------
st, old_prof = call("GET", f"profiles?id=eq.{OLD}&select=*")
if st != 200 or not old_prof:
    fail(f"cannot read old profile: {st} {old_prof}")
old_prof = old_prof[0]
print(f"[1] old profile: {old_prof['email']} role={old_prof['role']}")

st, new_prof = call("GET", f"profiles?id=eq.{GMAIL}&select=*")
if st != 200 or not new_prof:
    fail(f"GMAIL profile missing - nothing to relink to: {st} {new_prof}")
new_prof = new_prof[0]
print(f"[1] surviving profile: {new_prof['email']} role={new_prof['role']} "
      f"company={new_prof.get('company_id')}")

st, sups = call("GET", "supervisors?select=id,supervisor_id,full_name,profile_id,company_id")
sups = sups if isinstance(sups, list) else []
if not sups:
    fail("no supervisors rows found")
sup = sups[0]
print(f"[1] supervisor {sup['supervisor_id']} profile_id={sup['profile_id']}")

if sup["profile_id"] == OLD:
    print("[2] relinking supervisors.profile_id -> Gmail profile ...")
    st, res = call("PATCH", f"supervisors?id=eq.{sup['id']}",
                   {"profile_id": GMAIL})
    if st not in (200, 204):
        fail(f"relink failed: {st} {res}")
else:
    print(f"[2] supervisors.profile_id already {sup['profile_id']} - nothing to do")

# company link for the surviving profile
if not new_prof.get("company_id") and sup.get("company_id"):
    print("[2] linking surviving profile to the supervisor's company ...")
    st, res = call("PATCH", f"profiles?id=eq.{GMAIL}",
                   {"company_id": sup["company_id"]})
    if st not in (200, 204):
        fail(f"company link failed: {st} {res}")

st, sups2 = call("GET", f"supervisors?select=id,supervisor_id,profile_id")
if not isinstance(sups2, list) or sups2[0]["profile_id"] != GMAIL:
    fail("relink verification failed - aborting before any deletion")
print(f"[2] OK -> {sups2[0]}")

# --- 1. Backup ---------------------------------------------------------------
backup = {
    "taken_at": datetime.now(timezone.utc).isoformat(),
    "profile": old_prof,
    "notifications": None,
    "supervisors_before": sups,
}
st, notifs = call("GET", f"notifications?user_id=eq.{OLD}&select=*")
backup["notifications"] = notifs if isinstance(notifs, list) else []
path = os.path.join(HERE, f"backup_super123_{datetime.now():%Y%m%d%H%M%S}.json")
with open(path, "w", encoding="utf-8") as fh:
    json.dump(backup, fh, indent=2, default=str)
print(f"[3] backup written: {path} "
      f"({len(backup['notifications'])} notification(s))")

# --- 2. Delete notifications of the old profile -----------------------------
if backup["notifications"]:
    st, res = call("DELETE", f"notifications?user_id=eq.{OLD}")
    if st not in (200, 204):
        fail(f"notification delete failed: {st} {res}")
    print(f"[4] deleted {len(backup['notifications'])} notification(s)")

# --- 3. Delete the profiles row --------------------------------------------
st, res = call("DELETE", f"profiles?id=eq.{OLD}")
if st not in (200, 204):
    fail(f"profile delete failed: {st} {res}")
st, chk = call("GET", f"profiles?id=eq.{OLD}&select=id")
if chk:
    fail("profile still exists after delete")
print("[5] profiles row deleted")

# --- 4. Delete the auth user ------------------------------------------------
st, res = call("DELETE", f"auth/v1/admin/users/{OLD}",
               base=f"{URL}/")
if st not in (200, 204):
    fail(f"auth user delete failed: {st} {res}")
st, users = call("GET", "auth/v1/admin/users?per_page=50", base=f"{URL}/")
emails = [u.get("email") for u in users.get("users", [])] if st == 200 else []
if "super@123.com" in emails:
    fail("auth user still exists")
print(f"[6] auth user deleted. Remaining: {emails}")

# --- 5. Final verification --------------------------------------------------
st, sups3 = call("GET", "supervisors?select=supervisor_id,full_name,email,profile_id,account_status")
st, works = call("GET", "work_assignments?select=work_id,work_name,status,"
                        "supervisor_id&order=created_at.desc&limit=5")
st, emps = call("GET", "employees?select=employee_id,full_name,assigned_supervisor&limit=5")
print("\n=== FINAL STATE ===")
print(f"supervisors : {sups3}")
print(f"work        : {works}")
print(f"employees   : {emps}")
