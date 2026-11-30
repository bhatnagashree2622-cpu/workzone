"""
WORKZONE - Pytest Configuration
"""
import os
import sys
import pytest

# Background jobs must never start during tests. create_app() reads this at
# import time - before the TESTING flag can be set - so it has to be exported
# before `from app import create_app`.
os.environ["WORKZONE_DISABLE_SCHEDULER"] = "1"

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app


@pytest.fixture
def app():
    """Create test Flask application."""
    app = create_app()
    app.config["TESTING"] = True
    app.config["SUPABASE_URL"] = ""
    app.config["SUPABASE_ANON_KEY"] = ""
    app.config["SUPABASE_SERVICE_ROLE_KEY"] = ""
    app.config["SUPABASE_CONFIGURED"] = False
    app.supabase_anon = None
    app.supabase_service = None
    yield app


@pytest.fixture
def client(app):
    """Create test client."""
    return app.test_client()


@pytest.fixture
def auth_session(client):
    """Create an authenticated session."""
    with client.session_transaction() as sess:
        sess["user"] = {
            "id": "test-user-id",
            "email": "admin@123.com",
            "access_token": "test-access-token",
            "refresh_token": "test-refresh-token",
        }
        sess["user_role"] = "admin"
        sess["user_email"] = "admin@123.com"
        sess["company_id"] = "test-company-id"
        sess.permanent = True
    return sess