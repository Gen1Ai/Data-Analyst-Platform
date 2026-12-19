"""Generated report listing + secure download (ownership-checked)."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.base import get_session
from app.database.models import Report, User

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("")
async def list_reports(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    rows = (await db.execute(select(Report).where(Report.user_id == user.id)
                             .order_by(Report.created_at.desc()))).scalars().all()
    return [{"id": r.id, "title": r.title, "format": r.format,
             "conversation_id": r.conversation_id,
             "created_at": r.created_at.isoformat()} for r in rows]


@router.get("/{row_id}/download")
async def download(row_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    row = (await db.execute(select(Report).where(Report.id == row_id))).scalar_one_or_none()
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "Report not found")
    p = Path(row.path)
    if not p.exists():
        raise HTTPException(410, "Report file no longer exists on disk")
    mime = {"html": "text/html", "pdf": "application/pdf",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}[row.format]
    return FileResponse(p, media_type=mime, filename=p.name)
