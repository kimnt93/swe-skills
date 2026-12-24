#!/usr/bin/env python3
"""Start one Orca worker for a brief, on the harness, model and effort of a row of the team's agent table.

    delegate.py --brief brief.md [--row medium] [--on COMPUTER] [--worktree new-child] [--repo R] [--name N]
                [--from HANDLE] [--table FILE] [--dry-run]
    delegate.py --self-test

It runs `orca orchestration worker-start` and nothing else. There is no option to pick a harness, a model or an
effort: they come from the table (bot-orchestration/scripts/agent_table.py), and a missing table or row stops. The
row is --row or the brief's 'Row:' line; when the brief names both, or has a 'Run on:' line, they must agree with
the table. In a table with the row 'coding', a brief that names simple, medium or hard is refused with the lines to
write, unless it says 'Deliver: report only'; it is never switched. A playbook's agent brief is linted first by
`work.py delegate` (the github skill), which then calls this script.
--on starts the worker on a paired computer: the brief and the table are read here, the repository is one of that computer.
Exit 0 = started (or the dry run), 1 = stopped, 2 = usage, or a brief that cannot be read.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile


def sibling(skill: str, script: str):
    """The module of a sibling skill's script, in the plugin layout and in a prefixed copy install."""
    own = Path(__file__).resolve().parents[1]
    path = own.parent / own.name.replace("delegate", skill) / "scripts" / f"{script}.py"
    spec = importlib.util.spec_from_file_location(script, path)
    if spec is None or not path.is_file():
        raise SystemExit(f"STOP: {path} is missing: install the {skill} skill beside this one")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TABLE = sibling("bot-orchestration", "agent_table")


def orca_command(env: dict[str, str] | None = None, which=shutil.which) -> str:
    """The Orca executable. A bare 'orca' is used only inside an Orca terminal: elsewhere on Linux that name is the
    GNOME screen reader. Nothing found stops: there is no other way to start a worker."""
    env = dict(os.environ) if env is None else env
    named = env.get("ORCA_CLI_COMMAND")
    if named:
        found = which(named)
        if found:
            return found
        raise TABLE.Fix(f"ORCA_CLI_COMMAND names {named!r}, which cannot be run")
    names = ["orca-dev"] if env.get("ORCA_DEV_REPO_ROOT") else ["orca-ide"]
    if env.get("TERM_PROGRAM") == "Orca" or env.get("ORCA_AGENT_PANE"):
        names.append("orca")
    for name in names:
        found = which(name)
        if found:
            return found
    raise TABLE.Fix(f"no Orca CLI ({', '.join(names)}): run this in Orca, or set ORCA_CLI_COMMAND")


def line_of(brief: str, key: str) -> str | None:
    found = [x[len(key) + 1:].strip() for x in brief.splitlines() if x.startswith(f"{key}:")]
    if len(found) > 1:
        raise TABLE.Fix(f"the brief has {len(found)} '{key}:' lines: keep one")
    return found[0] if found else None


def run_on(found: dict[str, str]) -> str:
    return f"harness {found['harness']}, model {found['model']}, reasoning effort {found['effort'] or 'none'}"


def pick(brief: str, row: str | None, table: str | None) -> dict[str, str]:
    """The table's row for this brief: --row or the brief's own Row line, and they may not disagree."""
    written = line_of(brief, "Row")
    if row and written and TABLE.key_of(row) != TABLE.key_of(written):
        raise TABLE.Fix(f"--row is {row!r} but the brief says 'Row: {written}': correct the one that is wrong, or leave --row out")
    if not (row or written):
        raise TABLE.Fix("no row: give --row, or write the 'Row:' line in the brief")
    if TABLE.key_of(row or written) in TABLE.RATINGS:
        refuse_rating(brief, row or written, table)
    found = TABLE.row_of(row or written, table)
    stated = line_of(brief, "Run on")
    if stated is not None and stated.rstrip(".") != run_on(found):
        raise TABLE.Fix(f"the brief says 'Run on: {stated}' but the table's row {found['row']!r} is on other values. "
                        f"Write this line in the brief:\nRun on: {run_on(found)}\nThe row decides the values, not the brief")
    return found


def refuse_rating(brief: str, rating: str, table: str | None) -> None:
    """Stop a rating for an agent that changes files when the table has the row 'coding'. No 'Deliver:' line counts as
    changing files; a row 'coding' with a fault stops as well, because the rating is not a substitute for it."""
    path, rows = TABLE.load(table)
    if TABLE.CODING not in rows or (line_of(brief, "Deliver") or "").split(" (")[0] == "report only":
        return
    try:
        coding = TABLE.pick(rows, TABLE.CODING)
    except TABLE.Stop as stop:
        raise TABLE.Stop(f"{path}: {stop}, and an agent that changes files runs on that row, not on '{rating}'")
    raise TABLE.Fix(f"the row is '{rating}', but the agent changes files, and with this table such an agent runs on the row "
                    f"'{TABLE.CODING}'. Write these two lines in the brief:\nRow: {TABLE.CODING}\nRun on: {run_on(coding)}\n"
                    "Only a brief whose agent changes no file keeps its row, and says 'Deliver: report only'")


