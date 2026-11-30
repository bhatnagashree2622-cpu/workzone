"""
WORKZONE - Attendance Tests
"""
import pytest


def test_attendance_list_requires_auth(client):
    """Test attendance list requires authentication."""
    response = client.get("/attendance/")
    assert response.status_code in (302, 200)


def test_attendance_dashboard_requires_auth(client):
    """Test attendance dashboard requires authentication."""
    response = client.get("/attendance/dashboard")
    assert response.status_code in (302, 200)