from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import write_engine_folder

from statarb.costs import BASE, FIXED
from statarb.errors import EngineError
from statarb.grid import (
    B_NOISE,
    DEFAULTS,
    EXTRA,
    Config,
    Daily,
    Engine,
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
from statarb.judge import check_matrix
from statarb.signals import EngineData
from statarb.trials import config_hash, data_hash, load_index, load_matrix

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


def four_configs() -> list[Config]:
    levels = expand(
        {"center_m": [{"center_m": True}, {"center_m": False}], "s_bo": [{"s_bo": 1.25}, {"s_bo": 1.0}]}
    )
    return [period(**{k: v for k, v in c.items() if k not in ("start", "end")}) for c in levels]


def test_run_grid_logs_every_trial(folder: Path, tmp_path: Path) -> None:
    ids = run_grid(four_configs(), folder, engine=python_engine, root=tmp_path / "trials", workers=2)
    index = load_index(tmp_path / "trials")
    assert len(ids) == len(index) == 4 and index["config.window"].eq(60).all()
    assert index["data_hash"].eq(data_hash(folder)).all()


def test_parallel_grid_gives_the_trials_of_the_sequential_one(folder: Path, tmp_path: Path) -> None:
    def pnl_by_config(workers: int) -> pd.DataFrame:
        root = tmp_path / f"trials_{workers}"
        run_grid(four_configs(), folder, engine=python_engine, root=root, workers=workers)
        names = load_index(root).set_index("trial_id")["config_hash"]
        return load_matrix("net", root).rename(columns=names.to_dict()).sort_index(axis=1)

    sequential, parallel = pnl_by_config(1), pnl_by_config(3)
    assert sequential.shape == (200, 4)
    assert sequential.equals(parallel)


def flaky_engine(folder: Path) -> Engine:
    """The Python engine, except that it fails on the configs with ``s_bo`` = 1.0."""
    run_one = python_engine(folder)

    def run(config: Config) -> Daily:
        if config["s_bo"] == 1.0:
            raise EngineError("engine_run failed: fake error")
        return run_one(config)

    return run


def test_a_failed_run_is_logged_and_the_grid_goes_on(folder: Path, tmp_path: Path) -> None:
    root = tmp_path / "trials"
    ids = run_grid(four_configs(), folder, engine=flaky_engine, root=root, workers=2)
    index = load_index(root).set_index("trial_id").loc[ids]
    assert index["status"].tolist() == ["ok", "failed", "ok", "failed"]
    failed = index[index["status"].eq("failed")]
    assert failed["error"].eq("engine_run failed: fake error").all() and failed["config.s_bo"].eq(1.0).all()
    assert not any((root / f"{t}.parquet").exists() for t in failed.index)
    assert sorted(load_matrix("net", root).columns) == sorted(index[index["status"].eq("ok")].index)
    check = check_matrix(data_hash(folder), root)
    assert (check.n_log, check.n_matrix) == (4, 2)  # failed runs count in N, not in the matrix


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
