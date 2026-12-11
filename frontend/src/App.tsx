import type { ApiClient } from "./api/client";
import { IndexPanel } from "./components/IndexPanel";
import { ResultCard } from "./components/ResultCard";
import { SearchBar } from "./components/SearchBar";
import { useIndex } from "./hooks/useIndex";
import { useSearch } from "./hooks/useSearch";

const LANGUAGES = ["python", "javascript", "typescript", "cpp", "go", "java"];

export function App({ api }: { api: ApiClient }) {
  const index = useIndex(api);
  const { response, error, loading, search } = useSearch(api);
  const problem = error ?? index.error;

  return (
    <div className="app">
      <header className="app-header">
        <h1>
          code<span>-rag</span>
        </h1>
        <p className="tagline">Local semantic search over your source code</p>
      </header>

      <IndexPanel stats={index.stats} status={index.status} onReindex={() => void index.reindex()} />
      <SearchBar languages={LANGUAGES} busy={loading} onSearch={(request) => void search(request)} />

      {problem && (
        <p className="error" role="alert">
          {problem}
        </p>
      )}

      {response && (
        <section className="results" aria-label="Results">
          <p className="summary">
            {response.hits.length} results in {response.took_ms} ms
          </p>
          {response.hits.map((hit) => (
            <ResultCard key={hit.chunk.id} hit={hit} />
          ))}
        </section>
      )}
    </div>
  );
}
