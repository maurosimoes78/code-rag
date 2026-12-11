#pragma once

#include <string_view>

struct TSLanguage;

namespace codechunker {

// Abstract source of Tree-sitter grammars, so the registry does not depend on
// which grammars happen to be linked into the binary (Dependency Inversion).
class GrammarProvider {
public:
    virtual ~GrammarProvider() = default;
    // Returns nullptr when the grammar is not available.
    [[nodiscard]] virtual const TSLanguage* find(std::string_view language) const = 0;
};

// Registry pattern: the grammars compiled into this binary.
class BuiltinGrammarProvider final : public GrammarProvider {
public:
    [[nodiscard]] const TSLanguage* find(std::string_view language) const override;
};

}  // namespace codechunker
