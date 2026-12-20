# Pipeline: from raw files to the DSR

How a price on a vendor's server becomes one number in the deflated Sharpe ratio. Terms follow `GLOSSARY.md`;
decisions are in `docs/adr/`. Written after the phase 3 review of 2026-12-19.

```
download          process (python -m statarb)                      engine                 testing
universe ─┐
tiingo   ─┤  symbols → reconcile → returns → sector → spread → qa → export ─→ C++ engine ─→ log_trial ─→ load_matrix
wiki     ─┤                          ↑ delistings                (≤ 2022)   (Python ETF    (trials/)    → DSR, PBO
sp500data┘                                                                    = parity)
macro ───────────────────────────────────────────────── rf ──┘
```

## 1. Data

| Step | Module | Output | Notes |
|---|---|---|---|
| Universe | `universe` | index members by date | pinned commit of fja05680/sp500 |
| Symbol map | `symbols` | index symbol → Tiingo / WIKI symbol by date | hand overrides in `reference/ticker_overrides.csv` |
| Prices | `tiingo`, `wiki`, `sp500data` | raw prices per source | raw files immutable, logged in `data/raw/manifest.csv` |
| Reconcile | `reconcile` | `prices`: one row per (date, ticker) | source priority Tiingo > WIKI > sp500-data |
| Returns | `returns` | `returns` with `in_index`, `no_trade` | total return inside one source (ADR 0006), delistings (ADR 0005) |
| Sector | `sector` | max-R² sector ETF per stock and day | 252 days up to t-1 (ADR 0004) |
| Spread | `spread` | Abdi-Ranaldo spread per stock and day | feeds the cost model |
| Macro | `macro` | T-bill, VIX, French factors | only `rf` reaches the engine |
| QA | `qa` | review lists in `data/qa.sqlite` | jumps, stale runs, names per day |
| Export | `export` | `data/engine/*.csv`, date × ticker | development period only |

**Universe.** In the engine the universe is the daily mask `in_index`, not a list of tickers. The export keeps
every name that was in the index on at least one day up to 2022, with its whole return history: history before
entry is used only for estimation (PCA windows, regressions), never to open a position. Names that join after
2022 are left out, since their history would reveal a future entry.

**Reconcile and QA select and flag, they never correct.** Cross-source gaps above 1% and QA findings go to
review lists; no price is changed automatically. Corrections, once reviewed, are hand-made files in `reference/`,
like `delistings.csv`, so every change is versioned and visible.

**What removes a stock's s-score.** Each of these makes the 60-day window invalid, so the stock has no s-score
and an open position is closed:

| Cause | Example |
|---|---|
| NaN return | a switch of price source (ADR 0006), a gap in the data |
| `no_trade` day | zero volume, or a flat bar at the previous close (a halt, e.g. SVB in March 2023) |
| exit from the index | `in_index` = 0 |

**Macro.** `rf` is the only macro series in the backtest. VIX and the Fama-French factors are downloaded for the
report (exposure of the PnL to factors, regimes of VIX) and are not on the path of a trial.

**Holdout seal.** Everything upstream of the export (`data/processed`) also holds 2023-2025. The seal is in two
places: `export.py` writes up to 2022-12-30 and asserts it, and `grid.run_config` asserts the config ends before
the holdout. No analysis reads `data/processed` after 2022 (ADR 0003).

