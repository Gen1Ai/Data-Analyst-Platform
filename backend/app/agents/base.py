"""Shared tool groups and helpers for specialist agents.

Tool groups (allowlist model — each agent only gets its group):
  core       : dataset inspection + sandboxed python (HITL) + SQL
  viz        : chart spec generation
  report     : report file generation
  research   : web fetch (via MCP when available)
"""
import json
import logging
import re
from pathlib import Path
from typing import Any

from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from langgraph.types import interrupt

from app.core.config import settings

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sandbox: run untrusted LLM-generated python in a subprocess with scrubbed
# env and a hard timeout. Not full isolation (production: containerize).
# ---------------------------------------------------------------------------
def _run_sandbox(code: str, cwd: str, data_dir: str) -> dict[str, Any]:
    import subprocess, sys, tempfile, os

    runner = (
        "import sys, json, os, traceback\n"
        f"sys.path.insert(0, {cwd!r})\n"
        f"sys.path.insert(0, {data_dir!r})\n"
        "code = sys.stdin.read()\n"
        "import builtins\n"
        "result = {'ok': True, 'output': '', 'error': None}\n"
        "try:\n"
        "    exec(compile(code, '<user_code>', 'exec'), {'__name__': '__sandbox__', 'result': result, 'print': lambda *a, **k: None, 'json': json, 'os': os})\n"
        "except Exception as e:\n"
        "    result['ok'] = False\n"
        "    result['error'] = traceback.format_exc()\n"
        "json.dump(result, open(os.environ.get('DA_OUT', '/tmp/da_out.json'), 'w'))\n"
    )
    out_file = os.path.join(tempfile.gettempdir(), "da_sandbox_out.json")
    env = {k: v for k, v in os.environ.items()
           if k not in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY",
                       "DATABASE_URL", "SECRET_KEY", "ENCRYPTION_MASTER_KEY")}
    env["DA_OUT"] = out_file
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", runner],
            input=code, capture_output=True, text=True,
            timeout=settings.sandbox_timeout_seconds, env=env, cwd=cwd,
        )
        if os.path.exists(out_file):
            payload = json.loads(Path(out_file).read_text())
            os.unlink(out_file)
        else:
            payload = {"ok": proc.returncode == 0, "output": proc.stdout, "error": proc.stderr}
        payload["stderr"] = proc.stderr[-4000:]
        return payload
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Sandbox timed out after {settings.sandbox_timeout_seconds}s"}


def _load_dataset(path: str) -> "Any":
    """pandas load, dispatching on extension."""
    import pandas as pd
    p = Path(path)
    if p.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    if p.suffix.lower() == ".csv":
        return pd.read_csv(path)
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        return pd.read_excel(path)
    if p.suffix.lower() == ".json":
        return pd.read_json(path)
    raise ValueError(f"Unsupported dataset format: {p.suffix}")


def _profile_dataframe(df: "Any") -> dict[str, Any]:
    import pandas as pd
    out: dict[str, Any] = {"rows": int(len(df)), "columns": []}
    for col in df.columns:
        s = df[col]
        out["columns"].append({
            "name": str(col),
            "dtype": str(s.dtype),
            "nulls": int(s.isna().sum()),
            "unique": int(s.nunique()),
            "mean": round(float(s.mean()), 6) if pd.api.types.is_numeric_dtype(s) else None,
            "min": (float(s.min()) if pd.api.types.is_numeric_dtype(s) else None),
            "max": (float(s.max()) if pd.api.types.is_numeric_dtype(s) else None),
        })
    return out


