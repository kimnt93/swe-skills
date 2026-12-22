#!/usr/bin/env python3
"""Check a submission before (and after) it is opened: the github skill's submit rules, enforced.

    pr_lint.py local --body-file pr.md [--title "<title>"] [--issue <n>] [--allow 'internal/orders/**' ...]
    pr_lint.py pr <number> [--repo owner/repo] [--issue <n>] [--allow ...]          (or: pr --pr <number>)
    pr_lint.py --self-test

Checks:
  * branch, title and text by the one rule for a pull request (work-package/scripts/package_lint.py lint_pr): both branch
    forms, a Conventional Commit title that carries the issue's ID when it has one, the one PR template, a
    'Closes #N' / 'Refs #N' line, the signature and no "Generated with" footer
  * the diff is small: added + deleted lines <= --max-lines (label size:large lifts it on a PR)
  * every changed file matches an --allow glob (the card's "may write"), when globs are given
  * no changed file is generated or secret-looking (.env, *.pem, dist/, node_modules/)
  * the body's last line is 'Created: <agent name>' (equal to AGENT_NAME when set), and every commit of the branch
    is authored by that name (local mode also checks the committer); --also-author names another agent on the branch
With --issue it also reads that issue: the title carries its ID and the text links it, every changed file is in its
'Owned files' (an --allow adds to them), every commit subject is a Conventional Commit, and a live pull request carries
its labels. An issue without 'Owned files' is said in a NOTE, never guessed.
Exit 0 = clean, 1 = findings, 2 = a wrong call or a tool that failed (one line with the cause). Standard library only.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import calls

# the PR rules live with the one linter; an installed copy may prefix every skill directory
_OWN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_OWN.parent / _OWN.name.replace("github", "work-package") / "scripts"))
import package_lint  # noqa: E402

CREATED_RE = re.compile(r"^Created: ([^<\n]+?)\s*$")
FORBIDDEN = (".env", "*.pem", "*.key", "dist/*", "node_modules/*", ".next/*", "*.tsbuildinfo")
MAX_LINES = 400


def lint(branch: str, title: str, body: str, files: list[str], changed: int, allow: list[str],
         max_lines: int, large_ok: bool = False, issue: dict | None = None) -> list[str]:
    """issue: {number, title, body} when it was read: its 'Owned files' then join --allow."""
    problems = package_lint.lint_pr(branch, title, body, issue)
    allow = [*allow, *(package_lint.owned_files(issue["body"])[0] or [] if issue else [])]
    if changed > max_lines and not large_ok:
        problems.append(f"diff is {changed} changed lines (max {max_lines}): split it into smaller PRs")
    for path in files:
        base = Path(path).name
        if any(fnmatch.fnmatch(path, g) or fnmatch.fnmatch(base, g) for g in FORBIDDEN):
            problems.append(f"{path}: generated or secret-looking file must not be committed")
        if allow and not any(package_lint.covers(g, path) for g in allow):
            problems.append(f"{path}: outside the card's scope ({', '.join(allow)})")
    return problems


def lint_author(body: str, commits: list[tuple], also: list[str]) -> list[str]:
    """commits is [(short sha, names on that commit, ...)]. Every name must be the signer or an --also-author. A
    signature that is missing or not your own is lint_pr's finding."""
    lines = [x for x in body.splitlines() if x.strip()]
    signed = CREATED_RE.match(lines[-1]) if lines else None
    if not signed:
        return []
    name = signed.group(1)
    problems = []
    for sha, names, *_ in commits:
        wrong = sorted({n for n in names if n not in [name, *also]})
        if wrong:
            problems.append(f"commit {sha} is by {', '.join(map(repr, wrong))}, but the text is signed by {name!r}: commit "
                            "with agent_identity.py git, sign with your own name, or name another agent of this branch "
                            "with --also-author")
    return problems


def lint_subjects(branch: str, commits: list[tuple]) -> list[str]:
    """Every commit lands on main as it is, so each subject is held to the rule. commits: (sha, names, subject)."""
    problems = []
    for sha, _, subject in commits:
        problems += [f"commit {sha}: {x}" for x in
                     package_lint.lint_commit(subject, needs_id=bool(package_lint.branch_id(branch)))]
    return problems


def missing_labels(issue: dict, labels: set[str]) -> list[str]:
    return [x for x in issue["labels"] if x not in labels]


