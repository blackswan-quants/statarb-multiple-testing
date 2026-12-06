"""ETF baseline: statistics of the daily PnL and comparison with Avellaneda and Lee (2010), table 5."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from statarb.config import DATA, HOLDOUT_START, setup_logging
from statarb.grid import make_config, run_config
from statarb.signals import load_engine_inputs
from statarb.trials import log_trial, max_drawdown, sharpe

log = logging.getLogger(__name__)

# Table 5, actual ETFs as factors, "Portfolio" column, 5 bps per trade, Sharpe ratio over the interest rate.
PAPER_BY_YEAR = pd.Series({2002: 2.7, 2003: 0.8, 2004: 1.6, 2005: 0.1, 2006: 0.7, 2007: -0.2})
PAPER_POOLED = {"2003-2007": (0.6, 5), "2002-2007": (0.9, 6)}  # (Sharpe, years)
PAPER_BPS_PER_TRADE = 5
COST_SCENARIOS_BPS = (5, 10, 20)  # per trade, reporting only


@dataclass(frozen=True)
class Stats:
    """Summary of a daily PnL series (returns on the reference capital)."""

    years: float
    sharpe: float
    se: float  # standard error of the annual Sharpe, i.i.d. approximation
    t: float
    ann_return: float
    ann_vol: float
    max_drawdown: float


def stats(pnl: pd.Series) -> Stats:
    """Annualized Sharpe ratio with its standard error, return, volatility and maximum drawdown.

    Parameters
    ----------
    pnl : pd.Series
        Daily returns, development dates only.

    Returns
    -------
    Stats
        ``se = sqrt((1 + SR^2 / 2) / T)`` with T in years, the approximation of the main presentation
        (slide 16); ``t = SR / se``. The Sharpe ratio has no risk-free rate, as in ``docs/trials.md``.
    """
    assert pnl.index.max() < pd.Timestamp(HOLDOUT_START), "holdout dates in the PnL"
    sr = sharpe(pnl)
    assert sr is not None, "constant PnL"
    years = len(pnl) / 252
    se = float(np.sqrt((1 + sr**2 / 2) / years))
    return Stats(years, sr, se, sr / se, 252 * pnl.mean(), np.sqrt(252) * pnl.std(), max_drawdown(pnl))


def sharpe_by_year(pnl: pd.Series) -> pd.Series:
    """Annualized Sharpe ratio of each calendar year; NaN for a year with constant PnL."""
    return pnl.groupby(pd.DatetimeIndex(pnl.index).year).apply(lambda r: sharpe(r) or np.nan)


def compare_pooled(ours: Stats) -> pd.DataFrame:
    """Gap between our Sharpe ratio and the paper's pooled ones, in units of sampling error.

    Notes
    -----
    ``z = (ours - paper) / sqrt(se_ours^2 + se_paper^2)``. The periods differ (ours 2006-2022, the paper's
    2002-2007) and the paper documents a decay of the edge after 2002, so a negative z is not a refutation:
    it measures how far apart the numbers are, given how noisy each one is.
    """
    rows = {}
    for label, (paper, years) in PAPER_POOLED.items():
        se_paper = float(np.sqrt((1 + paper**2 / 2) / years))
        z = (ours.sharpe - paper) / np.sqrt(ours.se**2 + se_paper**2)
        rows[label] = {"paper": paper, "paper se": se_paper, "ours": ours.sharpe, "ours se": ours.se, "z": z}
    return pd.DataFrame(rows).T


def main() -> None:
    """Run the ETF baseline on ``data/engine``, log it as a trial and report it against the paper.

    Notes
    -----
    Running it logs a trial, which counts in N (``docs/trials.md``). ``--no-log`` re-prints a run that is
    already in the log: the run is deterministic, so the numbers are the same. The fixed cost scenarios, in
    basis points per trade, are for reporting only, outside N, and are never logged. The paper's 5 bps is the
    one to compare with.
    """
    setup_logging()
    data = load_engine_inputs(DATA / "engine")
    config = make_config()
    bt = run_config(data, config)
    if "--no-log" not in sys.argv:
        log.info("trial %s logged", log_trial(config, bt.pnl_gross, bt.pnl_net))
    active = ((bt.n_long + bt.n_short) != 0).to_numpy()
    first = pd.DatetimeIndex(bt.n_long.index)[int(active.argmax())]  # skip days before the first window
    rows = {"gross": bt.pnl_gross, "net, estimated spread": bt.pnl_net}
    for bps in COST_SCENARIOS_BPS:
        fixed = pd.DataFrame(2 * bps * 1e-4, data.spread.index, data.spread.columns)  # half spread = bps
        rows[f"net, {bps} bps per trade"] = run_config(replace(data, spread=fixed), config).pnl_net
    rows = {name: pnl.loc[first:] for name, pnl in rows.items()}
    table = pd.DataFrame({name: vars(stats(pnl)) for name, pnl in rows.items()}).T
    yearly = pd.DataFrame({name: sharpe_by_year(pnl) for name, pnl in rows.items()}).join(
        PAPER_BY_YEAR.rename("paper")
    )
    log.info(
        "first day with positions %s; positions per day %.0f long, %.0f short",
        first.date(),
        bt.n_long.loc[first:].mean(),
        bt.n_short.loc[first:].mean(),
    )
    log.info("trades per year %.0f", bt.trades.loc[first:].sum() / stats(rows["gross"]).years)
    log.info("\n%s", table.round(3).to_string())
    log.info("\n%s", yearly.round(2).to_string())
    log.info(
        "vs the paper, net of %d bps per trade\n%s",
        PAPER_BPS_PER_TRADE,
        compare_pooled(stats(rows[f"net, {PAPER_BPS_PER_TRADE} bps per trade"])).round(2).to_string(),
    )


if __name__ == "__main__":
    main()
