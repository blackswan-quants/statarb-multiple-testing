#include "engine/ou.hpp"

#include <cmath>
#include <limits>

#include "engine/ols.hpp"

namespace engine {

OuFit fit_ou(const Eigen::VectorXd& x, double b_max) {
    const Eigen::Index n = x.size();
    if (n < 5) {
        throw WindowError("fit_ou: need at least 5 points");
    }
    const Eigen::VectorXd x0 = x.head(n - 1);  // X_1 .. X_{n-1}
    const Eigen::VectorXd x1 = x.tail(n - 1);  // X_2 .. X_n
    if (x0.maxCoeff() == x0.minCoeff()) {
        throw WindowError("fit_ou: X is constant, AR(1) not identified");
    }

    Eigen::MatrixXd X(n - 1, 2);
    X.col(0).setOnes();
    X.col(1) = x0;
    const OlsResult fit = ols(X, x1);  // sigma2 = RSS / (n_pairs - 2)

    const double nan = std::numeric_limits<double>::quiet_NaN();
    OuFit ou{fit.beta(0), fit.beta(1), nan, nan, nan, false, nan};
    if (ou.b > 0.0 && ou.b < 1.0) {
        ou.kappa = -kTradingDays * std::log(ou.b);
        ou.m = ou.a / (1.0 - ou.b);
        ou.sigma_eq = std::sqrt(fit.sigma2) / std::sqrt(1.0 - ou.b * ou.b);
    }
    ou.valid = ou.b > 0.0 && ou.b < b_max;
    if (ou.valid) {
        ou.s_score = (x(n - 1) - ou.m) / ou.sigma_eq;
    }
    return ou;
}

OuFit fit_ou_from_residuals(const Eigen::VectorXd& residuals, double b_max) {
    Eigen::VectorXd x(residuals.size());
    double sum = 0.0;
    for (Eigen::Index k = 0; k < residuals.size(); ++k) {
        sum += residuals(k);
        x(k) = sum;
    }
    return fit_ou(x, b_max);
}

}  // namespace engine