def notes(issue: dict, allow: list[str]) -> list[str]:
    """What the issue does not say, so that nobody takes it for checked."""
    owned, unread = package_lint.owned_files(issue["body"])
    found = [f"#{issue['number']}: this line of 'Owned files' names no path that can be read, so it allows nothing: {x}"
             for x in unread]
    if owned is None:
        found.append(f"#{issue['number']} has no 'Owned files' with paths: " +
                     ("only --allow says which files may change" if allow else
                      "whether the changed files are its own was not checked"))
    return found


def read_issue(number: int, repo: str) -> dict:
    """{number, title, body, labels (names), state} of one issue."""
    data = calls.gh_json("issue", "view", str(number), "--repo", repo, "--json", "number,url,state,title,body,labels")
    if "/pull/" in data.get("url", ""):
        raise calls.CallError(f"#{number} is a pull request, not an issue")
    return {"number": number, "title": data["title"], "body": data.get("body") or "", "state": data.get("state", ""),
            "labels": [x["name"] for x in data.get("labels", [])]}


def local_facts(base: str = "origin/main") -> dict:
    """The checked-out branch against its base: {branch, head, files, changed, commits}."""
    git = lambda *a: calls.run("git", *a)  # noqa: E731
    changed = 0
    files = [f for f in git("diff", "--name-only", "-z", f"{base}...HEAD").split("\0") if f]
    for line in git("diff", "--numstat", f"{base}...HEAD").splitlines():
        added, deleted, _ = line.split("\t", 2)
        changed += int(added) + int(deleted) if added != "-" else 0
    commits = []
    for line in git("log", "--format=%h%x1f%an%x1f%cn%x1f%s", f"{base}..HEAD").splitlines():
        sha, author, committer, subject = line.split("\x1f", 3)
        commits.append((sha, [author, committer], subject))
    return {"branch": git("rev-parse", "--abbrev-ref", "HEAD").strip(), "head": git("rev-parse", "HEAD").strip(),
            "files": files, "changed": changed, "commits": commits}


def remote_facts(number: int, repo: str | None) -> dict:
    """The live pull request: the same facts, and its title, body, labels, url and state."""
    data = calls.gh_json("pr", "view", str(number), "--json", "number,url,state,headRefName,headRefOid,title,body,files,"
                         "changedFiles,additions,deletions,labels,commits", *(["--repo", repo] if repo else []))
    # the host lists the authors of a commit (the first is its author; co-authors follow), not its committer
    commits = [(c["oid"][:8], [c["authors"][0].get("name", "")], c.get("messageHeadline", ""))
               for c in data.get("commits", []) if c.get("authors")]
    return {"branch": data["headRefName"], "head": data.get("headRefOid", ""), "title": data["title"],
            "body": data.get("body") or "", "files": [f["path"] for f in data.get("files", [])],
            "count": data.get("changedFiles"), "changed": data.get("additions", 0) + data.get("deletions", 0),
            "commits": commits, "labels": {x["name"] for x in data.get("labels", [])}, "url": data.get("url", ""),
            "state": data.get("state", "")}


def findings(facts: dict, title: str, body: str, allow: list[str], also: list[str], issue: dict | None = None,
             max_lines: int = MAX_LINES, large_ok: bool = False) -> list[str]:
    """The one lint of a submission, asked before the push, after it, and by work.py."""
    problems = lint(facts["branch"], title, body, facts["files"], facts["changed"], allow, max_lines, large_ok, issue)
    problems += lint_author(body, facts["commits"], also)
    return problems + (lint_subjects(facts["branch"], facts["commits"]) if issue else [])


def live_findings(facts: dict, repo: str, number: int, allow: list[str], also: list[str], issue: dict | None = None,
                  max_lines: int = MAX_LINES) -> list[str]:
    problems = findings(facts, facts["title"], facts["body"], allow, also, issue, max_lines, "size:large" in facts["labels"])
    missing = missing_labels(issue, facts["labels"]) if issue else []
    if missing:
        problems.append(f"the pull request lacks the labels of issue #{issue['number']}: {', '.join(missing)}. Right: gh pr "
                        f"edit {number} --repo {repo} " + " ".join(f"--add-label '{x}'" for x in missing))
    return problems


def self_test() -> int:
    os.environ.pop("AGENT_NAME", None)
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "pr.template.md").write_text(package_lint.FIXTURES["pr"], encoding="utf-8")
        os.environ["AGENT_TEMPLATES"] = folder
        return run_cases()


