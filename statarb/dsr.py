"""Probabilistic and Deflated Sharpe Ratio (Bailey and López de Prado, 2012 and 2014).

Every Sharpe ratio here is per period (daily for daily returns), not annualized: divide an annual ratio by the
square root of the periods per year first.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def sharpe_moments(r: pd.Series | np.ndarray) -> tuple[float, int, float, float]:
    """Sharpe ratio, length, skewness and kurtosis of a return series, the inputs of `psr` and `dsr`.

    Parameters
    ----------
    r : pd.Series | np.ndarray
        Returns of one strategy, without missing values.

    Returns
    -------
    tuple[float, int, float, float]
        ``(sr, t, skew, kurt)``: mean / sample std, number of returns, skewness and kurtosis.

    Notes
    -----
    Kurtosis is not in excess (3 for a normal): ``scipy.stats.kurtosis`` returns the excess unless
    ``fisher=False``, a classic source of wrong PSRs.
    """
    x = np.asarray(r, dtype=float)
    sr = float(x.mean() / x.std(ddof=1))
    return sr, len(x), float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))


def psr(sr: float, t: int, skew: float, kurt: float, sr_star: float = 0.0) -> float:
    """Probabilistic Sharpe Ratio: probability that the true Sharpe ratio is above ``sr_star``.

    Parameters
    ----------
    sr : float
        Estimated Sharpe ratio.
    t : int
        Number of returns.
    skew, kurt : float
        Skewness and kurtosis of the returns, kurtosis not in excess (3 for a normal).
    sr_star : float
        Threshold, 0 by default.

    Returns
    -------
    float
        ``Z[(sr - sr_star) sqrt(t - 1) / sqrt(1 - skew sr + (kurt - 1) / 4 sr²)]``.

    Notes
    -----
    The denominator is the standard error of the Sharpe ratio for i.i.d. non-normal returns (Mertens 2002):
    negative skewness and fat tails widen it, so the same Sharpe ratio is less convincing.
    """
    var = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    assert var > 0, "the Sharpe ratio variance must be positive"
    return float(stats.norm.cdf((sr - sr_star) * np.sqrt(t - 1) / np.sqrt(var)))


def expected_max(n: float) -> float:
    """Approximate the expected maximum of ``n`` independent standard normal draws.

    Parameters
    ----------
    n : float
        Number of independent trials, ``n > 1``; it can be fractional (an effective number of trials).

    Returns
    -------
    float
        ``(1 - γ) Z⁻¹(1 - 1/n) + γ Z⁻¹(1 - 1/(n e))``, with γ the Euler-Mascheroni constant and Z⁻¹ the
        standard normal quantile.

    Notes
    -----
    Eq. 5 of the paper, from the Gumbel limit of the maximum. It slightly overestimates the exact value,
    by 0.036 at n = 10 and 0.014 at n = 1000 (``notebooks/02_gumbel_check.ipynb``), so a threshold built
    on it errs on the conservative side.
    """
    assert n > 1, "the expected maximum needs more than one trial"
    g = np.euler_gamma
    return float((1 - g) * stats.norm.ppf(1 - 1 / n) + g * stats.norm.ppf(1 - 1 / (n * np.e)))


def sr0(sr_var: float, n_trials: float) -> float:
    """Compute the expected best Sharpe ratio of ``n_trials`` independent trials with true Sharpe ratio zero.

    ``sr_var`` is the variance of the estimated Sharpe ratios across the trials.
    """
    return float(np.sqrt(sr_var) * expected_max(n_trials))


def dsr(sr: float, t: int, skew: float, kurt: float, sr_var: float, n_trials: float) -> float:
    """Deflated Sharpe Ratio: `psr` of the selected trial against the threshold `sr0` of the whole search.

    Parameters
    ----------
    sr, t, skew, kurt : float, int, float, float
        `sharpe_moments` of the selected trial.
    sr_var : float
        Variance of the estimated Sharpe ratios across all trials.
    n_trials : float
        Number of independent trials.

    Returns
    -------
    float
        Probability that the true Sharpe ratio of the selected trial beats the best that ``n_trials`` trials
        would reach by luck; the selection counts as a discovery at 0.95 or more.

    Notes
    -----
    ``sr_var`` and ``n_trials`` must describe the same trials: with clustered trials, compute both on one
    representative per cluster.
    """
    return psr(sr, t, skew, kurt, sr0(sr_var, n_trials))
