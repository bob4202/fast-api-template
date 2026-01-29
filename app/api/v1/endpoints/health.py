from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health():
    """Health check endpoint for monitoring."""
    return {"status": "ok"}
