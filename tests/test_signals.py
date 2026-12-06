import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from statarb.signals import EngineData, ou_fit, rolling_signals

REFERENCE = json.loads((Path(__file__).parents[1] / "notebooks/data/ou_reference.json").read_text())


def nan(v: float | None) -> float:
    return np.nan if v is None else v


def test_ou_fit_matches_week_1_reference() -> None:
    for case in REFERENCE["estimator_cases"]:
        fit = ou_fit(np.asarray(case["x"])[:, None])
        exp = case["expected"]
        for name in ("a", "b", "kappa", "m", "sigma_eq"):
            assert np.isclose(getattr(fit, name)[0], nan(exp[name]), rtol=1e-9, atol=1e-12, equal_nan=True)
        assert fit.valid[0] == exp["valid"]


def test_rolling_signals_match_week_1_reference(make_data: Callable[..., EngineData]) -> None:
    for case in REFERENCE["regression_cases"]:
        data = make_data(n_days=61, n_stocks=1)
        stock, etf = np.asarray(case["stock_returns"]), np.asarray(case["etf_returns"])
        data.returns.iloc[:60, 0] = stock
        data.etf_returns.iloc[:60, 0] = etf
        sig = rolling_signals(data, center_m=False)
        exp = case["expected"]
        assert np.isclose(sig.beta.iloc[60, 0], exp["beta"], rtol=1e-9)
        assert np.isclose(sig.s.iloc[60, 0], nan(exp["ou"]["s_score"]), rtol=1e-9, equal_nan=True)


def test_no_look_ahead_and_masks(make_data: Callable[..., EngineData]) -> None:
    data = make_data()
    base = rolling_signals(data)
    # a return on day 100 changes the estimates from day 101 on, never before
    bumped = data.returns.copy()
    bumped.iloc[100, 0] += 0.05
    new = rolling_signals(replace(data, returns=bumped))
    pd.testing.assert_frame_equal(new.s.iloc[:101], base.s.iloc[:101])
    assert new.beta.iloc[101, 0] != base.beta.iloc[101, 0]
    # a no-trade day blanks the stock for the 60 days that contain it, and only for that stock
    halted = data.no_trade.copy()
    halted.iloc[70, 0] = 1
    sig = rolling_signals(replace(data, no_trade=halted))
    assert sig.beta.iloc[71:130, 0].isna().all() and sig.beta.iloc[70, 0] == base.beta.iloc[70, 0]
    pd.testing.assert_series_equal(sig.beta.iloc[:, 1], base.beta.iloc[:, 1])
    # a stock out of the index has no estimate that day
    out = data.in_index.copy()
    out.iloc[90, 2] = 0
    assert np.isnan(rolling_signals(replace(data, in_index=out)).beta.iloc[90, 2])
