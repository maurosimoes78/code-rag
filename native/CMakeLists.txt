cmake_minimum_required(VERSION 3.20)

project(codechunker VERSION 0.1.0 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_C_STANDARD 11)

option(CODECHUNKER_BUILD_TESTS "Build the GoogleTest suite" ON)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

include(FetchContent)
set(FETCHCONTENT_QUIET ON)

# --- Third-party sources -----------------------------------------------------

FetchContent_Declare(tree_sitter
  URL https://github.com/tree-sitter/tree-sitter/archive/refs/tags/v0.24.7.tar.gz
  DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
FetchContent_Declare(nlohmann_json
  URL https://github.com/nlohmann/json/releases/download/v3.11.3/json.tar.xz
  DOWNLOAD_EXTRACT_TIMESTAMP TRUE)

# One entry per grammar: <name> <repository> <tag> <source dir inside the repository>.
set(CODECHUNKER_GRAMMARS
  "python|https://github.com/tree-sitter/tree-sitter-python.git|v0.23.6|src"
  "javascript|https://github.com/tree-sitter/tree-sitter-javascript.git|v0.23.1|src"
  "typescript|https://github.com/tree-sitter/tree-sitter-typescript.git|v0.23.2|typescript/src"
  "cpp|https://github.com/tree-sitter/tree-sitter-cpp.git|v0.23.4|src"
  "go|https://github.com/tree-sitter/tree-sitter-go.git|v0.23.4|src"
  "java|https://github.com/tree-sitter/tree-sitter-java.git|v0.23.5|src")

FetchContent_MakeAvailable(nlohmann_json)
# Only the sources are needed: the runtime is compiled below as a single unit.
FetchContent_GetProperties(tree_sitter)
if(NOT tree_sitter_POPULATED)
  FetchContent_Populate(tree_sitter)
endif()

add_library(tree_sitter_core STATIC ${tree_sitter_SOURCE_DIR}/lib/src/lib.c)
target_include_directories(tree_sitter_core
  PUBLIC ${tree_sitter_SOURCE_DIR}/lib/include
  PRIVATE ${tree_sitter_SOURCE_DIR}/lib/src ${tree_sitter_SOURCE_DIR}/lib/src/wasm)
if(MSVC)
  target_compile_options(tree_sitter_core PRIVATE /W0)
else()
  target_compile_options(tree_sitter_core PRIVATE -w)
endif()

include(cmake/Grammars.cmake)
codechunker_add_grammars("${CODECHUNKER_GRAMMARS}")

# --- Language specification shared with the Python package -------------------

set(CODECHUNKER_SPEC_FILE "${CMAKE_CURRENT_SOURCE_DIR}/../shared/languages.json")
file(READ "${CODECHUNKER_SPEC_FILE}" CODECHUNKER_SPEC_JSON)
configure_file(src/embedded_spec.cpp.in "${CMAKE_CURRENT_BINARY_DIR}/generated/embedded_spec.cpp" @ONLY)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CODECHUNKER_SPEC_FILE}")

# --- Library -----------------------------------------------------------------

add_library(codechunker STATIC
  src/language_registry.cpp
  src/builtin_grammars.cpp
  src/source_text.cpp
  src/syntax_chunker.cpp
  src/json_lines_writer.cpp
  src/chunking_service.cpp
  "${CMAKE_CURRENT_BINARY_DIR}/generated/embedded_spec.cpp")
target_include_directories(codechunker PUBLIC include)
target_link_libraries(codechunker PUBLIC tree_sitter_core nlohmann_json::nlohmann_json PRIVATE codechunker_grammars)
if(MSVC)
  target_compile_options(codechunker PRIVATE /W4 /permissive- /utf-8)
else()
  target_compile_options(codechunker PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_executable(code-chunker src/main.cpp)
target_link_libraries(code-chunker PRIVATE codechunker)
if(MSVC)
  target_compile_options(code-chunker PRIVATE /W4 /permissive- /utf-8)
endif()

install(TARGETS code-chunker RUNTIME DESTINATION bin)

# --- Tests -------------------------------------------------------------------

if(CODECHUNKER_BUILD_TESTS)
  enable_testing()
  FetchContent_Declare(googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
  set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
  set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
  FetchContent_MakeAvailable(googletest)
  add_subdirectory(tests)
endif()
