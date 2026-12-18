"""Rolling regression on the sector ETF and OU fit for every stock and day (Avellaneda and Lee, 2010).

Python reference for the C++ engine: same inputs (``docs/engine_data.md``), same rules, same numbers.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pandas as pd

log = logging.getLogger(__name__)

Array = npt.NDArray[np.float64]

TRADING_DAYS = 252
B_MAX = 0.9672  # b < B_MAX <=> kappa > 8.4: mean reversion faster than ~30 trading days


@dataclass(frozen=True)
class EngineData:
    """Engine inputs, development sample only.

    ``returns``, ``in_index``, ``no_trade``, ``sector``, ``spread`` and ``dollar_volume`` are date x ticker,
    ``etf_returns`` is date x ETF, all on the same dates.
    """

    returns: pd.DataFrame
    in_index: pd.DataFrame
    no_trade: pd.DataFrame
    sector: pd.DataFrame
    spread: pd.DataFrame
    dollar_volume: pd.DataFrame
    etf_returns: pd.DataFrame


@dataclass(frozen=True)
class OUFit:
    """AR(1) fits of several windows, one column each.

    ``kappa``, ``m`` and ``sigma_eq`` are NaN unless ``0 < b < 1``; ``valid`` is ``0 < b < b_max``.
    """

    a: Array
    b: Array
    kappa: Array
    m: Array
    sigma_eq: Array
    valid: npt.NDArray[np.bool_]


@dataclass(frozen=True)
class Signals:
    """Rolling estimates, date x ticker, NaN where the stock is not estimated.

    ``kappa`` is NaN unless ``0 < b < 1``; ``s`` is also NaN where the window fails the kappa filter.
    """

    beta: pd.DataFrame
    kappa: pd.DataFrame
    s: pd.DataFrame


def load_engine_inputs(folder: Path) -> EngineData:
    """Read the CSV files written by ``statarb.export`` (format in ``docs/engine_data.md``)."""
    tables = {
        name: pd.read_csv(folder / f"{name}.csv", index_col="date", parse_dates=True)
        for name in ("returns", "in_index", "no_trade", "sector", "spread", "dollar_volume", "etf_returns")
    }
    data = EngineData(**tables)
    for name in ("in_index", "no_trade", "sector", "spread", "dollar_volume"):
        assert getattr(data, name).columns.equals(data.returns.columns), (
            f"{name}: tickers differ from returns"
        )
    assert data.etf_returns.index.equals(data.returns.index), "etf_returns: dates differ from returns"
    return data


def ou_fit(x: Array, b_max: float = B_MAX) -> OUFit:
    """Fit ``X(k+1) = a + b X(k) + zeta`` by OLS on every column of ``x``.

    Parameters
    ----------
    x : np.ndarray
        Cumulated residuals, shape ``(n, n_windows)``: ``n = 60`` gives 59 pairs.
    b_max : float
        Window valid if ``0 < b < b_max``.

    Returns
    -------
    OUFit
        ``kappa = -252 ln b``, ``m = a / (1 - b)``, ``sigma_eq = sigma_zeta / sqrt(1 - b^2)``.

    Notes
    -----
    ``sigma_zeta`` uses ``n_pairs - 2`` degrees of freedom. On short windows ``b`` is biased downward, so
    ``kappa`` is biased upward and the filter keeps almost every window.
    """
    x0, x1 = x[:-1], x[1:]
    c0 = x0 - x0.mean(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        b = (c0 * (x1 - x1.mean(axis=0))).sum(axis=0) / (c0 * c0).sum(axis=0)
        a = x1.mean(axis=0) - b * x0.mean(axis=0)
        zeta = x1 - a - b * x0
        sigma_zeta = np.sqrt((zeta * zeta).sum(axis=0) / (len(x0) - 2))
        ok = (b > 0) & (b < 1)
        kappa = np.where(ok, -TRADING_DAYS * np.log(b), np.nan)
        m = np.where(ok, a / (1 - b), np.nan)
        sigma_eq = np.where(ok, sigma_zeta / np.sqrt(1 - b * b), np.nan)
    return OUFit(a, b, kappa, m, sigma_eq, ok & (b < b_max))


def rolling_signals(
    data: EngineData, window: int = 60, b_max: float = B_MAX, center_m: bool = True
) -> Signals:
    """Beta on the sector ETF and s-score for every day and stock.

    Parameters
    ----------
    data : EngineData
        Engine inputs.
    window : int
        Returns per estimation window.
    b_max : float
        Filter on the AR(1) coefficient.
    center_m : bool
        Subtract the cross-sectional mean of ``m`` before the s-score (paper, eq. 18).

    Returns
    -------
    Signals
        ``beta``, ``kappa`` and ``s``, same index and columns as ``data.returns``.

    Notes
    -----
    Row t uses the returns of days t-window .. t-1 only. A stock is estimated on day t if it is in the
    index with a sector, and the stock and its ETF have a return on every day of the window, none of them
    a no-trade day for the stock. The OLS has an intercept, so the cumulated residual ends at 0 and
    ``s = (0 - m) / sigma_eq``, plus ``mean(m) / sigma_eq`` with ``center_m``; the mean runs over every stock
    with a defined ``m`` on that day. Same rules as the C++ engine.
    """
    assert window >= 5, "the AR(1) needs at least 4 pairs"
    r = data.returns.to_numpy(dtype=np.float64)
    etf = data.etf_returns.to_numpy(dtype=np.float64)
    sector = data.sector.to_numpy(dtype=np.float64)
    live = data.in_index.to_numpy(dtype=np.float64) == 1
    halted = data.no_trade.to_numpy(dtype=np.float64) == 1
    beta = np.full(r.shape, np.nan)
    s = np.full(r.shape, np.nan)
    kappa = np.full(r.shape, np.nan)
    for t in range(window, len(r)):
        idx = np.flatnonzero(live[t] & ~np.isnan(sector[t]))
        y = r[t - window : t, idx]
        x = etf[t - window : t][:, sector[t, idx].astype(int)]
        good = ~(np.isnan(y).any(axis=0) | np.isnan(x).any(axis=0) | halted[t - window : t, idx].any(axis=0))
        if not good.any():
            continue
        idx, y, x = idx[good], y[:, good], x[:, good]
        xc = x - x.mean(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            b = (xc * (y - y.mean(axis=0))).sum(axis=0) / (xc * xc).sum(axis=0)
        resid = y - y.mean(axis=0) - b * xc
        x_cum = np.cumsum(resid, axis=0)
        fit = ou_fit(x_cum, b_max)
        score = (x_cum[-1] - fit.m) / fit.sigma_eq
        if center_m and np.isfinite(fit.m).any():
            score = score + np.nanmean(fit.m) / fit.sigma_eq
        beta[t, idx] = b
        kappa[t, idx] = fit.kappa
        s[t, idx] = np.where(fit.valid, score, np.nan)
    log.info("signals: %d stock-days with an s-score", int(np.isfinite(s).sum()))
    index, columns = data.returns.index, data.returns.columns
    return Signals(
        pd.DataFrame(beta, index, columns),
        pd.DataFrame(kappa, index, columns),
        pd.DataFrame(s, index, columns),
    )
