#include "engine/backtest.hpp"

#include <algorithm>
#include <cmath>
#include <vector>

namespace engine {

namespace {

// Median of the non-NaN values of a row (mean of the two middle values for an even count), NaN if none.
double nan_median(const Eigen::RowVectorXd& row) {
    std::vector<double> v;
    for (Eigen::Index j = 0; j < row.size(); ++j) {
        if (!std::isnan(row(j))) {
            v.push_back(row(j));
        }
    }
    if (v.empty()) {
        return std::nan("");
    }
    const std::size_t mid = v.size() / 2;
    std::nth_element(v.begin(), v.begin() + static_cast<std::ptrdiff_t>(mid), v.end());
    if (v.size() % 2 == 1) {
        return v[mid];
    }
    const double upper = v[mid];
    const double lower = *std::max_element(v.begin(), v.begin() + static_cast<std::ptrdiff_t>(mid));
    return (lower + upper) / 2.0;
}

}  // namespace

Eigen::MatrixXd positions(const Eigen::MatrixXd& s, const TradeParams& trade) {
    Eigen::MatrixXd out = Eigen::MatrixXd::Zero(s.rows(), s.cols());
    for (Eigen::Index i = 0; i < s.cols(); ++i) {
        double prev = 0.0;
        for (Eigen::Index t = 0; t < s.rows(); ++t) {
            const double x = s(t, i);
            double now = prev;
            if (std::isnan(x)) {
                now = 0.0;
            } else if (prev == 0.0 && x < -trade.s_bo) {
                now = 1.0;
            } else if (prev == 0.0 && x > trade.s_so) {
                now = -1.0;
            } else if (prev == 1.0 && x > -trade.s_sc) {
                now = 0.0;
            } else if (prev == -1.0 && x < trade.s_bc) {
                now = 0.0;
            }
            out(t, i) = prev = now;
        }
    }
    return out;
}

Backtest backtest(const Signals& signals, const Inputs& inputs, int delay, const TradeParams& trade) {
    if (inputs.spread.values.size() == 0) {
        throw InputError("backtest: the inputs have no spread");
    }
    if (delay < 0) {
        throw InputError("backtest: delay must be 0 or more days");
    }
    const Eigen::Index n_days = signals.s_score.rows();
    const Eigen::Index n_stocks = signals.s_score.cols();
    const Eigen::MatrixXd pos = positions(signals.s_score, trade);

    Backtest out{Eigen::VectorXd::Zero(n_days), Eigen::VectorXd::Zero(n_days), Eigen::VectorXd::Zero(n_days),
                 Eigen::VectorXi::Zero(n_days), Eigen::VectorXi::Zero(n_days), Eigen::VectorXi::Zero(n_days)};
    Eigen::VectorXd held_before = Eigen::VectorXd::Zero(n_stocks);
    for (Eigen::Index t = 0; t < n_days; ++t) {
        const Eigen::Index row = t - delay;  // decision row of the positions held on day t
        Eigen::VectorXd held = Eigen::VectorXd::Zero(n_stocks);
        if (row >= 0) {
            held = pos.row(row).transpose();
        }

        double gross = 0.0;
        for (Eigen::Index i = 0; i < n_stocks; ++i) {
            if (held(i) != 0.0) {
                const double h = signals.hedged_return(row, i);
                gross += std::isnan(h) ? 0.0 : held(i) * h;
            }
        }

        double half_spreads = 0.0;
        int trades = 0;
        double day_median = std::nan("");
        for (Eigen::Index i = 0; i < n_stocks; ++i) {
            const double change = std::abs(held(i) - held_before(i));
            if (change == 0.0) {
                continue;
            }
            double sp = inputs.spread.values(t, i);
            if (std::isnan(sp)) {
                if (std::isnan(day_median)) {
                    day_median = nan_median(inputs.spread.values.row(t));
                }
                sp = day_median;
            }
            if (std::isnan(sp)) {
                throw InputError("backtest: trade on day " + inputs.spread.dates[static_cast<std::size_t>(t)] +
                                 " without any spread estimate");
            }
            half_spreads += change * sp / 2.0;
            trades += static_cast<int>(change);
        }

        out.pnl_gross(t) = trade.lam * gross;
        out.cost(t) = trade.lam * half_spreads;
        out.pnl_net(t) = out.pnl_gross(t) - out.cost(t);
        out.n_long(t) = static_cast<int>((held.array() == 1.0).count());
        out.n_short(t) = static_cast<int>((held.array() == -1.0).count());
        out.trades(t) = trades;
        held_before = held;
    }
    return out;
}

}  // namespace engine
