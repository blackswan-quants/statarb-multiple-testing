# Cost model

Every trial pays the same cost model, fixed before the grid is run (main presentation, slide 46): the
selection uses the net PnL under `costs.BASE`. The other scenarios are stress tests for reporting, outside N.
Code: [`statarb/costs.py`](../statarb/costs.py), the Python reference for the C++ engine.

## The daily cost

PnL and costs are returns on a reference capital of 1. A position is `lam` dollars of stock per dollar of
capital (0.02), so in dollars it is `q = lam × capital`. On day t, with `|Δpos|` the change of the position
in a stock (1 for an open or a close) and `p = q |Δpos| / V` the share of the stock's daily volume traded:

```
stock leg   cost_t = lam × Σ_i |Δpos_i| × [ s_i / 2  +  η × s_i × (p_i / 1%) ^ exp ]
ETF leg     cost_t = lam × Σ_k |Δetf_k| × etf_bps                 (0 in the base)
borrow      cost_t = lam × (dollars held short) × borrow_bps / 252  (0 in the base)
```

With `exp = 1` this is eq. (13) of Almgren and Chriss (2000): an order executed within one period costs
`ε|X| + η X² / τ`, with ε half the spread and η from their rule "for each one percent of the daily volume we
trade, we incur a price impact equal to the bid-ask spread" (section 3.4). Permanent impact does not appear:
in their model it moves only the prices of later periods.

| Parameter | Base | Source |
|---|---|---|
| `spread` | Abdi-Ranaldo estimate | ε = half the bid-ask spread (Almgren and Chriss, eq. 7 and section 3.4) |
| `impact` | `spread` | Impact in units of the stock's spread (Almgren and Chriss, section 3.4) |
| `impact_eta` | 1 | Their rule: 1% of the daily volume costs one spread. Main presentation, slide 37: × 0.5 and × 2 |
| `impact_exp` | 1 | Linear, eq. (7). 0.6 (Almgren et al., 2005, cited on slide 37) is a scenario |
| `volume` | `median` | **To decide.** "Median daily trading volume" (Almgren and Chriss, section 3.4); the main presentation says ADV, the mean |
| `volume_days` | 20 | **Not in the papers**: days before the trade used for the median |
| `capital` | 100 M$ | **Not in the papers**: chosen on participation (below) |
| `etf_bps` | 0 | **To decide with the team.** The main presentation prices the stock trades only ("cost per stock and per day", slide 38) and says nothing on the ETF leg |
| `borrow_bps` | 0 | **To decide with the team.** Slide 38 asks for a borrow fee on the shorts, with no value and without saying whether the short ETF hedges pay it. 0 until the team picks one |

- **Capital.** Neither paper gives one. At 100 M$ the median trade is 1.5% of the daily volume and 99% of the
  trades stay below 10%, the range of the rule of thumb. At 1 B$ the median trade is 15% of the daily volume.
- **Timing.** Spread and volume of row t use data up to day t-1, as the signals. A trade with no spread or
  volume takes the median of that day over the stocks that have one (week 2 rule for the spread). In the
  baseline 2.6% of the trades have no volume: CRSP rows of 2006-2016.

## What the estimated spread does to the impact

The rule of the paper was calibrated on a quoted spread (1/8 $ on a 50 $ share, 25 bps). Ours is estimated
per stock and day from daily bars, and the estimate is noisy in both directions:

- it is zero for 45% of the traded stock-days, which then pay neither spread nor impact;
- it has a long right tail (median 24 bps, mean 48, p90 122) that the linear rule multiplies by the
  participation: the median trade pays 16 bps of impact, the mean trade 101 bps; the 10% most expensive
  trades pay 60% of all the impact, the top 1% pay 23%.

The scenario "impact on volatility" scales the impact with the daily volatility instead (0.1 σ at 1% of the
daily volume, the square-root-law literature; not one of the reference papers): the mean trade pays 40 bps.

## Scenarios (reporting only)

`costs.SCENARIOS`:

- **Fixed cost of Avellaneda and Lee**: 5 bps per trade on the stock trades and nothing else, plus 10 and 20
  bps as stress. 5 bps is the comparison with the paper.
- **Impact stress of the main presentation** (slide 37): the base with η × 0.5, × 1, × 2, plus η × 0 (half
  spread only, the week 2 net), and the concave exponent 0.6.
- **Impact on volatility**: the alternative scale above.

`costs.CAPITALS` gives the capacity curve, net Sharpe ratio from 10 M$ to 1 B$. `costs.OPEN` moves one open
decision at a time (capital, ETF leg, borrow fee, volume statistic) and the report shows the net Sharpe of the
base and of the paper's 5 bps.

## Execution time against the signal

Slide 38 asks to compare the Almgren-Chriss execution time θ with the time the signal takes to revert. In the
linear model `theta = sqrt(impact_1pct / (0.01 × lambda × vol² × V))` days (`costs.execution_time`, checked
on the example of the paper: κ about 0.6 a day). With their λ = 1e-6 per dollar and the impact of the base,
the median θ over the baseline trades with a nonzero spread is 4.3 days (p90 8.7), against a median reversion
time of 6.3 days (252 / κ at entry) and an average holding period of 9.6 days. The two times are close: under
this calibration a one-day execution at the close is not a harmless approximation, and the `delay` = 1 check
matters.

## Not modelled

Permanent impact of orders spread over several days, impact on the ETFs, commissions (part of ε in Almgren
and Chriss, not in the cost of slide 38), the financing of the book, deleveraging in drawdowns. Borrow fee and
ETF leg are in the code with value 0, pending the team's decision. The PCA hedge: the
eigenportfolios are portfolios of stocks, so trading them should pay the stock-leg costs of every member,
or PCA is hedged with SPY as in the paper.

## References

- Almgren, R. and Chriss, N. (2000). Optimal execution of portfolio transactions. *Journal of Risk* 3, 5-39
  (`source-paper/main-papers/optliq.pdf`).
- Avellaneda, M. and Lee, J.-H. (2010). Statistical arbitrage in the US equities market. *Quantitative
  Finance* 10, 761-782 (`source-paper/main-papers/`).
- Almgren, R., Thum, C., Hauptmann, E. and Li, H. (2005). Direct estimation of equity market impact. *Risk*
  18 (cited by the main presentation; not in `source-paper/`).
