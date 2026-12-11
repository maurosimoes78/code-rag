import type { IndexStatus, SearchRequest, SearchResponse, Stats } from "./types";

/** Port used by the UI; components never call fetch directly. */
export interface ApiClient {
  search(request: SearchRequest): Promise<SearchResponse>;
  stats(): Promise<Stats>;
  startIndex(): Promise<IndexStatus>;
  indexStatus(): Promise<IndexStatus>;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Fetch = typeof fetch;

/** Adapter: implements the port over the backend's HTTP API. */
export class HttpApiClient implements ApiClient {
  constructor(
    private readonly baseUrl = "",
    private readonly fetchFn: Fetch = (...args) => fetch(...args),
  ) {}

  search(request: SearchRequest): Promise<SearchResponse> {
    return this.request("/api/search", { method: "POST", body: JSON.stringify(request) });
  }

  stats(): Promise<Stats> {
    return this.request("/api/stats");
  }

  startIndex(): Promise<IndexStatus> {
    // 409 means a run is already in progress: its status is still useful.
    return this.request("/api/index", { method: "POST" }, [409]);
  }

  indexStatus(): Promise<IndexStatus> {
    return this.request("/api/index/status");
  }

  private async request<T>(path: string, init: RequestInit = {}, accepted: number[] = []): Promise<T> {
    const response = await this.fetchFn(`${this.baseUrl}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init.headers },
    });
    if (!response.ok && !accepted.includes(response.status)) {
      throw new ApiError(response.status, `${init.method ?? "GET"} ${path} failed with ${response.status}`);
    }
    return (await response.json()) as T;
  }
}
