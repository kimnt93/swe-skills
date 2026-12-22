"""How much of a requested payout is paid out. Whole numbers of minor units."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Payout:
    outcome: str  # paid, cut or refused
    amount: int


def payout(asked: int, balance: int, limit: int, lot: int) -> Payout:
    if asked <= 0 or lot <= 0:
        return Payout("refused", 0)
    room = min(asked, balance, limit)
    if room < lot:
        return Payout("refused", 0)
    amount = room - room % lot
    return Payout("paid" if amount == asked else "cut", amount)
