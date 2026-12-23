# Cost model

Every trial pays the same cost model, fixed before the grid is run (main presentation, slide 46): the
selection uses the net PnL under `costs.BASE`. The cost scenarios are for reporting only, outside N.
Code: [`statarb/costs.py`](../statarb/costs.py), the Python reference for the C++ engine.

## The daily cost

PnL and costs are returns on a reference capital of 1. A position is `lam` dollars of stock per dollar of
capital (0.02), so in dollars it is `q = lam × capital`. On day t, with `|Δpos|` the change of the position
in a stock (1 for an open or a close), `p = q |Δpos| / V` the share of the stock's daily volume traded and σ
its daily volatility:

```
stock leg   cost_t = lam × Σ_i |Δpos_i| × [ spread  +  η × σ_i × (p_i / 1%) ^ 0.6 ]
hedge leg   cost_t = lam × Σ_k |Δf_k| × etf_bps          (f_k: net position in factor k, ETF or eigenportfolio)
borrow      cost_t = lam × (dollars held short, stocks and ETFs) × borrow_bps / 252
```

For a sector ETF, `Δf_k` is the change of the net ETF position. An eigenportfolio is re-estimated every day and
its sign is arbitrary, so only the exposure change made by that day's stock trades counts,
`Δf_k = Σ_i Δpos_i β_ik × Σ_l |Q_lk|` (dollars of the eigenportfolio), and it pays no borrow fee. It misses the
rebalancing from drifting loadings and rotating factors (too low) and sums the factors in gross without netting
shared stocks (too high); see ADR 0001.

The impact is the temporary impact of Almgren et al. (2005): an order of X shares executed over a fraction T
of the day pays `η σ (X / V T)^(3/5)` of the price, with η = 0.142 ± 0.006 and the exponent 0.600 ± 0.038,
fitted on Citigroup orders in S&P 500 stocks, December 2001 to June 2003 (pp. 20-21). The backtest trades at
the close, so the order is taken to execute in the last tenth of the day (T = 0.1): at p = 1% that is
`0.142 × 0.1^0.6 = 0.036` daily volatilities. For σ = 2% and 2% of the daily volume, the trade pays 3 bps of
half spread and 11 bps of impact.

Decisions and reasons: [ADR 0001](adr/0001-base-cost-model-fixed-before-the-grid.md), settled in #17.

