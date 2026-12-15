#include "engine/regression.hpp"

#include "engine/ols.hpp"

namespace engine {

FactorRegression regress_on_factor(const Eigen::VectorXd& stock, const Eigen::VectorXd& factor) {
    // Design matrix [1, factor]: the column of ones gives the intercept alpha.
    Eigen::MatrixXd X(factor.size(), 2);
    X.col(0).setOnes();
    X.col(1) = factor;

    const OlsResult fit = ols(X, stock);
    return FactorRegression{fit.beta(0), fit.beta(1), fit.residuals};
}

}  // namespace engine