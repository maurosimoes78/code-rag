#include <gtest/gtest.h>

#include "codechunker/language_registry.hpp"

using codechunker::GrammarProvider;
using codechunker::LanguageRegistry;

namespace {

// Test double: pretends only the Python grammar is linked.
class OnlyPythonGrammar final : public GrammarProvider {
public:
    [[nodiscard]] const TSLanguage* find(std::string_view language) const override {
        static const codechunker::BuiltinGrammarProvider builtin;
        return language == "python" ? builtin.find(language) : nullptr;
    }
};

}  // namespace

TEST(LanguageRegistry, BuiltinKnowsEverySupportedLanguage) {
    const auto registry = LanguageRegistry::builtin();
    for (const char* name : {"python", "javascript", "typescript", "cpp", "go", "java"}) {
        const auto* spec = registry.by_name(name);
        ASSERT_NE(spec, nullptr) << name;
        EXPECT_NE(spec->grammar, nullptr) << name;
    }
}

TEST(LanguageRegistry, ResolvesExtensionsCaseInsensitively) {
    const auto registry = LanguageRegistry::builtin();
    ASSERT_NE(registry.by_extension(".PY"), nullptr);
    EXPECT_EQ(registry.by_extension(".PY")->name, "python");
    EXPECT_EQ(registry.by_extension(".hpp")->name, "cpp");
    EXPECT_EQ(registry.by_extension(".md"), nullptr);
}

TEST(LanguageRegistry, ReadsChunkingRules) {
    const auto registry = LanguageRegistry::builtin();
    EXPECT_EQ(registry.rules().max_bytes, 1500u);
    EXPECT_EQ(registry.rules().comment_types.count("comment"), 1u);
    EXPECT_EQ(registry.rules().name_types.count("identifier"), 1u);
}

TEST(LanguageRegistry, SkipsLanguagesWithoutGrammar) {
    const OnlyPythonGrammar grammars;
    const auto registry = LanguageRegistry::from_json(codechunker::embedded_language_spec(), grammars);
    ASSERT_EQ(registry.languages().size(), 1u);
    EXPECT_EQ(registry.languages().front().name, "python");
}
