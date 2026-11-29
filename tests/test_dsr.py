from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from statarb.dsr import dsr, expected_max, psr, sharpe_moments, sr0
from statarb.trials import load_matrix, log_trial

# Bailey and López de Prado (2014), numerical example: annual Sharpe ratio 2.5 over T = 1250 daily returns
# (250 a year), skewness -3, kurtosis 10, 100 trials with annual Sharpe ratio variance 0.5
SR, VAR = 2.5 / np.sqrt(250), 0.5 / 250


def test_expected_max_paper_example() -> None:
    assert expected_max(100) == pytest.approx(2.531, abs=1e-3)  # 0.4228 * 2.326 + 0.5772 * 2.680


def test_dsr_paper_example() -> None:
    assert sr0(VAR, 100) == pytest.approx(0.1132, abs=1e-4)  # 1.79 annualized
    assert dsr(SR, 1250, -3, 10, VAR, 100) == pytest.approx(0.900, abs=1e-3)  # rejected at 95%
    assert dsr(SR, 1250, -3, 10, VAR, 46) == pytest.approx(0.9505, abs=1e-4)  # accepted with 46 trials


def test_trial_budget_paper_example() -> None:
    def budget(skew: float, kurt: float) -> int:  # most trials that still give DSR >= 0.95
        return max(n for n in range(2, 200) if dsr(SR, 1250, skew, kurt, VAR, n) >= 0.95)

    assert budget(-3, 10) == 46
    assert budget(0, 3) == 88  # normal returns


def test_psr_basics() -> None:
    assert psr(0.1, 1000, 0, 3, sr_star=0.1) == pytest.approx(0.5)
    assert psr(0.1, 1000, -3, 10) < psr(0.1, 1000, 0, 3)  # negative skew and fat tails cost confidence
    r = np.random.default_rng(0).normal(0.001, 0.01, 100_000)
    sr, t, skew, kurt = sharpe_moments(r)
    assert t == 100_000 and sr == pytest.approx(0.1, abs=0.01)
    assert skew == pytest.approx(0, abs=0.05) and kurt == pytest.approx(3, abs=0.1)  # not in excess


def test_dsr_rejects_noise_trials(tmp_path: Path) -> None:
    # 50 noise trials through the trial logger: the best one looks significant alone, not after deflation
    rng = np.random.default_rng(1)
    dates = pd.bdate_range("2010-01-04", periods=1250)
    for i in range(50):
        r = pd.Series(rng.normal(0, 0.01, len(dates)), index=dates)
        log_trial({"kind": "dummy", "trial": i}, r, r, root=tmp_path)
    m = load_matrix("net", root=tmp_path)
    srs = m.mean() / m.std()
    best = sharpe_moments(m[srs.idxmax()])
    assert psr(*best) > 0.95
    assert dsr(*best, sr_var=srs.var(), n_trials=len(srs)) < 0.95