**Data freeze (issue #16).** Every review list of the development period was classified by the rule posted on
#16: an independent third source or a primary/reference-press document is evidence, without evidence Tiingo
stays. `reference/qa_review.csv` holds one row per reviewed day (list, decision, evidence, no returns);
`reference/return_fixes.csv` holds the 194 replaced returns, applied by `returns.apply_return_fixes`.
`python -m statarb.review` (after `python -m statarb`) rebuilds the witnesses behind the evidence:
`review_tiingo_vs_wiki` (the independent sp500-data row for each gap) and `review_jumps` (WIKI and sp500-data
for each jump), in `data/interim`.

One extension of the rule, agreed during the review: when a stale Tiingo close is replaced, the next day's
Tiingo return starts from that wrong close and books the move twice. That day takes the WIKI return when
Tiingo and WIKI agree on its close (44 days equal to the cent, RTN 2014-10-30 within 0.2%).

| List | Days | Replaced |
|---|---|---|
| Tiingo vs WIKI over 1% | 769 | 189 (stale Tiingo closes and the day after them; FOXA 2013-07-01 by #22) |
| jumps over 40% | 137 | 6 (SOV 2008-09-29/30; RF, ZION, XL, FITB already fixed above) |
| out-of-index jumps | 7 | 0 |
| stale runs not flagged `no_trade` | 11 | 0 |
| missing returns at the end of a series | 33 | 1 (ACS 2010-02-05, source switch) |
| 2008 failures (Lehman, WaMu, Wachovia) | 3 | 0, the crash is in the crsp prices |
| distributions census (#22) | 2 | 2 (BHGE 2017-07-03, FMC 2019-02-22: Tiingo cash with no payout that day) |

Known limits, accepted at the freeze:

- Gaps between Tiingo and sp500-data were not reviewed.
- The seeded sample of kept rows was not drawn: the owner checked the corrections and approved the lists.
- A missing return after a stock's last trade stays missing, so a held position earns 0 on those days
  (right for cash deals, off by the acquirer's move for stock deals).
- The holdout lists (2023-2025) get the same review before M4.

`python -m statarb` rebuilds `data/engine` byte for byte from the raw files. Its `data_hash` is the SHA-256 of
the lines `<file name> <sha256 of the file>`, sorted by name and joined by newlines:

`data_hash` at the freeze: `47b90bc4551a60bf6e055f39989e45d30f3ad847c7a2f2d1c3f67eee57a94806`

The distributions of issue #22 change the returns, and through them the sector proxy and the spread estimate,
so `data/engine` was frozen again before the grid (#15), rebuilt twice byte for byte:
`data_hash` after #22: `213beda0398b916d6feaa6f9b255f8cbfd530c46365674886bff482c7e2c3faf`.

**Distributions in kind (issue #22).** Tiingo books shares of another company or class as a cash dividend
worth the when-issued price of the day before (or nothing, for a merger leg), and WIKI and Yahoo do the same, so
the parent's ex-date return misses the distributed stock's first regular-way move. `reference/spinoffs.csv`
holds one row per distributed stock (`ticker, date, k, cash, spinco, ratio, evidence`, an 8-K or company
release), and `returns.apply_distributions` recomputes the ex-date return as

```
r = (P_t × k + cash + Σ_j ratio_j × S_j,t) / P_{t-1} − 1
```

with `k` parent shares (a reverse split or an exchange), `cash` dollars and `ratio_j` shares of stock j per
share held the day before, all at the ex-date close. `S_j,t` comes from the processed prices or, for a stock
that joins the index later, from Tiingo's full history. A stock with no price in our data gives NaN: the error
is proven, there is no reliable value. The distributions are applied before `return_fixes`, and no day may be
in both files.

Census rule, three channels, each candidate classified by hand on a primary source: every index day where
Tiingo's `div_cash` is over 3% of the previous close (221 days), the eight #16 days that pointed here, and every
index day with `split_factor` ≠ 1 (251 days). 110 days are distributions in kind (53 computed, 57 NaN).
From the first two channels (222 candidates): 77 days, FMC 2019-03-04 and BHGE 2017-07-05 included, found from
their census days. BAX 2015-07-01, HPQ 2015-11-02 and JCI 2016-10-31 leave `return_fixes`: the WIKI return taken in
#16 values the spinco at its when-issued price (or ignores it). FOXA 2013-07-01 goes to `return_fixes`, since
Tiingo's previous close is the when-issued price; BHGE 2017-07-03 and FMC 2019-02-22 are Tiingo cash with no
payout that day. The rest are cash. Rows from a source other than Tiingo keep their source when the distributed
stock has no price (KMG 2006, BTUUQ 2007, CVC 2011, BEAM 2011, SUN 2012, NE 2014).
From the split channel: 33 more days, where Tiingo books the distributed stock as a split factor (GE 2023 and
2024, T 2022, PFE 2020, MRK 2021, IBM 2021, HON 2018 and 2025, ...). TWX 2009-03-30 is the TWC spin plus a 1-for-3
reverse split: `k` = 1/3 new share per old one, and since the whole ex-date return is recomputed, Tiingo's split
factor is not applied again. Spinco ARNC 2020 is written `ARNC-2020`, because ticker ARNC in our prices is the
parent's own series (Howmet). The other 206 days are real splits (AIG 2009 1-for-20 included), plus three share
exchanges the split factor already prices right (DWDP 2017-09-01 at 1.282, EVHC 2016-12-02 at 0.334, JCI
2016-09-06 at 0.955). Left as Tiingo books them, open: stock special dividends offset by a reverse split (AIV
2019-02-21, AIV 2020-12-01, SLG 2021-01-21), and LEN 2025-01-21 (Millrose, ex-date unclear, no price either way).
In `reference/qa_review.csv`, "keep" means "not in `return_fixes`": a kept day may still be recomputed from
`spinoffs.csv`.

## 2. Strategy

- **Factors**: sector ETF (`etf`), PCA eigenportfolios (`pca_mp`, `pca_15`, `pca_var55`), or ETF then PCA of
  the residuals (`two_stage`).
- **Signal**: OU fit of the cumulated residual on 60 days, kappa filter (`b_max` 0.9672), s-score centred on the
  cross-sectional mean of m. The paper's filter keeps 98.5% of pure-noise windows: kept for pure replication
  and stated as a limit (ADR 0002).
- **Trading**: paper thresholds with hysteresis, position of `lam` × capital per stock, hedges netted per factor.
- **Costs**: the base cost model (ADR 0001), half spread plus Almgren-Chriss impact on participation.

**Two engines.** The C++ engine (`engine/`) runs every config of the grid. The Python reference
(`signals`, `portfolio`, `costs`) covers only `etf` with the OU signal and exists for one reason: a parity test
on that config (every daily column of the trial log equal within 1e-8). Trials that run only in C++ (PCA,
`two_stage`, ablations) are trusted because the shared part matches.

## 3. Testing

**One writer.** A Python wrapper runs `engine_run --out`, reads the daily PnL and calls `log_trial`, the only way
into the trial log (ADR 0007). The wrapper refuses a config it cannot pass to the C++ engine (a key that is
neither a flag nor equal to the engine's built-in value), so a trial's config always matches its PnL. Each trial
records a `data_hash` of `data/engine`: the same config on changed data is a different trial.

**What a trial stores (schema 3, #40).** Each day: `pnl_gross` and `pnl_net` (base cost), `turnover` (stock
dollars traded over the reference capital, hedge excluded), `cost` (total base cost, as a return), `pnl_net_low`
and `pnl_net_high` (net PnL with the impact at eta × 0.5 and eta × 2: the impact is linear in eta, so both come
from the same run), `n_open` (positions open at the close) and `n_entries` (positions opened that day; holding
period = mean `n_open` / mean `n_entries`). The record has `kind` (`trial`, `replay`, `placebo`) and `status`
(`ok`, `failed`); trials of schema 1 and 2 read as `trial` and `ok`, and have only the two PnL columns.

**Matrix check.** Before judging, `judge.check_matrix` checks the trials of the judged `data_hash`: every trial
with status ok has its PnL, all columns share the same dates and none has a gap; otherwise a `MatrixError` names
the trials. It reports N from the log (distinct configs, failed runs included, replays and placebo runs excluded,
#32) next to the columns of the matrix, so a trial missing from the matrix shows. On the M2 log: 9 and 9, 4279 days.

**From log to DSR.** `load_matrix` builds the T × N matrix of daily net returns (gross and the cost scenarios
`net_low`, `net_high` are reporting). From it:
PSR, SR0 and DSR with the raw number of trials, ONC clusters and `dsr_clustered` with the effective number of
trials, PBO with CSCV (`statarb.judge`). Only the trials on the judged `data_hash` enter the matrix; a trial on
other data (the dirty ETF run of 2026-12-06, an earlier freeze and cost model) still counts in the raw N. The
ETF baseline (`statarb.baseline`) is reporting only and never writes to the log.

## 4. Order to M2

1. Review lists: write the correction rule first, classify every flagged day, sample check, corrections in
   `reference/`, then freeze `data/engine` (`data_hash`). Done in #16, see "Data freeze" above.
2. Final base cost model, values from sources only (ADR 0001), with the hedge trading cost and the borrow fee in
   the C++ engine. Done in #17.
3. `two_stage` and the ablation signals in the C++ engine. Done in #18.
4. Wrapper to `log_trial` with `data_hash`, and the parity test. Done in #19.
5. Remove the dummy trial, the one exception to ADR 0007, before anything runs. Done in #20.
6. ADR 0002 accepted, `grid.py` and `docs/grid.md` updated to 9 trials, commit and tag `m2-grid`
   (pre-registration). Done in #15.
7. Run the grid, then DSR (raw and clustered) and PBO. Done in #15, see `docs/results.md`.
8. M4: one run on the holdout.

Steps 1-5 can run in parallel; step 6 needs all of them closed. Changing data or costs after step 6 means
rerunning the whole grid.
