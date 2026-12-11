import type { ApiClient } from "../api/client";
import type { Hit, IndexStatus, SearchRequest, SearchResponse, Stats } from "../api/types";

export const sampleHit: Hit = {
  score: 0.8123,
  chunk: {
    id: "abc",
    path: "inventory/pricing.py",
    language: "python",
    kind: "function",
    symbol: "volume_discount",
    start_line: 8,
    end_line: 10,
    text: 'def volume_discount(quantity: int) -> Decimal:\n    """Tiered discount."""\n    return Decimal("0")',
  },
};

export const sampleStats: Stats = {
  repository: "/repo",
  files: 8,
  chunks: 42,
  vectors: 42,
  languages: { python: 20, go: 22 },
  chunker: "native",
  embedder: "hashing-1024",
  vector_backend: "faiss",
};

export const idleStatus: IndexStatus = {
  state: "idle",
  total_files: 0,
  processed_files: 0,
  started_at: null,
  finished_at: null,
  error: null,
  counts: {},
  report: null,
};

/** In-memory test double of the API port. */
export class FakeApiClient implements ApiClient {
  readonly searches: SearchRequest[] = [];
  statuses: IndexStatus[] = [idleStatus];

  constructor(private readonly hits: Hit[] = [sampleHit]) {}

  async search(request: SearchRequest): Promise<SearchResponse> {
    this.searches.push(request);
    return { query: request.query, took_ms: 3.5, hits: this.hits };
  }

  async stats(): Promise<Stats> {
    return sampleStats;
  }

  async startIndex(): Promise<IndexStatus> {
    return { ...idleStatus, state: "running", total_files: 8, processed_files: 1 };
  }

  async indexStatus(): Promise<IndexStatus> {
    return this.statuses.length > 1 ? this.statuses.shift()! : this.statuses[0];
  }
}
