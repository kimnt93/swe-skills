import { fromCents, showMoney, toCents } from "./money";

test("amounts round-trip through integer cents", () => {
  expect(toCents("9.99")).toBe(999);
  expect(fromCents(toCents("29.97"))).toBe("29.97");
  expect(fromCents(5)).toBe("0.05");
});

test("a string that is not an amount is refused, never guessed", () => {
  expect(() => toCents("9,99")).toThrow("not an amount");
  expect(() => toCents("9.9")).toThrow("not an amount");
});

test("the screen shows the amount as the API sent it", () => {
  expect(showMoney("29.97", "EUR")).toBe("29.97 EUR");
});
