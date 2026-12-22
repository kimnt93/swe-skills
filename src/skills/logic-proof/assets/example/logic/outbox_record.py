"""Records runs of the real worker for the TLA+ model, one event per line: python3 -m logic.outbox_record <dir>"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from logic.outbox_world import World

RUNS = {  # name: jobs, rounds, script (one moment per claim, send and finish)
    "calm": (2, 2, ()),
    "dies_with_the_job": (1, 1, ("ok", "dies_before")),
    "dies_after_the_send": (2, 1, ("ok", "dies_after")),
    "slow_send": (1, 1, ("ok", "slow")),
    "slow_finish": (2, 2, ("ok", "ok", "slow")),
}


def main(folder: Path) -> None:
    for name, (jobs, rounds, script) in RUNS.items():
        events = World(jobs, script).play(rounds).events
        (folder / f"{name}.ndjson").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
