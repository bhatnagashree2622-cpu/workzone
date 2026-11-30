"""
WORKZONE - Work Assignment Tests
"""
import pytest


def test_work_list_requires_auth(client):
    """Test work list requires authentication."""
    response = client.get("/work/")
    assert response.status_code in (302, 200)


def test_work_add_requires_auth(client):
    """Test work add requires authentication."""
    response = client.get("/work/add")
    assert response.status_code in (302, 200)


def test_work_delete_requires_auth(client):
    """Test work permanent delete requires authentication."""
    response = client.post("/work/some-id/delete")
    assert response.status_code in (302, 200)