from jose import jwt, jwk
from jose.exceptions import JWTError
from fastapi import HTTPException, status
import httpx
import asyncio

from app.core.config import settings

_jwks_cache = None
_jwks_lock = asyncio.Lock()


async def get_jwks():
    """Fetch JWKS from Clerk with thread-safe caching."""
    global _jwks_cache
    async with _jwks_lock:
        if _jwks_cache is None:
            async with httpx.AsyncClient() as client:
                resp = await client.get(settings.CLERK_JWKS_URL)
                resp.raise_for_status()
                _jwks_cache = resp.json()
    return _jwks_cache


async def verify_jwt(token: str) -> dict:
    """Verify JWT token using RS256 with JWKS from Clerk."""
    try:
        # Get unverified header to extract kid
        unverified_header = jwt.get_unverified_header(token)
        kid = unverified_header.get("kid")

        if not kid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token missing kid in header",
            )

        # Get JWKS and find matching key
        jwks = await get_jwks()
        key = None
        for jwk_key in jwks.get("keys", []):
            if jwk_key.get("kid") == kid:
                key = jwk.construct(jwk_key)
                break

        if not key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unable to find matching key",
            )

        # Verify and decode token
        payload = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=settings.CLERK_AUDIENCE,
            issuer=settings.CLERK_ISSUER,
        )
        return payload

    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
        )
