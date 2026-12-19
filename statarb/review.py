"""QA review of issue #16: evidence for the flagged days, feeding ``reference/qa_review.csv``."""

from __future__ import annotations

import logging
import sqlite3

import numpy as np
import pandas as pd

from statarb.config import DATA, HOLDOUT_START, setup_logging
from statarb.io import load, save
from statarb.reconcile import THRESHOLD, sp500data_rows, wiki_rows
from statarb.returns import total_return

log = logging.getLogger(__name__)

HOLDOUT = pd.Timestamp(HOLDOUT_START)  # reviewed with the same rule before M4, not now

NOT_INDEPENDENT = ("sp500data:tiingo", "sp500data:wiki")  # sp500-data rows copied from the two sources


def independent(sp: pd.DataFrame) -> pd.DataFrame:
    """Keep the sp500-data rows that are not copies of Tiingo or WIKI (``-patch`` ones included)."""
    return sp[~sp["source"].str.startswith(NOT_INDEPENDENT)]


def third_source(flagged: pd.DataFrame, sp: pd.DataFrame) -> pd.DataFrame:
    """Say which side of each Tiingo vs WIKI gap an independent sp500-data return agrees with.

    Parameters
    ----------
    flagged : pd.DataFrame
        ``recon_tiingo_vs_wiki_flagged`` with the day's closes: ``date, ticker, ret_a, close_a`` (Tiingo),
        ``ret_b, close_b`` (WIKI).
    sp : pd.DataFrame
        sp500-data rows: ``date, ticker, source, ret, close``.

    Returns
    -------
    pd.DataFrame
        ``flagged`` plus ``ret_sp``, ``sp_source`` and ``agrees``: ``tiingo`` or ``wiki`` (the closer one,
        within `THRESHOLD`), ``neither``, or ``missing`` (no independent sp500-data row that day).

    Notes
    -----
    Rows that sp500-data took from Tiingo or WIKI (``-patch`` ones included) are dropped: a source
    cannot confirm itself. A one-day patch has a close but no return, so there the closes are compared
    instead (relative gap); Yahoo closes are split-adjusted and never compared that way.
    """
    indep = independent(sp).rename(columns={"ret": "ret_sp", "source": "sp_source", "close": "close_sp"})
    usable = indep["ret_sp"].notna() | ~indep["sp_source"].str.startswith("sp500data:yahoo")
    indep = indep.loc[usable, ["date", "ticker", "ret_sp", "close_sp", "sp_source"]]
    out = flagged.drop(columns="source_b", errors="ignore").merge(indep, how="left")
    assert len(out) == len(flagged), "more than one independent sp500-data row per day"
    by_ret = out["ret_sp"].notna()
    da = (out["ret_sp"] - out["ret_a"]).abs().where(by_ret, (out["close_sp"] / out["close_a"] - 1).abs())
    db = (out["ret_sp"] - out["ret_b"]).abs().where(by_ret, (out["close_sp"] / out["close_b"] - 1).abs())
    out["agrees"] = np.select(
        [da.isna(), np.minimum(da, db) > THRESHOLD, da <= db],
        ["missing", "neither", "tiingo"],
        "wiki",
    )
    return out


def jump_witnesses(jumps: pd.DataFrame, wiki: pd.DataFrame, sp: pd.DataFrame) -> pd.DataFrame:
    """Say whether the other sources back each jump of the QA list.

    Parameters
    ----------
    jumps : pd.DataFrame
        QA ``jumps`` table: ``date, ticker, ret, source``.
    wiki : pd.DataFrame
        WIKI returns: ``date, ticker, ret``.
    sp : pd.DataFrame
        sp500-data rows: ``date, ticker, source, ret``.

    Returns
    -------
    pd.DataFrame
        ``jumps`` plus ``ret_wiki``, ``ret_sp``, ``sp_source`` and ``group``: ``fixed`` (already a return
        fix), ``confirmed`` (every other source within `THRESHOLD`), ``disputed`` or ``no_witness``.
    """
    sp = independent(sp)[["date", "ticker", "ret", "source"]]
    out = jumps.merge(wiki[["date", "ticker", "ret"]].rename(columns={"ret": "ret_wiki"}), how="left")
    out = out.merge(sp.rename(columns={"ret": "ret_sp", "source": "sp_source"}), how="left")
    assert len(out) == len(jumps), "more than one witness row per day"
    far = ((out["ret_wiki"] - out["ret"]).abs() > THRESHOLD) | (
        (out["ret_sp"] - out["ret"]).abs() > THRESHOLD
    )
    out["group"] = np.select(
        [out["source"] == "fix", out[["ret_wiki", "ret_sp"]].isna().all(axis=1), far],
        ["fixed", "no_witness", "disputed"],
        "confirmed",
    )
    return out


def main() -> None:
    """Save ``review_tiingo_vs_wiki`` and ``review_jumps``: development-period lists with their witnesses."""
    setup_logging()
    grid = load("universe_symbols", stage="interim")
    sp = sp500data_rows(grid, load("sp500data_prices", stage="interim"))
    sp["ret"] = total_return(sp)
    tiingo = load("tiingo_prices", stage="interim").rename(columns={"symbol": "tiingo", "close": "close_a"})
    tiingo = grid[["date", "ticker", "tiingo"]].merge(tiingo[["date", "tiingo", "close_a"]])
    wiki = wiki_rows(grid, load("wiki_prices", stage="interim"))
    wiki["ret"] = total_return(wiki)
    flagged = load("recon_tiingo_vs_wiki_flagged", stage="interim")
    flagged = flagged[flagged["date"] < HOLDOUT].merge(tiingo[["date", "ticker", "close_a"]], how="left")
    flagged = flagged.merge(
        wiki[["date", "ticker", "close"]].rename(columns={"close": "close_b"}), how="left"
    )
    out = third_source(flagged, sp)
    save(out, "review_tiingo_vs_wiki", stage="interim")
    log.info("tiingo vs wiki, %d days:\n%s", len(out), out["agrees"].value_counts().to_string())
    with sqlite3.connect(DATA / "qa.sqlite") as con:
        jumps = pd.read_sql("select date, ticker, ret, source from jumps", con, parse_dates=["date"])
    out = jump_witnesses(jumps[jumps["date"] < HOLDOUT], wiki, sp)
    save(out, "review_jumps", stage="interim")
    log.info("jumps, %d days:\n%s", len(out), out["group"].value_counts().to_string())


if __name__ == "__main__":
    main()
