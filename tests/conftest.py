from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from statarb.signals import EngineData


def _make_data(n_days: int = 130, n_stocks: int = 4, kappa: float = 40.0, seed: int = 0) -> EngineData:
    """Synthetic engine inputs: stock = 0.9 * ETF + increments of an OU residual (sigma_eq 3%), 2 ETFs."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-01", periods=n_days)
    tickers = [f"S{i}" for i in range(n_stocks)]
    etf = rng.normal(0, 0.01, (n_days, 2))
    b = np.exp(-kappa / 252)
    x = np.empty((n_days + 1, n_stocks))
    x[0] = rng.normal(0, 0.03, n_stocks)
    for t in range(n_days):
        x[t + 1] = b * x[t] + rng.normal(0, 0.03 * np.sqrt(1 - b * b), n_stocks)
    sector = np.tile(np.arange(n_stocks) % 2, (n_days, 1)).astype(float)
    ret = 0.9 * etf[:, sector[0].astype(int)] + np.diff(x, axis=0)

    def frame(a: np.ndarray, cols: list[str] = tickers) -> pd.DataFrame:
        return pd.DataFrame(a, dates, cols)

    return EngineData(
        returns=frame(ret),
        in_index=frame(np.ones((n_days, n_stocks))),
        no_trade=frame(np.zeros((n_days, n_stocks))),
        sector=frame(sector),
        spread=frame(np.full((n_days, n_stocks), 0.001)),
        dollar_volume=frame(np.full((n_days, n_stocks), 1e8)),
        etf_returns=frame(etf, ["XLA", "XLB"]),
    )


@pytest.fixture
def make_data() -> Callable[..., EngineData]:
    return _make_data


def write_engine_folder(data: EngineData, folder: Path) -> Path:
    """Write the inputs as the CSV files of ``statarb.export``, plus a zero ``rf.csv``, for the C++ engine."""
    tables = {name: getattr(data, name) for name in EngineData.__dataclass_fields__}
    tables["rf"] = pd.DataFrame({"rf": 0.0}, index=data.returns.index)
    for name, df in tables.items():
        df.to_csv(
            folder / f"{name}.csv",
            index_label="date",
            date_format="%Y-%m-%d",
            float_format="%.10g",
            na_rep="nan",
        )
    return folder


def pnl_daily(gross: pd.Series, net: pd.Series | None = None) -> pd.DataFrame:
    """Daily columns of the trial log for a synthetic PnL: no trading, so no cost and no positions."""
    net = gross if net is None else net
    zero = 0 * gross
    return pd.DataFrame(
        {
            "pnl_gross": gross,
            "pnl_net": net,
            "turnover": zero,
            "cost": gross - net,
            "pnl_net_low": net,
            "pnl_net_high": net,
            "n_open": zero.astype(int),
            "n_entries": zero.astype(int),
        }
    )
