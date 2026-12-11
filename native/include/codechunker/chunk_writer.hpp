#pragma once

#include <optional>
#include <ostream>
#include <string>
#include <vector>

#include "codechunker/chunk.hpp"

namespace codechunker {

struct FileResult {
    std::string path;
    std::string language;
    std::vector<Chunk> chunks;
    std::optional<std::string> error;
};

// Strategy interface for the output format.
class ChunkWriter {
public:
    virtual ~ChunkWriter() = default;
    virtual void write(const FileResult& result) = 0;
};

// One JSON object per line, flushed per file so consumers can stream.
class JsonLinesWriter final : public ChunkWriter {
public:
    explicit JsonLinesWriter(std::ostream& out) : out_(out) {}
    void write(const FileResult& result) override;

private:
    std::ostream& out_;
};

}  // namespace codechunker