| Parameter | Base | Source |
|---|---|---|
| `spread` | 3 bps per trade | Half the effective spread of S&P 500 stocks, 6.1 bps (TAQ, October 2003 to December 2017; Jahan-Parvar and Zikes, 2019, Table 4 p. 19) |
| `impact`, `impact_eta`, `impact_exp` | `vol`, 0.036, 0.6 | Almgren et al. (2005), eq. (8) and pp. 20-21, at T = 0.1 |
| `vol_days` | 20 | **Not in the papers**: Almgren et al. use an intraday estimator; ours is the std of the daily returns t-20 .. t-1 |
| `volume`, `volume_days` | median, 20 | **Not standard**: Almgren et al. use a 10-day average (p. 11), Frazzini, Israel and Moskowitz (2012) one year (p. 18). The median is robust to index rebalancing and expiry days |
| `capital` | 100 M$ | **Not in the papers**: chosen on participation (below) |
| `etf_bps` | 1 | One-tick spread of a sector SPDR: XLF has a 30-day median spread of 2 bps (State Street, December 2026). Liquid US equity ETFs, 2016-2020: effective spread p25 1.61, median 2.64 bps (Khomyn, Putnins and Zoican, 2024, Table 1 p. 3112). Paid by every factor model; a low rate for PCA eigenportfolios |
| `borrow_bps` | 25 a year | S&P 500 stocks "are almost always general collateral", value-weighted mean fee 17 bps, baseline fee about 15 bps (D'Avolio, 2002, pp. 272, 276, 285). Markit: median 11 bps 2006-2011 (Engelberg, Reed and Ringgenberg, 2018), median stock 39 bps 2006-2021, SPY below the cost of its basket (Bhojraj et al., 2024). No source for sector SPDRs: same rate |

- **Capital.** Neither paper gives one. At 100 M$ the median trade is 1.5% of the daily volume and 99% of the
  trades stay below 10%, the range Almgren et al. fit on. At 1 B$ the median trade is 15% of the daily volume.
- **Timing.** Volume and volatility of row t use data up to day t-1, as the signals. A trade with no volume or
  volatility takes the median of that day over the stocks that have one. In the baseline 2.6% of the trades
  have no volume: CRSP rows of 2006-2016.
- **Windows of 20 days.** The costs follow the market within two weeks: impact rises promptly in a crisis (late
  2008, March 2020), where a 60- or 252-day window would understate it when it matters most. An earnings jump
  raises the volatility of that stock, so its impact, for a month.
- **Left out.** Half the permanent impact, part of the realized cost in Almgren et al. (I/2, p. 21): it needs
  the shares outstanding. Their cost is measured from the pre-trade mid, so it already holds part of the
  spread: adding our half spread counts some of it twice, on the side of caution.

## Why the base does not use the Abdi-Ranaldo spread

The earlier base priced the half spread and the impact (Almgren and Chriss, 2000, section 3.4: 1% of the daily
volume costs one spread) on the Abdi-Ranaldo estimate. On S&P 500 stocks that estimate is noise:

- it is zero on 46% of the stock-days, and the share is the same in every year (37-55%), every source
  (38-46%), every quintile of dollar volume (45-47%) and of price (45-46%). An estimator that measured the
  spread would give fewer zeros on the less liquid stocks;
- the daily term `(c − η)(c − η')` has mean S²/4, about 2e-8 for a 3 bps spread, and a standard deviation of
  1-2e-4: on 21 days the noise is a thousand times the signal, so the mean is negative about half the time and
  truncated to 0;
- the positive values are noise too: median 24 bps, mean 48, p90 122, against an effective spread of 6.1 bps
  measured on TAQ. Jahan-Parvar and Zikes (2019, pp. 2, 13-14) find the same upward bias, driven by
  volatility, in every low-frequency estimator; truncating each two-day estimate before averaging, as Abdi and
  Ranaldo (2017, pp. 12-13) do after Corwin and Schultz (2012), makes it worse (median 97 bps on our data).

A floor (Ardia, Guidotti and Kroencke, 2024, p. 6, suggest the tick) would fix the zeros and keep the random
tail, where the 10% most expensive trades paid 60% of the impact. Since #42 the estimate is in no cost
scenario either; `daily_costs` keeps it as an option (`spread` = `"abdi_ranaldo"`), as the C++ engine does.

## Cost scenarios (reporting only)

`costs.SCENARIOS`, never trials, cut to three in #42:

- **`base`**: the base cost model.
- **`low`** and **`high`**: the base with the impact η × 0.5 and × 2 (main presentation, slide 37: η × {0.5,
  1, 2} fixed in advance). The impact is linear in η, so the engine takes both from the impact of the same run
  and every trial logs their net PnL, `pnl_net_low` and `pnl_net_high` (`docs/trials.md`).

`costs.CAPITALS` gives the capacity curve, net Sharpe ratio of the base from 10 M$ to 1 B$.

The comparison with Table 5 of Avellaneda and Lee (`statarb.baseline`) uses their cost, 5 bps per trade and
nothing else (`costs.PAPER`): the paper's own cost, not a cost scenario.

## Execution time against the signal

The formula needs a linear impact, which the base is not: θ is computed with the calibration of Almgren and
Chriss (2000, section 3.4), 1% of the daily volume costs one spread, on the Abdi-Ranaldo spread (the base
before #17).

Slide 38 asks to compare the Almgren-Chriss execution time θ with the time the signal takes to revert. In the
linear model `theta = sqrt(impact_1pct / (0.01 × lambda × vol² × V))` days (`costs.execution_time`, checked
on the example of the paper: κ about 0.6 a day). With their λ = 1e-6 per dollar and that impact,
the median θ over the baseline trades with a nonzero spread is 4.3 days (p90 8.7), against a median reversion
time of 6.3 days (252 / κ at entry) and an average holding period of 9.6 days. The two times are close: under
this calibration a one-day execution at the close is not a harmless approximation, and the `delay` = 1 check
matters.

## Not modelled

Permanent impact, impact on the ETFs, commissions, the financing of the book, deleveraging in drawdowns,
the gap between an execution in the last tenth of the day and the close price. The PCA hedge is priced as a
basket at `etf_bps`: trading the member stocks, netted with the stock positions, would cost more. The SEC ban
on short sales of about 800 financial stocks (19 September to 8 October 2008).

## References

- Abdi, F. and Ranaldo, A. (2017). A simple estimation of bid-ask spreads from daily close, high, and low
  prices. *Review of Financial Studies* 30(12), 4437-4480.
- Almgren, R. and Chriss, N. (2000). Optimal execution of portfolio transactions. *Journal of Risk* 3, 5-39
  (`source-paper/main-papers/optliq.pdf`).
- Almgren, R., Thum, C., Hauptmann, E. and Li, H. (2005). Direct estimation of equity market impact. *Risk*
  18(7), 57-62. Working paper of 10 May 2005: https://www.cis.upenn.edu/~mkearns/finread/costestim.pdf
- Ardia, D., Guidotti, E. and Kroencke, T. (2024). Efficient estimation of bid-ask spreads from open, high,
  low, and close prices. *Journal of Financial Economics* 161, 103916.
- Avellaneda, M. and Lee, J.-H. (2010). Statistical arbitrage in the US equities market. *Quantitative
  Finance* 10, 761-782 (`source-paper/main-papers/`).
- Bhojraj, S., Du, L., Genc, E. and Zhao, W. (2024). ETF loan market: causes and consequences of high ETF
  lending fees. Working paper, 9 December 2024: https://afajof.org/management/viewp.php?n=151508
- Corwin, S. and Schultz, P. (2012). A simple way to estimate bid-ask spreads from daily high and low prices.
  *Journal of Finance* 67(2), 719-760.
- D'Avolio, G. (2002). The market for borrowing stock. *Journal of Financial Economics* 66, 271-306.
- Engelberg, J., Reed, A. and Ringgenberg, M. (2018). Short-selling risk. *Journal of Finance* 73(2), 755-786
  (numbers from the working paper of October 2014, pp. 7-8).
- Frazzini, A., Israel, R. and Moskowitz, T. (2012). Trading costs of asset pricing anomalies. Working paper:
  https://conference.nber.org/conf_papers/f68262/f68262.pdf
- Jahan-Parvar, M. and Zikes, F. (2019). When do low-frequency measures really measure transaction costs?
  FEDS 2019-051, Federal Reserve Board: https://www.federalreserve.gov/econres/feds/files/2019051pap.pdf
  (published in the *Review of Financial Studies*, 2023).
- Khomyn, M., Putnins, T. and Zoican, M. (2024). The value of ETF liquidity. *Review of Financial Studies*
  37(10), 3092-3148.
- State Street Global Advisors, XLF fund page (30-day median bid/ask spread, read 17 December 2026):
  https://www.ssga.com/us/en/intermediary/etfs/spdr-financial-select-sector-fund-xlf
