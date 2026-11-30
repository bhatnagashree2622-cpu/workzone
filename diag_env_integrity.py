"""Report which credential files hold REAL values vs placeholders.
Values are never printed - only lengths and shape flags."""
import os

ROOT = os.path.dirname(os.path.abspath(__file__))

REAL = {
    "SUPABASE_URL": lambda v: v.startswith("https://") and "YOUR-PROJECT-REF" not in v,
    "SUPABASE_ANON_KEY": lambda v: v.startswith("eyJ"),
    "SUPABASE_SERVICE_ROLE_KEY": lambda v: v.startswith("eyJ"),
    "APP_SECRET_KEY": lambda v: len(v) >= 32 and not v.startswith("YOUR_"),
}

KEYS = list(REAL)

for fname in (".env", ".env.example", "supervisor_app/workzone_local.env",
              "supervisor_app/env/supervisor.local.json"):
    path = os.path.join(ROOT, fname)
    if not os.path.exists(path):
        print(f"--- {fname} --- MISSING")
        continue

    if fname.endswith(".json"):
        import json
        data = json.load(open(path, encoding="utf-8"))
    else:
        data = {}
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()

    print(f"--- {fname} ---")
    for k in KEYS:
        if k not in data:
            print(f"    {k:30} <absent>")
            continue
        v = data[k]
        looks_real = REAL[k](v)
        print(f"    {k:30} len={len(v):4}  "
              f"{'REAL' if looks_real else 'placeholder/absent'}")
    print()
