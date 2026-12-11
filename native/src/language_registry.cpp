#include "codechunker/language_registry.hpp"

#include <algorithm>
#include <cctype>
#include <string>

#include <nlohmann/json.hpp>

namespace codechunker {
namespace {

std::string to_lower(std::string_view value) {
    std::string lowered(value);
    std::transform(lowered.begin(), lowered.end(), lowered.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return lowered;
}

LanguageSpec parse_language(const std::string& name, const nlohmann::json& node) {
    LanguageSpec spec;
    spec.name = name;
    for (const auto& extension : node.at("extensions")) {
        spec.extensions.push_back(to_lower(extension.get<std::string>()));
    }
    for (const auto& [type, kind] : node.at("definitions").items()) {
        spec.definitions.emplace(type, kind.get<std::string>());
    }
    for (const auto& type : node.value("require_body", nlohmann::json::array())) {
        spec.require_body.insert(type.get<std::string>());
    }
    return spec;
}

}  // namespace

LanguageRegistry LanguageRegistry::from_json(std::string_view json_text, const GrammarProvider& grammars) {
    const auto document = nlohmann::json::parse(json_text);

    LanguageRegistry registry;
    registry.rules_.max_bytes = document.at("max_bytes_default").get<std::size_t>();
    registry.rules_.name_fields = document.at("name_fields").get<std::vector<std::string>>();
    for (const auto& type : document.at("comment_types")) {
        registry.rules_.comment_types.insert(type.get<std::string>());
    }
    for (const auto& type : document.at("wrapper_types")) {
        registry.rules_.wrapper_types.insert(type.get<std::string>());
    }
    for (const auto& type : document.at("always_expand")) {
        registry.rules_.always_expand.insert(type.get<std::string>());
    }
    for (const auto& type : document.at("name_types")) {
        registry.rules_.name_types.insert(type.get<std::string>());
    }

    for (const auto& [name, node] : document.at("languages").items()) {
        LanguageSpec spec = parse_language(name, node);
        spec.grammar = grammars.find(name);
        if (spec.grammar != nullptr) {
            registry.languages_.push_back(std::move(spec));
        }
    }
    return registry;
}

LanguageRegistry LanguageRegistry::builtin() {
    static const BuiltinGrammarProvider grammars;
    return from_json(embedded_language_spec(), grammars);
}

const LanguageSpec* LanguageRegistry::by_name(std::string_view name) const {
    const auto it = std::find_if(languages_.begin(), languages_.end(),
                                 [&](const LanguageSpec& spec) { return spec.name == name; });
    return it == languages_.end() ? nullptr : &*it;
}

const LanguageSpec* LanguageRegistry::by_extension(std::string_view extension) const {
    const std::string wanted = to_lower(extension);
    for (const auto& spec : languages_) {
        if (std::find(spec.extensions.begin(), spec.extensions.end(), wanted) != spec.extensions.end()) {
            return &spec;
        }
    }
    return nullptr;
}

}  // namespace codechunker
