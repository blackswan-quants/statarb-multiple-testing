from collections.abc import Callable
from pathlib import Path

import pytest

from statarb.grid import (
    AXES,
    B_NOISE,
    DEFAULTS,
    EXTRA,
    b_max_for,
    b_noise,
    expand,
    grid_hash,
    grid_markdown,
    make_config,
    planned,
    run_grid,
)
from statarb.signals import EngineData
from statarb.trials import config_hash, load_index


def test_grid_size_and_identity() -> None:
    configs = planned()
    assert len(expand()) == 3 * 4 * 3 * 2 and len(configs) == len(expand()) + len(EXTRA)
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


def test_run_grid_logs_every_trial(make_data: Callable[..., EngineData], tmp_path: Path) -> None:
    configs = expand({"center_m": AXES["center_m"], "thresholds": AXES["thresholds"][:2]})
    ids = run_grid(make_data(n_days=200), configs, root=tmp_path)
    index = load_index(tmp_path)
    assert len(ids) == len(index) == 4 and index["config.window"].eq(60).all()
