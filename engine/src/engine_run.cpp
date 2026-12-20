// engine_run: read the engine inputs, compute the rolling signals and print timings and checks.
//
// Usage: engine_run [data_dir] [--window N] [--b-max X] [--no-center] [--delay D] [--corr-window N]
//                   [--pca [mp | fixed K | variance X]] [--two-stage [mp | fixed K | variance X]]
//                   [--signal ou | zscore | naked] [--s-bo X] [--s-so X] [--s-bc X] [--s-sc X] [--lam X]
//                   [--spread abdi_ranaldo | BPS] [--impact spread | vol] [--impact-eta X] [--impact-exp X]
//                   [--vol-days N] [--capital X] [--volume median | mean] [--volume-days N] [--etf-bps X]
//                   [--borrow-bps X] [--out pnl.csv]
//   data_dir defaults to data/engine (run it from the repository root).
//   --pca uses eigenportfolios instead of the sector ETFs; the number of factors is the Marchenko-Pastur
//   edge by default, or K fixed factors, or the fewest explaining a share X of the variance.
//   --two-stage regresses on the sector ETF, then on the eigenportfolios of the ETF residuals (same rules).
//   --signal picks the s-score: the OU fit (paper, default) or the zscore / naked ablations, which skip the
//   kappa filter and the centring.
//   --out runs the backtest and writes the daily columns of the trial log (docs/trials.md): date, pnl_gross,
//   pnl_net, turnover, cost, pnl_net_low, pnl_net_high, n_open, n_entries. Thresholds, lam and the cost
//   default to the paper and costs.BASE (ADR 0001: 3 bps half spread, Almgren et al. 2005 impact, hedge and
//   borrow cost; needs dollar_volume.csv);
//   each flag is named after a key of the config of statarb/grid.py (--corr-window is pca_window, factors
//   is --pca / --two-stage).
//   The line "effective {json}" echoes every parameter used, with the keys of that config and the first and
//   last date as start and end: the trial wrapper (grid.cpp_engine) refuses a run whose echo differs.

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <exception>
#include <stdexcept>
#include <string>
#include <vector>

#include "engine/backtest.hpp"
#include "engine/inputs.hpp"
#include "engine/signals.hpp"

namespace {

using Clock = std::chrono::steady_clock;

double seconds_since(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}

// Quantile q in [0, 1] of the values (nearest rank); NaN if there are none.
double quantile(std::vector<double> values, double q) {
    if (values.empty()) {
        return std::nan("");
    }
    const auto k = static_cast<std::size_t>(q * static_cast<double>(values.size() - 1));
    std::nth_element(values.begin(), values.begin() + static_cast<std::ptrdiff_t>(k), values.end());
    return values[k];
}

// Non-NaN entries of the rows from `first` on.
std::vector<double> defined(const Eigen::MatrixXd& m, Eigen::Index first) {
    std::vector<double> out;
    for (Eigen::Index t = first; t < m.rows(); ++t) {
        for (Eigen::Index i = 0; i < m.cols(); ++i) {
            if (!std::isnan(m(t, i))) {
                out.push_back(m(t, i));
            }
        }
    }
    return out;
}

// Number of non-NaN entries in each row from `first` on.
std::vector<double> count_per_row(const Eigen::MatrixXd& m, Eigen::Index first) {
    std::vector<double> out;
    for (Eigen::Index t = first; t < m.rows(); ++t) {
        out.push_back(static_cast<double>((m.row(t).array() == m.row(t).array()).count()));
    }
    return out;
}

void print_quantiles(const char* name, const std::vector<double>& v) {
    std::printf("%-22s p05 %8.3f   p50 %8.3f   p95 %8.3f   (n = %zu)\n", name, quantile(v, 0.05), quantile(v, 0.5),
                quantile(v, 0.95), v.size());
}

// Name of the factor model in the grid config: etf, pca_mp, pca_15, pca_var55, two_stage (docs/grid.md).
std::string factors_name(const engine::Params& p) {
    if (p.factors == engine::FactorModel::Etf) {
        return "etf";
    }
    const engine::FactorChoice& c = p.pca.factors;
    const std::string rule = c.rule == engine::FactorRule::MarchenkoPastur ? "mp"
                             : c.rule == engine::FactorRule::Fixed
                                 ? std::to_string(c.fixed)
                                 : "var" + std::to_string(std::lround(100 * c.variance));
    if (p.factors == engine::FactorModel::Pca) {
        return "pca_" + rule;
    }
    return rule == "mp" ? "two_stage" : "two_stage_" + rule;
}

// One line of JSON with every parameter the run used, keys as the config of statarb/grid.py.
void print_effective(const engine::Params& p, const engine::TradeParams& trade, const engine::Inputs& in) {
    const char* signal = p.signal == engine::SignalRule::Ou       ? "ou"
                         : p.signal == engine::SignalRule::Zscore ? "zscore"
                                                                  : "naked";
    const engine::CostModel& c = trade.cost;
    std::string spread = "\"abdi_ranaldo\"";
    if (c.spread_bps >= 0) {
        char buf[32];
        std::snprintf(buf, sizeof buf, "%.17g", c.spread_bps);
        spread = buf;
    }
    char vol_days[32] = "";
    if (c.impact_on_vol) {
        std::snprintf(vol_days, sizeof vol_days, ",\"vol_days\":%d", c.vol_days);
    }
    std::printf("effective {\"factors\":\"%s\",\"pca_window\":%d,\"signal\":\"%s\",\"window\":%d,\"b_max\":%.17g,"
                "\"center_m\":%s,\"s_bo\":%.17g,\"s_so\":%.17g,\"s_bc\":%.17g,\"s_sc\":%.17g,\"lam\":%.17g,"
                "\"delay\":%d,\"cost\":{\"spread\":%s,\"impact\":\"%s\",\"impact_eta\":%.17g,\"impact_exp\":%.17g,"
                "\"capital\":%.17g,\"volume\":\"%s\",\"volume_days\":%d,\"etf_bps\":%.17g,\"borrow_bps\":%.17g%s},"
                "\"start\":\"%s\",\"end\":\"%s\"}\n",
                factors_name(p).c_str(), p.pca.corr_window, signal, p.window, p.b_max, p.center_m ? "true" : "false",
                trade.s_bo, trade.s_so, trade.s_bc, trade.s_sc, trade.lam, p.delay, spread.c_str(),
                c.impact_on_vol ? "vol" : "spread", c.impact_eta, c.impact_exp, c.capital,
                c.volume_median ? "median" : "mean", c.volume_days, c.etf_bps, c.borrow_bps, vol_days,
                in.returns.dates.front().c_str(), in.returns.dates.back().c_str());
}

}  // namespace

