#include <catch2/catch_test_macros.hpp>

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>

#include "engine/csv.hpp"

namespace {

// Write `content` to a file in the system temporary folder and return its path.
std::string write_temp(const std::string& name, const std::string& content) {
    const std::string path = (std::filesystem::temp_directory_path() / name).string();
    std::ofstream(path) << content;
    return path;
}

}  // namespace

TEST_CASE("read_csv reads dates, column names, values and NaN", "[csv]") {
    const std::string path = write_temp("engine_test_ok.csv",
                                        "date,AAA,BBB\n"
                                        "2006-01-03,0.01,nan\n"
                                        "2006-01-04,-0.02,0.5\n");

    const engine::Table t = engine::read_csv(path);

    REQUIRE(t.dates == std::vector<std::string>{"2006-01-03", "2006-01-04"});
    REQUIRE(t.columns == std::vector<std::string>{"AAA", "BBB"});
    REQUIRE(t.values.rows() == 2);
    REQUIRE(t.values.cols() == 2);
    REQUIRE(t.values(0, 0) == 0.01);
    REQUIRE(t.values(1, 0) == -0.02);
    REQUIRE(t.values(1, 1) == 0.5);
    REQUIRE(std::isnan(t.values(0, 1)));
    std::remove(path.c_str());
}

TEST_CASE("read_csv rejects malformed files", "[csv]") {
    REQUIRE_THROWS_AS(engine::read_csv("/no/such/file.csv"), engine::CsvError);

    const std::string ragged = write_temp("engine_test_ragged.csv", "date,AAA,BBB\n2006-01-03,0.01\n");
    REQUIRE_THROWS_AS(engine::read_csv(ragged), engine::CsvError);
    std::remove(ragged.c_str());

    const std::string text = write_temp("engine_test_text.csv", "date,AAA\n2006-01-03,abc\n");
    REQUIRE_THROWS_AS(engine::read_csv(text), engine::CsvError);
    std::remove(text.c_str());
}