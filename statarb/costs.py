"""Trading costs of the daily book: half spread, market impact, hedge trading cost and borrow fee.

Python reference for the C++ engine, like ``statarb.signals``. Formulas, parameters and sources are in
``docs/costs.md``; the base cost model is fixed before the grid from sources only (ADR 0001).
"""

from __future__ import annotations

import logging
import warnings
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from statarb.signals import TRADING_DAYS, EngineData

log = logging.getLogger(__name__)

Array = npt.NDArray[np.float64]
CostModel = dict[str, Any]

# The base cost model, the same for every trial (ADR 0001, sources in docs/costs.md).
BASE: CostModel = {
    "spread": 3,  # half spread, bps a trade: S&P 500 effective spread 6.1 bps (Jahan-Parvar and Zikes, 2019)
    "impact": "vol",  # temporary impact on the daily volatility (Almgren et al., 2005)
    "impact_eta": 0.036,  # 0.142 x (0.01 / 0.1) ** 0.6: their eta, order executed in 10% of the day
    "impact_exp": 0.6,  # Almgren et al. (2005)
    "vol_days": 20,  # our choice: days before the trade for the volatility
    "capital": 100_000_000,  # reference capital: positions of lam * capital dollars
    "volume": "median",  # daily dollar volume, median of the previous days
    "volume_days": 20,  # our choice: Almgren et al. use 10 days
    "etf_bps": 1,  # one-tick half spread of a sector SPDR, paid on every dollar of factor traded
    "borrow_bps": 25,  # a year, stocks held short and net short ETFs (D'Avolio, 2002; Bhojraj et al., 2024)
}
# The base before #17: Abdi-Ranaldo half spread and the linear impact of Almgren and Chriss (2000), one spread
# for each 1% of the daily volume traded, no hedge or borrow cost.
EARLIER: CostModel = {
    "spread": "abdi_ranaldo",
    "impact": "spread",
    "impact_eta": 1,
    "impact_exp": 1,
    "capital": 100_000_000,
    "volume": "median",
    "volume_days": 20,
    "etf_bps": 0,
    "borrow_bps": 0,
}
HALF_SPREAD: CostModel = {**EARLIER, "impact_eta": 0}  # the week 2 cost: estimated half spread only
FIXED: CostModel = {**HALF_SPREAD, "spread": 5}  # Avellaneda and Lee: 5 bps per trade, nothing else

# Reporting only, outside N: the selection uses the net of BASE, the others are stress tests.
SCENARIOS: dict[str, CostModel] = {
    "5 bps per trade (paper)": FIXED,
    "10 bps per trade": {**FIXED, "spread": 10},
    "20 bps per trade": {**FIXED, "spread": 20},
    "half spread, no impact (week 2)": HALF_SPREAD,
    "earlier base": EARLIER,
    "base": BASE,
    "base, half spread 6 bps": {**BASE, "spread": 6},
    "base, impact x 0.5": {**BASE, "impact_eta": BASE["impact_eta"] * 0.5},
    "base, impact x 2": {**BASE, "impact_eta": BASE["impact_eta"] * 2},
    "base, linear impact": {**BASE, "impact_exp": 1},
    "base, hedge 5 bps": {**BASE, "etf_bps": 5},
    "base, borrow 40 bps": {**BASE, "borrow_bps": 40},
}
CAPITALS = (10_000_000, 30_000_000, 100_000_000, 300_000_000, 1_000_000_000)  # capacity curve, reporting


