"""Grid of configurations: every combination of the axes is a trial, counted in N (``docs/grid.md``).

Pre-registered for milestone M2 (ADR 0002): 9 trials, one axis (the factors) plus the extra trials.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import logging
import multiprocessing
import os
import subprocess
import tempfile
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from statarb.config import DATA, HOLDOUT_START, ROOT, setup_logging
from statarb.costs import BASE, SCENARIOS
from statarb.errors import EngineError
from statarb.portfolio import Backtest, run
from statarb.signals import EngineData, load_engine_inputs, ou_fit
from statarb.trials import DAILY_COLUMNS, TRIALS, config_hash, data_hash, log_trial

log = logging.getLogger(__name__)

Config = dict[str, Any]
Daily = pd.DataFrame  # daily columns of the trial log, trials.DAILY_COLUMNS
Engine = Callable[[Config], Daily]  # runs one config on the inputs it was built for

# Everything that can change the PnL (docs/trials.md): a missing parameter makes two runs look identical.
DEFAULTS: Config = {
    "factors": "etf",  # etf, pca_mp, two_stage, pca_15, pca_var55 (docs/grid.md)
    "pca_window": 252,  # days of the PCA correlation, as the paper and the engine (unused by etf)
    "signal": "ou",  # s-score of the OU fit; zscore and naked are the ablation
    "window": 60,
    "b_max": 0.9672,
    "center_m": True,
    "s_bo": 1.25,
    "s_so": 1.25,
    "s_bc": 0.75,
    "s_sc": 0.50,
    "lam": 0.02,  # dollars per position over reference capital: scale, not an axis
    "delay": 0,  # 1 = execution at t+1, a robustness check
    "cost": BASE,  # fixed for every trial; the other cost scenarios are reporting only
    "start": "2006-01-03",
    "end": "2022-12-30",
}


def make_config(**changes: Any) -> Config:
    """Complete config of a run: the defaults (the paper's ETF baseline) with ``changes`` applied."""
    assert changes.keys() <= DEFAULTS.keys(), f"unknown parameters: {changes.keys() - DEFAULTS.keys()}"
    return {**DEFAULTS, **changes}


def b_max_for(window: int) -> float:
    """Filter on b for a window: kappa > 504 / window, reversion within half the window (60 gives 0.9672)."""
    return round(float(np.exp(-2 / window)), 4)


def b_noise(window: int, q: float = 0.05, n: int = 100_000, seed: int = 0) -> float:
    """Filter on b that lets through a share ``q`` of pure-noise windows (rounded to 3 decimals).

    Notes
    -----
    Stock and ETF returns are independent normals; the stock is regressed on the ETF with an intercept and
    the cumulated residuals go through `ou_fit`, as in ``rolling_signals``. The paper's filter lets through
    98.5% of these windows; this one 5%, so it is a real filter, but on 60 days it also rejects most slow
    true OU processes (week 2 report, section 7).
    """
    rng = np.random.default_rng(seed)
    y, x = rng.normal(size=(window, n)), rng.normal(size=(window, n))
    xc = x - x.mean(axis=0)
    beta = (xc * (y - y.mean(axis=0))).sum(axis=0) / (xc * xc).sum(axis=0)
    fit = ou_fit(np.cumsum(y - y.mean(axis=0) - beta * xc, axis=0))
    return round(float(np.quantile(fit.b, q)), 3)


B_NOISE = {60: 0.718, 100: 0.826}  # b_noise(60), b_noise(100): kappa > 84 and > 48

# Each level is a set of parameter changes. ADR 0002: the grid varies only the factors, every other parameter
# stays at the paper's value; the window, filter, threshold and centring axes are an extension for later.
AXES: dict[str, list[Config]] = {
    "factors": [{"factors": f} for f in ("etf", "pca_mp", "two_stage")],
}

# Trials outside the product of the axes, at the paper's parameters, each with its reason.
EXTRA: list[tuple[Config, str]] = [
    ({"factors": "pca_15"}, "replication: the paper's PCA with 15 factors"),
    ({"factors": "pca_var55"}, "replication: the paper's PCA, factors explaining 55% of the variance"),
    ({"signal": "zscore"}, "ablation: z-score of the cumulated residual instead of the OU s-score"),
    ({"signal": "zscore", "factors": "pca_mp"}, "ablation: same, PCA factors"),
    ({"signal": "naked"}, "ablation: 5-day residual return in standard units, no reversion model"),
    ({"signal": "naked", "factors": "pca_mp"}, "ablation: same, PCA factors"),
]


def expand(axes: dict[str, list[Config]] = AXES) -> list[Config]:
    """All combinations of the axis levels, as complete configs."""
    return [
        make_config(**{k: v for level in levels for k, v in level.items()})
        for levels in itertools.product(*axes.values())
    ]


def planned() -> list[Config]:
    """Every trial of the grid: the product of the axes, then the extra trials."""
    return expand() + [make_config(**changes) for changes, _ in EXTRA]


def grid_hash(configs: list[Config]) -> str:
    """SHA-256 of the sorted config hashes: identifies the grid whatever the order of its trials."""
    return hashlib.sha256("\n".join(sorted(config_hash(c) for c in configs)).encode()).hexdigest()


def run_config(data: EngineData, config: Config) -> Backtest:
    """Run one ETF config of the grid on the engine inputs (development dates only).

    PCA, two-stage and the ablation signals run in the C++ engine; the Python reference covers the ETF
    version with the OU s-score.
    """
    assert config["factors"] == "etf" and config["signal"] == "ou", "only the ETF baseline runs in Python"
    assert config["end"] < HOLDOUT_START, "the holdout is sealed (docs/protocol.md)"
    assert data.returns.index.min() >= pd.Timestamp(config["start"]), "data before the config period"
    assert data.returns.index.max() <= pd.Timestamp(config["end"]), "data after the config period"
    return run(
        data,
        window=config["window"],
        b_max=config["b_max"],
        center_m=config["center_m"],
        thresholds=(config["s_bo"], config["s_so"], config["s_bc"], config["s_sc"]),
        lam=config["lam"],
        delay=config["delay"],
        cost=config["cost"],
    )


def python_engine(folder: Path) -> Engine:
    """Build the Python reference on the inputs in ``folder``: ETF + OU only, kept for the parity test."""
    data = load_engine_inputs(folder)

    def run_one(config: Config) -> Daily:
        return run_config(data, config).daily()

    return run_one


# Flags of engine_run for each factor model of the grid (docs/grid.md).
FACTOR_FLAGS: dict[str, list[str]] = {
    "etf": [],
    "pca_mp": ["--pca", "mp"],
    "pca_15": ["--pca", "fixed", "15"],
    "pca_var55": ["--pca", "variance", "0.55"],
    "two_stage": ["--two-stage", "mp"],
}


def engine_binary() -> Path | None:
    """``engine_run``: ``$STATARB_ENGINE_RUN``, else the CMake build in ``build/``; None if not built."""
    if "STATARB_ENGINE_RUN" in os.environ:
        return Path(os.environ["STATARB_ENGINE_RUN"])
    return next(
        (
            p
            for p in (ROOT / "build" / "Release" / "engine_run.exe", ROOT / "build" / "engine_run")
            if p.exists()
        ),
        None,
    )


def engine_flags(config: Config) -> list[str]:
    """Command-line flags of ``engine_run`` for a config: one per key, named after it (factors by model)."""
    cost = config["cost"]
    flags = [
        *FACTOR_FLAGS[config["factors"]],
        *("--corr-window", str(config["pca_window"])),
        *("--signal", config["signal"]),
        *("--window", str(config["window"])),
        *("--b-max", str(config["b_max"])),
        *([] if config["center_m"] else ["--no-center"]),
        *(
            arg
            for key in ("s_bo", "s_so", "s_bc", "s_sc", "lam")
            for arg in (f"--{key.replace('_', '-')}", str(config[key]))
        ),
        *("--delay", str(config["delay"])),
    ]
    for key, value in cost.items():
        flags += [f"--{key.replace('_', '-')}", str(value)]
    return flags


def cpp_engine(folder: Path = DATA / "engine", binary: Path | None = None) -> Engine:
    """Build the C++ engine on the inputs in ``folder``: runs ``engine_run --out``, reads its daily columns.

    Raises
    ------
    EngineError
        If ``engine_run`` is not built or fails, or if the parameters it echoes (the ``effective`` line,
        period included) differ from the config: a key lost in translation would log a config that does not
        match its PnL.
    """
    exe = binary or engine_binary()
    if exe is None:
        raise EngineError("engine_run not built: set STATARB_ENGINE_RUN or build it into build/")

    def run_one(config: Config) -> Daily:
        assert config["end"] < HOLDOUT_START, "the holdout is sealed (docs/protocol.md)"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "pnl.csv"
            cmd = [str(exe), str(folder), *engine_flags(config), "--out", str(out)]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0:
                raise EngineError(f"engine_run failed: {proc.stderr.strip()}")
            echo = next((line for line in proc.stdout.splitlines() if line.startswith("effective ")), None)
            if echo is None:
                raise EngineError("engine_run did not echo the parameters it used")
            effective = json.loads(echo.removeprefix("effective "))
            if effective != config:
                diff = {
                    k: (config.get(k), effective.get(k))
                    for k in config.keys() | effective.keys()
                    if config.get(k) != effective.get(k)
                }
                raise EngineError(f"engine_run ran another config (asked, used): {diff}")
            daily = pd.read_csv(out, index_col="date", parse_dates=True)
        if tuple(daily.columns) != DAILY_COLUMNS:
            raise EngineError(f"engine_run wrote columns {tuple(daily.columns)}, expected {DAILY_COLUMNS}")
        return daily

    return run_one


_engine: Engine | None = None  # the engine of a worker process, built once by _start_worker


def _start_worker(engine: Callable[[Path], Engine], folder: Path) -> None:
    """Build the engine of one worker process on the inputs in ``folder``."""
    global _engine
    _engine = engine(folder)


def _run_in_worker(config: Config) -> Daily | str:
    """Run one config in a worker: its daily columns, or the message of the engine error."""
    assert _engine is not None, "worker started without an engine"
    try:
        return _engine(config)
    except EngineError as e:
        return str(e)


def run_grid(
    configs: list[Config],
    folder: Path = DATA / "engine",
    engine: Callable[[Path], Engine] = cpp_engine,
    root: Path = TRIALS,
    workers: int | None = None,
) -> list[str]:
    """Run every config on the inputs in ``folder``, in parallel, and log each run; returns the trial ids.

    Parameters
    ----------
    configs : list[Config]
        Configs to run, one per process task.
    folder : Path
        Engine inputs; their ``data_hash`` goes into every record.
    engine : Callable[[Path], Engine]
        Builds the engine on ``folder``, once per worker process; the C++ one by default.
    root : Path
        Folder of the log, ``trials/`` by default.
    workers : int or None
        Number of worker processes; None for the CPU count.

    Returns
    -------
    list[str]
        One ``trial_id`` per config, in the order of ``configs``, failed runs included.

    Notes
    -----
    The grid's way into the trial log (ADR 0007): each run counts in N. An engine error does not stop the
    grid: the run is logged with ``status: failed`` and its error message, and the failures are reported once
    every config has run. The records are written by this process as the results arrive, in config order, so
    each finished run is logged even if a later one breaks the pool.
    """
    dhash = data_hash(folder)
    ids, failed = [], []
    # spawn, not fork: forking a process that already runs threads (pandas, pyarrow) can deadlock the child,
    # and spawn is what macOS and Windows use anyway
    spawn = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(workers, spawn, initializer=_start_worker, initargs=(engine, folder)) as pool:
        for i, (config, result) in enumerate(zip(configs, pool.map(_run_in_worker, configs), strict=True), 1):
            if isinstance(result, str):
                ids.append(log_trial(config, None, dhash, root, status="failed", error=result))
                failed.append((ids[-1], result))
            else:
                ids.append(log_trial(config, result, dhash, root))
            log.info("trial %d/%d logged: %s", i, len(configs), ids[-1])
    if failed:
        log.warning(
            "%d of %d runs failed:\n%s", len(failed), len(configs), "\n".join(f"{t}: {e}" for t, e in failed)
        )
    return ids


def grid_markdown(configs: list[Config]) -> str:
    """Render the grid as ``docs/grid.md``: axes, extra trials, fixed choices, hash, one row per trial."""
    axes = "\n".join(
        f"| {name} | {len(levels)} | "
        + "; ".join(", ".join(f"{k} {v}" for k, v in level.items()) for level in levels)
        + " |"
        for name, levels in AXES.items()
    )
    extra = "\n".join(
        f"| {', '.join(f'{k} {v}' for k, v in changes.items())} | {reason} |" for changes, reason in EXTRA
    )
    cost = ", ".join(f"`{k}` {v}" for k, v in BASE.items())
    scenarios = "; ".join(name for name in SCENARIOS if name != "base")
    rows = "\n".join(
        f"| {config_hash(c)[:12]} | {c['factors']} | {c['signal']} | {c['window']} | {c['b_max']} "
        f"| {c['s_bo']} / {c['s_so']} / {c['s_bc']} / {c['s_sc']} | {c['center_m']} |"
        for c in configs
    )
    n_axes = len(expand())
    return f"""# Grid of configurations (M2, pre-registered)

**Status: pre-registered** (ADR 0002, tag `m2-grid`). The grid hash below identifies it. Every trial added
later is logged with date and reason and counts in N.

The grid is the product of the axes ({n_axes} trials) plus {len(EXTRA)} extra trials at the paper's
parameters, so **N = {len(configs)}**.
Grid hash: `{grid_hash(configs)}`

## Axes

| Axis | Levels | Parameters changed |
|---|---|---|
{axes}

- **factors**: `etf` one sector ETF per stock (the paper's baseline); `pca_mp` PCA of the correlation of the
  previous {DEFAULTS["pca_window"]} days, factors above the Marchenko-Pastur edge (theory, not tuned);
  `two_stage` sector ETF first, then PCA of the residuals with the factors above the Marchenko-Pastur edge;
  each stock is regressed on its ETF and those factors together (one OLS).
- Every other parameter is the paper's: thresholds `s_bo, s_so, s_bc, s_sc` = 1.25, 1.25, 0.75, 0.50 (open
  long if s < -s_bo, open short if s > s_so, close a short if s < s_bc, close a long if s > -s_sc), window
  60, `b_max` 0.9672 (reversion within half the window), centring of m (paper, eq. 18).

## Extra trials

| Changes from the paper's ETF baseline | Reason |
|---|---|
{extra}

Ablation signals, on the same residuals as the OU: `zscore` is s = (X_last - mean X) / std X over the window,
with no AR(1); `naked` is the sum of the last 5 residuals over (std of the residuals x sqrt 5), a weekly
reversal with no reversion model. If they earn as much as the OU s-score, the edge comes from the factors.
Same thresholds as the OU; no kappa filter and no centring of m, which belong to the OU fit (std with n - 1).

## Not in the grid

- **Fixed in every trial:** leverage `lam` = {DEFAULTS["lam"]} (scale, does not change the gross Sharpe
  ratio), period {DEFAULTS["start"]} to {DEFAULTS["end"]}, execution at the close (`delay` = 0), and the
  cost model ({cost}). Formulas and sources in `docs/costs.md`. The selection uses the net of this cost model.
- **Reporting only, outside N:** the other cost scenarios ({scenarios}), the capacity curve (reference capital
  from 10 M$ to 1 B$) and execution at t+1 (`delay` = 1).
- **Left out on purpose:** the window, filter, threshold and centring axes of the earlier 78-trial proposal
  (an extension of the paper, for after this phase: their trials will add to the same count); the filter
  calibrated on noise (`b_noise`), since the paper's filter is kept for pure replication; the paper's 45, 65
  and 75% variance levels (we replicate its final choice, 55%, not its search).

## Trials

| config_hash | factors | signal | window | b_max | s_bo / s_so / s_bc / s_sc | center_m |
|---|---|---|---|---|---|---|
{rows}
"""


def main() -> None:
    """Write the grid to ``docs/grid.md``; with ``--run``, run every trial in the C++ engine and log it."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--run", action="store_true", help="run the grid and log every trial")
    parser.add_argument("--workers", type=int, default=None, help="worker processes (default: CPU count)")
    args = parser.parse_args()
    setup_logging()
    configs = planned()
    (ROOT / "docs" / "grid.md").write_text(grid_markdown(configs), encoding="utf-8")
    log.info("docs/grid.md written: N = %d, grid hash %s", len(configs), grid_hash(configs)[:12])
    if args.run:
        run_grid(configs, workers=args.workers)


if __name__ == "__main__":
    main()
