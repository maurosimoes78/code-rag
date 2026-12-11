#include "codechunker/chunking_service.hpp"

#include <exception>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>

namespace codechunker {
namespace {

std::string read_file(const std::filesystem::path& path) {
    std::ifstream stream(path, std::ios::binary);
    if (!stream) {
        throw std::runtime_error("cannot open file");
    }
    return std::string(std::istreambuf_iterator<char>(stream), std::istreambuf_iterator<char>());
}

}  // namespace

FileResult ChunkingService::process(const std::string& utf8_path) const {
    FileResult result;
    result.path = utf8_path;
    try {
        const auto path = std::filesystem::u8path(utf8_path);
        const LanguageSpec* language = registry_.by_extension(path.extension().u8string());
        if (language == nullptr) {
            result.error = "unsupported language";
            return result;
        }
        result.language = language->name;
        result.chunks = chunker_.chunk(read_file(path), *language);
    } catch (const std::exception& error) {
        result.error = error.what();
    }
    return result;
}

std::size_t ChunkingService::run(const std::vector<std::string>& utf8_paths) {
    std::size_t failures = 0;
    for (const auto& path : utf8_paths) {
        const FileResult result = process(path);
        if (result.error) {
            ++failures;
        }
        writer_.write(result);
    }
    return failures;
}

}  // namespace codechunker
