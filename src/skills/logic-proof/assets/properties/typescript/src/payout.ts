/**
 * How much of a requested payout is paid out. Whole numbers of minor units, as bigint: a number
 * rounds above 2^53.
 */
export type Payout = { outcome: "paid" | "cut" | "refused"; amount: bigint };

const REFUSED: Payout = { outcome: "refused", amount: 0n };

export function payout(asked: bigint, balance: bigint, limit: bigint, lot: bigint): Payout {
  if (asked <= 0n || lot <= 0n) return REFUSED;
  const room = [balance, limit].reduce((least, x) => (x < least ? x : least), asked);
  if (room < lot) return REFUSED;
  const amount = room - (room % lot);
  return { outcome: amount === asked ? "paid" : "cut", amount };
}
