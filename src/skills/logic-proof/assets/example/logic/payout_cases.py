"""Shared cases for `payout`, one JSON object per line:
python3 -m logic.payout_cases <count> <seed>

Plain random numbers almost never meet a limit exactly, and that is where the
mistakes are. So most values are taken from another value of the same case:
equal to it, one unit beside it, or the nearest whole lot, one unit beside
that.
"""

from __future__ import annotations

import json
import random
import sys

CLOSE = 0.6  # how often an amount is taken from another one


def near(rng: random.Random, value: int, lot: int) -> int:
    whole = value - value % lot if lot > 0 else value
    start = rng.choice((value, whole, whole + max(lot, 1)))
    return start + rng.choice((-1, 0, 0, 1))


def case(rng: random.Random) -> dict[str, int]:
    size = rng.choice((3, 30, 1_000, 1_000_000, 10**12))
    lot = rng.choice(
        (1, 2, 7, 10, 100, 1_000, rng.randint(1, size), rng.randint(-1, 1))
    )
    first = rng.randint(-1, size)
    second, third = rng.randint(-1, size), rng.randint(-1, 2 * size)
    if rng.random() < CLOSE:
        second = near(rng, first, lot)
    if rng.random() < CLOSE:
        third = near(rng, rng.choice((first, second)), lot)
    values = [first, second, third]
    rng.shuffle(values)
    return {
        "asked": values[0],
        "balance": values[1],
        "limit": values[2],
        "lot": lot,
    }


def main(count: int, seed: int) -> None:
    rng = random.Random(seed)
    write = sys.stdout.write
    for _ in range(count):
        write(json.dumps(case(rng)) + "\n")


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
