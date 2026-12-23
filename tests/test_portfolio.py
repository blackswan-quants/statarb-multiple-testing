from collections.abc import Callable

import numpy as np
import pandas as pd

from statarb.costs import PAPER
from statarb.portfolio import backtest, positions, run
from statarb.signals import EngineData

HALF_SPREAD = {**PAPER, "spread": "abdi_ranaldo"}  # estimated half spread only: costs easy to check by hand


def frame(*cols: list[float]) -> pd.DataFrame:
    return pd.DataFrame(np.array(cols, dtype=float).T, pd.bdate_range("2020-01-01", periods=len(cols[0])))


def inputs(r: pd.DataFrame, etf: pd.DataFrame, spread: pd.DataFrame, sector: float = 0.0) -> EngineData:
    """Engine inputs around hand-made returns: one sector ETF, every stock in the index, 100 M$ a day."""
    return EngineData(
        returns=r,
        in_index=0 * r + 1,
        no_trade=0 * r,
        sector=0 * r + sector,
        spread=spread,
        dollar_volume=0 * r + 1e8,
        etf_returns=etf,
    )


def test_state_machine() -> None:
    nan = np.nan
    #         flat  open long    hold   hold    close  flat  open short  hold  hold  close   open   NaN closes
    s = frame([0.0, -1.3, -1.0, -0.6, -0.4, 0.0, 1.3, 1.0, 0.8, 0.7, 1.4, nan, 0.0])
    expected = [0, 1, 1, 1, 0, 0, -1, -1, -1, 0, -1, 0, 0]
    assert positions(s).iloc[:, 0].tolist() == expected
    # between -1.25 and -0.5 a flat stock does not enter; a long does not flip in one day
    assert positions(frame([-1.0, -0.9, -1.3, 1.5, 1.5])).iloc[:, 0].tolist() == [0, 0, 1, 0, -1]


def test_pnl_and_cost_by_hand() -> None:
    r = frame([0.01, 0.02, 0.03, -0.01, 0.04, 0.05])
    e = frame([0.01, 0.00, 0.02, 0.01, 0.00, 0.01])
    one = frame([1.0] * 6)
    pos = frame([0, 0, 1, 1, 0, 0])
    bt = backtest(pos, 0.5 * one, inputs(r, e, 0.002 * one), lam=0.02, cost=HALF_SPREAD)
    # long 1 $ of stock and short 0.5 $ of ETF on days 2 and 3, 0.02 of capital per position
    assert np.allclose(bt.pnl_gross, [0, 0, 0.02 * (0.03 - 0.01), 0.02 * (-0.01 - 0.005), 0, 0])
    # half the spread on the opening and on the closing trade: 0.02 * 0.002 / 2 each
    assert np.allclose(bt.cost, [0, 0, 2e-5, 0, 2e-5, 0])
    assert np.allclose(bt.pnl_net, bt.pnl_gross - bt.cost)
    assert bt.trades.sum() == 2 and bt.n_long.tolist() == [0, 0, 1, 1, 0, 0]
    # a short has the opposite sign
    short = backtest(-pos, 0.5 * one, inputs(r, e, 0.002 * one), lam=0.02, cost=HALF_SPREAD)
    assert np.allclose(short.pnl_gross, -bt.pnl_gross)


def test_turnover_and_positions_by_hand() -> None:
    zero = frame([0.0] * 6, [0.0] * 6, [0.0] * 6)
    #   stock 0: long on days 1-3;  stock 1: short on days 2-4;  stock 2: long on day 4 only
    pos = frame([0, 1, 1, 1, 0, 0], [0, 0, -1, -1, -1, 0], [0, 0, 0, 0, 1, 0])
    bt = backtest(pos, zero, inputs(zero, frame([0.0] * 6), zero + 0.001), lam=0.02, cost=HALF_SPREAD)
    daily = bt.daily()
    assert daily["n_open"].tolist() == [0, 1, 2, 2, 2, 0]
    assert daily["n_entries"].tolist() == [0, 1, 1, 0, 1, 0]
    # day 4: stock 0 closes and stock 2 opens, two positions of 2% each; day 5: two closes
    assert np.allclose(daily["turnover"], [0, 0.02, 0.02, 0, 0.04, 0.04])
    # holding period of the issue, mean n_open / mean n_entries: 7 position-days over 3 entries
    assert np.isclose(daily["n_open"].mean() / daily["n_entries"].mean(), 7 / 3)


def test_hedge_and_delay() -> None:
    e = frame([0.01, -0.02, 0.015, 0.0, 0.01, -0.01])
    one = frame([1.0] * 6)
    pos = frame([0, 1, 0, 0, 0, 0])
    # a stock that is exactly 1.3 times its ETF: hedged, the book earns nothing whatever the position
    flat = backtest(pos, 1.3 * one, inputs(1.3 * e, e, 0.001 * one), cost=HALF_SPREAD)
    assert np.allclose(flat.pnl_gross, 0)
    # decided on row 1: delay 0 earns the return of day 1, delay 1 the one of day 2
    r = frame([0.0, 0.01, 0.03, 0.0, 0.0, 0.0])
    zero = 0 * one
    assert np.isclose(
        backtest(pos, zero, inputs(r, e, zero), lam=1.0, cost=HALF_SPREAD).pnl_gross.iloc[1], 0.01
    )
    late = backtest(pos, zero, inputs(r, e, zero), lam=1.0, delay=1, cost=HALF_SPREAD)
    assert np.isclose(late.pnl_gross.iloc[2], 0.03) and late.pnl_gross.iloc[1] == 0


def test_no_look_ahead_end_to_end(make_data: Callable[..., EngineData]) -> None:
    data = make_data(n_days=200)
    base = run(data)
    assert base.trades.sum() > 0
    bumped = data.returns.copy()
    bumped.iloc[150, 0] += 0.2
    new = run(EngineData(**{**data.__dict__, "returns": bumped}))
    # the shock of day 150 is earned on day 150 at the earliest, never before
    pd.testing.assert_series_equal(new.pnl_gross.iloc[:150], base.pnl_gross.iloc[:150])
    # costs of day 150 use volatility and volume up to day 149
    pd.testing.assert_frame_equal(new.costs.iloc[:151], base.costs.iloc[:151])
    volume = data.dollar_volume.copy()
    volume.iloc[150, :] *= 100
    later = run(EngineData(**{**data.__dict__, "dollar_volume": volume}))
    pd.testing.assert_frame_equal(later.costs.iloc[:151], base.costs.iloc[:151])


def test_trade_without_spread_pays_the_median_of_the_day() -> None:
    r = frame([0.0] * 4, [0.0] * 4, [0.0] * 4)
    zero = 0 * r
    pos = frame([0, 1, 1, 0], [0, 0, 0, 0], [0, 0, 0, 0])
    spread = frame([0.002] * 4, [0.004] * 4, [0.006] * 4)
    spread.iloc[1, 0] = np.nan  # the entry day of stock 0 has no estimate: the median of 0.004 and 0.006
    bt = backtest(pos, zero, inputs(r, zero.iloc[:, :1], spread), lam=0.02, cost=HALF_SPREAD)
    assert np.allclose(bt.cost, [0, 0.02 * 0.005 / 2, 0, 0.02 * 0.002 / 2])
