# Developer Guide: Creating Protected Endpoints

This guide shows you how to create new endpoints that require JWT authentication, interact with the database, and use user information from Clerk.

---

## Table of Contents

1. [Quick Example](#quick-example)
2. [Step-by-Step Guide](#step-by-step-guide)
3. [Database Integration](#database-integration)
4. [CORS Configuration](#cors-configuration)
5. [Common Patterns](#common-patterns)

---

## Quick Example

Here's a complete example of a protected endpoint that saves user data to the database:

```python
# app/api/v1/endpoints/wallet.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user
from app.db.session import get_db
from app.schemas.wallet import WalletCreate, WalletResponse
from app.services.wallet_service import create_wallet, get_user_wallets

router = APIRouter()


@router.post("/", response_model=WalletResponse)
async def create_new_wallet(
    wallet_data: WalletCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new wallet for the authenticated user."""
    user_id = current_user["sub"]  # Extract user ID from JWT

    wallet = await create_wallet(db, user_id, wallet_data)
    return wallet


@router.get("/", response_model=list[WalletResponse])
async def get_my_wallets(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get all wallets for the authenticated user."""
    user_id = current_user["sub"]

    wallets = await get_user_wallets(db, user_id)
    return wallets
```

---

## Step-by-Step Guide

### 1. Create Your Endpoint File

Create a new file in `app/api/v1/endpoints/`:

```bash
touch app/api/v1/endpoints/wallet.py
```

### 2. Set Up the Router

```python
# app/api/v1/endpoints/wallet.py
from fastapi import APIRouter, Depends
from app.api.deps import get_current_user

router = APIRouter()


@router.get("/test")
async def test_endpoint(current_user: dict = Depends(get_current_user)):
    """Test endpoint - JWT required."""
    return {
        "message": "Success!",
        "user_id": current_user["sub"],
        "email": current_user.get("email")
    }
```

**Key Points:**

- `current_user: dict = Depends(get_current_user)` automatically validates JWT
- `current_user["sub"]` contains the user's Clerk ID
- Request will return 401 if JWT is missing/invalid

### 3. Register Your Router

Add your router to `app/api/v1/api.py`:

```python
# app/api/v1/api.py
from fastapi import APIRouter
from app.api.v1.endpoints import health, users, wallet  # Add your import

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(wallet.router, prefix="/wallet", tags=["wallet"])  # Register
```

Your endpoint is now available at: `http://localhost:8000/api/v1/wallet/test`

---

## Database Integration

### 1. Set Up Database Session

First, implement the database session dependency in `app/db/session.py`:

```python
# app/db/session.py
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from app.core.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=True,  # Set to False in production
    future=True,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncSession:
    """Dependency for getting async database sessions."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
```

### 2. Create Your Model

Define your database model in `app/models/`:

```python
# app/models/wallet.py
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey
from sqlalchemy.sql import func
from app.db.base import Base


class Wallet(Base):
    __tablename__ = "wallets"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, nullable=False, index=True)  # Clerk user ID
    name = Column(String, nullable=False)
    balance = Column(Integer, default=0)  # Store as cents
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
```

Register your model in `app/db/base.py`:

```python
# app/db/base.py
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

# Import all models here for Alembic
from app.models.wallet import Wallet  # noqa
```

### 3. Create Schemas (Pydantic Models)

Define request/response schemas in `app/schemas/`:

```python
# app/schemas/wallet.py
from pydantic import BaseModel
from datetime import datetime


class WalletCreate(BaseModel):
    name: str
    balance: int = 0


class WalletResponse(BaseModel):
    id: int
    user_id: str
    name: str
    balance: int
    created_at: datetime

    class Config:
        from_attributes = True  # Allows SQLAlchemy model conversion
```

### 4. Create Service Layer

Implement business logic in `app/services/`:

```python
# app/services/wallet_service.py
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.wallet import Wallet
from app.schemas.wallet import WalletCreate


async def create_wallet(db: AsyncSession, user_id: str, wallet_data: WalletCreate) -> Wallet:
    """Create a new wallet for a user."""
    wallet = Wallet(
        user_id=user_id,
        name=wallet_data.name,
        balance=wallet_data.balance,
    )
    db.add(wallet)
    await db.flush()
    await db.refresh(wallet)
    return wallet


async def get_user_wallets(db: AsyncSession, user_id: str) -> list[Wallet]:
    """Get all wallets for a specific user."""
    result = await db.execute(
        select(Wallet).where(Wallet.user_id == user_id).order_by(Wallet.created_at.desc())
    )
    return result.scalars().all()


async def get_wallet_by_id(db: AsyncSession, wallet_id: int, user_id: str) -> Wallet | None:
    """Get a specific wallet, ensuring it belongs to the user."""
    result = await db.execute(
        select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user_id)
    )
    return result.scalar_one_or_none()
```

### 5. Create the Complete Endpoint

```python
# app/api/v1/endpoints/wallet.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.schemas.wallet import WalletCreate, WalletResponse
from app.services.wallet_service import (
    create_wallet,
    get_user_wallets,
    get_wallet_by_id,
)

router = APIRouter()


@router.post("/", response_model=WalletResponse, status_code=status.HTTP_201_CREATED)
async def create_new_wallet(
    wallet_data: WalletCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new wallet for the authenticated user."""
    user_id = current_user["sub"]
    wallet = await create_wallet(db, user_id, wallet_data)
    return wallet


@router.get("/", response_model=list[WalletResponse])
async def list_my_wallets(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get all wallets for the authenticated user."""
    user_id = current_user["sub"]
    wallets = await get_user_wallets(db, user_id)
    return wallets


@router.get("/{wallet_id}", response_model=WalletResponse)
async def get_wallet(
    wallet_id: int,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a specific wallet by ID."""
    user_id = current_user["sub"]
    wallet = await get_wallet_by_id(db, wallet_id, user_id)

    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found",
        )

    return wallet
```

---

## CORS Configuration

Add CORS middleware to `app/main.py` to allow frontend requests:

```python
# app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.v1.api import api_router
from app.core.config import settings

app = FastAPI(title="Smart Wallet API")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",  # React default
        "http://localhost:5173",  # Vite default
        # Add your production frontend URL here
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")
```

**For production**, add this to `app/core/config.py`:

```python
# app/core/config.py
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str
    CLERK_JWKS_URL: str
    CLERK_ISSUER: str
    CLERK_AUDIENCE: str

    # CORS Configuration
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000"]

    class Config:
        env_file = ".env"


settings = Settings()
```

Then in `main.py`:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

Update `.env.example`:

```env
ALLOWED_ORIGINS=["http://localhost:3000","https://yourdomain.com"]
```

---

## Common Patterns

### Pattern 1: Optional Authentication

Make JWT optional for some endpoints:

```python
from typing import Optional

async def get_current_user_optional(
    authorization: str | None = Header(None, alias="Authorization")
) -> Optional[dict]:
    """Optional JWT verification."""
    if not authorization:
        return None

    if not authorization.startswith("Bearer "):
        return None

    try:
        token = authorization[7:]
        return await verify_jwt(token)
    except:
        return None


@router.get("/public")
async def public_endpoint(current_user: Optional[dict] = Depends(get_current_user_optional)):
    """Endpoint that works with or without authentication."""
    if current_user:
        return {"message": f"Hello, {current_user.get('email')}!"}
    return {"message": "Hello, anonymous user!"}
```

### Pattern 2: Admin-Only Endpoints

Check user roles from JWT claims:

```python
from fastapi import HTTPException, status

async def require_admin(current_user: dict = Depends(get_current_user)):
    """Ensure user has admin role."""
    roles = current_user.get("roles", [])
    if "admin" not in roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    admin: dict = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Admin-only endpoint."""
    # Your logic here
    pass
```

### Pattern 3: Pagination

```python
from typing import Optional

@router.get("/", response_model=list[WalletResponse])
async def list_wallets(
    skip: int = 0,
    limit: int = 100,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get wallets with pagination."""
    user_id = current_user["sub"]

    result = await db.execute(
        select(Wallet)
        .where(Wallet.user_id == user_id)
        .offset(skip)
        .limit(limit)
        .order_by(Wallet.created_at.desc())
    )

    return result.scalars().all()
```

### Pattern 4: Testing Protected Endpoints

```python
# app/tests/test_wallet.py
import pytest
from httpx import AsyncClient
from app.main import app


@pytest.mark.asyncio
async def test_create_wallet_unauthorized():
    """Test that endpoint requires authentication."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post("/api/v1/wallet/", json={"name": "My Wallet"})

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_wallet_success(mock_jwt_token):
    """Test wallet creation with valid JWT."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/wallet/",
            json={"name": "My Wallet"},
            headers={"Authorization": f"Bearer {mock_jwt_token}"}
        )

    assert response.status_code == 201
    assert response.json()["name"] == "My Wallet"
```

---

## Database Migration Workflow

1. **Create migration after model changes:**

   ```bash
   alembic revision --autogenerate -m "Add wallet table"
   ```

2. **Review the migration file** in `alembic/versions/`

3. **Apply migration:**

   ```bash
   alembic upgrade head
   ```

4. **Rollback if needed:**
   ```bash
   alembic downgrade -1
   ```

---

## Summary Checklist

When creating a new protected endpoint with database access:

- [ ] Create endpoint file in `app/api/v1/endpoints/`
- [ ] Define router with `APIRouter()`
- [ ] Add `current_user: dict = Depends(get_current_user)` to protected routes
- [ ] Create model in `app/models/`
- [ ] Create schemas in `app/schemas/`
- [ ] Create service functions in `app/services/`
- [ ] Add `db: AsyncSession = Depends(get_db)` to routes needing database
- [ ] Register router in `app/api/v1/api.py`
- [ ] Extract `user_id = current_user["sub"]` for user-specific queries
- [ ] Create and run database migrations
- [ ] Configure CORS if needed
- [ ] Test with valid/invalid JWT tokens

---

## Available JWT Claims

The `current_user` dict from `get_current_user` contains:

```python
{
    "sub": "user_123abc",           # Clerk user ID (use this!)
    "email": "user@example.com",    # User's email
    "email_verified": True,
    "iss": "https://...",           # Issuer
    "aud": "...",                   # Audience
    "iat": 1234567890,              # Issued at
    "exp": 1234567890,              # Expires at
    # ... other Clerk-specific claims
}
```

Always use `current_user["sub"]` as the user identifier in your database!

---

## Need Help?

- Check existing endpoints in `app/api/v1/endpoints/users.py` for examples
- Review FastAPI docs: https://fastapi.tiangolo.com
- Review SQLAlchemy async docs: https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html
- Clerk JWT docs: https://clerk.com/docs
