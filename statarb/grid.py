"""Grid of configurations: every combination of the axes is a trial, counted in N (``docs/grid.md``).

DRAFT: the axes and levels below are a proposal to discuss, not yet pre-registered.
"""

from __future__ import annotations

import hashlib
import itertools
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from statarb.config import HOLDOUT_START, ROOT, setup_logging
from statarb.portfolio import Backtest, run
from statarb.signals import EngineData
from statarb.trials import TRIALS, config_hash, log_trial

log = logging.getLogger(__name__)

Config = dict[str, Any]

# Everything that can change the PnL (docs/trials.md): a missing parameter makes two runs look identical.
DEFAULTS: Config = {
    "factors": "etf",  # one sector ETF per stock; PCA and two-stage come in week 3
    "window": 60,
    "b_max": 0.9672,
    "center_m": True,
    "s_bo": 1.25,
    "s_so": 1.25,
    "s_bc": 0.75,
    "s_sc": 0.50,
    "lam": 0.02,  # dollars per position over reference capital: scale, not an axis
    "delay": 0,  # 1 = execution at t+1, a robustness check
    "cost": "half_spread_abdi_ranaldo",  # base scenario; other scenarios are reporting only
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


# Each level is a set of parameter changes, so that parameters that go together (window and its filter)
# move together. DRAFT levels, to be agreed with the team.
AXES: dict[str, list[Config]] = {
    "window": [{"window": w, "b_max": b_max_for(w)} for w in (60, 100)],
    "thresholds": [
        {"s_bo": o, "s_so": o, "s_bc": bc, "s_sc": sc}
        for o, bc, sc in ((1.25, 0.75, 0.50), (1.00, 0.50, 0.25), (1.50, 1.00, 0.75))
    ],
    "center_m": [{"center_m": True}, {"center_m": False}],
}


def expand(axes: dict[str, list[Config]] = AXES) -> list[Config]:
    """All combinations of the axis levels, as complete configs."""
    return [
        make_config(**{k: v for level in levels for k, v in level.items()})
        for levels in itertools.product(*axes.values())
    ]


def grid_hash(configs: list[Config]) -> str:
    """SHA-256 of the sorted config hashes: identifies the grid whatever the order of its trials."""
    return hashlib.sha256("\n".join(sorted(config_hash(c) for c in configs)).encode()).hexdigest()


def run_config(data: EngineData, config: Config) -> Backtest:
    """Run one config of the grid on the engine inputs (development dates only)."""
    assert config["factors"] == "etf" and config["cost"] == DEFAULTS["cost"], "only the ETF baseline exists"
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
    )


def run_grid(data: EngineData, configs: list[Config], root: Path = TRIALS) -> list[str]:
    """Run every config and log it as a trial; returns the trial ids. Each run counts in N."""
    ids = []
    for i, config in enumerate(configs, 1):
        bt = run_config(data, config)
        ids.append(log_trial(config, bt.pnl_gross, bt.pnl_net, root))
        log.info("trial %d/%d logged: %s", i, len(configs), ids[-1])
    return ids


def grid_markdown(configs: list[Config]) -> str:
    """Render the grid as ``docs/grid.md``: axes, number of trials, grid hash and one row per trial."""
    axes = "\n".join(
        f"| {name} | " + "; ".join(", ".join(f"{k} {v}" for k, v in level.items()) for level in levels) + " |"
        for name, levels in AXES.items()
    )
    rows = "\n".join(
        f"| {config_hash(c)[:12]} | {c['window']} | {c['s_bo']} / {c['s_so']} / {c['s_bc']} / {c['s_sc']} "
        f"| {c['center_m']} |"
        for c in configs
    )
    return f"""# Grid of configurations (DRAFT)

**Status: draft for discussion, not pre-registered.** When agreed, commit it and tag the commit: the grid hash
below identifies it. Every trial added later is logged with date and reason and counts in N.

Every combination of the axes is one trial of the ETF baseline, so **N = {len(configs)}**.
Grid hash: `{grid_hash(configs)}`

## Axes

| Axis | Levels (parameters changed) |
|---|---|
{axes}

Thresholds are `s_bo, s_so, s_bc, s_sc`: open long if s < -s_bo, open short if s > s_so, close a short if
s < s_bc, close a long if s > -s_sc (paper: 1.25, 1.25, 0.75, 0.50). The filter on b follows the window
(`b_max_for`): reversion within half of it.

## Not in the grid

- **Fixed in every trial:** ETF factors, leverage `lam` = 0.02 (scale, does not change the Sharpe ratio),
  period {DEFAULTS["start"]} to {DEFAULTS["end"]}, half the estimated spread as cost.
- **Reporting only, outside N:** other cost scenarios (5, 10, 20 bps, impact), execution at t+1 (`delay` = 1).
- **Left out on purpose:** the filter on kappa as its own axis. It rejects almost no window (99.0% of the 2.0
  million estimated stock-days of the development sample pass, 98.5% of windows of pure noise), so its levels
  would be near-duplicate trials.

## Trials

| config_hash | window | s_bo / s_so / s_bc / s_sc | center_m |
|---|---|---|---|
{rows}
"""


def main() -> None:
    """Write the draft grid to ``docs/grid.md`` and log the number of trials."""
    setup_logging()
    configs = expand()
    (ROOT / "docs" / "grid.md").write_text(grid_markdown(configs), encoding="utf-8")
    log.info("docs/grid.md written: N = %d, grid hash %s", len(configs), grid_hash(configs)[:12])


if __name__ == "__main__":
    main()
