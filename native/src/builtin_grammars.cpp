#include <string_view>
#include <unordered_map>

#include "codechunker/grammar_provider.hpp"

extern "C" {
const TSLanguage* tree_sitter_python();
const TSLanguage* tree_sitter_javascript();
const TSLanguage* tree_sitter_typescript();
const TSLanguage* tree_sitter_cpp();
const TSLanguage* tree_sitter_go();
const TSLanguage* tree_sitter_java();
}

namespace codechunker {

const TSLanguage* BuiltinGrammarProvider::find(std::string_view language) const {
    using Factory = const TSLanguage* (*)();
    static const std::unordered_map<std::string_view, Factory> grammars{
        {"python", &tree_sitter_python}, {"javascript", &tree_sitter_javascript},
        {"typescript", &tree_sitter_typescript}, {"cpp", &tree_sitter_cpp},
        {"go", &tree_sitter_go}, {"java", &tree_sitter_java},
    };
    const auto it = grammars.find(language);
    return it == grammars.end() ? nullptr : it->second();
}

}  // namespace codechunker
