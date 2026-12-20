"""ETF baseline portfolio: entry and exit rules, sector-ETF hedge, daily PnL net of the cost model."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import pandas as pd

from statarb.config import DATA, setup_logging
from statarb.costs import BASE, CostModel, daily_costs
from statarb.signals import B_MAX, EngineData, load_engine_inputs, rolling_signals
from statarb.trials import sharpe

log = logging.getLogger(__name__)

Array = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Backtest:
    """Daily results, indexed by trading day. PnL is a return on a reference capital of 1."""

    pnl_gross: pd.Series
    pnl_net: pd.Series
    costs: pd.DataFrame  # cost by component: spread, impact, etf, borrow (``costs.daily_costs``)
    n_long: pd.Series
    n_short: pd.Series
    trades: pd.Series  # stock trades per day (open or close = 1)
    turnover: pd.Series  # stock dollars traded over the reference capital, lam * trades (hedge excluded)
    n_entries: pd.Series  # positions opened per day (flat -> long or short)
    held: pd.DataFrame  # position held on each day, after the delay: +1, -1, 0
    etf: pd.DataFrame  # net position in each ETF, dollars per lam of capital (negative = short)

    @property
    def cost(self) -> pd.Series:
        """Total daily cost, ``pnl_gross - pnl_net``."""
        return self.costs.sum(axis=1).rename("cost")

    def daily(self) -> pd.DataFrame:
        """Daily columns of the trial log (``trials.DAILY_COLUMNS``), as the C++ engine writes them.

        The impact is linear in ``impact_eta``, so the net PnL of the low (eta x 0.5) and high (eta x 2) cost
        scenarios follows from the impact of this run.
        """
        impact = self.costs["impact"]
        return pd.DataFrame(
            {
                "pnl_gross": self.pnl_gross,
                "pnl_net": self.pnl_net,
                "turnover": self.turnover,
                "cost": self.cost,
                "pnl_net_low": self.pnl_net + 0.5 * impact,
                "pnl_net_high": self.pnl_net - impact,
                "n_open": self.n_long + self.n_short,
                "n_entries": self.n_entries,
            }
        )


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
    data: EngineData,
    lam: float = 0.02,
    delay: int = 0,
    cost: CostModel = BASE,
) -> Backtest:
    """Daily PnL of the hedged positions, gross and net of the cost model.

    Parameters
    ----------
    pos, beta : pd.DataFrame
        Position and ETF loading decided on each row; row t only uses returns up to day t-1
        (``rolling_signals``).
    data : EngineData
        Engine inputs: returns, sector ETF of each stock, and what the costs need (spread, dollar volume).
    lam : float
        Dollars of stock per open position, as a fraction of the reference capital. The paper takes
        ``leverage / n_positions``: 0.02 is 2+2 leverage with 100 names per side.
    delay : int
        Extra days between the decision row and the day the position is held. 0 is the paper: decided on
        row t, traded at the close of day t-1, earns the return of day t. 1 is the "execution at t+1" check.
    cost : CostModel
        Cost parameters (``costs.BASE`` by default).

    Returns
    -------
    Backtest
        ``pnl_gross[t] = lam * sum_i pos_i (r_i - beta_i * r_etf(i))``, long 1 $ of stock and short
        ``beta`` $ of its ETF; ``pnl_net = pnl_gross - cost`` with the cost of ``costs.daily_costs``.

    Notes
    -----
    Position, beta and sector held on day t are the ones decided ``delay`` rows earlier. A position keeps
    earning ``lam`` dollars a day (no compounding). A missing return on a held position counts as 0
    (stock gone from the data: closed at the last price). The ETF hedges of all positions are netted per
    ETF, so the book trades only the change of the net ETF position.
    """
    held = _lag(pos.to_numpy(dtype=np.float64), delay)
    held = np.nan_to_num(held)
    active = held != 0
    sec = _lag(data.sector.to_numpy(dtype=np.float64), delay)
    assert np.isfinite(sec[active]).all(), "open position without a sector ETF"
    r = data.returns.to_numpy(dtype=np.float64)
    etf_returns = data.etf_returns.to_numpy(dtype=np.float64)
    etf_ret = np.take_along_axis(etf_returns, np.nan_to_num(sec).astype(int), axis=1)
    b = _lag(beta.to_numpy(dtype=np.float64), delay)
    missing = active & (np.isnan(r) | np.isnan(etf_ret))
    if missing.any():
        log.warning("%d held stock-days with a missing return, counted as 0", int(missing.sum()))
    excess = np.where(active & ~missing, r - b * etf_ret, 0.0)
    gross = lam * (held * excess).sum(axis=1)
    etf = np.column_stack(
        [-np.where(active & (sec == k), held * b, 0.0).sum(axis=1) for k in range(etf_returns.shape[1])]
    )

    costs = daily_costs(held, etf, data, lam, cost)
    index = data.returns.index
    trades = np.abs(np.diff(held, axis=0, prepend=0.0))
    opened = (held != 0) & (np.vstack([np.zeros((1, held.shape[1])), held[:-1]]) == 0)
    return Backtest(
        pnl_gross=pd.Series(gross, index, name="pnl_gross"),
        pnl_net=pd.Series(gross - costs.sum(axis=1).to_numpy(), index, name="pnl_net"),
        costs=costs,
        n_long=pd.Series((held == 1).sum(axis=1), index, name="n_long"),
        n_short=pd.Series((held == -1).sum(axis=1), index, name="n_short"),
        trades=pd.Series(trades.sum(axis=1), index, name="trades"),
        turnover=pd.Series(lam * trades.sum(axis=1), index, name="turnover"),
        n_entries=pd.Series(opened.sum(axis=1), index, name="n_entries"),
        held=pd.DataFrame(held, index, data.returns.columns),
        etf=pd.DataFrame(etf, index, data.etf_returns.columns),
    )


def run(
    data: EngineData,
    window: int = 60,
    b_max: float = B_MAX,
    center_m: bool = True,
    thresholds: tuple[float, float, float, float] = (1.25, 1.25, 0.75, 0.50),
    lam: float = 0.02,
    delay: int = 0,
    cost: CostModel = BASE,
) -> Backtest:
    """Signals, positions and PnL of the ETF baseline on the engine inputs.

    ``thresholds`` is ``(s_bo, s_so, s_bc, s_sc)`` as in `positions`, by default the paper's.
    """
    sig = rolling_signals(data, window, b_max, center_m)
    return backtest(positions(sig.s, *thresholds), sig.beta, data, lam, delay, cost)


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
    log.info("cost, %% of capital a year: %s", (100 * 252 * bt.costs.mean()).round(1).to_dict())


if __name__ == "__main__":
    main()
