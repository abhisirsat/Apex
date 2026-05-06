"""
Apex FastAPI — Authentication Dependency
Bearer token middleware for protected endpoints.
"""

from fastapi import HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from config import get_settings

settings = get_settings()
_security = HTTPBearer()


def require_auth(credentials: HTTPAuthorizationCredentials = Security(_security)):
    """Validate Bearer token on protected routes."""
    if credentials.credentials != settings.api_bearer_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials
