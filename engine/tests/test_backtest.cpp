#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <cmath>
#include <limits>
#include <string>

#include "engine/backtest.hpp"

using Catch::Matchers::WithinAbs;

namespace {

constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

// The paper's rules with the week 2 cost (half spread, no impact): what these hand-made cases check.
engine::TradeParams half_spread() {
    engine::TradeParams t;
    t.cost = engine::half_spread_cost();
    return t;
}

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
    const engine::Backtest bt = engine::backtest(c.signals, c.inputs, 0, half_spread());  // lam 0.02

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
    REQUIRE_THAT(bt.turnover(1), WithinAbs(0.02, 1e-15));  // one position of lam opened
    REQUIRE_THAT(bt.turnover(2), WithinAbs(0.0, 1e-15));
    REQUIRE_THAT(bt.turnover(3), WithinAbs(0.02, 1e-15));  // and closed
    REQUIRE((bt.n_entries.array() == Eigen::Array<int, 5, 1>(0, 1, 0, 0, 0)).all());
}

TEST_CASE("delay holds the positions later and a missing hedged return counts as 0", "[backtest]") {
    const Case c = make_case(column({-1.5, -1.0, 0.0, 0.0}), column({0.01, kNaN, 0.0, 0.0}),
                             column({0.004, 0.004, 0.004, 0.004}));

    const engine::Backtest now = engine::backtest(c.signals, c.inputs, 0, half_spread());
    REQUIRE_THAT(now.pnl_gross(0), WithinAbs(0.02 * 0.01, 1e-15));
    REQUIRE_THAT(now.pnl_gross(1), WithinAbs(0.0, 1e-15));  // NaN hedged return: 0

    // delay 1: row 0 is held on day 1 and earns hedged_return(0) (computed by the signals for day 1)
    const engine::Backtest later = engine::backtest(c.signals, c.inputs, 1, half_spread());
    REQUIRE_THAT(later.pnl_gross(0), WithinAbs(0.0, 1e-15));
    REQUIRE_THAT(later.pnl_gross(1), WithinAbs(0.02 * 0.01, 1e-15));
    REQUIRE(later.trades(1) == 1);
    REQUIRE(later.trades(3) == 1);
}

TEST_CASE("backtest refuses inputs it cannot price", "[backtest]") {
    Case c = make_case(column({-1.5, 0.0}), column({0.0, 0.0}), column({kNaN, kNaN}));
    REQUIRE_THROWS_AS(engine::backtest(c.signals, c.inputs, 0, half_spread()), engine::InputError);  // no spread that day
    c.inputs.spread = engine::Table{};
    REQUIRE_THROWS_AS(engine::backtest(c.signals, c.inputs, 0, half_spread()), engine::InputError);  // no spread table
}

TEST_CASE("daily_volume and rolling_volatility use the previous days only", "[backtest]") {
    // 6 days, one stock: volume known before day t = median of rows t-4 .. t-1, at least 2 values
    const Eigen::MatrixXd dv = column({10.0, kNaN, 30.0, 20.0, 0.0, 50.0});
    const Eigen::MatrixXd med = engine::daily_volume(dv, 4, true);
    REQUIRE(std::isnan(med(0, 0)));  // nothing before day 0
    REQUIRE(std::isnan(med(1, 0)));  // one value (10), fewer than 4 / 2
    REQUIRE(std::isnan(med(2, 0)));  // still one value: day 1 is NaN
    REQUIRE(med(3, 0) == 20.0);      // median of 10, 30
    REQUIRE(med(4, 0) == 20.0);      // median of 10, 30, 20
    REQUIRE(med(5, 0) == 20.0);      // rows 1..4: NaN, 30, 20, 0 -> median of 30, 20, 0
    const Eigen::MatrixXd mean = engine::daily_volume(dv, 4, false);
    REQUIRE_THAT(mean(4, 0), WithinAbs(20.0, 1e-12));  // mean of 10, 30, 20

    const Eigen::MatrixXd r = column({0.01, -0.01, 0.02, 0.0});
    const Eigen::MatrixXd v = engine::rolling_volatility(r, 4);
    REQUIRE(std::isnan(v(1, 0)));
    REQUIRE_THAT(v(3, 0), WithinAbs(std::sqrt(((0.01 - 0.00666666666666667) * (0.01 - 0.00666666666666667) +
                                                (-0.01 - 0.00666666666666667) * (-0.01 - 0.00666666666666667) +
                                                (0.02 - 0.00666666666666667) * (0.02 - 0.00666666666666667)) /
                                               2.0),
                                     1e-12));
}

