"""Reproduce the admin login failure and pinpoint the DNS error.

Prints the resolved Supabase URL (repr, so hidden whitespace is visible),
tests DNS resolution of the host, then attempts the real sign-in.
"""
import os
import socket
import sys

from dotenv import load_dotenv

load_dotenv()

from config.settings import SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY

print(f"[1] SUPABASE_URL repr      : {SUPABASE_URL!r}")
print(f"[2] anon key len           : {len(SUPABASE_ANON_KEY)}")
print(f"[3] service key len        : {len(SUPABASE_SERVICE_ROLE_KEY)}")

if not SUPABASE_URL or not SUPABASE_ANON_KEY:
    sys.exit("[!] Credentials missing from .env")

host = SUPABASE_URL.split("//", 1)[-1].split("/", 1)[0]
print(f"[4] host                   : {host!r}")

# DNS resolution - this is what raised [Errno 11001] getaddrinfo failed
try:
    infos = socket.getaddrinfo(host, 443)
    addrs = sorted({i[4][0] for i in infos})
    print(f"[5] getaddrinfo            : OK -> {addrs}")
except socket.gaierror as exc:
    print(f"[5] getaddrinfo            : FAIL -> {exc}")
    print("    (this is the '[Errno 11001] getaddrinfo failed' from login)")

# Proxy env can hijack httpx/requests DNS - show them
for var in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy",
            "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy"):
    val = os.environ.get(var)
    if val:
        print(f"[6] proxy {var:12} : {val}")

# Real sign-in attempt
print("[7] sign_in_with_password  : attempting...")
from supabase import create_client

client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
try:
    resp = client.auth.sign_in_with_password({
        "email": "admin@123.com",
        "password": "admin123",
    })
    user = resp.user
    print(f"[7] sign-in                : OK user={user.email if user else None}")
except Exception as exc:
    print(f"[7] sign-in                : FAIL {type(exc).__name__}: {exc}")
