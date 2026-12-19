#include "engine/pca.hpp"

namespace engine {

DailyPca correlation_pca(const Eigen::MatrixXd& X) {
    const auto days = static_cast<double>(X.rows());
    DailyPca out;

    // Standardise: Y = (X - mean) / sigma, sigma with days - 1 degrees of freedom
    const Eigen::RowVectorXd mean = X.colwise().mean();
    Eigen::MatrixXd Y = X.rowwise() - mean;
    out.sigma = (Y.colwise().squaredNorm() / (days - 1)).array().sqrt().transpose();
    Y = Y.array().rowwise() / out.sigma.transpose().array();

    // Correlation matrix and its eigen decomposition (Eigen returns increasing eigenvalues)
    const Eigen::MatrixXd rho = (Y.transpose() * Y) / (days - 1);
    const Eigen::SelfAdjointEigenSolver<Eigen::MatrixXd> solver(rho);
    out.eigenvalues = solver.eigenvalues().reverse();
    out.eigenvectors = solver.eigenvectors().rowwise().reverse();
    return out;
}

DailyPca pca_on_day(const Inputs& in, Eigen::Index t, int window) {
    if (window < 2 || t < window || t >= in.returns.values.rows()) {
        throw InputError("pca_on_day: need window >= 2 and window <= t < number of days");
    }
    const Eigen::Index first = t - window;  // window = rows first .. t-1

    DailyPca out;
    for (Eigen::Index i = 0; i < in.returns.values.cols(); ++i) {
        const bool in_index = in.in_index.values(t, i) == 1.0;
        const bool full = !in.returns.values.col(i).segment(first, window).hasNaN();
        const bool traded = !in.no_trade.values.col(i).segment(first, window).any();
        if (in_index && full && traded) {
            out.members.push_back(i);
        }
    }
    const auto n = static_cast<Eigen::Index>(out.members.size());
    if (n < 2) {
        out.members.clear();
        return out;
    }

    // R: window x N returns of the members
    Eigen::MatrixXd R(window, n);
    for (Eigen::Index j = 0; j < n; ++j) {
        R.col(j) = in.returns.values.col(out.members[static_cast<std::size_t>(j)]).segment(first, window);
    }

    const DailyPca pca = correlation_pca(R);
    out.sigma = pca.sigma;
    out.eigenvalues = pca.eigenvalues;
    out.eigenvectors = pca.eigenvectors;
    return out;
}

}  // namespace engine
