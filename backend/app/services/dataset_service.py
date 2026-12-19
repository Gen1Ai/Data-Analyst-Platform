"""Dataset upload, preview, profile, storage. Per-user isolation enforced by
the API layer; this service only ever sees a user's own rows."""
import json
import logging
import re
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.config import settings

log = logging.getLogger(__name__)

ALLOWED_EXT = {".csv", ".xlsx", ".xlsm", ".xls", ".json", ".parquet"}
MAX_ROWS_PREVIEW = 25


def _safe_name(name: str) -> str:
    base = Path(name).name  # strip any path
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:120] or "dataset"
    return base


def validate_upload(filename: str, size_bytes: int) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXT))}")
    max_b = settings.max_upload_mb * 1024 * 1024
    if size_bytes > max_b:
        raise ValueError(f"File exceeds {settings.max_upload_mb} MB limit")
    return ext.lstrip(".")


def load_dataframe(path: str | Path) -> pd.DataFrame:
    p = Path(path)
    s = p.suffix.lower()
    if s == ".parquet":
        return pd.read_parquet(p)
    if s == ".csv":
        return pd.read_csv(p)
    if s in (".xlsx", ".xlsm"):
        return pd.read_excel(p)
    if s == ".xls":
        return pd.read_excel(p, engine="xlrd")
    if s == ".json":
        return pd.read_json(p)
    raise ValueError(f"Unsupported file type {s}")


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    out: dict[str, Any] = {"rows": int(len(df)), "columns": []}
    for col in df.columns:
        s = df[col]
        out["columns"].append({
            "name": str(col), "dtype": str(s.dtype),
            "nulls": int(s.isna().sum()), "unique": int(s.nunique()),
            "mean": round(float(s.mean()), 6) if pd.api.types.is_numeric_dtype(s) else None,
            "min": (float(s.min()) if pd.api.types.is_numeric_dtype(s) and s.notna().any() else None),
            "max": (float(s.max()) if pd.api.types.is_numeric_dtype(s) and s.notna().any() else None),
        })
    return out


def preview_dataframe(df: pd.DataFrame, n: int = MAX_ROWS_PREVIEW) -> list[dict[str, Any]]:
    return json_records(df.head(n))


def json_records(df: pd.DataFrame, head: int | None = None) -> list[dict[str, Any]]:
    d = df if head is None else df.head(head)
    return json.loads(d.to_json(orient="records", date_format="iso"))


def data_quality_report(df: pd.DataFrame) -> dict[str, Any]:
    """Missing / duplicates / outliers summary (used by data_cleaning agent)."""
    report: dict[str, Any] = {
        "rows": int(len(df)),
        "columns": [],
        "duplicate_rows": int(df.duplicated().sum()),
    }
    for col in df.columns:
        s = df[col]
        entry: dict[str, Any] = {"name": str(col), "nulls": int(s.isna().sum()),
                                 "null_ratio": round(float(s.isna().mean()), 4)}
        if pd.api.types.is_numeric_dtype(s) and s.notna().any():
            q1, q3 = s.quantile([0.25, 0.75]).tolist()
            iqr = q3 - q1
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            entry["outliers_iqr"] = int(((s < lo) | (s > hi)).sum())
        report["columns"].append(entry)
    return report
