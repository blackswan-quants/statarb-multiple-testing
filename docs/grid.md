# Grid of configurations (M2, pre-registered)

**Status: pre-registered** (ADR 0002, tag `m2-grid`). The grid hash below identifies it. Every trial added
later is logged with date and reason and counts in N.

The grid is the product of the axes (3 trials) plus 6 extra trials at the paper's
parameters, so **N = 9**.
Grid hash: `7fd05f4c264589dac21df3bc7273577dbf8cc336ff2cff5dfdc467811e4b3102`

## Axes

| Axis | Levels | Parameters changed |
|---|---|---|
| factors | 3 | factors etf; factors pca_mp; factors two_stage |

- **factors**: `etf` one sector ETF per stock (the paper's baseline); `pca_mp` PCA of the correlation of the
  previous 252 days, factors above the Marchenko-Pastur edge (theory, not tuned);
  `two_stage` sector ETF first, then PCA of the residuals with the factors above the Marchenko-Pastur edge;
  each stock is regressed on its ETF and those factors together (one OLS).
- Every other parameter is the paper's: thresholds `s_bo, s_so, s_bc, s_sc` = 1.25, 1.25, 0.75, 0.50 (open
  long if s < -s_bo, open short if s > s_so, close a short if s < s_bc, close a long if s > -s_sc), window
  60, `b_max` 0.9672 (reversion within half the window), centring of m (paper, eq. 18).

## Extra trials

| Changes from the paper's ETF baseline | Reason |
|---|---|
| factors pca_15 | replication: the paper's PCA with 15 factors |
| factors pca_var55 | replication: the paper's PCA, factors explaining 55% of the variance |
| signal zscore | ablation: z-score of the cumulated residual instead of the OU s-score |
| signal zscore, factors pca_mp | ablation: same, PCA factors |
| signal naked | ablation: 5-day residual return in standard units, no reversion model |
| signal naked, factors pca_mp | ablation: same, PCA factors |

Ablation signals, on the same residuals as the OU: `zscore` is s = (X_last - mean X) / std X over the window,
with no AR(1); `naked` is the sum of the last 5 residuals over (std of the residuals x sqrt 5), a weekly
reversal with no reversion model. If they earn as much as the OU s-score, the edge comes from the factors.
Same thresholds as the OU; no kappa filter and no centring of m, which belong to the OU fit (std with n - 1).

## Not in the grid

- **Fixed in every trial:** leverage `lam` = 0.02 (scale, does not change the gross Sharpe
  ratio), period 2006-01-03 to 2022-12-30, execution at the close (`delay` = 0), and the
  cost model (`spread` 3, `impact` vol, `impact_eta` 0.036, `impact_exp` 0.6, `vol_days` 20, `capital` 100000000, `volume` median, `volume_days` 20, `etf_bps` 1, `borrow_bps` 25). Formulas and sources in `docs/costs.md`. The selection uses the net of this cost model.
- **Reporting only, outside N:** the other cost scenarios (5 bps per trade (paper); 10 bps per trade; 20 bps per trade; half spread, no impact (week 2); earlier base; base, half spread 6 bps; base, impact x 0.5; base, impact x 2; base, linear impact; base, hedge 5 bps; base, borrow 40 bps), the capacity curve (reference capital
  from 10 M$ to 1 B$) and execution at t+1 (`delay` = 1).
- **Left out on purpose:** the window, filter, threshold and centring axes of the earlier 78-trial proposal
  (an extension of the paper, for after this phase: their trials will add to the same count); the filter
  calibrated on noise (`b_noise`), since the paper's filter is kept for pure replication; the paper's 45, 65
  and 75% variance levels (we replicate its final choice, 55%, not its search).

## Trials

| config_hash | factors | signal | window | b_max | s_bo / s_so / s_bc / s_sc | center_m |
|---|---|---|---|---|---|---|
| d84aa6ccf794 | etf | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| ed8bb5201212 | pca_mp | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 6c4ffd841921 | two_stage | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 4ff4a19801f7 | pca_15 | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 6c089e19d81d | pca_var55 | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| e4ec58ad9f41 | etf | zscore | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| db0ebc432a72 | pca_mp | zscore | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| bbfc498b49e2 | etf | naked | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 34f20e34e108 | pca_mp | naked | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
