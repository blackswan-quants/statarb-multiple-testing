"""QA review of issue #16: evidence for the flagged days, feeding ``reference/qa_review.csv``."""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from statarb.config import setup_logging
from statarb.io import load, save
from statarb.reconcile import THRESHOLD, sp500data_rows, wiki_rows
from statarb.returns import total_return

log = logging.getLogger(__name__)

HOLDOUT = pd.Timestamp("2023-01-01")  # reviewed with the same rule before M4, not now

NOT_INDEPENDENT = ("sp500data:tiingo", "sp500data:wiki")  # sp500-data rows copied from the two sources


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
    sp = sp.rename(columns={"ret": "ret_sp", "source": "sp_source", "close": "close_sp"})
    indep = sp[~sp["sp_source"].str.startswith(NOT_INDEPENDENT)]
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


def main() -> None:
    """Save ``review_tiingo_vs_wiki``: development-period Tiingo vs WIKI gaps, sp500-data verdict."""
    setup_logging()
    grid = load("universe_symbols", stage="interim")
    sp = sp500data_rows(grid, load("sp500data_prices", stage="interim"))
    sp["ret"] = total_return(sp)
    tiingo = load("tiingo_prices", stage="interim").rename(columns={"symbol": "tiingo", "close": "close_a"})
    tiingo = grid[["date", "ticker", "tiingo"]].merge(tiingo[["date", "tiingo", "close_a"]])
    wiki = wiki_rows(grid, load("wiki_prices", stage="interim")).rename(columns={"close": "close_b"})
    flagged = load("recon_tiingo_vs_wiki_flagged", stage="interim")
    flagged = flagged[flagged["date"] < HOLDOUT].merge(tiingo[["date", "ticker", "close_a"]], how="left")
    flagged = flagged.merge(wiki[["date", "ticker", "close_b"]], how="left")
    out = third_source(flagged, sp)
    save(out, "review_tiingo_vs_wiki", stage="interim")
    log.info("tiingo vs wiki, %d days:\n%s", len(out), out["agrees"].value_counts().to_string())


if __name__ == "__main__":
    main()
