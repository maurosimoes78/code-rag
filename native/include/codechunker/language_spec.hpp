#pragma once

#include <cstddef>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

struct TSLanguage;

namespace codechunker {

// Per-language description of which syntax nodes become chunks.
// Loaded from the shared `languages.json`, so the native and the Python
// chunkers follow exactly the same rules.
struct LanguageSpec {
    std::string name;
    std::vector<std::string> extensions;
    // node type -> chunk kind; a kind of the form "@field" means "use the kind
    // of the node found in that field" (e.g. Python decorated definitions).
    std::unordered_map<std::string, std::string> definitions;
    // Definition node types that only count when they own a `body` field
    // (e.g. C++ forward declarations are not chunks).
    std::unordered_set<std::string> require_body;
    const TSLanguage* grammar = nullptr;
};

// Language-independent chunking rules.
struct ChunkingRules {
    std::size_t max_bytes = 1500;
    std::unordered_set<std::string> comment_types;
    // Nodes that wrap a definition (`export ...`, `template <...>`): the chunk
    // starts at the wrapper so it keeps the prefix and the doc comment above it.
    std::unordered_set<std::string> wrapper_types;
    // Definitions that are split into their members whatever their size
    // (a namespace is a scope, not a unit of meaning).
    std::unordered_set<std::string> always_expand;
    std::vector<std::string> name_fields;
    std::unordered_set<std::string> name_types;
};

}  // namespace codechunker
