"""Shared API dependencies: authenticated user loading."""
from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user_id
from app.database.base import get_session
from app.database.models import User


async def get_current_user(user_id: int = Depends(get_current_user_id),
                           db: AsyncSession = Depends(get_session)) -> User:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="User no longer exists")
    return user
