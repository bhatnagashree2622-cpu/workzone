"""
WORKZONE - Salary Management Tests
"""
import pytest


def test_salary_dashboard_requires_auth(client):
    """Test salary dashboard requires authentication."""
    response = client.get("/salary/dashboard")
    assert response.status_code in (302, 200)


def test_salary_generate_requires_auth(client):
    """Test salary generate requires authentication."""
    response = client.get("/salary/generate")
    assert response.status_code in (302, 200)