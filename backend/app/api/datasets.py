"""Dataset upload / list / preview / profile / delete. Strict per-user isolation."""
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.base import get_session
from app.database.models import Dataset, User
from app.services import dataset_service

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
log = logging.getLogger(__name__)


@router.post("/upload")
async def upload(file: UploadFile = File(...), user: User = Depends(get_current_user),
                 db: AsyncSession = Depends(get_session)):
    raw = await file.read()
    try:
        kind = dataset_service.validate_upload(file.filename or "data.csv", len(raw))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    user_dir = Path(user_storage_dir(user.id))
    user_dir.mkdir(parents=True, exist_ok=True)
    name = dataset_service._safe_name(file.filename or f"dataset-{uuid.uuid4().hex[:8]}")
    stored = user_dir / f"{uuid.uuid4().hex[:10]}_{name}"
    stored.write_bytes(raw)
    row = Dataset(user_id=user.id, filename=name, stored_path=str(stored), kind=kind)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    try:
        df = dataset_service.load_dataframe(stored)
        row.num_rows = int(len(df))
        row.num_cols = int(df.shape[1])
        await db.commit()
    except Exception as exc:  # noqa: BLE001 - store anyway; profile on demand
        log.warning("dataset profile failed for %s: %s", stored.name, exc)
    return _row(row)


@router.get("")
async def list(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    rows = (await db.execute(select(Dataset).where(Dataset.user_id == user.id)
                             .order_by(Dataset.created_at.desc()))).scalars().all()
    return [_row(r) for r in rows]


@router.get("/{row_id}")
async def get(row_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    row = await _own(row_id, user.id, db)
    out = _row(row)
    try:
        df = dataset_service.load_dataframe(row.stored_path)
        out["profile"] = dataset_service.profile_dataframe(df)
        out["preview"] = dataset_service.preview_dataframe(df)
        out["quality_report"] = dataset_service.data_quality_report(df)
    except Exception as exc:  # noqa: BLE001
        out["profile_error"] = str(exc)
    return out


@router.delete("/{row_id}")
async def delete(row_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    row = await _own(row_id, user.id, db)
    p = Path(row.stored_path)
    if p.exists():
        p.unlink(missing_ok=True)
    await db.delete(row)
    await db.commit()
    return {"ok": True}


async def _own(row_id: int, user_id: int, db: AsyncSession) -> Dataset:
    row = (await db.execute(select(Dataset).where(Dataset.id == row_id))).scalar_one_or_none()
    if row is None or row.user_id != user_id:
        raise HTTPException(404, "Dataset not found")
    return row


def _row(r: Dataset) -> dict:
    return {"id": r.id, "filename": r.filename, "kind": r.kind,
            "num_rows": r.num_rows, "num_cols": r.num_cols,
            "created_at": r.created_at.isoformat()}


def user_storage_dir(user_id: int) -> str:
    from app.core.config import settings
    return str(settings.upload_dir / str(user_id))
