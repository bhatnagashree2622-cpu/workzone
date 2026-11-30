"""Confirm supervisor.local.json is exactly what Flutter's
--dart-define-from-file expects: valid UTF-8, flat, all values strings.
Prints key NAMES and value shapes only - never the values."""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(ROOT, "supervisor_app", "env", "supervisor.local.json")

problems = []

# 1. byte-level UTF-8 decode (this is what crashed on 2026-11-16)
raw = open(path, "rb").read()
try:
    text = raw.decode("utf-8")
    print(f"[1] UTF-8 decode          : OK ({len(raw)} bytes)")
except UnicodeDecodeError as e:
    problems.append(f"not UTF-8: {e}")
    text = None
    print(f"[1] UTF-8 decode          : FAIL ({e})")

if text is not None:
    # 2. valid JSON
    try:
        data = json.loads(text)
        print(f"[2] JSON parse            : OK ({type(data).__name__})")
    except json.JSONDecodeError as e:
        problems.append(f"invalid JSON: {e}")
        data = None
        print(f"[2] JSON parse            : FAIL ({e})")

    if data is not None:
        # 3. flat map of strings - Flutter rejects nested / non-string values
        print(f"[3] top-level keys        : {sorted(data)}")
        bad = {k: type(v).__name__ for k, v in data.items()
               if not isinstance(v, str)}
        nested = [k for k, v in data.items() if isinstance(v, dict)]
        if bad:
            problems.append(f"non-string values: {bad}")
        if nested:
            problems.append(f"nested objects: {nested}")
        print(f"[4] all values are strings: {'OK' if not bad else 'FAIL ' + str(bad)}")
        print(f"[5] flat (no nesting)     : {'OK' if not nested else 'FAIL ' + str(nested)}")

        # 6. required defines present
        required = {"SUPABASE_URL", "SUPABASE_ANON_KEY"}
        have = set(data)
        missing = required - have
        if missing:
            problems.append(f"missing keys: {missing}")
        print(f"[6] required keys present : "
              f"{'OK' if not missing else 'FAIL missing ' + str(missing)}")

        # 7. shape of each value (never the value itself)
        for k in sorted(data):
            v = data[k]
            shape = ("https-url" if v.startswith("https://")
                     else "jwt" if v.startswith("eyJ")
                     else f"str(len={len(v)})")
            print(f"    {k:24} -> {shape}")

print("\n" + ("PASS - Flutter will accept this file"
              if not problems else "FAIL - " + "; ".join(problems)))
