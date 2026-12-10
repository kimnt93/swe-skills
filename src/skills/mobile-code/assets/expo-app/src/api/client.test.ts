import { ApiError, createClient } from "./client";

function respond(body: unknown, status = 200) {
  return async () => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

test("unwraps data from a successful envelope", async () => {
  const client = createClient("http://api", respond({
    success: true, status_code: 200, message: "ok", data: { id: "o1" }, error: { code: "", retryable: false },
  }));
  await expect(client.get<{ id: string }>("/v1/orders/o1")).resolves.toEqual({ id: "o1" });
});

test("throws ApiError with the envelope's error code and whether a retry is worth it", async () => {
  const client = createClient("http://api", respond({
    success: false, status_code: 503, message: "busy", data: null, error: { code: "unavailable", retryable: true },
  }, 503));
  await expect(client.get("/v1/products")).rejects.toMatchObject({ name: "ApiError", code: "unavailable", status: 503, retryable: true });
});

test("a non-JSON response is an ApiError, not a crash", async () => {
  const client = createClient("http://api", async () => new Response("<html>bad gateway</html>", { status: 502 }));
  const error = await client.get("/v1/orders").catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect((error as ApiError).code).toBe("invalid_response");
});

test("a failed connection is a retryable ApiError with the code network", async () => {
  const client = createClient("http://api", async () => { throw new TypeError("Network request failed"); });
  await expect(client.get("/v1/products")).rejects.toMatchObject({ code: "network", retryable: true });
});

test("the session token, when there is one, goes in the authorization header", async () => {
  const seen: Record<string, string>[] = [];
  const client = createClient("http://api", async (_url, init) => {
    seen.push(init?.headers as Record<string, string>);
    return respond({ success: true, status_code: 200, message: "ok", data: null, error: { code: "", retryable: false } })();
  }, async () => "t0k3n");
  await client.get("/v1/products");
  expect(seen[0]?.["authorization"]).toBe("Bearer t0k3n");
});

test("without a token no authorization header is sent", async () => {
  const seen: Record<string, string>[] = [];
  const client = createClient("http://api", async (_url, init) => {
    seen.push(init?.headers as Record<string, string>);
    return respond({ success: true, status_code: 200, message: "ok", data: null, error: { code: "", retryable: false } })();
  }, async () => null);
  await client.get("/v1/products");
  expect(seen[0]).not.toHaveProperty("authorization");
});

test("a token that cannot be read is no token: the call still goes out", async () => {
  const seen: Record<string, string>[] = [];
  const client = createClient("http://api", async (_url, init) => {
    seen.push(init?.headers as Record<string, string>);
    return respond({ success: true, status_code: 200, message: "ok", data: [], error: { code: "", retryable: false } })();
  }, async () => { throw new Error("keychain not available"); });
  await expect(client.get("/v1/products")).resolves.toEqual([]);
  expect(seen[0]).not.toHaveProperty("authorization");
});
