#pragma once

#include <stdexcept>

#include <Eigen/Dense>

#include "engine/csv.hpp"
#include "engine/ou.hpp"

namespace engine {

// Raised when the inputs or the parameters cannot be used.
class InputError : public std::invalid_argument {
public:
    using std::invalid_argument::invalid_argument;
};

// Engine inputs, as read from data/engine/ (format in docs/engine_data.md).
struct Inputs {
    Table returns;      // date x ticker, daily total returns
    Table in_index;     // date x ticker, 1 if in the S&P 500 that day
    Table no_trade;     // date x ticker, 1 on halted or stale days
    Table sector;       // date x ticker, column of the sector ETF in etf_returns (known before the day)
    Table etf_returns;  // date x ETF, daily total returns
};

// Strategy parameters. The defaults are the ETF version of Avellaneda and Lee (2010).
struct Params {
    int window = 60;         // days in each estimation window
    double b_max = kBMax;    // kappa filter: trade only if 0 < b < b_max (kappa > 252 / 30)
    bool center_m = true;    // subtract the cross-sectional mean of m before the s-score (paper, eq. 18)
};

// Rolling estimates, one row per day and one column per ticker; NaN where the stock is not estimated.
struct Signals {
    Eigen::MatrixXd beta;      // loading on the sector ETF
    Eigen::MatrixXd kappa;     // mean-reversion speed (NaN unless 0 < b < 1)
    Eigen::MatrixXd m;         // equilibrium level, not centred (NaN unless 0 < b < 1)
    Eigen::MatrixXd sigma_eq;  // equilibrium std (NaN unless 0 < b < 1)
    Eigen::MatrixXd s_score;   // s-score, centred if params.center_m (NaN unless the window passes the filter)
};

// Rolling regression on the sector ETF and OU fit for every day and stock.
//
// Row t uses the `window` returns of days t-window .. t-1 only (the convention of
// person C's prototype), so nothing from day t or later enters the estimate of row t.
//
// A stock is estimated on day t only if
//   1. it is in the index on day t and has a sector on day t;
//   2. the stock and its sector ETF have a return on all `window` days;
//   3. none of those days is a no-trade day for the stock (its 0 return is not a real price).
// Otherwise its row t is NaN. The first `window` rows are always NaN.
//
// With center_m, the s-score of day t uses m_i minus the mean of m over every stock
// with a defined m on day t (Avellaneda and Lee, 2010, eq. 18):
//   s_i = (X_last - (m_i - mean_j m_j)) / sigma_eq_i
//
// Throws
//   InputError if the tables do not have the same dates, the stock tables the same
//   tickers, or the window is shorter than 5 days.
Signals compute_signals(const Inputs& in, const Params& params = Params{});

}  // namespace engine
