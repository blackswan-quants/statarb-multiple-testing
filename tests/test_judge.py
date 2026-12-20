from pathlib import Path

import numpy as np
import pandas as pd
from conftest import pnl_daily

from statarb.judge import judge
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
