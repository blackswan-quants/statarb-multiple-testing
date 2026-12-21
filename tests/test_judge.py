from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import pnl_daily

from statarb.errors import MatrixError
from statarb.judge import check_matrix, judge
from statarb.trials import log_trial


def test_trials_on_other_data_count_in_n_but_not_in_the_matrix(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    dates = pd.bdate_range("2010-01-04", periods=500)
    for i in range(4):
        r = pd.Series(rng.normal(0, 0.01, len(dates)), index=dates)
        log_trial({"trial": i}, pnl_daily(r), "a" * 64, root=tmp_path)
    huge = pd.Series(rng.normal(0.05, 0.01, len(dates)), index=dates)  # would win, if it were judged
    log_trial({"trial": "old"}, pnl_daily(huge), "b" * 64, root=tmp_path)
    j = judge("a" * 64, root=tmp_path)
    assert (j.n_raw, j.n_matrix) == (5, 4)
    assert j.sr_best < 0.2 and j.dsr_raw < 0.95  # noise, and the old trial is not the best


def toy_log(root: Path, n: int = 3) -> pd.DatetimeIndex:
    """``n`` trials of noise on data "a" over the same 20 days; returns the dates."""
    rng = np.random.default_rng(1)
    dates = pd.bdate_range("2010-01-04", periods=20)
    for i in range(n):
        log_trial({"trial": i}, pnl_daily(pd.Series(rng.normal(0, 0.01, 20), dates)), "a" * 64, root=root)
    return dates


def test_matrix_check_counts_n_from_the_log(tmp_path: Path) -> None:
    dates = toy_log(tmp_path)
    r = pd.Series(0.001, dates)
    log_trial({"trial": 0}, pnl_daily(r), "a" * 64, root=tmp_path, kind="replay")  # not a new attempt
    log_trial({"trial": "p"}, pnl_daily(r), "a" * 64, root=tmp_path, kind="placebo")  # never a candidate
    log_trial({"trial": "f"}, None, "a" * 64, root=tmp_path, status="failed", error="boom")  # counts, no PnL
    log_trial({"trial": "b"}, pnl_daily(r), "b" * 64, root=tmp_path)  # other data
    c = check_matrix("a" * 64, root=tmp_path)
    assert (c.n_log, c.n_matrix, c.n_days) == (4, 3, 20)
    assert (c.first, c.last) == (dates[0], dates[-1])


@pytest.mark.parametrize("bad", ["gap", "extra_day", "no_pnl"])
def test_matrix_check_names_the_offending_trial(tmp_path: Path, bad: str) -> None:
    dates = toy_log(tmp_path)
    r = pd.Series(0.001, dates)
    if bad == "gap":
        r = r.drop(dates[7])
    if bad == "extra_day":
        r = pd.concat([r, pd.Series(0.001, [dates[-1] + pd.offsets.BDay()])])
    tid = log_trial({"trial": bad}, pnl_daily(r), "a" * 64, root=tmp_path)
    if bad == "no_pnl":
        (tmp_path / f"{tid}.parquet").unlink()
    with pytest.raises(MatrixError, match=tid):
        check_matrix("a" * 64, root=tmp_path)
    with pytest.raises(MatrixError):  # the judge checks first
        judge("a" * 64, root=tmp_path)
