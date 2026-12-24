#!/usr/bin/env python3
"""The work command (src/skills/github/scripts/work.py): each gate stops it before it writes, and a clean run gets through.

    python3 tests/work_command_test.py [<skills folder>]     (default: src/skills of this checkout)

A stand-in answers for gh and keeps what was written; a bare repository on this machine is origin. Nothing reaches the
network. One case per reason to refuse, and each shows that nothing was made, pushed or merged. Standard library only.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SKILLS = Path(sys.argv.pop(1) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") and Path(sys.argv[1]).is_dir()
              else Path(__file__).resolve().parents[1] / "src" / "skills").resolve()
SCRIPTS = SKILLS / "github" / "scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import work  # noqa: E402

work.WAIT = 0
REPO, NAME, OTHER = "acme/shop", "Builder (Developer)", "Check (Reviewer)"
H, OLD, NEW, ZERO = "a" * 40, "b" * 40, "c" * 40, "0" * 40
REAL_RUN = subprocess.run
# the repositories of a case are thrown away: git need not wait for the disk, and reads no setting of this machine
os.environ.update(GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="core.fsync", GIT_CONFIG_VALUE_0="none", GIT_CONFIG_KEY_1="gc.auto",
                  GIT_CONFIG_VALUE_1="0", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
BODY = """Closes #12

## Why
Orders could not be cancelled.

## What changed
- the cancel route

## Scope
Cancel only.

## Blast radius
Open orders.

## Verification
- **Unit tests:** `pytest -q`: 1 passed
- **Functional tests:** none: no entry point changed
"""
ISSUE = """Lane: backend
Wave: 1

## Owned files
- `src/`

## Done when
- `pytest -q`
"""


def verdict(sha: str, verb: str = "PASS", by: str = OTHER, scan: str = "", tail: str = "") -> str:
    security = scan or (f"## Security\n- **Scan:** `security_scan.py --base origin/main --head {sha}`: exit 0\n- **Outbound data:** "
                        "none added or widened\n- **Risk:** no proven finding\n- **Not checked:** none\n")
    return f"Verdict: {verb} at {sha}{tail}\n\ntext\n\n{security}\n## Residual\n- none\n\nCreated: {by}\n"


class Host:
    """gh's answers for one repository, and every write it was asked for."""

    def __init__(self, bare: Path | None = None) -> None:
        self.bare, self.writes, self.said = bare, [], []
        self.issues = {12: self.issue(12, "API-03: Cancel an open order", ("enhancement", "backend", "medium"))}
        self.pulls: dict[int, dict] = {}
        self.required: list[tuple[str, str]] = []
        self.checks = [("test", "pass")]
        self.behind = 0
        self.fails: dict[str, str] = {}     # "pr merge" -> what gh says instead of an answer
        self.before_merge = lambda: None    # what happens on the host between the gates and the merge
        self.permission = {"permission": "write", "role_name": "write", "user": {"permissions": {"push": True}}}

    @staticmethod
    def issue(number: int, title: str, labels: tuple = (), body: str = ISSUE) -> dict:
        return {"number": number, "url": f"https://github.com/{REPO}/issues/{number}", "state": "OPEN", "stateReason": "",
                "author": {"login": "writer"}, "title": title, "body": body, "labels": [{"name": x} for x in labels],
                "comments": [], "createdAt": "2026-01-01T00:00:00Z"}

    def pull(self, number: int = 7, head: str = H, **more) -> dict:
        self.pulls[number] = {
            "number": number, "url": f"https://github.com/{REPO}/pull/{number}", "state": "OPEN", "isDraft": False,
            "headRefName": "api-03/cancel-open-order", "headRefOid": head, "baseRefName": "main",
            "title": "feat(api-03): add the cancel route", "body": BODY + f"\nCreated: {NAME}\n", "labels": [],
            "createdAt": "2026-01-02T00:00:00Z", "comments": [], "reviews": [], "isCrossRepository": False,
            "commits": [{"oid": head, "authors": [{"name": NAME}], "messageHeadline": "feat(api-03): add the cancel route",
                         "committedDate": "2026-01-02T00:00:00Z", "authoredDate": "2026-01-02T00:00:00Z"}],
            "committer": NAME, "files": [], "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN", "mergeCommit": None, **more}
        return self.pulls[number]

    def judge(self, body: str, number: int = 7, who: str = "OWNER", login: str = "rev", at: str = "2026-01-03T00:00:00Z") -> None:
        self.pulls[number]["comments"].append({"body": body, "authorAssociation": who, "author": {"login": login}, "createdAt": at})

    def closing(self, pull: dict) -> list[dict]:
        return [{"number": int(n), "repository": {"name": "shop", "owner": {"login": "acme"}}}
                for n in re.findall(r"(?m)^Closes #(\d+)", pull["body"])]

    def git(self, *args: str) -> str:
        return REAL_RUN(["git", "-C", str(self.bare), *args], check=True, capture_output=True, text=True).stdout.strip()

    def seen(self, pull: dict) -> dict:
        """The pull request as the host shows it; with a real repository, from its branch."""
        pull["closingIssuesReferences"] = self.closing(pull)
        if self.bare and pull["state"] == "OPEN":
            head = self.git("rev-parse", f"refs/heads/{pull['headRefName']}")
            rows = [x.split("\x1f") for x in self.git("log", "--format=%H%x1f%an%x1f%s%x1f%cI", f"main..{head}").splitlines()]
            pull.update(headRefOid=head, files=[{"path": x} for x in self.git("diff", "--name-only", f"main...{head}").splitlines()],
                        commits=[{"oid": sha, "authors": [{"name": who}], "messageHeadline": subject, "committedDate": when,
                                  "authoredDate": when} for sha, who, subject, when in reversed(rows)])
            self.behind = int(self.git("rev-list", "--count", f"{head}..main"))
        return {**pull, "changedFiles": len(pull["files"]), "additions": 1, "deletions": 0}

    def answer(self, args: list[str]) -> tuple[int, str, str]:
        kind, flags = " ".join(args[:2]), {}
        for at, x in enumerate(args):
            if x.startswith("--"):
                flags.setdefault(x, []).append(args[at + 1] if at + 1 < len(args) else "")
        self.said.append(kind)
        if kind in self.fails:
            return 1, "", self.fails[kind]
        if args[0] == "api":
            return self.api(args)
        if flags.get("--repo") != [REPO]:
            return 1, "", f"the stand-in knows {REPO} only: {args}"
        if kind == "issue view":
            issue = self.issues.get(int(args[2]))
            return (0, json.dumps(issue), "") if issue else (1, "", "GraphQL: Could not resolve to an issue")
        if kind == "pr list":
            return 0, json.dumps([self.seen(x) for x in self.pulls.values() if x["headRefName"] == flags["--head"][0]]), ""
        if kind == "pr view":
            pull = self.pulls.get(int(args[2]))
            return (0, json.dumps(self.seen(pull)), "") if pull else (1, "", "GraphQL: Could not resolve to a PullRequest")
        if kind == "pr checks":
            rows = self.required if "--required" in args else self.required + self.checks
            if not rows:
                return 1, "", f"no {'required ' if '--required' in args else ''}checks reported on the 'x' branch"
            return 0, json.dumps([{"name": n, "bucket": b, "state": b.upper()} for n, b in rows]), ""
        self.writes.append(args)
        if kind == "pr create":
            number = max([20, *self.pulls]) + 1
            self.pull(number, headRefName=flags["--head"][0], title=flags["--title"][0],
                      body=Path(flags["--body-file"][0]).read_text(), labels=[{"name": x} for x in flags.get("--label", [])])
            return 0, f"https://github.com/{REPO}/pull/{number}\n", ""
        pull = self.pulls[int(args[2])]
        if kind == "pr edit":
            names = [x["name"] for x in pull["labels"] if x["name"] not in flags.get("--remove-label", [])]
            pull.update(title=flags["--title"][0], body=Path(flags["--body-file"][0]).read_text(),
                        labels=[{"name": x} for x in [*names, *flags.get("--add-label", [])]])
            return 0, "", ""
        if kind == "pr merge":
            self.before_merge()
            head = self.seen(pull)["headRefOid"]
            if flags.get("--match-head-commit") != [head]:
                self.writes.pop()
                return 1, "", "GraphQL: Head branch was modified. Review and try the merge again."
            if "--rebase" not in args or "--delete-branch" not in args:
                return 1, "", "the stand-in merges by rebase and deletes the branch only"
            pull.update(state="MERGED", mergeCommit={"oid": "d" * 40})
            for ref in self.closing(pull):
                self.issues[ref["number"]]["state"] = "CLOSED"
            if self.bare:
                self.git("update-ref", "refs/heads/main", head)
                self.git("update-ref", "-d", f"refs/heads/{pull['headRefName']}")
            return 0, "", ""
        raise AssertionError(f"the stand-in does not know: gh {args}")

    def api(self, args: list[str]) -> tuple[int, str, str]:
        path = args[1]
        if path == "graphql":
            text = " ".join(args)
            issue = {"lastEditedAt": None, "timelineItems": {"nodes": []}} if "lastEditedAt" in text else {"projectItems": {"nodes": []}}
            return 0, json.dumps({"data": {"repository": {"issue": issue}}}), ""
        if path.endswith("/permission"):
            return 0, json.dumps(self.permission), ""
        if "/compare/" in path:
            return 0, json.dumps({"behind_by": self.behind}), ""
        if "/commits?" in path:
            pull = self.seen(self.pulls[int(re.search(r"/pulls/(\d+)/", path).group(1))])
            return 0, json.dumps([[{"sha": c["oid"], "commit": {"author": {"name": c["authors"][0]["name"]},
                                                                "committer": {"name": pull["committer"]}}} for c in pull["commits"]]]), ""
        return 0, json.dumps({"owner": {"type": "User", "login": "boss"}}), ""

    def run(self, command, *args, **options):
        if command[0] != "gh":
            return REAL_RUN(command, *args, **options)
        code, out, err = self.answer(list(command[1:]))
        return subprocess.CompletedProcess(command, code, out, err)


