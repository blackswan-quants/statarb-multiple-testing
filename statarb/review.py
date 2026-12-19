"""QA review of issue #16: evidence for the flagged days, feeding ``reference/qa_review.csv``."""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from statarb.config import setup_logging
from statarb.io import load, save
from statarb.reconcile import THRESHOLD, sp500data_rows
from statarb.returns import total_return

log = logging.getLogger(__name__)

HOLDOUT = pd.Timestamp("2023-01-01")  # reviewed with the same rule before M4, not now

NOT_INDEPENDENT = ("sp500data:tiingo", "sp500data:wiki")  # sp500-data rows copied from the two sources


def third_source(flagged: pd.DataFrame, sp: pd.DataFrame) -> pd.DataFrame:
    """Say which side of each Tiingo vs WIKI gap an independent sp500-data return agrees with.

    Parameters
    ----------
    flagged : pd.DataFrame
        ``recon_tiingo_vs_wiki_flagged``: ``date, ticker, ret_a`` (Tiingo), ``ret_b`` (WIKI).
    sp : pd.DataFrame
        sp500-data returns: ``date, ticker, source, ret``.

    Returns
    -------
    pd.DataFrame
        ``flagged`` plus ``ret_sp``, ``sp_source`` and ``agrees``: ``tiingo`` or ``wiki`` (the closer one,
        within `THRESHOLD`), ``neither``, or ``missing`` (no independent sp500-data return that day).

    Notes
    -----
    Rows that sp500-data took from Tiingo or WIKI (``-patch`` ones included) are dropped: a source
    cannot confirm itself.
    """
    sp = sp.rename(columns={"ret": "ret_sp", "source": "sp_source"})
    indep = sp[~sp["sp_source"].str.startswith(NOT_INDEPENDENT)].dropna(subset=["ret_sp"])
    indep = indep[["date", "ticker", "ret_sp", "sp_source"]]
    out = flagged.drop(columns="source_b", errors="ignore").merge(indep, how="left")
    assert len(out) == len(flagged), "more than one independent sp500-data row per day"
    da = (out["ret_sp"] - out["ret_a"]).abs()
    db = (out["ret_sp"] - out["ret_b"]).abs()
    out["agrees"] = np.select(
        [out["ret_sp"].isna(), np.minimum(da, db) > THRESHOLD, da <= db],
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
    flagged = load("recon_tiingo_vs_wiki_flagged", stage="interim")
    out = third_source(flagged[flagged["date"] < HOLDOUT], sp)
    save(out, "review_tiingo_vs_wiki", stage="interim")
    log.info("tiingo vs wiki, %d days:\n%s", len(out), out["agrees"].value_counts().to_string())


if __name__ == "__main__":
    main()
