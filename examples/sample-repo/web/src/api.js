const DEFAULT_RETRIES = 3;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * fetch() wrapper with JSON handling and exponential backoff on 5xx and
 * network errors.
 */
export async function fetchJson(url, options = {}, retries = DEFAULT_RETRIES) {
  let attempt = 0;
  for (;;) {
    try {
      const response = await fetch(url, {
        ...options,
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      });
      if (response.status >= 500 && attempt < retries) {
        throw new Error(`server error ${response.status}`);
      }
      if (!response.ok) {
        throw new HttpError(response.status, await response.text());
      }
      return await response.json();
    } catch (error) {
      if (error instanceof HttpError || attempt >= retries) {
        throw error;
      }
      attempt += 1;
      await sleep(2 ** attempt * 100);
    }
  }
}

export class HttpError extends Error {
  constructor(status, body) {
    super(`HTTP ${status}`);
    this.status = status;
    this.body = body;
  }

  get isClientError() {
    return this.status >= 400 && this.status < 500;
  }
}
