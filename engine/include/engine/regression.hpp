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

// Output of the regression of a stock on several factors over one window.
struct MultiFactorRegression {
    double alpha;                // intercept
    Eigen::VectorXd beta;        // one loading per factor
    Eigen::VectorXd residuals;   // stock - alpha - factors * beta, one per day of the window
};

// Regress the stock returns on k factors over one window, with intercept:
//   R_stock(s) = alpha + sum_j beta_j F_j(s) + eps(s)
//
// Parameters
//   stock   : stock returns over the window (oldest first), no NaN.
//   factors : window x k factor returns on the same days, no NaN; k may be 0 (intercept only).
//
// Returns
//   MultiFactorRegression with alpha, the k loadings and the residuals (they sum to zero).
//
// Throws
//   DimensionError (from ols) if the sizes differ or the window has no more days than k + 1.
MultiFactorRegression regress_on_factors(const Eigen::VectorXd& stock, const Eigen::MatrixXd& factors);

}  // namespace engine