def check_place(orca: str, on: str, worktree: str, repo: str | None, option: str = "--repo") -> None:
    """--on takes only a worktree of that computer; `option` is what the caller calls the repository."""
    if not on.strip():
        raise TABLE.Fix("--on is empty: name the paired computer, or leave --on out to start here")
    if worktree in ("current", "active"):
        raise TABLE.Fix(f"--worktree {worktree} is a worktree of this computer, not of {on!r}: leave --worktree out and give "
                        f"{option} for a new one there, or name one that is there: --worktree path:<path>")
    if worktree in ("new-child", "new-top-level") and not (repo or "").strip():
        raise TABLE.Fix(f"a new worktree on {on!r} needs {option} id:<id>, the id that the repository has there. List them: "
                        f"{shlex.join([orca, 'repo', 'list', '--environment', on])}")


def command(orca: str, spec: str, found: dict[str, str], args: argparse.Namespace) -> list[str]:
    cmd = [orca, "orchestration", "worker-start", "--spec-file", spec, "--agent", found["harness"],
           "--model", found["model"]]
    if found["effort"]:
        cmd += ["--effort", found["effort"]]
    if args.on is not None:
        check_place(orca, args.on, args.worktree, args.repo)
        cmd += ["--on", args.on]
    cmd += ["--worktree", args.worktree]
    for flag, value in (("--repo", args.repo), ("--name", args.name), ("--from", args.sender)):
        if value:
            cmd += [flag, value]
    return cmd + ["--json"]


def parser() -> argparse.ArgumentParser:
    out = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    out.add_argument("--brief", "--body-file", help="the brief file Orca gives the worker")
    out.add_argument("--row", help="a row of the table (default: the brief's 'Row:' line)")
    out.add_argument("--table", help="the team's agent table (default: see agent_table.py)")
    out.add_argument("--on", help="a paired computer to start it on (default: this one)")
    out.add_argument("--worktree", default="new-child", help="current, new-child, new-top-level or a selector")
    out.add_argument("--repo", help="Orca repository selector, for a new worktree")
    out.add_argument("--name", help="name of a new worktree")
    out.add_argument("--from", dest="sender", help="the coordinator handle")
    out.add_argument("--dry-run", action="store_true", help="print the command and start nothing")
    out.add_argument("--self-test", action="store_true")
    return out


def run(argv: list[str], resolve=orca_command, call=subprocess.run) -> int:
    args = parser().parse_args(argv)
    if not args.brief:
        print("usage: delegate.py --brief FILE [--row ROW] (see --help)", file=sys.stderr)
        return 2
    brief = Path(args.brief)
    try:
        text = brief.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        why = error.strerror if isinstance(error, OSError) else "it is not UTF-8 text"
        print(f"delegate.py: --brief {brief}: {why}. Nothing was started.", file=sys.stderr)
        return 2
    try:
        if not text.strip():
            raise TABLE.Fix(f"the brief {brief} is empty: write it first")
        found = pick(text, args.row, args.table)
        cmd = command(resolve(), str(brief), found, args)
    except TABLE.Stop as stop:
        print(f"STOP: {stop.told()} Nothing was started.", file=sys.stderr)
        return 1
    if args.dry_run:
        print(f"Row: {found['row']}\nRun on: {run_on(found)}\n{shlex.join(cmd)}")
        return 0
    return call(cmd, check=False).returncode


