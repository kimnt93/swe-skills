#!/usr/bin/env python3
"""Tell what the weekly template check found: one open issue, and a comment on it while it stays open.

    python3 tests/template_issue.py --repo <owner>/<repo> --run <run id> --results <dir> [--dry-run]
    python3 tests/template_issue.py --self-test

<dir> holds the <name>.json files of template_check.py. The jobs of the run are asked from GitHub, so a job that died without
a file is told too. No failed job: nothing is written. --dry-run prints the text and writes nothing. Exit 0 = told (or
nothing to tell), 2 = GitHub refused. It needs `gh` with GH_TOKEN: issues write, actions read. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

TITLE = "Weekly template check: a shipped template fails"
MARK = "<!-- weekly-template-check -->"
AUTHOR = "github-actions[bot]"  # the repository is public: only our own issue counts, not one that copies the mark
SIGNED = "Created: Weekly template check"
JOB = re.compile(r"^template \((.+)\)$")
LIMIT = 60_000  # GitHub takes 65,536 characters
Gh = Callable[..., str]


def gh(*words: str, stdin: str | None = None) -> str:
    done = subprocess.run(["gh", *words], input=stdin, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"gh {' '.join(words[:3])}: {(done.stderr or done.stdout).strip().splitlines()[-1:]}")
    return done.stdout


def failed_jobs(gh: Gh, repo: str, run: str) -> dict[str, str]:
    """{template: link to its job} of every job that did not pass; a cancelled or timed out job counts."""
    lines = gh("api", "--paginate", f"repos/{repo}/actions/runs/{run}/jobs?per_page=100", "--jq", ".jobs[] | [.name, .conclusion, .html_url] | @json")
    jobs = [json.loads(line) for line in lines.splitlines() if line.strip()]
    return {match[1]: url for name, conclusion, url in jobs if (match := JOB.match(name)) and conclusion not in ("success", "skipped", None)}


def fenced(text: str) -> str:
    """Output of other people's packages: it stays inside its fence, where it is no mention, link or markup."""
    return f"````text\n{text.strip().replace('```', chr(39) * 3)}\n````"


def section(name: str, link: str, result: dict | None, room: int) -> str:
    head = f"### `{name}`\n\n[The job]({link})"
    if not result or not result["failed"]:
        return f"{head} ended without saying what failed: it was stopped, or a step before the check failed.\n"
    parts = [f"{head}, a copy of `{result['folder']}`.\n"]
    for step in result["failed"]:
        command = step["command"].replace("`", "'")
        parts.append(f"**{step['step']}** failed: `{command}`\n\n{fenced(step['output'][-room:])}\n")
    if result["versions"]:
        parts.append(f"<details><summary>Versions it was tried with</summary>\n\n{fenced(result['versions'][-room:])}\n\n</details>\n")
    return "\n".join(parts)


def text(jobs: dict[str, str], results: dict[str, dict], run_url: str) -> str:
    blocks = sum(len(results[name]["failed"]) + 1 for name in jobs if name in results) or 1
    room = max(20, min(4000, (LIMIT - 400 * len(jobs)) // blocks - 150))  # shared by all the outputs; the rest is for the words around
    found = "\n".join(section(name, link, results.get(name), room) for name, link in sorted(jobs.items()))
    return f"[This run]({run_url}) tried every template at the newest versions its ranges allow. {len(jobs)} failed.\n\n{found}"


def body(told: str) -> str:
    return f"""{MARK}
## Problem

{told}
## Expected result

Each template named here passes again: correct the version or range in the template, or the template itself, and every page
that states the version. When a dependency has no fixed release yet, narrow the range and say why beside it. `logic-tools` is the
`setup` of the logic gate: `docs/development.md` says how to take another file of a TLA+ checker.

## Done when

`python3 tests/template_check.py <name>` passes for each, and the weekly run started by hand on `main` is green. Then close
this issue. While it is open, each run that fails adds a comment here.

{SIGNED}
"""


def tell(gh: Gh, repo: str, run: str, results: dict[str, dict], dry: bool = False) -> str:
    jobs = failed_jobs(gh, repo, run)
    if not jobs:
        return "every template passes; nothing to tell"
    told = text(jobs, results, f"https://github.com/{repo}/actions/runs/{run}")
    if dry:
        return f"DRY RUN, nothing was written\n\n{TITLE}\n\n{body(told)}"
    listed = json.loads(gh("api", f"repos/{repo}/issues?state=open&creator={AUTHOR}&per_page=100"))
    mine = [i["number"] for i in listed if MARK in (i["body"] or "") and "pull_request" not in i and i["user"]["login"] == AUTHOR]
    if mine:
        gh("issue", "comment", str(min(mine)), "--repo", repo, "--body-file", "-", stdin=f"{told}\n{SIGNED}\n")
        return f"added to issue #{min(mine)}: {', '.join(jobs)}"
    return "opened " + gh("issue", "create", "--repo", repo, "--title", TITLE, "--body-file", "-", stdin=body(told)).strip()


def read(folder: Path) -> dict[str, dict]:
    found = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.rglob("*.json"))] if folder.is_dir() else []
    return {result["name"]: result for result in found}


