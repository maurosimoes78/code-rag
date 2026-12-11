#pragma once

#include <string_view>
#include <vector>

#include "codechunker/grammar_provider.hpp"
#include "codechunker/language_spec.hpp"

namespace codechunker {

// The JSON specification compiled into the binary at build time.
std::string_view embedded_language_spec();

// Registry pattern: resolves languages by name or file extension.
class LanguageRegistry {
public:
    // Factory Method: parses a specification and binds each language to its
    // grammar. Languages without a grammar are skipped.
    static LanguageRegistry from_json(std::string_view json_text, const GrammarProvider& grammars);
    static LanguageRegistry builtin();

    [[nodiscard]] const LanguageSpec* by_name(std::string_view name) const;
    // `extension` includes the leading dot and is matched case-insensitively.
    [[nodiscard]] const LanguageSpec* by_extension(std::string_view extension) const;
    [[nodiscard]] const std::vector<LanguageSpec>& languages() const noexcept { return languages_; }
    [[nodiscard]] const ChunkingRules& rules() const noexcept { return rules_; }

private:
    std::vector<LanguageSpec> languages_;
    ChunkingRules rules_;
};

}  // namespace codechunker
