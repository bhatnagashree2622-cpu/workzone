"""Detect the encoding of the local credential files. Prints byte-level
facts ONLY - never the file contents or any credential value."""
import os

ROOT = os.path.dirname(os.path.abspath(__file__))

FILES = [
    "supervisor_app/env/supervisor.local.json",
    "supervisor_app/workzone_local.env",
    ".env",
    ".env.example",
]

for rel in FILES:
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        print(f"{rel:48} MISSING")
        continue
    raw = open(path, "rb").read()

    if raw.startswith(b"\xff\xfe"):
        enc, bom = "UTF-16 LE (BOM)", True
    elif raw.startswith(b"\xfe\xff"):
        enc, bom = "UTF-16 BE (BOM)", True
    elif raw.startswith(b"\xef\xbb\xbf"):
        enc, bom = "UTF-8 (BOM)", True
    else:
        bom = False
        try:
            raw.decode("utf-8")
            enc = "UTF-8 (no BOM)"
        except UnicodeDecodeError as e:
            enc = f"NOT valid UTF-8 (bad byte at {e.start})"

    # Would Flutter's readAsStringSync succeed?
    flutter_ok = enc.startswith("UTF-8") and not (
        enc == "UTF-8 (BOM)" and False)  # BOM is tolerated by dart:io
    if enc == "UTF-8 (no BOM)":
        flutter_ok = True
    elif enc == "UTF-8 (BOM)":
        flutter_ok = True   # dart:io strips the BOM
    else:
        flutter_ok = False

    print(f"{rel:48} {enc:26} bytes={len(raw):6}  "
          f"{'OK for flutter' if flutter_ok else 'FAILS flutter --dart-define-from-file'}")