TEST_CASE("the earlier base cost adds the Almgren-Chriss impact", "[backtest]") {
    // One stock opened on day 2 and closed on day 4; spread 0.4%, daily volume 50 M$ on every earlier day.
    Case c = make_case(column({0.0, 0.0, -1.5, -1.0, 0.0, 0.0}), column({0.0, 0.0, 0.01, 0.0, 0.0, 0.0}),
                       column({0.004, 0.004, 0.004, 0.004, 0.004, 0.004}));
    c.inputs.dollar_volume.values = Eigen::MatrixXd::Constant(6, 1, 5e7);
    c.inputs.returns.values = Eigen::MatrixXd::Zero(6, 1);

    engine::TradeParams base;  // lam 0.02, earlier base: capital 100 M$, impact on the spread, linear
    base.cost = engine::earlier_cost();
    base.cost.volume_days = 2;
    const engine::Backtest bt = engine::backtest(c.signals, c.inputs, 0, base);

    // trade of 0.02 x 100 M$ = 2 M$ = 4% of the volume: impact 4 spreads per dollar, plus half a spread
    const double per_dollar = 0.004 / 2 + 1.0 * 0.004 * (2e6 / 5e7 / 0.01);
    REQUIRE_THAT(bt.spread_cost(2), WithinAbs(0.02 * 0.002, 1e-15));
    REQUIRE_THAT(bt.impact_cost(2), WithinAbs(0.02 * 0.004 * 4.0, 1e-15));
    REQUIRE_THAT(bt.cost(2), WithinAbs(0.02 * per_dollar, 1e-15));
    REQUIRE_THAT(bt.cost(4), WithinAbs(0.02 * per_dollar, 1e-15));  // closing pays the same
    REQUIRE_THAT(bt.cost(3), WithinAbs(0.0, 1e-15));

    // concave impact, x 2, fixed 5 bps spread
    engine::TradeParams other = base;
    other.cost.impact_exp = 0.5;
    other.cost.impact_eta = 2.0;
    other.cost.spread_bps = 5.0;
    const engine::Backtest bt2 = engine::backtest(c.signals, c.inputs, 0, other);
    REQUIRE_THAT(bt2.spread_cost(2), WithinAbs(0.02 * 5e-4, 1e-15));
    REQUIRE_THAT(bt2.impact_cost(2), WithinAbs(0.02 * 2.0 * 0.004 * std::sqrt(4.0), 1e-15));

    c.inputs.dollar_volume = engine::Table{};
    REQUIRE_THROWS_AS(engine::backtest(c.signals, c.inputs, 0, base), engine::InputError);
}

TEST_CASE("hedge trading cost and borrow fee of the ETF hedge on a hand-made case", "[backtest]") {
    // Two stocks hedged with the same ETF (column 0 of two). Row 0: stock 0 long (beta 1.2), stock 1 short
    // (beta 0.8): net ETF position -(1.2 - 0.8) = -0.4. Row 1: stock 1 closes, stock 0 holds with beta 1.5:
    // net -1.5. Row 2: stock 0 closes: net 0.
    Eigen::MatrixXd s(3, 2), beta(3, 2);
    s << -1.5, 1.6, -1.0, 0.4, 0.0, 0.0;
    beta << 1.2, 0.8, 1.5, 0.8, 1.5, 0.8;
    Case c = make_case(s, Eigen::MatrixXd::Zero(3, 2), Eigen::MatrixXd::Constant(3, 2, 0.004));
    c.signals.beta = beta;
    c.inputs.sector.values = Eigen::MatrixXd::Zero(3, 2);
    c.inputs.etf_returns.values = Eigen::MatrixXd::Zero(3, 2);

    engine::TradeParams trade = half_spread();
    trade.cost.spread_bps = 0.0;
    trade.cost.etf_bps = 2.0;
    trade.cost.borrow_bps = 25.0;
    const engine::Backtest bt = engine::backtest(c.signals, c.inputs, 0, trade);

    // hedge leg: lam x |change of the net ETF position| x 2 bps; the change is 0.4, 1.1, 1.5
    REQUIRE_THAT(bt.etf_cost(0), WithinAbs(1.6e-6, 1e-15));
    REQUIRE_THAT(bt.etf_cost(1), WithinAbs(4.4e-6, 1e-15));
    REQUIRE_THAT(bt.etf_cost(2), WithinAbs(6.0e-6, 1e-15));
    // borrow: lam x (short stocks + net short ETF) x 25 bps / 252; short 1 + 0.4, then 1.5, then nothing
    REQUIRE_THAT(bt.borrow_cost(0), WithinAbs(0.02 * 1.4 * 25e-4 / 252, 1e-15));
    REQUIRE_THAT(bt.borrow_cost(1), WithinAbs(0.02 * 1.5 * 25e-4 / 252, 1e-15));
    REQUIRE_THAT(bt.borrow_cost(2), WithinAbs(0.0, 1e-15));
    REQUIRE_THAT(bt.cost(1), WithinAbs(bt.etf_cost(1) + bt.borrow_cost(1), 1e-15));  // no stock-leg cost
}

