from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from conftest import write_engine_folder

from statarb.costs import BASE, FIXED
from statarb.errors import EngineError
from statarb.grid import (
    B_NOISE,
    DEFAULTS,
    EXTRA,
    Config,
    b_max_for,
    b_noise,
    cpp_engine,
    engine_binary,
    expand,
    grid_hash,
    grid_markdown,
    make_config,
    planned,
    python_engine,
    run_grid,
)
from statarb.signals import EngineData
from statarb.trials import config_hash, data_hash, load_index

needs_engine = pytest.mark.skipif(
    engine_binary() is None, reason="engine_run not built: set STATARB_ENGINE_RUN or build it into build/"
)


@pytest.fixture
def folder(make_data: Callable[..., EngineData], tmp_path: Path) -> Path:
    return write_engine_folder(make_data(n_days=200, n_stocks=6), tmp_path)


def period(**changes: object) -> Config:
    """Config over the synthetic dates of ``make_data(n_days=200)``."""
    return make_config(start="2020-01-01", end="2020-10-06", **changes)


def test_grid_size_and_identity() -> None:
    configs = planned()
    assert len(expand()) == 3 and len(configs) == len(expand()) + len(EXTRA) == 9  # ADR 0002
    assert len({config_hash(c) for c in configs}) == len(configs)  # no duplicate trial
    assert make_config() in configs  # the paper's baseline is one of the trials
    assert grid_hash(configs) == grid_hash(configs[::-1])  # the order of the trials does not matter
    assert b_max_for(60) == DEFAULTS["b_max"]
    assert all(config_hash(c)[:12] in grid_markdown(configs) for c in configs)


def test_noise_filter_levels() -> None:
    assert {w: b_noise(w) for w in B_NOISE} == B_NOISE


def test_unknown_parameter_is_refused() -> None:
    with pytest.raises(AssertionError):
        make_config(windw=60)


def test_run_grid_logs_every_trial(folder: Path, tmp_path: Path) -> None:
    levels = expand(
        {"center_m": [{"center_m": True}, {"center_m": False}], "s_bo": [{"s_bo": 1.25}, {"s_bo": 1.0}]}
    )
    configs = [period(**{k: v for k, v in c.items() if k not in ("start", "end")}) for c in levels]
    ids = run_grid(configs, folder, engine=python_engine, root=tmp_path / "trials")
    index = load_index(tmp_path / "trials")
    assert len(ids) == len(index) == 4 and index["config.window"].eq(60).all()
    assert index["data_hash"].eq(data_hash(folder)).all()


@needs_engine
@pytest.mark.parametrize(
    "changes",
    [
        {},  # the paper's ETF baseline
        {  # every key off its default, so a flag lost in translation shows
            "window": 50,
            "b_max": b_max_for(50),
            "center_m": False,
            "s_bo": 1.0,
            "s_so": 1.1,
            "s_bc": 0.5,
            "s_sc": 0.25,
            "lam": 0.03,
            "delay": 1,
            "cost": {
                **BASE,
                "impact_eta": 0.5,
                "impact_exp": 0.6,
                "capital": 30_000_000,
                "volume": "mean",
                "volume_days": 10,
                "etf_bps": 2,
                "borrow_bps": 40,
            },
        },
        {"cost": FIXED},
        {  # the base cost model of ADR 0001, written out
            "cost": {
                "spread": 3,
                "impact": "vol",
                "impact_eta": 0.036,
                "impact_exp": 0.6,
                "vol_days": 20,
                "capital": 100_000_000,
                "volume": "median",
                "volume_days": 20,
                "etf_bps": 1,
                "borrow_bps": 25,
            }
        },
        {"cost": {**BASE, "impact": "vol", "impact_eta": 0.1, "vol_days": 60}},
    ],
)
def test_cpp_engine_matches_the_python_reference(folder: Path, changes: Config) -> None:
    config = period(**changes)
    py = python_engine(folder)(config)
    cpp = cpp_engine(folder)(config)
    assert cpp.index.equals(py.index) and list(cpp.columns) == list(py.columns)
    assert (py["pnl_gross"] != 0).sum() > 50  # the strategy trades
    assert py["n_entries"].sum() > 5 and py["turnover"].sum() > 0
    assert (np.abs(cpp - py).max() < 1e-8).all(), np.abs(cpp - py).max()


@needs_engine
@pytest.mark.parametrize(
    "cost",
    [{**BASE, "spread": "corwin_schultz"}, {**BASE, "borrow_fee": 25}],  # a spread model it lacks, a new key
)
def test_cpp_engine_refuses_a_config_it_cannot_honour(folder: Path, cost: Config) -> None:
    with pytest.raises(EngineError):
        cpp_engine(folder)(period(cost=cost))
