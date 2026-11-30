"""
WORKZONE - Application Configuration
Loads settings from environment variables (.env).
"""
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ---------------------------------------------------------------------------
# Supabase Configuration (required)
# ---------------------------------------------------------------------------
# NOTE: these deliberately have NO hardcoded fallback values.
# A default baked into source means a missing/partial .env silently connects
# the app to a live project using credentials recovered from the repository -
# and for SUPABASE_SERVICE_ROLE_KEY that credential bypasses Row Level
# Security entirely. .env is the single source of truth; when a value is
# absent the helpers below report "not configured" and the app refuses to
# talk to Supabase instead of falling back.
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

# ---------------------------------------------------------------------------
# Flask / Session Configuration
# ---------------------------------------------------------------------------
# Empty by default: app.py::_resolve_secret_key() only accepts a configured
# secret of >= 32 chars, otherwise it generates and persists one in
# instance/.secret_key. A short, committed default would be both a weak
# session secret and a credential in source.
APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "")

# Public base URL of this deployment (used when generating absolute links).
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:5000")

# ---------------------------------------------------------------------------
# Company / Localization Defaults (env-overridable, see .env.example)
# ---------------------------------------------------------------------------
COMPANY_TIMEZONE = os.getenv("COMPANY_TIMEZONE", "Asia/Kolkata")
COMPANY_CURRENCY = os.getenv("COMPANY_CURRENCY", "INR")

# ---------------------------------------------------------------------------
# Validation Helpers
# ---------------------------------------------------------------------------

def is_configured() -> bool:
    """Return True if minimal Supabase credentials are configured."""
    return bool(SUPABASE_URL and SUPABASE_ANON_KEY)

def require_service_role() -> str:
    """Return the service role key, or empty string if not configured."""
    return SUPABASE_SERVICE_ROLE_KEY or ""