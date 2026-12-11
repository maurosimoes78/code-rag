#include <gtest/gtest.h>

#include <algorithm>
#include <string>
#include <vector>

#include "codechunker/language_registry.hpp"
#include "codechunker/syntax_chunker.hpp"

using codechunker::Chunk;
using codechunker::LanguageRegistry;
using codechunker::SyntaxChunker;

namespace {

std::vector<Chunk> chunk(const std::string& language, const std::string& source, std::size_t max_bytes = 1500) {
    static const auto registry = LanguageRegistry::builtin();
    auto rules = registry.rules();
    rules.max_bytes = max_bytes;
    return SyntaxChunker(rules).chunk(source, *registry.by_name(language));
}

const Chunk* find_symbol(const std::vector<Chunk>& chunks, const std::string& symbol) {
    const auto it = std::find_if(chunks.begin(), chunks.end(), [&](const Chunk& c) { return c.symbol == symbol; });
    return it == chunks.end() ? nullptr : &*it;
}

const std::string kPythonModule =
    "import os\n"
    "\n"
    "# Greets people.\n"
    "class Greeter:\n"
    "    def __init__(self, name):\n"
    "        self.name = name\n"
    "\n"
    "    def greet(self):\n"
    "        return f\"hello {self.name}\"\n"
    "\n"
    "\n"
    "@cache\n"
    "def helper(x):\n"
    "    return x * 2\n"
    "\n"
    "print(helper(2))\n";

}  // namespace

TEST(SyntaxChunker, KeepsSmallClassWholeWithLeadingComment) {
    const auto chunks = chunk("python", kPythonModule);
    const Chunk* greeter = find_symbol(chunks, "Greeter");
    ASSERT_NE(greeter, nullptr);
    EXPECT_EQ(greeter->kind, "class");
    EXPECT_EQ(greeter->start_line, 3u);
    EXPECT_EQ(greeter->end_line, 9u);
    EXPECT_EQ(greeter->text.rfind("# Greets people.\nclass Greeter:", 0), 0u);
    EXPECT_EQ(find_symbol(chunks, "Greeter.greet"), nullptr);
}

TEST(SyntaxChunker, DecoratedFunctionKeepsDecoratorAndInnerKind) {
    const auto chunks = chunk("python", kPythonModule);
    const Chunk* helper = find_symbol(chunks, "helper");
    ASSERT_NE(helper, nullptr);
    EXPECT_EQ(helper->kind, "function");
    EXPECT_EQ(helper->start_line, 12u);
    EXPECT_EQ(helper->end_line, 14u);
}

TEST(SyntaxChunker, GroupsTopLevelCodeIntoModuleChunks) {
    const auto chunks = chunk("python", kPythonModule);
    std::vector<std::string> modules;
    for (const auto& c : chunks) {
        if (c.kind == "module") {
            modules.push_back(c.text);
        }
    }
    EXPECT_EQ(modules, (std::vector<std::string>{"import os", "print(helper(2))"}));
}

TEST(SyntaxChunker, ExpandsOversizedClassIntoHeaderAndMethods) {
    const auto chunks = chunk("python", kPythonModule, 60);
    const Chunk* header = find_symbol(chunks, "Greeter");
    ASSERT_NE(header, nullptr);
    EXPECT_EQ(header->kind, "class");
    EXPECT_EQ(header->text, "# Greets people.\nclass Greeter:");

    const Chunk* init = find_symbol(chunks, "Greeter.__init__");
    ASSERT_NE(init, nullptr);
    EXPECT_EQ(init->kind, "function");
    EXPECT_EQ(init->text, "    def __init__(self, name):\n        self.name = name");
    ASSERT_NE(find_symbol(chunks, "Greeter.greet"), nullptr);
}

TEST(SyntaxChunker, NeverCutsADefinitionWithoutNestedDefinitions) {
    std::string body;
    for (int i = 0; i < 200; ++i) {
        body += "    total += " + std::to_string(i) + "\n";
    }
    const std::string source = "def long_function():\n    total = 0\n" + body + "    return total\n";
    const auto chunks = chunk("python", source, 100);
    ASSERT_EQ(chunks.size(), 1u);
    EXPECT_EQ(chunks.front().symbol, "long_function");
    EXPECT_EQ(chunks.front().start_line, 1u);
    EXPECT_EQ(chunks.front().end_line, 203u);
}

