from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

from statarb.baseline import PAPER_POOLED, Stats, compare_pooled, net_of, sharpe_by_year, stats
from statarb.costs import SCENARIOS
from statarb.portfolio import run
from statarb.signals import EngineData


def pnl(start: str, n: int, mean: float = 0.001, sd: float = 0.01) -> pd.Series:
    sign = np.where(np.arange(n) % 2 == 0, 1.0, -1.0)  # exact mean and (almost exact) std
    return pd.Series(mean + sd * sign, pd.bdate_range(start, periods=n))


def test_stats_and_sharpe_by_year() -> None:
    r = pnl("2010-01-04", 504)
    s = stats(r)
    assert np.isclose(s.sharpe, np.sqrt(252) * 0.1, rtol=0.01) and np.isclose(s.years, 2.0)
    assert np.isclose(s.se, np.sqrt((1 + s.sharpe**2 / 2) / 2.0)) and np.isclose(s.t, s.sharpe / s.se)
    assert np.isclose(s.ann_return, 0.252) and s.max_drawdown < 0
    assert sharpe_by_year(r).index.tolist() == [2010, 2011]


def test_holdout_is_refused() -> None:
    with pytest.raises(AssertionError, match="holdout"):
        stats(pnl("2022-12-01", 60))


def test_compare_pooled_is_zero_when_equal_to_the_paper() -> None:
    paper, years = PAPER_POOLED["2003-2007"]
    se = np.sqrt((1 + paper**2 / 2) / years)
    table = compare_pooled(Stats(years, paper, se, paper / se, 0.0, 0.0, 0.0))
    assert np.isclose(table.loc["2003-2007", "z"], 0.0)
    assert table.loc["2002-2007", "z"] < 0  # 0.6 against the paper's 0.9


def test_cost_scenarios_are_the_columns_of_the_trial_log(make_data: Callable[..., EngineData]) -> None:
    data = make_data(n_days=200)
    bt = run(data)
    assert list(SCENARIOS) == ["base", "low", "high"] and bt.costs["impact"].sum() > 0
    daily = bt.daily()
    assert np.allclose(net_of(bt, data, 0.02, SCENARIOS["base"])[0], daily["pnl_net"])
    for name in ("low", "high"):
        assert np.allclose(net_of(bt, data, 0.02, SCENARIOS[name])[0], daily[f"pnl_net_{name}"])
