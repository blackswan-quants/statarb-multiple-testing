#pragma once

#include <vector>

#include <Eigen/Dense>

#include "engine/inputs.hpp"

namespace engine {

// Days in the correlation window: one year, as in Avellaneda and Lee (2010), section 2.1.
constexpr int kPcaWindow = 252;

// Principal components of the correlation matrix of one day.
struct DailyPca {
    std::vector<Eigen::Index> members;  // columns of in.returns that enter the PCA, in increasing order
    Eigen::VectorXd sigma;              // standard deviation of each member's returns over the window
    Eigen::VectorXd eigenvalues;        // N eigenvalues, largest first (they sum to N)
    Eigen::MatrixXd eigenvectors;       // N x N, column j is the eigenvector of eigenvalues(j), unit norm
};

// PCA of the correlation matrix of the columns of X (days x series, no NaN, at least 2 days).
// Columns are standardised, Y = (X - mean) / sigma with sigma over days - 1, and rho = Y'Y / (days - 1).
// Returns DailyPca with members empty (the caller knows which series the columns are).
DailyPca correlation_pca(const Eigen::MatrixXd& X);

// PCA of the correlation matrix of the returns of days t-window .. t-1 (paper, eq. 8).
//
// A stock enters if it is in the index on day t, has a return on every day of the window and no
// no-trade day in it. Returns are standardised, Y = (R - mean) / sigma with sigma over window - 1,
// and the correlation is rho = Y'Y / (window - 1).
//
// Parameters
//   in     : engine inputs.
//   t      : row of the trading day; nothing from row t on is used.
//   window : days in the correlation window (paper: 252).
//
// Returns
//   DailyPca; members is empty if fewer than two stocks qualify.
//
// Throws
//   InputError if t < window or t is past the last row.
DailyPca pca_on_day(const Inputs& in, Eigen::Index t, int window = kPcaWindow);

}  // namespace engine
