#pragma once

#include <Eigen/Dense>

namespace engine {

// How many principal components to keep as factors.
enum class FactorRule {
    MarchenkoPastur,  // eigenvalues above the pure-noise edge (project's choice)
    Fixed,            // a fixed number (paper: 15)
    Variance,         // the fewest that explain a share of the variance (paper: 55%)
};

struct FactorChoice {
    FactorRule rule = FactorRule::MarchenkoPastur;
    int fixed = 15;          // used by FactorRule::Fixed
    double variance = 0.55;  // used by FactorRule::Variance, share of the trace
};

// Upper edge of the Marchenko-Pastur law for the correlation matrix of n independent series
// observed on m days: lambda_plus = (1 + sqrt(n / m))^2. Eigenvalues below it are compatible with noise.
double mp_upper_edge(Eigen::Index n, int m);

// Number of factors for one day.
//
// Parameters
//   eigenvalues : eigenvalues of the correlation matrix, largest first (they sum to N).
//   window      : days used for the correlation (M).
//   choice      : rule and its parameter.
//
// Returns
//   MarchenkoPastur: number of eigenvalues above mp_upper_edge(N, window);
//   Fixed: min(fixed, N);
//   Variance: smallest k with lambda_1 + ... + lambda_k >= variance * N.
int n_factors(const Eigen::VectorXd& eigenvalues, int window, const FactorChoice& choice = FactorChoice{});

}  // namespace engine
