#include "engine/backtest.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <string>
#include <vector>

namespace engine {

namespace {

constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

// Median of the non-NaN values (mean of the two middle ones for an even count), NaN if none.
double nan_median(std::vector<double> v) {
    v.erase(std::remove_if(v.begin(), v.end(), [](double x) { return std::isnan(x); }), v.end());
    if (v.empty()) {
        return kNaN;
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

// Value of cell (t, i), or the median of row t if it is NaN (costs._fill_traded); NaN if the row has none.
class DayMedianFill {
public:
    explicit DayMedianFill(const Eigen::MatrixXd& m) : m_(m), median_(m.rows(), kNaN), done_(m.rows(), false) {}

    double operator()(Eigen::Index t, Eigen::Index i) {
        const double v = m_(t, i);
        if (!std::isnan(v)) {
            return v;
        }
        const auto row = static_cast<std::size_t>(t);
        if (!done_[row]) {
            std::vector<double> values(static_cast<std::size_t>(m_.cols()));
            for (Eigen::Index j = 0; j < m_.cols(); ++j) {
                values[static_cast<std::size_t>(j)] = m_(t, j);
            }
            median_[row] = nan_median(values);
            done_[row] = true;
        }
        return median_[row];
    }

private:
    const Eigen::MatrixXd& m_;
    std::vector<double> median_;
    std::vector<bool> done_;
};

// Row of stock i in an exposure, or -1 if it has no loading there.
Eigen::Index exposure_row(const FactorExposure& e, Eigen::Index i) {
    const auto it = std::lower_bound(e.stocks.begin(), e.stocks.end(), i);
    return it != e.stocks.end() && *it == i ? static_cast<Eigen::Index>(it - e.stocks.begin()) : -1;
}

// Dollars of eigenportfolios traded on a day: |sum_i change_i * dollars_ik| over the factors of the decision
// row. An eigenvector has no sign and the factors change every row, so only the exposure the trades change
// counts, on that row's factors (ADR 0001). A stock closed on a NaN s-score has no loading on its row: its
// loadings of the row before count alone, not netted.
double eigenportfolio_traded(const std::vector<FactorExposure>& factor_dollars, Eigen::Index row,
                             const Eigen::VectorXd& held, const Eigen::VectorXd& held_before, const Inputs& inputs,
                             Eigen::Index t) {
    const FactorExposure& today = factor_dollars[static_cast<std::size_t>(row)];
    Eigen::RowVectorXd net = Eigen::RowVectorXd::Zero(today.dollars.cols());
    double alone = 0.0;
    for (Eigen::Index i = 0; i < held.size(); ++i) {
        const double change = held(i) - held_before(i);
        if (change == 0.0) {
            continue;
        }
        const Eigen::Index j = exposure_row(today, i);
        if (j >= 0) {
            net += change * today.dollars.row(j);
            continue;
        }
        const FactorExposure* before = row > 0 ? &factor_dollars[static_cast<std::size_t>(row - 1)] : nullptr;
        const Eigen::Index k = before ? exposure_row(*before, i) : -1;
        if (k < 0) {
            throw InputError(std::string("backtest: trade on day ") + inputs.spread.dates[static_cast<std::size_t>(t)] +
                             " of a stock without factor loadings");
        }
        alone += std::abs(change) * before->dollars.row(k).cwiseAbs().sum();
    }
    return net.cwiseAbs().sum() + alone;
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

Eigen::MatrixXd daily_volume(const Eigen::MatrixXd& dollar_volume, int days, bool median) {
    Eigen::MatrixXd out = Eigen::MatrixXd::Constant(dollar_volume.rows(), dollar_volume.cols(), kNaN);
    std::vector<double> window;
    for (Eigen::Index i = 0; i < dollar_volume.cols(); ++i) {
        for (Eigen::Index t = 1; t < dollar_volume.rows(); ++t) {
            window.clear();
            for (Eigen::Index s = std::max<Eigen::Index>(0, t - days); s < t; ++s) {
                if (!std::isnan(dollar_volume(s, i))) {
                    window.push_back(dollar_volume(s, i));
                }
            }
            if (static_cast<int>(window.size()) < days / 2 || window.empty()) {
                continue;
            }
            double v = 0.0;
            if (median) {
                v = nan_median(window);
            } else {
                for (double x : window) {
                    v += x;
                }
                v /= static_cast<double>(window.size());
            }
            out(t, i) = v > 0.0 ? v : kNaN;
        }
    }
    return out;
}

Eigen::MatrixXd rolling_volatility(const Eigen::MatrixXd& returns, int days) {
    Eigen::MatrixXd out = Eigen::MatrixXd::Constant(returns.rows(), returns.cols(), kNaN);
    std::vector<double> window;
    for (Eigen::Index i = 0; i < returns.cols(); ++i) {
        for (Eigen::Index t = 1; t < returns.rows(); ++t) {
            window.clear();
            for (Eigen::Index s = std::max<Eigen::Index>(0, t - days); s < t; ++s) {
                if (!std::isnan(returns(s, i))) {
                    window.push_back(returns(s, i));
                }
            }
            if (static_cast<int>(window.size()) < std::max(days / 2, 2)) {
                continue;
            }
            double mean = 0.0;
            for (double x : window) {
                mean += x;
            }
            mean /= static_cast<double>(window.size());
            double ss = 0.0;
            for (double x : window) {
                ss += (x - mean) * (x - mean);
            }
            out(t, i) = std::sqrt(ss / static_cast<double>(window.size() - 1));
        }
    }
    return out;
}

Backtest backtest(const Signals& signals, const Inputs& inputs, int delay, const TradeParams& trade) {
    const CostModel& cost = trade.cost;
    if (inputs.spread.values.size() == 0) {
        throw InputError("backtest: the inputs have no spread");
    }
    if (delay < 0) {
        throw InputError("backtest: delay must be 0 or more days");
    }
    const bool impact = cost.impact_eta != 0.0;
    if (impact && inputs.dollar_volume.values.size() == 0) {
        throw InputError("backtest: the impact needs dollar_volume.csv");
    }

    const Eigen::Index n_days = signals.s_score.rows();
    const Eigen::Index n_stocks = signals.s_score.cols();
    const Eigen::MatrixXd pos = positions(signals.s_score, trade);

    Eigen::MatrixXd volume, vol;
    if (impact) {
        volume = daily_volume(inputs.dollar_volume.values, cost.volume_days, cost.volume_median);
        if (cost.impact_on_vol) {
            vol = rolling_volatility(inputs.returns.values, cost.vol_days);
        }
    }
    DayMedianFill spread(inputs.spread.values);
    DayMedianFill volume_fill(volume);
    DayMedianFill vol_fill(vol);

    const Eigen::VectorXd zeros = Eigen::VectorXd::Zero(n_days);
    const Eigen::VectorXi izeros = Eigen::VectorXi::Zero(n_days);
    Backtest out{zeros, zeros, zeros, zeros, zeros, zeros, zeros, izeros, izeros, izeros, zeros, izeros};
    Eigen::VectorXd held_before = Eigen::VectorXd::Zero(n_stocks);
    const Eigen::Index n_etfs = inputs.etf_returns.values.cols();
    Eigen::VectorXd etf_before = Eigen::VectorXd::Zero(n_etfs);
    const auto fail = [&inputs](Eigen::Index t, const char* what) {
        throw InputError(std::string("backtest: trade on day ") + inputs.spread.dates[static_cast<std::size_t>(t)] +
                         " without any " + what);
    };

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

        double spread_cost = 0.0;
        double impact_cost = 0.0;
        int trades = 0;
        for (Eigen::Index i = 0; i < n_stocks; ++i) {
            const double change = std::abs(held(i) - held_before(i));
            if (change == 0.0) {
                continue;
            }
            const double sp = spread(t, i);
            if (std::isnan(sp)) {
                fail(t, "spread estimate");
            }
            spread_cost += change * (cost.spread_bps < 0.0 ? sp / 2.0 : cost.spread_bps * 1e-4);
            if (impact) {
                const double v = volume_fill(t, i);
                if (std::isnan(v)) {
                    fail(t, "daily volume");
                }
                double scale = sp;
                if (cost.impact_on_vol) {
                    scale = vol_fill(t, i);
                    if (std::isnan(scale)) {
                        fail(t, "volatility");
                    }
                }
                const double participation = trade.lam * cost.capital * change / v;
                impact_cost += change * cost.impact_eta * scale * std::pow(participation / 0.01, cost.impact_exp);
            }
            trades += static_cast<int>(change);
        }

        // Net ETF position: each held stock is short beta dollars of its sector ETF (ETF and two_stage)
        Eigen::VectorXd etf = Eigen::VectorXd::Zero(n_etfs);
        if (row >= 0 && signals.beta.size() > 0) {
            for (Eigen::Index i = 0; i < n_stocks; ++i) {
                const double b = signals.beta(row, i);
                if (held(i) != 0.0 && !std::isnan(b)) {
                    etf(static_cast<Eigen::Index>(inputs.sector.values(row, i))) -= held(i) * b;
                }
            }
        }
        double hedge_traded = (etf - etf_before).cwiseAbs().sum();
        if (row >= 0 && !signals.factor_dollars.empty()) {
            hedge_traded += eigenportfolio_traded(signals.factor_dollars, row, held, held_before, inputs, t);
        }
        const double short_dollars = (-held.array()).max(0.0).sum() + (-etf.array()).max(0.0).sum();

        out.pnl_gross(t) = trade.lam * gross;
        out.spread_cost(t) = trade.lam * spread_cost;
        out.impact_cost(t) = trade.lam * impact_cost;
        out.etf_cost(t) = trade.lam * hedge_traded * cost.etf_bps * 1e-4;
        out.borrow_cost(t) = trade.lam * short_dollars * cost.borrow_bps * 1e-4 / kTradingDays;
        out.cost(t) = out.spread_cost(t) + out.impact_cost(t) + out.etf_cost(t) + out.borrow_cost(t);
        out.pnl_net(t) = out.pnl_gross(t) - out.cost(t);
        out.n_long(t) = static_cast<int>((held.array() == 1.0).count());
        out.n_short(t) = static_cast<int>((held.array() == -1.0).count());
        out.trades(t) = trades;
        out.turnover(t) = trade.lam * trades;
        out.n_entries(t) = static_cast<int>((held.array() != 0.0 && held_before.array() == 0.0).count());
        held_before = held;
        etf_before = etf;
    }
    return out;
}

}  // namespace engine
