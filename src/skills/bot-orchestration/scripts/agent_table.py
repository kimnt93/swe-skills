#!/usr/bin/env python3
"""The team's one agent table: which harness, model and reasoning effort a row runs on.

    agent_table.py path                              (where the team's copy is looked for)
    agent_table.py check [--table FILE]              (the standard rows are there, every row is filled)
    agent_table.py row "<row>" [--table FILE]        (any row the table has, in upper or lower case)
    agent_table.py init [FILE]                       (copy the empty template; never overwrites)
    agent_table.py --self-test

The table is the only place that sets harness, model and reasoning effort. There is **no default**: a table, a row
or a cell that is missing or unfilled stops with 'STOP ... ask the owner'. A fault in one row stops only that row and
'check'. The standard rows are simple, medium, hard and planner/architect. A team may add 'coding', which delegate.py
then asks for whenever an agent changes files, and any rows of its own; text around the table, and a row inside
'<!-- ... -->', is not read.

The team's copy is, first match: --table, $AGENT_TABLE, the 'agent_table' key of the user's config.json ($SWE_CONFIG,
else ~/.config/@PLUGIN@/config.json), then ~/.config/@PLUGIN@/agent-table.md. A named file that does not exist stops
the search. Nothing is read from the working directory, so a repository cannot choose the agents that work on it.
Exit 0 = ok, 1 = stop and ask, 2 = usage. Standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROWS = ("simple", "medium", "hard", "planner/architect")
RATINGS = ROWS[:3]  # how hard the work is
CODING = "coding"  # optional: where the table has it, every agent that changes files runs on it, whatever the rating
HEADER = ["role or difficulty", "harness", "model", "reasoning effort"]
TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "agent-table.template.md"
SEPARATOR_RE = re.compile(r"(?=.*\|)[\s|:-]+")
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
# a value goes to a command line: it starts with a letter, digit or '@' (a harness's model role), never with '-'
VALUE_RE = {"harness": re.compile(r"[a-z0-9][a-z0-9._-]*"),
            "model": re.compile(r"[A-Za-z0-9@][A-Za-z0-9@._:/\[\]-]*"),
            "effort": re.compile(r"[a-z]+")}


class Stop(Exception):
    """The table cannot answer: the run stops and the owner is asked."""

    advice = " Ask the owner; never use a default or another row."

    def told(self) -> str:
        return f"{self}.{self.advice}"


class Fix(Stop):
    """The run stops, and whoever asked can correct it: the message says how."""

    advice = ""


def plugin_name() -> str:
    built = "@PLUGIN@"  # the build writes the plugin's name here; in the source tree the placeholder is still there
    return os.environ.get("PLUGIN_NAME", "swe") if built.startswith("@") else built


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / plugin_name()


def configured_table() -> str:
    """The 'agent_table' key of the user's own config.json, or ''. A config that cannot be read stops."""
    named = os.environ.get("SWE_CONFIG", "").strip()
    path = Path(named).expanduser() if named else config_dir() / "config.json"
    if not path.is_file():
        return ""
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get("agent_table", "")
    except (ValueError, AttributeError, OSError) as error:
        raise Stop(f"{path} cannot be read ({error}), so the agent table it may name is unknown")
    if not isinstance(value, str):
        raise Stop(f"{path}: 'agent_table' is not a path")
    return value.strip()


def table_path(explicit: str | None = None) -> Path:
    for source in (explicit, os.environ.get("AGENT_TABLE", "").strip()):
        if source:
            return Path(source).expanduser()
    configured = configured_table()
    return Path(configured).expanduser() if configured else config_dir() / "agent-table.md"


def cells(line: str) -> list[str]:
    return [x.strip().strip("`").strip() for x in line.strip().strip("|").split("|")]


def key_of(name: str) -> str:
    """A row's name as it is looked up: upper and lower case, extra spaces and Markdown emphasis make no other row."""
    return " ".join(name.strip("*_` ").split()).casefold()


