"""ETF baseline: statistics of the daily PnL, cost scenarios and comparison with Avellaneda and Lee (2010)."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

import numpy as np
import pandas as pd

from statarb.config import DATA, HOLDOUT_START, setup_logging
from statarb.costs import (
    BASE,
    CAPITALS,
    FIXED,
    OPEN,
    SCENARIOS,
    CostModel,
    daily_costs,
    daily_volume,
    execution_time,
    volatility,
)
from statarb.grid import make_config, run_config
from statarb.portfolio import Backtest
from statarb.signals import EngineData, load_engine_inputs, rolling_signals
from statarb.trials import data_hash, log_trial, max_drawdown, sharpe

log = logging.getLogger(__name__)

# Table 5, actual ETFs as factors, "Portfolio" column, 5 bps per trade, Sharpe ratio over the interest rate.
PAPER_BY_YEAR = pd.Series({2002: 2.7, 2003: 0.8, 2004: 1.6, 2005: 0.1, 2006: 0.7, 2007: -0.2})
PAPER_POOLED = {"2003-2007": (0.6, 5), "2002-2007": (0.9, 6)}  # (Sharpe, years)
PAPER_SCENARIO = "5 bps per trade (paper)"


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


def net_of(bt: Backtest, data: EngineData, lam: float, model: CostModel) -> tuple[pd.Series, pd.DataFrame]:
    """Net PnL and daily costs of a backtest under another cost model, with the same positions."""
    costs = daily_costs(bt.held.to_numpy(), bt.etf.to_numpy(), data, lam, model)
    return bt.pnl_gross - costs.sum(axis=1), costs


def report_costs(bt: Backtest, data: EngineData, lam: float, first: pd.Timestamp) -> None:
    """Log what the base cost is made of, the capacity curve and the execution time against the signal."""
    years = len(bt.pnl_gross.loc[first:]) / 252
    trades = bt.trades.loc[first:].sum()
    costs = bt.costs.loc[first:]
    table = pd.DataFrame(
        {
            "% of capital a year": 100 * costs.sum() / years,
            "bps per stock trade": 1e4 * costs.sum() / (lam * trades),
        }
    )
    log.info("base cost, %.0f stock trades a year\n%s", trades / years, table.round(2).to_string())

    held = bt.held.to_numpy()
    traded = np.abs(np.diff(held, axis=0, prepend=0.0)) > 0
    volume = daily_volume(data.dollar_volume, BASE["volume_days"], BASE["volume"]).to_numpy()[traded]
    spread = data.spread.to_numpy()[traded]
    log.info(
        "trades with an estimated spread of zero, which pay neither spread nor impact: %.1f%%",
        100 * np.mean(spread == 0),
    )
    curve = {}
    for capital in CAPITALS:
        row = {"median trade, % of daily volume": 100 * float(np.nanmedian(lam * capital / volume))}
        for name in ("base", "base, concave impact"):
            pnl = net_of(bt, data, lam, {**SCENARIOS[name], "capital": capital})[0]
            row[f"Sharpe, {name}"] = stats(pnl.loc[first:]).sharpe
        curve[f"{capital / 1e6:,.0f} M$"] = row
    log.info("capacity: net Sharpe by reference capital\n%s", pd.DataFrame(curve).T.round(2).to_string())

    open_rows = []
    for name, levels in OPEN.items():
        for changes in levels:
            value = changes[name]
            current = " (current)" if value == BASE[name] else ""
            sharpes = {
                label: stats(net_of(bt, data, lam, {**model, **changes})[0].loc[first:]).sharpe
                for label, model in (("Sharpe, base", BASE), ("Sharpe, 5 bps", FIXED))
            }
            open_rows.append({"decision": name, "value": f"{value}{current}", **sharpes})
    open_table = pd.DataFrame(open_rows).round(2).to_string(index=False)
    log.info("open decisions: net Sharpe of the base and of the paper's 5 bps\n%s", open_table)

    vol = volatility(data.returns, 60).to_numpy()[traded]
    theta = execution_time(volume, vol, BASE["impact_eta"] * spread)
    kappa = rolling_signals(data).kappa.to_numpy()
    opened = (held != 0) & (np.vstack([np.zeros((1, held.shape[1])), held[:-1]]) == 0)
    log.info(
        "execution time theta (Almgren-Chriss, lambda 1e-6 per $), trades with a spread: median %.1f days, "
        "p90 %.1f; signal reversion 252 / kappa at entry: median %.1f days; holding period %.1f days",
        np.nanmedian(theta[spread > 0]),
        np.nanquantile(theta[spread > 0], 0.9),
        np.nanmedian(252 / kappa[opened]),
        (held != 0).sum() / opened.sum(),
    )


def main() -> None:
    """Run the ETF baseline on ``data/engine``, log it as a trial and report it against the paper.

    Notes
    -----
    Running it logs a trial, which counts in N (``docs/trials.md``). ``--no-log`` re-prints a run that is
    already in the log: the run is deterministic, so the numbers are the same. The logged net PnL uses the
    base cost model; the other cost scenarios (``costs.SCENARIOS``) and the capacity curve are reporting
    only, outside N, and never logged. The paper's 5 bps per trade is the one to compare with the paper.
    """
    setup_logging()
    data = load_engine_inputs(DATA / "engine")
    config = make_config()
    bt = run_config(data, config)
    if "--no-log" not in sys.argv:
        log.info("trial %s logged", log_trial(config, bt.pnl_gross, bt.pnl_net, data_hash(DATA / "engine")))
    active = ((bt.n_long + bt.n_short) != 0).to_numpy()
    first = pd.DatetimeIndex(bt.n_long.index)[int(active.argmax())]  # skip days before the first window
    rows = {"gross": bt.pnl_gross}
    for name, model in SCENARIOS.items():
        rows[f"net, {name}"] = net_of(bt, data, config["lam"], model)[0]
    assert np.allclose(rows["net, base"], bt.pnl_net), "the logged net is not the base scenario"
    rows = {name: pnl.loc[first:] for name, pnl in rows.items()}
    table = pd.DataFrame({name: vars(stats(pnl)) for name, pnl in rows.items()}).T
    shown = list(rows)[:2] + list(rows)[4:7]  # gross, paper cost, no impact, impact x 0.5, base
    yearly = pd.DataFrame({name: sharpe_by_year(rows[name]) for name in shown})
    yearly = yearly.join(PAPER_BY_YEAR.rename("paper"))
    log.info(
        "first day with positions %s; positions per day %.0f long, %.0f short",
        first.date(),
        bt.n_long.loc[first:].mean(),
        bt.n_short.loc[first:].mean(),
    )
    log.info("\n%s", table.round(3).to_string())
    log.info("\n%s", yearly.round(2).to_string())
    log.info(
        "vs the paper, net of %s\n%s",
        PAPER_SCENARIO,
        compare_pooled(stats(rows[f"net, {PAPER_SCENARIO}"])).round(2).to_string(),
    )
    report_costs(bt, data, config["lam"], first)


if __name__ == "__main__":
    main()
