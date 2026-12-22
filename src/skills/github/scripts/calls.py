#!/usr/bin/env python3
"""Shared by the scripts beside it: run a tool, read a file, take the options, and name the cause in one line.

A wrong call and a tool that failed end the same way in every script: one line on stderr with the cause (what `gh`
or `git` said, the missing file, the missing option and the right call) and exit 2, never a traceback. Not a command
of its own. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable

REPO_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
# <scheme>://host/owner/name(.git) or [user@]host:owner/name(.git); a path on this machine names no repository
REMOTE_RE = re.compile(r"(?:[a-z][a-z0-9+]*://[^/]+/|(?:[^/@:\s]+@)?[^/:\s]+:(?!/))(?:.*/)?([^/:]+/[^/]+?)(?:\.git)?/?")


class CallError(Exception):
    """The call is wrong or a tool failed. Its text is one line: the cause."""


class ToolFailed(CallError):
    """gh or git did not answer; nothing was learned from it."""


def one_line(text: str, limit: int = 400) -> str:
    joined = "; ".join(x.strip() for x in (text or "").splitlines() if x.strip())
    return joined if len(joined) <= limit else joined[:limit - 1] + "…"


class Parser(argparse.ArgumentParser):
    """Says what is wrong with the options and shows the right call, in one line."""

    def __init__(self, *args, call: str = "", **options) -> None:
        super().__init__(*args, **options)
        self.call = call

    def error(self, message: str):
        self.exit(2, f"{self.prog}: {one_line(message)}. {'Right: ' + self.call if self.call else 'See --help'}\n")


def repo_name(value: str) -> str:
    """The type of every --repo."""
    if not REPO_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(f"{value!r} is not <owner>/<name>")
    return value


def finish(name: str, main: Callable[[list[str]], int], argv: list[str]) -> int:
    """Run main; a CallError, or an answer that is not what it should be, is one line and exit 2."""
    try:
        return main(argv)
    except CallError as error:
        cause = str(error)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, OSError, subprocess.SubprocessError) as error:
        cause = f"an answer it needs could not be read ({type(error).__name__}: {one_line(str(error))})"
    print(f"{name}: {cause}", file=sys.stderr)
    return 2


def read_text(path: str, option: str = "--body-file") -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        why = error.strerror if isinstance(error, OSError) and error.strerror else "it is not UTF-8 text"
        raise CallError(f"{option} {path}: {why}") from None


def tool(*command: str, cwd: str | None = None) -> subprocess.CompletedProcess:
    """The finished process, whatever its exit code; a tool that is not there is a ToolFailed."""
    if cwd is not None and not Path(cwd).is_dir():
        raise CallError(f"{cwd}: no such folder")
    try:
        return subprocess.run(list(command), capture_output=True, text=True, cwd=cwd)
    except OSError as error:
        raise ToolFailed(f"{command[0]} cannot be run: {error.strerror or error}") from None


def said(command: tuple[str, ...], done: subprocess.CompletedProcess) -> str:
    """'gh pr view failed: <what it said>'."""
    what = " ".join(x for x in command[:3] if not x.startswith("-"))
    return f"{what} failed: {one_line(done.stderr) or one_line(done.stdout) or f'exit {done.returncode}, no message'}"


def run(*command: str, cwd: str | None = None) -> str:
    done = tool(*command, cwd=cwd)
    if done.returncode:
        raise ToolFailed(said(command, done))
    return done.stdout


def gh(*args: str) -> str:
    return run("gh", *args)


def gh_json(*args: str):
    answer = gh(*args)
    try:
        return json.loads(answer)
    except ValueError:
        raise ToolFailed(f"gh {' '.join(args[:2])} answered something that is not JSON: {one_line(answer, 120)!r}") from None


def origin_repo(cwd: str | None = None) -> str:
    """<owner>/<name> of the checkout's origin as its configuration writes it, or ''."""
    match = REMOTE_RE.fullmatch(tool("git", "config", "--get", "remote.origin.url", cwd=cwd).stdout.strip())
    return match.group(1) if match and REPO_RE.fullmatch(match.group(1)) else ""


def repo_or_origin(given: str | None, cwd: str | None = None) -> str:
    repo = given or origin_repo(cwd)
    if not repo:
        raise CallError("no repository: this folder's origin does not name one. Give --repo <owner>/<name>")
    return repo