def self_test() -> int:
    import contextlib
    import io
    on_path = {"orca-ide": "/bin/orca-ide", "orca": "/usr/bin/orca", "/shim/orca": "/shim/orca"}
    which = on_path.get
    assert orca_command({}, which) == "/bin/orca-ide"
    assert orca_command({"ORCA_CLI_COMMAND": "/shim/orca"}, which) == "/shim/orca"
    only_bare = {"orca": "/usr/bin/orca"}.get
    assert orca_command({"TERM_PROGRAM": "Orca"}, only_bare) == "/usr/bin/orca"
    for env in ({}, {"ORCA_CLI_COMMAND": "/missing"}, {"ORCA_DEV_REPO_ROOT": "/x"}):
        try:
            orca_command(env, only_bare)
        except TABLE.Stop:
            continue
        raise AssertionError(f"{env}: a bare orca without an Orca terminal, or another executable, was used")

    started: list[list[str]] = []

    class Done:
        returncode = 0

    def call(cmd, check):
        started.append(cmd)
        return Done()

    def shim() -> str:
        return "/shim/orca"

    quiet = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(quiet), \
            contextlib.redirect_stderr(quiet):
        table = Path(folder, "table.md")
        table.write_text(
            "| Role or difficulty | Harness | Model | Reasoning effort |\n|---|---|---|---|\n"
            "| simple | harness-a | model-a | none |\n| medium | harness-a | model-a | high |\n"
            "| planner/architect | harness-b | model-b | max |\n", encoding="utf-8")
        brief = Path(folder, "brief.md")

        def go(text: str, *extra: str) -> int:
            brief.write_text(text, encoding="utf-8")
            return run(["--brief", str(brief), "--table", str(table), *extra], shim, call)

        line = "Run on: harness harness-a, model model-a, reasoning effort high"
        assert go(f"Row: medium\n{line}\nbuild it\n", "--repo", "id:r", "--name", "api-03") == 0
        assert started[-1] == ["/shim/orca", "orchestration", "worker-start", "--spec-file", str(brief),
                               "--agent", "harness-a", "--model", "model-a", "--effort", "high",
                               "--worktree", "new-child", "--repo", "id:r", "--name", "api-03", "--json"]
        assert go("build it\n", "--row", "simple", "--worktree", "current") == 0
        assert "--effort" not in started[-1] and "--on" not in started[-1] and started[-1][-2:] == ["current", "--json"]
        assert go("Row: medium\nbuild it\n", "--on", "box", "--repo", "id:r") == 0
        assert started[-1][7:] == ["--model", "model-a", "--effort", "high", "--on", "box", "--worktree", "new-child",
                                   "--repo", "id:r", "--json"]
        assert go("Row: planner/architect\nplan it\n") == 0 and "model-b" in started[-1]
        count = len(started)
        assert go("Row: medium\nbuild it\n", "--dry-run") == 0 and len(started) == count
        for text, extra in (("Row: hard\nbuild it\n", ()),  # the table has no hard row: no other row stands in
                            ("build it\n", ()), ("Row: medium\nbuild it\n", ("--row", "simple")),
                            ("Row: medium\nRow: simple\n", ()), ("Row: huge\n", ()), ("", ("--row", "medium")),
                            (f"Row: medium\n{line.replace('model-a', 'model-z')}\n", ())):
            assert go(text, *extra) == 1 and len(started) == count, (text, extra)

        def said(text: str, *extra: str) -> str:
            quiet.seek(0), quiet.truncate()
            assert go(text, *extra) == 1 and len(started) == count, (text, extra)
            return quiet.getvalue()

        for extra, words in ((("--on", "box", "--worktree", "current", "--repo", "id:r"), "leave --worktree out"),
                             (("--on", "box"), "needs --repo id:<id>"), (("--on", "box"), "/shim/orca repo list --environment box"),
                             (("--on", " ", "--repo", "id:r"), "--on is empty")):
            assert words in said("Row: medium\n", *extra), extra
        for text, extra, owner in (("Row: hard\nbuild it\n", (), True), ("Row: medium\nRow: simple\n", (), False),
                                   ("Row: medium\n", ("--row", "simple"), False), ("build it\n", (), False), ("", (), False),
                                   (f"Row: medium\n{line.replace('model-a', 'model-z')}\n", (), False)):
            assert ("Ask the owner" in said(text, *extra)) is owner, (text, extra)
        four = table.read_text(encoding="utf-8")
        table.write_text(four + "| coding | harness-c | model-c | max |\n| Night research (loop) | harness-d | model-d | none |\n",
                         encoding="utf-8")
        lines = "Row: coding\nRun on: harness harness-c, model model-c, reasoning effort max\n"
        for text, extra in (("Row: medium\nbuild it\n", ()), ("build it\n", ("--row", "simple")), ("Row: Hard\nbuild it\n", ()),
                            (f"Row: medium\n{line}\nDeliver: commit only\n", ()), ("Row: medium\nDeliver: open the PR\n", ())):
            answer = said(text, *extra)
            assert f"\n{lines}" in answer and "'Deliver: report only'" in answer and "owner" not in answer, answer
        assert go(lines + "build it\n") == 0 and started[-1][5:11] == ["--agent", "harness-c", "--model", "model-c", "--effort", "max"]
        for text, model in (("Row: medium\nDeliver: report only\n", "model-a"), ("Row: planner/architect\nplan it\n", "model-b"),
                            ("Row: medium\nDeliver: report only (one comment)\n", "model-a"), ("Row: night research (loop)\n", "model-d")):
            assert go(text) == 0 and started[-1][8] == model, text
        count = len(started)
        table.write_text(four + "| coding | harness-c | | max |\n", encoding="utf-8")
        answer = said("Row: medium\nbuild it\n")
        assert "'coding' has no model" in answer and "Ask the owner" in answer, answer
        table.unlink()
        assert go("Row: medium\nbuild it\n") == 1 and len(started) == count, "no table, no worker"
        assert run([], shim, call) == 2
        assert run(["--brief", str(Path(folder, "gone.md"))], shim, call) == 2 and len(started) == count, "no brief"
        for flag in ("--model", "--agent", "--effort"):
            try:
                parser().parse_args([flag, "x"])
            except SystemExit:
                continue
            raise AssertionError(f"{flag} would set a value outside the table")
    print("self-test passed: Orca only; harness, model and effort come only from the agent table")
    return 0


if __name__ == "__main__":
    sys.exit(self_test() if "--self-test" in sys.argv else run(sys.argv[1:]))
