# statarb-multiple-testing
Analyzes the genuine out-of-sample edge of PCA-based statistical arbitrage after applying corrections for multiple variants tested, fat tails, and trading costs.

## Data

Point-in-time S&P 500 (2006-2025) plus 12 ETFs, built from free sources and one month of Tiingo Power.

```
uv sync                       # Python 3.12, exact pins in uv.lock
cp .env.example .env          # TIINGO_API_KEY, KAGGLE_API_TOKEN
uv run python -m statarb --download
uv run python -m statarb.tiingo prices
uv run python -m statarb      # rebuild processed tables and engine files, prints the QA summary
```

Outputs go to `data/` (not versioned): `membership`, `prices`, `returns`, `sector`, `spread`, `macro`, `factors`,
plus `data/qa.sqlite`. Hand-checked fixes live in `reference/`, method choices and limits in
`docs/data_choices.md`, end-to-end checks in `notebooks/01_data_qa.ipynb`. The C++ engine reads `data/engine/`,
the development sample only (`docs/engine_data.md`); the 2023-2025 holdout is sealed (`docs/protocol.md`).

## Engine

```
cmake -S . -B build && cmake --build build --config Release
```

`statarb.grid.run_grid` runs each config through `engine_run` (one flag per config key, see `engine/src/engine_run.cpp`) and logs
the trial (`docs/trials.md`). `python -m statarb.grid --run --workers N` runs the grid in N processes (default: CPU count);
an engine error does not stop it: the run is logged as failed and the failures are listed at the end. The binary is `build/Release/engine_run.exe` or `build/engine_run`, or the path in
`STATARB_ENGINE_RUN`; without it the parity tests are skipped.

## Statistics

`statarb/dsr.py`: Probabilistic and Deflated Sharpe Ratio, checked on the paper's example (`tests/test_dsr.py`),
on the Gumbel approximation (`notebooks/02_gumbel_check.ipynb`) and on noise trials (`notebooks/03_dsr_noise.ipynb`).
