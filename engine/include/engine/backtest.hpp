#pragma once

#include <Eigen/Dense>

#include "engine/inputs.hpp"
#include "engine/signals.hpp"

namespace engine {

// Entry and exit thresholds on the s-score and position size (Avellaneda and Lee, 2010, section 4).
struct TradeParams {
    double s_bo = 1.25;  // buy to open if s < -s_bo
    double s_so = 1.25;  // sell to open if s > s_so
    double s_bc = 0.75;  // close a short if s < s_bc
    double s_sc = 0.50;  // close a long if s > -s_sc
    double lam = 0.02;   // dollars of stock per open position, as a fraction of the reference capital
};

// Daily results. PnL is a return on a reference capital of 1, no compounding.
struct Backtest {
    Eigen::VectorXd pnl_gross;  // lam * sum_i held_i * hedged return_i
    Eigen::VectorXd pnl_net;    // pnl_gross - cost
    Eigen::VectorXd cost;       // lam * sum_i |change in held_i| * spread_i / 2
    Eigen::VectorXi n_long;     // positions held long that day
    Eigen::VectorXi n_short;    // positions held short that day
    Eigen::VectorXi trades;     // stock trades that day (open or close = 1, flip = 2)
};

// Position decided on each row from the s-scores, as a state machine per stock:
// flat -> +1 if s < -s_bo, flat -> -1 if s > s_so, +1 -> flat if s > -s_sc, -1 -> flat if s < s_bc,
// any -> flat if s is NaN (not tradable). A closing row does not also open the other side.
Eigen::MatrixXd positions(const Eigen::MatrixXd& s_score, const TradeParams& trade = TradeParams{});

// Daily PnL of the positions decided from `signals`, held `delay` days later (the delay of the signals).
//
// On day t the book holds the positions of row t - delay. Each earns lam * hedged_return of that row
// (a missing hedged return counts as 0: stock gone, closed at the last price). Every change of position
// pays half the spread of day t on the stock leg; a trade with no spread estimate pays the median spread
// of that day. Same rules as person C's Python baseline (statarb/portfolio.py).
//
// Throws
//   InputError if inputs.spread is empty, or a trade happens on a day without any spread estimate.
Backtest backtest(const Signals& signals, const Inputs& inputs, int delay = 0,
                  const TradeParams& trade = TradeParams{});

}  // namespace engine
