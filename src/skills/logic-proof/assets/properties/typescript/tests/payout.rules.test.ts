/**
 * The rules of `payout` on the real code. One test per rule; its name starts with the rule's ID,
 * and so does a failure. The last test compares `payout` with its proved copy.
 */
import { readFileSync } from "node:fs";
import * as fc from "fast-check";
import { test } from "vitest";
import { payout } from "../src/payout.ts";

// small in a normal test run; the gate asks for many
const CASES = process.env.LOGIC_CASES;
const LIMIT = 300_000;

type Request = { asked: bigint; balance: bigint; limit: bigint; lot: bigint };

// An amount is some whole lots, or one unit beside them, or the same as the one before it:
// limits are met exactly.
const amount = fc.tuple(fc.integer({ min: -1, max: 12 }), fc.constantFrom(0, 0, -1, 1, null));
const request = fc
  .tuple(fc.constantFrom(1, 2, 7, 10, 100, 997, 0, -1), amount, amount, amount)
  .map(([lot, first, second, third]): Request => {
    let last = 0;
    const next = (lots: number, beside: number | null) => {
      if (beside !== null) last = lots * Math.max(lot, 1) + beside;
      return BigInt(last);
    };
    const [asked, balance, limit] = [next(...first), next(...second), next(...third)];
    return { asked, balance, limit, lot: BigInt(lot) };
  });

const pay = (r: Request) => payout(r.asked, r.balance, r.limit, r.lot);

function must(ok: boolean, rule: string, r: Request, expected: string, got: unknown): void {
  if (ok) return;
  const request = `asked ${r.asked}, balance ${r.balance}, limit ${r.limit}, lot ${r.lot}`;
  throw new Error(`${rule}: ${request}, expected ${expected}, got ${got}`);
}

const of = (asked: bigint, balance: bigint, limit: bigint, lot: bigint): Request => {
  return { asked, balance, limit, lot };
};

/** `fixed` holds the cases of the rule in `logic.json`: they run first, every time. */
function rule(name: string, fixed: Request[], check: (r: Request) => void, broken?: string): void {
  const examples = fixed.map((r): [Request] => [r]);
  const runs = { numRuns: Number(CASES ?? 300) + fixed.length, examples };
  test(name, { timeout: LIMIT }, async (context) => {
    // a rule the code is known to break: an ordinary run skips it, the gate runs it
    context.skip(broken !== undefined && !CASES, `known broken: ${broken}`);
    await fc.assert(fc.property(request, check), runs); // without `await` a failure passes
  });
}

rule("PAY-R1 never above asked, balance or limit", [of(500n, 900n, 300n, 100n)], (r) => {
  const got = pay(r).amount;
  const fits = [r.asked, r.balance, r.limit].every((most) => got <= most);
  must(got === 0n || fits, "PAY-R1", r, "no more than each of the three", got);
});

rule("PAY-R2 whole lots", [of(250n, 900n, 900n, 100n)], (r) => {
  const got = pay(r).amount;
  const pays = got > 0n && r.lot > 0n;
  must(pays ? got % r.lot === 0n : got === 0n, "PAY-R2", r, "0 or whole lots", got);
});

rule("PAY-R3 the largest allowed amount", [of(250n, 900n, 900n, 100n)], (r) => {
  if (r.asked <= 0n || r.lot <= 0n) return;
  const got = pay(r).amount;
  const more = got + r.lot;
  const fits = [r.asked, r.balance, r.limit].every((most) => more <= most);
  must(!fits, "PAY-R3", r, `at least ${more}`, got);
});

const PAID_CUT_REFUSED = [300n, 350n, 50n].map((asked) => of(asked, 900n, 900n, 100n));
const paidOrCut = (amount: bigint, r: Request) => (amount === r.asked ? "paid" : "cut");

rule("PAY-R4 the outcome says what happened", PAID_CUT_REFUSED, (r) => {
  const got = pay(r);
  const want = got.amount === 0n ? "refused" : paidOrCut(got.amount, r);
  must(got.outcome === want, "PAY-R4", r, `${want} for ${got.amount}`, got.outcome);
});

rule(
  "PAY-R5 an invalid request is refused",
  [of(0n, 900n, 900n, 100n), of(100n, 900n, 900n, 0n)],
  (r) => {
    if (r.asked > 0n && r.lot > 0n) return;
    const got = pay(r);
    must(
      got.outcome === "refused" && got.amount === 0n,
      "PAY-R5",
      r,
      "refused 0",
      `${got.outcome} ${got.amount}`,
    );
  },
);

type Saved = [Record<keyof Request, number>, { outcome: string; amount: number }];

const ADVICE =
  "A bug: fix the code. Changed on purpose: change the rule and the model, " +
  "then run `@PLUGIN@-logic-gate save`.";

// `@PLUGIN@-logic-gate save` wrote the file: many cases on each line, each with the answer of the
// proved model
test("saved payout answers", () => {
  const lines = readFileSync("saved/payout.jsonl", "utf8").trim().split("\n");
  for (const [saved, expected] of lines.flatMap((line) => JSON.parse(line) as Saved[])) {
    const { asked, balance, limit, lot } = saved;
    const got = payout(BigInt(asked), BigInt(balance), BigInt(limit), BigInt(lot));
    if (got.outcome === expected.outcome && got.amount === BigInt(expected.amount)) continue;
    const answers = `expected ${JSON.stringify(expected)}, got ${got.outcome} ${got.amount}`;
    throw new Error(`${JSON.stringify(saved)}, ${answers}. ${ADVICE}`);
  }
});
