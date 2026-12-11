#include "codechunker/source_text.hpp"

#include <algorithm>

namespace codechunker {
namespace {

bool is_space(char c) {
    return c == ' ' || c == '\t' || c == '\f' || c == '\v' || c == '\r';
}

// Identifier characters plus any non-ASCII byte (letters in other scripts).
bool is_content(char c) {
    const auto byte = static_cast<unsigned char>(c);
    return byte >= 0x80 || (byte >= '0' && byte <= '9') || (byte >= 'A' && byte <= 'Z') ||
           (byte >= 'a' && byte <= 'z') || byte == '_';
}

}  // namespace

SourceText::SourceText(std::string_view source) {
    std::size_t begin = 0;
    while (true) {
        const std::size_t end = source.find('\n', begin);
        std::string_view line = source.substr(begin, end == std::string_view::npos ? std::string_view::npos : end - begin);
        if (!line.empty() && line.back() == '\r') {
            line.remove_suffix(1);
        }
        lines_.push_back(line);
        if (end == std::string_view::npos) {
            break;
        }
        begin = end + 1;
    }
    prefix_.reserve(lines_.size() + 1);
    prefix_.push_back(0);
    for (const auto& line : lines_) {
        prefix_.push_back(prefix_.back() + line.size() + 1);
    }
}

std::size_t SourceText::size(std::size_t first, std::size_t last) const {
    return prefix_.at(last + 1) - prefix_.at(first);
}

std::string SourceText::text(std::size_t first, std::size_t last) const {
    std::string result;
    result.reserve(size(first, last));
    for (std::size_t index = first; index <= last; ++index) {
        if (index != first) {
            result.push_back('\n');
        }
        result.append(lines_.at(index));
    }
    return result;
}

bool SourceText::is_blank(std::size_t index) const {
    const auto line = lines_.at(index);
    return std::all_of(line.begin(), line.end(), is_space);
}

bool SourceText::has_content(std::size_t first, std::size_t last) const {
    for (std::size_t index = first; index <= last; ++index) {
        const auto line = lines_.at(index);
        if (std::any_of(line.begin(), line.end(), is_content)) {
            return true;
        }
    }
    return false;
}

bool SourceText::starts_line(std::size_t index, std::size_t column) const {
    const auto line = lines_.at(index);
    const auto prefix = line.substr(0, std::min(column, line.size()));
    return std::all_of(prefix.begin(), prefix.end(), is_space);
}

}  // namespace codechunker
