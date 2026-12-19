import numpy as np
import pandas as pd

from statarb.review import third_source


def test_third_source_picks_the_agreeing_source() -> None:
    days = pd.bdate_range("2010-03-01", periods=5)
    flagged = pd.DataFrame(
        {
            "date": days,
            "ticker": ["A", "B", "C", "D", "E"],
            "ret_a": [0.05, 0.05, 0.05, 0.05, 0.0],  # tiingo
            "ret_b": [0.00, 0.00, 0.00, 0.00, -0.33],  # wiki
            "close_a": [10.5, 10.5, 10.5, 10.5, 5.79],
            "close_b": [10.0, 10.0, 10.0, 10.0, 3.90],
        }
    )
    sp = pd.DataFrame(
        {
            "date": days,
            "ticker": ["A", "B", "C", "D", "E"],
            "source": [
                "sp500data:yahoo",
                "sp500data:crsp",
                "sp500data:yahoo",
                "sp500data:tiingo",
                "sp500data:archive-patch",
            ],
            "ret": [0.049, 0.002, 0.10, 0.05, np.nan],  # a one-day patch has a close but no return
            "close": [10.49, 10.02, 11.0, 10.5, 3.90],
        }
    )
    out = third_source(flagged, sp)
    # D: Tiingo cannot confirm itself; E: the patch close sides with WIKI
    assert list(out["agrees"]) == ["tiingo", "wiki", "neither", "missing", "wiki"]
    assert np.isclose(out["ret_sp"][0], 0.049) and np.isnan(out["ret_sp"][3])
