"""Export the development sample for the C++ engine: one wide CSV per field, stopping before the holdout."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from statarb.config import DATA, ETFS, HOLDOUT_START, setup_logging
from statarb.io import load
from statarb.sector import etf_returns

log = logging.getLogger(__name__)

OUT = DATA / "engine"


def engine_tables(end: date) -> dict[str, pd.DataFrame]:
    """Build the engine inputs up to ``end``, as date x column matrices on the same trading days.

    Parameters
    ----------
    end : date
        Last day exported; later rows are dropped first.

    Returns
    -------
    dict[str, pd.DataFrame]
        ``returns``, ``in_index``, ``no_trade``, ``sector``, ``spread``, ``dollar_volume`` (date x ticker,
        same tickers),
        ``etf_returns`` (date x ETF, in the order of `ETFS`) and ``rf`` (one column).

    Notes
    -----
    Tickers are the names in the index on at least one day up to ``end``: a name that joins later is left out,
    so its pre-entry history cannot hint at future membership. ``sector`` is the 0-based position of the
    stock's ETF among the ``etf_returns`` columns, so the engine can index the ETF matrix directly.
    ``dollar_volume`` is close x volume of day t, unaffected by splits: an ADV for trading on day t must use
    rows up to t-1.
    """
    end_ts = pd.Timestamp(end)
    r = load("returns")
    r = r[r["date"] <= end_ts]
    r = r[r["ticker"].isin(r.loc[r["in_index"], "ticker"].unique())]
    dates = pd.DatetimeIndex(sorted(r["date"].unique()))
    tickers = sorted(r["ticker"].unique())

    def wide(df: pd.DataFrame, col: str) -> pd.DataFrame:
        return df.pivot(index="date", columns="ticker", values=col).reindex(index=dates, columns=tickers)

    sec = load("sector")
    sec["sector"] = sec["sector"].map({e: i for i, e in enumerate(ETFS)})
    spread = load("spread")
    px = load("prices")
    px = px[px["date"] <= end_ts].assign(dollar_volume=lambda d: d["close"] * d["volume"])
    return {
        "returns": wide(r, "ret"),
        "in_index": wide(r, "in_index").eq(True).astype(int),
        "no_trade": wide(r, "no_trade").eq(True).astype(int),
        "sector": wide(sec[sec["date"] <= end_ts], "sector"),
        "spread": wide(spread[spread["date"] <= end_ts], "spread"),
        "dollar_volume": wide(px, "dollar_volume"),
        "etf_returns": etf_returns().reindex(index=dates, columns=ETFS),
        "rf": load("factors")[["RF"]].rename(columns={"RF": "rf"}).reindex(dates),
    }


def write_csv(tables: dict[str, pd.DataFrame], out: Path) -> None:
    """Write each table as ``<name>.csv``: header row, ``date`` first column, missing values as ``nan``."""
    out.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        path = out / f"{name}.csv"
        df.to_csv(path, index_label="date", date_format="%Y-%m-%d", float_format="%.10g", na_rep="nan")
        log.info("%s: %d x %d, %.1f MB", path.relative_to(DATA), *df.shape, path.stat().st_size / 1e6)


def main() -> None:
    """Export the development sample to ``data/engine``; no file may reach `HOLDOUT_START`."""
    setup_logging()
    holdout = date.fromisoformat(HOLDOUT_START)
    tables = engine_tables(holdout - timedelta(days=1))
    assert all(df.index.max() < pd.Timestamp(holdout) for df in tables.values()), "holdout in the export"
    write_csv(tables, OUT)


if __name__ == "__main__":
    main()
