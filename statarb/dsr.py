"""Probabilistic and Deflated Sharpe Ratio (Bailey and López de Prado, 2012 and 2014).

Every Sharpe ratio here is per period (daily for daily returns), not annualized: divide an annual ratio by the
square root of the periods per year first.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_samples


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


def sr0_bootstrap(m: pd.DataFrame, block: int = 20, n_boot: int = 500, seed: int = 0) -> float:
    """Empirical `sr0`: expected best Sharpe ratio of the trials under the null, by moving block bootstrap.

    Parameters
    ----------
    m : pd.DataFrame
        Daily returns, dates x trials, without missing values (``trials.load_matrix`` on a common period).
    block : int
        Block length in days; blocks keep the autocorrelation inside them.
    n_boot : int
        Number of resamples.
    seed : int
        Seed of the generator.

    Returns
    -------
    float
        Mean over the resamples of the highest per-period Sharpe ratio among the trials.

    Notes
    -----
    Each trial is demeaned first, so every true Sharpe ratio is zero. Whole rows (dates) are resampled, the
    same for every trial, so the correlation between trials, their tails and skewness carry over. Unlike `sr0`
    it does not assume normal Sharpe ratios, which understate the threshold for strategies that sell tails.
    """
    x = m.to_numpy(dtype=float)
    assert not np.isnan(x).any(), "the trials must cover the same dates"
    x = x - x.mean(axis=0)
    t = len(x)
    rng = np.random.default_rng(seed)
    offsets = np.arange(block)
    best = np.empty(n_boot)
    for b in range(n_boot):
        starts = rng.integers(0, t - block + 1, -(-t // block))
        s = x[(starts[:, None] + offsets).ravel()[:t]]
        best[b] = (s.mean(axis=0) / s.std(axis=0, ddof=1)).max()
    return float(best.mean())


def sharpe_ci(
    r: pd.Series | np.ndarray, block: int = 20, n_boot: int = 1000, seed: int = 0, level: float = 0.95
) -> tuple[float, float]:
    """Confidence interval of the per-period Sharpe ratio, by moving block bootstrap (percentile method).

    Parameters
    ----------
    r : pd.Series | np.ndarray
        Returns of one strategy, without missing values.
    block : int
        Block length in days, as in `sr0_bootstrap`.
    n_boot : int
        Number of resamples.
    seed : int
        Seed of the generator.
    level : float
        Coverage of the interval.

    Returns
    -------
    tuple[float, float]
        Lower and upper bound; multiply by sqrt(252) to annualize daily returns.

    Notes
    -----
    The returns are not demeaned (unlike `sr0_bootstrap`): the interval is around the trial's own Sharpe.
    """
    x = np.asarray(r, dtype=float)
    assert not np.isnan(x).any(), "the returns must have no missing values"
    t = len(x)
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, t - block + 1, (n_boot, -(-t // block)))
    s = x[(starts[:, :, None] + np.arange(block)).reshape(n_boot, -1)[:, :t]]
    srs = s.mean(axis=1) / s.std(axis=1, ddof=1)
    lo, hi = np.quantile(srs, [(1 - level) / 2, (1 + level) / 2])
    return float(lo), float(hi)


BLOCKS = (5, 10, 20, 40)


def default_block(holding_period: float | None) -> int:
    """Pick the bootstrap block: the smallest of `BLOCKS` not shorter than the median holding period.

    Parameters
    ----------
    holding_period : float | None
        Median holding period of the trials in days (mean n_open / mean n_entries of each trial); None while
        the trials do not log positions.

    Returns
    -------
    int
        Block length in days; 20 without a holding period, the longest block above 40 days.

    Notes
    -----
    A block shorter than a position would cut the autocorrelation that the position creates in the PnL.
    """
    if holding_period is None:
        return 20
    return next((b for b in BLOCKS if b >= holding_period), BLOCKS[-1])


def n_eff_corr(corr: pd.DataFrame) -> float:
    """Estimate the independent trials from the average correlation, ``ρ̄ + (1 - ρ̄) M`` (App. A.3 eq. 9).

    Notes
    -----
    Only linear dependence, and with more trials than days the average correlation is itself noisy: a
    sensitivity check next to `onc`.
    """
    c = corr.to_numpy(dtype=float)
    m = len(c)
    rho = (c.sum() - m) / (m * (m - 1))
    return float(rho + (1 - rho) * m)


def n_eff_eigen(corr: pd.DataFrame) -> float:
    """Estimate the independent trials as the participation ratio ``(Σλ)² / Σλ²`` of the correlation."""
    lam = np.linalg.eigvalsh(corr.to_numpy(dtype=float))
    return float(lam.sum() ** 2 / (lam**2).sum())


def _kmeans_best(x: np.ndarray, n_init: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Run k-means for k = 2 .. n-1, ``n_init`` times, and keep the labels with the best silhouette t-stat."""
    best: tuple[float, np.ndarray, np.ndarray] | None = None
    for _ in range(n_init):
        for k in range(2, len(x)):
            labels = KMeans(k, n_init=1, random_state=int(rng.integers(2**31))).fit_predict(x)
            s = silhouette_samples(x, labels)
            q = s.mean() / s.std()
            if best is None or q > best[0]:
                best = (q, labels, s)
    assert best is not None
    return best[1], best[2]


