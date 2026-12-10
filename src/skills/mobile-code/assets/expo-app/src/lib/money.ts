// Money is a string from the API and stays one: no float arithmetic on prices. The mock (and a test) does its sums in
// integer cents; the screens only show the string and its currency. To show symbols, format the string with
// Intl.NumberFormat after checking the engine has it, and never parse it back.

const AMOUNT = /^(\d+)\.(\d{2})$/;

export function toCents(amount: string): number {
  const found = AMOUNT.exec(amount);
  if (!found) throw new Error(`not an amount with two decimals: ${amount}`);
  return Number(found[1]) * 100 + Number(found[2]);
}

export function fromCents(cents: number): string {
  const whole = Math.floor(cents / 100);
  return `${whole}.${String(cents % 100).padStart(2, "0")}`;
}

export function showMoney(amount: string, currency: string): string {
  return `${amount} ${currency}`;
}