int main(int argc, char** argv) {
    std::string dir = "data/engine";
    engine::Params params;
    engine::PcaParams& pca = params.pca;
    std::string out_path;
    engine::TradeParams trade;
    for (int k = 1; k < argc; ++k) {
        const std::string arg = argv[k];
        if (arg == "--window" && k + 1 < argc) {
            params.window = std::stoi(argv[++k]);
        } else if (arg == "--b-max" && k + 1 < argc) {
            params.b_max = std::stod(argv[++k]);
        } else if (arg == "--delay" && k + 1 < argc) {
            params.delay = std::stoi(argv[++k]);
        } else if (arg == "--corr-window" && k + 1 < argc) {
            pca.corr_window = std::stoi(argv[++k]);
        } else if (arg == "--s-bo" && k + 1 < argc) {
            trade.s_bo = std::stod(argv[++k]);
        } else if (arg == "--s-so" && k + 1 < argc) {
            trade.s_so = std::stod(argv[++k]);
        } else if (arg == "--s-bc" && k + 1 < argc) {
            trade.s_bc = std::stod(argv[++k]);
        } else if (arg == "--s-sc" && k + 1 < argc) {
            trade.s_sc = std::stod(argv[++k]);
        } else if (arg == "--lam" && k + 1 < argc) {
            trade.lam = std::stod(argv[++k]);
        } else if (arg == "--spread" && k + 1 < argc) {
            const std::string spread = argv[++k];
            trade.cost.spread_bps = spread == "abdi_ranaldo" ? -1.0 : std::stod(spread);
        } else if (arg == "--impact" && k + 1 < argc) {
            const std::string scale = argv[++k];
            if (scale != "spread" && scale != "vol") {
                std::fprintf(stderr, "engine_run: unknown impact scale %s\n", scale.c_str());
                return 2;
            }
            trade.cost.impact_on_vol = scale == "vol";
        } else if (arg == "--impact-eta" && k + 1 < argc) {
            trade.cost.impact_eta = std::stod(argv[++k]);
        } else if (arg == "--impact-exp" && k + 1 < argc) {
            trade.cost.impact_exp = std::stod(argv[++k]);
        } else if (arg == "--vol-days" && k + 1 < argc) {
            trade.cost.vol_days = std::stoi(argv[++k]);
        } else if (arg == "--capital" && k + 1 < argc) {
            trade.cost.capital = std::stod(argv[++k]);
        } else if (arg == "--volume" && k + 1 < argc) {
            const std::string stat = argv[++k];
            if (stat != "median" && stat != "mean") {
                std::fprintf(stderr, "engine_run: unknown volume statistic %s\n", stat.c_str());
                return 2;
            }
            trade.cost.volume_median = stat == "median";
        } else if (arg == "--volume-days" && k + 1 < argc) {
            trade.cost.volume_days = std::stoi(argv[++k]);
        } else if (arg == "--etf-bps" && k + 1 < argc) {
            trade.cost.etf_bps = std::stod(argv[++k]);
        } else if (arg == "--borrow-bps" && k + 1 < argc) {
            trade.cost.borrow_bps = std::stod(argv[++k]);
        } else if (arg == "--out" && k + 1 < argc) {
            out_path = argv[++k];
        } else if (arg == "--no-center") {
            params.center_m = false;
        } else if (arg == "--pca" || arg == "--two-stage") {
            params.factors = arg == "--pca" ? engine::FactorModel::Pca : engine::FactorModel::TwoStage;
            if (k + 2 < argc && std::string(argv[k + 1]) == "fixed") {
                pca.factors = {engine::FactorRule::Fixed, std::stoi(argv[k + 2]), 0.0};
                k += 2;
            } else if (k + 2 < argc && std::string(argv[k + 1]) == "variance") {
                pca.factors = {engine::FactorRule::Variance, 0, std::stod(argv[k + 2])};
                k += 2;
            } else if (k + 1 < argc && std::string(argv[k + 1]) == "mp") {
                ++k;
            }
        } else if (arg == "--signal" && k + 1 < argc) {
            const std::string rule = argv[++k];
            if (rule == "ou") {
                params.signal = engine::SignalRule::Ou;
            } else if (rule == "zscore") {
                params.signal = engine::SignalRule::Zscore;
            } else if (rule == "naked") {
                params.signal = engine::SignalRule::Naked;
            } else {
                std::fprintf(stderr, "engine_run: unknown signal %s\n", rule.c_str());
                return 2;
            }
        } else if (!arg.empty() && arg[0] != '-') {
            dir = arg;
        } else {
            std::fprintf(stderr,
                         "usage: engine_run [data_dir] [--window N] [--b-max X] [--no-center] [--delay D] "
                         "[--corr-window N] [--pca [mp | fixed K | variance X]] "
                         "[--two-stage [mp | fixed K | variance X]] [--signal ou | zscore | naked] "
                         "[--s-bo X] [--s-so X] [--s-bc X] [--s-sc X] [--lam X] [--spread abdi_ranaldo | BPS] "
                         "[--impact spread | vol] [--impact-eta X] [--impact-exp X] [--vol-days N] [--capital X] "
                         "[--volume median | mean] [--volume-days N] [--etf-bps X] [--borrow-bps X] "
                         "[--out pnl.csv]\n");
            return 2;
        }
    }

    try {
        const auto t_read = Clock::now();
        const engine::Inputs in = engine::read_inputs(dir);
        const double read_s = seconds_since(t_read);
        print_effective(params, trade, in);

        const auto t_signals = Clock::now();
        const engine::Signals s = engine::compute_signals(in, params);
        const double signals_s = seconds_since(t_signals);

        // earlier rows have no estimate by construction
        const bool common = params.factors != engine::FactorModel::Etf;  // common factors of the day (PCA, two_stage)
        const Eigen::Index first = common ? std::max(params.window, pca.corr_window) : params.window;
        std::printf("data      %td days x %td tickers, %td ETFs, %s .. %s\n", in.returns.values.rows(),
                    in.returns.values.cols(), in.etf_returns.values.cols(), in.returns.dates.front().c_str(),
                    in.returns.dates.back().c_str());
        std::printf("files     returns, in_index, no_trade, sector, etf_returns, spread, rf%s\n",
                    in.dollar_volume.dates.empty() ? " (no dollar_volume.csv)" : ", dollar_volume");
        const char* signal = params.signal == engine::SignalRule::Ou       ? "ou"
                             : params.signal == engine::SignalRule::Zscore ? "zscore"
                                                                           : "naked";
        std::printf("params    window %d, b_max %.4f, center_m %s, delay %d, signal %s\n", params.window,
                    params.b_max, params.center_m ? "yes" : "no", params.delay, signal);
        if (common) {
            const char* rule = pca.factors.rule == engine::FactorRule::MarchenkoPastur ? "Marchenko-Pastur"
                               : pca.factors.rule == engine::FactorRule::Fixed         ? "fixed"
                                                                                       : "variance share";
            std::printf("factors   %sPCA on %d days, %s (fixed %d, variance %.2f)\n",
                        params.factors == engine::FactorModel::TwoStage ? "sector ETF, then " : "", pca.corr_window, rule,
                        pca.factors.fixed, pca.factors.variance);
        } else {
            std::printf("factors   sector ETF\n");
        }
        std::printf("time      read %.2f s, signals %.2f s\n\n", read_s, signals_s);
        if (common) {
            std::vector<double> k;
            for (Eigen::Index t = first; t < s.n_factors.size(); ++t) {
                k.push_back(s.n_factors(t));
            }
            print_quantiles("factors per day", k);
        }

        std::vector<double> in_index_per_day;
        for (Eigen::Index t = first; t < in.in_index.values.rows(); ++t) {
            in_index_per_day.push_back(in.in_index.values.row(t).sum());
        }
        const std::vector<double> estimated_per_day = count_per_row(s.hedged_return, first);
        const std::vector<double> traded_per_day = count_per_row(s.s_score, first);
        print_quantiles("in index per day", in_index_per_day);
        print_quantiles("estimated per day", estimated_per_day);
        print_quantiles("pass filter per day", traded_per_day);

        const std::vector<double> estimated = defined(s.hedged_return, first);
        const std::vector<double> kappa = defined(s.kappa, first);
        const std::vector<double> score = defined(s.s_score, first);
        std::printf("\npass filter: %.1f%% of estimated stock-days\n",
                    100.0 * static_cast<double>(score.size()) / static_cast<double>(estimated.size()));
        if (params.factors != engine::FactorModel::Pca) {  // ETF loading of ETF and two_stage
            print_quantiles("beta", defined(s.beta, first));
        }
        print_quantiles("kappa (defined)", kappa);
        print_quantiles("s-score", score);
        const auto beyond = std::count_if(score.begin(), score.end(), [](double v) { return std::abs(v) > 1.25; });
        std::printf("|s| > 1.25: %.1f%% of s-scores\n",
                    100.0 * static_cast<double>(beyond) / static_cast<double>(score.size()));

        if (!out_path.empty()) {
            const engine::Backtest bt = engine::backtest(s, in, params.delay, trade);
            std::FILE* f = std::fopen(out_path.c_str(), "w");
            if (f == nullptr) {
                throw std::runtime_error("cannot write " + out_path);
            }
            // The impact is linear in impact_eta, so the low (eta x 0.5) and high (eta x 2) cost scenarios
            // follow from the impact of this run without a second backtest
            std::fprintf(f, "date,pnl_gross,pnl_net,turnover,cost,pnl_net_low,pnl_net_high,n_open,n_entries\n");
            for (Eigen::Index t = 0; t < bt.pnl_gross.size(); ++t) {
                std::fprintf(f, "%s,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%d,%d\n",
                             in.returns.dates[static_cast<std::size_t>(t)].c_str(), bt.pnl_gross(t), bt.pnl_net(t),
                             bt.turnover(t), bt.cost(t), bt.pnl_net(t) + 0.5 * bt.impact_cost(t),
                             bt.pnl_net(t) - bt.impact_cost(t), bt.n_long(t) + bt.n_short(t), bt.n_entries(t));
            }
            std::fclose(f);
            const auto sharpe = [](const Eigen::VectorXd& r) {
                const double mean = r.mean();
                const double sd = std::sqrt((r.array() - mean).square().sum() / static_cast<double>(r.size() - 1));
                return std::sqrt(252.0) * mean / sd;
            };
            std::printf("\nbacktest  Sharpe gross %.2f, net %.2f; %.0f long / %.0f short a day\n",
                        sharpe(bt.pnl_gross), sharpe(bt.pnl_net), bt.n_long.cast<double>().mean(),
                        bt.n_short.cast<double>().mean());
            std::printf("cost      %.1f%% of capital a year: spread %.1f%%, impact %.1f%%, hedge %.1f%%, borrow %.1f%%\n",
                        100 * 252 * bt.cost.mean(), 100 * 252 * bt.spread_cost.mean(),
                        100 * 252 * bt.impact_cost.mean(), 100 * 252 * bt.etf_cost.mean(),
                        100 * 252 * bt.borrow_cost.mean());
            std::printf("wrote     %s\n", out_path.c_str());
        }
    } catch (const std::exception& e) {
        std::fprintf(stderr, "engine_run: %s\n", e.what());
        return 1;
    }
    return 0;
}
