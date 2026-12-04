#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <fstream>
#include <string>
#include <vector>

#include <nlohmann/json.hpp>

#include "engine/regression.hpp"

using Catch::Matchers::WithinAbs;

namespace {

// Reference values from the Python prototype (person C), see engine/tests/data/ou_reference.json.
nlohmann::json load_reference() {
    std::ifstream file(std::string(ENGINE_TEST_DATA_DIR) + "/ou_reference.json");
    REQUIRE(file.good());
    return nlohmann::json::parse(file);
}

Eigen::VectorXd to_vector(const nlohmann::json& values) {
    const auto v = values.get<std::vector<double>>();
    return Eigen::Map<const Eigen::VectorXd>(v.data(), static_cast<Eigen::Index>(v.size()));
}

}  // namespace

TEST_CASE("regress_on_factor matches the Python prototype", "[regression]") {
    const nlohmann::json ref = load_reference();
    const double tol = ref["meta"]["tolerances"]["exact_cases"].get<double>();

    for (const auto& c : ref["regression_cases"]) {
        INFO("case " << c["name"].get<std::string>());
        const auto fit = engine::regress_on_factor(to_vector(c["stock_returns"]), to_vector(c["etf_returns"]));
        const auto& expected = c["expected"];

        REQUIRE_THAT(fit.alpha, WithinAbs(expected["alpha"].get<double>(), tol));
        REQUIRE_THAT(fit.beta, WithinAbs(expected["beta"].get<double>(), tol));
        const Eigen::VectorXd residuals = to_vector(expected["residuals"]);
        REQUIRE(fit.residuals.size() == residuals.size());
        REQUIRE((fit.residuals - residuals).cwiseAbs().maxCoeff() < tol);
    }
}