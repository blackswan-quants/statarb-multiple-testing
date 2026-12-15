#pragma once

#include <stdexcept>

#include <Eigen/Dense>

namespace engine {

// Trading days per year, used to annualise the mean-reversion speed.
constexpr double kTradingDays = 252.0;

// Filter on the AR(1) coefficient: b < kBMax <=> kappa > 252 / 30, i.e. mean
// reversion faster than half of a 60-day window (Avellaneda and Lee, 2010).
constexpr double kBMax = 0.9672;

// Raised when a window cannot be used for the AR(1) fit (too short or constant).
class WindowError : public std::invalid_argument {
public:
    using std::invalid_argument::invalid_argument;
};

// Daily OU parameters estimated from one window, with the s-score of its last day.
struct OuFit {
    double a;         // AR(1) intercept
    double b;         // AR(1) slope
    double kappa;     // mean-reversion speed, -252 ln b; NaN unless 0 < b < 1
    double m;         // equilibrium level, a / (1 - b); NaN unless 0 < b < 1
    double sigma_eq;  // equilibrium std, sigma_zeta / sqrt(1 - b^2); NaN unless 0 < b < 1
    bool valid;       // 0 < b < b_max: the stock can be traded on this window
    double s_score;   // (X_last - m) / sigma_eq; NaN unless valid
};

// Fit X(k+1) = a + b X(k) + zeta(k+1) by OLS on the pairs (X[0..n-2], X[1..n-1]).
//
// Parameters
//   x     : cumulated residuals X_1..X_n of one window (n = 60 gives 59 pairs).
//   b_max : filter, the window is valid if 0 < b < b_max (default: the paper's 0.9672).
//
// Returns
//   OuFit; see the field comments for when each value is defined.
//
// Throws
//   WindowError if x has fewer than 5 points or X[0..n-2] is constant.
//
// Notes
//   sigma_zeta uses n_pairs - 2 degrees of freedom (two estimated parameters).
//   On 60-point windows b is biased downward, so kappa is biased upward.
OuFit fit_ou(const Eigen::VectorXd& x, double b_max = kBMax);

// Cumulate the residuals of one regression window, X_k = sum_{j<=k} eps_j, and fit the OU process.
OuFit fit_ou_from_residuals(const Eigen::VectorXd& residuals, double b_max = kBMax);

}  // namespace engine
