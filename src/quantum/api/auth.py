"""Session-based authentication for local institutional research terminal."""

import os
import secrets
from datetime import datetime, timedelta

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

security_scheme = HTTPBearer(auto_error=False)

DEFAULT_USERNAME = os.environ.get("QUANTUM_API_USER", "researcher")
DEFAULT_PASSWORD = os.environ.get("QUANTUM_API_PASS", "quantum_local_password")

# In-memory session token store: token -> (username, expires_at)
_SESSIONS: dict[str, tuple[str, datetime]] = {}


def authenticate_user(username: str, password: str) -> bool:
    """Verify local researcher credentials."""
    valid_user = secrets.compare_digest(username, DEFAULT_USERNAME)
    valid_pass = secrets.compare_digest(password, DEFAULT_PASSWORD)
    return valid_user and valid_pass


def create_session_token(username: str, expiry_hours: int = 24) -> str:
    """Issue a cryptographic session token."""
    token = secrets.token_hex(32)
    expires_at = datetime.now() + timedelta(hours=expiry_hours)
    _SESSIONS[token] = (username, expires_at)
    return token


def verify_session_token(token: str) -> str | None:
    """Validate token and return username if valid."""
    session = _SESSIONS.get(token)
    if not session:
        return None
    username, expires_at = session
    if datetime.now() > expires_at:
        _SESSIONS.pop(token, None)
        return None
    return username


_security_dependency = Security(security_scheme)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = _security_dependency,
) -> str:
    """FastAPI dependency for protected endpoints."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    username = verify_session_token(credentials.credentials)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid or expired session token")
    return username
