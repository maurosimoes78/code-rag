#pragma once

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace codechunker {

// Line-oriented view over a source buffer. Lines are split on '\n' and a
// trailing '\r' is dropped, so CRLF and LF files produce identical chunks.
// Line indexes are 0-based; ranges are inclusive.
class SourceText {
public:
    explicit SourceText(std::string_view source);

    [[nodiscard]] std::size_t line_count() const noexcept { return lines_.size(); }
    [[nodiscard]] std::string_view line(std::size_t index) const { return lines_.at(index); }
    // Size in bytes of lines [first, last], counting one newline per line.
    [[nodiscard]] std::size_t size(std::size_t first, std::size_t last) const;
    [[nodiscard]] std::string text(std::size_t first, std::size_t last) const;
    [[nodiscard]] bool is_blank(std::size_t index) const;
    // True when the range holds at least one identifier-like byte.
    [[nodiscard]] bool has_content(std::size_t first, std::size_t last) const;
    // True when only whitespace precedes `column` on line `index`.
    [[nodiscard]] bool starts_line(std::size_t index, std::size_t column) const;

private:
    std::vector<std::string_view> lines_;
    std::vector<std::size_t> prefix_;  // prefix_[i] = size of lines [0, i)
};

}  // namespace codechunker
