#include "engine/signals.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numeric>
#include <utility>
#include <vector>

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

double sample_std(const Eigen::VectorXd& x) {
    return std::sqrt((x.array() - x.mean()).square().sum() / static_cast<double>(x.size() - 1));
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

// Common factors of day t (PCA, two_stage): window x k returns over the regression window and their returns
// on day d.
struct DayFactors {
    Eigen::MatrixXd F;
    Eigen::VectorXd F_held;
    Eigen::RowVectorXd gross;  // sum_l |Q_lk|: dollars of stock in one unit of eigenportfolio k
};

// Eigenportfolio weights Q_ij = v_ij / sigma_i (members x k), k by the factor rule of params.pca.
Eigen::MatrixXd eigenportfolio_weights(const DailyPca& p, const PcaParams& pca) {
    const int k = std::min(n_factors(p.eigenvalues, pca.corr_window, pca.factors),
                           static_cast<int>(p.eigenvalues.size()));
    return p.eigenvectors.leftCols(k).array().colwise() / p.sigma.array();
}

// Eigenportfolios of day t (paper, section 2.1). False if fewer than two stocks enter the PCA.
bool eigenportfolio_factors(const Inputs& in, Eigen::Index t, const Params& params, DayFactors& day) {
    const DailyPca p = pca_on_day(in, t, params.pca.corr_window);
    if (p.members.empty()) {
        return false;
    }
    const Eigen::MatrixXd Q = eigenportfolio_weights(p, params.pca);

    // Member returns over the regression window (rows t-window .. t-1) and on day d = t + delay
    const Eigen::Index n_days = in.returns.values.rows();
    const Eigen::Index first = t - params.window;
    const Eigen::Index d = t + params.delay;
    const auto n_members = static_cast<Eigen::Index>(p.members.size());
    Eigen::MatrixXd R(params.window, n_members);
    Eigen::VectorXd r_held(n_members);
    for (Eigen::Index j = 0; j < n_members; ++j) {
        const Eigen::Index col = p.members[static_cast<std::size_t>(j)];
        R.col(j) = in.returns.values.col(col).segment(first, params.window);
        const double r = d < n_days ? in.returns.values(d, col) : 0.0;
        r_held(j) = std::isnan(r) ? 0.0 : r;  // a member gone on day d counts as 0
    }
    day.F = R * Q;                         // window x k factor returns
    day.gross = Q.cwiseAbs().colwise().sum();
    day.F_held = Q.transpose() * r_held;  // factor returns on day d
    return true;
}

// Sector ETF of stock i on day t (rule 1 of the ETF model). False if the stock has no sector on day t or its
// ETF misses a return on rows first .. first + len - 1.
bool sector_etf(const Inputs& in, Eigen::Index t, Eigen::Index i, Eigen::Index first, int len, Eigen::Index& etf) {
    const double sec = in.sector.values(t, i);
    if (std::isnan(sec)) {
        return false;
    }
    etf = static_cast<Eigen::Index>(sec);
    if (etf < 0 || etf >= in.etf_returns.values.cols()) {
        throw InputError("compute_signals: sector index out of range");
    }
    return !in.etf_returns.values.col(etf).segment(first, len).hasNaN();
}

// two_stage factors of day t: regress every stock on its sector ETF over days t-corr_window .. t-1, then
// eigenportfolios of the correlation of those residuals. G_j(s) = sum_i Q_ij e_i(s) over the regression
// window; on day d, e_i(d) = r_i(d) - b_i r_ETF(d) with the beta of the correlation window, a member with no
// return on day d counting as 0. False if fewer than two stocks qualify.
bool two_stage_factors(const Inputs& in, Eigen::Index t, const Params& params, DayFactors& day) {
    const int corr = params.pca.corr_window;
    const Eigen::Index first = t - corr;
    const Eigen::Index n_days = in.returns.values.rows();
    const Eigen::Index d = t + params.delay;

    Eigen::MatrixXd E(corr, in.returns.values.cols());  // residuals of the members, filled from the left
    Eigen::VectorXd e_held(in.returns.values.cols());
    Eigen::Index n = 0;
    for (Eigen::Index i = 0; i < in.returns.values.cols(); ++i) {
        Eigen::Index etf = 0;
        if (!stock_window_ok(in, t, i, first, corr) || !sector_etf(in, t, i, first, corr, etf)) {
            continue;
        }
        const FactorRegression reg = regress_on_factor(in.returns.values.col(i).segment(first, corr),
                                                       in.etf_returns.values.col(etf).segment(first, corr));
        E.col(n) = reg.residuals;
        const double e = d < n_days ? in.returns.values(d, i) - reg.beta * in.etf_returns.values(d, etf) : 0.0;
        e_held(n) = std::isnan(e) ? 0.0 : e;
        ++n;
    }
    if (n < 2) {
        return false;
    }
    const DailyPca p = correlation_pca(E.leftCols(n));
    const Eigen::MatrixXd Q = eigenportfolio_weights(p, params.pca);
    day.F = E.leftCols(n).bottomRows(params.window) * Q;
    day.gross = Q.cwiseAbs().colwise().sum();
    day.F_held = Q.transpose() * e_held.head(n);
    return true;
}

// Regression of stock i over the window of row t: its residuals, ETF beta and hedged return on day d.
struct StockFit {
    Eigen::VectorXd residuals;
    double beta = kNaN;    // loading on the sector ETF (ETF, two_stage)
    double hedged = kNaN;  // NaN if d is past the last row or a return of day d is missing
    Eigen::VectorXd loadings;  // on the common factors (PCA, two_stage)
};

// False if the stock cannot be estimated with these factors (ETF, two_stage: no sector or a missing ETF
// return).
bool fit_stock(const Inputs& in, Eigen::Index t, Eigen::Index i, const Params& params, const DayFactors& day,
               StockFit& fit) {
    const Eigen::Index first = t - params.window;
    const Eigen::Index d = t + params.delay;
    const bool held = d < in.returns.values.rows();
    const Eigen::VectorXd stock = in.returns.values.col(i).segment(first, params.window);

    if (params.factors == FactorModel::Pca) {
        const MultiFactorRegression reg = regress_on_factors(stock, day.F);
        fit.residuals = reg.residuals;
        fit.loadings = reg.beta;
        if (held) {
            fit.hedged = in.returns.values(d, i) - reg.beta.dot(day.F_held);
        }
        return true;
    }

    // Rule 1 (ETF, two_stage): a sector on day t
    Eigen::Index etf = 0;
    if (!sector_etf(in, t, i, first, params.window, etf)) {
        return false;
    }
    const Eigen::VectorXd factor = in.etf_returns.values.col(etf).segment(first, params.window);

    if (params.factors == FactorModel::TwoStage) {
        const auto k = day.F.cols();
        Eigen::MatrixXd X(params.window, 1 + k);
        X.col(0) = factor;
        X.rightCols(k) = day.F;
        const MultiFactorRegression reg = regress_on_factors(stock, X);
        fit.residuals = reg.residuals;
        fit.beta = reg.beta(0);
        fit.loadings = reg.beta.tail(k);
        if (held) {
            fit.hedged = in.returns.values(d, i) - reg.beta(0) * in.etf_returns.values(d, etf) -
                         reg.beta.tail(k).dot(day.F_held);
        }
        return true;
    }
    const FactorRegression reg = regress_on_factor(stock, factor);
    fit.residuals = reg.residuals;
    fit.beta = reg.beta;
    if (held) {
        fit.hedged = in.returns.values(d, i) - reg.beta * in.etf_returns.values(d, etf);
    }
    return true;
}

}  // namespace

