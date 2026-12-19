# Grid of configurations (proposal for M2)

**Status: proposal, not pre-registered.** When persons A and B agree, commit it and tag the commit: the grid
hash below identifies it. Every trial added later is logged with date and reason and counts in N.

The grid is the product of the axes (72 trials) plus 6 extra trials at the paper's
parameters, so **N = 78**.
Grid hash: `23e8c926398e6ad3df2274d0ff0c9d1f157b83a42413aa0dbd5eb4db0ed79086`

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
  cost model (`spread` abdi_ranaldo, `impact` spread, `impact_eta` 1, `impact_exp` 1, `capital` 100000000, `volume` median, `volume_days` 20, `etf_bps` 0, `borrow_bps` 0). Formulas and sources in `docs/costs.md`. The selection uses the net of this cost model.
- **Reporting only, outside N:** the other cost scenarios (5 bps per trade (paper); 10 bps per trade; 20 bps per trade; half spread, no impact (week 2); base, impact x 0.5; base, impact x 2; base, concave impact; impact on volatility (0.1 sigma at 1%)), the capacity curve (reference capital
  from 10 M$ to 1 B$) and execution at t+1 (`delay` = 1).
- **Left out on purpose:** windows between 60 and 100 and other thresholds (near-duplicate trials that inflate
  N); the paper's 45, 65 and 75% variance levels (we replicate its final choice, 55%, not its search).

## Trials

| config_hash | factors | signal | window | b_max | s_bo / s_so / s_bc / s_sc | center_m |
|---|---|---|---|---|---|---|
| bd9ee994aaa4 | etf | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 911c661c3f8d | etf | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 069d5611c420 | etf | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 1766fd3a57d3 | etf | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 52d68f294f53 | etf | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| ef54392eee00 | etf | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 22c393dd8fd7 | etf | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| ecf642ba0c27 | etf | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| d95ecf889786 | etf | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| e7b8c13ad542 | etf | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 228d161bb42c | etf | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 203be3172a8d | etf | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 07c9e46a5fbf | etf | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| aedc7d63b81c | etf | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 35d693f59fd0 | etf | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 17286703cfae | etf | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 6c9e003c8008 | etf | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 4cbd8f80b28e | etf | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 345acaad09a2 | etf | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| f1f5d39159a9 | etf | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| c0e6fa2ea7c0 | etf | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| fe4243de096d | etf | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| ed85bbe9bfb1 | etf | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 34373a972979 | etf | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| c5234ec85f36 | pca_mp | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 0efa3380aa9d | pca_mp | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| c6725ace565e | pca_mp | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 580c26f93160 | pca_mp | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 7374a6816107 | pca_mp | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 24d06b985fa8 | pca_mp | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 54f250bada97 | pca_mp | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 2aadb4fc73e9 | pca_mp | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| b332ef215a22 | pca_mp | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 09cd4c758d2f | pca_mp | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 1a5e75728442 | pca_mp | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 565ae434fb8a | pca_mp | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 3054845b3087 | pca_mp | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 507de278fa9b | pca_mp | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 1af86446824e | pca_mp | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| b811b3092c67 | pca_mp | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 63da4c2d831c | pca_mp | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| a59b8c847b1f | pca_mp | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| e7e22a449e8b | pca_mp | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| cdfb6ba14527 | pca_mp | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 7945da21fe13 | pca_mp | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| f5674b1f0500 | pca_mp | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 9c5d3318a232 | pca_mp | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 2f119cbcd85b | pca_mp | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 63071f3aa461 | two_stage | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 6e9299605ec4 | two_stage | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 0ef8817870ca | two_stage | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| c963f1488a4c | two_stage | ou | 60 | 0.9672 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 208b074d1de7 | two_stage | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 6591130fe640 | two_stage | ou | 60 | 0.9672 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 79618c78bf99 | two_stage | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 630738f2d5b5 | two_stage | ou | 60 | 0.718 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| b136345a47c8 | two_stage | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| c163cafcbbd3 | two_stage | ou | 60 | 0.718 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 30ed4e625d49 | two_stage | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| a6ff7fcc9b14 | two_stage | ou | 60 | 0.718 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| e9dc9e432fad | two_stage | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 4b27c9d9f78d | two_stage | ou | 100 | 0.9802 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 018661ddcb01 | two_stage | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| efb4b9dbec35 | two_stage | ou | 100 | 0.9802 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 3e80e43cf586 | two_stage | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 34650765c785 | two_stage | ou | 100 | 0.9802 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| e212f7cc6c58 | two_stage | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 00b5ac5dc809 | two_stage | ou | 100 | 0.826 | 1.25 / 1.25 / 0.75 / 0.5 | False |
| 3737f864e735 | two_stage | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | True |
| 5c9b1f735055 | two_stage | ou | 100 | 0.826 | 1.0 / 1.0 / 0.5 / 0.25 | False |
| 33d227c33ce2 | two_stage | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | True |
| 05b6e4df2b7e | two_stage | ou | 100 | 0.826 | 1.5 / 1.5 / 1.0 / 0.75 | False |
| 781108ae867a | pca_15 | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 1cbdc02094eb | pca_var55 | ou | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| b8a8a4806a1d | etf | zscore | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 80d7a39f6f8c | pca_mp | zscore | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| 56eec723169a | etf | naked | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
| ca0af4245e38 | pca_mp | naked | 60 | 0.9672 | 1.25 / 1.25 / 0.75 / 0.5 | True |
