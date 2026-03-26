"""API key authentication middleware."""
from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader
from config import API_KEY

api_key_header = APIKeyHeader(name="Authorization", auto_error=False)


async def verify_api_key(auth: str = Security(api_key_header)):
    """Verify Bearer token from Authorization header."""
    if not API_KEY:
        # No key configured = API disabled
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API not configured. Set API_KEY in .env",
        )

    if not auth:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Accept both "Bearer sk-xxx" and raw "sk-xxx"
    token = auth.removeprefix("Bearer ").strip()

    if token != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return token
