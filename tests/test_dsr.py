from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import pnl_daily

from statarb.dsr import (
    default_block,
    dsr,
    dsr_clustered,
    expected_max,
    n_eff_corr,
    n_eff_eigen,
    onc,
    psr,
    sharpe_ci,
    sharpe_moments,
    sr0,
    sr0_bootstrap,
)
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
        log_trial({"kind": "dummy", "trial": i}, pnl_daily(r), "0" * 64, root=tmp_path)
    m = load_matrix("net", root=tmp_path)
    srs = m.mean() / m.std()
    best = sharpe_moments(m[srs.idxmax()])
    assert psr(*best) > 0.95
    assert dsr(*best, sr_var=srs.var(), n_trials=len(srs)) < 0.95


def test_sr0_bootstrap() -> None:
    # normal noise: bootstrap matches the formula with the true V = 1/T; tail-selling noise: formula ~20% low
    rng = np.random.default_rng(2)
    r = pd.DataFrame(rng.normal(0, 0.01, (1250, 100)))
    assert sr0_bootstrap(r, n_boot=200) == pytest.approx(sr0(1 / 1250, 100), rel=0.05)
    crash = rng.random((1250, 100)) < 0.01
    tails = pd.DataFrame(np.where(crash, -0.099, 0.001) + rng.normal(0, 0.005, (1250, 100)))
    srs = tails.mean() / tails.std()
    assert sr0_bootstrap(tails, n_boot=200) > 1.15 * sr0(srs.var(), 100)


def test_effective_trials() -> None:
    equi = pd.DataFrame(np.full((10, 10), 0.5) + 0.5 * np.eye(10))
    assert n_eff_corr(equi) == pytest.approx(5.5)  # 0.5 + 0.5 * 10
    assert n_eff_corr(pd.DataFrame(np.eye(10))) == pytest.approx(10)
    # 3 strategies x 10 near-duplicate variants (correlation ~0.9 inside, 0 across)
    rng = np.random.default_rng(3)
    base = np.repeat(rng.normal(0, 0.01, (1250, 3)), 10, axis=1)
    m = pd.DataFrame(base + rng.normal(0, 0.0033, (1250, 30)))
    labels = onc(m.corr())
    assert labels.nunique() == 3 and (labels.groupby(np.arange(30) // 10).nunique() == 1).all()
    assert n_eff_eigen(m.corr()) == pytest.approx(3, abs=1)
    assert n_eff_corr(m.corr()) > 15  # the average correlation misses the block structure
    assert dsr_clustered(m, labels) < 0.95


def test_default_block_is_the_smallest_not_shorter_than_the_holding_period() -> None:
    assert [default_block(h) for h in (12, 3, 50, 10, None)] == [20, 5, 40, 10, 20]


def test_sharpe_ci_covers_the_true_sharpe_and_shrinks_with_t() -> None:
    true_sr = 0.05  # daily, about 0.8 annualized
    rng = np.random.default_rng(1)
    cis = [sharpe_ci(rng.normal(true_sr * 0.01, 0.01, 1000), n_boot=500, seed=s) for s in range(40)]
    assert sum(lo < true_sr < hi for lo, hi in cis) >= 34  # 95% coverage, 38 expected
    short, long = (sharpe_ci(rng.normal(true_sr * 0.01, 0.01, t)) for t in (500, 4000))
    assert long[1] - long[0] < 0.5 * (short[1] - short[0])  # width ~ 1 / sqrt(T)
