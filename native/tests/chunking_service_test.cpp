#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <sstream>

#include <nlohmann/json.hpp>

#include "codechunker/chunking_service.hpp"

using namespace codechunker;

namespace {

// Test double: records results instead of serialising them.
class RecordingWriter final : public ChunkWriter {
public:
    void write(const FileResult& result) override { results.push_back(result); }
    std::vector<FileResult> results;
};

std::filesystem::path write_temp(const std::string& name, const std::string& content) {
    const auto path = std::filesystem::temp_directory_path() / name;
    std::ofstream(path, std::ios::binary) << content;
    return path;
}

}  // namespace

TEST(ChunkingService, ChunksKnownFilesAndReportsFailures) {
    const auto registry = LanguageRegistry::builtin();
    const SyntaxChunker chunker(registry.rules());
    RecordingWriter writer;
    ChunkingService service(registry, chunker, writer);

    const auto source = write_temp("codechunker_service_test.py", "def f():\n    return 1\n");
    const auto failures = service.run({source.u8string(), "missing_file.py", "notes.md"});
    std::filesystem::remove(source);

    EXPECT_EQ(failures, 2u);
    ASSERT_EQ(writer.results.size(), 3u);
    EXPECT_EQ(writer.results[0].language, "python");
    ASSERT_EQ(writer.results[0].chunks.size(), 1u);
    EXPECT_FALSE(writer.results[0].error.has_value());
    EXPECT_TRUE(writer.results[1].error.has_value());
    EXPECT_EQ(*writer.results[2].error, "unsupported language");
}

TEST(JsonLinesWriter, WritesOneObjectPerFile) {
    std::ostringstream out;
    JsonLinesWriter writer(out);
    writer.write(FileResult{"a.py", "python", {Chunk{"function", "f", 1, 2, "def f():\n  pass"}}, std::nullopt});
    writer.write(FileResult{"b.md", "", {}, std::string("unsupported language")});

    std::istringstream lines(out.str());
    std::string first;
    std::string second;
    ASSERT_TRUE(std::getline(lines, first));
    ASSERT_TRUE(std::getline(lines, second));

    const auto a = nlohmann::json::parse(first);
    EXPECT_EQ(a["path"], "a.py");
    EXPECT_EQ(a["chunks"][0]["symbol"], "f");
    EXPECT_EQ(a["chunks"][0]["end_line"], 2);
    EXPECT_FALSE(a.contains("error"));

    const auto b = nlohmann::json::parse(second);
    EXPECT_EQ(b["error"], "unsupported language");
    EXPECT_TRUE(b["chunks"].empty());
}
