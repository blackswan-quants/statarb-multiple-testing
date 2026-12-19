import numpy as np
import pandas as pd

from statarb.returns import apply_distributions, apply_return_fixes, total_return


def test_split_dividend_and_source_switch() -> None:
    df = pd.DataFrame(
        {
            "date": pd.bdate_range("2020-08-27", periods=5),
            "ticker": "AAPL",
            "source": ["wiki", "wiki", "wiki", "wiki", "yahoo"],
            "symbol": "AAPL",
            "close": [500.0, 505.0, 126.25, 125.0, 30.0],
            "div_cash": [0.0, 0.0, 0.0, 1.25, 0.0],
            "split_factor": [1.0, 1.0, 4.0, 1.0, 1.0],
        }
    )
    r = total_return(df)
    assert np.isnan(r[0]) and np.isnan(r[4])  # first row of each source series
    assert np.isclose(r[1], 0.01)
    assert np.isclose(r[2], 0.0)  # 4:1 split: 126.25 * 4 / 505 - 1
    assert np.isclose(r[3], 0.0)  # (125 + 1.25) / 126.25 - 1


def test_no_return_across_index_stints() -> None:
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2013-06-28", "2013-07-01", "2018-07-02", "2018-07-03"]),
            "ticker": "TMUS",
            "source": "tiingo",
            "symbol": "TMUS",
            "close": [20.0, 20.2, 63.0, 63.63],
            "div_cash": 0.0,
            "split_factor": 1.0,
        }
    )
    r = total_return(df)
    assert np.isclose(r[1], 0.01) and np.isclose(r[3], 0.01)
    assert np.isnan(r[2])  # five years out of the index are not a daily return


def test_return_fixes_replace_and_nan() -> None:
    r = pd.DataFrame(
        {
            "date": pd.bdate_range("2008-03-03", periods=3),
            "ticker": "XYZ",
            "ret": [0.01, 0.55, -0.40],
            "source": "tiingo",
            "no_trade": [False, True, True],
        }
    )
    fixes = pd.DataFrame(
        {
            "ticker": ["XYZ", "XYZ"],
            "date": pd.to_datetime(["2008-03-04", "2008-03-05"]),
            "ret": [0.02, np.nan],
            "action": ["replace", "nan"],
        }
    )
    out = apply_return_fixes(r, fixes)
    assert len(out) == 3 and out["ret"][0] == 0.01  # untouched row stays
    assert out["ret"][1] == 0.02 and out["source"][1] == "fix"
    assert np.isnan(out["ret"][2]) and out["source"][2] == "fix"
    assert not out["no_trade"][1] and out["no_trade"][2]  # a proven price means the stock traded


def _book(ret: list[float]) -> pd.DataFrame:
    days = pd.bdate_range("2015-07-16", periods=len(ret))
    return pd.DataFrame({"date": days, "ticker": "PAR", "ret": ret, "source": "tiingo", "no_trade": False})


def _prices(rows: dict[str, list[float]]) -> pd.DataFrame:
    days = pd.bdate_range("2015-07-16", periods=2)
    return pd.concat(
        [pd.DataFrame({"date": days, "ticker": t, "close": c}) for t, c in rows.items()], ignore_index=True
    )


def _events(rows: list[tuple[float, float, str, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        [("PAR", pd.Timestamp("2015-07-17"), k, cash, s, ratio, "8-K") for k, cash, s, ratio in rows],
        columns=["ticker", "date", "k", "cash", "spinco", "ratio", "evidence"],
    )


def test_spin_off_counts_the_spinco_shares() -> None:
    # parent 100 -> 80 on the ex-date, half a SPIN share per share closes at 30: (80 + 0.5 * 30) / 100 - 1
    prices = _prices({"PAR": [100.0, 80.0], "SPIN": [np.nan, 30.0]})
    out = apply_distributions(_book([0.01, -0.20]), prices, _events([(1, 0, "SPIN", 0.5)]))
    assert np.isclose(out["ret"].iloc[1], -0.05) and out["source"].iloc[1] == "distribution"
    assert np.isclose(out["ret"].iloc[0], 0.01)


def test_exchange_ratio_and_cash_on_the_same_day() -> None:
    # 0.5 new parent share at 120, 10 $ cash and one NEW share at 20 per old share closing at 100
    prices = _prices({"PAR": [100.0, 120.0], "NEW": [np.nan, 20.0]})
    out = apply_distributions(_book([0.0, 0.2]), prices, _events([(0.5, 10, "NEW", 1)]))
    assert np.isclose(out["ret"].iloc[1], -0.10)


def test_spinco_without_a_price_leaves_no_return() -> None:
    # Tiingo's when-issued cash is wrong and the spinco is not in our prices: error proven, no reliable value
    events = _events([(1, 0, "GONE", 0.2)])
    out = apply_distributions(_book([0.0, -0.2]), _prices({"PAR": [100.0, 80.0]}), events)
    assert np.isnan(out["ret"].iloc[1]) and out["source"].iloc[1] == "distribution"


def test_two_spincos_on_the_same_day() -> None:
    # (70 + 0.25 * 40 + 1/3 * 30) / 100 - 1
    prices = _prices({"PAR": [100.0, 70.0], "A": [np.nan, 40.0], "B": [np.nan, 30.0]})
    out = apply_distributions(_book([0.0, -0.3]), prices, _events([(1, 0, "A", 0.25), (1, 0, "B", 1 / 3)]))
    assert np.isclose(out["ret"].iloc[1], -0.10)


def test_exchange_and_cash_without_a_spinco() -> None:
    # merger: 0.7 new share at 120 plus 20 $ per old share closing at 100, nothing else distributed
    events = _events([(0.7, 20, "", 0)]).assign(spinco=np.nan, ratio=np.nan)
    out = apply_distributions(_book([0.0, 0.2]), _prices({"PAR": [100.0, 120.0]}), events)
    assert np.isclose(out["ret"].iloc[1], 0.04)
