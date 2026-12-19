#pragma once

#include <Eigen/Dense>

#include "engine/inputs.hpp"
#include "engine/signals.hpp"

namespace engine {

// Trading costs (person C's model, statarb/costs.py and docs/costs.md). The defaults are its BASE: half the
// estimated spread plus the Almgren-Chriss (2000) impact, one spread for each 1% of the daily volume traded.
struct CostModel {
    double spread_bps = -1.0;    // < 0: half the Abdi-Ranaldo spread of inputs.spread; >= 0: fixed bps per trade
    double impact_eta = 1.0;     // multiple of the impact rule; 0 = no impact (the week 2 cost)
    double impact_exp = 1.0;     // exponent of the participation; 1 = linear (Almgren-Chriss eq. 7)
    bool impact_on_vol = false;  // scale of the impact: the stock's spread (false) or its daily volatility (true)
    int vol_days = 60;           // days of the volatility, if impact_on_vol
    double capital = 1e8;        // reference capital in dollars: a position is lam * capital dollars
    bool volume_median = true;   // daily dollar volume: median (true) or mean (false) of the previous days
    int volume_days = 20;        // days before the trade for the daily volume
    double etf_bps = 0.0;        // hedge trading cost, bps of each dollar of factor traded
    double borrow_bps = 0.0;     // borrow fee, bps a year of the stocks and ETFs held short
};

// The week 2 cost: half the spread, no impact.
inline CostModel half_spread_cost() {
    CostModel c;
    c.impact_eta = 0.0;
    return c;
}

// Entry and exit thresholds on the s-score, position size and costs (Avellaneda and Lee, 2010, section 4).
struct TradeParams {
    double s_bo = 1.25;  // buy to open if s < -s_bo
    double s_so = 1.25;  // sell to open if s > s_so
    double s_bc = 0.75;  // close a short if s < s_bc
    double s_sc = 0.50;  // close a long if s > -s_sc
    double lam = 0.02;   // dollars of stock per open position, as a fraction of the reference capital
    CostModel cost;      // BASE by default
};

// Daily results. PnL is a return on a reference capital of 1, no compounding.
struct Backtest {
    Eigen::VectorXd pnl_gross;    // lam * sum_i held_i * hedged return_i
    Eigen::VectorXd pnl_net;      // pnl_gross - cost
    Eigen::VectorXd cost;         // spread_cost + impact_cost + etf_cost + borrow_cost
    Eigen::VectorXd spread_cost;  // lam * sum_i |change in held_i| * half spread_i
    Eigen::VectorXd impact_cost;  // lam * sum_i |change in held_i| * impact per dollar_i
    Eigen::VectorXd etf_cost;     // lam * sum_k |change in the net position in factor k| * etf_bps
    Eigen::VectorXd borrow_cost;  // lam * (stocks held short + net short ETFs) * borrow_bps / 252
    Eigen::VectorXi n_long;       // positions held long that day
    Eigen::VectorXi n_short;      // positions held short that day
    Eigen::VectorXi trades;       // stock trades that day (open or close = 1, flip = 2)
};

// Position decided on each row from the s-scores, as a state machine per stock:
// flat -> +1 if s < -s_bo, flat -> -1 if s > s_so, +1 -> flat if s > -s_sc, -1 -> flat if s < s_bc,
// any -> flat if s is NaN (not tradable). A closing row does not also open the other side.
Eigen::MatrixXd positions(const Eigen::MatrixXd& s_score, const TradeParams& trade = TradeParams{});

// Daily dollar volume known before each day: median (or mean) of the non-NaN values of rows t-days .. t-1,
// with at least days / 2 of them; 0 or fewer values give NaN. Same as costs.daily_volume.
Eigen::MatrixXd daily_volume(const Eigen::MatrixXd& dollar_volume, int days, bool median = true);

// Daily volatility known before each day: standard deviation (n - 1) of the non-NaN returns of rows
// t-days .. t-1, with at least days / 2 of them. Same as costs.volatility.
Eigen::MatrixXd rolling_volatility(const Eigen::MatrixXd& returns, int days);

// Daily PnL of the positions decided from `signals`, held `delay` days later (the delay of the signals).
//
// On day t the book holds the positions of row t - delay. Each earns lam * hedged_return of that row
// (a missing hedged return counts as 0: stock gone, closed at the last price).
//
// A trade of |change| positions in a stock costs, per dollar traded,
//   spread / 2 + impact_eta * scale * (lam * capital * |change| / volume / 1%) ^ impact_exp,
// with spread, scale (spread or volatility) and volume of day t; a trade with no value takes the median of
// that day. Same rules as person C's Python baseline (statarb/portfolio.py and statarb/costs.py).
//
// Throws
//   InputError if inputs.spread is empty, dollar_volume is needed and empty, etf_bps or borrow_bps are not
//   0, or a trade happens on a day without any value of what it needs.
Backtest backtest(const Signals& signals, const Inputs& inputs, int delay = 0,
                  const TradeParams& trade = TradeParams{});

}  // namespace engine
