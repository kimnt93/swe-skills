"""The rules of docs/payouts.md, section 1, on the real `payout`. One test per rule; a failure names the rule."""

from __future__ import annotations

from hypothesis import strategies as st

from logic.every import every
from shop.payout import payout

LOTS = (1, 2, 7, 10, 100, 997, 0, -1)
STEPS = 70  # how many different values one amount takes


def request(number: int) -> tuple[int, int, int, int]:
    """asked, balance, limit, lot, all from one drawn number. An amount is some whole lots, or one unit beside them, or
    the same as the one before it: so the limits are met exactly."""
    number, pick = divmod(number, len(LOTS))
    lot = LOTS[pick]
    values = [0]
    for _ in range(3):
        number, amount = divmod(number, STEPS)
        lots, beside = divmod(amount, 5)
        values.append(values[-1] if beside == 4 else (lots - 1) * max(lot, 1) + (0, 0, -1, 1)[beside])
    return values[1], values[2], values[3], lot


REQUESTS = st.integers(0, len(LOTS) * STEPS**3 - 1).map(request)


def show(*case: int) -> str:
    return "asked {}, balance {}, limit {}, lot {}".format(*case)


@every(REQUESTS, (500, 900, 300, 100))
def test_pay_r1_never_above_asked_balance_or_limit(asked, balance, limit, lot):
    got = payout(asked, balance, limit, lot)
    if got.amount != 0:
        most = min(asked, balance, limit)
        assert got.amount <= most, f"PAY-R1: {show(asked, balance, limit, lot)}, expected at most {most}, got {got.amount}"


@every(REQUESTS, (250, 900, 900, 100))
def test_pay_r2_whole_lots(asked, balance, limit, lot):
    got = payout(asked, balance, limit, lot)
    whole = got.amount == 0 or (got.amount > 0 and lot > 0 and got.amount % lot == 0)
    assert whole, f"PAY-R2: {show(asked, balance, limit, lot)}, expected 0 or whole lots, got {got.amount}"


@every(REQUESTS, (250, 900, 900, 100))
def test_pay_r3_pays_the_largest_allowed_amount(asked, balance, limit, lot):
    if asked <= 0 or lot <= 0:
        return
    got = payout(asked, balance, limit, lot)
    for lots in (1, got.amount // lot + 1, asked // lot, balance // lot, limit // lot):
        candidate = lots * lot
        if candidate <= asked and candidate <= balance and candidate <= limit:
            assert got.amount >= candidate, (
                f"PAY-R3: {show(asked, balance, limit, lot)}, expected at least {candidate}, got {got.amount}"
            )


@every(REQUESTS, (300, 900, 900, 100), (350, 900, 900, 100), (50, 900, 900, 100))
def test_pay_r4_the_outcome_says_what_happened(asked, balance, limit, lot):
    got = payout(asked, balance, limit, lot)
    want = "refused" if got.amount == 0 else "paid" if got.amount == asked else "cut"
    assert got.outcome == want, f"PAY-R4: {show(asked, balance, limit, lot)}, amount {got.amount}, expected {want}, got {got.outcome}"


@every(REQUESTS, (0, 900, 900, 100), (100, 900, 900, 0))
def test_pay_r5_an_invalid_request_is_refused(asked, balance, limit, lot):
    if asked > 0 and lot > 0:
        return
    got = payout(asked, balance, limit, lot)
    assert (got.outcome, got.amount) == ("refused", 0), (
        f"PAY-R5: {show(asked, balance, limit, lot)}, expected refused 0, got {got.outcome} {got.amount}"
    )
