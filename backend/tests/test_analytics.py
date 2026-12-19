import numpy as np
import pandas as pd

from app.services import analytics_service as a


def test_forecast_shape():
    s = pd.Series(np.linspace(0, 10, 20) + np.sin(np.arange(20)))
    r = a.simple_forecast(s, horizon=2)
    assert r["forecast"] and len(r["forecast"]) == 2
    assert r["limitation"]


def test_correlations_only_numeric():
    df = pd.DataFrame({"a": [1, 2, 3], "b": [1.0, 2.0, 3.0], "c": ["x", "y", "z"]})
    pairs = a.correlations(df)
    assert pairs and pairs[0]["pearson"] == 1.0


def test_trend_slope_flat():
    assert a.trend_slope(pd.Series([5.0, 5.0, 5.0])) == 0.0
