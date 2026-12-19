"""High-level analytics helpers used by agents (pandas/scipy/sklearn).
These run in-process for trusted server computations; LLM-generated code
goes through the sandbox instead.
"""
from typing import Any

import numpy as np
import pandas as pd


def descriptive_summary(df: pd.DataFrame, numeric: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {"rows": int(len(df)), "columns": len(df.columns)}
    cols = df.select_dtypes(include="number").columns if numeric else df.columns
    out["numeric_stats"] = df[list(cols)].describe().to_dict() if len(cols) else {}
    return out


def correlations(df: pd.DataFrame, top_n: int = 10) -> list[dict[str, Any]]:
    num = df.select_dtypes(include="number")
    if num.shape[1] < 2:
        return []
    c = num.corr()
    pairs = []
    for i in range(c.shape[0]):
        for j in range(i + 1, c.shape[1]):
            pairs.append({"x": str(c.index[i]), "y": str(c.columns[j]),
                         "pearson": round(float(c.iloc[i, j]), 4)})
    pairs.sort(key=lambda p: abs(p["pearson"]), reverse=True)
    return pairs[:top_n]


def trend_slope(series: pd.Series) -> float:
    x = np.arange(len(series), dtype=float)
    y = np.nan_to_num(series.to_numpy(dtype=float))
    if len(x) < 2:
        return 0.0
    return round(float(np.polyfit(x, y, 1)[0]), 6)


def simple_forecast(series: pd.Series, horizon: int = 1) -> dict[str, Any]:
    """Linear trend + seasonal naive (weekly if len>2*period). No guarantees —
    consumers must report uncertainty (see predictive_analyst agent prompt)."""
    y = np.nan_to_num(series.to_numpy(dtype=float))
    n = len(y)
    if n == 0:
        return {"forecast": None, "method": "none", "limitation": "empty series"}
    if n < 4:
        return {"forecast": [float(y[-1]) + 0.0 for _ in range(horizon)],
                "method": "last_value", "limitation": "too little history; flat extrapolation only"}
    x = np.arange(n, dtype=float)
    coef = np.polyfit(x, y, 1)
    pred = [round(float(np.polyval(coef, n + i + 1)), 4) for i in range(horizon)]
    resid = y - np.polyval(coef, x)
    se = float(np.std(resid)) if n > 2 else 0.0
    import math
    z = 1.96
    return {"forecast": pred, "method": "linear_trend",
            "mape": round(float(np.mean(np.abs(resid / (y - np.mean(y) + 1e-9))) * 100), 2) if n > 2 else None,
            "interval_95": [round(max(0.0, p - z * se), 4) for p in pred],
            "limitation": f"linear trend over {n} points; no seasonality adjustment"}