def _quality(s: np.ndarray, labels: np.ndarray) -> dict[int, float]:
    """Silhouette t-stat (mean / std) of each cluster; 0 for clusters whose silhouettes are all equal."""
    out = {}
    for k in np.unique(labels):
        sk = s[labels == k]
        out[int(k)] = float(sk.mean() / sk.std()) if sk.std() > 0 else 0.0
    return out


def _onc(c: np.ndarray, n_init: int, rng: np.random.Generator) -> np.ndarray:
    x = np.sqrt((1 - c) / 2)
    if len(c) < 3:
        return np.zeros(len(c), dtype=int)
    labels, s = _kmeans_best(x, n_init, rng)
    q = _quality(s, labels)
    redo = [k for k, v in q.items() if v < np.mean(list(q.values()))]
    if len(redo) <= 1:
        return labels
    idx = np.isin(labels, redo)
    sub = _onc(c[np.ix_(idx, idx)], n_init, rng)
    new = labels.copy()
    new[idx] = sub + labels.max() + 1
    new = np.unique(new, return_inverse=True)[1]
    if len(np.unique(new)) < 2:
        return labels
    q_new = _quality(silhouette_samples(x, new), new)
    return new if np.mean(list(q_new.values())) > np.mean(list(q.values())) else labels


def onc(corr: pd.DataFrame, n_init: int = 10, seed: int = 0) -> pd.Series:
    """Cluster the trials with ONC; the number of clusters is the main estimate of the independent trials.

    Parameters
    ----------
    corr : pd.DataFrame
        Correlation matrix of the trials' daily returns.
    n_init : int
        Restarts of k-means for each number of clusters.
    seed : int
        Seed of the generator.

    Returns
    -------
    pd.Series
        Cluster label of each trial, from 0.

    Notes
    -----
    Optimal Number of Clusters of López de Prado and Lewis (2019), "Detection of false investment strategies
    using unsupervised learning methods" (not in ``source-paper/``). k-means on the rows of the distance
    matrix ``sqrt((1 - ρ) / 2)``, k chosen by the t-stat of the silhouettes; the clusters below the average
    quality are clustered again, and the split is kept only if it improves the quality.
    """
    labels = _onc(corr.to_numpy(dtype=float), n_init, np.random.default_rng(seed))
    return pd.Series(labels, index=corr.index, name="cluster")


def cluster_returns(m: pd.DataFrame, labels: pd.Series) -> pd.DataFrame:
    """Daily returns of one representative per cluster: the inverse-variance portfolio of its trials.

    The Sharpe ratios of these columns give the ``sr_var`` that goes with ``n_trials`` = number of clusters.
    """
    w = 1 / m.var()
    return pd.DataFrame({k: m[g.index] @ (w[g.index] / w[g.index].sum()) for k, g in labels.groupby(labels)})


def dsr_clustered(m: pd.DataFrame, labels: pd.Series) -> float:
    """Compute the DSR with clusters as trials: the best cluster representative against all representatives.

    Parameters
    ----------
    m : pd.DataFrame
        Daily returns, dates x trials.
    labels : pd.Series
        Cluster of each trial, from `onc`.

    Returns
    -------
    float
        `dsr` of the best `cluster_returns` column, with ``sr_var`` and ``n_trials`` from the same columns.

    Notes
    -----
    The selected series must be one of the trials that ``sr_var`` and ``n_trials`` describe. Testing the best
    single trial against the dispersion of the cluster portfolios mixes the two: on pure noise it gave 13%
    false discoveries at 0.95, against 0% for the best representative (150 runs of 100 trials).
    """
    cr = cluster_returns(m, labels)
    srs = cr.mean() / cr.std()
    return dsr(*sharpe_moments(cr[srs.idxmax()]), sr_var=float(srs.var()), n_trials=len(srs))
