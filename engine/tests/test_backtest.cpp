#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <cmath>
#include <limits>
#include <string>

#include "engine/backtest.hpp"

using Catch::Matchers::WithinAbs;

namespace {

constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

Eigen::MatrixXd column(std::initializer_list<double> values) {
    Eigen::MatrixXd m(static_cast<Eigen::Index>(values.size()), 1);
    Eigen::Index t = 0;
    for (double v : values) {
        m(t++, 0) = v;
    }
    return m;
}

// Signals and inputs with only what the backtest reads: s-scores, hedged returns and spreads.
struct Case {
    engine::Signals signals;
    engine::Inputs inputs;
};

Case make_case(const Eigen::MatrixXd& s, const Eigen::MatrixXd& hedged, const Eigen::MatrixXd& spread) {
    Case c;
    c.signals.s_score = s;
    c.signals.hedged_return = hedged;
    c.inputs.spread.values = spread;
    for (Eigen::Index t = 0; t < s.rows(); ++t) {
        c.inputs.spread.dates.push_back("day" + std::to_string(t));
    }
    return c;
}

}  // namespace

TEST_CASE("positions follow the paper's state machine", "[backtest]") {
    //  rows: flat, open long, hold, close, flat, open short, hold, close, open short, NaN closes
    const Eigen::MatrixXd s = column({0.0, -1.5, -0.8, -0.3, 1.0, 1.6, 0.9, 0.5, 1.3, kNaN});
    REQUIRE(engine::positions(s) == column({0, 1, 1, 0, 0, -1, -1, 0, -1, 0}));

    // A closing row does not also open the other side: the flip waits one row
    REQUIRE(engine::positions(column({-1.5, 1.6, 1.6})) == column({1, 0, -1}));
}

TEST_CASE("backtest PnL and cost on a hand-made case", "[backtest]") {
    // Stock 0: long on rows 1-2, closed on row 3 (no spread estimate that day). Stock 1: never traded.
    Eigen::MatrixXd s(5, 2), hedged(5, 2), spread(5, 2);
    s << 0.0, 0.0, -1.5, 0.0, -1.0, 0.0, 0.0, 0.0, 0.0, 0.0;
    hedged << 0.5, 0.0, 0.01, 0.0, -0.02, 0.0, 0.03, 0.0, 0.0, 0.0;
    spread << 0.004, 0.002, 0.004, 0.002, 0.004, 0.002, kNaN, 0.006, 0.004, 0.002;
    const Case c = make_case(s, hedged, spread);
    const engine::Backtest bt = engine::backtest(c.signals, c.inputs);  // lam 0.02, delay 0

    REQUIRE_THAT(bt.pnl_gross(0), WithinAbs(0.0, 1e-15));          // flat: the 0.5 of row 0 is not earned
    REQUIRE_THAT(bt.pnl_gross(1), WithinAbs(0.02 * 0.01, 1e-15));  // long, earns the hedged return of row 1
    REQUIRE_THAT(bt.pnl_gross(2), WithinAbs(0.02 * -0.02, 1e-15));
    REQUIRE_THAT(bt.pnl_gross(3), WithinAbs(0.0, 1e-15));          // closed: row 3 not earned
    REQUIRE_THAT(bt.cost(1), WithinAbs(0.02 * 0.004 / 2, 1e-15));  // open: half spread
    REQUIRE_THAT(bt.cost(2), WithinAbs(0.0, 1e-15));
    REQUIRE_THAT(bt.cost(3), WithinAbs(0.02 * 0.006 / 2, 1e-15));  // close: no estimate, median of the day
    REQUIRE(bt.trades(1) == 1);
    REQUIRE(bt.trades(3) == 1);
    REQUIRE(bt.n_long(2) == 1);
    REQUIRE(bt.n_short(2) == 0);
    REQUIRE_THAT(bt.pnl_net(1), WithinAbs(bt.pnl_gross(1) - bt.cost(1), 1e-15));
}

TEST_CASE("delay holds the positions later and a missing hedged return counts as 0", "[backtest]") {
    const Case c = make_case(column({-1.5, -1.0, 0.0, 0.0}), column({0.01, kNaN, 0.0, 0.0}),
                             column({0.004, 0.004, 0.004, 0.004}));

    const engine::Backtest now = engine::backtest(c.signals, c.inputs, 0);
    REQUIRE_THAT(now.pnl_gross(0), WithinAbs(0.02 * 0.01, 1e-15));
    REQUIRE_THAT(now.pnl_gross(1), WithinAbs(0.0, 1e-15));  // NaN hedged return: 0

    // delay 1: row 0 is held on day 1 and earns hedged_return(0) (computed by the signals for day 1)
    const engine::Backtest later = engine::backtest(c.signals, c.inputs, 1);
    REQUIRE_THAT(later.pnl_gross(0), WithinAbs(0.0, 1e-15));
    REQUIRE_THAT(later.pnl_gross(1), WithinAbs(0.02 * 0.01, 1e-15));
    REQUIRE(later.trades(1) == 1);
    REQUIRE(later.trades(3) == 1);
}

TEST_CASE("backtest refuses inputs it cannot price", "[backtest]") {
    Case c = make_case(column({-1.5, 0.0}), column({0.0, 0.0}), column({kNaN, kNaN}));
    REQUIRE_THROWS_AS(engine::backtest(c.signals, c.inputs), engine::InputError);  // trade, no spread at all
    c.inputs.spread = engine::Table{};
    REQUIRE_THROWS_AS(engine::backtest(c.signals, c.inputs), engine::InputError);  // no spread table
}
