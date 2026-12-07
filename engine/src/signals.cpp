#include "engine/signals.hpp"

#include <cmath>
#include <limits>

#include "engine/ou.hpp"
#include "engine/regression.hpp"

namespace engine {

namespace {

void check_same_shape(const Table& ref, const Table& other, const char* name) {
    if (other.dates != ref.dates) {
        throw InputError(std::string("compute_signals: ") + name + " has different dates from returns");
    }
    if (other.columns != ref.columns) {
        throw InputError(std::string("compute_signals: ") + name + " has different tickers from returns");
    }
}

}  // namespace

Signals compute_signals(const Inputs& in, const Params& params) {
    const int window = params.window;
    if (window < 5) {
        throw InputError("compute_signals: window must be at least 5 days");
    }
    check_same_shape(in.returns, in.in_index, "in_index");
    check_same_shape(in.returns, in.no_trade, "no_trade");
    check_same_shape(in.returns, in.sector, "sector");
    if (in.etf_returns.dates != in.returns.dates) {
        throw InputError("compute_signals: etf_returns has different dates from returns");
    }

    const Eigen::Index n_days = in.returns.values.rows();
    const Eigen::Index n_stocks = in.returns.values.cols();
    const double nan = std::numeric_limits<double>::quiet_NaN();
    const Eigen::MatrixXd empty = Eigen::MatrixXd::Constant(n_days, n_stocks, nan);
    Signals out{empty, empty, empty, empty, empty};

    for (Eigen::Index t = window; t < n_days; ++t) {
        const Eigen::Index first = t - window;  // window = rows first .. t-1
        for (Eigen::Index i = 0; i < n_stocks; ++i) {
            // Rule 1: in the index and with a sector on day t
            const double sec = in.sector.values(t, i);
            if (in.in_index.values(t, i) != 1.0 || std::isnan(sec)) {
                continue;
            }
            const auto etf = static_cast<Eigen::Index>(sec);
            if (etf < 0 || etf >= in.etf_returns.values.cols()) {
                throw InputError("compute_signals: sector index out of range");
            }

            const Eigen::VectorXd stock = in.returns.values.col(i).segment(first, window);
            const Eigen::VectorXd factor = in.etf_returns.values.col(etf).segment(first, window);
            // Rules 2 and 3: a full window of real returns for the stock and its ETF
            if (stock.hasNaN() || factor.hasNaN() || in.no_trade.values.col(i).segment(first, window).any()) {
                continue;
            }

            const FactorRegression fit = regress_on_factor(stock, factor);
            const OuFit ou = fit_ou_from_residuals(fit.residuals, params.b_max);
            out.beta(t, i) = fit.beta;
            out.kappa(t, i) = ou.kappa;
            out.m(t, i) = ou.m;
            out.sigma_eq(t, i) = ou.sigma_eq;
            out.s_score(t, i) = ou.s_score;
        }

        // Paper, eq. 18: s = (X_last - (m - mean m)) / sigma_eq = s_uncentred + mean m / sigma_eq
        if (params.center_m) {
            double sum = 0.0;
            int count = 0;
            for (Eigen::Index i = 0; i < n_stocks; ++i) {
                if (!std::isnan(out.m(t, i))) {
                    sum += out.m(t, i);
                    ++count;
                }
            }
            if (count > 0) {
                const double mean_m = sum / count;
                out.s_score.row(t) += (mean_m / out.sigma_eq.row(t).array()).matrix();
            }
        }
    }
    return out;
}

}  // namespace engine
