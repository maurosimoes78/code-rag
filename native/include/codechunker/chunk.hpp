#pragma once

#include <cstddef>
#include <string>

namespace codechunker {

// A contiguous, syntactically complete slice of a source file.
// Lines are 1-based and inclusive.
struct Chunk {
    std::string kind;
    std::string symbol;
    std::size_t start_line = 0;
    std::size_t end_line = 0;
    std::string text;
};

}  // namespace codechunker
