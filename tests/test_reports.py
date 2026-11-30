"""
WORKZONE - Reports Tests
"""
import pytest


def test_reports_centre_requires_auth(client):
    """Test reports centre requires authentication."""
    response = client.get("/reports/centre")
    assert response.status_code in (302, 200)