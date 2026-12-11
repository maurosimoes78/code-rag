import { type FormEvent, useState } from "react";

import type { SearchRequest } from "../api/types";

interface SearchBarProps {
  languages: string[];
  busy: boolean;
  onSearch(request: SearchRequest): void;
}

export function SearchBar({ languages, busy, onSearch }: SearchBarProps) {
  const [query, setQuery] = useState("");
  const [language, setLanguage] = useState("");
  const [pathPrefix, setPathPrefix] = useState("");
  const [limit, setLimit] = useState(10);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!query.trim()) {
      return;
    }
    onSearch({
      query: query.trim(),
      limit,
      language: language || undefined,
      path_prefix: pathPrefix.trim() || undefined,
    });
  }

  return (
    <form className="search-bar" onSubmit={submit} role="search">
      <input
        className="query"
        type="search"
        placeholder="Describe the code you are looking for…"
        aria-label="Search query"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        autoFocus
      />
      <select aria-label="Language" value={language} onChange={(event) => setLanguage(event.target.value)}>
        <option value="">All languages</option>
        {languages.map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </select>
      <input
        className="path-prefix"
        type="text"
        placeholder="path/prefix"
        aria-label="Path prefix"
        value={pathPrefix}
        onChange={(event) => setPathPrefix(event.target.value)}
      />
      <select aria-label="Results" value={limit} onChange={(event) => setLimit(Number(event.target.value))}>
        {[5, 10, 20, 50].map((value) => (
          <option key={value} value={value}>
            {value} results
          </option>
        ))}
      </select>
      <button type="submit" disabled={busy || !query.trim()}>
        {busy ? "Searching…" : "Search"}
      </button>
    </form>
  );
}
