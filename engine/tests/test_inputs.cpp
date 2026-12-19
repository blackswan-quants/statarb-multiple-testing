#include <catch2/catch_test_macros.hpp>

#include <cmath>
#include <filesystem>
#include <fstream>
#include <string>

#include "engine/inputs.hpp"

namespace fs = std::filesystem;

namespace {

// A tiny export: 3 days, 2 tickers, 2 ETFs, written to a fresh temporary folder.
fs::path write_export(const std::string& name, bool with_dollar_volume) {
    const fs::path dir = fs::temp_directory_path() / name;
    fs::remove_all(dir);
    fs::create_directories(dir);
    const auto write = [&dir](const char* file, const char* content) { std::ofstream(dir / file) << content; };
    const char* stock_header = "date,AAA,BBB\n";
    write("returns.csv", (std::string(stock_header) + "2006-01-03,0.01,nan\n2006-01-04,0.02,-0.01\n2006-01-05,0,0.03\n").c_str());
    write("in_index.csv", (std::string(stock_header) + "2006-01-03,1,0\n2006-01-04,1,1\n2006-01-05,1,1\n").c_str());
    write("no_trade.csv", (std::string(stock_header) + "2006-01-03,0,0\n2006-01-04,0,0\n2006-01-05,1,0\n").c_str());
    write("sector.csv", (std::string(stock_header) + "2006-01-03,0,nan\n2006-01-04,0,1\n2006-01-05,0,1\n").c_str());
    write("spread.csv", (std::string(stock_header) + "2006-01-03,0.002,nan\n2006-01-04,0.002,0.004\n2006-01-05,0.003,0.004\n").c_str());
    write("etf_returns.csv", "date,XLB,XLE\n2006-01-03,0.005,0.01\n2006-01-04,-0.002,0.0\n2006-01-05,0.001,nan\n");
    write("rf.csv", "date,rf\n2006-01-03,0.0001\n2006-01-04,0.0001\n2006-01-05,0.0001\n");
    if (with_dollar_volume) {
        write("dollar_volume.csv", (std::string(stock_header) + "2006-01-03,1e8,nan\n2006-01-04,2e8,5e7\n2006-01-05,1e8,6e7\n").c_str());
    }
    return dir;
}

}  // namespace

TEST_CASE("read_inputs reads every file of the export", "[inputs]") {
    const fs::path dir = write_export("engine_inputs_ok", true);
    const engine::Inputs in = engine::read_inputs(dir.string());

    REQUIRE(in.returns.columns == std::vector<std::string>{"AAA", "BBB"});
    REQUIRE(in.returns.values.rows() == 3);
    REQUIRE(in.etf_returns.columns == std::vector<std::string>{"XLB", "XLE"});
    REQUIRE(in.rf.values.cols() == 1);
    REQUIRE(in.spread.values(1, 1) == 0.004);
    REQUIRE(in.dollar_volume.values(1, 0) == 2e8);
    REQUIRE(std::isnan(in.sector.values(0, 1)));
    fs::remove_all(dir);
}

TEST_CASE("dollar_volume.csv is optional", "[inputs]") {
    const fs::path dir = write_export("engine_inputs_no_volume", false);
    const engine::Inputs in = engine::read_inputs(dir.string());
    REQUIRE(in.dollar_volume.dates.empty());
    REQUIRE(in.returns.values.rows() == 3);
    fs::remove_all(dir);
}

TEST_CASE("read_inputs rejects an export whose files do not line up", "[inputs]") {
    SECTION("a required file is missing") {
        const fs::path dir = write_export("engine_inputs_missing", false);
        fs::remove(dir / "spread.csv");
        REQUIRE_THROWS_AS(engine::read_inputs(dir.string()), engine::CsvError);
        fs::remove_all(dir);
    }
    SECTION("different dates") {
        const fs::path dir = write_export("engine_inputs_dates", false);
        std::ofstream(dir / "rf.csv") << "date,rf\n2006-01-03,0.0001\n2006-01-04,0.0001\n2006-01-06,0.0001\n";
        REQUIRE_THROWS_AS(engine::read_inputs(dir.string()), engine::InputError);
        fs::remove_all(dir);
    }
    SECTION("different tickers") {
        const fs::path dir = write_export("engine_inputs_tickers", false);
        std::ofstream(dir / "spread.csv") << "date,BBB,AAA\n2006-01-03,0,0\n2006-01-04,0,0\n2006-01-05,0,0\n";
        REQUIRE_THROWS_AS(engine::read_inputs(dir.string()), engine::InputError);
        fs::remove_all(dir);
    }
}
