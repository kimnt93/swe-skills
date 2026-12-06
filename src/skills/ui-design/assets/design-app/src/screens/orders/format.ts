import type { LiveStatus, Money, OrderStatus } from "../../contract/orders";
import type { Tone } from "../../primitives";

// How the order screens write values. Times are shown in UTC so a screenshot never depends on the
// machine; the app shows them in the user's time zone.

const currencies = new Map<string, Intl.NumberFormat>();
const dates = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});
const counts = new Intl.NumberFormat("en-US");
const regions = new Intl.DisplayNames(["en-US"], { type: "region" });

/** The amount's decimal string goes to Intl as it is: no float, so no digit is lost. */
export function formatMoney(money: Money): string {
  let format = currencies.get(money.currency);
  if (!format) {
    format = new Intl.NumberFormat("en-US", { style: "currency", currency: money.currency });
    currencies.set(money.currency, format);
  }
  return format.format(money.amount as Intl.StringNumericLiteral);
}

export function formatDate(iso: string): string {
  return dates.format(new Date(iso));
}

export function formatNumber(value: number): string {
  return counts.format(value);
}

export function formatCount(count: number, one: string, many: string): string {
  return `${formatNumber(count)} ${count === 1 ? one : many}`;
}

export function formatCountry(code: string): string {
  return regions.of(code) ?? code;
}

export const statusLabel: Record<OrderStatus, string> = {
  pending: "Pending",
  paid: "Paid",
  shipped: "Shipped",
  cancelled: "Cancelled",
};

export const statusTone: Record<OrderStatus, Tone> = {
  pending: "warning",
  paid: "info",
  shipped: "success",
  cancelled: "default",
};

export const liveLabel: Record<LiveStatus, string> = {
  connecting: "Connecting…",
  open: "Live",
  reconnecting: "Reconnecting…",
  closed: "Offline",
};

export const liveTone: Record<LiveStatus, Tone> = {
  connecting: "default",
  open: "success",
  reconnecting: "warning",
  closed: "danger",
};
