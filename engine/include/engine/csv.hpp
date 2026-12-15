#pragma once

#include <stdexcept>
#include <string>
#include <vector>

#include <Eigen/Dense>

namespace engine {

// Raised when a CSV file cannot be opened or does not have the expected layout.
class CsvError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

// A date x column table read from one of the engine input files.
struct Table {
    std::vector<std::string> dates;    // first column, one entry per row (YYYY-MM-DD)
    std::vector<std::string> columns;  // header names after "date" (tickers, ETFs, ...)
    Eigen::MatrixXd values;            // dates.size() x columns.size(); NaN where the value is missing
};

// Read a CSV written by `statarb.export` (format in docs/engine_data.md).
//
// Parameters
//   path : file to read. First line is the header, first column is "date";
//          every other cell is a number or "nan".
//
// Returns
//   Table with dates, column names and the numeric values.
//
// Throws
//   CsvError if the file cannot be opened, if the first header field is not
//   "date", if a row has a different number of fields than the header, or if
//   a cell is not a number.
Table read_csv(const std::string& path);

}  // namespace engine