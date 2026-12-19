#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <cmath>
#include <limits>
#include <random>
#include <string>

#include "engine/ou.hpp"
#include "engine/regression.hpp"
#include "engine/signals.hpp"

using Catch::Matchers::WithinAbs;

namespace {

constexpr int kWindow = 60;
constexpr int kDays = 90;
constexpr int kStocks = 3;
const engine::Params kUncentred{kWindow, engine::kBMax, false};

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

// Three stocks in the index all the time; stocks 0 and 1 on ETF 0, stock 2 on ETF 1.
// Returns are random, each stock loads on its ETF plus noise.
engine::Inputs make_inputs() {
    engine::Inputs in{make_table(kStocks, 0.0), make_table(kStocks, 1.0), make_table(kStocks, 0.0),
                      make_table(kStocks, 0.0), make_table(2, 0.0)};
    std::mt19937 rng(7);
    std::normal_distribution<double> noise(0.0, 0.01);
    for (int d = 0; d < kDays; ++d) {
        in.etf_returns.values(d, 0) = noise(rng);
        in.etf_returns.values(d, 1) = noise(rng);
        for (int i = 0; i < kStocks; ++i) {
            const int etf = i < 2 ? 0 : 1;
            in.sector.values(d, i) = etf;
            in.returns.values(d, i) = 0.8 * in.etf_returns.values(d, etf) + noise(rng);
        }
    }
    return in;
}

bool same(double a, double b) { return (std::isnan(a) && std::isnan(b)) || a == b; }

}  // namespace

TEST_CASE("row t uses exactly the returns of days t-60 .. t-1", "[signals]") {
    const engine::Inputs in = make_inputs();
    const engine::Signals s = engine::compute_signals(in, kUncentred);

    // First 60 rows: not enough history
    REQUIRE(s.beta.topRows(kWindow).array().isNaN().all());

    // Every later row equals a direct fit on the previous 60 days
    for (int t = kWindow; t < kDays; ++t) {
        for (int i = 0; i < kStocks; ++i) {
            const int etf = i < 2 ? 0 : 1;
            const auto fit = engine::regress_on_factor(in.returns.values.col(i).segment(t - kWindow, kWindow),
                                                       in.etf_returns.values.col(etf).segment(t - kWindow, kWindow));
            const auto ou = engine::fit_ou_from_residuals(fit.residuals);
            REQUIRE_THAT(s.beta(t, i), WithinAbs(fit.beta, 1e-12));
            REQUIRE(same(s.kappa(t, i), ou.kappa));
            REQUIRE(same(s.s_score(t, i), ou.s_score));
        }
    }
}

TEST_CASE("no look-ahead: changing day t or later does not change row t", "[signals]") {
    engine::Inputs in = make_inputs();
    const engine::Signals before = engine::compute_signals(in, kUncentred);

    const int t = 75;
    for (int d = t; d < kDays; ++d) {
        in.returns.values(d, 0) += 0.5;
        in.etf_returns.values(d, 0) -= 0.3;
    }
    const engine::Signals after = engine::compute_signals(in, kUncentred);
    for (int d = kWindow; d <= t; ++d) {
        REQUIRE(after.beta(d, 0) == before.beta(d, 0));
        REQUIRE(same(after.s_score(d, 0), before.s_score(d, 0)));
    }
    REQUIRE(after.beta(t + 1, 0) != before.beta(t + 1, 0));  // day t enters from row t+1
}

TEST_CASE("stocks are skipped when a rule fails", "[signals]") {
    const int t = 70;

    SECTION("not in the index on day t") {
        engine::Inputs in = make_inputs();
        in.in_index.values(t, 1) = 0.0;
        const auto s = engine::compute_signals(in, kUncentred);
        REQUIRE(std::isnan(s.beta(t, 1)));
        REQUIRE_FALSE(std::isnan(s.beta(t + 1, 1)));
    }
    SECTION("no sector on day t") {
        engine::Inputs in = make_inputs();
        in.sector.values(t, 1) = std::numeric_limits<double>::quiet_NaN();
        REQUIRE(std::isnan(engine::compute_signals(in, kUncentred).beta(t, 1)));
    }
    SECTION("a missing stock return in the window") {
        engine::Inputs in = make_inputs();
        in.returns.values(t - 10, 1) = std::numeric_limits<double>::quiet_NaN();
        const auto s = engine::compute_signals(in, kUncentred);
        REQUIRE(std::isnan(s.beta(t, 1)));
        REQUIRE_FALSE(std::isnan(s.beta(t, 0)));  // other stocks unaffected
    }
    SECTION("a missing ETF return in the window skips every stock on that ETF") {
        engine::Inputs in = make_inputs();
        in.etf_returns.values(t - 10, 0) = std::numeric_limits<double>::quiet_NaN();
        const auto s = engine::compute_signals(in, kUncentred);
        REQUIRE(std::isnan(s.beta(t, 0)));
        REQUIRE(std::isnan(s.beta(t, 1)));
        REQUIRE_FALSE(std::isnan(s.beta(t, 2)));
    }
    SECTION("a no-trade day in the window") {
        engine::Inputs in = make_inputs();
        in.no_trade.values(t - 10, 2) = 1.0;
        REQUIRE(std::isnan(engine::compute_signals(in, kUncentred).beta(t, 2)));
    }
}

