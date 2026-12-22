"""Records runs of the real worker for the TLA+ model, one event per line:
python3 -m logic.outbox_record <dir>"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from logic.outbox_world import World

# name: jobs, rounds, script (one moment per claim, send and finish)
RUNS = {
    "calm": (2, 2, ()),
    "dies_with_the_job": (1, 1, ("ok", "dies_before")),
    "dies_after_the_send": (2, 1, ("ok", "dies_after")),
    "slow_send": (1, 1, ("ok", "slow")),
    "slow_finish": (2, 2, ("ok", "ok", "slow")),
}


def record() -> dict[str, list[dict]]:
    """The events of every run, the same each time."""
    return {
        name: World(jobs, script).play(rounds).events
        for name, (jobs, rounds, script) in RUNS.items()
    }


def main(folder: Path) -> None:
    for name, events in record().items():
        lines = "".join(json.dumps(event) + "\n" for event in events)
        (folder / f"{name}.ndjson").write_text(lines, encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
