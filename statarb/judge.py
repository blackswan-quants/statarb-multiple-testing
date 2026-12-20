"""Judgement of the trial log: DSR (raw N, ONC clusters), PBO (CSCV), Sharpe intervals and SR0 by block."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from statarb.config import DATA, setup_logging
from statarb.dsr import (
    BLOCKS,
    default_block,
    dsr,
    dsr_clustered,
    onc,
    sharpe_ci,
    sharpe_moments,
    sr0,
    sr0_bootstrap,
)
from statarb.errors import MatrixError
from statarb.pbo import pbo
from statarb.trials import TRIALS, data_hash, load_index, load_matrix

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class MatrixCheck:
    """What the judge will see for one data_hash: the matrix's period and the two counts of trials."""

    data_hash: str
    first: pd.Timestamp
    last: pd.Timestamp
    n_days: int
    n_log: int  # distinct configs in the log: failed runs included, replays and placebo runs excluded
    n_matrix: int  # columns of the matrix: the trials with status ok
    trials: list[str]  # trial_id of the columns, in time order


def check_matrix(dhash: str, root: Path = TRIALS, pnl: str = "net") -> MatrixCheck:
    """Check the trial matrix of one data_hash before judging it, and count its trials from the log.

    Parameters
    ----------
    dhash : str
        `data_hash` of the trials to check.
    root : Path
        Folder of the log, ``trials/`` by default.
    pnl : str
        PnL column of the matrix (``trials.load_matrix``).

    Returns
    -------
    MatrixCheck
        Period, ``n_log`` (the N of the counting rule) and ``n_matrix``, so a trial counted in N but absent
        from the matrix shows as ``n_log > n_matrix``.

    Raises
    ------
    MatrixError
        If no trial ran on ``dhash``, if a trial with status ok has no PnL in the matrix, or if the columns
        do not share the same dates without missing values; the message names the trials.

    Notes
    -----
    Counting rule of the W4 plan (#32): N = distinct configs per data_hash, failed runs included, replays and
    placebo runs excluded. A failed run counts in N but has no PnL to judge, so it is not a column. Trials of
    schema 1 and 2 read as ``kind=trial``, ``status=ok`` (``trials.load_index``).
    """
    index = load_index(root)
    on_data = index[index["data_hash"].eq(dhash) & index["kind"].eq("trial")]
    if on_data.empty:
        raise MatrixError(f"no trial on data {dhash[:12]}")
    ok = on_data.loc[on_data["status"].eq("ok"), "trial_id"].tolist()

    m = load_matrix(pnl, root)
    absent = [t for t in ok if t not in m.columns]
    if absent:
        raise MatrixError(f"trials without PnL in the matrix: {absent}")
    m = m[ok].dropna(how="all")  # the dates covered by at least one of these trials
    covered = {t: m[t].notna().to_numpy().tobytes() for t in ok}
    usual = Counter(covered.values()).most_common(1)[0][0]  # the dates most trials have
    if m.isna().any().any():
        off = [t for t in ok if covered[t] != usual] or ok  # a tie names them all
        period = f"{m.index[0]:%Y-%m-%d}..{m.index[-1]:%Y-%m-%d}"
        raise MatrixError(f"trials whose dates differ from the others or have gaps in {period}: {off}")
    return MatrixCheck(
        data_hash=dhash,
        first=m.index[0],
        last=m.index[-1],
        n_days=len(m),
        n_log=int(on_data["config_hash"].nunique()),
        n_matrix=len(ok),
        trials=ok,
    )


@dataclass(frozen=True)
class Judgement:
    """DSR and PBO of one search; Sharpe ratios are daily."""

    n_raw: int  # every trial in the log, the matrix's and the others
    n_matrix: int  # trials on the judged data, the columns of the matrix
    n_clusters: int
    best: str  # trial_id with the highest net Sharpe ratio in the matrix
    sr_best: float
    dsr_raw: float
    dsr_clustered: float
    pbo: float


