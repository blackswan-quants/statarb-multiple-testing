import numpy as np
import pandas as pd

from statarb.returns import apply_return_fixes, total_return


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
