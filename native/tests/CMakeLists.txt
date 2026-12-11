add_executable(codechunker_tests
  source_text_test.cpp
  language_registry_test.cpp
  syntax_chunker_test.cpp
  chunking_service_test.cpp)
target_link_libraries(codechunker_tests PRIVATE codechunker GTest::gtest_main)
if(MSVC)
  target_compile_options(codechunker_tests PRIVATE /utf-8)
endif()

include(GoogleTest)
gtest_discover_tests(codechunker_tests DISCOVERY_TIMEOUT 60)
