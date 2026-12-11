export interface Chunk {
  id: string;
  path: string;
  language: string;
  kind: string;
  symbol: string;
  start_line: number;
  end_line: number;
  text: string;
}

export interface Hit {
  score: number;
  chunk: Chunk;
}

export interface SearchRequest {
  query: string;
  limit?: number;
  language?: string;
  path_prefix?: string;
}

export interface SearchResponse {
  query: string;
  took_ms: number;
  hits: Hit[];
}

export interface Stats {
  repository: string;
  files: number;
  chunks: number;
  vectors: number;
  languages: Record<string, number>;
  chunker: string;
  embedder: string;
  vector_backend: string;
}

export interface IndexReport {
  files_scanned: number;
  files_added: number;
  files_modified: number;
  files_deleted: number;
  files_unchanged: number;
  files_failed: number;
  chunks_embedded: number;
  chunks_reused: number;
  chunks_removed: number;
  seconds: number;
  errors: string[];
}

export type IndexState = "idle" | "running" | "succeeded" | "failed";

export interface IndexStatus {
  state: IndexState;
  total_files: number;
  processed_files: number;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  counts: Record<string, number>;
  report: IndexReport | null;
}