double zscore_score(const Eigen::VectorXd& residuals) {
    Eigen::VectorXd x(residuals.size());
    std::partial_sum(residuals.begin(), residuals.end(), x.begin());
    return (x(x.size() - 1) - x.mean()) / sample_std(x);
}

double naked_score(const Eigen::VectorXd& residuals) {
    return residuals.tail(5).sum() / (sample_std(residuals) * std::sqrt(5.0));
}

Signals compute_signals(const Inputs& in, const Params& params) {
    const int window = params.window;
    const bool common = params.factors != FactorModel::Etf;  // common factors of the day (PCA, two_stage)
    check_window(window, 5);
    if (common) {
        check_window(params.pca.corr_window, 2);
    }
    if (params.factors == FactorModel::TwoStage && window > params.pca.corr_window) {
        throw InputError("signals: two_stage needs window <= corr_window");
    }
    check_delay(params.delay);
    check_inputs(in);

    const Eigen::Index n_days = in.returns.values.rows();
    const Eigen::Index n_stocks = in.returns.values.cols();
    Signals out = empty_signals(n_days, n_stocks);
    if (common) {
        out.n_factors = Eigen::VectorXi::Zero(n_days);
        out.factor_dollars.resize(static_cast<std::size_t>(n_days));
    }

    for (Eigen::Index t = common ? std::max(window, params.pca.corr_window) : window; t < n_days; ++t) {
        DayFactors day;
        if (common) {
            const bool ok = params.factors == FactorModel::Pca ? eigenportfolio_factors(in, t, params, day)
                                                                : two_stage_factors(in, t, params, day);
            if (!ok) {
                continue;
            }
            out.n_factors(t) = static_cast<int>(day.F.cols());
        }
        const Eigen::Index first = t - window;  // window = rows first .. t-1
        std::vector<std::pair<Eigen::Index, Eigen::VectorXd>> loadings;  // common factors of the fitted stocks
        for (Eigen::Index i = 0; i < n_stocks; ++i) {
            StockFit fit;
            if (!stock_window_ok(in, t, i, first, window) || !fit_stock(in, t, i, params, day, fit)) {
                continue;
            }
            out.beta(t, i) = fit.beta;
            switch (params.signal) {
                case SignalRule::Ou:
                    store_ou(out, t, i, fit_ou_from_residuals(fit.residuals, params.b_max));
                    break;
                case SignalRule::Zscore:
                    out.s_score(t, i) = zscore_score(fit.residuals);
                    break;
                case SignalRule::Naked:
                    out.s_score(t, i) = naked_score(fit.residuals);
                    break;
            }
            out.hedged_return(t, i) = fit.hedged;
            if (common) {
                loadings.emplace_back(i, fit.loadings);
            }
        }
        if (params.center_m && params.signal == SignalRule::Ou) {
            center_row(out, t);
        }
        if (common) {  // dollar loadings of the stocks with an s-score, the only ones a trade can touch
            FactorExposure& e = out.factor_dollars[static_cast<std::size_t>(t)];
            for (const auto& [i, b] : loadings) {
                if (!std::isnan(out.s_score(t, i))) {
                    e.stocks.push_back(i);
                }
            }
            e.dollars.resize(static_cast<Eigen::Index>(e.stocks.size()), day.gross.size());
            Eigen::Index j = 0;
            for (const auto& [i, b] : loadings) {
                if (!std::isnan(out.s_score(t, i))) {
                    e.dollars.row(j++) = b.transpose().cwiseProduct(day.gross);
                }
            }
        }
    }
    return out;
}

}  // namespace engine
