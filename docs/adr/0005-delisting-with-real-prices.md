---
status: accepted
---

# Delisting returns from real prices, not a fixed correction

A stock halted while in the index (SVB, Signature in March 2023) books the return to its first real OTC trade, listed
by hand in `reference/delistings.csv`. A cash acquisition ends at a last close already near the offer price and
needs nothing. A stock that keeps trading through its collapse has the loss in its own price series. The fixed
correction of the literature (-30% NYSE, -55% Nasdaq) is an average over CRSP delistings, mostly small stocks
delisted for performance: it would book -30% for SVB instead of -99.6%, and a loss on acquisitions that did not
happen. For S&P 500 names the cases are few and known, so real prices are both available and more accurate.

## Consequences

- The list holds only SVB and Signature, both in the holdout. The 2008 failures (Lehman, Washington Mutual,
  Wachovia) rely on their price series covering the collapse: to verify, since `portfolio.py` counts a missing
  return on a held position as 0, i.e. a close at the last price.
