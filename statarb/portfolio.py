"""ETF baseline portfolio: entry and exit rules, sector-ETF hedge, daily PnL and half-spread cost."""

from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import pandas as pd

from statarb.config import DATA, setup_logging
from statarb.signals import B_MAX, EngineData, load_engine_inputs, rolling_signals
from statarb.trials import sharpe

log = logging.getLogger(__name__)

Array = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Backtest:
    """Daily results, indexed by trading day. PnL is a return on a reference capital of 1."""

    pnl_gross: pd.Series
    pnl_net: pd.Series
    cost: pd.Series
    n_long: pd.Series
    n_short: pd.Series
    trades: pd.Series  # stock trades per day (open or close = 1)


def positions(
    s: pd.DataFrame, s_bo: float = 1.25, s_so: float = 1.25, s_bc: float = 0.75, s_sc: float = 0.50
) -> pd.DataFrame:
    """Entry and exit rules of the paper as a state machine per stock.

    Parameters
    ----------
    s : pd.DataFrame
        s-score, date x ticker, NaN where the stock cannot be traded.
    s_bo, s_so, s_bc, s_sc : float
        Buy to open if ``s < -s_bo``, sell to open if ``s > s_so``, close a short if ``s < s_bc``, close a
        long if ``s > -s_sc`` (paper: 1.25, 1.25, 0.75, 0.50).

    Returns
    -------
    pd.DataFrame
        Position decided on each row: +1 long, -1 short, 0 flat.

    Notes
    -----
    A closing day does not also open the opposite side: the flip, if the signal is still there, happens the
    next day. A NaN s-score (not in the index, no estimate, window rejected by the kappa filter) closes the
    position, as in the paper ("reject the model and close open trades").
    """
    values = s.to_numpy(dtype=np.float64)
    out = np.zeros_like(values)
    prev = np.zeros(values.shape[1])
    for t, x in enumerate(values):
        new = prev.copy()
        new[(prev == 0) & (x < -s_bo)] = 1
        new[(prev == 0) & (x > s_so)] = -1
        new[(prev == 1) & (x > -s_sc)] = 0
        new[(prev == -1) & (x < s_bc)] = 0
        new[np.isnan(x)] = 0
        out[t] = prev = new
    return pd.DataFrame(out, s.index, s.columns)


def _lag(a: Array, k: int) -> Array:
    """Shift rows down by ``k`` days, NaN in the first ``k``."""
    out = np.full_like(a, np.nan)
    out[k:] = a[: len(a) - k]
    return out


