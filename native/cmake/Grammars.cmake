# Fetches every Tree-sitter grammar listed in GRAMMAR_ENTRIES and compiles them
# into a single static library named `codechunker_grammars`.
#
# Each entry has the form "<name>|<repository url>|<tag>|<source dir>".
function(codechunker_add_grammars GRAMMAR_ENTRIES)
  set(grammar_objects "")
  foreach(entry IN LISTS GRAMMAR_ENTRIES)
    string(REPLACE "|" ";" fields "${entry}")
    list(GET fields 0 name)
    list(GET fields 1 repository)
    list(GET fields 2 tag)
    list(GET fields 3 source_dir)

    string(REGEX REPLACE "\\.git$" "" archive_base "${repository}")
    FetchContent_Declare(grammar_${name}
      URL "${archive_base}/archive/refs/tags/${tag}.tar.gz"
      DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
    FetchContent_GetProperties(grammar_${name})
    if(NOT grammar_${name}_POPULATED)
      FetchContent_Populate(grammar_${name})
    endif()

    set(grammar_src "${grammar_${name}_SOURCE_DIR}/${source_dir}")
    set(sources "${grammar_src}/parser.c")
    if(EXISTS "${grammar_src}/scanner.c")
      list(APPEND sources "${grammar_src}/scanner.c")
    endif()

    # One object library per grammar: each needs its own `tree_sitter/parser.h`
    # on the include path (shared headers such as TypeScript's common/scanner.h
    # include it without a relative path).
    add_library(grammar_${name}_objects OBJECT ${sources})
    target_include_directories(grammar_${name}_objects PRIVATE "${grammar_src}")
    set_target_properties(grammar_${name}_objects PROPERTIES POSITION_INDEPENDENT_CODE ON)
    if(MSVC)
      target_compile_options(grammar_${name}_objects PRIVATE /W0 /utf-8 /bigobj)
    else()
      target_compile_options(grammar_${name}_objects PRIVATE -w)
    endif()
    list(APPEND grammar_objects "$<TARGET_OBJECTS:grammar_${name}_objects>")
  endforeach()

  add_library(codechunker_grammars STATIC ${grammar_objects})
  set_target_properties(codechunker_grammars PROPERTIES LINKER_LANGUAGE C)
endfunction()
