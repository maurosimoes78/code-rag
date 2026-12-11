// code-chunker: splits source files into syntax-aware chunks and prints one
// JSON object per file (JSON Lines) on stdout.
//
// This file is the composition root: it parses the command line and wires the
// registry, the chunker strategy and the writer together.

#include <cstdlib>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

#include <nlohmann/json.hpp>

#include "codechunker/chunking_service.hpp"

namespace {

constexpr const char* kUsage =
    "usage: code-chunker [--max-bytes N] [--files-from FILE|-] [FILE...]\n"
    "       code-chunker --list-languages | --version\n";

struct Options {
    std::size_t max_bytes = 0;
    std::string files_from;
    std::vector<std::string> files;
    bool list_languages = false;
    bool version = false;
};

Options parse_arguments(int argc, char** argv) {
    Options options;
    for (int index = 1; index < argc; ++index) {
        const std::string argument = argv[index];
        const bool has_value = index + 1 < argc;
        if (argument == "--max-bytes" && has_value) {
            options.max_bytes = std::stoul(argv[++index]);
        } else if (argument == "--files-from" && has_value) {
            options.files_from = argv[++index];
        } else if (argument == "--list-languages") {
            options.list_languages = true;
        } else if (argument == "--version") {
            options.version = true;
        } else if (argument == "-h" || argument == "--help") {
            std::cout << kUsage;
            std::exit(EXIT_SUCCESS);
        } else if (!argument.empty() && argument.front() == '-') {
            throw std::invalid_argument("unknown option: " + argument);
        } else {
            options.files.push_back(argument);
        }
    }
    return options;
}

void read_paths(std::istream& input, std::vector<std::string>& paths) {
    std::string line;
    while (std::getline(input, line)) {
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        if (!line.empty()) {
            paths.push_back(line);
        }
    }
}

void print_languages(const codechunker::LanguageRegistry& registry) {
    nlohmann::json languages = nlohmann::json::object();
    for (const auto& language : registry.languages()) {
        languages[language.name] = language.extensions;
    }
    std::cout << languages.dump() << '\n';
}

}  // namespace

int main(int argc, char** argv) {
#ifdef _WIN32
    // Paths arrive as UTF-8 and JSON leaves as UTF-8: no newline translation.
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    std::ios::sync_with_stdio(false);
    try {
        Options options = parse_arguments(argc, argv);
        if (options.version) {
            std::cout << "code-chunker 0.1.0\n";
            return EXIT_SUCCESS;
        }

        const auto registry = codechunker::LanguageRegistry::builtin();
        if (options.list_languages) {
            print_languages(registry);
            return EXIT_SUCCESS;
        }

        if (options.files_from == "-") {
            read_paths(std::cin, options.files);
        } else if (!options.files_from.empty()) {
            std::ifstream list(options.files_from, std::ios::binary);
            if (!list) {
                throw std::runtime_error("cannot open " + options.files_from);
            }
            read_paths(list, options.files);
        }

        codechunker::ChunkingRules rules = registry.rules();
        if (options.max_bytes > 0) {
            rules.max_bytes = options.max_bytes;
        }
        const codechunker::SyntaxChunker chunker(std::move(rules));
        codechunker::JsonLinesWriter writer(std::cout);
        codechunker::ChunkingService service(registry, chunker, writer);
        service.run(options.files);
        return EXIT_SUCCESS;
    } catch (const std::exception& error) {
        std::cerr << "code-chunker: " << error.what() << '\n' << kUsage;
        return EXIT_FAILURE;
    }
}
