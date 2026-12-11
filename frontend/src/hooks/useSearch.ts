import { useCallback, useRef, useState } from "react";

import type { ApiClient } from "../api/client";
import type { SearchRequest, SearchResponse } from "../api/types";

export function useSearch(api: ApiClient) {
  const [response, setResponse] = useState<SearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const latest = useRef(0);

  const search = useCallback(
    async (request: SearchRequest) => {
      // Only the most recent request may update the state.
      const ticket = ++latest.current;
      setLoading(true);
      setError(null);
      try {
        const result = await api.search(request);
        if (ticket === latest.current) {
          setResponse(result);
        }
      } catch (caught) {
        if (ticket === latest.current) {
          setError(caught instanceof Error ? caught.message : String(caught));
        }
      } finally {
        if (ticket === latest.current) {
          setLoading(false);
        }
      }
    },
    [api],
  );

  return { response, error, loading, search };
}