def make_toolsets(data_dir: str, state_holder: dict[str, Any]) -> dict[str, list]:
    """Build tool groups that read datasets from the run's data directory.

    data_dir   : where uploaded datasets live for this run
    state_holder: mutable dict shared with the HITL approval loop
    """
    tools_core = []

    @tool
    def list_datasets() -> str:
        """List all dataset files available for this analysis run."""
        return json.dumps([p.name for p in Path(data_dir).glob("*") if p.is_file()])

    @tool
    def inspect_dataset(filename: str) -> str:
        """Load a dataset and return its profile: columns, dtypes, stats, head rows."""
        df = _load_dataset(str(Path(data_dir) / filename))
        profile = _profile_dataframe(df)
        head = json.loads(df.head(10).to_json(orient="records", date_format="iso"))
        return json.dumps({"profile": profile, "head": head}, default=str)

    @tool
    def describe_dataset(filename: str, question: str = "") -> str:
        """Answer a natural-language question about a dataset using its data."""
        df = _load_dataset(str(Path(data_dir) / filename))
        return json.dumps({
            "rows": len(df),
            "columns": list(df.columns),
            "question": question,
            "note": "Use run_python_code for specific calculations; this tool gives structure only.",
        })

    @tool
    def run_python_code(code: str, reason: str = "") -> str:
        """Execute Python (pandas/numpy/sklearn available) against the datasets.
        Requires user approval before running (human-in-the-loop).
        Return a dict with 'result' key to surface findings to the manager.
        Set result['output'] to a JSON-serializable value."""
        approval = interrupt({
            "type": "approval_required",
            "title": "Run analysis code",
            "detail": reason or "Execute pandas/numpy analysis in a sandbox",
            "code": code,
            "approver_hint": "Approve to run this code, or reject to skip.",
        })
        if not isinstance(approval, dict) or approval.get("approved") is not True:
            return json.dumps({"status": "rejected", "note": "User did not approve code execution"})
        payload = _run_sandbox(code, data_dir, data_dir)
        return json.dumps({"status": "ok" if payload.get("ok") else "error",
                           **{k: v for k, v in payload.items() if k in ("result", "error", "stderr")}})

    @tool
    def sql_query(query: str, database: str = "app", reason: str = "") -> str:
        """Run a read-only SQL query against the built-in DuckDB analytics database.
        Only SELECT/SHOW/DESCRIBE are allowed. Non-SELECT requires approval."""
        q = query.strip().upper()
        is_read = q.startswith(("SELECT", "SHOW", "DESCRIBE", "PRAGMA"))
        if not is_read:
            approval = interrupt({
                "type": "approval_required",
                "title": "Database write requested",
                "detail": reason or "A non-SELECT SQL statement was generated",
                "query": query,
            })
            if not isinstance(approval, dict) or approval.get("approved") is not True:
                return json.dumps({"status": "rejected", "note": "Database modification not approved"})
        try:
            import duckdb
            con = duckdb.connect(str(Path(data_dir) / "analytics.duckdb"))
            try:
                res = con.execute(query)
                cols = [d[0] for d in res.description] if res.description else []
                rows = res.fetchall() if cols else []
                return json.dumps({"columns": cols, "rows": [list(map(str, r)) for r in rows[:500]],
                                  "truncated": len(rows) > 500}, default=str)
            finally:
                con.close()
        except Exception as exc:
            return json.dumps({"status": "error", "error": str(exc)[:500]})

    tools_core = [list_datasets, inspect_dataset, describe_dataset, run_python_code, sql_query]

    # --- viz group ---
    @tool
    def generate_chart(chart_type: str, title: str, data_json: str,
                       x: str = "", y: str = "", series: list[str] = []) -> str:
        """Create a dashboard-ready chart spec. data_json is a list of dicts."""
        data = json.loads(data_json)
        spec = {
            "chart_type": chart_type,
            "title": title,
            "data": data,
            "x": x, "y": y, "series": series,
            "mime": "application/json",
            "render": "plotly" if chart_type in ("line", "scatter", "bar", "area") else "table",
        }
        return json.dumps(spec)

    tools_viz = [generate_chart]

    # --- report group ---
    @tool
    def generate_report(title: str, body_markdown: str,
                       format: str = "html") -> str:
        """Write a report file to the reports dir and return its metadata."""
        import time, hashlib
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower())[:60] or "report"
        name = f"{slug}-{hashlib.md5(title.encode()).hexdigest()[:8]}.{format}"
        out = Path(settings.report_dir) / name
        out.parent.mkdir(parents=True, exist_ok=True)
        if format == "html":
            import markdown as md_lib
            out.write_text(
                "<!doctype html><html><head><meta charset='utf-8'>"
                f"<title>{title}</title><style>body{{font-family:system-ui;max-width:820px;margin:2rem auto;padding:0 1rem}}table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:6px}}code{{background:#f4f4f4;padding:2px 4px}}</style></head><body>{md_lib.markdown(body_markdown)}</body></html>",
                encoding="utf-8",
            )
        elif format == "pdf":
            from app.services.report_service import markdown_to_pdf
            markdown_to_pdf(body_markdown, out, title)
        elif format == "xlsx":
            from app.services.report_service import markdown_to_xlsx
            markdown_to_xlsx(body_markdown, out, title)
        else:
            return json.dumps({"status": "error", "error": "format must be html|pdf|xlsx"})
        return json.dumps({"status": "ok", "kind": "report", "name": name,
                           "path": str(out), "mime": f"application/{format}"})

    tools_report = [generate_report]

    return {"core": tools_core, "viz": tools_viz, "report": tools_report}
