---
status: accepted
---

# Sealed holdout, used once

The last three years, 2023-01-03 to 2025-12-31, are sealed (git tag `holdout-sealed`, 2026-11-28) and used once at
M4, for one config chosen on the development period only (rules in `docs/protocol.md`). DSR and PBO correct for
the trials in the log, but not for the choices made before the log existed: spread estimator, sector rule, cost
model, which axes go in the grid. Those choices were made while looking at development data, and no formula
counts them. Data that no decision has ever touched is the only check on that whole process.

## Considered options

- **Walk-forward validation on 2006-2025, no holdout**: rejected. Every fold is looked at while the method is
  being built, so every fold ends up in-sample; it protects against overfitting the parameters, not the design.
- **Longer or shorter holdout**: three years keeps 17 years for development and still covers different regimes
  from it (rate hikes, the March 2023 bank failures, the concentration of the index in a few large tech names).

## Consequences

- Three years is short for a Sharpe ratio: the standard error of an annualized Sharpe ratio over three years is
  about 1 / sqrt(3) ≈ 0.6. The holdout can expose a strategy that does not work at all; it cannot confirm a
  modest Sharpe ratio. The report reads it that way.
- Once frozen, spread, sector, cost model and grid are not changed on the basis of development results without
  logging the change, and never on the basis of the holdout.
- A second holdout run (e.g. after a bug fix) is reported next to the first, not instead of it.
