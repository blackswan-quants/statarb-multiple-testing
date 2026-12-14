cmake_minimum_required(VERSION 3.20)
project(statarb_engine LANGUAGES CXX)

# C++17, strictly: no compiler-specific extensions
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Files downloaded from a URL get the extraction time as timestamp, so a new
# version of a dependency triggers a rebuild (policy added in CMake 3.24)
if(POLICY CMP0135)
  cmake_policy(SET CMP0135 NEW)
endif()

# --- Dependencies: downloaded at configure time, pinned versions -----------
include(FetchContent)

# Eigen 3.4.1 (header-only linear algebra).
# SOURCE_SUBDIR points to a folder that does not exist, so CMake only
# downloads the headers and does not build Eigen's own tests and docs.
FetchContent_Declare(
  eigen
  GIT_REPOSITORY https://gitlab.com/libeigen/eigen.git
  GIT_TAG        3.4.1
  GIT_SHALLOW    TRUE
  SOURCE_SUBDIR  do-not-build
)
FetchContent_MakeAvailable(eigen)

add_library(eigen_headers INTERFACE)
target_include_directories(eigen_headers SYSTEM INTERFACE ${eigen_SOURCE_DIR})
add_library(Eigen3::Eigen ALIAS eigen_headers)

# Catch2 v3 (unit testing framework)
FetchContent_Declare(
  Catch2
  GIT_REPOSITORY https://github.com/catchorg/Catch2.git
  GIT_TAG        v3.7.1
  GIT_SHALLOW    TRUE
)
FetchContent_MakeAvailable(Catch2)


# nlohmann/json (JSON parser, used by the tests to read reference values)
FetchContent_Declare(
  json
  URL https://github.com/nlohmann/json/releases/download/v3.11.3/json.tar.xz
  URL_HASH SHA256=d6c65aca6b1ed68e7a182f4757257b107ae403032760ed6ef121c9d55e81757d
)
FetchContent_MakeAvailable(json)

# --- Engine library ---------------------------------------------------------
add_library(engine engine/src/backtest.cpp engine/src/ols.cpp engine/src/csv.cpp engine/src/factors.cpp engine/src/inputs.cpp engine/src/regression.cpp engine/src/ou.cpp engine/src/pca.cpp engine/src/signals.cpp)
target_include_directories(engine PUBLIC engine/include)
target_link_libraries(engine PUBLIC Eigen3::Eigen)

# Command-line run on the real data (data/engine/)
add_executable(engine_run engine/src/engine_run.cpp)
target_link_libraries(engine_run PRIVATE engine)

# Strict warnings on our own code
if(MSVC)
  target_compile_options(engine PRIVATE /W4)
else()
  target_compile_options(engine PRIVATE -Wall -Wextra -Wpedantic)
endif()

# --- Tests ------------------------------------------------------------------
enable_testing()

add_executable(engine_tests engine/tests/test_backtest.cpp engine/tests/test_ols.cpp engine/tests/test_csv.cpp engine/tests/test_factors.cpp engine/tests/test_inputs.cpp engine/tests/test_regression.cpp engine/tests/test_ou.cpp engine/tests/test_pca.cpp engine/tests/test_pca_signals.cpp engine/tests/test_signals.cpp)
target_link_libraries(engine_tests PRIVATE engine Catch2::Catch2WithMain nlohmann_json::nlohmann_json)
target_compile_definitions(engine_tests PRIVATE ENGINE_TEST_DATA_DIR="${CMAKE_CURRENT_SOURCE_DIR}/engine/tests/fixtures")

# Register every TEST_CASE with CTest
list(APPEND CMAKE_MODULE_PATH ${catch2_SOURCE_DIR}/extras)
include(Catch)
catch_discover_tests(engine_tests)