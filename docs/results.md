# M2 results: the pre-registered grid

Grid tagged `m2-grid` (ADR 0002, `docs/grid.md`), run once on commit `b0224cb`, clean tree, data frozen at
`data_hash` `213beda0…` (`docs/pipeline.md`). In-sample only: the holdout stays sealed until M4.
Rerun the judgement with `uv run python -m statarb.judge`.

## Trials

Annualized Sharpe, 4279 days, base cost model (ADR 0001, `docs/costs.md`).

| factors   | signal | Sharpe gross | Sharpe net | max DD net |
|-----------|--------|-------------:|-----------:|-----------:|
| etf       | ou     |         0.71 |      -0.68 |      -0.91 |
| pca_mp    | ou     |         0.62 |      -1.42 |      -0.95 |
| two_stage | ou     |         0.85 |      -2.67 |      -0.99 |
| pca_15    | ou     |         0.75 |      -2.29 |      -0.98 |
| pca_var55 | ou     |         0.53 |      -1.11 |      -0.98 |
| etf       | zscore |         0.66 |  **-0.54** |      -0.91 |
| pca_mp    | zscore |         0.65 |      -1.28 |      -0.95 |
| etf       | naked  |         0.88 |      -1.18 |      -0.99 |
| pca_mp    | naked  |         0.94 |      -2.94 |      -1.00 |

## Judgement

| measure                     | value              |
|-----------------------------|--------------------|
| N raw (whole log)           | 10                 |
| N in the matrix (this hash) | 9                  |
| ONC clusters                | 3                  |
| best trial                  | etf + zscore, -0.54 net |
| DSR raw                     | 1.2e-13            |
| DSR clustered               | 5.7e-10            |
| PBO (S = 16)                | 0.001              |

## Reading

- Every config earns a positive gross Sharpe (0.5 to 0.9) and loses it to costs: no net edge at base costs.
  The eigenportfolio configs lose most, because they trade the most and pay the hedge (`docs/costs.md`).
- DSR is near 0: the best trial is not significantly above the null of zero Sharpe, raw or clustered.
- PBO near 0 does not mean an edge. It only says the in-sample winner keeps a high rank out of sample across
  the CSCV splits. It is coarse with 9 configs.
- The old dirty ETF trial of 2026-12-06 counts in the raw N and stays out of the matrix (other data hash).