def parse(text: str) -> dict[str, list[list[str]]]:
    """key_of(name) -> every line of the table with that name, as cells. Exactly one table with the four columns.
    A bad line is kept for pick() to judge, so it stops only its own row. A blank line, text or a missing outer '|'
    does not end the table: a row that is dropped without a word is a rule that nobody follows. A row inside
    '<!-- ... -->' is switched off and does not count."""
    text = COMMENT_RE.sub("", text)
    if re.search(r"<!--.*^\s*\|", text, re.DOTALL | re.MULTILINE):
        raise Stop("a comment '<!--' has no '-->', so it is not clear which rows below it count")
    tables: list[list[list[str]]] = []
    inside, fenced = False, False
    lines = [x.strip() for x in text.splitlines()]
    for before, line, after in zip(["", *lines], lines, [*lines[1:], ""]):
        if line.startswith("```"):
            fenced = not fenced
        elif fenced or not (line.startswith("|") or line.endswith("|")):
            continue
        elif [x.lower() for x in cells(line)] == HEADER:
            tables.append([])
            inside = True
        elif SEPARATOR_RE.fullmatch(line):
            continue
        elif SEPARATOR_RE.fullmatch(after) and "|" not in before:
            inside = False  # the head of another table
        elif inside:
            tables[-1].append(cells(line))
    if len(tables) != 1:
        raise Stop(f"it needs exactly one table with the columns {' | '.join(HEADER)} (found {len(tables)})")
    rows: dict[str, list[list[str]]] = {}
    for found in tables[0]:
        rows.setdefault(key_of(found[0]), []).append(found)
    return rows


def name_in(rows: dict[str, list[list[str]]], key: str) -> str:
    """The row's name for a brief: the team's own rows as the table writes them, the known rows in lower case."""
    return key if key in (*ROWS, CODING) else " ".join(rows[key][0][0].strip("*_` ").split())


def pick(rows: dict[str, list[list[str]]], row: str) -> dict[str, str]:
    """{'row', 'harness', 'model', 'effort'} of one filled row; effort is '' only when the row says 'none'."""
    key = key_of(row)
    if not key:
        raise Stop("a row has no name")
    if key not in rows:
        raise Stop(f"'{row}' is not a row of the table: its rows are {', '.join(name_in(rows, x) for x in rows if x) or 'none'}")
    name, lines = name_in(rows, key), rows[key]
    if len(lines) > 1:
        raise Stop(f"the row '{name}' is there {'twice' if len(lines) == 2 else f'{len(lines)} times'}")
    if len(lines[0]) != 4:
        raise Stop(f"the row '{name}' has {len(lines[0])} cells, not 4")
    found = dict(zip(("harness", "model", "effort"), lines[0][1:]))
    for column, value in found.items():
        if not value or "<" in value:
            raise Stop(f"the row '{name}' has no {column}")
        if not VALUE_RE[column].fullmatch(value) or (column != "effort" and value.lower() == "none"):
            raise Stop(f"the row '{name}' has an unusable {column}: {value!r}")
    return {"row": name, **found, "effort": "" if found["effort"] == "none" else found["effort"]}


def check(rows: dict[str, list[list[str]]]) -> str:
    """What a good table has, in words. The standard rows must be there; every row that is there must be filled."""
    problems, others = [], [x for x in rows if x not in ROWS]
    for key in (*ROWS, *others):
        try:
            if key in ROWS and key not in rows:
                raise Stop(f"the row '{key}' is missing")
            pick(rows, key)
        except Stop as stop:
            problems.append(str(stop))
    if problems:
        raise Stop("; ".join(problems))
    own = ", ".join(name_in(rows, x) for x in others)
    return f"all {len(ROWS)} standard rows are filled; " + (f"the team's own rows, filled too: {own}" if own else "no other rows")


def load(explicit: str | None = None) -> tuple[Path, dict[str, list[list[str]]]]:
    path = table_path(explicit)
    if not path.is_file():
        raise Stop(f"there is no agent table at {path}: the team copies the template there and fills it "
                   "(agent_table.py init)")
    try:
        return path, parse(path.read_text(encoding="utf-8"))
    except Stop as stop:
        raise Stop(f"{path}: {stop}")


def row_of(row: str, explicit: str | None = None) -> dict[str, str]:
    path, rows = load(explicit)
    try:
        return pick(rows, row)
    except Stop as stop:
        raise Stop(f"{path}: {stop}")


def init(target: Path) -> None:
    if target.exists():
        raise Fix(f"{target} exists; edit it, nothing was overwritten")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")


# shaped like a team's own: rows it added, one of them not finished, and sentences that name other values
REAL_TABLE = """# Models

| Role or difficulty | Harness | Model | Reasoning effort |
|---|---|---|---|
| simple | harness-a | model-a | low |
| Medium | harness-a | model-a | high |
| hard | harness-a | model-a | high |
| planner/architect | harness-b | model-c | max |
| coding | harness-a | model-b | high |
| Night research (loop) | harness-a | model-d | high |
| Data desk | harness-a |  | high |

- **Development:** an agent that builds code runs `harness-b`, `model-z`, effort `max`, at any difficulty.
- The row medium | is `model-y` | from the next agent on.
"""


