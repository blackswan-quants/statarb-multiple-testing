---
status: accepted
---

# Base cost model fixed before the grid

Selection uses PnL net of one cost model, `costs.BASE`, the same for every trial. Every value in it must be fixed
and committed before the grid is run, and chosen without looking at any trial: a value picked
after seeing results is a hidden selection step that the effective number of trials does not count, and it can
change which config wins (high-turnover configs suffer more from impact).

## Decisions

All values settled in #17 from sources only, before any trial and without the `costs.OPEN` table of
`statarb.baseline` (removed). Sources in `docs/costs.md`.

| Parameter | Value | Reason |
|---|---|---|
| `spread` | 3 bps per trade | Half the effective spread of S&P 500 stocks, 6.1 bps on TAQ 2003-2017 (Jahan-Parvar and Zikes, 2019, Table 4). Constant over 2006-2025: no sourced series by year; the crisis years are covered by a scenario at 6 bps |
| `impact` | `vol` | Almgren et al. (2005): temporary impact is a fraction of the daily volatility, the same function for every large-cap stock |
| `impact_eta` | 0.036 | Their eta 0.142 at a trade rate X / (V T), with execution in the last tenth of the day (T = 0.1) to match the close prices of the backtest: 0.142 x (0.01 / 0.1)^0.6 at 1% of the daily volume |
| `impact_exp` | 0.6 | Their exponent, 0.600 +- 0.038; the square root is rejected at 95% |
| `vol_days` | 20 | Not in the papers (they use an intraday estimator): one trading month, the window of the volume |
| `capital` | 100 M$ | One value, not several: trials at several capitals would always select the smallest (lowest impact) and inflate the number of trials with no strategy alternative behind them. At 100 M$, 99% of the trades stay below 10% of the daily volume, the range the impact models are fitted on. Sensitivity goes in the capacity curve, outside N |
| `volume` | median | Robust to index rebalancing and expiry days, which inflate the mean (ADV) and so understate participation |
| `volume_days` | 20 | Not standard: Almgren et al. (2005) use 10 days, Frazzini, Israel and Moskowitz (2012) one year. One trading month, ending at t-1 |
| `etf_bps` | 1 | Half spread of a sector SPDR at one tick (XLF: 2 bps median spread, State Street); median effective spread of liquid US equity ETFs 2.64 bps (Khomyn, Putnins and Zoican, 2024, Table 1) |
| `borrow_bps` | 25 a year | S&P 500 stocks are almost always general collateral, value-weighted mean fee 17 bps (D'Avolio, 2002); Markit median 11 bps 2006-2011 (Engelberg, Reed and Ringgenberg, 2018) and 39 bps 2006-2021 (Bhojraj et al., 2024). One rate for stocks and factors: no source for sector SPDR fees |

Scope:

- `etf_bps` is the hedge trading cost of every factor model: it is paid on the change of the net position in each
  factor, a sector ETF or a PCA eigenportfolio, in dollars of factor. For PCA the rate is a lower bound: an
  eigenportfolio is a basket of stocks and costs more to trade than an ETF. Without it the ETF hedge would pay and
  the PCA hedge would not, a hidden tilt of the selection towards PCA.
- Eigenportfolios are re-estimated every day and an eigenvector has no sign, so the change of the net position in
  one of them from day to day is not defined. For eigenportfolios the cost counts only the exposure change made by
  the stock trades, on that day's factors: `Δf_k = Σ_i Δpos_i β_ik`, in dollars through the gross weight
  `Σ_l |Q_lk|` of the eigenportfolio. It is an approximation with errors both ways: it ignores the rebalancing from
  drifting loadings and rotating factors (too low), and it sums the factors in gross without netting the stocks they
  share (too high). For two_stage, whose factors are low-variance ETF residuals, the second error dominates. Sector ETFs keep the full change of the net position.
- `borrow_bps` is one rate for the stocks held short and the net short ETF positions. A short eigenportfolio has no
  meaning (the sign is arbitrary), so eigenportfolio hedges pay no borrow fee (too low).
- Half the permanent impact, part of the realized cost in Almgren et al. (2005), is left out: it needs the shares
  outstanding, which the data does not have.
- The Abdi-Ranaldo estimate leaves the base: on S&P 500 stocks its noise is about a thousand times the signal (a
  3 bps spread gives a daily term of 2e-8 against a standard deviation of 1e-4), so it is zero on 46% of the
  stock-days in every year, source, liquidity and price quintile, and its positive values are noise too. It stays
  as a scenario.

## Considered options

- **Several capitals as trials**: rejected, see `capital` above.
- **Impact in spread units on the Abdi-Ranaldo estimate** (Almgren and Chriss, 2000, section 3.4), the earlier
  base: rejected, the estimate is noise on S&P 500 stocks (above). A floor on it would fix the zeros and keep
  the random tail, the part that costs most.
- **Execution over the whole day** (T = 1, `impact_eta` 0.009): cheaper, but it ignores the gap to the close
  price that the backtest trades at.
- **Different borrow fees for stocks and ETFs**: no source for sector SPDRs; the 40 bps scenario covers it.
- **Eigenvectors matched from day to day** (largest cosine, sign fixed) to take the full change of the net position
  in each eigenportfolio: closer to the true turnover, but complex and fragile when the members change.
- **Hedge free for every factor model** (`etf_bps` 0): symmetric, but understates the cost of every trial.
- **PCA hedge priced as trades of its member stocks**, netted with the stock positions: realistic, but it changes
  the positions of both engines; left for later.
- **Choosing the values from the net Sharpe at each level** (the former `costs.OPEN`): rejected, a hidden selection
  step.

## Consequences

- Other cost models (`costs.SCENARIOS`, `costs.CAPITALS`) are cost scenarios: reporting only,
  never trials.
- Changing `costs.BASE` after the grid has run invalidates the selection: the whole grid must be rerun and both
  results reported.

## Note 2026-12-23: three cost scenarios (#42)

The addendum to #33 cut the cost scenarios to `base`, `low` (impact eta x 0.5) and `high` (impact eta x 2). Three
scenarios named above no longer exist: the half spread of 6 bps for the crisis years (`spread` row), the borrow
fee of 40 bps that stood in for sector SPDR fees (Considered options) and the Abdi-Ranaldo spread (Scope). No
cost scenario covers those cases now; the base values do not change. The comparison with Avellaneda and Lee keeps
the paper's own cost, 5 bps per trade (`costs.PAPER`), outside the cost scenarios.
