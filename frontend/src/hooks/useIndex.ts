import { useCallback, useEffect, useState } from "react";

import type { ApiClient } from "../api/client";
import type { IndexStatus, Stats } from "../api/types";

/** Loads the index statistics and drives a re-index, polling while it runs. */
export function useIndex(api: ApiClient, pollMs = 500) {
  const [stats, setStats] = useState<Stats | null>(null);
  const [status, setStatus] = useState<IndexStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [nextStats, nextStatus] = await Promise.all([api.stats(), api.indexStatus()]);
      setStats(nextStats);
      setStatus(nextStatus);
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, [api]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (status?.state !== "running") {
      return undefined;
    }
    const timer = setTimeout(() => void refresh(), pollMs);
    return () => clearTimeout(timer);
  }, [status, refresh, pollMs]);

  const reindex = useCallback(async () => {
    try {
      setStatus(await api.startIndex());
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, [api]);

  return { stats, status, error, reindex };
}
