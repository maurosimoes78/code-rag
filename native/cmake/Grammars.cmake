# Fetches every Tree-sitter grammar listed in GRAMMAR_ENTRIES and compiles them
# into a single static library named `codechunker_grammars`.
#
# Each entry has the form "<name>|<repository url>|<tag>|<source dir>".
function(codechunker_add_grammars GRAMMAR_ENTRIES)
  set(grammar_sources "")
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
    list(APPEND grammar_sources "${grammar_src}/parser.c")
    if(EXISTS "${grammar_src}/scanner.c")
      list(APPEND grammar_sources "${grammar_src}/scanner.c")
    endif()
  endforeach()

  add_library(codechunker_grammars STATIC ${grammar_sources})
  target_link_libraries(codechunker_grammars PRIVATE tree_sitter_core)
  if(MSVC)
    target_compile_options(codechunker_grammars PRIVATE /W0 /utf-8 /bigobj)
  else()
    target_compile_options(codechunker_grammars PRIVATE -w)
  endif()
endfunction()
