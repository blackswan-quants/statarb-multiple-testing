"""Steps 6-7: daily total returns from unadjusted prices, dividends, splits, delistings and distributions."""

from __future__ import annotations

import logging
from typing import cast

import pandas as pd

from statarb.config import ROOT, setup_logging
from statarb.io import load, save

log = logging.getLogger(__name__)

SERIES = ["ticker", "source", "symbol"]  # a return is only computed inside one source's series
MAX_GAP = pd.Timedelta(days=31)  # a longer gap since the previous row starts a new series


def total_return(df: pd.DataFrame) -> pd.Series:
    """Compute r_t = (C_t + D_t) * k_t / C_{t-1} - 1 within each (ticker, source, symbol) series.

    Parameters
    ----------
    df : pd.DataFrame
        Rows with ``date, ticker, source, symbol, close, div_cash, split_factor`` (``split_factor`` = new
        shares per old share on the ex-date, 1 otherwise; ``div_cash`` per share on the ex-date).

    Returns
    -------
    pd.Series
        Total return aligned with ``df``; NaN on the first row of each series.

    Notes
    -----
    The previous close is the ticker's previous row, used only if it belongs to the same source and symbol.
    So the day after a switch has no return instead of a spurious jump between two price scales (e.g.
    split-adjusted Yahoo vs as-traded CRSP), and a one-day patch from another source never produces a
    two-day return. The previous row must also be at most `MAX_GAP` old: a name that leaves the index and
    comes back years later restarts its history, instead of booking years of price change on one day.
    Gaps inside a series are 22 calendar days at most, gaps between index stints 125 days or more.
    """
    d = df.sort_values(["ticker", "date"])
    key = d[SERIES]
    same = (key == key.shift()).all(axis=1) & (d["date"] - d["date"].shift() <= MAX_GAP)
    r = (d["close"] + d["div_cash"]) * d["split_factor"] / d["close"].shift().where(same) - 1
    return r.reindex(df.index)


def no_trade(p: pd.DataFrame) -> pd.Series:
    """Flag halted or stale days: zero volume, or a flat bar (high == low) at the previous close.

    Notes
    -----
    Such days carry a price but no real trade (e.g. SVB 2023-03-10..14 at 106.04). Their zero return is
    not a calm day, so volatility screens and fills must skip them. Rows without volume (CRSP) are only
    flagged by the flat-bar rule.
    """
    d = p.sort_values(["ticker", "date"])
    prev = d.groupby("ticker")["close"].shift()
    flag = (d["volume"] == 0) | ((d["high"] == d["low"]) & (d["close"] == prev))
    return flag.reindex(p.index)


def apply_delistings(r: pd.DataFrame, delistings: pd.DataFrame) -> pd.DataFrame:
    """Book each hand-listed delisting return on its date and drop the ticker's later rows.

    Parameters
    ----------
    r : pd.DataFrame
        Returns with ``date, ticker, ret, source``.
    delistings : pd.DataFrame
        ``ticker, date, ret`` from ``reference/delistings.csv``.

    Returns
    -------
    pd.DataFrame
        ``r`` with the delisting returns (``source = "delisting"``) and nothing after them.

    Notes
    -----
    Only firms whose price stops being real while they are still in the index need this (failures
    halted before removal). Cash acquisitions end at a close near the offer price and need nothing.
    """
    for ticker, day, ret in zip(delistings["ticker"], delistings["date"], delistings["ret"], strict=True):
        hit = (r["ticker"] == ticker) & (r["date"] == day)
        assert hit.sum() == 1, f"{ticker} has no row on {day:%Y-%m-%d}"
        r.loc[hit, ["ret", "source"]] = [ret, "delisting"]
        r = r[~((r["ticker"] == ticker) & (r["date"] > day))]
    return r