TEST_CASE("compute_signals rejects tables that do not line up", "[signals]") {
    engine::Inputs in = make_inputs();
    in.sector.columns[0] = "OTHER";
    REQUIRE_THROWS_AS(engine::compute_signals(in, kUncentred), engine::InputError);
}

TEST_CASE("center_m applies eq. 18 of the paper", "[signals]") {
    const engine::Inputs in = make_inputs();
    const engine::Signals plain = engine::compute_signals(in, kUncentred);
    const engine::Signals centred = engine::compute_signals(in, engine::Params{});  // paper defaults

    for (int t = kWindow; t < kDays; ++t) {
        double sum = 0.0;
        int count = 0;
        for (int i = 0; i < kStocks; ++i) {
            if (!std::isnan(plain.m(t, i))) {
                sum += plain.m(t, i);
                ++count;
            }
        }
        const double mean_m = sum / count;
        for (int i = 0; i < kStocks; ++i) {
            REQUIRE(same(centred.m(t, i), plain.m(t, i)));  // m itself is stored as estimated
            if (std::isnan(plain.s_score(t, i))) {
                REQUIRE(std::isnan(centred.s_score(t, i)));
                continue;
            }
            // X_last is 0 (residuals of a regression with intercept sum to zero)
            const double expected = -(plain.m(t, i) - mean_m) / plain.sigma_eq(t, i);
            REQUIRE_THAT(centred.s_score(t, i), WithinAbs(expected, 1e-9));
        }
    }
}

TEST_CASE("parameters change the estimates as expected", "[signals]") {
    const engine::Inputs in = make_inputs();

    // b_max = 0 rejects every window: no s-score anywhere, beta still estimated
    const auto none = engine::compute_signals(in, engine::Params{kWindow, 0.0, false});
    REQUIRE(none.s_score.array().isNaN().all());
    REQUIRE_FALSE(std::isnan(none.beta(kWindow, 0)));

    // a shorter window starts earlier
    const auto short_window = engine::compute_signals(in, engine::Params{30, engine::kBMax, false});
    REQUIRE_FALSE(std::isnan(short_window.beta(30, 0)));

    REQUIRE_THROWS_AS(engine::compute_signals(in, engine::Params{4, engine::kBMax, false}), engine::InputError);
}

TEST_CASE("zscore: last cumulated residual in standard units of the window", "[signals][ablation]") {
    // residuals 1 -2 3 0 -1 2 -> X = 1 -1 2 2 1 3, mean 4/3, variance 28/15 (n - 1)
    const Eigen::VectorXd residuals = (Eigen::VectorXd(6) << 1, -2, 3, 0, -1, 2).finished();
    REQUIRE_THAT(engine::zscore_score(residuals), WithinAbs((3.0 - 4.0 / 3.0) / std::sqrt(28.0 / 15.0), 1e-12));
}

TEST_CASE("naked: sum of the last 5 residuals over std of the residuals x sqrt 5", "[signals][ablation]") {
    // residuals 1 -2 3 0 -1 2: last five sum to 2, mean 1/2, variance 7/2 (n - 1)
    const Eigen::VectorXd residuals = (Eigen::VectorXd(6) << 1, -2, 3, 0, -1, 2).finished();
    REQUIRE_THAT(engine::naked_score(residuals), WithinAbs(2.0 / (std::sqrt(3.5) * std::sqrt(5.0)), 1e-12));
}

TEST_CASE("ablation signals skip the OU fit, its filter and the centring", "[signals][ablation]") {
    const engine::Inputs in = make_inputs();
    engine::Params zscore{kWindow, 0.0, true};  // b_max 0 would reject every OU window; center_m on
    zscore.signal = engine::SignalRule::Zscore;
    engine::Params naked = zscore;
    naked.signal = engine::SignalRule::Naked;
    const engine::Signals z = engine::compute_signals(in, zscore);
    const engine::Signals n = engine::compute_signals(in, naked);
    for (int t : {kWindow, kDays - 1}) {
        for (int i = 0; i < kStocks; ++i) {
            const int etf = i < 2 ? 0 : 1;
            const auto fit = engine::regress_on_factor(in.returns.values.col(i).segment(t - kWindow, kWindow),
                                                       in.etf_returns.values.col(etf).segment(t - kWindow, kWindow));
            REQUIRE_THAT(z.s_score(t, i), WithinAbs(engine::zscore_score(fit.residuals), 1e-12));
            REQUIRE_THAT(n.s_score(t, i), WithinAbs(engine::naked_score(fit.residuals), 1e-12));
            REQUIRE(std::isnan(z.kappa(t, i)));
            REQUIRE(std::isnan(z.m(t, i)));
            REQUIRE(z.beta(t, i) == fit.beta);
        }
    }
}
