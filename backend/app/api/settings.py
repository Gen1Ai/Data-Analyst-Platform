"""Workspace/user settings (rate-limit view, storage stats)."""
from fastapi import APIRouter, Depends
from app.api.deps import get_current_user
from app.core.config import settings
from app.database.models import User

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
async def get_settings(user: User = Depends(get_current_user)):
    return {
        "rate_limit_per_minute": settings.rate_limit,
        "max_upload_mb": settings.max_upload_mb,
        "agent_timeout_seconds": settings.agent_timeout_seconds,
        "max_plan_steps": settings.max_plan_steps,
    }
