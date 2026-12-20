"""M2 judgement of the trial log: DSR with the raw N and with ONC clusters, and PBO (CSCV), on the net PnL."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from statarb.config import DATA, setup_logging
from statarb.dsr import dsr, dsr_clustered, onc, sharpe_moments
from statarb.pbo import pbo
from statarb.trials import TRIALS, data_hash, load_index, load_matrix

log = logging.getLogger(__name__)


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
    keep = index.loc[index["data_hash"].eq(dhash), "trial_id"].tolist()
    assert keep, f"no trial on data {dhash[:12]}"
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


def main() -> None:
    """Judge the trials on the current ``data/engine`` and print the result."""
    setup_logging()
    j = judge(data_hash(DATA / "engine"))
    index = load_index().set_index("trial_id")
    table = index.loc[load_matrix().columns, ["config.factors", "config.signal", "summary.sharpe_net"]]
    log.info("trials:\n%s", table.to_string())
    log.info("%s", j)
    log.info("best %s, annual net Sharpe %.2f", index.loc[j.best, "config.factors"], j.sr_best * 252**0.5)


if __name__ == "__main__":
    main()
