#include "engine/inputs.hpp"

#include <fstream>

namespace engine {

namespace {

bool empty(const Table& t) { return t.dates.empty() && t.columns.empty(); }

void check_dates(const Table& ref, const Table& other, const char* name) {
    if (other.dates != ref.dates) {
        throw InputError(std::string("inputs: ") + name + " has different dates from returns");
    }
}

void check_tickers(const Table& ref, const Table& other, const char* name) {
    check_dates(ref, other, name);
    if (other.columns != ref.columns) {
        throw InputError(std::string("inputs: ") + name + " has different tickers from returns");
    }
}

}  // namespace

void check_inputs(const Inputs& in) {
    check_tickers(in.returns, in.in_index, "in_index");
    check_tickers(in.returns, in.no_trade, "no_trade");
    check_tickers(in.returns, in.sector, "sector");
    check_dates(in.returns, in.etf_returns, "etf_returns");
    if (!empty(in.spread)) {
        check_tickers(in.returns, in.spread, "spread");
    }
    if (!empty(in.rf)) {
        check_dates(in.returns, in.rf, "rf");
    }
    if (!empty(in.dollar_volume)) {
        check_tickers(in.returns, in.dollar_volume, "dollar_volume");
    }
}

Inputs read_inputs(const std::string& dir) {
    const auto file = [&dir](const char* name) { return dir + "/" + name + ".csv"; };
    Inputs in{read_csv(file("returns")), read_csv(file("in_index")), read_csv(file("no_trade")),
              read_csv(file("sector")),  read_csv(file("etf_returns")), read_csv(file("spread")),
              read_csv(file("rf")),      Table{}};
    if (std::ifstream(file("dollar_volume"))) {
        in.dollar_volume = read_csv(file("dollar_volume"));
    }
    check_inputs(in);
    return in;
}

}  // namespace engine
