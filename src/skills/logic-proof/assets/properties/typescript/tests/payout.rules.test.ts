/** The rules of `payout` on the real code. One test per rule; its name starts with the rule's ID, and so does a failure. */
import * as fc from "fast-check";
import { test } from "vitest";
import { payout } from "../src/payout.ts";

// small in a normal test run; the gate asks for many
const RUNS = { numRuns: Number(process.env.LOGIC_CASES ?? 300) };
const LIMIT = 300_000;

type Request = { asked: bigint; balance: bigint; limit: bigint; lot: bigint };

// An amount is some whole lots, or one unit beside them, or the same as the one before it: limits are met exactly.
const amount = fc.tuple(fc.integer({ min: -1, max: 12 }), fc.constantFrom(0, 0, -1, 1, null));
const request = fc
  .tuple(fc.constantFrom(1, 2, 7, 10, 100, 997, 0, -1), amount, amount, amount)
  .map(([lot, ...amounts]): Request => {
    const values = [0];
    for (const [lots, beside] of amounts) {
      values.push(beside === null ? values[values.length - 1]! : lots * Math.max(lot, 1) + beside);
    }
    const [asked, balance, limit] = values.slice(1).map(BigInt) as [bigint, bigint, bigint];
    return { asked, balance, limit, lot: BigInt(lot) };
  });

const pay = (r: Request) => payout(r.asked, r.balance, r.limit, r.lot);

function must(ok: boolean, rule: string, r: Request, expected: string, got: unknown): void {
  if (ok) return;
  throw new Error(
    `${rule}: asked ${r.asked}, balance ${r.balance}, limit ${r.limit}, lot ${r.lot}, expected ${expected}, got ${got}`,
  );
}

const rule = (name: string, check: (r: Request) => void) =>
  test(name, () => fc.assert(fc.property(request, check), RUNS), LIMIT);

rule("PAY-R1 never above asked, balance or limit", (r) => {
  const got = pay(r).amount;
  const fits = got <= r.asked && got <= r.balance && got <= r.limit;
  must(got === 0n || fits, "PAY-R1", r, "no more than each of the three", got);
});

rule("PAY-R2 whole lots", (r) => {
  const got = pay(r).amount;
  must(got === 0n || (got > 0n && r.lot > 0n && got % r.lot === 0n), "PAY-R2", r, "0 or whole lots", got);
});

rule("PAY-R3 the largest allowed amount", (r) => {
  if (r.asked <= 0n || r.lot <= 0n) return;
  const got = pay(r).amount;
  const more = got + r.lot;
  const fits = more <= r.asked && more <= r.balance && more <= r.limit;
  must(!fits, "PAY-R3", r, `at least ${more}`, got);
});

rule("PAY-R4 the outcome says what happened", (r) => {
  const got = pay(r);
  const want = got.amount === 0n ? "refused" : got.amount === r.asked ? "paid" : "cut";
  must(got.outcome === want, "PAY-R4", r, `${want} for ${got.amount}`, got.outcome);
});

rule("PAY-R5 an invalid request is refused", (r) => {
  if (r.asked > 0n && r.lot > 0n) return;
  const got = pay(r);
  must(got.outcome === "refused" && got.amount === 0n, "PAY-R5", r, "refused 0", `${got.outcome} ${got.amount}`);
});
