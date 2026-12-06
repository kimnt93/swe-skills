import { Faker, base, en } from "@faker-js/faker";
import design from "../../design.json";
import type { Money, Order, OrderDetail, OrderEvent, OrderLine } from "../contract/orders";

// Mock orders. Every set comes from a Faker with a fixed seed and a fixed reference date (the
// "now" of design.json), so a seed gives the same orders on every machine and every run; the
// package version is pinned and mocks.test.ts pins the first values. Customer e-mail addresses
// end in example.com; there are no remote images.

export const NOW = new Date(design.now);
const CURRENCY = "USD";
const STATUS_WEIGHTS = [
  { value: "pending", weight: 3 },
  { value: "paid", weight: 4 },
  { value: "shipped", weight: 4 },
  { value: "cancelled", weight: 1 },
] as const;

export function createFaker(seed: number): Faker {
  const faker = new Faker({ locale: [en, base] });
  faker.seed(seed);
  faker.setDefaultRefDate(NOW);
  return faker;
}

/** An ISO 8601 time in UTC to the second, as the API sends it. */
export function isoTime(date: Date): string {
  return date.toISOString().replace(/\.\d{3}Z$/, "Z");
}

function cents(amount: string): number {
  const [whole = "0", fraction = ""] = amount.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

function money(minor: number): Money {
  const fraction = String(minor % 100).padStart(2, "0");
  return { amount: `${Math.floor(minor / 100)}.${fraction}`, currency: CURRENCY };
}

function line(name: string, sku: string, quantity: number, unitCents: number): OrderLine {
  return {
    sku,
    name,
    quantity,
    unit_price: money(unitCents),
    total: money(unitCents * quantity),
  };
}

function makeLine(faker: Faker): OrderLine {
  return line(
    faker.commerce.productName(),
    faker.string.alphanumeric({ length: 8, casing: "upper" }),
    faker.number.int({ min: 1, max: 3 }),
    cents(faker.commerce.price({ min: 4, max: 240 })),
  );
}

/** The order's total and item count, from its lines, as the API computes them. */
function withLines(order: OrderDetail, lines: OrderLine[]): OrderDetail {
  const total = lines.reduce((sum, item) => sum + cents(item.total.amount), 0);
  const items = lines.reduce((sum, item) => sum + item.quantity, 0);
  return { ...order, lines, total: money(total), item_count: items };
}

function makeDetail(faker: Faker, number: number, created: Date): OrderDetail {
  const firstName = faker.person.firstName();
  const lastName = faker.person.lastName();
  const name = `${firstName} ${lastName}`;
  const status = faker.helpers.weightedArrayElement(STATUS_WEIGHTS);
  const changed = status !== "pending" && created < NOW;
  const updated = changed ? faker.date.between({ from: created, to: NOW }) : created;
  const lines = Array.from({ length: faker.number.int({ min: 1, max: 4 }) }, () => makeLine(faker));
  const order: OrderDetail = {
    id: `ord_${faker.string.alphanumeric({ length: 12, casing: "lower" })}`,
    number: String(number),
    customer: {
      id: `cus_${faker.string.alphanumeric({ length: 12, casing: "lower" })}`,
      name,
      email: faker.internet.email({ firstName, lastName, provider: "example.com" }).toLowerCase(),
    },
    status,
    total: money(0),
    item_count: 0,
    created_at: isoTime(created),
    updated_at: isoTime(updated),
    lines: [],
    note: faker.datatype.boolean(0.3) ? faker.lorem.sentence() : null,
    shipping_address: {
      name,
      lines: [faker.location.streetAddress()],
      city: faker.location.city(),
      postal_code: faker.location.zipCode(),
      country: "US",
    },
  };
  return withLines(order, lines);
}

/** The summary the list shows, without the detail's fields. */
export function toOrder(detail: OrderDetail): Order {
  return {
    id: detail.id,
    number: detail.number,
    customer: detail.customer,
    status: detail.status,
    total: detail.total,
    item_count: detail.item_count,
    created_at: detail.created_at,
    updated_at: detail.updated_at,
  };
}

/** `count` orders placed in the two weeks before now, newest first, numbered in the order placed. */
export function makeOrders(count: number, seed: number): OrderDetail[] {
  const faker = createFaker(seed);
  const times = Array.from({ length: count }, () => faker.date.recent({ days: 14 }));
  times.sort((a, b) => a.getTime() - b.getTime());
  return times.map((created, index) => makeDetail(faker, 10_001 + index, created)).reverse();
}

/** The orders of a normal day: 24 in every status (seed 3 has them all, and a noted order). */
export function readyOrders(): OrderDetail[] {
  return makeOrders(24, 3);
}

/**
 * Orders that break layouts, newest first: a long name and e-mail, right-to-left, CJK and unbroken
 * names, a zero and a huge total, and an order with 40 lines, a long note and a long address.
 */
export function edgeCaseOrders(): OrderDetail[] {
  const faker = createFaker(99);
  const order = (index: number, name: string, email?: string): OrderDetail => {
    const detail = makeDetail(faker, 12_001 + index, new Date(NOW.getTime() - (index + 1) * 60_000));
    return {
      ...detail,
      customer: { ...detail.customer, name, email: email ?? detail.customer.email },
      shipping_address: { ...detail.shipping_address, name },
    };
  };
  const many = Array.from({ length: 40 }, () => makeLine(faker));
  const long = order(6, "Ana Lucía Domínguez");
  return [
    order(
      0,
      "Maximiliana Alexandra Fitzgerald-Montgomery de la Cruz y Villanueva-Saint-Clair",
      "maximiliana.alexandra.fitzgerald-montgomery.de-la-cruz@example.com",
    ),
    order(1, "ليلى عبد الرحمن الحسيني"),
    order(2, "נועה בן־דוד"),
    order(3, "佐藤 美咲"),
    order(4, "Aleksandrapetrovnakuznetsovaivanovnasmirnovavolkova"),
    withLines({ ...order(5, "Zoë Ångström-Núñez"), status: "paid" }, [
      line("Free sample", "SAMPLE01", 1, 0),
    ]),
    withLines(
      {
        ...long,
        note: faker.lorem.paragraphs(3),
        shipping_address: {
          ...long.shipping_address,
          lines: ["Building 7, Floor 23, Suite 2301", "1234 Extraordinarily Long Industrial Parkway"],
          city: "Llanfairpwllgwyngyllgogerychwyrndrobwllllantysiliogogogoch",
        },
      },
      many,
    ),
    withLines({ ...order(7, "Industrial Supply Co."), status: "shipped" }, [
      line("Pallet of steel beams", "BEAM0001", 1_000, 999_999_999),
    ]),
  ];
}

/** 2,000 orders whose first page holds every edge case. */
export function largeOrders(): OrderDetail[] {
  const edges = edgeCaseOrders();
  return [...edges, ...makeOrders(2_000 - edges.length, 2)];
}

/**
 * The source of the live stream over `store` (newest first). Each call makes the next change,
 * writes it to the store as the server would and returns its message: a new pending order, then
 * the newest pending order paid, in turn.
 */
export function orderChanges(store: OrderDetail[], seed: number, clock: () => Date) {
  const faker = createFaker(seed);
  const pending = store.filter((order) => order.status === "pending").map((order) => order.id);
  let number = Math.max(10_000, ...store.map((order) => Number(order.number)));
  let seq = 0;
  return (): OrderEvent => {
    seq += 1;
    const at = clock();
    const id = seq % 2 === 0 ? pending.shift() : undefined;
    const index = store.findIndex((order) => order.id === id);
    const current = store[index];
    if (current) {
      const paid: OrderDetail = { ...current, status: "paid", updated_at: isoTime(at) };
      store[index] = paid;
      return { type: "order.updated", seq, order: toOrder(paid) };
    }
    number += 1;
    const created: OrderDetail = {
      ...makeDetail(faker, number, at),
      status: "pending",
      updated_at: isoTime(at),
    };
    store.unshift(created);
    return { type: "order.created", seq, order: toOrder(created) };
  };
}
