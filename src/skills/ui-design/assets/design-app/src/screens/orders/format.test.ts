import { formatCount, formatCountry, formatDate, formatMoney } from "./format";

describe("format", () => {
  it("writes money from its decimal string without losing a digit", () => {
    expect(formatMoney({ amount: "9999999990.00", currency: "USD" })).toBe("$9,999,999,990.00");
    expect(formatMoney({ amount: "90071992547409.93", currency: "USD" })).toBe(
      "$90,071,992,547,409.93",
    );
    expect(formatMoney({ amount: "0.00", currency: "USD" })).toBe("$0.00");
    expect(formatMoney({ amount: "12.5", currency: "EUR" })).toBe("€12.50");
  });

  it("writes times in UTC", () => {
    expect(formatDate("2026-03-02T23:30:00Z")).toBe("Mar 2, 2026, 11:30 PM");
  });

  it("writes counts with the right noun", () => {
    expect(formatCount(1, "order", "orders")).toBe("1 order");
    expect(formatCount(2_000, "order", "orders")).toBe("2,000 orders");
    expect(formatCount(0, "item", "items")).toBe("0 items");
  });

  it("writes a country by name", () => {
    expect(formatCountry("US")).toBe("United States");
  });
});
