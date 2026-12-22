"""Answers shared cases with the real code: one JSON object per line in, one per line out."""

from __future__ import annotations

import json
import sys

from shop.payout import payout

for line in sys.stdin:
    case = json.loads(line)
    answer = payout(case["asked"], case["balance"], case["limit"], case["lot"])
    sys.stdout.write(json.dumps({"outcome": answer.outcome, "amount": answer.amount}) + "\n")
