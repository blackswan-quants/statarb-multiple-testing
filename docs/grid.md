# Grid of configurations (DRAFT)

**Status: draft for discussion, not pre-registered.** When agreed, commit it and tag the commit: the grid hash
below identifies it. Every trial added later is logged with date and reason and counts in N.

Every combination of the axes is one trial of the ETF baseline, so **N = 12**.
Grid hash: `51fdd138bb4b71f1fb9426040caaa6d933e0a8d62d0204c41ef7fdd98134abf8`

## Axes

| Axis | Levels (parameters changed) |
|---|---|
| window | window 60, b_max 0.9672; window 100, b_max 0.9802 |
| thresholds | s_bo 1.25, s_so 1.25, s_bc 0.75, s_sc 0.5; s_bo 1.0, s_so 1.0, s_bc 0.5, s_sc 0.25; s_bo 1.5, s_so 1.5, s_bc 1.0, s_sc 0.75 |
| center_m | center_m True; center_m False |

Thresholds are `s_bo, s_so, s_bc, s_sc`: open long if s < -s_bo, open short if s > s_so, close a short if
s < s_bc, close a long if s > -s_sc (paper: 1.25, 1.25, 0.75, 0.50). The filter on b follows the window
(`b_max_for`): reversion within half of it.

## Not in the grid

- **Fixed in every trial:** ETF factors, leverage `lam` = 0.02 (scale, does not change the Sharpe ratio),
  period 2006-01-03 to 2022-12-30, half the estimated spread as cost.
- **Reporting only, outside N:** other cost scenarios (5, 10, 20 bps, impact), execution at t+1 (`delay` = 1).
- **Left out on purpose:** the filter on kappa as its own axis. It rejects almost no window (99.0% of the 2.0
  million estimated stock-days of the development sample pass, 98.5% of windows of pure noise), so its levels
  would be near-duplicate trials.

## Trials

| config_hash | window | s_bo / s_so / s_bc / s_sc | center_m |
|---|---|---|---|
| 12e249dc7164 | 60 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| afd4da49f7d5 | 60 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| e8625f64f659 | 60 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 191ff50deaf4 | 60 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 18d6a46be611 | 60 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| d7ef03291914 | 60 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 8c7fb26592f4 | 100 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 69824567747d | 100 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 48b96b0ff725 | 100 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 00706b081f0f | 100 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 7480e320b77a | 100 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| ea5a0f6fab89 | 100 | 1.5 / 1.5 / 1.0 / 0.75 | False |
