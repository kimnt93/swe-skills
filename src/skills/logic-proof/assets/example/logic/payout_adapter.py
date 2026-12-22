"""Answers cases with the real code: one JSON object per line in and out."""

from __future__ import annotations

import json
import sys

from shop.payout import payout


def answer(case: dict[str, int]) -> dict[str, str | int]:
    got = payout(case["asked"], case["balance"], case["limit"], case["lot"])
    return {"outcome": got.outcome, "amount": got.amount}


if __name__ == "__main__":
    for line in sys.stdin:
        sys.stdout.write(json.dumps(answer(json.loads(line))) + "\n")
