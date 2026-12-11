#pragma once

#include <cstddef>
#include <string>
#include <vector>

#include "codechunker/chunk_writer.hpp"
#include "codechunker/language_registry.hpp"
#include "codechunker/syntax_chunker.hpp"

namespace codechunker {

// Facade: reads files, picks their language, chunks them and hands the result
// to a writer. Collaborators are injected, so tests can replace any of them.
class ChunkingService {
public:
    ChunkingService(const LanguageRegistry& registry, const Chunker& chunker, ChunkWriter& writer)
        : registry_(registry), chunker_(chunker), writer_(writer) {}

    [[nodiscard]] FileResult process(const std::string& utf8_path) const;
    // Processes every path and returns the number of files that failed.
    std::size_t run(const std::vector<std::string>& utf8_paths);

private:
    const LanguageRegistry& registry_;
    const Chunker& chunker_;
    ChunkWriter& writer_;
};

}  // namespace codechunker
