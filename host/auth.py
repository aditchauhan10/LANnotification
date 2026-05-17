"""
Authentication utilities for the LAN Notification System.
- Client auth: Bearer token in Authorization header
- Admin auth: Session-based with signed cookies
"""
import logging
from functools import wraps
from fastapi import Request, HTTPException, Depends
from sqlalchemy.orm import Session
from itsdangerous import URLSafeTimedSerializer

from host.database import get_db
from host.models import Client
from shared.constants import ADMIN_SESSION_SECRET, DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD

logger = logging.getLogger("lan_notify.auth")

# Session serializer for admin cookies
session_serializer = URLSafeTimedSerializer(ADMIN_SESSION_SECRET)
ADMIN_SESSION_COOKIE = "lan_notify_session"
SESSION_MAX_AGE = 86400  # 24 hours


# ─── Client Token Auth ──────────────────────────────────────────────

def get_client_from_token(request: Request, db: Session = Depends(get_db)) -> Client:
    """
    FastAPI dependency that extracts and validates the client Bearer token.
    Returns the Client ORM object.
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    token = auth_header[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Empty token")

    client = db.query(Client).filter(Client.token == token).first()
    if not client:
        raise HTTPException(status_code=401, detail="Invalid client token")

    return client


# ─── Admin Session Auth ─────────────────────────────────────────────

def verify_admin_credentials(username: str, password: str) -> bool:
    """Verify admin login credentials."""
    return username == DEFAULT_ADMIN_USERNAME and password == DEFAULT_ADMIN_PASSWORD


def create_admin_session() -> str:
    """Create a signed session token for the admin."""
    return session_serializer.dumps({"user": DEFAULT_ADMIN_USERNAME, "role": "admin"})


def get_admin_session(request: Request) -> dict:
    """
    FastAPI dependency that validates the admin session cookie.
    Returns the session data dict.
    """
    session_cookie = request.cookies.get(ADMIN_SESSION_COOKIE)
    if not session_cookie:
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        data = session_serializer.loads(session_cookie, max_age=SESSION_MAX_AGE)
    except Exception:
        raise HTTPException(status_code=401, detail="Session expired or invalid")

    if data.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    return data


def require_admin_session(request: Request) -> dict:
    """
    Dependency for admin dashboard pages.
    Redirects to login page if not authenticated (for HTML pages).
    """
    session_cookie = request.cookies.get(ADMIN_SESSION_COOKIE)
    if not session_cookie:
        return None

    try:
        data = session_serializer.loads(session_cookie, max_age=SESSION_MAX_AGE)
        if data.get("role") == "admin":
            return data
    except Exception:
        pass

    return None
