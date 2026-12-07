#pragma once

#include <Eigen/Dense>

namespace engine {

// Output of the regression of a stock on its sector factor over one window.
struct FactorRegression {
    double alpha;                // intercept
    double beta;                 // loading on the factor
    Eigen::VectorXd residuals;   // stock - alpha - beta * factor, one per day of the window
};

// Regress the stock returns on the factor returns over one window, with intercept:
//   R_stock(s) = alpha + beta * R_factor(s) + eps(s)
//
// Parameters
//   stock  : stock returns over the window (oldest first), no NaN.
//   factor : factor (sector ETF) returns on the same days, no NaN.
//
// Returns
//   FactorRegression with alpha, beta and the residuals (they sum to zero).
//
// Throws
//   DimensionError (from ols) if the sizes differ or the window has fewer than 3 days.
FactorRegression regress_on_factor(const Eigen::VectorXd& stock, const Eigen::VectorXd& factor);

}  // namespace engine