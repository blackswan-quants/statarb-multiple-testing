#include "engine/signals.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

#include "engine/ou.hpp"
#include "engine/pca.hpp"
#include "engine/regression.hpp"

namespace engine {

namespace {

constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

Signals empty_signals(Eigen::Index n_days, Eigen::Index n_stocks) {
    const Eigen::MatrixXd nan = Eigen::MatrixXd::Constant(n_days, n_stocks, kNaN);
    return Signals{nan, nan, nan, nan, nan, nan, Eigen::VectorXi()};
}

// Rules 1-3 shared by ETF and PCA: in the index on day t, a full window of real returns.
bool stock_window_ok(const Inputs& in, Eigen::Index t, Eigen::Index i, Eigen::Index first, int window) {
    return in.in_index.values(t, i) == 1.0 && !in.returns.values.col(i).segment(first, window).hasNaN() &&
           !in.no_trade.values.col(i).segment(first, window).any();
}

void store_ou(Signals& out, Eigen::Index t, Eigen::Index i, const OuFit& ou) {
    out.kappa(t, i) = ou.kappa;
    out.m(t, i) = ou.m;
    out.sigma_eq(t, i) = ou.sigma_eq;
    out.s_score(t, i) = ou.s_score;
}

// Paper, eq. 18: s = (X_last - (m - mean m)) / sigma_eq = s_uncentred + mean m / sigma_eq
void center_row(Signals& out, Eigen::Index t) {
    double sum = 0.0;
    int count = 0;
    for (Eigen::Index i = 0; i < out.m.cols(); ++i) {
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

void check_delay(int delay) {
    if (delay < 0) {
        throw InputError("signals: delay must be 0 or more days");
    }
}

void check_window(int window, int min) {
    if (window < min) {
        throw InputError("signals: window must be at least " + std::to_string(min) + " days");
    }
}

}  // namespace

Signals compute_signals(const Inputs& in, const Params& params) {
    const int window = params.window;
    check_window(window, 5);
    check_delay(params.delay);
    check_inputs(in);

    const Eigen::Index n_days = in.returns.values.rows();
    const Eigen::Index n_stocks = in.returns.values.cols();
    Signals out = empty_signals(n_days, n_stocks);

    for (Eigen::Index t = window; t < n_days; ++t) {
        const Eigen::Index first = t - window;  // window = rows first .. t-1
        for (Eigen::Index i = 0; i < n_stocks; ++i) {
            // Rule 1 (ETF): a sector on day t
            const double sec = in.sector.values(t, i);
            if (std::isnan(sec) || !stock_window_ok(in, t, i, first, window)) {
                continue;
            }
            const auto etf = static_cast<Eigen::Index>(sec);
            if (etf < 0 || etf >= in.etf_returns.values.cols()) {
                throw InputError("compute_signals: sector index out of range");
            }
            const Eigen::VectorXd factor = in.etf_returns.values.col(etf).segment(first, window);
            if (factor.hasNaN()) {
                continue;
            }

            const FactorRegression fit = regress_on_factor(in.returns.values.col(i).segment(first, window), factor);
            out.beta(t, i) = fit.beta;
            store_ou(out, t, i, fit_ou_from_residuals(fit.residuals, params.b_max));
            const Eigen::Index d = t + params.delay;  // first day the position is held
            if (d < n_days) {
                out.hedged_return(t, i) = in.returns.values(d, i) - fit.beta * in.etf_returns.values(d, etf);
            }
        }
        if (params.center_m) {
            center_row(out, t);
        }
    }
    return out;
}

Signals compute_pca_signals(const Inputs& in, const Params& params, const PcaParams& pca) {
    const int window = params.window;
    check_window(window, 5);
    check_window(pca.corr_window, 2);
    check_delay(params.delay);
    check_inputs(in);

    const Eigen::Index n_days = in.returns.values.rows();
    const Eigen::Index n_stocks = in.returns.values.cols();
    Signals out = empty_signals(n_days, n_stocks);
    out.n_factors = Eigen::VectorXi::Zero(n_days);

    for (Eigen::Index t = std::max(window, pca.corr_window); t < n_days; ++t) {
        const DailyPca p = pca_on_day(in, t, pca.corr_window);
        if (p.members.empty()) {
            continue;
        }
        const int k = std::min(n_factors(p.eigenvalues, pca.corr_window, pca.factors),
                               static_cast<int>(p.eigenvalues.size()));
        out.n_factors(t) = k;

        // Eigenportfolio weights Q_ij = v_ij / sigma_i (members x k)
        const Eigen::MatrixXd Q = p.eigenvectors.leftCols(k).array().colwise() / p.sigma.array();

        // Member returns over the regression window (rows t-window .. t-1) and on day d = t + delay
        const Eigen::Index first = t - window;
        const Eigen::Index d = t + params.delay;
        const auto n_members = static_cast<Eigen::Index>(p.members.size());
        Eigen::MatrixXd R(window, n_members);
        Eigen::VectorXd r_held(n_members);
        for (Eigen::Index j = 0; j < n_members; ++j) {
            const Eigen::Index col = p.members[static_cast<std::size_t>(j)];
            R.col(j) = in.returns.values.col(col).segment(first, window);
            const double r = d < n_days ? in.returns.values(d, col) : 0.0;
            r_held(j) = std::isnan(r) ? 0.0 : r;  // a member gone on day d counts as 0
        }
        const Eigen::MatrixXd F = R * Q;                         // window x k factor returns
        const Eigen::VectorXd F_held = Q.transpose() * r_held;  // factor returns on day d

        for (Eigen::Index i = 0; i < n_stocks; ++i) {
            if (!stock_window_ok(in, t, i, first, window)) {
                continue;
            }
            const MultiFactorRegression fit =
                regress_on_factors(in.returns.values.col(i).segment(first, window), F);
            store_ou(out, t, i, fit_ou_from_residuals(fit.residuals, params.b_max));
            if (d < n_days) {
                out.hedged_return(t, i) = in.returns.values(d, i) - fit.beta.dot(F_held);
            }
        }
        if (params.center_m) {
            center_row(out, t);
        }
    }
    return out;
}

}  // namespace engine