def daily_volume(dollar_volume: pd.DataFrame, days: int, stat: str = "median") -> pd.DataFrame:
    """Daily dollar volume known before each day: median or mean of rows t-days .. t-1, half of them at least.

    Almgren and Chriss calibrate on the median daily volume; the brief speaks of ADV, the mean. A zero value
    (a stock halted for most of the window) is NaN: no trade can be sized on it.
    """
    assert stat in ("median", "mean"), f"unknown volume statistic {stat}"
    rolling = dollar_volume.rolling(days, min_periods=days // 2)
    volume = (rolling.median() if stat == "median" else rolling.mean()).shift(1)
    return volume.where(volume > 0)


def volatility(returns: pd.DataFrame, days: int) -> pd.DataFrame:
    """Daily volatility known before each day: std of the returns of rows t-days .. t-1, half at least."""
    return returns.rolling(days, min_periods=days // 2).std().shift(1)


def _fill_traded(values: Array, traded: npt.NDArray[np.bool_], name: str) -> Array:
    """Give a traded stock-day with no value the median of that day over the stocks that have one."""
    missing = traded & np.isnan(values)
    if not missing.any():
        return values
    log.debug("%d trades without %s: the median of the day is used", int(missing.sum()), name)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a day with no value at all stays NaN
        day_median = np.nanmedian(values, axis=1, keepdims=True)
    out = np.where(missing, day_median, values)
    assert np.isfinite(out[traded]).all(), f"trade on a day without any {name}"
    return out


def daily_costs(held: Array, etf: Array, data: EngineData, lam: float, model: CostModel) -> pd.DataFrame:
    """Daily cost of the book by component, as returns on the reference capital.

    Parameters
    ----------
    held : np.ndarray
        Position held on each day (+1, -1, 0), date x ticker, after the delay.
    etf : np.ndarray
        Net position in each ETF held on each day, in dollars per ``lam`` of capital (negative = short),
        date x ETF: the hedges of all positions netted.
    data : EngineData
        Engine inputs; ``spread``, ``dollar_volume`` and ``returns`` are used.
    lam : float
        Dollars of stock per position, as a fraction of the reference capital.
    model : CostModel
        Cost parameters, as `BASE`.

    Returns
    -------
    pd.DataFrame
        Columns ``spread``, ``impact``, ``etf``, ``borrow``. A stock trade of ``q = lam * capital * |change|``
        dollars pays, per dollar, ``spread / 2 + impact_eta * scale * (q / volume / 1%) ** impact_exp``, with
        ``scale`` the spread of the stock (``impact = "spread"``) or its daily volatility (``"vol"``).

    Notes
    -----
    With ``impact_exp = 1`` and the spread as scale this is eq. (13) of Almgren and Chriss: an order executed
    within one period pays ``epsilon |X| + eta X^2 / tau`` and no permanent impact, which only moves the
    later prices. Spread, volume and volatility of row t are known before day t. A trade with no value takes
    the median of that day (the spread rule of week 2). The ETF leg pays ``etf_bps`` on the change of the net
    ETF positions; the borrow fee accrues every trading day on the stocks held short and the net short ETFs.
    """
    trades = np.abs(np.diff(held, axis=0, prepend=0.0))
    traded = trades > 0
    sp = _fill_traded(data.spread.to_numpy(dtype=np.float64), traded, "spread")
    if isinstance(model["spread"], str):
        assert model["spread"] == "abdi_ranaldo", f"unknown spread model {model['spread']}"
        half = sp / 2
    else:
        half = np.full(held.shape, model["spread"] * 1e-4)
    spread = lam * np.where(traded, trades * half, 0.0).sum(axis=1)

    impact = np.zeros(len(held))
    if model["impact_eta"]:
        if model["impact"] == "spread":
            scale = sp
        else:
            assert model["impact"] == "vol", f"unknown impact scale {model['impact']}"
            scale = _fill_traded(volatility(data.returns, model["vol_days"]).to_numpy(), traded, "volatility")
        volume = daily_volume(data.dollar_volume, model["volume_days"], model["volume"]).to_numpy()
        volume = _fill_traded(volume, traded, "volume")
        participation = np.where(traded, lam * model["capital"] * trades / volume, 0.0)
        per_dollar = model["impact_eta"] * scale * (participation / 0.01) ** model["impact_exp"]
        impact = lam * np.where(traded, trades * per_dollar, 0.0).sum(axis=1)

    etf_leg = lam * np.abs(np.diff(etf, axis=0, prepend=0.0)).sum(axis=1) * model["etf_bps"] * 1e-4
    short = np.clip(-held, 0, None).sum(axis=1) + np.clip(-etf, 0, None).sum(axis=1)
    borrow = lam * short * model["borrow_bps"] * 1e-4 / TRADING_DAYS
    return pd.DataFrame(
        {"spread": spread, "impact": impact, "etf": etf_leg, "borrow": borrow}, index=data.returns.index
    )


def execution_time(volume: Array, vol: Array, impact_1pct: Array, risk_aversion: float = 1e-6) -> Array:
    """Characteristic time ``theta = 1 / kappa`` of the Almgren-Chriss trajectory, in days, linear impact.

    Parameters
    ----------
    volume, vol : np.ndarray
        Daily dollar volume and daily volatility of the stock.
    impact_1pct : np.ndarray
        Price impact of trading 1% of the daily volume in a day, as a fraction of the price (one spread in
        the calibration of the paper).
    risk_aversion : float
        Lambda of Almgren and Chriss, per dollar (their example: 1e-6).

    Returns
    -------
    np.ndarray
        ``theta = sqrt(impact_1pct / (0.01 * lambda * vol^2 * volume))``.

    Notes
    -----
    For a stock at price S with V shares a day, ``eta = impact_1pct * S / (0.01 V)`` and the price volatility
    is ``vol * S``, so ``kappa^2 = lambda (vol S)^2 / eta = 0.01 * lambda * vol^2 * volume / impact_1pct``
    (eq. 19 for short periods, without the permanent-impact correction). In theta the position falls by a
    factor e, whatever its size; a stock with zero spread has theta 0.
    """
    return np.sqrt(impact_1pct / (0.01 * risk_aversion * vol**2 * volume))
