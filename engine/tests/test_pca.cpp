#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <cmath>
#include <limits>
#include <random>
#include <string>
#include <vector>

#include "engine/pca.hpp"

using Catch::Matchers::WithinAbs;

namespace {

constexpr int kDays = 120;
constexpr int kStocks = 6;
constexpr int kWindow = 100;

engine::Table make_table(int n_cols, double fill) {
    engine::Table t;
    for (int d = 0; d < kDays; ++d) {
        t.dates.push_back("day" + std::to_string(d));
    }
    for (int j = 0; j < n_cols; ++j) {
        t.columns.push_back("C" + std::to_string(j));
    }
    t.values = Eigen::MatrixXd::Constant(kDays, n_cols, fill);
    return t;
}

// Six stocks in the index every day: a common market factor plus noise, different volatilities.
engine::Inputs make_inputs() {
    engine::Inputs in{make_table(kStocks, 0.0), make_table(kStocks, 1.0), make_table(kStocks, 0.0),
                      make_table(kStocks, 0.0), make_table(1, 0.0)};
    std::mt19937 rng(11);
    std::normal_distribution<double> z(0.0, 1.0);
    for (int d = 0; d < kDays; ++d) {
        const double market = 0.01 * z(rng);
        for (int i = 0; i < kStocks; ++i) {
            in.returns.values(d, i) = (1.0 + 0.2 * i) * (market + 0.008 * z(rng));
        }
    }
    return in;
}

// Correlation matrix of columns `cols` over rows first .. first+window-1, computed directly.
Eigen::MatrixXd direct_correlation(const Eigen::MatrixXd& r, const std::vector<Eigen::Index>& cols, int first) {
    const auto n = static_cast<Eigen::Index>(cols.size());
    Eigen::MatrixXd c(n, n);
    for (Eigen::Index a = 0; a < n; ++a) {
        for (Eigen::Index b = 0; b < n; ++b) {
            const Eigen::VectorXd x = r.col(cols[static_cast<std::size_t>(a)]).segment(first, kWindow);
            const Eigen::VectorXd y = r.col(cols[static_cast<std::size_t>(b)]).segment(first, kWindow);
            const Eigen::VectorXd dx = x.array() - x.mean();
            const Eigen::VectorXd dy = y.array() - y.mean();
            c(a, b) = dx.dot(dy) / std::sqrt(dx.squaredNorm() * dy.squaredNorm());
        }
    }
    return c;
}

}  // namespace

TEST_CASE("pca_on_day decomposes the correlation of days t-window .. t-1", "[pca]") {
    const engine::Inputs in = make_inputs();
    const int t = 110;
    const engine::DailyPca p = engine::pca_on_day(in, t, kWindow);

    REQUIRE(p.members.size() == kStocks);
    const Eigen::MatrixXd rho = direct_correlation(in.returns.values, p.members, t - kWindow);

    // V diag(lambda) V' rebuilds the correlation; V is orthonormal; eigenvalues sorted and summing to N
    const Eigen::MatrixXd rebuilt = p.eigenvectors * p.eigenvalues.asDiagonal() * p.eigenvectors.transpose();
    REQUIRE((rebuilt - rho).cwiseAbs().maxCoeff() < 1e-10);
    REQUIRE((p.eigenvectors.transpose() * p.eigenvectors - Eigen::MatrixXd::Identity(kStocks, kStocks))
                .cwiseAbs()
                .maxCoeff() < 1e-10);
    for (Eigen::Index j = 1; j < p.eigenvalues.size(); ++j) {
        REQUIRE(p.eigenvalues(j - 1) >= p.eigenvalues(j));
    }
    REQUIRE_THAT(p.eigenvalues.sum(), WithinAbs(kStocks, 1e-10));

    // One common factor: the first eigenvalue stands out and its eigenvector has one sign
    REQUIRE(p.eigenvalues(0) > 3.0);
    REQUIRE(((p.eigenvectors.col(0).array() > 0).all() || (p.eigenvectors.col(0).array() < 0).all()));

    // sigma is the sample standard deviation (window - 1)
    const Eigen::VectorXd x = in.returns.values.col(2).segment(t - kWindow, kWindow);
    const double sd = std::sqrt((x.array() - x.mean()).square().sum() / (kWindow - 1));
    REQUIRE_THAT(p.sigma(2), WithinAbs(sd, 1e-15));
}

TEST_CASE("no look-ahead: day t and later do not enter the PCA of day t", "[pca]") {
    engine::Inputs in = make_inputs();
    const int t = 110;
    const engine::DailyPca before = engine::pca_on_day(in, t, kWindow);
    for (int d = t; d < kDays; ++d) {
        in.returns.values.row(d).array() += 0.3;
    }
    const engine::DailyPca after = engine::pca_on_day(in, t, kWindow);
    REQUIRE(after.eigenvalues == before.eigenvalues);
    REQUIRE(after.sigma == before.sigma);

    in.returns.values(t - 1, 0) += 0.3;  // the last day of the window does enter
    REQUIRE(engine::pca_on_day(in, t, kWindow).eigenvalues != before.eigenvalues);
}

TEST_CASE("pca_on_day keeps only stocks in the index with a full window", "[pca]") {
    engine::Inputs in = make_inputs();
    const int t = 110;
    in.in_index.values(t, 1) = 0.0;                                       // out of the index on day t
    in.returns.values(t - 50, 3) = std::numeric_limits<double>::quiet_NaN();  // gap in the window
    in.no_trade.values(t - 5, 4) = 1.0;                                   // halted in the window
    in.returns.values(t, 5) = std::numeric_limits<double>::quiet_NaN();   // gap on day t: not in the window

    const engine::DailyPca p = engine::pca_on_day(in, t, kWindow);
    REQUIRE(p.members == std::vector<Eigen::Index>{0, 2, 5});
    REQUIRE(p.eigenvalues.size() == 3);

    REQUIRE_THROWS_AS(engine::pca_on_day(in, kWindow - 1, kWindow), engine::InputError);
}
