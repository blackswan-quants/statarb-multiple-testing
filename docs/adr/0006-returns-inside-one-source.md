---
status: accepted
---

# Returns computed inside one source, never across sources

Prices come from Tiingo, then WIKI, then sp500-data, one row per day by that priority. A daily return is computed
only when the previous row has the same source and symbol and is at most 31 days old (`returns.total_return`).
Two sources can disagree on the price level of the same day (rounding, dividend and split adjustments,
split-adjusted against as-traded prices), so splicing price levels across sources would book a jump that never
happened, and the s-score would read it as a large signal. The day after a switch has no return instead.

## Consequences

- A source switch leaves one missing return. The OU window needs a return on every day, so the stock gets no
  s-score for the next 60 days, and an open position closes. A few lost trading days are the price of never
  trading on an invented jump.
- A name that leaves the index and comes back years later restarts its history instead of booking years of price
  change on one day.
