import numpy as np
import pandas as pd

from statarb.review import third_source


def test_third_source_picks_the_agreeing_source() -> None:
    days = pd.bdate_range("2010-03-01", periods=4)
    flagged = pd.DataFrame(
        {
            "date": days,
            "ticker": ["A", "B", "C", "D"],
            "ret_a": [0.05, 0.05, 0.05, 0.05],  # tiingo
            "ret_b": [0.00, 0.00, 0.00, 0.00],  # wiki
        }
    )
    sp = pd.DataFrame(
        {
            "date": [days[0], days[1], days[2], days[3]],
            "ticker": ["A", "B", "C", "D"],
            "source": ["sp500data:yahoo", "sp500data:crsp", "sp500data:yahoo", "sp500data:tiingo"],
            "ret": [0.049, 0.002, 0.10, 0.05],
        }
    )
    out = third_source(flagged, sp)
    assert list(out["agrees"]) == ["tiingo", "wiki", "neither", "missing"]  # D: Tiingo cannot confirm itself
    assert np.isclose(out["ret_sp"][0], 0.049) and np.isnan(out["ret_sp"][3])
