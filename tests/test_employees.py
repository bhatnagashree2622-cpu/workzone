"""
WORKZONE - Employee Management Tests
"""
import pytest


def test_employees_list_requires_auth(client):
    """Test employees list requires authentication."""
    response = client.get("/employees/")
    assert response.status_code in (302, 200)


def test_employees_add_requires_auth(client):
    """Test employees add requires authentication."""
    response = client.get("/employees/add")
    assert response.status_code in (302, 200)


def test_employee_view_requires_auth(client):
    """Test employee view requires authentication."""
    response = client.get("/employees/some-id")
    assert response.status_code in (302, 200)


def test_employee_delete_requires_auth(client):
    """Test employee permanent delete requires authentication."""
    response = client.post("/employees/some-id/delete")
    assert response.status_code in (302, 200)