def self_test() -> int:
    def stops(call, needle: str) -> None:
        try:
            call()
        except Stop as stop:
            assert needle in str(stop), (needle, str(stop))
        else:
            raise AssertionError(f"no stop for {needle!r}")

    def advised(argv: list[str]) -> tuple[int, bool]:
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            return main(argv), "Ask the owner" in said.getvalue()

    empty = TEMPLATE.read_text(encoding="utf-8")
    assert tuple(parse(empty)) == ROWS, "the template has exactly the four rows"
    stops(lambda: check(parse(empty)), "'simple' has no harness")
    for row in ROWS:
        stops(lambda: pick(parse(empty), row), "has no harness")
    filled = empty.replace("<harness>", "harness-a").replace("<model>", "model-a").replace("<effort>", "high")
    rows = parse(filled)
    assert pick(rows, "hard") == {"row": "hard", "harness": "harness-a", "model": "model-a", "effort": "high"}
    assert check(rows) == "all 4 standard rows are filled; no other rows", "every row may name the same agent"
    strong = parse(filled.replace("| planner/architect | harness-a | model-a |", "| planner/architect | harness-a | model-b |"))
    assert pick(strong, "planner/architect")["model"] == "model-b" and pick(strong, "hard")["model"] == "model-a"
    no_effort = filled.replace("| simple | harness-a | model-a | high |", "| simple | `harness-a` | vendor/model-a:1 | none |")
    assert pick(parse(no_effort), "simple") == {"row": "simple", "harness": "harness-a", "model": "vendor/model-a:1", "effort": ""}
    without = "\n".join(x for x in filled.splitlines() if not x.startswith("| hard "))
    stops(lambda: pick(parse(without), "hard"), "'hard' is not a row of the table: its rows are simple, medium, planner/architect")
    stops(lambda: check(parse(without)), "'hard' is missing")
    assert pick(parse(without), "medium")["model"] == "model-a", "the other rows still answer"
    stops(lambda: pick(rows, "strong"), "is not a row")
    for old, new, needle in (
            ("| simple | harness-a | model-a | high |", "| simple | harness-a |  | high |", "has no model"),
            ("| simple | harness-a | model-a | high |", "| simple | harness-a | none | high |", "unusable model"),
            ("| simple | harness-a | model-a | high |", "| simple | none | model-a | high |", "unusable harness"),
            ("| simple | harness-a | model-a | high |", "| simple | harness-a | --yolo | high |", "unusable model"),
            ("| simple | harness-a | model-a | high |", "| simple | harness-a | model a | high |", "unusable model"),
            ("| simple | harness-a | model-a | high |", "| simple | harness-a | model-a | |", "has no effort")):
        stops(lambda: pick(parse(filled.replace(old, new)), "simple"), needle)
    for old, new, row, needle in (("| medium |", "| simple |", "simple", "is there twice"),
                                  ("| medium |", "| midium |", "medium", "its rows are simple, midium, hard"),
                                  ("| medium | harness-a |", "| medium |", "medium", "has 3 cells, not 4")):
        faulty = parse(filled.replace(old, new))
        stops(lambda: pick(faulty, row), needle)
        assert pick(faulty, "hard")["model"] == "model-a", f"{needle}: only that row stops"
    real = parse(REAL_TABLE)
    for asked, name, model in (("medium", "medium", "model-a"), ("HARD", "hard", "model-a"), ("Coding", "coding", "model-b"),
                               ("planner/architect", "planner/architect", "model-c"),
                               ("night  research (LOOP)", "Night research (loop)", "model-d")):
        found = pick(real, asked)
        assert (found["row"], found["model"]) == (name, model), (asked, found)
    stops(lambda: pick(real, "data desk"), "the row 'Data desk' has no model")
    stops(lambda: pick(real, "night research"), "its rows are simple, medium, hard, planner/architect, coding, Night research (loop), Data desk")
    stops(lambda: check(real), "the row 'Data desk' has no model")
    mended = parse(REAL_TABLE.replace("| Data desk | harness-a |  |", "| Data desk | harness-a | model-d |"))
    assert check(mended).endswith("the team's own rows, filled too: coding, Night research (loop), Data desk")
    stops(lambda: check(parse(filled + "| | harness-a | model-a | high |\n")), "a row has no name")
    # a row is never dropped without a word: not by a blank line, a comment, a line between groups or a missing '|'
    late = "| coding | harness-a | model-b | high |"
    for between in ("", "\n", "<!-- ours -->\n", "\nOurs:\n\n", "|---|---|---|---|\n", "own | harness-a | model-a | high |\n"):
        for line in (late, late[1:], late.replace("coding", "**Coding**")):
            assert pick(parse(filled + between + line + "\n"), "coding")["model"] == "model-b", (between, line)
    # a row that somebody commented out is off, also beside the real one, and the rows after the comment still count
    old = late.replace("model-b", "model-y")
    for off in (f"<!--\n{old}\n-->\n", f"<!-- {old} -->\n", f"<!-- off:\n\n{old}-->\n"):
        assert check(parse(filled + off)).endswith("no other rows"), off
        for both in (off + late, late + "\n" + off):
            assert pick(parse(filled + both), "coding")["model"] == "model-b", both
    noted = parse(filled + late.replace("model-b", "model-b <!-- was model-y -->"))
    assert pick(noted, "coding")["model"] == "model-b", "a note in a cell"
    stops(lambda: parse(filled + "<!--\n" + late), "has no '-->'")
    assert parse(filled + "Never leave a `<!--` open.\n") == rows, "no row below it is in doubt"
    other_table = filled + "\n| Bot | Job |\n|---|---|\n| coding | none |\n"
    assert check(parse(other_table)).endswith("no other rows"), "another table holds no rows"
    stops(lambda: parse("no table here"), "exactly one table")
    stops(lambda: parse(filled + "\n" + filled), "exactly one table")
    stops(lambda: parse("```\n" + filled + "\n```"), "exactly one table")
    saved = {k: os.environ.get(k) for k in ("AGENT_TABLE", "SWE_CONFIG", "XDG_CONFIG_HOME")}
    previous = os.getcwd()
    try:
        with tempfile.TemporaryDirectory() as folder:
            for key in saved:
                os.environ.pop(key, None)
            os.environ["XDG_CONFIG_HOME"] = folder
            os.chdir(folder)
            Path(folder, "agent-table.md").write_text(filled, encoding="utf-8")
            Path(folder, "config.json").write_text('{"agent_table": "agent-table.md"}', encoding="utf-8")
            assert table_path() == config_dir() / "agent-table.md", "nothing is read from the working directory"
            stops(lambda: row_of("simple"), "there is no agent table")
            mine = config_dir() / "agent-table.md"
            init(mine)
            stops(lambda: init(mine), "exists")
            assert advised(["init", str(mine)]) == (1, False), "whoever ran init can correct it"
            assert advised(["row", "simple"]) == (1, True) and advised(["check"]) == (1, True)
            stops(lambda: row_of("simple"), "has no harness")
            mine.write_text(filled, encoding="utf-8")
            assert row_of("simple")["harness"] == "harness-a"
            other = Path(folder, "other.md")
            other.write_text(filled.replace("harness-a", "harness-b"), encoding="utf-8")
            (config_dir() / "config.json").write_text(json.dumps({"agent_table": str(other)}), encoding="utf-8")
            assert row_of("simple")["harness"] == "harness-b", "config.json names the copy"
            os.environ["AGENT_TABLE"] = str(mine)
            assert row_of("simple")["harness"] == "harness-a", "the environment wins over config.json"
            assert row_of("simple", str(other))["harness"] == "harness-b", "--table wins over both"
            os.environ["AGENT_TABLE"] = str(Path(folder, "gone.md"))
            stops(lambda: row_of("simple"), "there is no agent table")
            os.environ.pop("AGENT_TABLE")
            (config_dir() / "config.json").write_text("{broken", encoding="utf-8")
            stops(lambda: row_of("simple"), "cannot be read")
    finally:
        os.chdir(previous)
        for key, value in saved.items():
            os.environ.pop(key, None) if value is None else os.environ.update({key: value})
    print("agent_table.py self-test passed: any rows, no default, a fault stops only its own row")
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--self-test"]:
        return self_test()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("path").add_argument("--table")
    sub.add_parser("check").add_argument("--table")
    one = sub.add_parser("row")
    one.add_argument("row")
    one.add_argument("--table")
    sub.add_parser("init").add_argument("target", nargs="?")
    args = parser.parse_args(argv)
    try:
        if args.command == "path":
            print(table_path(args.table))
        elif args.command == "init":
            target = table_path(args.target)
            init(target)
            print(f"copied the empty template to {target}: fill every cell")
        elif args.command == "row":
            found = row_of(args.row, args.table)
            print(f"Row: {found['row']}")
            print(f"Run on: harness {found['harness']}, model {found['model']}, reasoning effort {found['effort'] or 'none'}")
        else:
            path, rows = load(args.table)
            try:
                print(f"{path}: {check(rows)}")
            except Stop as stop:
                raise Stop(f"{path}: {stop}")
    except Stop as stop:
        print(f"STOP {stop.told()}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
