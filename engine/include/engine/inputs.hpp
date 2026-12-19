#pragma once

#include <stdexcept>
#include <string>

#include "engine/csv.hpp"

namespace engine {

// Raised when the inputs or the parameters cannot be used.
class InputError : public std::invalid_argument {
public:
    using std::invalid_argument::invalid_argument;
};

// Engine inputs, as written by `statarb.export` to data/engine/ (format in docs/engine_data.md).
struct Inputs {
    Table returns;        // date x ticker, daily total returns
    Table in_index;       // date x ticker, 1 if in the S&P 500 that day
    Table no_trade;       // date x ticker, 1 on halted or stale days
    Table sector;         // date x ticker, column of the sector ETF in etf_returns (known before the day)
    Table etf_returns;    // date x ETF, daily total returns
    Table spread;         // date x ticker, estimated bid-ask spread as a fraction of the price (known before the day)
    Table rf;             // date x 1, daily risk-free return
    Table dollar_volume;  // date x ticker, close x volume in dollars; empty if the export has no such file
};

// Read every input file of `dir` and check that they line up (see check_inputs).
//
// Parameters
//   dir : folder written by `statarb.export`, usually data/engine.
//
// Returns
//   Inputs with every table filled; dollar_volume stays empty if dollar_volume.csv is not there
//   (exports made before it was added).
//
// Throws
//   CsvError if a required file is missing or malformed, InputError if the files do not line up.
Inputs read_inputs(const std::string& dir);

// Check that the tables line up: every non-empty table has the dates of `returns`, and every
// non-empty date x ticker table also has its tickers, in the same order.
//
// Throws
//   InputError naming the first table that does not line up.
void check_inputs(const Inputs& in);

}  // namespace engine
