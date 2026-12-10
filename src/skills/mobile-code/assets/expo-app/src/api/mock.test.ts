import { createClient } from "./client";
import { createMockFetch } from "./mock";
import type { Quote } from "./models";

const clientFor = (scenario: "" | "flaky" | "error" = "") => createClient("", createMockFetch(scenario, 0));

test("a quote is the price times the quantity, in cents, as a string", async () => {
  await expect(clientFor().post<Quote>("/v1/quotes", { quantity: 3, coupon: "" })).resolves.toEqual({
    total: "29.97", discount: "0.00", currency: "EUR",
  });
});

test("the coupon SAVE10 takes 10 percent off", async () => {
  await expect(clientFor().post<Quote>("/v1/quotes", { quantity: 3, coupon: "save10" })).resolves.toEqual({
    total: "26.97", discount: "3.00", currency: "EUR",
  });
});

test("a quantity outside 1 to 99 is a 422 the user must fix, not retryable", async () => {
  await expect(clientFor().post("/v1/quotes", { quantity: 0, coupon: "" })).rejects.toMatchObject({
    status: 422, code: "bad_quantity", retryable: false,
  });
});

test("the flaky scenario fails the first products call and then works", async () => {
  const client = clientFor("flaky");
  await expect(client.get("/v1/products")).rejects.toMatchObject({ code: "unavailable", retryable: true });
  await expect(client.get("/v1/products")).resolves.toHaveLength(4);
});