def self_test() -> int:
    bad: list[str] = []

    def must(ok: object, what: str) -> None:
        if not ok:
            bad.append(what)

    def fake(jobs: list, issues: list) -> tuple[Gh, list]:
        wrote: list = []

        def answer(*words: str, stdin: str | None = None) -> str:
            if words[0] == "api":
                return "\n".join(json.dumps(j) for j in jobs) if "/jobs" in " ".join(words) else json.dumps(issues)
            wrote.append((words[1], words, stdin))
            return "https://example.test/issues/7\n"
        return answer, wrote

    jobs = [["list", "success", "u0"], ["template (web)", "failure", "u1"], ["template (go)", "success", "u2"],
            ["template (slow)", "timed_out", "u3"], ["tell", None, "u4"]]
    step = {"step": "install", "command": "npm install", "output": "cause ```\n@someone " + MARK}
    results = {"web": {"name": "web", "folder": "src/skills/x", "failed": [step], "versions": "vite 9"}}
    ours = {"number": 7, "body": MARK, "user": {"login": AUTHOR}}

    call, wrote = fake([j for j in jobs if j[1] == "success"], [])
    tell(call, "o/r", "1", {})
    must(not wrote, "a green run writes something")
    call, wrote = fake(jobs, [])
    tell(call, "o/r", "1", results)
    must([w[0] for w in wrote] == ["create"], f"the first failure opens one issue: {wrote}")
    said = wrote[0][2] if wrote else ""
    for words in ("`web`", "npm install", "cause", "(u1)", "`slow`", "(u3)", "ended without saying", "actions/runs/1", "2 failed", MARK, SIGNED):
        must(words in said, f"the issue does not say {words!r}")
    must("`go`" not in said and "cause ```" not in said, "the issue names a green template, or output leaves its fence")
    call, wrote = fake(jobs, [ours])
    tell(call, "o/r", "2", results)
    must([w[0] for w in wrote] == ["comment"] and "7" in wrote[0][1] and "actions/runs/2" in wrote[0][2], f"an open issue gets a comment: {wrote}")
    strangers = [{**ours, "user": {"login": "somebody"}}, {**ours, "body": None}, {**ours, "pull_request": {}}]
    call, wrote = fake(jobs, strangers)
    tell(call, "o/r", "3", results)
    must([w[0] for w in wrote] == ["create"], f"an issue of somebody else, or a pull request, is taken for ours: {wrote}")
    call, wrote = fake(jobs, [])
    must("DRY RUN" in tell(call, "o/r", "4", results, dry=True) and not wrote, "a dry run writes")
    many = [[f"template (t{n})", "failure", "u"] for n in range(40)]
    large = {f"t{n}": {**results["web"], "failed": [{**step, "output": "x" * 9000}] * 5, "versions": "y" * 9000} for n in range(40)}
    call, wrote = fake(many, [])
    tell(call, "o/r", "5", large)
    must(len(wrote[0][2]) < 65_536 and "`t39`" in wrote[0][2], f"forty failures do not fit: {len(wrote[0][2])}")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "result-web").mkdir()
        (Path(tmp) / "result-web/web.json").write_text(json.dumps(results["web"]))
        must(read(Path(tmp)) == results and read(Path(tmp) / "none") == {}, "the result files are not read")
    print("\n".join(bad) or "template_issue self-test: ok (8 cases)")
    return bool(bad)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo")
    parser.add_argument("--run")
    parser.add_argument("--results", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if not (args.repo and args.run and args.results):
        parser.error("--repo, --run and --results are needed")
    try:
        print(tell(gh, args.repo, args.run, read(args.results), args.dry_run))
    except RuntimeError as problem:
        print(problem, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
