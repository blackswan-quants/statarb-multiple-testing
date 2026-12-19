#pragma once

#include <vector>

#include <Eigen/Dense>

#include "engine/factors.hpp"
#include "engine/inputs.hpp"
#include "engine/ou.hpp"

namespace engine {

// PCA factors (paper, section 2.1). The defaults are the project's: one-year correlation, Marchenko-Pastur.
struct PcaParams {
    int corr_window = 252;  // days in the correlation window
    FactorChoice factors;   // how many principal components to keep
};

// Factor model whose residuals feed the signal.
enum class FactorModel {
    Etf,       // one sector ETF per stock (the paper's baseline)
    Pca,       // eigenportfolios of the correlation of the stock returns (paper, section 2)
    TwoStage,  // sector ETF, then eigenportfolios of the correlation of the ETF residuals
};

// Rule that turns the residuals of a window into the s-score.
enum class SignalRule {
    Ou,      // OU fit, kappa filter and centring (paper)
    Zscore,  // ablation: zscore_score, no AR(1), no filter, no centring
    Naked,   // ablation: naked_score, no AR(1), no filter, no centring
};

// Strategy parameters. The defaults are the ETF version of Avellaneda and Lee (2010).
struct Params {
    int window = 60;          // days in each estimation window
    double b_max = kBMax;     // kappa filter: trade only if 0 < b < b_max (kappa > 252 / 30)
    bool center_m = true;     // subtract the cross-sectional mean of m before the s-score (paper, eq. 18)
    int delay = 0;            // days between the decision row and the first day held (0 = paper, 1 = t+1 check)
    FactorModel factors = FactorModel::Etf;
    PcaParams pca;            // used by FactorModel::Pca and FactorModel::TwoStage
    SignalRule signal = SignalRule::Ou;
};

// Loadings on the common factors of one row (PCA, two_stage), in dollars, for the hedge trading cost.
// Kept only for the stocks with an s-score that row, the only ones a trade can touch: a full
// days x tickers x factors array would take hundreds of MB.
struct FactorExposure {
    std::vector<Eigen::Index> stocks;  // columns with an s-score on that row, increasing
    Eigen::MatrixXd dollars;           // stocks x k: beta_ik * sum_l |Q_lk|, dollars of eigenportfolio k per $ of stock i
};

// Rolling estimates, one row per day and one column per ticker; NaN where the stock is not estimated.
struct Signals {
    Eigen::MatrixXd beta;           // loading on the sector ETF (ETF, two_stage; NaN for PCA)
    Eigen::MatrixXd kappa;          // mean-reversion speed (NaN unless 0 < b < 1)
    Eigen::MatrixXd m;              // equilibrium level, not centred (NaN unless 0 < b < 1)
    Eigen::MatrixXd sigma_eq;       // equilibrium std (NaN unless 0 < b < 1)
    Eigen::MatrixXd s_score;        // s-score, centred if params.center_m (NaN unless the window passes the filter)
    Eigen::MatrixXd hedged_return;  // return on day t + delay of 1 $ of stock hedged with the loadings of row t
    Eigen::VectorXi n_factors;      // PCA, two_stage: factors kept on each day (0 before the first full window)
    std::vector<FactorExposure> factor_dollars;  // PCA, two_stage: one per row (empty rows before the first
                                                 // full window); empty for ETF
};

// Ablation signal `zscore` (docs/grid.md): cumulate the residuals of one window, X_k = sum_{j<=k} eps_j,
// and return s = (X_last - mean X) / std X, std with n - 1 degrees of freedom. No AR(1) fit.
double zscore_score(const Eigen::VectorXd& residuals);

// Ablation signal `naked` (docs/grid.md): sum of the last 5 residuals of one window over
// (std of the window's residuals x sqrt 5), std with n - 1 degrees of freedom. A weekly reversal, no
// reversion model.
double naked_score(const Eigen::VectorXd& residuals);

// Rolling factor regression and OU fit for every day and stock.
//
// Row t uses the `window` returns of days t-window .. t-1 only (the convention of
// person C's prototype), so nothing from day t or later enters the estimate of row t.
//
// A stock is estimated on day t only if
//   1. it is in the index on day t (and, with ETF or two_stage factors, has a sector on day t);
//   2. the stock (and its sector ETF) have a return on all `window` days;
//   3. none of those days is a no-trade day for the stock (its 0 return is not a real price).
// Otherwise its row t is NaN. The first `window` rows are always NaN.
//
// Factors (params.factors), with d = t + delay the first day a position decided on row t is held:
//   Etf: regression on the sector ETF; hedged_return(t, i) = r_i(d) - beta_i r_ETF(d).
//   Pca: PCA of the correlation of days t-corr_window .. t-1 (pca_on_day), k factors (n_factors),
//        eigenportfolios Q_j = v_j / sigma, factor returns F_j(s) = sum_i Q_ij R_i(s); each stock is
//        regressed on the k factors and hedged_return(t, i) = r_i(d) - sum_j beta_ij F_j(d), where a member
//        with no return on day d counts as 0 in F_j(d). Rows before max(window, corr_window) are NaN.
//   TwoStage: on day t, each stock with a full corr_window and a sector is regressed on its ETF over days
//        t-corr_window .. t-1; PCA of the correlation of those residuals, k factors (n_factors), G_j(s) =
//        sum_i Q_ij e_i(s). Each stock is regressed on its ETF and the k factors G together over the window:
//        hedged_return(t, i) = r_i(d) - beta_i r_ETF(d) - sum_j b_ij G_j(d), with e_i(d) = r_i(d) - b_i r_ETF(d)
//        on the beta of the correlation window (0 if missing). Needs window <= corr_window.
// The loadings are those of row t; hedged_return is NaN if a return of day d is missing or d is past the
// last row.
//
// Signal (params.signal): Ou fits the OU process to the cumulated residuals (fit_ou_from_residuals) and
// keeps the s-score only if 0 < b < b_max; Zscore and Naked set s_score from the residuals alone, with
// kappa, m and sigma_eq NaN, and ignore b_max and center_m.
//
// With center_m (Ou only), the s-score of day t uses m_i minus the mean of m over every stock
// with a defined m on day t (Avellaneda and Lee, 2010, eq. 18):
//   s_i = (X_last - (m_i - mean_j m_j)) / sigma_eq_i
//
// Throws
//   InputError if the tables do not have the same dates, the stock tables the same
//   tickers, the window is shorter than 5 days, or two_stage has window > corr_window.
Signals compute_signals(const Inputs& in, const Params& params = Params{});

}  // namespace engine
