// engine_run: read the engine inputs, compute the rolling signals and print timings and checks.
//
// Usage: engine_run [data_dir] [--window N] [--b-max X] [--no-center]
//   data_dir defaults to data/engine (run it from the repository root).

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <exception>
#include <string>
#include <vector>

#include "engine/csv.hpp"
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

}  // namespace

int main(int argc, char** argv) {
    std::string dir = "data/engine";
    engine::Params params;
    for (int k = 1; k < argc; ++k) {
        const std::string arg = argv[k];
        if (arg == "--window" && k + 1 < argc) {
            params.window = std::stoi(argv[++k]);
        } else if (arg == "--b-max" && k + 1 < argc) {
            params.b_max = std::stod(argv[++k]);
        } else if (arg == "--no-center") {
            params.center_m = false;
        } else if (!arg.empty() && arg[0] != '-') {
            dir = arg;
        } else {
            std::fprintf(stderr, "usage: engine_run [data_dir] [--window N] [--b-max X] [--no-center]\n");
            return 2;
        }
    }

    try {
        const auto t_read = Clock::now();
        const engine::Inputs in{engine::read_csv(dir + "/returns.csv"), engine::read_csv(dir + "/in_index.csv"),
                                engine::read_csv(dir + "/no_trade.csv"), engine::read_csv(dir + "/sector.csv"),
                                engine::read_csv(dir + "/etf_returns.csv")};
        const double read_s = seconds_since(t_read);

        const auto t_signals = Clock::now();
        const engine::Signals s = engine::compute_signals(in, params);
        const double signals_s = seconds_since(t_signals);

        const Eigen::Index first = params.window;  // earlier rows have no estimate by construction
        std::printf("data      %td days x %td tickers, %td ETFs, %s .. %s\n", in.returns.values.rows(),
                    in.returns.values.cols(), in.etf_returns.values.cols(), in.returns.dates.front().c_str(),
                    in.returns.dates.back().c_str());
        std::printf("params    window %d, b_max %.4f, center_m %s\n", params.window, params.b_max,
                    params.center_m ? "yes" : "no");
        std::printf("time      read %.2f s, signals %.2f s\n\n", read_s, signals_s);

        std::vector<double> in_index_per_day;
        for (Eigen::Index t = first; t < in.in_index.values.rows(); ++t) {
            in_index_per_day.push_back(in.in_index.values.row(t).sum());
        }
        const std::vector<double> estimated_per_day = count_per_row(s.beta, first);
        const std::vector<double> traded_per_day = count_per_row(s.s_score, first);
        print_quantiles("in index per day", in_index_per_day);
        print_quantiles("estimated per day", estimated_per_day);
        print_quantiles("pass filter per day", traded_per_day);

        const std::vector<double> beta = defined(s.beta, first);
        const std::vector<double> kappa = defined(s.kappa, first);
        const std::vector<double> score = defined(s.s_score, first);
        std::printf("\npass filter: %.1f%% of estimated stock-days\n",
                    100.0 * static_cast<double>(score.size()) / static_cast<double>(beta.size()));
        print_quantiles("beta", beta);
        print_quantiles("kappa (defined)", kappa);
        print_quantiles("s-score", score);
        const auto beyond = std::count_if(score.begin(), score.end(), [](double v) { return std::abs(v) > 1.25; });
        std::printf("|s| > 1.25: %.1f%% of s-scores\n",
                    100.0 * static_cast<double>(beyond) / static_cast<double>(score.size()));
    } catch (const std::exception& e) {
        std::fprintf(stderr, "engine_run: %s\n", e.what());
        return 1;
    }
    return 0;
}
