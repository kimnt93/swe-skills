#!/usr/bin/env python3
"""Do the two TLA+ checkers of the logic-proof gate give the same answers? For whoever changes a pinned version.

    tla_checkers.py                                  both parts, 60 planted mistakes, a fresh seed
    tla_checkers.py --checker <program> --count 300  the same with another everystate than the pinned one
    tla_checkers.py --only mistakes --seed 7         one part (mistakes or rare); the mistakes of an earlier run again

mistakes: one random mistake at a time in the TLA+ models that the skill ships. Both checkers judge the small world, or a recorded
or damaged run, with the gate's own commands. They must agree on what breaks, on the number of states, on the actions that are
never taken and on the event a run is refused at: DIFFERENT and exit 1, if not. LOOSER is a mistake that makes the model malformed,
which TLC refuses and everystate answers. It is counted and printed, and fails nothing: `run --full` then says "not proved".
The other way round is DIFFERENT.

rare: tests/fixtures/tla-rare holds models in forms that everystate 0.4.13 is known to get wrong. TLC must find the mistake in
each, else exit 1; whether everystate finds it is only printed.

It needs Java and `logic_gate.py setup`; LOGIC_TOOLS=<dir> names the cache, as for the gate. About 2 CPU seconds a mistake, 2 at
a time (--jobs)."""

from __future__ import annotations

import argparse
import json
import random
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "src/skills/logic-proof"
sys.path.insert(0, str(SKILL / "scripts"))
import logic_gate as gate  # noqa: E402

EXAMPLES = {"example": "outbox", "properties/go": "inbox"}  # folder with a logic.json: the model to take from it
REFUSED = "it cannot be checked"
SWAPS = [  # a pattern and what may stand there instead
    (r"\\/", ("/\\",)), (r"/\\(?= )", ("\\/",)), (r"\\E", ("\\A",)), (r"\\A", ("\\E",)), (r"~(?=[a-zA-Z])", ("",)),
    (r" # ", (" = ",)), (r"(?<=\]) = ", (" # ",)), (r" < ", (" <= ", " > ")), (r" > ", (" >= ", " < ")), (r"=> ", ("/\\ ",)),
    (r"\+ 1", ("+ 0", "+ 2", "- 1")), (r"\bTRUE\b", ("FALSE",)), (r"\bFALSE\b", ("TRUE",)), (r"\\notin", ("\\in",)),
    (r"\bWF_vars", ("SF_vars",)), (r"\|-> 0\b", ("|-> 1",)), (r"\bTHEN (\S+) ELSE (\S+)", (r"THEN \2 ELSE \1",)),
    (r'"(?:idle|claimed|sent|read|saved|committed)"', ('"idle"', '"claimed"', '"sent"', '"read"', '"saved"')),
    (r"\[(\w)\]", ("[1]",)), (r"(?m)^  /\\ (?!UNCHANGED).*\n", ("",)),
]


def answer(command: list[str], folder: Path, run: Path | None, limit: int) -> gate.Done:
    env = {**gate.os.environ, **({"RUN": str(run)} if run else {})}
    try:
        done = subprocess.run(command, cwd=folder, env=env, text=True, errors="replace", stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=limit)
    except subprocess.TimeoutExpired:
        return gate.Done(None, "", limit)
    return gate.Done(done.returncode, done.stdout)


def meaning(done: gate.Done, events: int | None) -> str:
    """What the gate would read out of it, without the words that may differ; '' when there is no answer in time."""
    if events is not None:
        found = gate.judge_run(done, events)
        return "" if found.state == gate.UNFINISHED else REFUSED if found.state == gate.FAILED else \
            f"the run {found.state} {found.text}".strip()
    found = gate.world_state(done, "")
    if found.state == gate.UNFINISHED:
        return ""
    if found.state == gate.HOLDS:
        states = re.findall(r"([\d,]+) distinct states found", done.out)[-1].replace(",", "")
        return f"holds, {states} states, never taken: {', '.join(sorted(gate.never_taken(done.out))) or 'none'}"
    if found.state == gate.BROKEN:
        what = re.search(r"^Error: (Invariant \w+|Action property \w+|Temporal propert)", done.out, re.M)
        return f"broken: {what[1] if what else done.out[-300:]}"
    return REFUSED


def models() -> list[dict]:
    """Our own models, each with its text from Init on, where the mistakes go, and its recorded and damaged runs."""
    found = []
    for place, name in EXAMPLES.items():
        home = SKILL / "assets" / place
        model = next(m for m in json.loads((home / "logic.json").read_text(encoding="utf-8"))["tla"] if m["name"] == name)
        runs = {p.stem: gate.saved_run(p) for p in sorted((home / model["runs"]["saved"]["dir"]).glob("*.json"))}
        runs |= {f"{h['run']}, {h['do']}": gate.damaged(runs[h["run"]], h) for h in model["runs"]["damage"]}
        file = home / model["dir"] / f"{model['module'].removesuffix('Rules')}.tla"
        found.append({**model, "folder": home / model["dir"], "file": file.name, "stories": runs,
                      "text": file.read_text(encoding="utf-8")})
    return found


