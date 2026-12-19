# Grid of configurations (proposal for M2)

**Status: proposal, not pre-registered.** When persons A and B agree, commit it and tag the commit: the grid
hash below identifies it. Every trial added later is logged with date and reason and counts in N.

The grid is the product of the axes (72 trials) plus 6 extra trials at the paper's
parameters, so **N = 78**.
Grid hash: `e082cc3306c66a392cd058f18e3f1bf74e37ba7ddb5f00f02556034686bfb9fb`

## Axes

| Axis | Levels | Parameters changed |
|---|---|---|
| factors | 3 | factors etf; factors pca_mp; factors two_stage |
| window_filter | 4 | window 60, b_max 0.9672; window 60, b_max 0.718; window 100, b_max 0.9802; window 100, b_max 0.826 |
| thresholds | 3 | s_bo 1.25, s_so 1.25, s_bc 0.75, s_sc 0.5; s_bo 1.0, s_so 1.0, s_bc 0.5, s_sc 0.25; s_bo 1.5, s_so 1.5, s_bc 1.0, s_sc 0.75 |
| center_m | 2 | center_m True; center_m False |

- **factors**: `etf` one sector ETF per stock (the paper's baseline); `pca_mp` PCA of the correlation of the
  previous 252 days, factors above the Marchenko-Pastur edge (theory, not tuned);
  `two_stage` sector ETF first, then PCA of the residuals with the factors above the Marchenko-Pastur edge;
  each stock is regressed on its ETF and those factors together (one OLS).
- **window_filter**: estimation window and filter on b. For each window two filters: the paper's rule,
  reversion within half the window (`b_max_for`: kappa > 8.4 at 60 days, lets through 98.5% of pure-noise
  windows, so it does almost nothing), and the filter calibrated on noise (`b_noise`: lets through 5% of
  pure-noise windows, kappa > 84 at 60 days and > 48 at 100).
- **thresholds** are `s_bo, s_so, s_bc, s_sc`: open long if s < -s_bo, open short if s > s_so, close a short
  if s < s_bc, close a long if s > -s_sc (paper: 1.25, 1.25, 0.75, 0.50).
- **center_m**: subtract the cross-sectional mean of m before the s-score (paper, eq. 18).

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
- **Left out on purpose:** windows between 60 and 100 and other thresholds (near-duplicate trials that inflate
  N); the paper's 45, 65 and 75% variance levels (we replicate its final choice, 55%, not its search).

## Trials

| config_hash | factors | signal | window | b_max | s_bo / s_so / s_bc / s_sc | center_m |
|---|---|---|---|---|---|---|
| d84aa6ccf794 | etf | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 837a2dc3f14f | etf | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 512a584e230b | etf | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| a20056d4305a | etf | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| e54406c2ee4f | etf | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 63720692dd6c | etf | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 807e38c1d1da | etf | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| be24da97c0d8 | etf | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| f4860c638620 | etf | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 4c2c0ff3048d | etf | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| dd4b583533cc | etf | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| c09b9b03f7d4 | etf | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 9c7ddb2529b4 | etf | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| fb396785b00f | etf | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| d7215aee14df | etf | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 2282d16137a7 | etf | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 2d591510eddf | etf | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 155eadd004f7 | etf | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| de3668c40691 | etf | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 90e6a7c0ba75 | etf | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| fedadbbd4162 | etf | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 0d7a6bf4ae09 | etf | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 72b29fecf7d0 | etf | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| b6ca1c6a0f95 | etf | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| ed8bb5201212 | pca_mp | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 7ba44b03567e | pca_mp | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| a74471553a14 | pca_mp | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| fc80c88f735b | pca_mp | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 058e017bdc24 | pca_mp | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 884f218a2479 | pca_mp | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 67d21b480fe8 | pca_mp | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| d9fabf5dd4c9 | pca_mp | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| cf7dd1e5fd9c | pca_mp | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 8ab36e7bc39f | pca_mp | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 49f2e7240a34 | pca_mp | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| d1a88e390a5f | pca_mp | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 4beef3d24c26 | pca_mp | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 23bfd60b8726 | pca_mp | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 71a8e1497e25 | pca_mp | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 58876422e0fb | pca_mp | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 793e8d2dad7f | pca_mp | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 87675b122120 | pca_mp | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| ccda5423ddb2 | pca_mp | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| c21c84d769a2 | pca_mp | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| b7a75c1d8d8b | pca_mp | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 56d735fae611 | pca_mp | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| c6b5373c8189 | pca_mp | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 1f9320d40d0d | pca_mp | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 6c4ffd841921 | two_stage | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 65f54504f4c0 | two_stage | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 47ad80f297b1 | two_stage | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| f3b1ea275ee4 | two_stage | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 03d98881e672 | two_stage | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| a5ca24a0415a | two_stage | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 46177f81747f | two_stage | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| f6db5e642612 | two_stage | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 6276ae9d0c21 | two_stage | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 0e13db306dd9 | two_stage | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| dc5b3f1f7450 | two_stage | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 6170d42f6c4e | two_stage | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| d37b622b7669 | two_stage | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 18c1f3d178ee | two_stage | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| b302e54c0da8 | two_stage | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 27a83333a6fe | two_stage | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 6a873478dc21 | two_stage | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 4b0e1c48d38f | two_stage | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 07bc90219813 | two_stage | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 11e601179404 | two_stage | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| e9e9eb065381 | two_stage | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 4fa9f26e35c0 | two_stage | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 7583e9640ffe | two_stage | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| c499dd656d16 | two_stage | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 4ff4a19801f7 | pca_15 | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 6c089e19d81d | pca_var55 | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| e4ec58ad9f41 | etf | zscore | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| db0ebc432a72 | pca_mp | zscore | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| bbfc498b49e2 | etf | naked | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 34f20e34e108 | pca_mp | naked | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
