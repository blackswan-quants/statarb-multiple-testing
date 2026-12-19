#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <cmath>
#include <random>
#include <string>

#include "engine/factors.hpp"
#include "engine/ou.hpp"
#include "engine/pca.hpp"
#include "engine/regression.hpp"
#include "engine/signals.hpp"

using Catch::Matchers::WithinAbs;

namespace {

constexpr int kDays = 300;
constexpr int kStocks = 40;
constexpr int kCorr = 200;
constexpr int kWindow = 60;
const engine::Params kParams{kWindow, engine::kBMax, false};  // no centring: rows can be checked one stock at a time
const engine::PcaParams kPca{kCorr, engine::FactorChoice{}};  // Marchenko-Pastur

// kStocks stocks in the index every day, 3 common factors plus noise; one sector ETF (column 0).
engine::Inputs make_inputs() {
    engine::Table t;
    for (int d = 0; d < kDays; ++d) {
        t.dates.push_back("day" + std::to_string(d));
    }
    for (int i = 0; i < kStocks; ++i) {
        t.columns.push_back("S" + std::to_string(i));
    }
    t.values = Eigen::MatrixXd::Zero(kDays, kStocks);
    engine::Table etf = t;
    etf.columns = {"ETF"};
    etf.values = Eigen::MatrixXd::Zero(kDays, 1);

    engine::Inputs in{t, t, t, t, etf};
    in.in_index.values.setOnes();
    std::mt19937 rng(5);
    std::normal_distribution<double> z(0.0, 1.0);
    Eigen::MatrixXd loadings(kStocks, 3);
    for (int i = 0; i < kStocks; ++i) {
        loadings.row(i) << 1.0 + 0.3 * z(rng), z(rng), z(rng);
    }
    for (int d = 0; d < kDays; ++d) {
        const Eigen::Vector3d f(z(rng), z(rng), z(rng));
        in.etf_returns.values(d, 0) = 0.01 * f(0);
        for (int i = 0; i < kStocks; ++i) {
            in.returns.values(d, i) = 0.01 * (loadings.row(i).dot(f) + z(rng));
        }
    }
    return in;
}

bool same(double a, double b) { return (std::isnan(a) && std::isnan(b)) || std::abs(a - b) < 1e-12; }

// params with common factors of the day (PCA by default, or two_stage)
engine::Params with_pca(engine::Params params, const engine::PcaParams& pca,
                        engine::FactorModel factors = engine::FactorModel::Pca) {
    params.factors = factors;
    params.pca = pca;
    return params;
}

}  // namespace

TEST_CASE("PCA signals of row t follow the paper step by step", "[pca_signals]") {
    const engine::Inputs in = make_inputs();
    const engine::Signals s = engine::compute_signals(in, with_pca(kParams, kPca));

    REQUIRE(s.s_score.topRows(kCorr).array().isNaN().all());
    for (int t : {kCorr, 250, kDays - 1}) {
        // PCA of days t-kCorr .. t-1, k by Marchenko-Pastur, eigenportfolios Q = v / sigma
        const engine::DailyPca p = engine::pca_on_day(in, t, kCorr);
        const int k = engine::n_factors(p.eigenvalues, kCorr);
        REQUIRE(s.n_factors(t) == k);
        const Eigen::MatrixXd Q = p.eigenvectors.leftCols(k).array().colwise() / p.sigma.array();
        const Eigen::MatrixXd F = in.returns.values.block(t - kWindow, 0, kWindow, kStocks) * Q;  // all members
        const Eigen::VectorXd F_today = Q.transpose() * in.returns.values.row(t).transpose();

        for (int i : {0, 17, kStocks - 1}) {
            const auto fit = engine::regress_on_factors(in.returns.values.col(i).segment(t - kWindow, kWindow), F);
            const auto ou = engine::fit_ou_from_residuals(fit.residuals);
            REQUIRE(same(s.kappa(t, i), ou.kappa));
            REQUIRE(same(s.s_score(t, i), ou.s_score));
            REQUIRE_THAT(s.hedged_return(t, i), WithinAbs(in.returns.values(t, i) - fit.beta.dot(F_today), 1e-12));
        }
    }
}

TEST_CASE("Marchenko-Pastur keeps the three planted factors", "[pca_signals]") {
    const engine::Signals s = engine::compute_signals(make_inputs(), with_pca(kParams, kPca));
    for (int t = kCorr; t < kDays; ++t) {
        REQUIRE(s.n_factors(t) == 3);
    }
}

