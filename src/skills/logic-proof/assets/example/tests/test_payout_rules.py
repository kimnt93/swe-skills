"""The rules of docs/payouts.md, section 1, on the real `payout`. One test per
rule; a failure names the rule. The last test compares it with the proved
copy."""

from __future__ import annotations

from hypothesis import strategies as st

from logic import saved
from logic.every import every
from logic.payout_adapter import answer
from shop.payout import payout

LOTS = (1, 2, 7, 10, 100, 997, 0, -1)
STEPS = 70  # how many different values one amount takes
BESIDE = (0, 0, -1, 1)
SAME = len(BESIDE)


def request(number: int) -> tuple[int, int, int, int]:
    """asked, balance, limit, lot, all from one drawn number. An amount is some
    whole lots, or one unit beside them, or the same as the one before it: so
    the limits are met exactly."""
    number, pick = divmod(number, len(LOTS))
    lot = LOTS[pick]
    values = [0]
    for _ in range(3):
        number, amount = divmod(number, STEPS)
        lots, beside = divmod(amount, len(BESIDE) + 1)
        if beside == SAME:
            values.append(values[-1])
        else:
            values.append((lots - 1) * max(lot, 1) + BESIDE[beside])
    return values[1], values[2], values[3], lot


REQUESTS = st.integers(0, len(LOTS) * STEPS**3 - 1).map(request)


def show(*case: int) -> str:
    return "asked {}, balance {}, limit {}, lot {}".format(*case)


def text(
    rule: str, case: tuple[int, ...], expected: object, got: object
) -> str:
    return f"{rule}: {show(*case)}, expected {expected}, got {got}"


@every(REQUESTS, (500, 900, 300, 100))
def test_pay_r1_never_above_asked_balance_or_limit(asked, balance, limit, lot):
    case = (asked, balance, limit, lot)
    got = payout(*case).amount
    most = min(asked, balance, limit)
    fits = got == 0 or got <= most
    assert fits, text("PAY-R1", case, f"at most {most}", got)


@every(REQUESTS, (250, 900, 900, 100))
def test_pay_r2_whole_lots(asked, balance, limit, lot):
    case = (asked, balance, limit, lot)
    got = payout(*case).amount
    whole = got % lot == 0 if got > 0 and lot > 0 else got == 0
    assert whole, text("PAY-R2", case, "0 or whole lots", got)


@every(REQUESTS, (250, 900, 900, 100))
def test_pay_r3_pays_the_largest_allowed_amount(asked, balance, limit, lot):
    if asked <= 0 or lot <= 0:
        return
    case = (asked, balance, limit, lot)
    got = payout(*case).amount
    more = got + lot
    fits = more <= min(asked, balance, limit)
    assert not fits, text("PAY-R3", case, f"at least {more}", got)


@every(
    REQUESTS,
    (300, 900, 900, 100),
    (350, 900, 900, 100),
    (50, 900, 900, 100),
)
def test_pay_r4_the_outcome_says_what_happened(asked, balance, limit, lot):
    case = (asked, balance, limit, lot)
    got = payout(*case)
    want = "paid" if got.amount == asked else "cut"
    if got.amount == 0:
        want = "refused"
    expected = f"{want} for {got.amount}"
    assert got.outcome == want, text("PAY-R4", case, expected, got.outcome)


@every(REQUESTS, (0, 900, 900, 100), (100, 900, 900, 0))
def test_pay_r5_an_invalid_request_is_refused(asked, balance, limit, lot):
    if asked > 0 and lot > 0:
        return
    case = (asked, balance, limit, lot)
    got = payout(*case)
    refused = (got.outcome, got.amount) == ("refused", 0)
    assert refused, text("PAY-R5", case, "refused 0", got)


def test_saved_payout_answers():
    for case, expected in saved.answers("payout"):
        got = answer(case)
        assert got == expected, (
            f"{case}, expected {expected}, got {got}. {saved.ADVICE}"
        )
