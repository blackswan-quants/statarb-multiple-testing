---
status: accepted
---

# The grid varies only the factors

The project first checks whether the Sharpe ratio of Avellaneda and Lee survives multiple-testing correction, and
extends the paper only afterwards. So every trial uses the paper's trading rules (thresholds 1.25 / 1.25 / 0.75 /
0.50, window 60, `b_max` 0.9672, `center_m` True) and the grid has one axis, the factors: `etf`, `pca_mp`,
`two_stage`. With the replication trials (`pca_15`, `pca_var55`) and the ablation trials (`zscore`, `naked`, each on
`etf` and `pca_mp`) the number of trials is 9, against 78 in the earlier proposal of `docs/grid.md`.

The factor axis is the one place where the grid goes beyond the paper on purpose: `pca_mp` (Marchenko-Pastur
edge) and `two_stage` (sector ETF, then PCA of the residuals) are not in Avellaneda and Lee, whose PCA versions are
the replication trials. Factor choice is the question the project wants to put through multiple testing.

Person A agreed on 2026-12-19 and accepted it on 2026-12-20 as repo lead, without an explicit agreement of
person B. Pre-registered with the tag `m2-grid`; any later change to the grid is logged and counts in N.

## Considered options

- **The 78-trial grid** (thresholds, window and filter, `center_m` as axes): rejected for now. Those axes are an
  extension of the paper, to be run after this phase; their trials will add to the same count.
- **Replication only** (`etf`, `pca_15`, `pca_var55`): rejected. Factor choice is the question the project cares
  about, and `pca_mp` / `two_stage` cost three trials.

## Consequences

- With 9 trials the deflation is mild and PBO (CSCV) has few configs to rank: its estimate will be coarse.
- The filter calibrated on noise (`b_noise`) is left out: the paper's filter keeps 98.5% of pure-noise windows,
  so in practice almost no window is rejected. Kept on purpose for pure replication, and stated in the report
  as a limit.
- `two_stage` and the ablation signals existed in neither engine: they are written in the C++ engine before the
  grid is frozen, since a pre-registered trial must be runnable. Done in #18 (C++ only, flags `--two-stage` and
  `--signal` of `engine_run`).
- `docs/grid.md` and `statarb/grid.py` must be updated to the new grid and its hash.
