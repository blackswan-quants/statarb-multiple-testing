# Engine input files

`uv run python -m statarb.export` writes the development sample, 2006-01-03 to 2022-12-30, to `data/engine/`:
one CSV per field (8 files). The holdout is not in the files (`docs/protocol.md`), and the export asserts it.

Every file has a header row, `date` (YYYY-MM-DD) as first column and the same 4279 rows, one per trading day.
Missing values are written as `nan`, which `std::stod` reads as NaN.

| File | Columns | Values |
|---|---|---|
| `returns.csv` | 893 tickers | Daily total return (dividends and splits included); NaN without a price |
| `in_index.csv` | same tickers | 1 if the stock is in the S&P 500 that day, else 0 |
| `no_trade.csv` | same tickers | 1 on halted or stale days (return 0, no real trade), else 0 |
| `sector.csv` | same tickers | Sector ETF as its position among the `etf_returns.csv` columns, from 0: 0 = XLB ... 10 = XLC |
| `spread.csv` | same tickers | Estimated bid-ask spread as a fraction of the price (Abdi-Ranaldo) |
| `dollar_volume.csv` | same tickers | Close × volume of the day, in dollars (not changed by splits); NaN without volume (CRSP rows) |
| `etf_returns.csv` | XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY, XLRE, XLC, SPY | Daily total return; NaN before launch (XLRE 2015, XLC 2018) |
| `rf.csv` | `rf` | Daily risk-free return (one-month T-bill, Kenneth French) |

- **Cross-section**: on day t, the tickers with `in_index` = 1. Returns before entry (about one year) are there
  only to fill the rolling windows.
- **No look-ahead**: `sector` and `spread` on row t use data up to t-1, so they are known before day t.
  `dollar_volume` on row t is the volume of day t itself: an ADV for a trade on day t uses rows up to t-1.
- **Universe**: names that join the index after 2022 are not in the files.
