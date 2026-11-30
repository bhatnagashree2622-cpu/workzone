"""
WORKZONE - Auth helper utilities
Provides functions to resolve Supabase Auth user IDs to Supabase Profiles IDs,
which are required by foreign key constraints on profiles.id.
"""
from flask import session


def get_profile_id(svc, user_email=None):
    """
    Look up the profiles.id for the given email.
    Returns None if not found (FK column can be NULL).
    """
    if not user_email or not svc:
        return None
    try:
        prof = svc.table("profiles").select("id").eq("email", user_email).single().execute()
        if prof.data:
            return prof.data["id"]
    except Exception:
        pass
    return None


def get_current_profile_id(svc):
    """
    Get the profiles.id for the currently logged-in user.
    Falls back to None if no profile matches.
    """
    user = session.get("user")
    if not user:
        return None
    email = user.get("email")
    return get_profile_id(svc, email)


def get_current_company_id(svc):
    """
    Resolve the logged-in admin's company_id from their profile.

    Shared by the work and assignments blueprints so rows created through
    either flow carry the same company_id. Returns None when unavailable
    (the column is nullable and callers decide whether that is fatal).
    """
    user = session.get("user")
    email = user.get("email") if user else None
    if not email or svc is None:
        return None
    try:
        prof = (svc.table("profiles").select("company_id")
                .eq("email", email).single().execute())
        if prof.data:
            return prof.data.get("company_id")
    except Exception:
        pass
    return None