class Case(unittest.TestCase):
    host: Host

    def call(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch.object(subprocess, "run", self.host.run), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = work.calls.finish("work.py", work.main, list(args))
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue()

    def expect(self, code: int, words: str, *args: str) -> str:
        got, text = self.call(*args)
        self.assertEqual(got, code, text)
        self.assertIn(words, text)
        self.assertNotIn("Traceback", text)
        return text


class Merge(Case):
    def setUp(self) -> None:
        self.host = Host()
        self.pr = self.host.pull()
        self.host.judge(verdict(H))

    def refused(self, words: str, *more: str) -> str:
        text = self.expect(1, words, "merge", "7", "--repo", REPO, "--name", "Boss (CTO)", *more)
        self.assertRegex(text, rf"REFUSED [\w ]+: .*{re.escape(words)}")
        self.unmerged(text)
        return text

    def unmerged(self, text: str) -> None:
        self.assertEqual((self.host.writes, self.pr["state"] == "MERGED"), ([], False), text)

    def test_clean(self) -> None:
        text = self.expect(0, "ok merged", "merge", "7", "--repo", REPO, "--name", "Boss (CTO)")
        self.assertEqual(self.host.writes, [["pr", "merge", "7", "--repo", REPO, "--rebase", "--match-head-commit", H, "--delete-branch"]])
        for words in ("ok review", "ok issue", "ok checks", "ok branch", "ok closed: #12", f"Merged by Boss (CTO) at {H} after PASS.",
                      "## Gate", "REMINDER"):
            self.assertIn(words, text)

    def test_dry_run_merges_nothing(self) -> None:
        self.unmerged(self.expect(0, "Would merge PR #7", "merge", "7", "--repo", REPO, "--dry-run"))

    # the reviewed head: what pr_loop.py can-merge refuses
    def test_review(self) -> None:
        def body(text: str, **more):
            return lambda: (self.pr["comments"].clear(), self.host.judge(text, **more))
        cases = {
            "nobody has judged it": lambda: self.pr["comments"].clear(),
            "the newest judgment is on bbbbbbbb": body(verdict(OLD)),
            "the newest judgment on the head is 'FAIL'": body(verdict(H, "FAIL", tail=". Round 1 of 3.")),
            "the newest judgment on the head is 'Changes required'":
                body(f"Changes required by CTO (X). PR #7 at {H}. Round 1 of 3.\n\nCreated: X\n"),
            "an old 'Accepted by'": body(f"Accepted by CTO (X). PR #7 at {H}.\n\nCreated: X\n"),
            "this PR is stopped": lambda: self.host.judge(f"Stopped by CTO (X). PR #7 at {H}.\n\nCreated: X\n", at="2026-01-02T01:00:00Z"),
            "wrote this pull request": body(verdict(H, by=NAME)),
            "last line is not 'Created: <agent name>'": body(verdict(H).replace("Created:", "By:")),
            "Security": body(verdict(H, scan="## Notes\n- none\n")),
        }
        for words, change in cases.items():
            with self.subTest(words):
                self.setUp()
                change()
                self.refused(words)

    def test_a_pass_of_an_outsider_counts_for_nothing(self) -> None:
        self.pr["comments"].clear()
        self.host.judge(verdict(H), who="NONE")
        self.refused("nobody has judged it")
        self.setUp()
        self.host.permission = {"permission": "read", "role_name": "read", "user": {"permissions": {"push": False}}}
        self.refused("nobody has judged it")

    def test_money_path_on_the_pull_request_or_its_issue(self) -> None:
        for where in (self.pr, self.host.issues[12]):
            saved, where["labels"] = where["labels"], [{"name": "risk:money-path"}]
            self.refused("a person merges it")
            where["labels"] = saved

    # the issue: what issue_gate.py pr refuses
    def test_issue(self) -> None:
        issue = lambda: self.host.issues[12]  # noqa: E731
        cases = {
            "#12 is refused: it is closed": lambda: issue().update(state="CLOSED", stateReason="COMPLETED"),
            "it has the label 'wontfix'": lambda: issue().update(labels=[{"name": "wontfix"}]),
            "it links no issue": lambda: self.pr.update(body=self.pr["body"].replace("Closes #12\n", "")),
        }
        for words, change in cases.items():
            with self.subTest(words):
                self.setUp()
                change()
                self.refused(words)

    def test_issue_nobody_accepted(self) -> None:
        real = self.host.api
        self.host.api = lambda a: (0, json.dumps({"permission": "read", "role_name": "read"}), "") if "/writer/" in a[1] else real(a)
        text = self.refused("#12 is not approved")
        self.assertIn("ok review", text)  # every reason is printed, and this one stops it alone
        self.assertEqual(text.count("REFUSED"), 1)

    # the checks
    def test_checks(self) -> None:
        for bucket, words in (("pending", "test is still running"), ("fail", "test failed"), ("cancel", "test was cancelled"),
                              ("odd", "test answered 'odd'")):
            for kind in ("required", "checks"):
                with self.subTest(f"{kind} {bucket}"):
                    self.setUp()
                    setattr(self.host, kind, [("lint", "pass"), ("test", bucket)])
                    text = self.refused(words)
                    self.assertEqual(text.count("REFUSED"), 1)

    def test_a_check_that_is_not_required_does_not_hold_a_repository_that_requires_others(self) -> None:
        self.host.required, self.host.checks = [("test", "pass"), ("skipped", "skipping")], [("nightly", "fail")]
        self.expect(0, "2 required, all green", "merge", "7", "--repo", REPO)

    def test_no_checks_at_all(self) -> None:
        self.host.checks = []
        self.expect(0, "ok checks: no checks", "merge", "7", "--repo", REPO)

    def test_checks_that_cannot_be_read(self) -> None:
        self.host.fails["pr checks"] = "HTTP 502"
        self.unmerged(self.expect(2, "gh pr checks failed: HTTP 502", "merge", "7", "--repo", REPO))

    # the branch
    def test_branch(self) -> None:
        cases = {
            "it is a draft": {"isDraft": True}, "it is in conflict with main": {"mergeable": "CONFLICTING", "mergeStateStatus": "DIRTY"},
            "does not say whether it can be merged": {"mergeable": "UNKNOWN", "mergeStateStatus": "UNKNOWN"},
            "does not allow the merge (BLOCKED)": {"mergeStateStatus": "BLOCKED"},
            "does not allow the merge (UNKNOWN)": {"mergeStateStatus": "UNKNOWN"},
        }
        for words, change in cases.items():
            with self.subTest(words):
                self.setUp()
                self.pr.update(change)
                self.assertEqual(self.refused(words).count("REFUSED"), 1)
        self.setUp()
        self.host.behind = 2
        self.assertEqual(self.refused("2 commit(s) behind main").count("REFUSED"), 1)

    def test_not_open(self) -> None:
        self.pr["state"] = "CLOSED"
        self.refused("the PR is CLOSED")
        self.pr["state"] = "MERGED"
        self.expect(1, "the PR is MERGED", "merge", "7", "--repo", REPO)
        self.assertEqual(self.host.writes, [])

    # a head that moves
    def test_head_moves_while_the_gates_run(self) -> None:
        real = self.host.answer

        def answer(args):
            if args[:2] == ["pr", "checks"]:
                self.pr["headRefOid"] = NEW
            return real(args)
        self.host.answer = answer
        self.refused("the head moved to cccccccc while the gates ran")

    def test_head_moves_between_the_gates_and_the_merge(self) -> None:
        self.host.before_merge = lambda: self.pr.update(headRefOid=NEW)
        text = self.refused("the head moved to cccccccc after the gates passed aaaaaaaa")
        self.assertIn("pr merge", self.host.said)
        self.assertEqual(text.count("REFUSED"), 1)

    # what the host answers to the merge
    def test_the_merge_fails(self) -> None:
        self.host.fails["pr merge"] = "GraphQL: Base branch was modified"
        self.unmerged(self.expect(2, "PR #7 is OPEN, not merged: gh pr merge failed: GraphQL: Base branch was modified",
                                  "merge", "7", "--repo", REPO))

    def test_a_merge_that_did_not_happen_is_not_reported_as_one(self) -> None:
        real = self.host.answer
        self.host.answer = lambda a: (0, "queued", "") if a[:2] == ["pr", "merge"] else real(a)
        self.unmerged(self.expect(2, "PR #7 is OPEN, not merged", "merge", "7", "--repo", REPO))

    def test_merged_by_somebody_else_at_another_head(self) -> None:
        self.host.before_merge = lambda: self.pr.update(headRefOid=NEW, state="MERGED")
        self.expect(2, f"was merged at {NEW}, not at the checked head {H}", "merge", "7", "--repo", REPO)

    def test_an_issue_that_stays_open_is_said(self) -> None:
        real = self.host.answer

        def answer(args):
            out = real(args)
            self.host.issues[12]["state"] = "OPEN"
            return out
        self.host.answer = answer
        self.expect(2, "PR #7 is merged, but #12 is still open", "merge", "7", "--repo", REPO)

    def test_partial_work_keeps_its_issue_open(self) -> None:
        self.pr["body"] = self.pr["body"].replace("Closes", "Refs")
        self.expect(0, "not closed by this merge: #12", "merge", "7", "--repo", REPO)

    # playbook-quick
    def test_unreviewed(self) -> None:
        self.pr["comments"].clear()
        quick = lambda: self.host.issues[12].update(body="Pipeline: quick\n" + ISSUE)  # noqa: E731
        self.refused("has no 'Pipeline: quick' line", "--unreviewed", "--head", H)
        quick()
        self.refused("not the reported head", "--unreviewed", "--head", OLD)
        self.refused("40-character sha", "--unreviewed", "--head", "aaaaaaa")
        self.host.judge(verdict(H), who="NONE")
        self.refused("a judged PR is not a quick PR", "--unreviewed", "--head", H)
        self.pr["comments"].clear()
        self.pr["labels"] = [{"name": "risk:money-path"}]
        self.refused("a person merges it", "--unreviewed", "--head", H)
        self.pr["labels"] = []
        self.host.judge(f"Stopped by CTO (X). PR #7 at {OLD}.\n\nCreated: X\n")
        self.refused("this PR is stopped", "--unreviewed", "--head", H)
        self.pr["comments"].clear()
        self.host.required = [("test", "pending")]
        self.refused("test is still running", "--unreviewed", "--head", H)
        self.host.required = []
        self.expect(0, f"at {H} after checks.", "merge", "7", "--repo", REPO, "--unreviewed", "--head", H)

    # playbook-solo
    def test_self(self) -> None:
        own = ("--self", "--head", H)

        def go(words: str, change, head: str = H, name: str = NAME) -> None:
            with self.subTest(words):
                self.setUp()
                self.pr["comments"].clear()
                change()
                self.assertIn("REFUSED solo rules", self.expect(1, words, "merge", "7", "--repo", REPO, "--name", name, "--self", "--head", head))
                self.assertEqual(self.host.writes, [])
        go("not the checked head", lambda: None, head=OLD)
        go("40-character sha", lambda: None, head="main")
        go("the PR's text is signed by", lambda: None, name="Somebody (Developer)")
        go("not every commit is by", lambda: self.pr["commits"][0].update(authors=[{"name": OTHER}]))
        go("committed by", lambda: self.pr.update(committer=OTHER))
        go("does not hold the head", lambda: self.pr["commits"][0].update(oid=OLD))
        go("carries a judgment", lambda: self.host.judge(verdict(H), who="NONE"))
        go("carries a judgment", lambda: self.host.judge(f"Returned by CTO (X). PR #7 at {H}. Return 1 of 3.\n\nCreated: X\n"))
        go("this PR is stopped", lambda: self.host.judge(f"Stopped by CTO (X). PR #7 at {H}.\n\nCreated: X\n"))
        go("reviewed it on the host", lambda: self.pr.update(reviews=[{"state": "CHANGES_REQUESTED", "author": {"login": "x"}, "body": ""}]))
        go("a person merges it", lambda: self.pr.update(labels=[{"name": "risk:money-path"}]))
        go("a person merges it", lambda: self.host.issues[12].update(labels=[{"name": "risk:money-path"}]))
        go("the CTO/CEO merges a quick PR", lambda: self.host.issues[12].update(body="Pipeline: quick\n" + ISSUE))
        self.setUp()
        self.pr["comments"].clear()
        self.host.issues[12]["state"] = "CLOSED"
        self.refused_as_self("it is closed", *own)
        self.host.issues[12]["state"] = "OPEN"
        self.host.required = [("test", "fail")]
        self.refused_as_self("test failed", *own)
        self.host.required = []
        self.expect(0, "ok solo rules", "merge", "7", "--repo", REPO, "--name", NAME, *own)

    def refused_as_self(self, words: str, *own: str) -> None:
        self.unmerged(self.expect(1, words, "merge", "7", "--repo", REPO, "--name", NAME, *own))

    def test_wrong_calls(self) -> None:
        for more, words in ((("--unreviewed",), "needs --head"), (("--self",), "needs --head"), (("--head", H), "needs --head"),
                            (("--self", "--unreviewed", "--head", H), "not both"), (("--force",), "unrecognized arguments"),
                            (("--repo", "shop"), "is not <owner>/<name>"), (("--pr", "7"), "once")):
            text = self.expect(2, words, "merge", "7", "--repo", REPO, *more)
            self.assertIn("Right: ", text)
            self.assertEqual(len(text.splitlines()), 1, text)
        self.expect(2, "number is needed", "merge", "--repo", REPO)
        with mock.patch.dict(os.environ, {"AGENT_NAME": ""}):
            self.expect(2, "no agent name: pass --name", "merge", "7", "--repo", REPO, "--self", "--head", H)
        self.expect(2, "gh pr view failed: GraphQL: Could not resolve to a PullRequest", "merge", "9", "--repo", REPO)
        self.assertEqual(self.host.writes, [])


class Checkout(Case):
    """A clone whose origin is a bare repository here, though its configuration names the host's."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder)
        seed = cls.folder / "seed"
        cls.sh(cls.folder, "git", "init", "-q", "-b", "main", "seed")
        cls.commit(seed, "README.md", "docs: start", "Owner")
        cls.sh(cls.folder, "git", "clone", "-q", "--bare", "seed", "base.git")

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(dir=self.folder))
        self.bare, self.clone = self.root / "origin.git", self.root / "clone"
        shutil.copytree(self.folder / "base.git", self.bare)
        self.sh(self.root, "git", "init", "-q", "-b", "scratch", "clone")
        url = f"https://github.com/{REPO}.git"
        for key, value in (("user.name", "The Human"), ("user.email", "human@example.invalid"), ("remote.origin.url", url),
                           ("remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"), (f"url.{self.bare}.insteadOf", url)):
            self.sh(self.clone, "git", "config", key, value)
        self.sh(self.clone, "git", "fetch", "-q", "origin")
        self.sh(self.clone, "git", "switch", "-q", "-c", "work", "--no-track", "origin/main")
        self.host = Host(self.bare)
        self.text = self.root / "pr.md"
        self.text.write_text(BODY)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.clone)

    @staticmethod
    def sh(folder: Path, *command: str, **env: str) -> str:
        return REAL_RUN(command, cwd=folder, check=True, capture_output=True, text=True,
                        env={**os.environ, **env}).stdout.strip()

    @classmethod
    def commit(cls, folder: Path, path: str, subject: str, name: str = NAME, text: str = "x\n", by: str = "") -> str:
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
        cls.sh(folder, "git", "add", "-A")
        cls.sh(folder, "git", "commit", "-q", "-m", subject, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL="a@agents.invalid",
               GIT_COMMITTER_NAME=by or name, GIT_COMMITTER_EMAIL="a@agents.invalid")
        return cls.sh(folder, "git", "rev-parse", "HEAD")

    def branches(self) -> str:
        return self.sh(self.bare, "git", "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads")

    def current(self) -> str:
        return self.sh(self.clone, "git", "rev-parse", "--abbrev-ref", "HEAD")


class Start(Checkout):
    def test_branch_from_the_newest_main(self) -> None:
        newest = self.commit(self.folder / "seed", "later.txt", "docs: later", "Owner")
        self.sh(self.folder / "seed", "git", "push", "-q", str(self.bare), "main")
        self.assertIn("would create", self.expect(0, "api-03/cancel-open-order", "start", "12", "--dry-run"))
        self.assertEqual(self.current(), "work")
        text = self.expect(0, "ok branch: created api-03/cancel-open-order", "start", "12")
        self.assertEqual((self.current(), self.sh(self.clone, "git", "rev-parse", "HEAD")), ("api-03/cancel-open-order", newest))
        for words in ("Owned files:\n- `src/`", "Done when:\n- `pytest -q`", "Labels: enhancement, backend, medium", "ok issue: #12"):
            self.assertIn(words, text)
        self.expect(0, "on api-03/cancel-open-order already", "start", "12")
        self.assertNotIn("api-03", self.branches())

    def test_names(self) -> None:
        for title, labels, slug, wanted in (
                ("Cancel an open order", ("bug",), None, "fix/12-cancel-open-order"), ("feat: Ünïcode & more!", (), None, "feat/12-unicode-more"),
                ("API-03: anything", (), "Two Words", "api-03/two-words"), ("API-03: anything", (), "two-words", "api-03/two-words")):
            with self.subTest(title):
                self.host.issues[12].update(title=title, labels=[{"name": x} for x in labels])
                self.expect(0, f"would create {wanted} ", "start", "12", "--dry-run", *(["--slug", slug] if slug else []))

    def test_nothing_is_made(self) -> None:
        def go(words: str, *more: str) -> None:
            self.expect(1, words, "start", "12", *more)
            self.assertEqual(self.current(), "work")
            self.assertNotIn("/", self.sh(self.clone, "git", "for-each-ref", "--format=%(refname:short)", "refs/heads").replace("api-03/taken", ""))
        self.host.permission = {"permission": "read", "role_name": "read"}
        go("REFUSED issue: #12 is not approved")
        self.host.permission = Host().permission
        self.host.issues[12]["state"] = "CLOSED"
        go("REFUSED issue: #12 is refused: it is closed")
        self.host.issues[12].update(state="OPEN", title="Cancel an order", labels=[])
        go("no ID in its title and no type label")
        self.host.issues[12]["title"] = "API-03: 日本語"
        go("give --slug <words>")
        go("slug of 1 to 6 words", "--slug", "a b c d e f g")
        self.sh(self.clone, "git", "push", "-q", "origin", "HEAD:refs/heads/api-03/taken")
        go("somebody works on it", "--slug", "taken")
        self.sh(self.clone, "git", "branch", "api-03/taken")
        go("exists in this clone", "--slug", "taken")

    def test_an_issue_without_owned_files_is_said(self) -> None:
        self.host.issues[12]["body"] = "Please add it.\n"
        text = self.expect(0, "the issue has no 'Owned files'", "start", "12")
        self.assertIn("the issue has no 'Done when'", text)

    def test_wrong_calls(self) -> None:
        self.expect(2, "is not this checkout's origin", "start", "12", "--repo", "acme/other")
        self.expect(2, "gh issue view failed", "start", "99")
        self.sh(self.clone, "git", "config", "remote.origin.url", str(self.bare))
        self.expect(2, "Give --repo <owner>/<name>", "start", "12")


class Submit(Checkout):
    TITLE = "feat(api-03): add the cancel route"

    def setUp(self) -> None:
        super().setUp()
        self.sh(self.clone, "git", "switch", "-q", "-c", "api-03/cancel-open-order")
        self.head = self.commit(self.clone, "src/cancel.py", self.TITLE)
        self.before = self.branches()

    def submit(self, code: int, words: str, *more: str, title: str = TITLE) -> str:
        return self.expect(code, words, "submit", "12", "--title", title, "--body-file", str(self.text), "--name", NAME, *more)

    def refused(self, words: str, *more: str, **named) -> str:
        text = self.submit(1, words, *more, **named)
        self.assertRegex(text, rf"REFUSED [\w ]+: .*{re.escape(words)}")
        self.assertEqual((self.branches(), self.host.writes), (self.before, []), text)
        self.assertIn("nothing was pushed", text)
        return text

    def test_first_and_second_run(self) -> None:
        text = self.submit(0, "ok live: opened with its labels")
        self.assertIn(f"PR #21 https://github.com/{REPO}/pull/21\nHead: {self.head}", text)
        self.assertIn(f"api-03/cancel-open-order {self.head}", self.branches())
        pull = self.host.pulls[21]
        self.assertEqual([x["name"] for x in pull["labels"]], ["enhancement", "backend", "medium"])
        self.assertTrue(pull["body"].endswith(f"\nCreated: {NAME}\n") and self.text.read_text() == pull["body"])
        # a fix that rewrites the branch, a new title, text and label: the same pull request
        (self.clone / "src/cancel.py").write_text("y\n")
        self.sh(self.clone, "git", "commit", "-q", "-a", "--amend", "--no-edit", GIT_COMMITTER_NAME=NAME, GIT_COMMITTER_EMAIL="a@agents.invalid")
        head = self.sh(self.clone, "git", "rev-parse", "HEAD")
        self.text.write_text(self.text.read_text().replace("Cancel only.", "Cancel and refund."))
        self.host.issues[12]["labels"] = [{"name": x} for x in ("bug", "backend", "medium", "risk:standard")]
        pull["labels"].append({"name": "risk:money-path"})
        text = self.submit(0, "ok live: updated", title="fix(api-03): cancel once")
        self.assertIn(f"PR #21 https://github.com/{REPO}/pull/21\nHead: {head}", text)
        self.assertEqual((list(self.host.pulls), pull["title"]), ([21], "fix(api-03): cancel once"))
        self.assertIn("Cancel and refund.", pull["body"])
        self.assertEqual({x["name"] for x in pull["labels"]}, {"bug", "backend", "medium", "risk:standard", "risk:money-path"},
                         "a type the issue lost goes, a risk label never does")
        self.assertIn(f"api-03/cancel-open-order {head}", self.branches())

    def test_dry_run_writes_nothing(self) -> None:
        self.submit(0, "would push", "--dry-run")
        self.assertEqual((self.branches(), self.host.writes, self.text.read_text()), (self.before, [], BODY))

    def test_who_wrote_the_commits(self) -> None:
        self.commit(self.clone, "src/b.py", self.TITLE, OTHER)
        self.assertIn("author is 'Check (Reviewer)'", self.refused("not 'Builder (Developer)'"))
        self.submit(0, "ok live", "--also-author", OTHER)

    def test_who_committed_them(self) -> None:
        self.commit(self.clone, "src/b.py", self.TITLE, by="The Human")
        self.refused("committer is 'The Human'")

    def test_no_commit(self) -> None:
        self.sh(self.clone, "git", "reset", "-q", "--hard", "origin/main")
        self.refused("no commit beyond origin/main")

    def test_a_text_somebody_else_signed(self) -> None:
        self.text.write_text(BODY + f"\nCreated: {OTHER}\n")
        self.refused("already signed by 'Check (Reviewer)'")

    def test_each_finding_of_the_lint(self) -> None:
        """One case per finding: the words, then what makes it."""
        def text(old: str, new: str):
            return lambda: self.text.write_text(BODY.replace(old, new))

        def branch(name: str):
            return lambda: self.sh(self.clone, "git", "branch", "-q", "-m", name)
        add = lambda *a, **k: (lambda: self.commit(self.clone, *a, **k))  # noqa: E731
        cases = [
            ("is not <id>/<slug>", branch("cancel-order"), {}), ("is not the ID of issue #12", branch("api-04/cancel"), {}),
            ("names issue #13, not #12", branch("feat/13-cancel"), {}), ("is not '<type>(<id>): <summary>'", None, {"title": "Add cancel"}),
            ("is not '<type>(<id>): <summary>'", None, {"title": "feat: add cancel"}),
            ("differs from the title scope 'api-04'", None, {"title": "feat(api-04): add cancel"}),
            ("summary ends with a period", None, {"title": "feat(api-03): add cancel."}),
            ("(max 72)", None, {"title": "feat(api-03): " + "x" * 73}),
            ("Closes #", text("Closes #12\n", ""), {}), ("does not link its issue", text("#12", "#13"), {}),
            ("Blast radius", text("## Blast radius\nOpen orders.\n", ""), {}), ("Verification", text("**Unit tests:** `pytest -q`", "tests"), {}),
            ("Generated", text("Cancel only.", "Cancel only.\n\nGenerated with [X](https://x.test)"), {}),
            ("outside the card's scope", add("docs/a.md", TITLE := self.TITLE), {}),
            ("generated or secret-looking file", add("src/.env", TITLE), {}),
            ("diff is 402 changed lines", add("src/big.py", TITLE, text="x\n" * 401), {}),
            ("is not '<type>(<id>): <summary>'", add("src/b.py", "wip"), {}),
        ]
        for number, (words, change, named) in enumerate(cases):
            with self.subTest(words, number=number):
                self.setUp()
                if change:
                    change()
                self.assertIn("REFUSED lint", self.refused(words, **named))

    def test_a_fix_after_a_refusal(self) -> None:
        self.commit(self.clone, "docs/a.md", self.TITLE)
        self.refused("docs/a.md: outside the card's scope (src/)")
        self.submit(0, "ok live: opened", "--allow", "docs/*.md")

    def test_large(self) -> None:
        self.commit(self.clone, "src/big.py", self.TITLE, text="x\n" * 401)
        self.assertIn("--add-label size:large", self.refused("diff is 402 changed lines"))
        self.host.issues[12]["labels"].append({"name": "size:large"})
        self.submit(0, "ok live")

    def test_an_issue_without_an_id_or_owned_files(self) -> None:
        self.host.issues[12].update(title="Cancel an open order", body="Please.\n")
        self.sh(self.clone, "git", "branch", "-q", "-m", "feat/12-cancel-open-order")
        self.sh(self.clone, "git", "commit", "-q", "--amend", "-m", "feat: cancel", GIT_COMMITTER_NAME=NAME, GIT_COMMITTER_EMAIL="a@agents.invalid")
        self.submit(0, "NOTE #12 has no 'Owned files' with paths", title="feat(orders): add the cancel route")

    def test_a_live_pull_request_without_the_labels(self) -> None:
        real = self.host.answer
        self.host.answer = lambda a: real([x for i, x in enumerate(a) if x != "--label" and a[i - 1] != "--label"])
        self.submit(1, "REFUSED live: the pull request lacks the labels of issue #12: enhancement, backend, medium")

    def test_never_over_the_work_of_others(self) -> None:
        self.submit(0, "ok live")
        there = self.root / "there"
        self.sh(self.root, "git", "clone", "-q", "-b", "api-03/cancel-open-order", str(self.bare), str(there))
        foreign = self.commit(there, "src/theirs.py", self.TITLE, OTHER)
        self.sh(there, "git", "push", "-q")
        self.host.writes.clear()
        self.before = self.branches()
        self.assertIn(foreign, self.before)
        self.commit(self.clone, "src/mine.py", self.TITLE)
        self.refused("has commits of others that you do not have")

    def test_a_push_between_the_look_and_the_push(self) -> None:
        self.submit(0, "ok live")
        self.commit(self.clone, "src/mine.py", self.TITLE)
        there = self.root / "there"
        self.sh(self.root, "git", "clone", "-q", "-b", "api-03/cancel-open-order", str(self.bare), str(there))
        real, foreign = work.overwritten, []

        def late(*args):
            answer = real(*args)
            foreign.append(self.commit(there, "src/theirs.py", self.TITLE, OTHER))
            self.sh(there, "git", "push", "-q")
            return answer
        with mock.patch.object(work, "overwritten", late):
            self.submit(2, "git push failed")
        self.assertIn(foreign[0], self.branches())

    def test_a_head_that_is_merged_already(self) -> None:
        self.host.pull(9, self.head, state="MERGED")
        self.refused("this head is merged already")

    def test_wrong_calls(self) -> None:
        self.expect(2, "--title", "submit", "12", "--body-file", str(self.text))
        self.expect(2, "--body-file", "submit", "12", "--title", self.TITLE)
        self.expect(2, "gone.md: No such file", "submit", "12", "--title", self.TITLE, "--body-file", "gone.md", "--name", NAME)
        self.expect(2, "is the git user of this machine", "submit", "12", "--title", "x", "--body-file", str(self.text), "--name", "The Human")
        self.host.fails["pr create"] = "GraphQL: No commits between main and x"
        self.submit(2, "gh pr create failed: GraphQL: No commits")

    def test_the_same_answer_wherever_it_is_asked(self) -> None:
        """pr_lint.py local, pr_lint.py pr and package_lint.py pr find what submit finds."""
        self.text.write_text(BODY + f"\nCreated: {NAME}\n")

        def ask(script, *args: str) -> set[str]:
            out = io.StringIO()
            with mock.patch.object(subprocess, "run", self.host.run), contextlib.redirect_stdout(out), \
                    mock.patch.dict(os.environ, {"AGENT_NAME": NAME}):
                script.main(list(args))
            return {x.removeprefix("PROBLEM ") for x in out.getvalue().splitlines() if "is not '<type>" in x}
        title = "Add cancel"
        said = {x.removeprefix("REFUSED lint: ") for x in self.refused("is not '<type>", title=title).splitlines() if "REFUSED lint" in x}
        local = ask(work.pr_lint, "local", "--title", title, "--body-file", str(self.text), "--issue", "12", "--repo", REPO)
        names = ask(work.package_lint, "pr", "--branch", "api-03/cancel-open-order", "--title", title, "--body-file", str(self.text))
        self.sh(self.clone, "git", "push", "-q", "origin", "HEAD")
        self.host.pull(9, title=title, labels=self.host.issues[12]["labels"])
        live = ask(work.pr_lint, "pr", "9", "--repo", REPO, "--issue", "12")
        self.assertTrue(said and said == local == names == live, (said, local, names, live))


class Whole(Checkout):
    def test_from_the_issue_to_the_merge(self) -> None:
        self.expect(0, "ok branch: created", "start", "12")
        head = self.commit(self.clone, "src/cancel.py", Submit.TITLE)
        self.expect(0, "ok live", "submit", "12", "--title", Submit.TITLE, "--body-file", str(self.text), "--name", NAME)
        self.expect(1, "nobody has judged it", "merge", "21")
        self.host.judge(verdict(head), 21)
        self.expect(0, "ok closed: #12", "merge", "21", "--name", "Boss (CTO)")
        self.assertEqual(self.branches(), f"main {head}")


class Remove(Checkout):
    """pr_loop.py can-remove without a pull request."""

    def ask(self, code: int, words: str) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            got = work.pr_loop.main(["can-remove", "--worktree", str(self.clone)])
        self.assertEqual(got, code, out.getvalue())
        self.assertIn(words, out.getvalue())

    def test_never_pushed(self) -> None:
        self.ask(0, "safe to remove")
        (self.clone / "new.txt").write_text("x")
        self.ask(1, "uncommitted or untracked")
        head = self.commit(self.clone, "new.txt", "docs: new")
        self.ask(1, "not fully pushed")
        self.sh(self.clone, "git", "push", "-q", "origin", f"{head}:refs/heads/main")
        self.ask(0, "safe to remove")

    def test_a_half_done_rebase_loses_work(self) -> None:
        self.commit(self.clone, "README.md", "docs: mine", text="mine\n")
        other = self.sh(self.clone, "git", "commit-tree", "origin/main^{tree}", "-p", "origin/main", "-m", "x",
                        GIT_AUTHOR_NAME="x", GIT_AUTHOR_EMAIL="x", GIT_COMMITTER_NAME="x", GIT_COMMITTER_EMAIL="x")
        self.sh(self.clone, "git", "push", "-q", "origin", f"{other}:refs/heads/main")
        self.sh(self.clone, "git", "fetch", "-q", "origin")
        self.sh(self.clone, "git", "-c", "sequence.editor=sed -i 1ibreak", "rebase", "-q", "-i", "origin/main",
                GIT_COMMITTER_NAME="x", GIT_COMMITTER_EMAIL="x")
        self.assertEqual(self.sh(self.clone, "git", "rev-parse", "HEAD"), other)
        self.ask(1, "not fully pushed")


class Delegate(Case):
    BRIEF = (SKILLS / "bot-orchestration" / "assets" / "example" / "agent-brief.md").read_text()
    REPORT = BRIEF.replace("Deliver: open the PR", "Deliver: report only")
    TABLE = ("| Role or difficulty | Harness | Model | Reasoning effort |\n|---|---|---|---|\n"
             "| medium | example-harness | example-model | high |\n")
    CODING = "Row: coding\nRun on: harness harness-a, model model-a, reasoning effort max"
    OWNER = "Ask the owner"

    def setUp(self) -> None:
        self.host = Host()
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.brief, self.table, orca = self.folder / "brief.md", self.folder / "table.md", self.folder / "orca-ide"
        self.table.write_text(self.TABLE)
        self.started = self.folder / "started"
        orca.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" >>"{self.started}"\n')
        orca.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("ORCA_") and k not in ("AGENT_TEMPLATES", "TERM_PROGRAM")}
        patch = mock.patch.dict(os.environ, {**env, "AGENT_TABLE": str(self.table), "PATH": f"{self.folder}:{os.environ['PATH']}"}, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def go(self, code: int, words: str, text: str, *more: str) -> str:
        self.brief.write_text(text)
        return self.expect(code, words, "delegate", "--brief", str(self.brief), *more)

    def test_a_good_brief_starts_one_worker(self) -> None:
        self.go(0, "ok row: medium", self.BRIEF, "--dry-run")
        self.assertFalse(self.started.exists())
        self.go(0, "ok brief", self.BRIEF, "--repo-selector", "id:r", "--worktree-name", "ord-02")
        self.assertEqual(self.started.read_text().split(), [
            "orchestration", "worker-start", "--spec-file", str(self.brief), "--agent", "example-harness", "--model", "example-model",
            "--effort", "high", "--worktree", "new-child", "--repo", "id:r", "--name", "ord-02", "--json"])

    def test_on_another_computer(self) -> None:
        there = ("--on", "build box", "--repo-selector", "id:r", "--worktree-name", "ord-02")
        plan = self.go(0, "ok computer: build box", self.BRIEF, *there, "--dry-run")
        self.assertIn("--effort high --on 'build box' --worktree new-child --repo id:r --name ord-02 --json", plan)
        self.assertFalse(self.started.exists())
        self.go(0, "ok row: medium", self.BRIEF, *there)
        self.assertEqual(self.started.read_text().splitlines(), [
            "orchestration", "worker-start", "--spec-file", str(self.brief), "--agent", "example-harness", "--model", "example-model",
            "--effort", "high", "--on", "build box", "--worktree", "new-child", "--repo", "id:r", "--name", "ord-02", "--json"])
        self.go(0, "ok computer: box", self.BRIEF, "--on", "box", "--worktree", "path:/work/ord-02")
        self.assertEqual(self.started.read_text().splitlines()[-5:], ["--on", "box", "--worktree", "path:/work/ord-02", "--json"])

    def test_another_computer_is_refused(self) -> None:
        for words, text, more in (
                ("leave --worktree out", self.BRIEF, ("--on", "box", "--worktree", "current", "--repo-selector", "id:r")),
                ("leave --worktree out", self.BRIEF, ("--on", "box", "--worktree", "active")),
                ("orca-ide repo list --environment 'build box'", self.BRIEF, ("--on", "build box")),
                ("needs --repo-selector id:<id>", self.BRIEF, ("--on", "box", "--worktree", "new-top-level", "--repo-selector", "")),
                ("--on is empty", self.BRIEF, ("--on", "", "--repo-selector", "id:r")),
                ("REFUSED brief: ", "", ("--on", "box", "--repo-selector", "id:r")),
                ("REFUSED row: ", self.BRIEF.replace("Row: medium", "Row: hard"), ("--on", "box", "--repo-selector", "id:r"))):
            for dry in ((), ("--dry-run",)):
                with self.subTest(more=more, dry=dry):
                    out = self.go(1, words, text, *more, *dry)
                    self.assertIn("no worker was started", out)
                    self.assertNotIn(self.OWNER, out if text == self.BRIEF else "")
        self.assertFalse(self.started.exists())

    def test_nothing_is_started(self) -> None:
        for words, text in (("REFUSED brief: ", self.BRIEF.replace("Never merge", "Merge it when green")), ("REFUSED brief: ", ""),
                            ("REFUSED row: ", self.BRIEF.replace("Row: medium", "Row: hard")),
                            ("REFUSED row: ", self.BRIEF.replace("model example-model", "model another"))):
            with self.subTest(text[:40]):
                self.assertIn("no worker was started", self.go(1, words, text))
        self.expect(2, "No such file", "delegate", "--brief", str(self.folder / "gone.md"))
        self.assertFalse(self.started.exists())

    def on(self, row: str, values: str, text: str | None = None) -> str:
        """The brief with another Row and Run on line."""
        return re.sub(r"(?m)^Row: .*\nRun on: .*$", f"Row: {row}\nRun on: {values}", text or self.BRIEF)

    def starts(self, words: str, text: str) -> list[str]:
        """Exactly one worker starts: its harness, model and effort."""
        self.started.unlink(missing_ok=True)
        self.go(0, words, text)
        said = self.started.read_text().split("\n")
        self.assertEqual(said.count("worker-start"), 1)
        return [said[said.index(x) + 1] for x in ("--agent", "--model", "--effort") if x in said]

    def test_a_table_like_a_real_one(self) -> None:
        """A row of the team's own starts, and a broken one stops only itself."""
        self.table.write_text(self.TABLE + "| coding | harness-a | model-a | max |\n| Night research (loop) | harness-b | model-b | none |\n"
                              "| data desk | harness-b | | high |\n\n- Agents that write code run on `model-z`, effort low.\n")
        self.assertEqual(self.starts("ok row: Night research (loop)", self.on("night research (loop)", "harness harness-b, model model-b, "
                                                                              "reasoning effort none")), ["harness-b", "model-b"])
        self.assertEqual(self.starts("ok row: medium", self.REPORT), ["example-harness", "example-model", "high"])
        self.started.unlink()
        self.assertIn(self.OWNER, self.go(1, "'data desk' has no model", self.on("data desk", "harness harness-b")))
        self.assertIn(self.OWNER, self.go(1, "its rows are medium, coding, Night research (loop), data desk", self.on("nite research", "x")))
        self.assertFalse(self.started.exists())

    def test_an_agent_that_changes_files_runs_on_the_row_coding(self) -> None:
        self.assertEqual(self.starts("ok row: medium", self.BRIEF), ["example-harness", "example-model", "high"], "a table without it")
        self.started.unlink()
        self.table.write_text(self.TABLE + "| coding | harness-a | model-a | max |\n")
        for text in (self.BRIEF, self.BRIEF.replace("open the PR", "commit only"), self.BRIEF.replace("Row: medium", "Row: hard")):
            out = self.go(1, f"\n{self.CODING}\n", text)
            self.assertIn("'Deliver: report only'", out)
            self.assertNotIn(self.OWNER, out)
        self.assertFalse(self.started.exists())
        self.assertEqual(self.starts("ok row: coding", self.BRIEF.replace("\n".join(self.BRIEF.splitlines()[2:4]), self.CODING)),
                         ["harness-a", "model-a", "max"])
        self.started.unlink()
        self.table.write_text(self.TABLE + "| coding | harness-a | | max |\n")
        self.assertIn(self.OWNER, self.go(1, "'coding' has no model", self.BRIEF))
        self.assertFalse(self.started.exists(), "the rating is no substitute")

    def test_a_row_that_is_commented_out(self) -> None:
        old, new = "<!--\n| coding | harness-a | old-model | low |\n-->\n", "| coding | harness-a | model-a | max |\n"
        coding = re.sub(r"(?m)^Row: .*\nRun on: .*$", self.CODING, self.BRIEF)
        self.table.write_text(self.TABLE + old)
        self.assertEqual(self.starts("ok row: medium", self.BRIEF), ["example-harness", "example-model", "high"])
        for rows in (old + new, new + old):
            self.table.write_text(self.TABLE + rows)
            self.assertEqual(self.starts("ok row: coding", coding), ["harness-a", "model-a", "max"])

    def test_who_can_correct_the_stop(self) -> None:
        self.assertNotIn(self.OWNER, self.go(1, "reasoning effort high", self.BRIEF.replace("model example-model", "model another")))
        self.assertIn(self.OWNER, self.go(1, "its rows are medium", self.BRIEF.replace("Row: medium", "Row: hard")))
        self.table.unlink()
        self.assertIn(self.OWNER, self.go(1, "there is no agent table", self.BRIEF))


class Command(unittest.TestCase):
    """As a process: exit codes, one line, no traceback."""

    def test_calls(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            gh = Path(folder, "gh")
            gh.write_text("#!/bin/sh\necho 'error connecting to the host' >&2\nexit 1\n")
            gh.chmod(0o755)
            for args, code, words in ((["--help"], 0, "merge"), ([], 2, "Right: "), (["merge"], 2, "number is needed"),
                                      (["merge", "x"], 2, "invalid int value"), (["start", "1", "--repo", REPO], 2, "not a git repository"),
                                      (["merge", "1", "--repo", REPO], 2, "gh pr view failed: error connecting to the host")):
                done = REAL_RUN([sys.executable, str(SCRIPTS / "work.py"), *args], cwd=folder, capture_output=True, text=True,
                                env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}"})
                self.assertEqual(done.returncode, code, done.stderr)
                self.assertIn(words, done.stdout + done.stderr)
                self.assertLessEqual(len(done.stderr.splitlines()), 1, done.stderr)


def side_by_side() -> int:
    """Each class in a process of its own: most of the time is git waiting for the disk."""
    parts = [x.__name__ for x in (Merge, Start, Submit, Whole, Remove, Delegate, Command)]
    running = [subprocess.Popen([sys.executable, __file__, str(SKILLS), x], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
               for x in parts]
    failed, count = [], 0
    for part, process in zip(parts, running):
        text = process.communicate()[0]
        count += int((re.findall(r"(?m)^Ran (\d+) test", text) or ["0"])[0])
        if process.returncode:
            failed.append(part)
            print(text)
    print(f"work command: {count} tests, {'failed: ' + ', '.join(failed) if failed else 'all passed'}")
    return 1 if failed else 0


if __name__ == "__main__":
    unittest.main() if len(sys.argv) > 1 else sys.exit(side_by_side())
