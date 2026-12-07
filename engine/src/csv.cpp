#include "engine/csv.hpp"

#include <fstream>
#include <sstream>

namespace engine {

namespace {

// Split one line on commas. A trailing '\r' (Windows line ending) is dropped.
std::vector<std::string> split(std::string line) {
    if (!line.empty() && line.back() == '\r') {
        line.pop_back();
    }
    std::vector<std::string> fields;
    std::stringstream ss(line);
    std::string field;
    while (std::getline(ss, field, ',')) {
        fields.push_back(field);
    }
    return fields;
}

}  // namespace

Table read_csv(const std::string& path) {
    std::ifstream file(path);
    if (!file) {
        throw CsvError("read_csv: cannot open " + path);
    }

    std::string line;
    if (!std::getline(file, line)) {
        throw CsvError("read_csv: empty file " + path);
    }
    const std::vector<std::string> header = split(line);
    if (header.empty() || header[0] != "date") {
        throw CsvError("read_csv: first header field must be 'date' in " + path);
    }

    Table table;
    table.columns.assign(header.begin() + 1, header.end());
    const std::size_t n_cols = table.columns.size();

    // Rows are read into a flat buffer first, since the number of rows is not known in advance.
    std::vector<double> buffer;
    std::size_t line_no = 1;
    while (std::getline(file, line)) {
        ++line_no;
        if (line.empty() || line == "\r") {
            continue;
        }
        const std::vector<std::string> fields = split(line);
        if (fields.size() != n_cols + 1) {
            throw CsvError("read_csv: line " + std::to_string(line_no) + " of " + path + " has " +
                           std::to_string(fields.size()) + " fields, expected " +
                           std::to_string(n_cols + 1));
        }
        table.dates.push_back(fields[0]);
        for (std::size_t j = 1; j < fields.size(); ++j) {
            std::size_t used = 0;
            double value = 0.0;
            try {
                value = std::stod(fields[j], &used);  // also reads "nan" as NaN
            } catch (const std::exception&) {
                used = 0;
            }
            if (used == 0 || used != fields[j].size()) {
                throw CsvError("read_csv: line " + std::to_string(line_no) + " of " + path +
                               ": not a number '" + fields[j] + "'");
            }
            buffer.push_back(value);
        }
    }

    // Copy the row-major buffer into the (column-major) Eigen matrix.
    const auto n_rows = static_cast<Eigen::Index>(table.dates.size());
    table.values = Eigen::Map<const Eigen::Matrix<double, Eigen::Dynamic, Eigen::Dynamic, Eigen::RowMajor>>(
        buffer.data(), n_rows, static_cast<Eigen::Index>(n_cols));
    return table;
}

}  // namespace engine