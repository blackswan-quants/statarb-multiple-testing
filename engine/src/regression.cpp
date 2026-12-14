#include "engine/regression.hpp"

#include "engine/ols.hpp"

namespace engine {

MultiFactorRegression regress_on_factors(const Eigen::VectorXd& stock, const Eigen::MatrixXd& factors) {
    // Design matrix [1, F]: the column of ones gives the intercept alpha.
    Eigen::MatrixXd X(factors.rows(), factors.cols() + 1);
    X.col(0).setOnes();
    X.rightCols(factors.cols()) = factors;

    const OlsResult fit = ols(X, stock);
    return MultiFactorRegression{fit.beta(0), fit.beta.tail(factors.cols()), fit.residuals};
}

FactorRegression regress_on_factor(const Eigen::VectorXd& stock, const Eigen::VectorXd& factor) {
    const MultiFactorRegression fit = regress_on_factors(stock, factor);
    return FactorRegression{fit.alpha, fit.beta(0), fit.residuals};
}

}  // namespace engine