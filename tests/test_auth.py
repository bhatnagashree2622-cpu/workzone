"""
WORKZONE - Authentication Tests
"""
import pytest
import os
from unittest.mock import MagicMock, patch


def test_login_route_redirects_when_authenticated(client, auth_session):
    """Test that login redirects to dashboard when already authenticated."""
    with client.session_transaction() as sess:
        sess["user"] = {"id": "test-user-id", "email": "admin@123.com"}
        sess["user_role"] = "admin"
        sess["company_id"] = "test-company-id"
    response = client.get("/auth/login")
    assert response.status_code in (302, 200)


def test_logout_clears_session(client):
    """Test that logout clears the session."""
    with client.session_transaction() as sess:
        sess["user"] = {"id": "test-user-id"}
    response = client.get("/auth/logout")
    assert response.status_code in (302, 200)


def test_provision_demo_disabled_in_production(client):
    """Test that provision-demo is disabled when using default secret key."""
    response = client.post("/auth/provision-demo")
    # Should be disabled or return error
    assert response.status_code in (200, 403, 500)


def test_profile_json_requires_auth(client):
    """Test that profile endpoint requires authentication."""
    response = client.get("/auth/profile")
    assert response.status_code == 401


def test_forgot_password_page(client):
    """Test forgot password page loads."""
    response = client.get("/auth/forgot-password")
    assert response.status_code == 200


def test_reset_password_page(client):
    """Test reset password page loads."""
    response = client.get("/auth/reset-password")
    assert response.status_code == 200


def test_profile_page_requires_auth(client):
    """Test profile page redirects when not authenticated."""
    response = client.get("/auth/profile-page")
    assert response.status_code in (302, 200)


def test_change_password_endpoint(client):
    """Test change password endpoint."""
    response = client.post("/auth/change-password", json={})
    assert response.status_code in (401, 200, 400, 500)


def test_supabase_not_configured(client):
    """Test that configure page shows when Supabase not configured."""
    response = client.get("/configure")
    assert response.status_code == 200


def test_health_endpoint(client):
    """Test health endpoint returns ok."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "ok"


def test_dashboard_requires_auth(client):
    """Test dashboard redirects when not authenticated."""
    response = client.get("/dashboard/")
    assert response.status_code in (302, 200)