def judge(dhash: str, root: Path = TRIALS) -> Judgement:
    """Judge the trials of the log that ran on the data ``dhash``, counting every trial in the raw N.

    Parameters
    ----------
    dhash : str
        `data_hash` of the engine inputs to judge; trials on other data stay in N but not in the matrix.
    root : Path
        Folder of the log, ``trials/`` by default.

    Returns
    -------
    Judgement
        Raw DSR of the best trial against the dispersion of the matrix's trials, with ``n_trials`` = every
        trial logged; DSR of the best ONC cluster representative, PBO over the matrix.

    Notes
    -----
    A trial on other data (an earlier freeze, an earlier cost model) was still a try, so it counts in the raw
    N (ADR 0007), but its PnL is not comparable and would bias the ranking of PBO and the clusters.
    """
    index = load_index(root)
    keep = check_matrix(dhash, root).trials
    m = load_matrix("net", root)[keep].dropna()
    srs = m.mean() / m.std()
    best = str(srs.idxmax())
    labels = onc(m.corr())
    return Judgement(
        n_raw=len(index),
        n_matrix=len(keep),
        n_clusters=int(labels.nunique()),
        best=best,
        sr_best=float(srs[best]),
        dsr_raw=dsr(*sharpe_moments(m[best]), sr_var=float(srs.var()), n_trials=len(index)),
        dsr_clustered=dsr_clustered(m, labels),
        pbo=pbo(m)[0],
    )


def sharpe_intervals(m: pd.DataFrame, block: int) -> pd.DataFrame:
    """Annualized Sharpe ratio of each trial (column of ``m``) with its 95% block bootstrap interval."""
    rows = {c: (sharpe_moments(m[c])[0], *sharpe_ci(m[c], block)) for c in m}
    return pd.DataFrame.from_dict(rows, orient="index", columns=["sharpe", "lo", "hi"]).mul(252**0.5)


def sr0_by_block(m: pd.DataFrame) -> pd.Series:
    """Annualized SR0 of the trials in ``m``: the formula, then the bootstrap for each block of `BLOCKS`."""
    srs = m.mean() / m.std()
    out = {"formula": sr0(float(srs.var()), m.shape[1])} | {f"boot_{b}": sr0_bootstrap(m, b) for b in BLOCKS}
    return pd.Series(out, name="sr0").mul(252**0.5)


def main() -> None:
    """Check the matrix of the trials on the current ``data/engine``, judge them and print the result."""
    setup_logging()
    dhash = data_hash(DATA / "engine")
    check = check_matrix(dhash)
    log.info(
        "matrix check passed: %d trials, %d days %s..%s; N from the log %d",
        check.n_matrix,
        check.n_days,
        f"{check.first:%Y-%m-%d}",
        f"{check.last:%Y-%m-%d}",
        check.n_log,
    )
    j = judge(dhash)
    index = load_index().set_index("trial_id")
    ids = check.trials
    names = index.loc[ids, "config.factors"] + " " + index.loc[ids, "config.signal"]
    block = default_block(None)  # trials do not log positions before schema 3
    gross, net = (load_matrix(k)[ids].dropna().rename(columns=names.to_dict()) for k in ("gross", "net"))
    ci = pd.concat({"gross": sharpe_intervals(gross, block), "net": sharpe_intervals(net, block)}, axis=1)
    log.info("%s", j)
    print(f"\nAnnual Sharpe with 95% block bootstrap intervals (block {block}), {len(ids)} trials:")
    print(ci.round(2).to_string())
    print(f"\nAnnual SR0 on net PnL, formula and bootstrap by block (default {block}):")
    print(sr0_by_block(net).round(2).to_string())
    print(f"\nBest: {names[j.best]}, annual net Sharpe {j.sr_best * 252**0.5:.2f}")


if __name__ == "__main__":
    main()
