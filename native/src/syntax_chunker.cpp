#include "codechunker/syntax_chunker.hpp"

#include <algorithm>
#include <cstddef>
#include <memory>
#include <stdexcept>
#include <string>
#include <tuple>
#include <unordered_set>
#include <utility>

#include <tree_sitter/api.h>

#include "codechunker/source_text.hpp"

namespace codechunker {
namespace {

// RAII owners for the Tree-sitter C handles.
struct ParserDeleter {
    void operator()(TSParser* parser) const { ts_parser_delete(parser); }
};
struct TreeDeleter {
    void operator()(TSTree* tree) const { ts_tree_delete(tree); }
};
using ParserPtr = std::unique_ptr<TSParser, ParserDeleter>;
using TreePtr = std::unique_ptr<TSTree, TreeDeleter>;

std::vector<TSNode> named_children(TSNode node) {
    std::vector<TSNode> children;
    TSTreeCursor cursor = ts_tree_cursor_new(node);
    if (ts_tree_cursor_goto_first_child(&cursor)) {
        do {
            const TSNode child = ts_tree_cursor_current_node(&cursor);
            if (ts_node_is_named(child)) {
                children.push_back(child);
            }
        } while (ts_tree_cursor_goto_next_sibling(&cursor));
    }
    ts_tree_cursor_delete(&cursor);
    return children;
}

TSNode field(TSNode node, const std::string& name) {
    return ts_node_child_by_field_name(node, name.data(), static_cast<uint32_t>(name.size()));
}

// Holds the state of one chunking run. The traversal mirrors, step by step,
// the Python fallback in `code_rag.chunking.treesitter_chunker`.
class ChunkBuilder {
public:
    ChunkBuilder(std::string_view source, const LanguageSpec& language, const ChunkingRules& rules)
        : source_(source), text_(source), language_(language), rules_(rules) {}

    std::vector<Chunk> build(TSNode root) {
        expand(root, 0, text_.line_count() - 1, "", "module", true);
        std::sort(chunks_.begin(), chunks_.end(), [](const Chunk& a, const Chunk& b) {
            return std::tie(a.start_line, a.end_line, a.kind, a.symbol) <
                   std::tie(b.start_line, b.end_line, b.kind, b.symbol);
        });
        return std::move(chunks_);
    }

private:
    [[nodiscard]] bool is_definition(TSNode node) const {
        const std::string type = ts_node_type(node);
        if (language_.definitions.count(type) == 0) {
            return false;
        }
        return language_.require_body.count(type) == 0 || !ts_node_is_null(field(node, "body"));
    }

    // Definitions reachable from `node` without crossing another definition, in
    // source order. Iterative, so deeply nested expressions cannot overflow the stack.
    [[nodiscard]] std::vector<TSNode> definitions_in(TSNode node) const {
        std::vector<TSNode> found;
        auto children = named_children(node);
        std::vector<TSNode> stack(children.rbegin(), children.rend());
        while (!stack.empty()) {
            const TSNode child = stack.back();
            stack.pop_back();
            if (is_definition(child)) {
                found.push_back(child);
            } else {
                children = named_children(child);
                stack.insert(stack.end(), children.rbegin(), children.rend());
            }
        }
        return found;
    }

    // For wrapper definitions ("@field"), the node that owns the body.
    [[nodiscard]] TSNode owner(TSNode node) const {
        const std::string& kind = language_.definitions.at(ts_node_type(node));
        if (kind.rfind('@', 0) == 0) {
            const TSNode inner = field(node, kind.substr(1));
            if (!ts_node_is_null(inner)) {
                return inner;
            }
        }
        return node;
    }

    [[nodiscard]] std::string kind_of(TSNode node) const {
        const std::string& kind = language_.definitions.at(ts_node_type(node));
        if (kind.rfind('@', 0) != 0) {
            return kind;
        }
        const TSNode inner = field(node, kind.substr(1));
        if (ts_node_is_null(inner)) {
            return "definition";
        }
        const auto it = language_.definitions.find(ts_node_type(inner));
        return it == language_.definitions.end() ? "definition" : it->second;
    }

