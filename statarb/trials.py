"""Trial logger: every backtest run is recorded in ``trials/`` (schema in ``docs/trials.md``)."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from statarb.config import ROOT
from statarb.errors import InvalidPnLError

log = logging.getLogger(__name__)

TRIALS = ROOT / "trials"
SCHEMA_VERSION = 3  # 2 adds data_hash; 3 adds kind, status and the daily columns after pnl_net

# Daily columns of every trial's parquet besides the date (docs/trials.md)
DAILY_COLUMNS = (
    "pnl_gross",
    "pnl_net",
    "turnover",
    "cost",
    "pnl_net_low",
    "pnl_net_high",
    "n_open",
    "n_entries",
)
KINDS = ("trial", "replay", "placebo")  # only "trial" is a candidate counted in N (GLOSSARY.md)
STATUSES = ("ok", "failed")


def canonical_json(config: dict[str, object]) -> str:
    """Serialize a config as canonical JSON: sorted keys, no whitespace, UTF-8, no NaN or Infinity.

    Parameters
    ----------
    config : dict[str, object]
        Full configuration of the run.

    Returns
    -------
    str
        The canonical JSON string.

    Raises
    ------
    ValueError
        If the config contains NaN or Infinity.
    TypeError
        If a value is not JSON-serializable (e.g. a numpy scalar or a date).

    Notes
    -----
    Key order does not change the output, types do: ``60`` and ``60.0`` give different JSON and hashes.
    Non-JSON values are rejected instead of converted, so a config is hashed exactly as it is read back.
    """
    return json.dumps(config, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def config_hash(config: dict[str, object]) -> str:
    """Hash the canonical JSON of a config with SHA-256 (64 hex characters)."""
    return hashlib.sha256(canonical_json(config).encode("utf-8")).hexdigest()


def data_hash(folder: Path) -> str:
    """Identify the engine inputs: SHA-256 of the lines ``<file name> <sha256 of the file>`` of every CSV.

    Lines sorted by name and joined by newlines (``docs/trials.md``): the same config on changed data gives
    the same ``config_hash`` but a different ``data_hash``.
    """
    lines = sorted(f"{p.name} {hashlib.sha256(p.read_bytes()).hexdigest()}" for p in folder.glob("*.csv"))
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def sharpe(r: pd.Series) -> float | None:
    """Annualized Sharpe ratio sqrt(252) * mean / std of daily returns (sample std, no risk-free rate).

    Returns None when the standard deviation is zero or undefined (a strategy that never trades, one day).
    """
    sd = r.std(ddof=1)
    return math.sqrt(252) * float(r.mean()) / sd if sd > 0 else None


def max_drawdown(r: pd.Series) -> float:
    """Largest peak-to-trough loss of the compounded equity curve, as a number <= 0 (e.g. -0.12)."""
    equity = (1 + r).cumprod()
    return float((equity / equity.cummax().clip(lower=1) - 1).min())


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def log_trial(
    config: dict[str, object],
    daily: pd.DataFrame | None,
    data_hash: str,
    root: Path = TRIALS,
    kind: str = "trial",
    status: str = "ok",
    error: str | None = None,
) -> str:
    """Record one backtest run as ``<trial_id>.json`` (metadata) and ``<trial_id>.parquet`` (daily columns).

    A failed run is recorded too, as the JSON alone: it counts in the raw N but has no PnL to judge.

    Parameters
    ----------
    config : dict[str, object]
        Everything that can change the PnL (period, universe, windows, thresholds, cost model, seed).
    daily : pd.DataFrame or None
        None for a failed run. Otherwise one row per trading day,
        indexed by sorted, unique dates, with exactly the columns `DAILY_COLUMNS`:
        PnL gross and net of the base cost, turnover, cost, net PnL of the low and high cost scenarios,
        positions open and opened (``docs/trials.md``).
    data_hash : str
        `data_hash` of the engine inputs the run read; kept apart from the config, which identifies the
        strategy, so the analysis can assert that all trials share one.
    root : Path
        Folder of the log, ``trials/`` by default (tests pass a temporary folder).
    kind : str
        ``"trial"`` (a candidate, counted in N), ``"replay"`` or ``"placebo"``.
    status : str
        ``"ok"`` or ``"failed"``.
    error : str or None
        Error message of a failed run (required then); None for a run that finished.

    Returns
    -------
    str
        The ``trial_id``, ``<UTC timestamp>_<first 12 chars of config_hash>``.

    Raises
    ------
    InvalidPnLError
        If the columns are not `DAILY_COLUMNS`, the dates are not sorted and unique, or a value is missing.

    Notes
    -----
    Every run is logged, also with uncommitted changes: it still counts in N. Such runs get ``dirty: true``
    and a warning, since the commit alone cannot reproduce them. For a run that finished, the parquet is
    written before the JSON, so its JSON on disk always has its PnL; a failed run has an ``error`` and no
    ``summary``, and the readers of the log (``load_matrix``, ``judge.check_matrix``) leave it out of the
    matrix. Each record has its own file with a unique name, so parallel runs do not collide (ADR 0007).
    """
    assert kind in KINDS, f"unknown kind {kind}"
    assert status in STATUSES, f"unknown status {status}"
    if status == "failed":
        assert daily is None and error, "a failed run has an error message and no PnL"
        return _write_record(config, data_hash, root, kind, status, {"error": error})
    assert daily is not None and error is None, "a finished run has its daily columns and no error"
    if tuple(daily.columns) != DAILY_COLUMNS:
        raise InvalidPnLError(f"daily columns must be {DAILY_COLUMNS}, got {tuple(daily.columns)}")
    dates = pd.DatetimeIndex(daily.index)
    if not (dates.is_monotonic_increasing and dates.is_unique):
        raise InvalidPnLError("dates must be sorted and unique")
    if daily.isna().any().any():
        raise InvalidPnLError("daily columns have missing values: a day without positions has PnL 0")

    pnl = daily.reset_index(drop=True).assign(date=dates)[["date", *DAILY_COLUMNS]]
    pnl[["n_open", "n_entries"]] = pnl[["n_open", "n_entries"]].astype("int64")
    summary = {
        "n_days": len(pnl),
        "sharpe_gross": sharpe(pnl["pnl_gross"]),
        "sharpe_net": sharpe(pnl["pnl_net"]),
        "max_drawdown_gross": max_drawdown(pnl["pnl_gross"]),
        "max_drawdown_net": max_drawdown(pnl["pnl_net"]),
    }
    return _write_record(config, data_hash, root, kind, status, {"summary": summary}, pnl)


def _write_record(
    config: dict[str, object],
    data_hash: str,
    root: Path,
    kind: str,
    status: str,
    extra: dict[str, object],
    pnl: pd.DataFrame | None = None,
) -> str:
    """Write the parquet (if any) and then the JSON of one record; returns its ``trial_id``."""
    h = config_hash(config)
    now = datetime.now(UTC)
    trial_id = f"{now:%Y%m%dT%H%M%S%fZ}_{h[:12]}"
    dirty = _git("status", "--porcelain", "--untracked-files=no") != ""
    if dirty:
        log.warning("Trial %s logged with uncommitted changes (dirty=true)", trial_id)
    record = {
        "schema_version": SCHEMA_VERSION,
        "trial_id": trial_id,
        "kind": kind,
        "status": status,
        "config": json.loads(canonical_json(config)),
        "config_hash": h,
        "data_hash": data_hash,
        "commit": _git("rev-parse", "HEAD"),
        "dirty": dirty,
        "timestamp_utc": now.isoformat().replace("+00:00", "Z"),
        **extra,
    }
    root.mkdir(parents=True, exist_ok=True)
    if pnl is not None:
        pnl.to_parquet(root / f"{trial_id}.parquet", index=False)
    (root / f"{trial_id}.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    log.info("Logged trial %s (%s)", trial_id, f"{len(pnl)} days" if pnl is not None else status)
    return trial_id


def load_index(root: Path = TRIALS) -> pd.DataFrame:
    """Read every ``<trial_id>.json`` into one row per trial, sorted by time.

    Nested fields become columns: ``config.window``, ``summary.sharpe_net``, ... Trials of schema 1 and 2,
    logged before ``kind`` and ``status`` existed, read as ``kind="trial"``, ``status="ok"``.
    """
    records = [json.loads(p.read_text()) for p in sorted(root.glob("*.json"))]
    for r in records:
        r.setdefault("kind", "trial")
        r.setdefault("status", "ok")
    return pd.json_normalize(records)


def load_matrix(pnl: str = "net", root: Path = TRIALS) -> pd.DataFrame:
    """Daily returns of every trial as a T x N matrix: dates as rows, ``trial_id`` as columns.

    Parameters
    ----------
    pnl : str
        Which PnL: ``"gross"``, ``"net"`` (base cost), ``"net_low"`` or ``"net_high"`` (cost scenarios).
    root : Path
        Folder of the log, ``trials/`` by default.

    Returns
    -------
    pd.DataFrame
        One column per trial in time order; NaN where a trial does not cover a date, and over all dates for
        a trial of schema 1 or 2 asked for a cost scenario it did not record.
    """
    column = f"pnl_{pnl}"
    assert column in DAILY_COLUMNS, f"unknown PnL column {column}"
    cols = {}
    for p in sorted(root.glob("*.parquet")):
        frame = pd.read_parquet(p).set_index("date")
        cols[p.stem] = frame[column] if column in frame else pd.Series(np.nan, frame.index)
    return pd.DataFrame(cols)