TEST(SyntaxChunker, SplitsLongModuleCodeOnlyAtStatementBoundaries) {
    std::string source;
    for (int i = 0; i < 40; ++i) {
        source += "value_" + std::to_string(i) + " = compute(" + std::to_string(i) + ")\n";
    }
    const auto chunks = chunk("python", source, 200);
    ASSERT_GT(chunks.size(), 1u);
    std::size_t expected_start = 1;
    for (const auto& c : chunks) {
        EXPECT_EQ(c.kind, "module");
        EXPECT_EQ(c.start_line, expected_start);
        expected_start = c.end_line + 1;
    }
    EXPECT_EQ(expected_start, 41u);
}

TEST(SyntaxChunker, ResolvesQualifiedCppNamesAndSkipsForwardDeclarations) {
    const std::string source =
        "namespace geo {\n"
        "class Shape;\n"
        "struct Point { double x; double y; };\n"
        "double Point::length() const { return 0.0; }\n"
        "}  // namespace geo\n";
    const auto chunks = chunk("cpp", source, 40);
    ASSERT_NE(find_symbol(chunks, "geo.Point"), nullptr);
    ASSERT_NE(find_symbol(chunks, "geo.Point::length"), nullptr);
    EXPECT_EQ(find_symbol(chunks, "geo.Shape"), nullptr);
    const Chunk* header = find_symbol(chunks, "geo");
    ASSERT_NE(header, nullptr);
    EXPECT_EQ(header->kind, "namespace");
    EXPECT_EQ(header->text, "namespace geo {\nclass Shape;");
}

TEST(SyntaxChunker, NamespacesAreAlwaysExpanded) {
    const auto chunks = chunk("cpp", "namespace util {\nint one() { return 1; }\n}\n");
    ASSERT_EQ(chunks.size(), 2u);
    EXPECT_EQ(chunks[0].kind, "namespace");
    EXPECT_EQ(chunks[0].text, "namespace util {");
    EXPECT_EQ(chunks[1].symbol, "util.one");
}

TEST(SyntaxChunker, WrappersKeepTheirPrefixAndDocComment) {
    const auto cpp = chunk("cpp", "// A box.\ntemplate <typename T>\nclass Box { T value; };\n");
    ASSERT_EQ(cpp.size(), 1u);
    EXPECT_EQ(cpp.front().symbol, "Box");
    EXPECT_EQ(cpp.front().start_line, 1u);

    const auto js = chunk("javascript", "/** Adds. */\nexport function add(a, b) {\n  return a + b;\n}\n");
    ASSERT_EQ(js.size(), 1u);
    EXPECT_EQ(js.front().text.rfind("/** Adds. */\nexport function", 0), 0u);
}

TEST(SyntaxChunker, ChunksJavaScriptTypeScriptGoAndJava) {
    const auto js = chunk("javascript", "export function add(a, b) {\n  return a + b;\n}\n");
    ASSERT_EQ(js.size(), 1u);
    EXPECT_EQ(js.front().symbol, "add");
    EXPECT_EQ(js.front().text, "export function add(a, b) {\n  return a + b;\n}");

    const auto ts = chunk("typescript", "interface User {\n  id: number;\n}\nenum Color { Red }\n");
    ASSERT_NE(find_symbol(ts, "User"), nullptr);
    EXPECT_EQ(find_symbol(ts, "User")->kind, "interface");
    EXPECT_EQ(find_symbol(ts, "Color")->kind, "enum");

    const auto go = chunk("go", "package main\n\ntype Server struct{}\n\nfunc (s *Server) Run() error {\n\treturn nil\n}\n");
    ASSERT_NE(find_symbol(go, "Server"), nullptr);
    EXPECT_EQ(find_symbol(go, "Server")->kind, "type");
    EXPECT_EQ(find_symbol(go, "Run")->kind, "method");

    const auto java = chunk("java", "class App {\n  App() {}\n  void run() {}\n}\n", 10);
    EXPECT_EQ(find_symbol(java, "App.App")->kind, "constructor");
    EXPECT_EQ(find_symbol(java, "App.run")->kind, "method");
}

TEST(SyntaxChunker, CoversEveryNonBlankLine) {
    const auto chunks = chunk("python", kPythonModule, 60);
    std::vector<bool> covered(17, false);
    for (const auto& c : chunks) {
        for (std::size_t line = c.start_line; line <= c.end_line; ++line) {
            covered[line] = true;
        }
    }
    for (std::size_t line : {1u, 3u, 4u, 5u, 6u, 8u, 9u, 12u, 13u, 14u, 16u}) {
        EXPECT_TRUE(covered[line]) << "line " << line;
    }
}

TEST(SyntaxChunker, HandlesEmptySource) {
    EXPECT_TRUE(chunk("python", "").empty());
}
