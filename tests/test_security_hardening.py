"""
WORKZONE - Security Hardening Tests
Covers:
  - no real credentials in committed files (.env.example, repair scripts,
    the Flutter Supabase config, config/settings.py)
  - upload validation (extension allow-list, size cap, forced Content-Type)
  - session secret resolution (never a publicly-known development default)
  - cookie hardening flags
"""
import io
import os
import re

from backend.utils.uploads import (
    DOCUMENT_EXTENSIONS, IMAGE_EXTENSIONS, CONTENT_TYPES,
    MAX_DOCUMENT_BYTES, MAX_IMAGE_BYTES,
    file_extension, safe_display_name, validate_upload, validate_and_read,
    content_type_for,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
REAL_PROJECT_REF = "njxjgasksjfudygydydy"


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _configured_admin(client, app):
    app.config["SUPABASE_CONFIGURED"] = True
    app.supabase_service = None
    with client.session_transaction() as sess:
        sess["user"] = {"id": "test-user-id", "email": "admin@123.com",
                        "access_token": "t", "refresh_token": "r"}
        sess["user_role"] = "admin"
        sess.permanent = True
    return client


# ---------------------------------------------------------------------------
# No committed credentials
# ---------------------------------------------------------------------------

def test_env_example_has_no_real_keys():
    content = _read(".env.example")
    assert not JWT_RE.search(content), "JWT found in .env.example"
    assert REAL_PROJECT_REF not in content, "real project ref in .env.example"
    assert "SUPABASE_URL=" in content
    assert "SUPABASE_SERVICE_ROLE_KEY=" in content


def test_settings_py_has_no_hardcoded_credentials():
    """config/settings.py must not ship credential fallbacks.

    A default baked into source means a missing or partial .env silently
    connects the running app to the live project with credentials recovered
    from the repository - and for the service-role key that credential
    bypasses Row Level Security entirely. .env is the only source of truth.
    """
    content = _read("config/settings.py")
    assert not JWT_RE.search(content), "JWT found in config/settings.py"
    assert REAL_PROJECT_REF not in content, (
        "real project ref in config/settings.py")
    # Every credential must default to an empty string, never to a value.
    for var in ("SUPABASE_URL", "SUPABASE_ANON_KEY",
                "SUPABASE_SERVICE_ROLE_KEY", "APP_SECRET_KEY"):
        assert f'os.getenv("{var}", "")' in content, (
            f"{var} must default to \"\" in config/settings.py")
    # Previously committed secrets must never come back.
    assert "xK9mP2" not in content, "old APP_SECRET_KEY default is back"


def test_repair_scripts_have_no_hardcoded_service_key():
    for rel in ("documentation/repair_step2.py",
                "documentation/repair_and_backup_2026-11-11.py"):
        content = _read(rel)
        assert not JWT_RE.search(content), f"JWT found in {rel}"
        assert "SUPABASE_SERVICE_ROLE_KEY" in content, f"{rel} must read key from env"


def test_flutter_config_has_no_hardcoded_key():
    content = _read("supervisor_app/lib/services/supabase_service.dart")
    assert not JWT_RE.search(content), "hardcoded JWT in supabase_service.dart"
    assert REAL_PROJECT_REF not in content, "real project ref in supabase_service.dart"
    assert "String.fromEnvironment('SUPABASE_URL')" in content
    assert "String.fromEnvironment('SUPABASE_ANON_KEY')" in content
    # service-role key must never appear in the app
    assert "service_role" not in content.replace(
        "Never hardcode the service_role_key", "")


def test_gitignore_covers_env_and_generated_secret():
    content = _read(".gitignore")
    assert ".env" in content
    assert "!.env.example" in content
    assert ".secret_key" in content


# ---------------------------------------------------------------------------
# Upload validation helpers
# ---------------------------------------------------------------------------

class _FakeFile:
    def __init__(self, filename, data=b"", content_type=None):
        self.filename = filename
        self.stream = io.BytesIO(data)
        self.content_type = content_type
        self.stream.seek(0)

    def read(self, *a):
        return self.stream.read(*a)


def test_file_extension():
    assert file_extension("report.PDF") == "pdf"
    assert file_extension("noext") == ""
    assert file_extension(None) == ""


def test_validate_accepts_good_document():
    ext, err = validate_upload(_FakeFile("site.pdf", b"%PDF-1.4"))
    assert err is None
    assert ext == "pdf"


def test_validate_rejects_disallowed_extension():
    ext, err = validate_upload(_FakeFile("evil.exe", b"MZ"))
    assert ext is None
    assert "Invalid file type" in err


def test_validate_rejects_script_extension():
    ext, err = validate_upload(_FakeFile("shell.php", b"<?php"))
    assert ext is None


def test_validate_rejects_missing_file():
    ext, err = validate_upload(None)
    assert ext is None
    assert "No file provided" in err


def test_validate_rejects_empty_file():
    ext, err = validate_upload(_FakeFile("empty.pdf", b""))
    assert ext is None
    assert "empty" in err.lower()


def test_validate_rejects_oversized_file():
    ext, err = validate_upload(_FakeFile("big.pdf", b"x" * (MAX_DOCUMENT_BYTES + 1)))
    assert ext is None
    assert "too large" in err


def test_validate_image_logo_rejects_svg():
    ext, err = validate_upload(_FakeFile("logo.svg", b"<svg/>"),
                               extensions=IMAGE_EXTENSIONS)
    assert ext is None


def test_validate_read_forces_safe_content_type():
    ext, ctype, data, err = validate_and_read(_FakeFile("pic.png", b"\x89PNG"))
    assert err is None
    assert ctype == "image/png"
    assert data == b"\x89PNG"


def test_content_type_mapping_is_complete_and_safe():
    for ext in DOCUMENT_EXTENSIONS:
        assert ext in CONTENT_TYPES
    assert content_type_for("png") == "image/png"
    assert content_type_for("pdf") == "application/pdf"
    # unknown extension never maps to something browser-executable
    assert content_type_for("xyz") == "application/octet-stream"
    assert "html" not in CONTENT_TYPES.values()


def test_safe_display_name_strips_paths_and_controls():
    assert ".." not in safe_display_name("../../etc/passwd")
    assert "/" not in safe_display_name("a/b/c.pdf")
    assert safe_display_name(None) == "file"
    assert len(safe_display_name("x" * 500)) <= 120


def test_size_limits_are_sane():
    assert MAX_DOCUMENT_BYTES >= 1024 * 1024
    assert MAX_IMAGE_BYTES <= MAX_DOCUMENT_BYTES


# ---------------------------------------------------------------------------
# Upload endpoints
# ---------------------------------------------------------------------------

def test_work_document_upload_rejects_bad_extension(client, app):
    _configured_admin(client, app)
    resp = client.post(f"/assignments/{os.urandom(16).hex()}/documents",
                       data={"file": (io.BytesIO(b"MZ"), "evil.exe")},
                       content_type="multipart/form-data")
    assert resp.status_code == 400
    assert "Invalid file type" in resp.get_json()["error"]


def test_work_document_upload_valid_file_without_service(client, app):
    _configured_admin(client, app)
    resp = client.post(f"/assignments/{os.urandom(16).hex()}/documents",
                       data={"file": (io.BytesIO(b"%PDF-1.4 x"), "site.pdf")},
                       content_type="multipart/form-data")
    assert resp.status_code == 503  # validation passed, no service client


def test_work_document_upload_rejects_oversized(client, app):
    _configured_admin(client, app)
    big = b"x" * (MAX_DOCUMENT_BYTES + 1024)
    resp = client.post(f"/assignments/{os.urandom(16).hex()}/documents",
                       data={"file": (io.BytesIO(big), "big.pdf")},
                       content_type="multipart/form-data")
    assert resp.status_code == 400
    assert "too large" in resp.get_json()["error"]


def test_employee_document_upload_rejects_bad_extension(client, app):
    _configured_admin(client, app)
    resp = client.post(f"/employees/{os.urandom(16).hex()}/documents",
                       data={"file": (io.BytesIO(b"<html>"), "x.html"),
                             "document_type": "other"},
                       content_type="multipart/form-data")
    assert resp.status_code == 400
    assert "Invalid file type" in resp.get_json()["error"]


def test_employee_document_upload_valid_file_without_service(client, app):
    _configured_admin(client, app)
    resp = client.post(f"/employees/{os.urandom(16).hex()}/documents",
                       data={"file": (io.BytesIO(b"\x89PNG"), "photo.png"),
                             "document_type": "photograph"},
                       content_type="multipart/form-data")
    assert resp.status_code == 503


def test_company_logo_upload_rejects_svg(client, app):
    _configured_admin(client, app)
    resp = client.post("/settings/company",
                       data={"company_name": "X",
                             "logo": (io.BytesIO(b"<svg onload=alert(1)>"), "logo.svg")},
                       content_type="multipart/form-data",
                       follow_redirects=True)
    assert resp.status_code == 200
    assert b"Logo upload rejected" in resp.data


def test_company_logo_upload_rejects_oversized(client, app):
    _configured_admin(client, app)
    big = b"x" * (MAX_IMAGE_BYTES + 1024)
    resp = client.post("/settings/company",
                       data={"company_name": "X",
                             "logo": (io.BytesIO(big), "logo.png")},
                       content_type="multipart/form-data",
                       follow_redirects=True)
    assert resp.status_code == 200
    assert b"Logo upload rejected" in resp.data


# ---------------------------------------------------------------------------
# Session secret + cookie hardening
# ---------------------------------------------------------------------------

def test_secret_key_is_not_a_known_dev_default(app):
    assert app.secret_key
    assert app.secret_key not in (
        "dev-secret-change-me",
        "workzone-dev-secret-change-in-production",
        "",
    )
    assert len(str(app.secret_key)) >= 32


def test_secret_key_is_stable_across_create_app(app):
    """The generated key persists in instance/.secret_key (worker-safe)."""
    from app import create_app
    second = create_app()
    if os.getenv("APP_SECRET_KEY"):
        return  # explicitly configured - both use the same value
    # Both apps must agree so sessions survive a restart / gunicorn worker
    assert second.secret_key == app.secret_key or \
        os.getenv("APP_SECRET_KEY")


def test_session_cookie_hardening(app):
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert app.config["SESSION_COOKIE_SECURE"] is False  # localhost-friendly default