def apply_distributions(r: pd.DataFrame, prices: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Recompute the parent's return on the ex-date of a distribution in kind.

    Parameters
    ----------
    r : pd.DataFrame
        Returns with ``date, ticker, ret, source, no_trade``.
    prices : pd.DataFrame
        ``date, ticker, close``: closes of the parents and of the distributed stocks.
    events : pd.DataFrame
        ``ticker, date, k, cash, spinco, ratio`` (``reference/spinoffs.csv``), a row per distributed stock.

    Returns
    -------
    pd.DataFrame
        ``r`` with the ex-date rows marked ``source = "distribution"``.

    Notes
    -----
    ``r = (P_t k + cash + sum_j ratio_j S_j,t) / P_{t-1} - 1``: k parent shares (after any exchange), ``cash``
    dollars and ``ratio_j`` shares of stock j for each share held the day before, all at the ex-date close.
    Tiingo books the distributed shares as cash at a when-issued value, or not at all.
    """
    close = prices.set_index(["ticker", "date"])["close"].sort_index()
    for key, ev in events.groupby(["ticker", "date"]):
        ticker, day = cast(tuple[str, pd.Timestamp], key)
        hit = (r["ticker"] == ticker) & (r["date"] == day)
        tag = f"{ticker} {day:%Y-%m-%d}"
        assert hit.sum() == 1, f"{tag}: {hit.sum()} rows in the returns, expected 1"
        assert ev[["k", "cash"]].nunique(dropna=False).max() == 1, f"{tag}: the rows disagree on k or cash"
        parent = close.xs(ticker) if ticker in close.index.get_level_values(0) else close.iloc[:0]
        assert day in parent.index and (parent.index < day).any(), f"{tag}: no close on the day or before it"
        prev = parent[parent.index < day].iloc[-1]
        k, cash = ev["k"].iloc[0], ev["cash"].iloc[0]
        spun = ev.dropna(subset=["spinco"])  # a merger leg (k, cash) has no distributed stock
        pairs = zip(spun["spinco"], spun["ratio"], strict=True)
        stocks = sum(ratio * close.get((s, day), float("nan")) for s, ratio in pairs)
        r.loc[hit, ["ret", "source"]] = [(parent[day] * k + cash + stocks) / prev - 1, "distribution"]
    return r


def apply_return_fixes(r: pd.DataFrame, fixes: pd.DataFrame) -> pd.DataFrame:
    """Overwrite the returns that the QA review proved wrong.

    Parameters
    ----------
    r : pd.DataFrame
        Returns with ``date, ticker, ret, source, no_trade``.
    fixes : pd.DataFrame
        ``ticker, date, ret, action`` from ``reference/return_fixes.csv``; ``action`` is ``replace`` (``ret``
        is the reliable value) or ``nan`` (error proven, no reliable value).

    Returns
    -------
    pd.DataFrame
        ``r`` with the fixed rows marked ``source = "fix"``.

    Notes
    -----
    A replaced row also loses its ``no_trade`` flag: Tiingo's flat bar was the error, the stock traded.
    The review rule and the evidence for each row are in issue #16 and ``reference/qa_review.csv``.
    """
    rows = fixes[["ticker", "date", "ret", "action"]].itertuples(index=False)
    for ticker, day, ret, action in rows:
        hit = (r["ticker"] == ticker) & (r["date"] == day)
        assert hit.sum() == 1, f"{ticker} has no row on {day:%Y-%m-%d}"
        assert action in ("replace", "nan") and (action == "nan") == pd.isna(ret), f"{ticker} {day:%Y-%m-%d}"
        r.loc[hit, ["ret", "source"]] = [ret, "fix"]
        if action == "replace":
            r.loc[hit, "no_trade"] = False
    return r


def main() -> None:
    """Save ``returns.parquet``: total returns, delistings, distributions in kind, QA fixes, no-trade flag."""
    setup_logging()
    p = load("prices")
    p["no_trade"] = no_trade(p)
    dl = pd.read_csv(ROOT / "reference" / "delistings.csv", parse_dates=["date"])
    r = apply_delistings(p[["date", "ticker", "ret", "source", "in_index", "no_trade"]].copy(), dl)
    events = pd.read_csv(ROOT / "reference" / "spinoffs.csv", parse_dates=["date"])
    # a spinco often joins the index later: its ex-date close is in Tiingo's full history, not in `p`
    tiingo = load("tiingo_prices", stage="interim").rename(columns={"symbol": "ticker"})
    tiingo = tiingo[["date", "ticker", "close"]]
    closes = pd.concat([p[["date", "ticker", "close"]], tiingo]).dropna(subset=["close"])
    closes = closes.drop_duplicates(["ticker", "date"])  # p first, then a valid Tiingo close
    r = apply_distributions(r, closes, events)
    fixes = pd.read_csv(ROOT / "reference" / "return_fixes.csv", parse_dates=["date"])
    review = pd.read_csv(ROOT / "reference" / "qa_review.csv", parse_dates=["date"])
    fixed = (
        review.loc[review["decision"] != "keep"].set_index(["ticker", "date"]).index.unique()
    )  # day on 2 lists
    fix_days = fixes.set_index(["ticker", "date"]).index
    assert fixed.sort_values().equals(fix_days.sort_values()), "qa_review non-keep days != return_fixes rows"
    both = fix_days.intersection(events.set_index(["ticker", "date"]).index)
    assert both.empty, f"days in both spinoffs.csv and return_fixes.csv: {list(both)}"
    r = apply_return_fixes(r, fixes)
    save(r, "returns")
    idx = r[r["in_index"]]
    log.info(
        "%d rows; index days with a return %.2f%%, no-trade index days %d, delistings %d, distributions %d, "
        "fixes %d",
        len(r),
        100 * idx["ret"].notna().mean(),
        idx["no_trade"].sum(),
        (r["source"] == "delisting").sum(),
        (r["source"] == "distribution").sum(),
        (r["source"] == "fix").sum(),
    )


if __name__ == "__main__":
    main()
