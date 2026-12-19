---
status: accepted
---

# Statistical sector instead of an industry classification

A stock's sector on day t is the sector ETF with the highest R² on its previous 252 daily returns (window ending
t-1; an ETF is eligible only after a full window). Historical GICS, the classification the SPDR sector ETFs follow,
needs paid data. SIC codes are available only as they are today, so using them in 2008 would be look-ahead, and
mapping them to SPDR sectors by hand is subjective. The R² rule measures directly what the hedge needs: the ETF
that best explains the stock's returns.

## Consequences

- The label is noisy: about 2.9 switches per stock-year, and some odd ones (AAPL -> XLY in 2025). A switch while a
  position is open moves its hedge to the new ETF, which is an ETF trade (free in the base cost model, `etf_bps` 0).
- No hysteresis on switches: it would be one more parameter chosen by the team. Revisit only with a reason other
  than backtest results.
- The OU regression of day t uses the sector of day t over the whole window, so a window never mixes two ETFs.
- Stated in the report as a limit: statistical rule, not historical GICS.