    [[nodiscard]] std::string node_text(TSNode node) const {
        const uint32_t begin = ts_node_start_byte(node);
        const uint32_t end = ts_node_end_byte(node);
        return std::string(source_.substr(begin, end - begin));
    }

    [[nodiscard]] std::string resolve_name(TSNode node, int depth = 0) const {
        if (depth > 8) {
            return "";
        }
        for (const auto& name : rules_.name_fields) {
            const TSNode child = field(node, name);
            if (ts_node_is_null(child)) {
                continue;
            }
            if (rules_.name_types.count(ts_node_type(child)) != 0) {
                return node_text(child);
            }
            std::string resolved = resolve_name(child, depth + 1);
            if (!resolved.empty()) {
                return resolved;
            }
        }
        const auto children = named_children(node);
        if (children.empty()) {
            return "";
        }
        if (rules_.name_types.count(ts_node_type(children.front())) != 0) {
            return node_text(children.front());
        }
        return resolve_name(children.front(), depth + 1);
    }

    // The outermost wrapper (export/template) around a definition, or the definition itself.
    [[nodiscard]] TSNode anchor(TSNode node) const {
        TSNode parent = ts_node_parent(node);
        while (!ts_node_is_null(parent) && rules_.wrapper_types.count(ts_node_type(parent)) != 0) {
            node = parent;
            parent = ts_node_parent(node);
        }
        return node;
    }

    // Inclusive 0-based line range of a definition, wrappers and leading comments included.
    [[nodiscard]] std::pair<std::size_t, std::size_t> definition_range(TSNode definition) const {
        const TSNode node = anchor(definition);
        std::size_t first = ts_node_start_point(node).row;
        std::size_t last = ts_node_end_point(node).row;
        if (ts_node_end_point(node).column == 0 && last > first) {
            --last;
        }
        TSNode sibling = ts_node_prev_named_sibling(node);
        while (!ts_node_is_null(sibling) && rules_.comment_types.count(ts_node_type(sibling)) != 0 &&
               ts_node_end_point(sibling).row + 1 >= first) {
            const TSPoint start = ts_node_start_point(sibling);
            if (!text_.starts_line(start.row, start.column)) {
                break;
            }
            first = std::min<std::size_t>(first, start.row);
            sibling = ts_node_prev_named_sibling(sibling);
        }
        return {first, last};
    }

    [[nodiscard]] std::unordered_set<std::size_t> safe_lines(TSNode node) const {
        std::unordered_set<std::size_t> lines;
        for (const TSNode child : named_children(node)) {
            lines.insert(ts_node_start_point(child).row);
            for (const TSNode grandchild : named_children(child)) {
                lines.insert(ts_node_start_point(grandchild).row);
            }
        }
        return lines;
    }

    void emit(std::string kind, std::string symbol, std::size_t first, std::size_t last) {
        chunks_.push_back(Chunk{std::move(kind), std::move(symbol), first + 1, last + 1, text_.text(first, last)});
    }