def mistakes(model: dict) -> list[tuple[int, int, str]]:
    """Every place a mistake can go, and what stands there then."""
    text, start = model["text"], model["text"].index("\nInit ==")
    spots = []
    for pattern, others in SWAPS:
        for at in re.finditer(pattern, text[start:]):
            for other in others:
                new = at.expand(other) if "\\2" in other else other
                if new != at[0]:
                    spots.append((start + at.start(), start + at.end(), new))
    return spots


def play(job: tuple[int, dict, tuple[int, int, str], str], tmp: Path) -> tuple[str, str, str]:
    """(kind of answer or '', a difference or '', the mistake) of one planted mistake."""
    number, model, (begin, end, new), story = job
    text, folder = model["text"], tmp / f"{number}"
    shutil.copytree(model["folder"], folder)
    (folder / model["file"]).write_text(text[:begin] + new + text[end:], encoding="utf-8")
    events, run, module, config = None, None, model["module"], model["small"]
    more = ("-coverage", "1")
    if story:
        events, run, module, config, more = len(model["stories"][story]), folder / "run", model["runs"]["module"], \
            model["runs"]["config"], ()
        run.write_text("".join(json.dumps(e) + "\n" for e in model["stories"][story]), encoding="utf-8")
    fast = meaning(answer(gate.fast_command(config, module, more=more), folder, run, 5), events)
    final = meaning(answer(gate.final_command(config, module, folder / "states", folder, more=more), folder, run,
                           60 if fast else 10), events)
    shutil.rmtree(folder)
    line = text.count("\n", 0, begin) + 1
    where = f"{model['file']}:{line}, {f'the run {story}' if story else config}: {text[begin:end].strip()!r} -> {new!r}"
    if not fast or not final:
        return "", "", where
    return fast.partition(",")[0].partition(" at event")[0], "" if fast == final else f"everystate: {fast} | TLC: {final}", where


def compare(count: int, seed: int, jobs: int, tmp: Path) -> bool:
    pick, every = random.Random(seed), [(m, spot) for m in models() for spot in mistakes(m)]
    work = [(n, m, spot, pick.choice(sorted(m["stories"])) if n % 3 == 2 else "")
            for n, (m, spot) in enumerate(pick.sample(every, min(count, len(every))))]
    with ThreadPoolExecutor(jobs) as pool:
        found = list(pool.map(lambda job: play(job, tmp), work))
    wrong = [(difference, where) for _, difference, where in found if difference]
    looser = [x for x in wrong if x[0].endswith(f"TLC: {REFUSED}")]
    wrong = [x for x in wrong if x not in looser]
    kinds = Counter(kind for kind, _, _ in found if kind)
    for word, some in (("LOOSER", looser), ("DIFFERENT", wrong)):
        for difference, where in some:
            print(f"{word} {where}\n  {difference}")
    judged = sum(kinds.values())
    print(f"{judged - len(wrong) - len(looser)} of {judged} planted mistakes get the same answer, {len(looser)} more are refused by TLC "
          f"alone, {len(wrong)} differ (seed {seed}; "
          f"{', '.join(f'{kind} {n}' for kind, n in kinds.most_common())}); {len(found) - judged} did not end in time")
    # a sample that breaks nothing, or everything, compares nothing
    return not wrong and judged > len(found) / 2 and len([k for k in kinds if k != REFUSED]) > 1


def rare(tmp: Path) -> bool:
    folder, fine = tmp / "rare", True
    shutil.copytree(ROOT / "tests/fixtures/tla-rare", folder)
    for config in sorted(folder.glob("*.cfg")):
        fast, final = (meaning(answer(command, folder, None, 60), None) for command in (
            gate.fast_command(config.name, config.stem),
            gate.final_command(config.name, config.stem, folder / "states", folder)))
        finds = "finds it too" if fast == final else f"does not: {fast or 'no answer'}"
        print(f"{config.stem}: TLC says {final or 'nothing'}; everystate {finds}")
        fine = fine and final.startswith("broken")
    return fine


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--checker", type=Path, help="an everystate program to compare instead of the pinned one")
    parser.add_argument("--only", choices=("mistakes", "rare"))
    parser.add_argument("--count", type=int, default=60)
    parser.add_argument("--seed", type=int, default=secrets.randbelow(10**6))
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.checker:
        program = args.checker.resolve()
        gate.everystate = lambda: program
    problem = gate.everystate_problem() or gate.tlc_problem()
    if problem:
        print(problem, file=sys.stderr)
        return 2
    print(gate.tool([str(gate.everystate()), "--version"], dict(gate.os.environ)).strip(), "against", gate.FINAL, flush=True)
    with tempfile.TemporaryDirectory(dir=gate.cache()) as tmp:
        parts = [args.only != "mistakes" and rare(Path(tmp)), args.only != "rare" and compare(args.count, args.seed, args.jobs, Path(tmp))]
    return 0 if all(x for x, asked in zip(parts, (args.only != "mistakes", args.only != "rare")) if asked) else 1


if __name__ == "__main__":
    sys.exit(main())
