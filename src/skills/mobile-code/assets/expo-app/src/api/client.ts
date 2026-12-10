// The one HTTP client of the app. Every API answers the envelope
// {success, status_code, message, data, error: {code, retryable}} (the api-contract skill; same as the web templates):
// this unwraps `data` or throws ApiError carrying the error code. A network failure is an ApiError too.

export interface Envelope<T> {
  success: boolean;
  status_code: number;
  message: string;
  data: T;
  error: { code: string; retryable: boolean };
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly retryable: boolean;

  constructor(status: number, code: string, message: string, retryable: boolean) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryable = retryable;
  }
}

export type Fetch = (input: string, init?: RequestInit) => Promise<Response>;
export type TokenSource = () => Promise<string | null>;

/**
 * A secure store that cannot be read (a locked device, a keychain that is not available yet) must not take down a
 * call that does not need a session: it counts as "no token", and an API that needs one answers 401 for the screen to show.
 */
async function readTokenOrNull(getToken: TokenSource): Promise<string | null> {
  try {
    return await getToken();
  } catch {
    return null;
  }
}

export function createClient(baseUrl: string, fetchImpl: Fetch, getToken?: TokenSource) {
  async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const headers: Record<string, string> = { accept: "application/json" };
    const token = getToken ? await readTokenOrNull(getToken) : null;
    if (token) headers["authorization"] = `Bearer ${token}`;
    const init: RequestInit = { method, headers };
    if (body !== undefined) {
      headers["content-type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    let response: Response;
    try {
      response = await fetchImpl(`${baseUrl}${path}`, init);
    } catch {
      // offline, a dead connection or a timeout: worth a retry, and the screen says so
      throw new ApiError(0, "network", `could not reach ${path}`, true);
    }
    let envelope: Envelope<T>;
    try {
      envelope = (await response.json()) as Envelope<T>;
    } catch {
      throw new ApiError(response.status, "invalid_response", `non-JSON response from ${path}`, false);
    }
    if (!envelope.success) {
      throw new ApiError(envelope.status_code, envelope.error.code, envelope.message, envelope.error.retryable);
    }
    return envelope.data;
  }

  return {
    get: <T>(path: string) => request<T>("GET", path),
    post: <T>(path: string, body: unknown) => request<T>("POST", path, body),
  };
}

export type Client = ReturnType<typeof createClient>;
