"""Per-user SQLite checkpointing for resumable agent executions."""
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy import create_engine


def get_checkpointer(user_id: int, base_dir: str | Path) -> SqliteSaver:
    """One checkpoint db per user — cross-user state can never mix."""
    user_dir = Path(base_dir) / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    db_path = user_dir / "checkpoints.db"
    # SqliteSaver manages its own connection; a fresh instance per call is fine
    # because executions for a user are serialized by the API layer.
    return SqliteSaver.from_conn_string(str(db_path))