def run_cases() -> int:
    signed = "Builder (Developer)"
    assert lint_author("x\n\nCreated: Builder (Developer)\n", [("a1", [signed, signed])], []) == []
    assert "last line" in " ".join(package_lint.lint_pr("feat/42-x", "feat: x", "x\n"))
    wrong = lint_author("Created: Builder (Developer)", [("a1", ["Human", signed])], [])[0]
    assert "by 'Human'" in wrong and "signed by 'Builder (Developer)'" in wrong, "both names are named"
    assert lint_author("Created: Builder (Developer)", [("a1", ["Reviewer Bot"])], ["Reviewer Bot"]) == []
    good_body = "Closes #42\n\n## Why\nOrders could not be cancelled.\n\n## What changed\n- add DELETE /v1/orders/{id}\n\n## Scope\nCancel only.\n\n## Blast radius\nOpen orders.\n\n## Verification\n- `make verify`: ok\n\nCreated: Builder (Developer)\n"
    ok = lint("feat/42-cancel-order", "feat(orders): cancel an open order", good_body,
              ["internal/orders/cancel.go"], 120, ["internal/orders/**"], 400)
    assert ok == [], ok
    assert lint("api-03/cancel-order", "feat(api-03): cancel an open order", good_body, [], 120, [], 400) == [], "same body on a package branch"
    bad = lint("my-branch", "Added cancel.", "did stuff", ["internal/risk/limits.go", ".env"], 900, ["internal/orders/**"], 400)
    joined = "\n".join(bad)
    assert len(bad) == len(set(bad)), "one mistake is one finding"
    for want in ("branch", "Conventional Commit", "## Why", "no closing line", "900 changed lines",
                 "outside the card's scope", "secret-looking"):
        assert want in joined, (want, joined)
    assert lint("fix/7-x", "fix: " + "a" * 80, good_body, [], 1, [], 400)[0].startswith("summary is"), "subject length"
    assert not lint("feat/42-cancel-order", "feat(orders): cancel", good_body, [], 900, [], 400, large_ok=True), "size:large"
    # one answer for the same branch, title and text, wherever it is asked
    for branch, title in (("feat/42-cancel-order", "feat(orders): cancel"), ("ord-01/cancel-order", "feat(orders): cancel"),
                          ("ord-01/cancel-order", "feat(ord-01): cancel"), ("my-branch", "Added cancel.")):
        assert lint(branch, title, good_body, [], 1, [], 400) == package_lint.lint_pr(branch, title, good_body), branch
    # with its issue: Owned files, the ID, the commits, the labels
    issue = {"number": 42, "title": "ORD-01: Cancel an open order", "labels": ["enhancement", "backend"],
             "body": "Lane: backend\n\n## Goal\nx\n\n## Owned files\n- `internal/orders/`\n\n## Done when\n`x`\n"}
    facts = {"branch": "ord-01/cancel-order", "files": ["internal/orders/cancel.go"], "changed": 9,
             "commits": [("a1", [signed], "feat(ord-01): cancel an open order")]}
    title = "feat(ord-01): cancel an open order"
    check = lambda **change: findings({**facts, **change}, title, good_body, [], [], issue)  # noqa: E731
    assert check() == [], check()
    assert "outside the card's scope" in check(files=["internal/risk/limits.go"])[0]
    assert not findings({**facts, "files": ["CHANGELOG.md"]}, title, good_body, ["CHANGELOG.md"], [], issue), "--allow adds"
    assert "commit b2" in check(commits=[("b2", [signed], "Merge branch 'main' into ord-01/cancel-order")])[0]
    assert "is not the ID of issue #42" in findings(facts, title, good_body, [], [], {**issue, "title": "PAY-07: Pay"})[0]
    live = {**facts, "title": title, "body": good_body, "labels": {"enhancement"}}
    assert "lacks the labels of issue #42: backend" in live_findings(live, "o/r", 54, [], [], issue)[0]
    assert live_findings({**live, "labels": {"enhancement", "backend"}}, "o/r", 54, [], [], issue) == []
    assert notes(issue, []) == [] and "was not checked" in notes({**issue, "body": "## Goal\nx"}, [])[0]
    with tempfile.TemporaryDirectory() as tmp:
        run = lambda *a: subprocess.run(["git", *a], cwd=tmp, check=True, capture_output=True)
        run("init", "-q", "-b", "main"); run("config", "user.email", "t@t"); run("config", "user.name", signed)
        Path(tmp, "a.txt").write_text("a\n"); run("add", "."); run("commit", "-qm", "chore: init")
        run("switch", "-qc", "feat/42-cancel-order")
        Path(tmp, "internal").mkdir(); Path(tmp, "internal", "x.go").write_text("package x\n" * 3)
        run("add", "."); run("commit", "-qm", "feat(orders): cancel an open order")
        body = Path(tmp, "body.md"); body.write_text(good_body)
        result = subprocess.run([sys.executable, __file__, "local", "--base", "main", "--body", str(body), "--allow", "internal/**"],
                                cwd=tmp, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        result = subprocess.run([sys.executable, __file__, "local", "--base", "main", "--body", str(body), "--allow", "web/**"],
                                cwd=tmp, capture_output=True, text=True)
        assert result.returncode == 1 and "outside the card's scope" in result.stdout, result.stdout
        # a wrong call: one line with the cause and the right call, exit 2
        for args, words in ((["local"], ("--body-file", "Right: pr_lint.py local")), (["pr"], ("the pull request's number", "Right:")),
                            (["local", "--body-file", "gone.md"], ("gone.md: No such file",)),
                            (["pr", "7", "--repo", "orders"], ("'orders' is not <owner>/<name>",)),
                            (["local", "--body-file", str(body), "--base", "nowhere"], ("git diff failed",))):
            result = subprocess.run([sys.executable, __file__, *args], cwd=tmp, capture_output=True, text=True)
            said = result.stderr.strip().splitlines()
            assert result.returncode == 2 and len(said) == 1 and all(x in said[0] for x in words), (args, result)
    print("self-test passed: branch, title, body sections, issue link, size, scope, secrets; local git mode, agent author; "
          "one answer with package_lint; Owned files, ID, commits and labels of the issue; a wrong call says the right one")
    return 0


RIGHT = {"local": "pr_lint.py local --body-file pr.md --issue <n> [--allow '<glob>']",
         "pr": "pr_lint.py pr <number> --repo <owner>/<repo> [--issue <n>] [--allow '<glob>']"}


def main(argv: list[str]) -> int:
    parser = calls.Parser(prog="pr_lint.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("local", "pr"):
        p = sub.add_parser(name, call=RIGHT[name])
        p.add_argument("--also-author", action="append", default=[], help="another agent who committed on this branch")
        p.add_argument("--allow", action="append", default=[], help="glob a changed file must match (repeatable)")
        p.add_argument("--max-lines", type=int, default=MAX_LINES)
        p.add_argument("--issue", type=int, help="the issue it is for: reads its ID, Owned files and labels")
        p.add_argument("--repo", type=calls.repo_name, help="<owner>/<repo> (default: the checkout's)")
        if name == "local":
            p.add_argument("--body-file", "--body", required=True, help="the PR body file")
            p.add_argument("--title", help="the PR title (default: the last commit subject)")
            p.add_argument("--base", default="origin/main")
        else:
            p.add_argument("number", type=int, nargs="?")
            p.add_argument("--pr", type=int, dest="number_too", help="the same as the number")
    args = parser.parse_args(argv)
    issue = read_issue(args.issue, calls.repo_or_origin(args.repo)) if args.issue is not None else None
    if args.mode == "local":
        body = calls.read_text(args.body_file)
        facts = local_facts(args.base)
        title = args.title or calls.run("git", "log", "-1", "--format=%s").strip()
        problems = findings(facts, title, body, args.allow, args.also_author, issue, args.max_lines)
    else:
        number = args.number if args.number is not None else args.number_too
        if number is None or args.number_too not in (None, number):
            sub.choices["pr"].error("the pull request's number is needed, once")
        facts = remote_facts(number, args.repo)
        problems = live_findings(facts, args.repo or calls.origin_repo() or "<owner>/<repo>", number, args.allow,
                                 args.also_author, issue, args.max_lines)
    for problem in problems:
        print("PROBLEM", problem)
    said = notes(issue, args.allow) if issue else []
    if args.mode == "pr" and facts["count"] and facts["count"] > len(facts["files"]):
        said.append(f"the host listed {len(facts['files'])} of {facts['count']} changed files: only those were checked")
    for note in said:
        print("NOTE", note)
    print(f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(self_test() if "--self-test" in sys.argv[1:] else calls.finish("pr_lint.py", main, sys.argv[1:]))