    void expand(TSNode container, std::size_t first, std::size_t last, const std::string& scope,
                const std::string& kind, bool is_root) {
        std::vector<bool> covered(last - first + 1, false);
        for (const TSNode definition : definitions_in(container)) {
            auto [def_first, def_last] = definition_range(definition);
            def_first = std::max(def_first, first);
            def_last = std::min(def_last, last);
            if (def_first > def_last) {
                continue;
            }
            std::string name = resolve_name(definition);
            if (name.empty()) {
                name = "<anonymous>";
            }
            const std::string symbol = scope.empty() ? name : scope + "." + name;
            const std::string def_kind = kind_of(definition);
            const TSNode body_owner = owner(definition);
            const bool too_big = text_.size(def_first, def_last) > rules_.max_bytes ||
                                 rules_.always_expand.count(ts_node_type(definition)) != 0;
            if (too_big && !definitions_in(body_owner).empty()) {
                expand(body_owner, def_first, def_last, symbol, def_kind, false);
            } else {
                emit(def_kind, symbol, def_first, def_last);
            }
            std::fill(covered.begin() + static_cast<std::ptrdiff_t>(def_first - first),
                      covered.begin() + static_cast<std::ptrdiff_t>(def_last - first + 1), true);
        }

        const auto safe = safe_lines(container);
        std::size_t line = first;
        while (line <= last) {
            if (covered[line - first]) {
                ++line;
                continue;
            }
            std::size_t run_last = line;
            while (run_last + 1 <= last && !covered[run_last + 1 - first]) {
                ++run_last;
            }
            emit_run(line, run_last, first, safe, scope, kind, is_root);
            line = run_last + 1;
        }
    }

    // Emits the code that lies between definitions, split only at statement starts.
    void emit_run(std::size_t first, std::size_t last, std::size_t container_first,
                  const std::unordered_set<std::size_t>& safe, const std::string& scope, const std::string& kind,
                  bool is_root) {
        for (const auto& [piece_first, piece_last] : split(first, last, safe)) {
            std::size_t begin = piece_first;
            std::size_t end = piece_last;
            while (begin <= end && text_.is_blank(begin)) {
                ++begin;
            }
            while (end > begin && text_.is_blank(end)) {
                --end;
            }
            if (begin > end || !text_.has_content(begin, end)) {
                continue;
            }
            if (is_root) {
                emit("module", "", begin, end);
            } else if (begin == container_first) {
                emit(kind, scope, begin, end);
            } else {
                emit("fragment", scope, begin, end);
            }
        }
    }

    [[nodiscard]] std::vector<std::pair<std::size_t, std::size_t>> split(
        std::size_t first, std::size_t last, const std::unordered_set<std::size_t>& safe) const {
        std::vector<std::pair<std::size_t, std::size_t>> pieces;
        std::size_t start = first;
        std::size_t last_safe = 0;
        bool has_safe = false;
        for (std::size_t line = first; line <= last; ++line) {
            if (line > start && safe.count(line) != 0) {
                last_safe = line;
                has_safe = true;
            }
            if (text_.size(start, line) > rules_.max_bytes && has_safe) {
                pieces.emplace_back(start, last_safe - 1);
                start = last_safe;
                has_safe = false;
                for (std::size_t candidate = start + 1; candidate <= line; ++candidate) {
                    if (safe.count(candidate) != 0) {
                        last_safe = candidate;
                        has_safe = true;
                    }
                }
            }
        }
        pieces.emplace_back(start, last);
        return pieces;
    }

    std::string_view source_;
    SourceText text_;
    const LanguageSpec& language_;
    const ChunkingRules& rules_;
    std::vector<Chunk> chunks_;
};

}  // namespace

SyntaxChunker::SyntaxChunker(ChunkingRules rules) : rules_(std::move(rules)) {}

std::vector<Chunk> SyntaxChunker::chunk(std::string_view source, const LanguageSpec& language) const {
    if (language.grammar == nullptr) {
        throw std::invalid_argument("language '" + language.name + "' has no grammar");
    }
    ParserPtr parser(ts_parser_new());
    if (!ts_parser_set_language(parser.get(), language.grammar)) {
        throw std::runtime_error("incompatible grammar for '" + language.name + "'");
    }
    TreePtr tree(ts_parser_parse_string(parser.get(), nullptr, source.data(), static_cast<uint32_t>(source.size())));
    if (!tree) {
        throw std::runtime_error("failed to parse source");
    }
    ChunkBuilder builder(source, language, rules_);
    return builder.build(ts_tree_root_node(tree.get()));
}

}  // namespace codechunker
