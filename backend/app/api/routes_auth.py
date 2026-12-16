from datetime import datetime, timezone
from typing import List
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    COOKIE_NAME,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.models.models import AgentActivityLog, Role, User
from app.schemas.schemas import LoginRequest, LoginResponse, UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/api", tags=["auth"])
settings = get_settings()


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role_name=user.role.name if user.role else "standard_user",
        is_active=user.is_active,
        telegram_user_id=user.telegram_user_id,
        whatsapp_phone=user.whatsapp_phone,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.post("/auth/login", response_model=LoginResponse)
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    stmt = select(User).options(selectinload(User.role)).where(User.email == payload.email)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    user.last_login_at = datetime.now(timezone.utc)
    db.add(
        AgentActivityLog(
            user_id=user.id,
            event_type="user_login",
            severity="info",
            message=f"User logged in: {user.email}",
        )
    )
    await db.commit()

    role_name = user.role.name if user.role else "standard_user"
    token = create_access_token(user.id, role_name)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    return LoginResponse(access_token=token, user=_to_user_out(user))


@router.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"status": "logged_out"}


@router.get("/auth/me", response_model=UserOut)
async def me(current_user: User = Depends(get_current_user)):
    return _to_user_out(current_user)


@router.get("/users", response_model=List[UserOut])
async def list_users(
    _: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(User).options(selectinload(User.role)).order_by(User.created_at.desc()))
    return [_to_user_out(u) for u in res.scalars().all()]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(select(User).where(User.email == payload.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already exists")

    role_res = await db.execute(select(Role).where(Role.name == payload.role_name))
    role = role_res.scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role_name")

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        telegram_user_id=payload.telegram_user_id,
        whatsapp_phone=payload.whatsapp_phone,
    )
    db.add(user)
    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="user_created",
            severity="info",
            message=f"Created user {payload.email} with role {payload.role_name}",
        )
    )
    await db.commit()
    await db.refresh(user)
    user.role = role
    return _to_user_out(user)


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(User).options(selectinload(User.role)).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.telegram_user_id is not None:
        user.telegram_user_id = payload.telegram_user_id or None
    if payload.whatsapp_phone is not None:
        user.whatsapp_phone = payload.whatsapp_phone or None
    if payload.role_name is not None:
        role_res = await db.execute(select(Role).where(Role.name == payload.role_name))
        role = role_res.scalar_one_or_none()
        if not role:
            raise HTTPException(status_code=400, detail="Invalid role_name")
        user.role_id = role.id
        user.role = role

    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="user_updated",
            severity="info",
            message=f"Updated user {user.email}",
        )
    )
    await db.commit()
    await db.refresh(user)
    return _to_user_out(user)


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: uuid.UUID,
    actor: User = Depends(require_roles("super_admin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    if user_id == actor.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")

    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    email = user.email
    await db.delete(user)
    db.add(
        AgentActivityLog(
            user_id=actor.id,
            event_type="user_deleted",
            severity="info",
            message=f"Deleted user {email}",
        )
    )
    await db.commit()
    return {"id": str(user_id), "status": "deleted"}