TEST_CASE("no look-ahead in the PCA and two_stage signals", "[pca_signals]") {
    for (const auto factors : {engine::FactorModel::Pca, engine::FactorModel::TwoStage}) {
        engine::Inputs in = make_inputs();
        const engine::Params params = with_pca(kParams, kPca, factors);
        const engine::Signals before = engine::compute_signals(in, params);
        const int t = 260;
        for (int d = t; d < kDays; ++d) {
            in.returns.values.row(d).array() += 0.2;
            in.etf_returns.values.row(d).array() += 0.2;
        }
        const engine::Signals after = engine::compute_signals(in, params);
        for (int d = kCorr; d <= t; ++d) {
            REQUIRE(after.n_factors(d) == before.n_factors(d));
            for (int i = 0; i < kStocks; ++i) {
                REQUIRE(same(after.s_score(d, i), before.s_score(d, i)));
                REQUIRE(same(after.beta(d, i), before.beta(d, i)));
            }
        }
    }
}

TEST_CASE("other factor choices and the ETF hedged return", "[pca_signals]") {
    const engine::Inputs in = make_inputs();

    // 0 factors: regression on the intercept only, still a valid run
    const engine::PcaParams none{kCorr, engine::FactorChoice{engine::FactorRule::Fixed, 0, 0.0}};
    const engine::Signals s0 = engine::compute_signals(in, with_pca(kParams, none));
    REQUIRE(s0.n_factors(kCorr) == 0);
    REQUIRE_THAT(s0.hedged_return(kCorr, 3), WithinAbs(in.returns.values(kCorr, 3), 1e-15));

    // 15 fixed factors (paper)
    const engine::PcaParams fifteen{kCorr, engine::FactorChoice{engine::FactorRule::Fixed, 15, 0.0}};
    REQUIRE(engine::compute_signals(in, with_pca(kParams, fifteen)).n_factors(kCorr) == 15);

    // ETF version: hedged return = r - beta r_ETF of the same day, with the beta of row t
    const engine::Signals etf = engine::compute_signals(in, kParams);
    const int t = 100;
    REQUIRE_THAT(etf.hedged_return(t, 2),
                 WithinAbs(in.returns.values(t, 2) - etf.beta(t, 2) * in.etf_returns.values(t, 0), 1e-15));
}

TEST_CASE("delay moves the hedged return to the day the position is held", "[pca_signals]") {
    const engine::Inputs in = make_inputs();
    const engine::Params later{kWindow, engine::kBMax, false, 1};
    const engine::Signals now = engine::compute_signals(in, kParams);
    const engine::Signals etf = engine::compute_signals(in, later);
    const int t = 100;
    REQUIRE(etf.s_score(t, 2) == now.s_score(t, 2));  // the decision does not change
    REQUIRE_THAT(etf.hedged_return(t, 2),
                 WithinAbs(in.returns.values(t + 1, 2) - etf.beta(t, 2) * in.etf_returns.values(t + 1, 0), 1e-15));
    REQUIRE(std::isnan(etf.hedged_return(kDays - 1, 2)));  // no day after the last row

    const engine::Signals pca = engine::compute_signals(in, with_pca(later, kPca));
    REQUIRE(std::isnan(pca.hedged_return(kDays - 1, 2)));
    REQUIRE_FALSE(std::isnan(pca.hedged_return(kDays - 2, 2)));
}

TEST_CASE("two_stage removes the factors the sector ETF leaves in the residuals", "[pca_signals][two_stage]") {
    // make_inputs: the ETF is factor 1 of 3, so the ETF residuals still hold factors 2 and 3
    const engine::Inputs in = make_inputs();
    const engine::Signals s = engine::compute_signals(in, with_pca(kParams, kPca, engine::FactorModel::TwoStage));
    const engine::Signals etf = engine::compute_signals(in, kParams);

    REQUIRE(s.s_score.topRows(kCorr).array().isNaN().all());
    double mean_sq_two_stage = 0.0;
    double mean_sq_etf = 0.0;
    for (int t = kCorr; t < kDays; ++t) {
        REQUIRE(s.n_factors(t) == 2);
        mean_sq_two_stage += s.hedged_return.row(t).squaredNorm();
        mean_sq_etf += etf.hedged_return.row(t).squaredNorm();
    }
    const double n = static_cast<double>((kDays - kCorr) * kStocks);
    mean_sq_two_stage /= n;
    mean_sq_etf /= n;
    // idiosyncratic noise has variance 0.01^2; the ETF residuals keep two unit-loading factors on top
    REQUIRE(mean_sq_two_stage < 1.3e-4);
    REQUIRE(mean_sq_etf > 2.0e-4);
}

TEST_CASE("two_stage needs a regression window inside the correlation window", "[pca_signals][two_stage]") {
    const engine::PcaParams short_corr{kWindow - 1, engine::FactorChoice{}};
    const engine::Params params = with_pca(kParams, short_corr, engine::FactorModel::TwoStage);
    REQUIRE_THROWS_AS(engine::compute_signals(make_inputs(), params), engine::InputError);
}
