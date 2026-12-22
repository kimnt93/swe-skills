/**
 * Answers shared cases with the real code: one JSON object per line in, one per line out. Run it
 * with `node`.
 */
import { createInterface } from "node:readline";
import { payout } from "./payout.ts";

type Case = { asked: number; balance: number; limit: number; lot: number };

let answers = "";
for await (const line of createInterface({ input: process.stdin })) {
  const { asked, balance, limit, lot } = JSON.parse(line) as Case;
  const { outcome, amount } = payout(BigInt(asked), BigInt(balance), BigInt(limit), BigInt(lot));
  answers += `{"outcome":"${outcome}","amount":${amount}}\n`;
}
process.stdout.write(answers);
