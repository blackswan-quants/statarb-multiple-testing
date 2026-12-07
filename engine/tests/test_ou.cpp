#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <cmath>
#include <fstream>
#include <string>
#include <vector>

#include <nlohmann/json.hpp>

#include "engine/ou.hpp"
#include "engine/regression.hpp"

using Catch::Matchers::WithinAbs;

namespace {

nlohmann::json load_reference() {
    std::ifstream file(std::string(ENGINE_TEST_DATA_DIR) + "/ou_reference.json");
    REQUIRE(file.good());
    return nlohmann::json::parse(file);
}

Eigen::VectorXd to_vector(const nlohmann::json& values) {
    const auto v = values.get<std::vector<double>>();
    return Eigen::Map<const Eigen::VectorXd>(v.data(), static_cast<Eigen::Index>(v.size()));
}

// Compare a fitted OuFit with the "expected" block of the reference file.
void check_ou(const engine::OuFit& ou, const nlohmann::json& expected, double tol) {
    REQUIRE_THAT(ou.a, WithinAbs(expected["a"].get<double>(), tol));
    REQUIRE_THAT(ou.b, WithinAbs(expected["b"].get<double>(), tol));
    REQUIRE_THAT(ou.kappa, WithinAbs(expected["kappa"].get<double>(), tol));
    REQUIRE_THAT(ou.m, WithinAbs(expected["m"].get<double>(), tol));
    REQUIRE_THAT(ou.sigma_eq, WithinAbs(expected["sigma_eq"].get<double>(), tol));
    REQUIRE(ou.valid == expected["valid"].get<bool>());
    REQUIRE_THAT(ou.s_score, WithinAbs(expected["s_score"].get<double>(), tol));
}

// Noiseless AR(1) path: x(0) = x0, x(k+1) = a + b x(k).
Eigen::VectorXd ar1_path(double a, double b, double x0, int n) {
    Eigen::VectorXd x(n);
    x(0) = x0;
    for (int k = 0; k + 1 < n; ++k) {
        x(k + 1) = a + b * x(k);
    }
    return x;
}

}  // namespace

TEST_CASE("fit_ou matches the Python prototype on the estimator cases", "[ou]") {
    const nlohmann::json ref = load_reference();
    const double tol = ref["meta"]["tolerances"]["exact_cases"].get<double>();
    for (const auto& c : ref["estimator_cases"]) {
        INFO("kappa_true " << c["kappa_true"].get<double>());
        check_ou(engine::fit_ou(to_vector(c["x"])), c["expected"], tol);
    }
}

TEST_CASE("regression then OU matches the Python prototype end to end", "[ou]") {
    const nlohmann::json ref = load_reference();
    const double tol = ref["meta"]["tolerances"]["exact_cases"].get<double>();
    for (const auto& c : ref["regression_cases"]) {
        INFO("case " << c["name"].get<std::string>());
        const auto fit = engine::regress_on_factor(to_vector(c["stock_returns"]), to_vector(c["etf_returns"]));
        check_ou(engine::fit_ou_from_residuals(fit.residuals), c["expected"]["ou"], tol);
    }
}

TEST_CASE("fit_ou recovers a noiseless AR(1) and applies the kappa filter", "[ou]") {
    const auto ou = engine::fit_ou(ar1_path(0.01, 0.9, 1.0, 60));
    REQUIRE_THAT(ou.a, WithinAbs(0.01, 1e-9));
    REQUIRE_THAT(ou.b, WithinAbs(0.9, 1e-9));
    REQUIRE_THAT(ou.kappa, WithinAbs(-252.0 * std::log(0.9), 1e-6));
    REQUIRE(ou.valid);

    // b above the filter: OU parameters defined, but not tradable, no s-score
    const auto slow = engine::fit_ou(ar1_path(0.0, 0.99, 1.0, 60));
    REQUIRE_FALSE(slow.valid);
    REQUIRE(std::isnan(slow.s_score));

    // b < 0 (oscillating): no OU parameters at all
    const auto neg = engine::fit_ou(ar1_path(0.0, -0.5, 1.0, 60));
    REQUIRE_FALSE(neg.valid);
    REQUIRE(std::isnan(neg.kappa));

    REQUIRE_THROWS_AS(engine::fit_ou(Eigen::VectorXd::Zero(60)), engine::WindowError);
    REQUIRE_THROWS_AS(engine::fit_ou(Eigen::VectorXd::Ones(4)), engine::WindowError);
}