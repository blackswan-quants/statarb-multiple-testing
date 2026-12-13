#include "engine/factors.hpp"

#include <algorithm>
#include <cmath>

namespace engine {

double mp_upper_edge(Eigen::Index n, int m) {
    const double q = static_cast<double>(n) / static_cast<double>(m);
    return (1.0 + std::sqrt(q)) * (1.0 + std::sqrt(q));
}

int n_factors(const Eigen::VectorXd& eigenvalues, int window, const FactorChoice& choice) {
    const auto n = static_cast<int>(eigenvalues.size());
    switch (choice.rule) {
        case FactorRule::MarchenkoPastur: {
            const double edge = mp_upper_edge(n, window);
            return static_cast<int>((eigenvalues.array() > edge).count());
        }
        case FactorRule::Fixed:
            return std::min(choice.fixed, n);
        case FactorRule::Variance: {
            const double target = choice.variance * eigenvalues.sum();
            double explained = 0.0;
            for (int k = 0; k < n; ++k) {
                explained += eigenvalues(k);
                if (explained >= target) {
                    return k + 1;
                }
            }
            return n;
        }
    }
    return 0;
}

}  // namespace engine
