"""Probability of Backtest Overfitting by combinatorially symmetric cross-validation (Bailey et al., 2017).

Source: ``source-paper/main-papers/probability_of_backtest_overfitting.pdf``, section 2.3.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats


def pbo(m: pd.DataFrame, s: int = 16) -> tuple[float, np.ndarray]:
    """Estimate the probability that the best in-sample trial ends below the out-of-sample median.

    Parameters
    ----------
    m : pd.DataFrame
        Daily returns, dates x trials, without missing values (net PnL of each configuration).
    s : int
        Number of time blocks, even; every combination of ``s / 2`` blocks is used once as the training set
        (12870 combinations with ``s = 16``).

    Returns
    -------
    tuple[float, np.ndarray]
        PBO, the share of combinations with logit ``λ ≤ 0``, and the logits ``λ = ln(ω / (1 - ω))``, one per
        combination, where ``ω = rank / (N + 1)`` is the out-of-sample rank of the in-sample best.

    Notes
    -----
    The performance measure is the Sharpe ratio, computed from per-block sums so each combination costs O(N).
    The blocks keep the time order; with T not a multiple of ``s`` the first blocks are one day longer.
    On pure noise the out-of-sample rank of the selected trial is uniform and the PBO is about 0.5.
    """
    assert s % 2 == 0, "the number of blocks must be even"
    x = m.to_numpy(dtype=float)
    assert not np.isnan(x).any(), "the trials must cover the same dates"
    n = x.shape[1]
    blocks = np.array_split(np.arange(len(x)), s)
    cnt = np.array([len(b) for b in blocks], dtype=float)
    sums = np.array([x[b].sum(axis=0) for b in blocks])
    sq = np.array([(x[b] ** 2).sum(axis=0) for b in blocks])

    def sharpe(idx: list[int]) -> np.ndarray:
        c, s1, s2 = cnt[idx].sum(), sums[idx].sum(axis=0), sq[idx].sum(axis=0)
        sr: np.ndarray = (s1 / c) / np.sqrt((s2 - s1**2 / c) / (c - 1))
        return sr

    every = set(range(s))
    lam = []
    for train in combinations(range(s), s // 2):
        best = sharpe(list(train)).argmax()
        omega = stats.rankdata(sharpe(sorted(every - set(train))))[best] / (n + 1)
        lam.append(np.log(omega / (1 - omega)))
    logits = np.array(lam)
    return float((logits <= 0).mean()), logits
