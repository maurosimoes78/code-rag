#pragma once

#include <string_view>
#include <vector>

#include "codechunker/chunk.hpp"
#include "codechunker/language_spec.hpp"

namespace codechunker {

// Strategy interface: turns a source buffer into chunks.
class Chunker {
public:
    virtual ~Chunker() = default;
    [[nodiscard]] virtual std::vector<Chunk> chunk(std::string_view source, const LanguageSpec& language) const = 0;
};

// Splits a file along its syntax tree:
//  * every class/function (as defined by the language spec) becomes one chunk,
//    with its leading comments attached;
//  * a definition larger than `max_bytes` that contains nested definitions is
//    expanded recursively (its header and loose members become their own chunks);
//  * a definition without nested definitions is never cut, whatever its size;
//  * code outside definitions is grouped into "module" chunks, split only at
//    statement boundaries.
class SyntaxChunker final : public Chunker {
public:
    explicit SyntaxChunker(ChunkingRules rules);

    [[nodiscard]] std::vector<Chunk> chunk(std::string_view source, const LanguageSpec& language) const override;

private:
    ChunkingRules rules_;
};

}  // namespace codechunker
