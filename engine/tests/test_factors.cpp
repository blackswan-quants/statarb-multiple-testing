#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <random>
#include <string>

#include "engine/factors.hpp"
#include "engine/pca.hpp"

using Catch::Matchers::WithinAbs;

namespace {

// n stocks in the index on every day, returns = loadings x k common factors + independent noise.
engine::Inputs simulated_returns(int days, int n, int k, unsigned seed) {
    engine::Table t;
    for (int d = 0; d < days; ++d) {
        t.dates.push_back("day" + std::to_string(d));
    }
    for (int i = 0; i < n; ++i) {
        t.columns.push_back("S" + std::to_string(i));
    }
    t.values = Eigen::MatrixXd::Zero(days, n);
    engine::Table etf = t;
    etf.columns = {"ETF"};
    etf.values = Eigen::MatrixXd::Zero(days, 1);

    std::mt19937 rng(seed);
    std::normal_distribution<double> z(0.0, 1.0);
    Eigen::MatrixXd loadings(n, k);
    for (int i = 0; i < n; ++i) {
        for (int j = 0; j < k; ++j) {
            loadings(i, j) = z(rng);
        }
    }
    engine::Inputs in{t, t, t, t, etf};
    in.in_index.values.setOnes();
    for (int d = 0; d < days; ++d) {
        Eigen::VectorXd f(k);
        for (int j = 0; j < k; ++j) {
            f(j) = z(rng);
        }
        for (int i = 0; i < n; ++i) {
            in.returns.values(d, i) = 0.01 * ((k > 0 ? loadings.row(i).dot(f) : 0.0) + z(rng));
        }
    }
    return in;
}

}  // namespace

TEST_CASE("mp_upper_edge is (1 + sqrt(N/M))^2", "[factors]") {
    REQUIRE_THAT(engine::mp_upper_edge(500, 252), WithinAbs(5.8013, 1e-4));  // the project's example, about 5.8
    REQUIRE_THAT(engine::mp_upper_edge(252, 252), WithinAbs(4.0, 1e-12));
}

TEST_CASE("n_factors applies each rule", "[factors]") {
    Eigen::VectorXd lambda(5);
    lambda << 3.5, 0.6, 0.4, 0.3, 0.2;  // sum 5 = N
    const int m = 50;                    // edge (1 + sqrt(0.1))^2 = 1.73

    REQUIRE(engine::n_factors(lambda, m) == 1);  // default: Marchenko-Pastur
    REQUIRE(engine::n_factors(lambda, m, {engine::FactorRule::Fixed, 2, 0.0}) == 2);
    REQUIRE(engine::n_factors(lambda, m, {engine::FactorRule::Fixed, 15, 0.0}) == 5);  // capped at N
    REQUIRE(engine::n_factors(lambda, m, {engine::FactorRule::Variance, 15, 0.70}) == 1);  // 3.5 / 5 = 0.70
    REQUIRE(engine::n_factors(lambda, m, {engine::FactorRule::Variance, 15, 0.75}) == 2);  // 4.1 / 5 = 0.82
}

TEST_CASE("Marchenko-Pastur finds no factor in pure noise and the planted ones otherwise", "[factors]") {
    const int days = 253;  // window 252 ending on the last day
    const int n = 200;

    const auto noise = engine::pca_on_day(simulated_returns(days, n, 0, 1), days - 1);
    REQUIRE(noise.eigenvalues(0) < 1.1 * engine::mp_upper_edge(n, 252));
    REQUIRE(engine::n_factors(noise.eigenvalues, 252) <= 1);

    const auto three = engine::pca_on_day(simulated_returns(days, n, 3, 2), days - 1);
    REQUIRE(engine::n_factors(three.eigenvalues, 252) == 3);
}
