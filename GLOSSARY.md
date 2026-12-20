# Statistical arbitrage under multiple testing

Mean-reversion stat arb on S&P 500 stocks (Avellaneda-Lee), judged with tools that correct for the number of
strategies tried (Deflated Sharpe Ratio, PBO).

## Language

### Data and periods

**Universe**:
Every stock that was in the S&P 500 on at least one day of the sample, delisted names included.
_Avoid_: current constituents

**Cross-section**:
The stocks in the S&P 500 on a given day: the only ones that can be traded that day.

**Development period**:
2006 to 2022: all calibration, trials, DSR and PBO use only these dates.
_Avoid_: in-sample, training set

**Holdout**:
2023 to 2025, sealed: used once, for one config chosen before looking at it.
_Avoid_: out-of-sample, test set

**Sector**:
The sector ETF that best explains a stock's past returns, re-estimated every day. A statistical label, not the
official industry classification.
_Avoid_: GICS sector, industry

**Delisting return**:
The return booked when a stock leaves the market while in the index, from its last real price.

**Distribution in kind**:
A payout to shareholders in shares of another company or of another share class, possibly with cash on the same day.
The parent's return that day counts the distributed shares at their market price.
_Avoid_: spin-off (only one kind), special dividend (cash only)

### Model

**Factor**:
A source of risk shared by many stocks, represented by a tradable return series: a sector ETF or an
eigenportfolio.
_Avoid_: risk driver, hidden factor

**Eigenportfolio**:
A portfolio of stocks whose weights come from one principal component of the stocks' return correlation. A
factor with explicit weights but no economic label.
_Avoid_: PCA factor (say eigenportfolio), latent factor

**Residual**:
The part of a stock's daily return not explained by its factors.
_Avoid_: spread, idiosyncratic return

**Mean-reversion speed**:
How fast a stock's cumulated residual returns to its equilibrium level, as an annual rate (kappa), estimated by
an OU fit on the window.
_Avoid_: mean-reversion time (that is its inverse)

**Holding period**:
How many trading days a position stays open on average.

**Mean-reversion time**:
The typical time the cumulated residual takes to return to equilibrium: 252 / kappa trading days.

**Kappa filter**:
The rule that rejects a window whose mean-reversion time is too long to trade within it. A rejected window gives
no s-score, which closes any open position.
_Avoid_: b filter (same rule, written on the AR(1) coefficient)

### Trading

**S-score**:
How far a stock's cumulated residual is from its mean-reversion level, in units of its equilibrium standard
deviation. Negative means the stock is cheap relative to its factors.
_Avoid_: z-score (that is the ablation signal, not the OU one)

**Position**:
A bet on one stock's residual: long or short one unit of the stock, hedged with beta units of its factors.
_Avoid_: trade (a trade is a change of position)

**Hedge**:
The factor side of a position, sized by beta, that removes the stock's exposure to its factors.

**Leverage**:
The dollars of stock in one position per dollar of reference capital (`lam`).

### Costs

**Spread**:
The estimated bid-ask spread of a stock, as a fraction of its price. Always a cost, never a signal.
_Avoid_: bid-ask, quoted spread (the project never observes quotes)

**Half spread**:
The cost of crossing the spread on a trade: half the spread for every dollar traded, whatever the trade size.

**Impact**:
The cost of moving the price with one's own order. It grows with the share of the daily volume traded.
_Avoid_: slippage (vague: covers half spread and impact together)

**Reference capital**:
The dollar size of the book on which PnL is computed as a return. It sets participation, so impact.

**Participation**:
A trade's dollar size as a share of the stock's daily volume.

**Capacity curve**:
Net Sharpe ratio as a function of the reference capital, for reporting only.

**Hedge trading cost**:
The cost of changing the net position in each factor, whether the factor is an ETF or an eigenportfolio.

**Borrow fee**:
The daily cost of holding a short position, in a stock or in a factor, paid whether or not anything is traded that day.

**Gross PnL**:
A trial's daily return before any cost.

**Net PnL**:
A trial's daily return after half spread, impact, hedge trading cost and borrow fee.

**Base cost model**:
The cost model fixed before the grid is run. Selection always uses PnL net of it.

**Cost scenario**:
An alternative cost model applied to a trial's positions for reporting only. Never used to select, so never a trial.
_Avoid_: stress test (as a noun for the run itself)

### Multiple testing

**Trial**:
One backtest that is a candidate for selection, recorded once in the trial log. Every trial counts, duplicates
and runs later found to contain a bug included, and so does a failed run. A replay is not a new trial.
_Avoid_: run, test, experiment

**Replay**:
A rerun of a config already in the trial log, on the same data, that gives the same PnL. Logged, but not a new attempt.
_Avoid_: duplicate (a duplicate with a different PnL is a new trial)

**Failed run**:
A trial whose backtest stopped on an error, so it has no PnL. It counts in the number of trials but cannot be judged.

**Placebo run**:
The same pipeline run on returns whose day-to-day dependence was destroyed on purpose (each day's returns flipped in
sign at random). It shows what the strategy earns with no mean reversion to find. Never a candidate, so never a trial.
_Avoid_: placebo trial

**Config**:
The full set of choices that determines a trial's PnL. Two trials can share a config.
_Avoid_: parameters, setup

**Trial cluster**:
A group of trials whose PnL are so correlated that they count as one independent attempt.

**Effective number of trials**:
The number of independent attempts behind the trial log, estimated after the fact from the correlation of
trial PnL. Never larger than the number of trials.
_Avoid_: N (ambiguous: say "number of trials" or "effective number of trials")

**Grid**:
The set of configs fixed and hashed before any of them is run, so the number of trials is known in advance.
_Avoid_: search space, sweep

**Axis**:
One dimension of the grid: a choice with a few distinct levels, each level setting one or more parameters together.

**Replication trial**:
A trial outside the grid that reproduces a configuration of the original paper.

**Ablation trial**:
A trial outside the grid that removes one piece of the model, to see whether the performance depends on it.
