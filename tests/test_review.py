import numpy as np
import pandas as pd

from statarb.review import jump_witnesses, third_source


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


def test_jump_witnesses_groups_each_jump() -> None:
    days = pd.bdate_range("2008-09-15", periods=5)
    tickers = ["F", "G", "H", "K", "L"]
    jumps = pd.DataFrame(
        {
            "date": days,
            "ticker": tickers,
            "ret": 0.5,
            "source": ["fix", "tiingo", "tiingo", "tiingo", "tiingo"],
        }
    )
    wiki = pd.DataFrame({"date": days[[1, 3]], "ticker": ["G", "K"], "ret": [0.495, 0.0]})
    sp = pd.DataFrame(
        {
            "date": days[[2, 4]],
            "ticker": ["H", "L"],
            "source": ["sp500data:tiingo", "sp500data:yahoo"],  # H: a copy of Tiingo is no witness
            "ret": [0.5, 0.502],
            "close": [1.0, 1.0],
        }
    )
    out = jump_witnesses(jumps, wiki, sp)
    assert list(out["group"]) == ["fixed", "confirmed", "no_witness", "disputed", "confirmed"]
