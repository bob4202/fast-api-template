from fastapi import Depends, Header, HTTPException, status
from app.core.security import verify_jwt


async def get_current_user(
    authorization: str | None = Header(None, alias="Authorization")
):
    """Extract and verify JWT from Authorization header."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header",
        )

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format. Expected: Bearer <token>",
        )

    token = authorization[7:]  # Remove "Bearer " prefix
    payload = await verify_jwt(token)
    return payload  # contains sub, email, etc
