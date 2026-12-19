"""BYOK provider management. API keys are AES-GCM encrypted at rest and are
never returned to the client after save (only a masked form)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.encryption import encrypt, mask_api_key
from app.database.base import get_session
from app.database.models import ProviderConfig, User
from app.llm.provider_factory import KNOWN_MODELS, test_credentials

router = APIRouter(prefix="/api/providers", tags=["providers"])


class ConnectIn(BaseModel):
    provider: str = Field(pattern="^(anthropic|openai|google|openai_compatible)$")
    api_key: str = Field(min_length=4)
    model: str
    base_url: str | None = None
    is_default: bool = False


class UpdateIn(BaseModel):
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    is_default: bool | None = None


@router.get("")
async def list_providers(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    rows = (await db.execute(select(ProviderConfig).where(ProviderConfig.user_id == user.id))).scalars().all()
    return [{
        "id": r.id, "provider": r.provider, "model": r.model,
        "base_url": r.base_url, "is_default": r.is_default,
        "api_key_masked": "•••• (set)",
        "created_at": r.created_at.isoformat(),
    } for r in rows]


@router.post("/connect")
async def connect(body: ConnectIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    if body.is_default:
        await _clear_defaults(db, user.id)
    row = ProviderConfig(
        user_id=user.id, provider=body.provider, model=body.model,
        base_url=body.base_url, is_default=body.is_default,
        credentials_enc=encrypt({"api_key": body.api_key, "base_url": body.base_url}),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"id": row.id, "provider": row.provider, "model": row.model,
            "is_default": row.is_default, "api_key_masked": mask_api_key(body.api_key)}


@router.post("/test")
async def test(body: ConnectIn, user: User = Depends(get_current_user)):
    ok, msg = await test_credentials(body.provider, body.api_key, body.model, body.base_url)
    if not ok:
        raise HTTPException(422, msg)
    return {"ok": True, "message": msg}


@router.patch("/{row_id}")
async def update(row_id: int, body: UpdateIn, user: User = Depends(get_current_user),
                 db: AsyncSession = Depends(get_session)):
    row = await _own(row_id, user.id, db)
    if body.model is not None:
        row.model = body.model
    if body.base_url is not None:
        row.base_url = body.base_url
    if body.is_default is not None:
        if body.is_default:
            await _clear_defaults(db, user.id)
        row.is_default = body.is_default
    await db.commit()
    return {"id": row.id, "provider": row.provider, "model": row.model,
            "is_default": row.is_default}


@router.delete("/{row_id}")
async def delete(row_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    row = await _own(row_id, user.id, db)
    await db.delete(row)
    await db.commit()
    return {"ok": True}


async def _own(row_id: int, user_id: int, db: AsyncSession) -> ProviderConfig:
    row = (await db.execute(select(ProviderConfig).where(ProviderConfig.id == row_id))).scalar_one_or_none()
    if row is None or row.user_id != user_id:
        raise HTTPException(404, "Provider configuration not found")
    return row


async def _clear_defaults(db: AsyncSession, user_id: int) -> None:
    for r in (await db.execute(select(ProviderConfig).where(
            ProviderConfig.user_id == user_id, ProviderConfig.is_default.is_(True)))).scalars():
        r.is_default = False
