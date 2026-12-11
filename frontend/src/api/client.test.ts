import { ApiError, HttpApiClient } from "./client";

function fakeFetch(status: number, body: unknown) {
  return vi.fn(async () => new Response(JSON.stringify(body), { status }));
}

describe("HttpApiClient", () => {
  it("posts search requests as JSON", async () => {
    const fetchFn = fakeFetch(200, { query: "q", took_ms: 1, hits: [] });
    const client = new HttpApiClient("http://api", fetchFn);

    await expect(client.search({ query: "q", limit: 5 })).resolves.toEqual({ query: "q", took_ms: 1, hits: [] });
    expect(fetchFn).toHaveBeenCalledWith(
      "http://api/api/search",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ query: "q", limit: 5 }) }),
    );
  });

  it("accepts 409 when an indexing run is already in progress", async () => {
    const client = new HttpApiClient("", fakeFetch(409, { state: "running" }));
    await expect(client.startIndex()).resolves.toEqual({ state: "running" });
  });

  it("raises ApiError on failures", async () => {
    const client = new HttpApiClient("", fakeFetch(500, { detail: "boom" }));
    await expect(client.stats()).rejects.toBeInstanceOf(ApiError);
  });
});