def backtest(
    pos: pd.DataFrame,
    beta: pd.DataFrame,
    sector: pd.DataFrame,
    returns: pd.DataFrame,
    etf_returns: pd.DataFrame,
    spread: pd.DataFrame,
    lam: float = 0.02,
    delay: int = 0,
) -> Backtest:
    """Daily PnL of the hedged positions, gross and net of half the bid-ask spread.

    Parameters
    ----------
    pos, beta, sector : pd.DataFrame
        Position, ETF loading and sector ETF (column of ``etf_returns``) decided on each row; row t only
        uses returns up to day t-1 (``rolling_signals``).
    returns, etf_returns, spread : pd.DataFrame
        Daily returns of stocks and ETFs, and the estimated spread (fraction of price, known before day t).
    lam : float
        Dollars of stock per open position, as a fraction of the reference capital. The paper takes
        ``leverage / n_positions``: 0.02 is 2+2 leverage with 100 names per side.
    delay : int
        Extra days between the decision row and the day the position is held. 0 is the paper: decided on
        row t, traded at the close of day t-1, earns the return of day t. 1 is the "execution at t+1" check.

    Returns
    -------
    Backtest
        ``pnl_gross[t] = lam * sum_i pos_i (r_i - beta_i * r_etf(i))``, long 1 $ of stock and short
        ``beta`` $ of its ETF. ``cost[t] = lam * sum_i |change in pos_i| * spread_i / 2``, on the stock leg
        only: every trade crosses half the spread, a round trip pays one full spread.

    Notes
    -----
    Position, beta and sector held on day t are the ones decided ``delay`` rows earlier. A position keeps
    earning ``lam`` dollars a day (no compounding). A missing return on a held position counts as 0
    (stock gone from the data: closed at the last price). A trade with no spread estimate pays the median
    spread of that day. Not modelled: ETF leg costs, borrow fee, impact.
    """
    held = _lag(pos.to_numpy(dtype=np.float64), delay)
    held = np.nan_to_num(held)
    active = held != 0
    sec = _lag(sector.to_numpy(dtype=np.float64), delay)
    assert np.isfinite(sec[active]).all(), "open position without a sector ETF"
    r = returns.to_numpy(dtype=np.float64)
    etf_ret = np.take_along_axis(
        etf_returns.to_numpy(dtype=np.float64), np.nan_to_num(sec).astype(int), axis=1
    )
    b = _lag(beta.to_numpy(dtype=np.float64), delay)
    missing = active & (np.isnan(r) | np.isnan(etf_ret))
    if missing.any():
        log.warning("%d held stock-days with a missing return, counted as 0", int(missing.sum()))
    excess = np.where(active & ~missing, r - b * etf_ret, 0.0)
    gross = lam * (held * excess).sum(axis=1)

    trades = np.abs(np.diff(held, axis=0, prepend=0.0))
    sp = spread.to_numpy(dtype=np.float64)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a day with no estimate at all stays NaN
        day_median = np.nanmedian(sp, axis=1, keepdims=True)
    unpriced = (trades > 0) & np.isnan(sp)
    if unpriced.any():
        log.warning(
            "%d trades without a spread estimate: the median of that day is used", int(unpriced.sum())
        )
    sp = np.where(np.isnan(sp), day_median, sp)
    assert np.isfinite(sp[trades > 0]).all(), "trade on a day without any spread estimate"
    cost = lam * (trades * np.where(trades > 0, sp, 0.0) / 2).sum(axis=1)

    index = returns.index
    return Backtest(
        pnl_gross=pd.Series(gross, index, name="pnl_gross"),
        pnl_net=pd.Series(gross - cost, index, name="pnl_net"),
        cost=pd.Series(cost, index, name="cost"),
        n_long=pd.Series((held == 1).sum(axis=1), index, name="n_long"),
        n_short=pd.Series((held == -1).sum(axis=1), index, name="n_short"),
        trades=pd.Series(trades.sum(axis=1), index, name="trades"),
    )


def run(
    data: EngineData,
    window: int = 60,
    b_max: float = B_MAX,
    center_m: bool = True,
    thresholds: tuple[float, float, float, float] = (1.25, 1.25, 0.75, 0.50),
    lam: float = 0.02,
    delay: int = 0,
) -> Backtest:
    """Signals, positions and PnL of the ETF baseline on the engine inputs.

    ``thresholds`` is ``(s_bo, s_so, s_bc, s_sc)`` as in `positions`, by default the paper's.
    """
    sig = rolling_signals(data, window, b_max, center_m)
    return backtest(
        positions(sig.s, *thresholds),
        sig.beta,
        data.sector,
        data.returns,
        data.etf_returns,
        data.spread,
        lam,
        delay,
    )


def main() -> None:
    """Run the baseline on ``data/engine`` and log the headline numbers."""
    setup_logging()
    bt = run(load_engine_inputs(DATA / "engine"))
    log.info(
        "days %d, positions per day %.0f long / %.0f short",
        len(bt.pnl_gross),
        bt.n_long.mean(),
        bt.n_short.mean(),
    )
    log.info("Sharpe gross %.2f, net %.2f", sharpe(bt.pnl_gross) or 0.0, sharpe(bt.pnl_net) or 0.0)
    log.info("cost %.1f bps a year", 1e4 * 252 * bt.cost.mean())


if __name__ == "__main__":
    main()
