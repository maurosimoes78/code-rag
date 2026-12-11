#include <nlohmann/json.hpp>

#include "codechunker/chunk_writer.hpp"

namespace codechunker {

void JsonLinesWriter::write(const FileResult& result) {
    nlohmann::json document{{"path", result.path}, {"language", result.language}};
    if (result.error) {
        document["error"] = *result.error;
    }
    auto chunks = nlohmann::json::array();
    for (const auto& chunk : result.chunks) {
        chunks.push_back({{"kind", chunk.kind},
                          {"symbol", chunk.symbol},
                          {"start_line", chunk.start_line},
                          {"end_line", chunk.end_line},
                          {"text", chunk.text}});
    }
    document["chunks"] = std::move(chunks);
    // Invalid UTF-8 in a source file must not abort the whole batch.
    out_ << document.dump(-1, ' ', false, nlohmann::json::error_handler_t::replace) << '\n';
    out_.flush();
}

}  // namespace codechunker