namespace {

// Dollar loadings of one row: stocks (with an s-score that row) and their dollars of each eigenportfolio.
engine::FactorExposure exposure(std::vector<Eigen::Index> stocks, const Eigen::MatrixXd& dollars) {
    return engine::FactorExposure{std::move(stocks), dollars};
}

}  // namespace

TEST_CASE("hedge trading cost of the eigenportfolio hedge counts the exposure the trades change", "[backtest]") {
    // One eigenportfolio, re-estimated every row: its sign flips on row 1. Row 0: stock 0 opens long, 2 $ of
    // factor per $ of stock. Row 1: stock 1 opens long (3 $); stock 0 holds, its loading now -2.2 (flipped
    // sign): no trade, no cost. Row 2: stock 0 closes on a NaN s-score (no loading that row: its row 1
    // loading, 2.2, counts alone) and stock 1 closes on its threshold with the loading of row 2, 2.5.
    Eigen::MatrixXd s(3, 2);
    s << -1.5, 0.0, -1.0, -1.5, kNaN, 0.0;
    Case c = make_case(s, Eigen::MatrixXd::Zero(3, 2), Eigen::MatrixXd::Constant(3, 2, 0.004));
    c.signals.beta = Eigen::MatrixXd::Constant(3, 2, kNaN);  // PCA: no ETF
    c.signals.factor_dollars = {exposure({0, 1}, column({2.0, 0.7})), exposure({0, 1}, column({-2.2, 3.0})),
                                exposure({1}, column({2.5}))};

    engine::TradeParams trade = half_spread();
    trade.cost.spread_bps = 0.0;
    trade.cost.etf_bps = 2.0;
    trade.cost.borrow_bps = 25.0;
    const engine::Backtest bt = engine::backtest(c.signals, c.inputs, 0, trade);
    REQUIRE_THAT(bt.etf_cost(0), WithinAbs(0.02 * 2.0 * 2e-4, 1e-15));
    REQUIRE_THAT(bt.etf_cost(1), WithinAbs(0.02 * 3.0 * 2e-4, 1e-15));
    REQUIRE_THAT(bt.etf_cost(2), WithinAbs(0.02 * 4.7 * 2e-4, 1e-15));
    REQUIRE_THAT(bt.borrow_cost.cwiseAbs().maxCoeff(), WithinAbs(0.0, 1e-15));  // eigenportfolios pay no borrow

    // An eigenvector has no sign: flipping the factor on every row changes nothing
    for (engine::FactorExposure& e : c.signals.factor_dollars) {
        e.dollars = -e.dollars;
    }
    const engine::Backtest flipped = engine::backtest(c.signals, c.inputs, 0, trade);
    REQUIRE(flipped.etf_cost.isApprox(bt.etf_cost));

    // Trades with opposite exposures net out: two longs with loadings 1.5 and -1.5 trade no factor
    Case net = make_case(column({-1.5}).replicate(1, 2), Eigen::MatrixXd::Zero(1, 2),
                         Eigen::MatrixXd::Constant(1, 2, 0.004));
    net.signals.beta = Eigen::MatrixXd::Constant(1, 2, kNaN);
    net.signals.factor_dollars = {exposure({0, 1}, column({1.5, -1.5}))};
    REQUIRE_THAT(engine::backtest(net.signals, net.inputs, 0, trade).etf_cost(0), WithinAbs(0.0, 1e-15));
}
