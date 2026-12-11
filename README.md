# code-rag

[![CI](https://github.com/maurosimoes78/code-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/maurosimoes78/code-rag/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Fast, local retrieval-augmented search over source code.**

code-rag indexes a repository into syntax-aware chunks — one class, function or
method per chunk, never cut in the middle — embeds them locally and lets you
search them semantically from a CLI, an HTTP API or a web UI with syntax
highlighting. Nothing leaves your machine: no hosted embedding API, no external
database required.

I built it as the retrieval layer I wanted for code assistants and for
navigating large, unfamiliar code bases: fast to (re)index, precise about chunk
boundaries, and easy to run anywhere.

![C++](https://img.shields.io/badge/C%2B%2B17-Tree--sitter-informational) ![Python](https://img.shields.io/badge/Python-3.10%2B-informational) ![React](https://img.shields.io/badge/React-Vite%20%2B%20TS-informational)

---

## Features

- **Syntax-aware chunking in C++** with [Tree-sitter](https://tree-sitter.github.io/):
  Python, JavaScript, TypeScript, C/C++, Go and Java. Chunks follow classes,
  functions and methods, keep their doc comments and `export`/`template`
  prefixes, and are never split mid-definition.
- **Pure-Python fallback** behind the same interface, producing *byte-identical*
  output (enforced by a parity test), for environments where the native binary
  cannot be built.
- **Incremental indexing**: unchanged files are skipped by size/mtime and
  SHA-256; inside a changed file only new chunks are embedded — chunk ids are
  content-addressed, so a function that merely moved keeps its vector.
- **Local embeddings** via [FastEmbed](https://github.com/qdrant/fastembed)
  (ONNX Runtime, CPU), plus a dependency-free hashing embedder for CI and
  air-gapped machines.
- **Pluggable vector stores**: [FAISS](https://github.com/facebookresearch/faiss)
  in-process by default, [Qdrant](https://qdrant.tech/) (embedded or server)
  as an alternative.
- **FastAPI** backend with background re-indexing and progress reporting;
  searches keep being served from the last committed index while a run is in
  progress.
- **React + TypeScript UI** with syntax highlighting and real source line numbers.

## Architecture

```mermaid
flowchart LR
    subgraph Indexing
        S[RepositoryScanner<br/>.gitignore aware] --> C{Chunker<br/>Strategy}
        C -->|native| N[code-chunker<br/>C++ / Tree-sitter]
        C -->|fallback| P[TreeSitterChunker<br/>Python bindings]
        N & P --> I[IndexingService<br/>incremental]
        I --> E{Embedder<br/>Strategy}
        E --> FE[FastEmbed / ONNX]
        E --> HE[Hashing]
        I --> V{VectorStore<br/>Strategy}
        V --> F[FAISS]
        V --> Q[Qdrant]
        I --> DB[(SQLite<br/>chunks · manifest)]
    end
    subgraph Serving
        UI[React UI] -->|/api| API[FastAPI]
        CLI[code-rag CLI] --> SS
        API --> SS[SearchService] --> E & V & DB
        API --> J[IndexJobRunner<br/>Observer] --> I
    end
```

The backend follows a ports-and-adapters layout. The application services only
depend on the protocols in [`domain/ports.py`](backend/src/code_rag/domain/ports.py);
concrete adapters are chosen in a single composition root,
[`container.py`](backend/src/code_rag/container.py).

| Pattern | Where |
|---|---|
| **Strategy** | `Chunker` (native / Python), `Embedder` (FastEmbed / hashing), `VectorStore` (FAISS / Qdrant), `ChunkWriter` in C++ |
| **Adapter** | `NativeChunker` (child process), `FastEmbedEmbedder`, `QdrantVectorStore`, `HttpApiClient` in the UI |
| **Factory Method** | `create_chunker`, `create_embedder`, `create_vector_store`, `LanguageRegistry::from_json` |
| **Registry** | `LanguageCatalog` / `LanguageRegistry` (language by extension), grammar providers |
| **Facade** | `ChunkingService` in C++ (read → detect → chunk → write) |
| **Observer** | `IndexObserver` events feeding the background job status |
| **Unit of Work** | one SQLite transaction per indexing run |
| **Null Object** | `NullObserver` |
| **Parameter Object** | `IndexStores` |

### How chunking works

Both chunkers implement the same algorithm, driven by one shared
specification, [`shared/languages.json`](shared/languages.json) — the C++
build embeds it at compile time and the Python package reads it at run time,
so the rules exist in exactly one place.

1. The file is parsed with Tree-sitter.
2. Every definition node (class, function, method, interface, …) reachable
   from the root without crossing another definition becomes a candidate. Its
   range is extended to cover wrapper nodes (`export …`, `template <…>`) and
   the comments directly above it.
3. A candidate that fits in `max_bytes` (default 1500) is emitted whole.
4. A larger candidate that contains nested definitions — a big class or
   namespace — is expanded recursively: its methods become their own chunks
   (`Class.method`), and the remaining lines (the class header, fields) become
   a header chunk. Namespaces are always expanded this way, since a namespace
   is a scope rather than a unit of meaning. A definition *without* nested
   definitions is never cut, whatever its size.
5. Code outside definitions (imports, constants, scripts) is grouped into
   `module` chunks, split only at statement boundaries.

Each chunk records its kind, its qualified symbol, its exact 1-based line range
and its text: the source lines of that range, with line endings normalised to
`\n` (invalid UTF-8 bytes are replaced with U+FFFD).

## Repository layout

```
native/              C++17 chunker: library, `code-chunker` CLI, GoogleTest suite
shared/              languages.json — the single chunking specification
backend/             Python package `code_rag`: indexer, stores, FastAPI app, CLI
  src/code_rag/
    domain/          value objects and ports (interfaces)
    chunking/        native adapter, Python fallback, factory
    embedding/       FastEmbed and hashing embedders
    storage/         SQLite repositories, FAISS and Qdrant stores
    services/        scanner, incremental indexing, search, background jobs
    api/             FastAPI application and schemas
  tests/             pytest suite (incl. native/Python parity)
frontend/            React + Vite + TypeScript UI, vitest suite
examples/sample-repo a small polyglot repository for demos and tests
```

## Installation

### Requirements

- Python 3.10+
- Node.js 20.19+ or 22.12+ (only for the UI)
- CMake 3.20+ and a C++17 compiler (MSVC 2022, GCC 11+ or Clang 14+) for the
  native chunker — optional, see the fallback below

### 1. Native chunker

```bash
cmake -S native -B build/native -DCMAKE_BUILD_TYPE=Release
cmake --build build/native --config Release --parallel
ctest --test-dir build/native -C Release --output-on-failure
```

CMake downloads Tree-sitter, the grammars, nlohmann/json and GoogleTest. The
binary ends up in `build/native/code-chunker` (or
`build/native/Release/code-chunker.exe` with Visual Studio). Put it on your
`PATH` or point `CODE_RAG_CHUNKER_BIN` at it.

> **No compiler?** Skip this step. With `CODE_RAG_CHUNKER=auto` (the default)
> code-rag uses the native binary when it finds one and otherwise falls back to
> the Python Tree-sitter bindings, which produce the same chunks — only slower
> on large repositories. Use `CODE_RAG_CHUNKER=native` to make the binary
> mandatory.

### 2. Backend

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e "backend[fastembed]"         # add ,qdrant for the Qdrant backend
```

The first run with the FastEmbed embedder downloads the model
(`BAAI/bge-small-en-v1.5`, ~130 MB) into the FastEmbed cache.

### 3. Frontend

```bash
cd frontend
npm ci
npm run build                        # outputs frontend/dist
```

## Usage

### Command line

```bash
# Index (or re-index incrementally) a repository
code-rag index --repo path/to/repo

# Search it
code-rag search --repo path/to/repo "where do we retry failed HTTP requests" -k 5

# Inspect how a file is chunked
code-rag chunk path/to/file.py
```

Try it on the bundled example:

```bash
code-rag index --repo examples/sample-repo
code-rag search --repo examples/sample-repo "evict the least recently used entry"
```

### API and UI

```bash
code-rag serve --repo path/to/repo --static-dir frontend/dist
# open http://127.0.0.1:8000
```

For UI development, run `code-rag serve` and, in `frontend/`, `npm run dev`
(Vite proxies `/api` to port 8000).

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | liveness and version |
| `GET` | `/api/stats` | files, chunks, languages and active adapters |
| `POST` | `/api/search` | `{"query", "limit", "language", "path_prefix"}` → ranked chunks |
| `POST` | `/api/index` | start a background incremental re-index (`409` if one is running) |
| `GET` | `/api/index/status` | progress and report of the current or last run |

Interactive documentation is served at `/docs`.

### Configuration

Every setting can be given as an environment variable (or in a `.env` file):

| Variable | Default | Description |
|---|---|---|
| `CODE_RAG_REPO` | `.` | repository to index |
| `CODE_RAG_INDEX_DIR` | `<repo>/.code-rag` | where the index is stored |
| `CODE_RAG_CHUNKER` | `auto` | `auto`, `native` or `python` |
| `CODE_RAG_CHUNKER_BIN` | — | path to `code-chunker` |
| `CODE_RAG_MAX_CHUNK_BYTES` | `1500` | size above which definitions are expanded |
| `CODE_RAG_MAX_FILE_BYTES` | `1000000` | larger files are skipped |
| `CODE_RAG_EMBEDDER` | `fastembed` | `fastembed` or `hashing` |
| `CODE_RAG_EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | any FastEmbed text model |
| `CODE_RAG_MODEL_CACHE_DIR` | FastEmbed default | model cache location |
| `CODE_RAG_VECTOR_BACKEND` | `faiss` | `faiss` or `qdrant` |
| `CODE_RAG_QDRANT_LOCATION` | `<index>/qdrant` | `:memory:`, a local path or `http://host:6333` |
| `CODE_RAG_QDRANT_COLLECTION` | one per repository | collection name |
| `CODE_RAG_CORS_ORIGINS` | Vite dev server | JSON list of allowed origins |

Changing the embedder, the model, the vector backend or the chunk size is
detected on the next run and the index is rebuilt automatically. The same
happens after a run that failed half-way, so the vectors and the chunk table
never drift apart.

### Using Qdrant

```bash
pip install -e "backend[fastembed,qdrant]"
docker run -p 6333:6333 qdrant/qdrant
CODE_RAG_VECTOR_BACKEND=qdrant CODE_RAG_QDRANT_LOCATION=http://localhost:6333 \
  code-rag index --repo path/to/repo
```

Without a server, Qdrant runs embedded in `<index>/qdrant`. Each repository
gets its own collection, so several repositories can share one server.

## Testing

```bash
# C++ (GoogleTest through CTest)
ctest --test-dir build/native -C Release --output-on-failure

# Python — set the binary to also run the native/Python parity tests
CODE_RAG_CHUNKER_BIN=build/native/code-chunker pytest backend

# Frontend
cd frontend && npm test
```

The parity test runs both chunkers over the example repository and over this
project's own Python and C++ sources at several chunk sizes and requires
identical results. CI (GitHub Actions) builds and tests the native chunker on
Linux and Windows, runs the Python suite against the freshly built binary on
Python 3.10 and 3.12, and type-checks, tests and builds the UI.

## Performance notes

- The native chunker processes a whole batch of files in one process start,
  streaming JSON Lines back to Python.
- Re-indexing an unchanged repository only stats each file and reads its first
  8 KB (binary detection); nothing is parsed or embedded.
- Embeddings are computed in batches; FAISS uses exact inner-product search over
  normalised vectors (cosine similarity), which stays fast up to hundreds of
  thousands of chunks. The `VectorStore` interface leaves room for an
  approximate index (HNSW, IVF) when that is needed.

## Limitations and roadmap

- Only the root `.gitignore` is honoured; nested ignore files are not yet.
- Six languages are supported; adding one means adding its grammar to
  `native/CMakeLists.txt`, its wheel to `backend/pyproject.toml` and its node
  types to `shared/languages.json`.
- Possible next steps: hybrid (BM25 + vector) ranking, a re-ranker, file
  watching for continuous indexing, and an MCP server exposing search to
  editors and assistants.

## License

[MIT](LICENSE) © 2026 Mauro Simoes
