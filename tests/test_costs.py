import numpy as np
import pandas as pd

from statarb.costs import PAPER, daily_costs, daily_volume, execution_time, volatility
from statarb.signals import EngineData

HALF_SPREAD = {**PAPER, "spread": "abdi_ranaldo"}  # estimated half spread only
# Linear impact in spread units (Almgren and Chriss, 2000, section 3.4): 1% of the daily volume costs a spread
SPREAD_UNITS = {**HALF_SPREAD, "impact": "spread", "impact_eta": 1, "impact_exp": 1}


def data_for(n_days: int, n_stocks: int, n_etfs: int = 1) -> EngineData:
    """Returns of +-1% (1% volatility), spread 20 bps, 50 M$ a day for every stock."""
    dates = pd.bdate_range("2020-01-01", periods=n_days)
    tickers = [f"S{i}" for i in range(n_stocks)]
    sign = np.where(np.arange(n_days) % 2 == 0, 1.0, -1.0)[:, None]
    r = pd.DataFrame(0.01 * sign * np.ones((n_days, n_stocks)), dates, tickers)
    return EngineData(
        returns=r,
        in_index=0 * r + 1,
        no_trade=0 * r,
        sector=0 * r,
        spread=0 * r + 0.002,
        dollar_volume=0 * r + 5e7,
        etf_returns=pd.DataFrame(0.0, dates, [f"E{k}" for k in range(n_etfs)]),
    )


def test_almgren_chriss_cost_by_hand() -> None:
    data = data_for(80, 2)
    data.spread.iloc[:, 1] = 0.0  # the estimator says zero: no spread and no impact
    held = np.zeros((80, 2))
    held[70:75, :] = -1  # short both stocks on days 70-74
    etf = np.zeros((80, 1))
    etf[70:75, 0] = 1.6  # their hedge: long 0.8 $ of the ETF per $ of stock
    lam = 0.02
    c = daily_costs(held, etf, data, lam, SPREAD_UNITS)
    # 0.02 * 100 M$ = 2 M$ traded against 50 M$ a day: 4% of the daily volume costs 4 spreads (linear)
    assert np.allclose(c["impact"].iloc[[70, 75]], lam * 4 * 0.002)
    assert np.allclose(c["spread"].iloc[[70, 75]], lam * 0.001)
    assert c["impact"].drop(c.index[[70, 75]]).eq(0).all() and c[["etf", "borrow"]].eq(0).all().all()
    # impact grows with the size of the trade: linear, or less than linear with the concave exponent
    big = daily_costs(held, etf, data, lam, {**SPREAD_UNITS, "capital": 10 * SPREAD_UNITS["capital"]})
    assert np.isclose(big["impact"].iloc[70] / c["impact"].iloc[70], 10)
    concave = daily_costs(held, etf, data, lam, {**SPREAD_UNITS, "impact_exp": 0.6})
    assert np.isclose(concave["impact"].iloc[70], lam * 4**0.6 * 0.002)
    # scaled on volatility instead: 0.1 sigma at 1% of the daily volume
    on_vol_model = {**SPREAD_UNITS, "impact": "vol", "impact_eta": 0.1, "vol_days": 60}
    on_vol = daily_costs(held, etf, data, lam, on_vol_model)
    vol = volatility(data.returns, 60).iloc[70, 0]
    assert np.isclose(vol, 0.01, rtol=0.01) and np.isclose(on_vol["impact"].iloc[70], 2 * lam * 0.1 * vol * 4)
    assert daily_costs(held, etf, data, lam, HALF_SPREAD)["impact"].eq(0).all()


def test_etf_leg_and_borrow_by_hand() -> None:
    data = data_for(80, 1)
    held = np.zeros((80, 1))
    held[70:75, 0] = -1
    etf = np.zeros((80, 1))
    etf[70:75, 0] = 0.8
    c = daily_costs(held, etf, data, 0.02, {**HALF_SPREAD, "etf_bps": 2, "borrow_bps": 25})
    assert np.allclose(c["etf"].iloc[[70, 75]], 0.02 * 0.8 * 2e-4)
    # the short stock pays the fee while held; the long ETF pays nothing
    assert np.allclose(c["borrow"].iloc[70:75], 0.02 * 25e-4 / 252) and c["borrow"].iloc[75] == 0


def test_trade_without_volume_uses_the_median_of_the_day() -> None:
    data = data_for(80, 3)
    volume = data.dollar_volume.copy()
    volume.iloc[:, 0] = np.nan
    volume.iloc[:, 1] = 2e7
    held = np.zeros((80, 3))
    held[70:, 0] = 1
    gaps = EngineData(**{**data.__dict__, "dollar_volume": volume})
    c = daily_costs(held, np.zeros((80, 1)), gaps, 0.02, SPREAD_UNITS)
    ref = daily_costs(held, np.zeros((80, 1)), data, 0.02, SPREAD_UNITS)  # every stock 50 M$
    assert np.isclose(c["impact"].iloc[70] / ref["impact"].iloc[70], 5e7 / np.median([2e7, 5e7]))


def test_daily_volume_is_the_median_known_before_the_day() -> None:
    v = pd.DataFrame({"S": [1.0, 2.0, 3.0, 40.0, 100.0]})
    assert np.isclose(daily_volume(v, 4).iloc[4, 0], 2.5) and np.isnan(daily_volume(v, 4).iloc[1, 0])


def test_execution_time_of_the_almgren_chriss_example() -> None:
    # Almgren and Chriss (2000), section 3.4: 50 $ share, 5 M shares a day, 30% annual volatility,
    # spread 1/8 $, 1% of the daily volume costs one spread, lambda 1e-6: kappa "about 0.6/day"
    theta = execution_time(np.array([50 * 5e6]), np.array([0.3 / np.sqrt(250)]), np.array([0.125 / 50]))
    assert np.isclose(1 / theta[0], 0.6, rtol=0.01)
