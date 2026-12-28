#!/usr/bin/env python3
"""Check the rules of risky logic against the real code, and print one short report. It reports; it blocks nothing.

    @PLUGIN@-logic-gate setup                         put the pinned Lean, everystate and TLC into the per-user cache, once
    @PLUGIN@-logic-gate setup --check                 only say what is there and what is missing
    @PLUGIN@-logic-gate run                           the quick set: property tests, Lean, shared cases, small TLA+ model, runs
    @PLUGIN@-logic-gate run --full                    also the large TLA+ model, TLC's word on both, every planted fault, a second
                                                 kernel check
    @PLUGIN@-logic-gate run --rule PAY-R1 --kind property     only this rule, only this kind (each may be repeated)
    @PLUGIN@-logic-gate run --base <ref>              compare the rules with <ref> (default: the merge base with origin/main)
    @PLUGIN@-logic-gate run --seed 7                  repeat the shared cases of an earlier run (default: a fresh seed)
    @PLUGIN@-logic-gate run --full --there            the same run on another computer of the team's list, else here
    @PLUGIN@-logic-gate run --full --again            only when you doubt the run that passed for these files; never to accept work
    @PLUGIN@-logic-gate save                          write the answers of the proved model and the accepted runs into the project
    @PLUGIN@-logic-gate changed [--base <ref>]        which covered files a diff touches; none: it needs no gate
    @PLUGIN@-logic-gate check                         read the manifest only
    @PLUGIN@-logic-gate --self-test                   every safeguard refuses what it must (needs no Lean and no Java)

Where the command is not installed: python3 <this folder>/logic_gate.py ... with the same words.

--manifest <file> names the manifest (default ./logic.json; its fields: references/manifest.md). --root <dir> is the
folder to copy (default: the git repository around the manifest, else the manifest's folder).

IT RUNS THE COMMANDS THE MANIFEST NAMES. On a pull request that is the author's code: check that it is safe to run first.
Everything runs in one copy of the project under the cache, never in your checkout, so planted faults and damaged runs
cannot leave a trace there; only `save` writes into it: the saved answers and runs that the manifest names, and only when
code and model agree. The report goes to stdout; progress, the place of the logs and the checkers' warnings to stderr.
What a manifest of the project names by path in another repository (`../library`) is copied too, to the same place beside it,
and the report names its commit. The build-slot skill, installed beside this one, finds it. A planted fault never goes into it.

TLA+ has two checkers. everystate, a native program, does every check of every run. TLC, the reference, which needs Java,
runs only in `run --full`, and only on what everystate passed: the small world, the large world and each recorded run. Where
they differ, TLC is right.

Up to six checks run at once. A further suite or build starts beside another only while all work waited less than 25% of the last minute
for a processor, and 30 seconds after the last such start, as `@PLUGIN@-build-slot` has it for one more build. With --there the cgroup
counts in which the builds run there. The runs of the TLA+ checkers are short, and the first failure ends the tests of a planted fault,
so these do not wait for that. macOS does not say it.

A time limit does not count what other work takes from a check, such as a build that began later: of the time between two looks only the
share counts in which its threads ran, of all in which they wanted to (Linux). A check that sleeps or hangs is held back by nobody, so
that counts in full. On the clock a check ends after four times its limit. When one ends so, a line on stderr says how long it took.

Where all jobs of the user share a memory limit (the build-slot skill), one more starts only while
2 GB of it are free for it, and 2 for each that began in the last minute; 1 for a run of a TLA+ checker. One always runs. A check that
waits loses nothing of its time limit. One that is ended because that memory was full, or that fails while another job is ended
for it, runs once more, alone.

A planted fault costs few test runs: its tests run only in the suites that hold them, first the one that noticed this fault the last
time (<cache>/noticed.json, for all worktrees), and the others only when that one misses it. A run of one test leaves out the files that do
not hold it; pytest stops at the first failure, in one process when the test has few cases. Without an answer the command runs as it is.
As soon as each rule that a run could tell about has a failed test, that run ends with all that it started, or does not start: it is no
answer and no failure, and the last line of its log says so.

--there needs the build-slot skill, which knows the computers and sends the files. This program goes along, and so does what
git says: the list of files, the head, what changed since the base. So nothing but the tools has to be there (`setup`, once,
as the user of the builds). Its copy of the project lies in the copy that `@PLUGIN@-build-slot --there` clears when another
worktree comes. It runs as many checks at once as the job has room for, and shows the end of the log of each failed one. What
cannot go there, or cannot be there as it is here, runs here, and one line says why. So does a check of which a test did not run there.

A `run --full` that a repetition cannot make better (exit 0, or exit 2 only for assumptions without a guard) is remembered for 24 hours on
the computer where it was called (<cache>/passed), also when it ran on another one. For the same files, neighbours, --rule, --kind, --seed,
gate, tools and platform the next one prints the same section at once, in any worktree. The head, uncommitted changes, `Rules changed` and
`Neighbours` are made new, so --base may differ, and where it runs makes no other report, so --there may, too. The line `Run` says when it ran.
That is this computer's own run and nobody's word, so it is also the check of whoever reviews or accepts the work. A setting of the
environment that cannot change whether a test passes makes no other run (IDLE).

Exit: 0 every rule holds and every safeguard passed; 1 a rule is broken or a safeguard failed; 2 not finished (a time
limit, a missing tool, a bad manifest, another computer that was lost). LOGIC_TOOLS=<dir> moves the cache (default ~/.cache/@PLUGIN@-logic).
Linux and macOS. Standard library only.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import fcntl
import hashlib
import io
import itertools
import json
import os
import platform
import re
import runpy
import secrets
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import tomllib
import traceback
import urllib.request
import zipfile
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path

LEAN = "4.37.1"
TOOLCHAIN = f"leanprover/lean4:v{LEAN}"
ELAN = "4.5.0"
ELAN_SHA = {
    "x86_64-unknown-linux-gnu": "797beeb1244d07a6887942f85b32b5c03339c5a69adbb24ffa6ca747eb6bd5e4",
    "aarch64-unknown-linux-gnu": "bcbd317af7c5b6a14c55cbaa601045f4bd2513ec36ae38cc0764bd894e270695",
    "aarch64-apple-darwin": "168e74a381e01c4d6d322f04dc72ab08fec416cbfb3aaa7805f209231f61acf6",
    "x86_64-apple-darwin": "bc2d0b6e303237480fe03080469f758748775a3f84d84c979e6ecce0517f425e",
}
ELAN_URL = "https://github.com/leanprover/elan/releases/download/v{version}/elan-{triple}.tar.gz"
TLC = "1.8.0"
# Not from the release of TLC on GitHub: its file is another one after each commit. The TLA+ project's own editor extension carries both
# jars, and Open VSX keeps every version of it and takes none twice: docs/development.md
TLC_PACKAGE = ("https://open-vsx.org/api/tlaplus/vscode-ide/2026.12.242030/file/tlaplus.vscode-ide-2026.12.242030.vsix",
               "b77b8130cdca0ebf7f1927c6e8ea64ff3e72d262fe09f51fe85a7aebb0482232")
JARS = {  # in its folder extension/tools
    "tla2tools.jar": "9b36e67cd0e1200c7c9cb7cb33ee3b23ace9df55d15e90a9a939f04a5a771ea1",
    "CommunityModules-deps.jar": "60d010f11a2711cd9848d52add7cee0493e235e6b67f00b078c594626cf48eb8",
}
JAVA_MIN = 11
EVERYSTATE = "0.4.13"  # before another version is pinned: tests/tla_checkers.py --checker <the new program>
EVERYSTATE_FILES = {
    "x86_64-unknown-linux-gnu": ("linux-x64", "5eed54097e679e41b8e669b2b701eaf6c9b56167fd51589d611f8330968f9691"),
    "aarch64-unknown-linux-gnu": ("linux-arm64", "932de13ec3686c40b46abca388408d61f9de7dba7a893144565ea3f658e16231"),
    "aarch64-apple-darwin": ("darwin-arm64", "007c7ecf51531580a227f0f8521ed36103b04bd64941be615057389d8305fb40"),
    "x86_64-apple-darwin": ("darwin-x64", "e6eea418ad3e926ff9e45f1d95915716656205ae026ac507a4f1b4ed2110d7d9"),
}
EVERYSTATE_URL = "https://github.com/mattzcarey/everystate/releases/download/v{version}/everystate-{name}.tar.gz"
FAST, FINAL = f"everystate {EVERYSTATE}", f"TLC {TLC}"  # the two TLA+ checkers, as the report names them
MEMORY = "1g"  # the most that one run of either may take
MANY = 100_000  # cases of each property test, in LOGIC_CASES; a project's own test run leaves it unset and stays quick
SLOT = "@PLUGIN@-build-slot"
NO_MEMORY = "was ended for memory"  # what that command says when memory is why a check gives no answer
ENDED = f"the command {NO_MEMORY} (exit code 137): the jobs in "  # when that was the limit of all jobs, and none of its own
DISTURBED = f"{NO_MEMORY} while the command ran, "  # when another process of the slice was ended, as a compiler that it waited for
SLOT_QUIET = 15  # seconds a build waits for its slot, or a check for memory, before the gate says so
BUILDERS = {"cargo", "cmake", "go", "make", "maturin"}  # programs that build a whole project; a linter needs no slot
NATIVE = re.compile(rb"maturin|setuptools[-_]rust|scikit[-_]build|meson-?py")  # what an input of `prepare` names when it builds
SAVED = 500  # cases in the file that a project's own tests read; the seed of `save` is fixed, so saving twice changes nothing
SAVED_SEED = 1
SAVED_WIDTH = 1_900  # characters in a line of a saved file: the security scan of a pull request reads no line over 2,000
SETUP = "run `@PLUGIN@-logic-gate setup`"  # on another computer over_there() adds where
KEPT = 5_000  # planted faults, each with the test that noticed it: about half a megabyte, more than all projects of one computer have
FEW = 50  # cases of one pytest test up to which one process does. Measured with 40 ms each, in one process and in four: 30 cases 2.7 and
# 3.6 s, 60 cases 3.7 and 3.5 s, 100 cases 5.9 and 4.1 s; four take 5 s more of processor time, since each loads the project
LOG_END, LOG_WIDTH = 40, 400  # lines, and characters of each, that come back from another computer of a failed check
ROOM = 2 * 2**30  # memory for one of the checks that run at once: a test suite with some workers, a Lean build, a model
ROOM_CHECKER = 2**30  # and for one run of a TLA+ checker, which gets no more than MEMORY: a full check has hundreds of them
FRESH = 60  # seconds after which a check has taken its memory, so that it shows in what the jobs use
LOOK = 0.5  # seconds between two looks at that while a check waits for it
# A further check starts beside another only while work waited less than this share of the last minute (in percent) for a processor, and so
# many seconds after the last one that did, which that share has to show first: ROOM_CPU and MORE_APART of build-slot, which is not over there.
ROOM_CPU, APART = 25.0, 30.0
COUNTS, MOST = 3.0, 4  # seconds between two looks at how long a check was held back; and it ends on the clock after so many times its limit
CGROUPS = Path("/sys/fs/cgroup")
PRESSURE = Path("/proc/pressure/cpu")  # of the whole computer
NOT_THERE = 65  # what the program over there exits with when the check cannot be there what it is here
STAYS = (64, NOT_THERE, 75, 126, 127)  # and what the command says for: too much to send, nobody took it, it did not start
# The last line in the log of a planted fault's test that ended for this.
ENOUGH = "ended here: each rule that this run could tell about has a failed test already"
UNRUN = b"; the command did not run"  # the end of its line for that
TARGETS = ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR", "CARGO_BUILD_BUILD_DIR")  # where cargo builds
PYTHON = (".py", ".pyi", ".pyw")  # the files of which Python and mypy keep what they made
KEEP = 24 * 3600  # seconds that a full run which passed counts for the same files
LASTS = "logic_gate: a repetition cannot make this better"  # the program over there says so to the one here; nobody else sees it
STEERS = re.compile(r"PYTEST_|HYPOTHESIS_|PYTHON|PROPTEST_|RAPID_|RUST|CARGO_|GO[A-Z0-9]*$|NODE_|VITEST_|JEST_|UV_|JAVA_|JDK_JAVA_|_JAVA_|TZ$|LANG$|LC_")
# Of those, what cannot change whether a test passes: how many jobs a build has, where builds and caches go, how the output looks, what
# `uv run` sets by itself and what the gate sets for each check. How many tests run at once can (RUST_TEST_THREADS, GOMAXPROCS), so it counts.
IDLE = re.compile("|".join((r"CARGO_BUILD_JOBS|UV_CONCURRENT_\w+", *TARGETS, "GOCACHE|UV_CACHE_DIR", r"CARGO_TERM_\w+|PYTEST_THEME\w*|UV_NO_PROGRESS",
                            "UV_RUN_RECURSION_DEPTH", "PYTHONDONTWRITEBYTECODE|PYTHONPYCACHEPREFIX")))
IDLE_WORDS = {"GOFLAGS": r"--?p=\d+|--?count=1", "PYTEST_ADDOPTS": r"-o tmp_path_retention_policy=\w+"}  # and what `@PLUGIN@-build-slot` adds to these
SAVE = "A bug: fix the code. Changed on purpose: change the rule and the model, then run `@PLUGIN@-logic-gate save`"


class Stop(Exception):
    """The gate cannot go on: exit 2."""


class Stopped(Exception):
    """The gate ends: no check starts any more."""


class Ended(Exception):
    """This run ended before it had an answer, or did not start, because nobody needs its answer any more."""


class NotThere(Exception):
    """Only on another computer: the check would not be there what it is here, so it has to run here."""


def say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- the tools


def cache() -> Path:
    own = os.environ.get("LOGIC_TOOLS", "").strip()
    base = os.environ.get("XDG_CACHE_HOME", "").strip() or "~/.cache"
    return Path(own or f"{base}/@PLUGIN@-logic").expanduser().resolve()


@contextlib.contextmanager
def locked(path: Path, what: str):
    """One holder at a time; the others wait. The lock dies with its process."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            say(f"waiting: another run holds {what}")
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def triple() -> str:
    machine = {"arm64": "aarch64", "amd64": "x86_64"}.get(platform.machine().lower(), platform.machine().lower())
    system = {"Linux": "unknown-linux-gnu", "Darwin": "apple-darwin"}.get(platform.system(), platform.system())
    return f"{machine}-{system}"


def download(url: str, sha: str, target: Path) -> None:
    """The file at `url` in `target`, or Stop and no file when its SHA-256 is not `sha`."""
    part = target.with_name(target.name + ".part")
    say(f"downloading {url}")
    try:
        with urllib.request.urlopen(url, timeout=60) as answer, open(part, "wb") as out:
            shutil.copyfileobj(answer, out)
        got = digest(part)
        if got != sha:
            raise Stop(f"{url}: SHA-256 is {got}, the pin is {sha}; this file was not installed")
        part.replace(target)
    except OSError as error:
        raise Stop(f"{url}: {error}") from error
    finally:
        part.unlink(missing_ok=True)


def digest(path: Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest() if hasattr(hashlib, "file_digest") \
            else hashlib.sha256(handle.read()).hexdigest()


def lean_problem() -> str:
    """'' when the pinned Lean is in the cache, else what is missing."""
    name = TOOLCHAIN.replace("/", "--").replace(":", "---")
    ready = (cache() / "elan" / "toolchains" / name / "bin" / "lean").exists() and (cache() / "lean.ok").exists()
    return "" if ready else f"Lean {LEAN} is not in {cache()}"


def java_problem() -> str:
    try:
        done = subprocess.run(["java", "-version"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        done = None
    found = re.search(r'version "(?:1\.)?(\d+)', (done.stderr + done.stdout) if done else "")
    if done is None or done.returncode or not found:
        return f"the final check needs Java {JAVA_MIN} or newer, and there is none on PATH: install a JRE yourself"
    if int(found[1]) < JAVA_MIN:
        return f"the final check needs Java {JAVA_MIN} or newer, and this is Java {found[1]}"
    return ""


def tlc_problem() -> str:
    """'' when TLC can run. Only `run --full` asks."""
    missing = [name for name in JARS if not (cache() / name).exists()]
    return f"the final check needs {' and '.join(missing)}, not in {cache()}: {SETUP}" if missing \
        else java_problem()


def old_jars() -> str:
    """'' or one line about the jars in the cache that are not the pinned ones, as after a change of the pin. They still run."""
    old = [name for name, sha in JARS.items() if (cache() / name).exists() and digest(cache() / name) != sha]
    return f"old: {' and '.join(old)} in {cache()}, not the pinned {FINAL}: {SETUP}; `run --full` uses what is there until then" if old else ""


def everystate() -> Path:
    return cache() / f"everystate-{EVERYSTATE}"


def everystate_problem() -> str:
    return "" if everystate().exists() else f"{FAST}, the TLA+ checker, is not in {cache()}"


def fast_command(config: str, module: str, *, workers: int = 1, more: tuple[str, ...] = ()) -> list[str]:
    return [str(everystate()), f"-Xmx{MEMORY}", "-workers", str(workers), *more, "-config", config, module]


def final_command(config: str, module: str, states: Path, tmp: Path, *, workers: int = 1, more: tuple[str, ...] = ()) -> list[str]:
    """Light on a machine that others use too: a small heap, one thread that collects garbage, few workers."""
    short_run = ["-XX:TieredStopAtLevel=1"] if workers == 1 else []  # it ends before the better compiler pays off
    jars = os.pathsep.join(str(cache() / jar) for jar in JARS)
    return ["java", f"-Xmx{MEMORY}", "-XX:+UseSerialGC", *short_run, f"-Djava.io.tmpdir={tmp}", "-cp", jars, "tlc2.TLC",
            "-noGenerateSpecTE", "-workers", str(workers), "-metadir", str(states), *more, "-config", config, module]


def setup(only_check: bool) -> int:
    """Each tool by itself: one that is refused does not keep the others out, and an older one that is there stays."""
    root, refused = cache(), []
    if not only_check:
        root.mkdir(parents=True, exist_ok=True)
        with locked(root / "setup.lock", "the setup"):
            wanted = [(install_everystate, root)] if everystate_problem() else []
            wanted += [(install_tlc, root)] if old_jars() or not all((root / name).exists() for name in JARS) else []
            wanted += [(install_lean, root)] if lean_problem() else []
            for install, *what in wanted:
                try:
                    install(*what)
                except Stop as stop:
                    refused.append(f"refused: {stop}")
    final = tlc_problem()
    problems = refused + [f"missing: {p}" for p in (lean_problem(), everystate_problem(), final and f"{final}; only `run --full` uses it") if p]
    problems += [old_jars()] if old_jars() else []
    print("\n".join(problems) or f"ready in {root}: Lean {LEAN}, {FAST}, {FINAL}")
    return 2 if problems else 0


def install_everystate(root: Path) -> None:
    here = triple()
    if here not in EVERYSTATE_FILES:
        raise Stop(f"no pinned everystate for {here} (there is one for {', '.join(EVERYSTATE_FILES)})")
    name, sha = EVERYSTATE_FILES[here]
    with tempfile.TemporaryDirectory(dir=root) as folder:
        archive, program = Path(folder, "everystate.tar.gz"), Path(folder, "everystate")
        download(EVERYSTATE_URL.format(version=EVERYSTATE, name=name), sha, archive)
        with tarfile.open(archive) as tar:
            member = tar.extractfile("everystate")
            program.write_bytes(member.read() if member else b"")
        program.chmod(0o755)
        said = tool([str(program), "--version"], dict(os.environ))
        if FAST not in said:
            raise Stop(f"the downloaded everystate says {said.strip()!r}, not {EVERYSTATE}")
        program.replace(everystate())


def install_tlc(root: Path) -> None:
    with tempfile.TemporaryDirectory(dir=root) as folder:
        download(*TLC_PACKAGE, Path(folder, "package"))
        with zipfile.ZipFile(Path(folder, "package")) as package:
            for name in JARS:
                Path(folder, name).write_bytes(package.read(f"extension/tools/{name}"))
        for name in JARS:
            Path(folder, name).replace(root / name)


def install_lean(root: Path) -> None:
    """elan from its pinned archive, then the pinned toolchain; no shell profile and no default toolchain is set."""
    here = triple()
    if here not in ELAN_SHA:
        raise Stop(f"no pinned Lean installer for {here} (there is one for {', '.join(ELAN_SHA)})")
    env = {**os.environ, "ELAN_HOME": str(root / "elan")}
    elan = root / "elan" / "bin" / "elan"
    if not elan.exists():
        with tempfile.TemporaryDirectory(dir=root) as folder:
            archive = Path(folder, "elan.tar.gz")
            download(ELAN_URL.format(version=ELAN, triple=here), ELAN_SHA[here], archive)
            with tarfile.open(archive) as tar:
                member = tar.extractfile("elan-init")
                Path(folder, "elan-init").write_bytes(member.read() if member else b"")
            Path(folder, "elan-init").chmod(0o755)
            tool([str(Path(folder, "elan-init")), "-y", "--no-modify-path", "--default-toolchain", "none"], env)
    say(f"installing {TOOLCHAIN} (about 3.4 GB on disk, once per user)")
    tool([str(elan), "toolchain", "install", TOOLCHAIN], env)
    lean = tool([str(root / "elan" / "bin" / "lean"), f"+{TOOLCHAIN}", "--version"], env)
    if f"version {LEAN}" not in lean:
        raise Stop(f"the installed Lean says {lean.strip()!r}, not {LEAN}")
    (root / "lean.ok").write_text(lean, encoding="utf-8")


def tool(command: list[str], env: dict[str, str]) -> str:
    done = subprocess.run(command, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if done.returncode:
        raise Stop(f"{' '.join(command)} exited {done.returncode}:\n{done.stdout[-2000:]}")
    return done.stdout


# ---------------------------------------------------------------- the manifest

RULE_ID = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-R\d+[a-z]?")
KINDS = ("property", "lean", "cases", "tla", "runs", "faults")
DAMAGE = ("drop", "swap", "change", "double")
RESULTS = {  # how a runner prints one test, {test} being its name; a skipped or ignored test matches neither
    "pytest": {"pass": r"^(?:PASSED \S*::{test}\b.*|\S+::{test}\S* PASSED.*)$",
               "fail": r"^(?:(?:FAILED|ERROR) \S*::{test}\b.*|\S+::{test}\S* (?:FAILED|ERROR).*)$"},
    "cargo": {"pass": r"^test (?:\S*::)?{test}(?: - should panic)? \.\.\. ok$",
              "fail": r"^test (?:\S*::)?{test}(?: - should panic)? \.\.\. FAILED$"},
    "go": {"pass": r"^\s*--- PASS: {test}(?:/\S+)? \(", "fail": r"^\s*--- FAIL: {test}(?:/\S+)? \("},
    "tap": {"pass": r"^\s*ok \d+ - (?!.*# (?:SKIP|TODO)).*{test}(?!\w).*$", "fail": r"^\s*not ok \d+ - .*{test}(?!\w).*$"},
}
REASONS = {  # how it prints why one was skipped, when it does. The summary of pytest names a file and no test, so there each line counts
    "pytest": r"^(?:\S+::{test}\S* )?(SKIPPED (?:\[\d+\] .+|\(.+\)))",
    "cargo": r"^test (?:\S*::)?{test} \.\.\. ignored, (.+)$",
    "go": r"^=== (?:RUN|CONT|NAME) +{test}\n((?: {4,}(?! *--- ).*\n)+)",
    "tap": r"^\s*ok \d+ - .*{test}(?!\w).*# SKIP (\S.*)$",
}
COMMANDS = {"list of commands", "command"}
# field: (what it is, whether it must be there)
TOP = {"covered": ("list of texts", True), "rules": ("list of objects", True), "tests": ("list of objects", True),
       "prepare": ("list of objects", False), "compile": ("list of commands", False), "lean": ("object", False),
       "cases": ("list of objects", False), "tla": ("list of objects", False), "faults": ("list of objects", False),
       "assumptions": ("list of objects", False)}
RULE = {"id": ("text", True), "rule": ("text", True), "source": ("text", True), "allowed": ("text", True),
        "refused": ("text", True), "package": ("text", False), "tests": ("list of texts", True),
        "lean": ("object", False), "tla": ("object", False), "known_broken": ("text", False)}
RULE_LEAN = {"statement": ("text", True), "theorem": ("text", False), "reached": ("text", False),
             "cases": ("text", True), "stuck": ("text", False)}
RULE_TLA = {"model": ("text", True), "properties": ("list of texts", True), "off": ("object", True)}
SUITE = {"command": ("command", True), "results": ("results", True), "files": ("list of texts", True),
         "only": ("list of texts", False), "timeout": ("number", False)}
PREPARE = {"command": ("command", True), "inputs": ("list of texts", True), "timeout": ("number", False)}
LEANS = {"dir": ("text", True), "modules": ("list of texts", True), "statements": ("list of texts", True),
         "timeout": ("number", False)}
CASES = {"name": ("text", True), "generate": ("command", True), "product": ("command", True),
         "model": ("command", True), "count": ("number", False), "outcome": ("text", False),
         "outcomes": ("object", True), "saved": ("object", True), "timeout": ("number", False)}
SAVED_CASES = {"file": ("text", True), "test": ("text", True)}
SAVED_RUNS = {"dir": ("text", True), "test": ("text", True)}
MODEL = {"name": ("text", True), "dir": ("text", True), "module": ("text", True), "statements": ("list of texts", True),
         "small": ("text", True), "full": ("text", True), "runs": ("object", True), "timeout": ("number", False),
         "full_timeout": ("number", False)}
RUNS = {"record": ("command", True), "module": ("text", True), "config": ("text", True),
        "damage": ("list of objects", True), "saved": ("object", True), "timeout": ("number", False)}
HARM = {"run": ("text", True), "do": ("text", True), "at": ("object", True), "set": ("object", False)}
FAULT = {"id": ("text", True), "file": ("text", True), "find": ("text", True), "replace": ("any text", True),
         "noticed_by": ("list of texts", True)}
ASSUMPTION = {"text": ("text", True), "guard": ("object", False)}
GUARD = {"test": ("text", False), "alert": ("text", False), "file": ("text", False), "none": ("text", False)}


def is_a(value, kind: str) -> bool:
    if kind == "text":
        return isinstance(value, str) and bool(value.strip())
    if kind == "any text":
        return isinstance(value, str)
    if kind == "number":
        return isinstance(value, int) and not isinstance(value, bool) and value > 0
    if kind == "object":
        return isinstance(value, dict) and bool(value)
    if kind == "command":
        return is_a(value, "list of texts") or (
            isinstance(value, dict) and set(value) == {"run", "dir"} and is_a(value["run"], "list of texts")
            and is_a(value["dir"], "text"))
    if kind == "results":
        return value in RESULTS if isinstance(value, str) else isinstance(value, dict) and set(value) == {"pass", "fail"}
    if kind.startswith("list of "):
        item = {"texts": "text", "objects": "object", "commands": "command"}[kind.removeprefix("list of ")]
        return isinstance(value, list) and all(is_a(x, item) for x in value) and (bool(value) or item == "object")
    raise AssertionError(kind)


def shape(value: dict, spec: dict, where: str, problems: list[str]) -> bool:
    before = len(problems)
    problems += [f"{where}: unknown field {key!r} (known: {', '.join(spec)})" for key in value if key not in spec]
    for key, (kind, needed) in spec.items():
        if key not in value:
            problems += [f"{where}: no {key!r}"] if needed else []
        elif not is_a(value[key], kind):
            problems.append(f"{where}: {key!r} must be a {kind}")
    return len(problems) == before


def pattern(glob: str) -> re.Pattern[str]:
    """A glob over whole paths: * stays inside one folder, ** crosses folders."""
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", glob)
    names = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return re.compile("".join(names.get(part, re.escape(part)) for part in parts))


def cfg_blocks(text: str) -> list[tuple[str, str]]:
    """A TLC configuration as (keyword, its lines). Comments are dropped."""
    words = ("SPECIFICATION INIT NEXT CONSTANT CONSTANTS INVARIANT INVARIANTS PROPERTY PROPERTIES SYMMETRY VIEW "
             "CONSTRAINT CONSTRAINTS ACTION_CONSTRAINT ACTION_CONSTRAINTS CHECK_DEADLOCK POSTCONDITION ALIAS").split()
    blocks: list[tuple[str, str]] = []
    for line in re.sub(r"\(\*.*?\*\)", " ", text, flags=re.S).splitlines():
        line = re.sub(r"\\\*.*", "", line).rstrip()
        first = line.split()[0] if line.split() else ""
        if first in words:
            blocks.append((first, line.strip()[len(first):]))
        elif first and blocks:
            blocks[-1] = (blocks[-1][0], blocks[-1][1] + "\n" + line)
    return blocks


def cfg_properties(text: str) -> dict[str, str]:
    """name -> INVARIANT or PROPERTY, for every promise a configuration checks."""
    found = {}
    for word, body in cfg_blocks(text):
        if word.startswith(("INVARIANT", "PROPERT")):
            found.update({name: "INVARIANT" if word.startswith("INV") else "PROPERTY" for name in body.split()})
    return found


def cfg_for(text: str, properties: list[str], off: dict) -> str:
    """The configuration with only these promises, and with these constants changed. Stop when one is not there."""
    kinds = cfg_properties(text)
    lines = [f"{word} {body}" for word, body in cfg_blocks(text) if not word.startswith(("INVARIANT", "PROPERT"))]
    result = "\n".join(lines + [f"{kinds[name]} {name}" for name in properties]) + "\n"
    for name, value in off.items():
        setting = re.compile(rf"\b{re.escape(name)}\s*=\s*(\{{[^}}]*\}}|\S+)")
        found = setting.findall(result)
        if len(found) != 1 or found[0] == str(value):
            raise Stop(f"'off' sets {name} = {value}, but the configuration "
                       + ("has it already" if found == [str(value)] else f"sets {name} {len(found)} times"))
        result = setting.sub(lambda _: f"{name} = {value}", result)
    return result


def saved_cases(path: Path) -> list[tuple] | None:
    """The (case, answer) pairs of a saved file, or None when it is no such file."""
    try:
        pairs = [pair for line in lines_of(path) for pair in json.loads(line)]
    except (ValueError, TypeError):
        return None
    return [tuple(x) for x in pairs] if all(isinstance(x, list) and len(x) == 2 for x in pairs) else None


def saved_run(path: Path) -> list[dict] | None:
    """The events of one saved run, or None when the file is no such run."""
    try:
        events = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    return events if isinstance(events, list) and events and all(isinstance(e, dict) for e in events) else None


@dataclass(frozen=True)
class Keep:
    """Something saved from the proved side, and the ordinary test that compares the real code with it. The test needs no
    Lean and no Java, so a change of the code is noticed long before the next run of the gate."""
    link: str  # cases:<name> or runs:<name>
    what: str
    place: str
    test: str

    def foreign(self, home: Path) -> str:
        """'' when `save` may write here: it never replaces or removes what it did not write."""
        path = home / self.place
        if self.link.startswith("cases:"):
            return self.place if path.is_dir() or path.is_file() and saved_cases(path) is None else ""
        if path.is_file():
            return self.place
        return next((f"{self.place}/{x.name}" for x in sorted(path.glob("*")) if x.suffix != ".json" or saved_run(x) is None), "")


class Manifest:
    """logic.json, checked. `problems` is everything wrong with it; it is used only when there are none."""

    def __init__(self, path: Path) -> None:
        self.path = path.resolve()
        self.home = self.path.parent
        self.problems: list[str] = []
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise Stop(f"{path}: {error}") from error
        if not isinstance(self.data, dict) or not shape(self.data, TOP, "manifest", self.problems):
            return
        for key in TOP:
            setattr(self, key, self.data.get(key, None if key == "lean" else []))
        self.shapes()
        if not self.problems:
            self.references()

    def shapes(self) -> None:
        p = self.problems
        for rule in self.rules:
            where = f"rule {rule.get('id', '?')}"
            if shape(rule, RULE, where, p) and not RULE_ID.fullmatch(rule["id"]):
                p.append(f"{where}: an ID looks like PAY-R1")
            if "lean" in rule and shape(rule["lean"], RULE_LEAN, f"{where}, lean", p):
                got = [key in rule["lean"] for key in ("theorem", "reached", "stuck")]
                if got not in ([True, True, False], [False, False, True]):
                    p.append(f"{where}, lean: give 'theorem' and 'reached', or 'stuck' with why there is no proof yet")
            if "tla" in rule:
                shape(rule["tla"], RULE_TLA, f"{where}, tla", p)
        for key, spec in (("tests", SUITE), ("prepare", PREPARE), ("cases", CASES), ("tla", MODEL), ("faults", FAULT),
                          ("assumptions", ASSUMPTION)):
            for n, item in enumerate(getattr(self, key), 1):
                shape(item, spec, f"{key} {item.get('name') or item.get('id') or n}", p)
        if self.lean:
            shape(self.lean, LEANS, "lean", p)
        for cases in self.cases:
            if is_a(cases.get("saved"), "object"):
                shape(cases["saved"], SAVED_CASES, f"cases {cases.get('name')}, saved", p)
        for model in self.tla:
            if is_a(model.get("runs"), "object") and is_a(model["runs"].get("saved"), "object"):
                shape(model["runs"]["saved"], SAVED_RUNS, f"tla {model.get('name')}, saved", p)
            if is_a(model.get("runs"), "object") and shape(model["runs"], RUNS, f"tla {model.get('name')}, runs", p):
                for harm in model["runs"]["damage"]:
                    shape(harm, HARM, f"tla {model.get('name')}, damage", p)
                    if harm.get("do") not in DAMAGE or ("set" in harm) != (harm.get("do") == "change"):
                        p.append(f"tla {model.get('name')}, damage: 'do' is one of {', '.join(DAMAGE)}; only 'change' "
                                 "has 'set'")
                missing = [kind for kind in DAMAGE if kind not in [h.get("do") for h in model["runs"]["damage"]]]
                if missing:
                    p.append(f"tla {model.get('name')}, damage: none of the kind {', '.join(missing)}")
        for assumption in self.assumptions:
            if "guard" in assumption:
                shape(assumption["guard"], GUARD, "assumption guard", p)
                if isinstance(assumption["guard"], dict) and "none" in assumption["guard"] and len(assumption["guard"]) > 1:
                    p.append("assumption guard: 'none' says that there is no guard, so nothing stands beside it")
        for what, names in (("rule", [r.get("id") for r in self.rules]), ("fault", [f.get("id") for f in self.faults]),
                            ("cases", [c.get("name") for c in self.cases]), ("model", [m.get("name") for m in self.tla])):
            p += [f"two {what}s are called {name}" for name, count in Counter(names).items() if count > 1]
        if not self.rules or not self.tests:
            p.append("manifest: it needs at least one rule and one test suite")

    def references(self) -> None:
        """Every name points at something that exists."""
        p = self.problems
        for glob in self.covered:
            if not any(pattern(glob).fullmatch(x) for x in walk(self.home)) and not (self.home / glob).is_file():
                p.append(f"covered: {glob} matches no file")
        for name in self.statement_files():
            if not (self.home / name).is_file():
                p.append(f"statement file {name} does not exist")
        if p:
            return
        texts = {name: (self.home / name).read_text(encoding="utf-8") for name in self.statement_files()}
        tested = "\n".join(texts[name] for suite in self.tests for name in suite["files"])
        for rule in self.rules:
            for test in rule["tests"]:
                if not re.search(rf"{re.escape(test)}(?!\w)", tested):
                    p.append(f"rule {rule['id']}: no test {test} in the test files")
            if "lean" in rule and (not self.lean or rule["lean"]["cases"] not in [c["name"] for c in self.cases]):
                p.append(f"rule {rule['id']}: its Lean model needs shared cases called {rule['lean']['cases']!r}: a "
                         "model that nothing ties to the code proves nothing about it")
            if "tla" in rule:
                self.model_references(rule, texts)
        for keep in self.keeps():
            if not re.search(rf"{re.escape(keep.test)}(?!\w)", tested):
                p.append(f"{keep.what}: no test {keep.test} in the test files")
            if not (self.home / keep.place).resolve().is_relative_to(self.home) or (self.home / keep.place).resolve() == self.home:
                p.append(f"{keep.what}: {keep.place} is not inside the folder of the manifest")
            elif keep.foreign(self.home):
                p.append(f"{keep.what}: {keep.foreign(self.home)} was not written by `save`: name a place of its own")
        p += [f"two saved entries use {place}" for place, count in
              Counter(os.path.normpath(k.place) for k in self.keeps()).items() if count > 1]
        if self.lean:
            pin = self.home / self.lean["dir"] / "lean-toolchain"
            if not pin.is_file() or pin.read_text(encoding="utf-8").strip() != TOOLCHAIN:
                p.append(f"{self.lean['dir']}/lean-toolchain must say {TOOLCHAIN}")
        known = {rule["id"] for rule in self.rules} | {f"cases:{c['name']}" for c in self.cases} \
            | {f"runs:{m['name']}" for m in self.tla} | ({"lean"} if self.lean else set())
        for fault in self.faults:
            p += [f"fault {fault['id']}: 'noticed_by' {name!r} is none of {', '.join(sorted(known))}"
                  for name in fault["noticed_by"] if name not in known]
        if self.faults and not self.compile and any(not self.in_lean(f["file"]) for f in self.faults):
            p.append("planted faults need 'compile': a command that fails when the code does not compile")

    def model_references(self, rule: dict, texts: dict[str, str]) -> None:
        want, model = rule["tla"], next((m for m in self.tla if m["name"] == rule["tla"]["model"]), None)
        if model is None:
            self.problems.append(f"rule {rule['id']}: no TLA+ model called {want['model']!r}")
            return
        for config in (model["small"], model["full"], model["runs"]["config"]):
            path = self.home / model["dir"] / config
            if not path.is_file():
                self.problems.append(f"tla {model['name']}: {model['dir']}/{config} does not exist")
                return
        for config in (model["small"], model["full"]):
            there = cfg_properties((self.home / model["dir"] / config).read_text(encoding="utf-8"))
            self.problems += [f"rule {rule['id']}: {config} does not check {name}" for name in want["properties"]
                              if name not in there]
        promised = "\n".join(texts[name] for name in model["statements"])
        self.problems += [f"rule {rule['id']}: {name} is not defined in {', '.join(model['statements'])}"
                          for name in want["properties"] if not re.search(rf"^{re.escape(name)}\s*==", promised, re.M)]
        if not self.problems and "known_broken" not in rule:  # its protection may be the one that is not there yet
            try:
                cfg_for((self.home / model["dir"] / model["small"]).read_text(encoding="utf-8"), want["properties"],
                        want["off"])
            except Stop as stop:
                self.problems.append(f"rule {rule['id']}: {stop}" + (
                    "; is it a protection the code does not have yet? Then mark the rule `known_broken`"
                    if str(stop).endswith("already") else ""))

    def statement_files(self) -> list[str]:
        """The files that say what is promised."""
        names = [name for suite in self.tests for name in suite["files"]]
        names += self.lean["statements"] if self.lean else []
        names += [name for model in self.tla for name in model["statements"]]
        return list(dict.fromkeys(names))

    def commands(self) -> list:
        """Every command that a run may start."""
        return [*(step["command"] for step in self.prepare), *self.compile, *(suite["command"] for suite in self.tests),
                *(cases[who] for cases in self.cases for who in ("generate", "product", "model")),
                *(model["runs"]["record"] for model in self.tla)]

    def keeps(self) -> list[Keep]:
        """What is saved for the project's own tests: per set of shared cases a file, per TLA+ model a folder."""
        return [Keep(f"cases:{c['name']}", f"the saved answers of `{c['name']}`", c["saved"]["file"], c["saved"]["test"])
                for c in self.cases] + \
            [Keep(f"runs:{m['name']}", f"the saved runs of `{m['name']}`", m["runs"]["saved"]["dir"],
                  m["runs"]["saved"]["test"]) for m in self.tla]

    def in_lean(self, name: str) -> bool:
        return bool(self.lean) and Path(name).is_relative_to(self.lean["dir"])

    def covers(self, name: str) -> bool:
        """Whether a change of this file, relative to the manifest, needs the gate."""
        folders = ([self.lean["dir"]] if self.lean else []) + [m["dir"] for m in self.tla] + [k.place for k in self.keeps()]
        return (name == self.path.name or name in self.statement_files()
                or any(Path(name).is_relative_to(folder) for folder in folders)
                or any(pattern(glob).fullmatch(name) for glob in self.covered))


SKIPPED = {".git", "node_modules", "target", ".lake", ".venv", "venv", "__pycache__", ".hypothesis", ".pytest_cache"}


def walk(folder: Path) -> list[str]:
    """Every file under a folder, relative to it, without what builds leave behind."""
    found = []
    for top, folders, names in os.walk(folder):
        folders[:] = [x for x in folders if x not in SKIPPED]
        found += [os.path.relpath(os.path.join(top, name), folder) for name in names]
    return sorted(found)


def git(folder: Path, *args: str) -> str | None:
    """What git prints, or None when it fails."""
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, errors="replace")
    return done.stdout if done.returncode == 0 else None


def base_of(folder: Path, asked: str | None) -> str | None:
    """The commit to compare with: the merge base of HEAD and `asked`, else of origin/main."""
    found = git(folder, "merge-base", "HEAD", asked or "origin/main")
    return found.strip() if found else None


@dataclass(frozen=True)
class Facts:
    """All that a run asks git, asked once, before anything runs. On another computer there is no git, and they go along."""
    names: list[str]  # the files of the project and of its neighbours, relative to the root
    head: str
    dirty: bool
    changed: str | None  # the line about the rules in the report; None: there is nothing to compare with
    beside: list[str]  # what the report says about each neighbour
    place: str  # where the root lies in the copy, so that `../library` is found from it; "": it has no neighbour

    def at(self) -> str:
        return self.head + " plus uncommitted changes" * self.dirty


def files_of(root: Path) -> list[str]:
    listed = git(root, "ls-files", "-z", "-co", "--exclude-standard")
    names = [x for x in listed.split("\0") if x] if listed is not None else walk(root)
    return [x for x in names if (root / x).is_symlink() or (root / x).is_file()]


def facts_of(manifest: Manifest, root: Path, asked: str | None) -> Facts:
    names, beside, place = neighbours_of(root)
    return Facts(files_of(root) + names, *state_of(root), rules_changed(manifest, root, base_of(root, asked)), beside, place)


def state_of(root: Path) -> tuple[str, bool]:
    """Its commit, and whether it has changes that are not committed. git writes nothing, not even its index: somebody may be
    at work in a neighbour."""
    return ((git(root, "rev-parse", "HEAD") or "no commit").strip(),
            bool((git(root, "--no-optional-locks", "status", "--porcelain") or "").strip()))


def neighbours_of(root: Path) -> tuple[list[str], list[str], str]:
    """The other repositories that a manifest of the project names by path, and those that they name: their files, relative to
    the root, what the report says about them, and the place of the root beside them. The build-slot skill finds them and says
    which files may go to another computer: only these are copied, so that a check finds the same here and there."""
    script = slot_script()
    if not script.is_file() or not git(root, "rev-parse", "--show-toplevel"):
        return [], [], ""
    slot, roots, left = runpy.run_path(str(script)), [root], {}
    own = slot["checkout"](str(root)) or root
    for one in roots:  # it grows meanwhile
        for top, path, what in slot["neighbours"](one, root):
            if top is None or os.path.isabs(path):
                if path not in left:
                    say(f"{what} is {'an absolute path' if top else 'in no git worktree'}: it is not in the copy")
                left[path] = f"`{path}` is not in the copy: {'an absolute path' if top else 'no git worktree'}"
            elif top not in roots and not top.samefile(own):
                roots.append(top)
    if not roots[1:]:
        return [], list(left.values()), ""
    called = [slot["origin"](one).rpartition("/")[2] or one.name for one in roots]
    places = slot["places_in"](roots, called[0] if root == own else root.name)
    names, beside = [], []
    for top, name, files in zip(roots[1:], called[1:], slot["to_send"](roots, True, False)[1:]):
        head, dirty = state_of(top)
        names += [os.path.join(os.path.relpath(top, root), file) for file in files]
        beside.append(f"`{name}` at {head}{' plus uncommitted changes' * dirty}")
    return names, beside + list(left.values()), places[0]


def rules_changed(manifest: Manifest, root: Path, base: str | None) -> str | None:
    if base is None:
        return None
    home = manifest.home.relative_to(root)
    before = git(root, "show", f"{base}:{(home / manifest.path.name).as_posix()}")
    if before is None:
        return f"all {len(manifest.rules)} rules are new: compare with the accepted plan or the issue"
    try:
        old = json.loads(before)
    except ValueError:
        old = {}
    found = changed_rules(old, manifest.data)
    for name in manifest.statement_files():
        now = (manifest.home / name).read_text(encoding="utf-8")
        if git(root, "show", f"{base}:{Path(os.path.normpath(home / name)).as_posix()}") != now:
            found.append(f"`{name}`")
    return f"{', '.join(found)}: compare with the accepted plan or the issue" if found else "none"


# ---------------------------------------------------------------- the copy everything runs in


class Copy:
    """One copy of the project per manifest, on disk under the cache, kept so that builds only redo what changed."""

    def __init__(self, root: Path, home: Path, place: str, work: Path | None = None) -> None:
        self.root, self.origin = root, home
        name = re.sub(r"[^A-Za-z0-9_-]+", "-", root.name) or "root"
        self.base = (work or cache() / "work") / f"{name}-{hashlib.sha256(str(home).encode()).hexdigest()[:10]}"
        self.tree = self.base / "beside" / place if place else self.base / "tree"
        self.home = self.tree / home.relative_to(root)
        self.logs = self.base / "logs"
        self.checks = self.base / "tla"  # a folder for each run of a TLA+ checker: what the gate writes for it
        self.lengths: dict[Path, set[int]] = {}  # of the texts that a Python file had in this run

    def sync(self, names: list[str]) -> None:
        """Make the copy equal to the checkout, uncommitted files included. A file that differs is written with a new time, so
        every build tool sees the change. The files of a neighbour are called `../library/...`, here and in the copy."""
        new = not self.tree.exists()
        if new:  # it may have lain elsewhere: with its first neighbour it moves
            for folder in (self.base / "tree", self.base / "beside"):
                shutil.rmtree(folder, ignore_errors=True)
        for folder in (self.tree, self.logs, self.base / "tmp"):
            folder.mkdir(parents=True, exist_ok=True)
        (self.base / "home").write_text(str(self.origin), encoding="utf-8")
        index = self.base / "files.json"
        if new:
            index.unlink(missing_ok=True)
        old = json.loads(index.read_text(encoding="utf-8")) if index.exists() else []
        for name in set(old) - set(names):
            (self.tree / name).unlink(missing_ok=True)
        self.forget_compiled(self.tree / name for name in names)
        index.write_text(json.dumps(names), encoding="utf-8")
        for name in names:
            source, target = self.root / name, self.tree / name
            if source.is_symlink():
                if not target.is_symlink() or os.readlink(target) != os.readlink(source):
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.unlink(missing_ok=True)
                    target.symlink_to(os.readlink(source))
                continue
            data = source.read_bytes()
            if target.is_symlink() or not target.is_file() or target.read_bytes() != data:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.unlink(missing_ok=True)
                target.write_bytes(data)
            target.chmod(source.stat().st_mode & 0o777 | 0o600)

    def forget_compiled(self, files) -> None:
        """Deletes what Python keeps of these files beside them. A link goes, and what it leads to stays. What cannot be deleted, as when
        a container wrote it as another user, is put aside, where Python does not look."""
        for folder in {path.parent for path in files if path.suffix in PYTHON}:
            kept = folder / "__pycache__"
            if not os.path.lexists(kept) or not folder.resolve().is_relative_to(self.base):
                continue
            with contextlib.suppress(OSError):
                if kept.is_symlink():
                    kept.unlink()
                    continue
                shutil.rmtree(kept, ignore_errors=True)
                if kept.exists() and any(kept.iterdir()):
                    kept.rename(folder / f".pycache-{secrets.token_hex(4)}")

    def put(self, path: Path, text: bytes, planted: bool = True) -> None:
        """Writes a file with a planted fault, or as it was. Python runs what it kept of an older text when the length and the whole second
        of the file fit, and mypy does alike. So a planted text gets empty lines at its end until it is as long as no other that the file
        had in this run. Then nothing that is kept of one passes for another, whoever writes it and when, also where it cannot be deleted."""
        if path.suffix in PYTHON:
            had = self.lengths.setdefault(path, {path.stat().st_size} if path.exists() else set())  # a test may have deleted it
            while planted and len(text) in had:
                text += b"\n"
            had.add(len(text))
        path.write_bytes(text)
        self.forget_compiled([path])

    @staticmethod
    def forget_gone() -> None:
        """Remove the copies whose project is gone, such as a removed worktree."""
        for folder in (cache() / "work").glob("*"):
            home = folder / "home"
            if home.is_file() and not Path(home.read_text(encoding="utf-8")).exists():
                shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- which test noticed a planted fault


class Noticed:
    """The test that noticed each planted fault the last time on this computer, for all worktrees: which test runs first, and
    nothing else. So a file that is missing, broken or cannot be written changes no answer."""

    def __init__(self) -> None:
        self.path = cache() / "noticed.json"
        self.known, self.used = self.read(), {}

    def read(self) -> dict[str, str]:
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in found.items() if isinstance(v, str)} if isinstance(found, dict) else {}

    @staticmethod
    def key(fault: dict, rule: str) -> str:
        text = json.dumps([fault["file"], fault["find"], fault["replace"], rule])
        return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:24]

    def get(self, fault: dict, rule: dict) -> str | None:
        test = self.known.get(self.key(fault, rule["id"]))
        return test if test in rule["tests"] else None

    def put(self, fault: dict, rule: str, test: str) -> None:
        self.used[self.key(fault, rule)] = test

    def save(self) -> None:
        """Another gate may have saved meanwhile, so its faults stay. The ones that nobody used for the longest time go first."""
        if not self.used:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path.with_suffix(".lock"), "w", encoding="utf-8") as handle:
                fcntl.flock(handle, fcntl.LOCK_EX)
                kept = {k: v for k, v in self.read().items() if k not in self.used} | self.used
                part = self.path.with_suffix(".part")
                part.write_text(json.dumps(dict(list(kept.items())[-KEPT:]), indent=0), encoding="utf-8")
                part.replace(self.path)
        except OSError:
            pass


# ---------------------------------------------------------------- running a command


@dataclass
class Done:
    code: int | None  # None: it ran out of time, or of memory
    out: str
    limit: int = 0
    log: Path | None = None

    @property
    def late(self) -> bool:
        return self.code is None

    def tail(self) -> str:
        """The line that says why it failed: the last one, but cargo ends with its own command line, so there the first error."""
        lines = [x.strip() for x in self.out.splitlines() if x.strip()]
        if any(x.startswith("error: could not compile") for x in lines):
            lines = [x for x in lines if re.match(r"(\S+: )?error(\[E\d+\])?: (?!could not compile)", x)][:1] or lines
        return short(lines[-1]) if lines else "it printed nothing"


def short(text: str, most: int = 260) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else text[: most - 3] + "..."


def starts(command) -> str:
    """The program that a command starts, also behind `env NAME=value`; "" when that names none."""
    words = command["run"] if isinstance(command, dict) else command
    if Path(words[0]).name == "env":
        words = itertools.dropwhile(lambda word: word.startswith("-") or "=" in word, words[1:])
    return next(iter(words), "")


def builds(command) -> bool:
    """Whether a command is a compiler that builds a project."""
    return Path(starts(command)).name in BUILDERS


def search_path() -> str:
    """Where a check finds its programs."""
    return f"{cache() / 'elan' / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"


def installed(manifest: Manifest) -> list[str]:
    """The programs that the manifest starts and that this computer has. One that is named by a path in the project is a file of it."""
    named = dict.fromkeys(starts(command) for command in manifest.commands())
    return [word for word in named if ("/" not in word or os.path.isabs(word)) and shutil.which(word, path=search_path())]


def slot_script() -> Path:
    """The command of the build-slot skill beside this one."""
    own = Path(__file__).resolve().parents[1]
    return own.parent / own.name.replace("logic-proof", "build-slot") / "scripts" / f"{SLOT}.py"


class Shared:
    """The memory that all jobs of the user share, as the build-slot skill beside this one finds it."""

    def __init__(self, tool: dict, jobs) -> None:
        self.tool, self.jobs = tool, jobs

    def free(self) -> int:
        if not self.jobs.folder.exists():  # systemd makes it with the first job
            self.jobs = self.tool["find_slice"]() or self.jobs
        return max(0, self.jobs.limit - self.tool["in_use"](self.jobs.folder))

    def says(self, needed: int) -> str:
        size = self.tool["size"]
        return f"{size(self.free())} of the {size(self.jobs.limit)} of {self.jobs.name} are free, {size(needed)} needed"


def limited() -> tuple[list[str], Shared | None]:
    """The start of a command line for a check, and the memory it shares, when that skill finds a memory limit for all jobs of
    the user: the kernel then ends that check, and neither the gate nor what started it. A gate that is itself one of these jobs
    needs no such start. On another computer the limit of the job counts."""
    script = slot_script()
    tool = runpy.run_path(str(script)) if script.is_file() else {}
    if not tool or tool["SENT_ENV"] in os.environ:
        return [], None
    joins = tool["slice_to_join"]()
    jobs = joins or tool["find_slice"]()
    return [sys.executable, str(script), "--no-slot"] if joins else [], Shared(tool, jobs) if jobs else None


def memory_limit(place: str, groups: Path) -> int:
    """The bytes that the job in this cgroup may take, with all that runs in it: the least of its limits and of those above it.
    0: there is none."""
    folder = groups / place.lstrip("/")
    limits = [path.read_text(encoding="ascii").strip() for path in (x / "memory.max" for x in (folder, *folder.parents))
              if path.is_relative_to(groups) and path.is_file()]
    return min((int(x) for x in limits if x.isdigit()), default=0)


def builds_in(place: str, groups: Path) -> Path | None:
    """The cgroup in which the builds of this computer run, for a job in `place` of it, as jobs_waited() of build-slot finds it. None: the
    whole computer counts, since the job has no cgroup of its own, or since the others go before it."""
    group = (groups / place.lstrip("/")).parent
    weights = [one / "cpu.weight" for one in (group, *group.parents) if groups in one.parents]
    fine = place.endswith(".scope") and weights and all(x.is_file() and int(x.read_text(encoding="ascii")) >= 100 for x in weights)
    return group if fine else None


def waited(group: Path | None) -> float | None:
    """The share of the last minute, in percent, in which work waited for a processor: in this cgroup, else on the whole computer.
    None when the kernel does not say, as on macOS."""
    for path in ([group / "cpu.pressure"] if group else []) + [PRESSURE]:
        with contextlib.suppress(OSError):
            found = re.search(r"^some .*\bavg60=([\d.]+)", path.read_text(encoding="ascii"), re.M)
            if found:
                return float(found[1])
    return None


def way_out(args: argparse.Namespace) -> str:
    """What a run that waits here can do instead. One that came back from another computer knows it, and `save` stays here."""
    return "" if getattr(args, "there", True) else \
        f". `{SLOT} --there --status` shows the free places elsewhere, and the same command with `--there` runs there"


def turns_there(jobs: str, memory: int) -> int:
    """How many checks run at once in a job on another computer: what its build jobs and its memory allow, however large that
    computer is. When the memory is full the whole job ends, and not one check."""
    return max(1, min(6, int(jobs) if jobs.isdigit() else 2, memory // ROOM if memory else 6))


class End:
    """Asks runs to end, because nobody needs their answer any more."""

    def __init__(self) -> None:
        self.asked, self.over = False, threading.Event()  # over: what ran is gone, with all that it started


class Turns:
    """Which checks run now, in the order they came: up to `most` at once. Where all jobs share a memory, a further one starts only
    while there is room for it, and for each that began a moment ago: that one has not taken its memory yet. Nor does one
    start beside another while work waits for a processor; `waited` says how much, None: nobody knows. The `short` ones do not count in
    that, and pass those that wait for it. One that runs alone waits until no other runs, and none starts beside it. One whose `end` is
    asked for leaves the line."""

    def __init__(self, most: int, shared: Shared | None = None, way: str = "", waited=lambda: None) -> None:
        self.most, self.shared, self.way, self.waited = most, shared, way, waited
        self.changed = threading.Condition()
        self.line: list[tuple[object, bool]] = []  # and whether it is short
        self.held = None  # the first in the line, when it waits for a processor
        self.began: dict[object, tuple[float, int]] = {}  # of each that runs: when, and the memory it may need
        self.long: dict[object, float] = {}  # and of those that are not short: when it began beside another; 0: alone
        self.said: set[str] = set()
        self.alone = False

    def needed(self, room: int) -> int:
        """The memory that has to be free for one more; 0: it starts whatever is free."""
        fresh = (its for began, its in self.began.values() if time.monotonic() - began < FRESH)
        return room + sum(fresh) if self.shared and self.began else 0

    def lacks(self, room: int, short: bool) -> tuple[str, str]:
        """What the next one has to wait for, and what to say about it when that takes long."""
        share = self.waited() if self.long and not short else None
        if share is not None and (share >= ROOM_CPU or max(self.long.values()) > time.monotonic() - APART):
            return "a processor", "" if share < ROOM_CPU else \
                f"work waited for one {share:.0f}% of the last minute, and less than {ROOM_CPU:.0f}% is room"
        needed = self.needed(room)
        return ("memory", self.shared.says(needed)) if needed and self.shared.free() < needed else ("", "")

    @contextlib.contextmanager
    def one(self, room: int, alone: bool = False, short: bool = False, end: End | None = None):
        me, since, before = (object(), short), 0.0, ""  # since when it lacks only that
        with self.changed:
            self.line.insert(0 if alone else len(self.line), me)
            try:
                while True:
                    if end and end.asked:
                        raise Ended
                    ahead = self.line[:self.line.index(me)]
                    passes = short and ahead and ahead[0] is self.held and not any(brief for _, brief in ahead)
                    first = (not ahead or passes) and not self.alone and len(self.began) < (1 if alone else self.most)
                    what, why = self.lacks(room, short) if first else ("", "")
                    if first and not what:
                        break
                    if first and what != before:
                        since, before = time.monotonic(), what
                        if not ahead:
                            self.held = me if what == "a processor" else None
                            self.changed.notify_all()  # the short ones behind it
                    if why and what not in self.said and time.monotonic() - since > SLOT_QUIET:
                        self.said.add(what)
                        say(f"the next check waits for {what}: {why}. `{SLOT} --status` shows who uses it{self.way}")
                    self.changed.wait(LOOK if first else None)
                self.began[me], self.alone = (time.monotonic(), room), alone
                if not short:
                    self.long[me] = time.monotonic() if self.long else 0
            finally:
                self.line.remove(me)
                self.changed.notify_all()
        try:
            yield
        finally:
            with self.changed:
                del self.began[me]
                self.long.pop(me, None)
                self.alone = False  # beside one that runs alone no other ends
                self.changed.notify_all()


def go_flags() -> str:
    """The user's own, and that no test is skipped because it has passed: go does not know what the programs read that a test starts."""
    flags = os.environ.get("GOFLAGS", "")
    if not flags and shutil.which("go"):  # `go env -w` may have set some, which this variable would hide
        flags = subprocess.run(["go", "env", "GOFLAGS"], cwd="/", env={**os.environ, "GOTOOLCHAIN": "local"}, capture_output=True, text=True).stdout
    return f"{flags.strip()} -count=1".strip()


def shares_target() -> bool:
    """Whether the user's settings of cargo name one folder for all builds. Cargo tells the copy and the checkout apart there by nothing but
    the times of their files, so it would run the code of one for the other."""
    for name in ("config.toml", "config"):
        with contextlib.suppress(OSError, ValueError):
            path = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo", name)
            if {"target-dir", "build-dir"} & {*tomllib.loads(path.read_text(encoding="utf-8")).get("build", {})}:
                return True
    return False


class Runner:
    """Runs commands in the copy: a time limit each, a few at once, all stopped when the gate stops."""

    def __init__(self, copy: Copy, there: bool = False, way: str = "") -> None:
        self.copy, self.way = copy, way
        turns, more, group = max(2, min(6, (os.cpu_count() or 2) // 2)), {}, None
        if there:
            jobs, own = os.environ.get("CARGO_BUILD_JOBS", ""), Path("/proc/self/cgroup")
            place = re.search(r"^0::(.*)", own.read_text(encoding="utf-8") if own.is_file() else "", re.M)
            turns = turns_there(jobs, memory_limit(place[1], CGROUPS) if place else 0)
            group = builds_in(place[1], CGROUPS) if place else None
            if jobs.isdigit():  # these take a process or a thread for each processor of the computer, unless they are told
                more = {name: os.environ.get(name, jobs) for name in ("LEAN_NUM_THREADS", "RUST_TEST_THREADS", "PYTEST_XDIST_AUTO_NUM_WORKERS")}
        self.limited, shared = ([], None) if there else limited()
        self.turns = Turns(turns, shared, way, lambda: waited(group))
        self.one_tlc = threading.Lock()  # each takes a core or two and up to a gigabyte, and other work runs on this machine
        self.running: dict[subprocess.Popen, End | None] = {}
        self.failed: dict[Path, int | None] = {}  # the log and the exit code of each check that failed and should not
        self.slot = None if there else shutil.which(SLOT)  # a job over there has its place and its limit
        self.count, self.stopped = 0, False
        self.lock = threading.Lock()
        self.env = {**os.environ, "ELAN_HOME": str(cache() / "elan"), "PATH": search_path(),
                    "PYTHONDONTWRITEBYTECODE": "1",  # what a program with an environment of its own, or `compileall`, writes all the same: Copy.put
                    "TMPDIR": str(copy.base / "tmp"), "LOGIC_CASES": str(MANY), "NO_COLOR": "1", "CARGO_TERM_COLOR": "never", "COLUMNS": "1000", **more}
        # what is made of a planted fault stays in the copy; and in a login over ssh `bash -c` would read the startup files first
        for name in (*TARGETS, "PYTHONPYCACHEPREFIX", "SSH_CLIENT", "SSH2_CLIENT", "SSH_CONNECTION", "SSH_TTY"):
            self.env.pop(name, None)
        if shares_target():
            self.env.update(dict.fromkeys(TARGETS, str(copy.base / "target")))

    def run(self, name: str, command, limit: int, *, values: dict | None = None, env: dict | None = None,
            stdin: Path | None = None, stdout: Path | None = None, heavy: bool = False, folder: Path | None = None,
            room: int = ROOM, again: bool = False, short: bool = False, end: End | None = None,
            after=lambda done: None) -> Done:
        """`command` is a manifest command: a list, or {"run": list, "dir": folder}. Output goes to a log file. When all jobs together
        took too much memory, and the check was ended for it or failed while another one was, it runs once `again`, alone. `end` may
        ask it to end: then it raises Ended, and counts nowhere. `after` gets what it said before the next check has its turn."""
        parts, where = (command["run"], self.copy.home / command["dir"]) if isinstance(command, dict) \
            else (command, self.copy.home)
        for key, value in (values or {}).items():
            parts = [part.replace("{" + key + "}", str(value)) for part in parts]
        with self.lock:
            self.count += 1
            log = self.copy.logs / f"{self.count:03}-{re.sub(r'[^A-Za-z0-9_.-]+', '-', name)[:100]}.log"  # the number tells them apart
        began = self.copy.base / "tmp" / f"began-{log.stem}"
        began.unlink(missing_ok=True)
        if heavy and self.slot:  # the limit counts from the moment the build has its slot
            parts = [self.slot, "sh", "-c", 'touch "$0" && exec "$@"', str(began), *parts]
        else:
            parts = [*self.limited, *parts]
        with self.turns.one(room, alone=again, short=short, end=end), open(log, "wb") as err, open(stdin or os.devnull, "rb") as source, \
                (open(stdout, "wb") if stdout else contextlib.nullcontext(err)) as out:
            err.write(f"$ {' '.join(parts)}\n".encode())
            err.flush()
            try:
                with self.lock:  # a stop comes before the start, or finds the check among those that run
                    if self.stopped:
                        raise Stopped
                    if end and end.asked:
                        raise Ended
                    child = subprocess.Popen(parts, cwd=folder or where, env={**self.env, **(env or {})}, stdin=source,
                                             stdout=out, stderr=err, start_new_session=True)
                    self.running[child] = end
                    (self.copy.base / "running").write_text(" ".join(str(one.pid) for one in self.running), encoding="ascii")
            except OSError as error:
                err.write(f"{error}\n".encode())
                self.failed[log] = 127
                done = Done(127, f"cannot run {parts[0]}: {error.strerror or error}", limit, log)
                after(done)
                return done
            code = self.wait(name, child, limit, began if heavy and self.slot else None, self.way)
            with self.lock:
                del self.running[child]
            if end and end.asked:
                end.over.wait()  # nothing writes after this line, and the next check finds nothing of this one
                err.write(f"\nlogic_gate: {ENOUGH}\n".encode())
                raise Ended
            text = log.read_text(encoding="utf-8", errors="replace").partition("\n")[2]
            ended, disturbed = code == 137 and ENDED in text[-1000:], code and DISTURBED in text[-1000:]
            once_more = (ended or disturbed) and self.turns.shared and not again
            if code and NO_MEMORY in text[-1000:]:  # it gave no answer, like a check that ran out of time
                code = None
            done = Done(code, re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text), limit, log)
            if not once_more:
                if code != 0:
                    self.failed[log] = code
                after(done)
        if once_more:
            say(f"{name} {'' if ended else 'failed while another job '}{NO_MEMORY}: it runs once more, alone")
            return self.run(name, command, limit, values=values, env=env, stdin=stdin, stdout=stdout, heavy=heavy, folder=folder,
                            again=True, short=short, end=end, after=after)
        return done

    def meant(self, done: Done) -> None:
        """This one was damaged on purpose, so it had to fail."""
        self.failed.pop(done.log, None)

    def ends(self) -> str:
        """The command and the last lines of each failed check, for whoever cannot open the logs."""
        found = []
        for log, code in sorted(self.failed.items()):
            first, *lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
            left = max(0, len(lines) - LOG_END)
            found += [f"--- {log.name}: {'it gave no answer' if code is None else f'exit code {code}'}", first[:LOG_WIDTH],
                      *([f"({left} lines before these)"] if left else []), *(line[:LOG_WIDTH] for line in lines[left:])]
        return "\n".join(found)

    @staticmethod
    def wait(name: str, child: subprocess.Popen, limit: int, began: Path | None, way: str) -> int | None:
        """The exit code; None when the check ran out of time. What other work takes from it does not count for that."""
        held = Held(child)
        if began:
            queued, said = time.monotonic(), False
            while child.poll() is None and not began.exists() and time.monotonic() - queued < 3600:
                if not said and time.monotonic() - queued > SLOT_QUIET:
                    said = True
                    say(f"waiting for a build slot, other builds run on this machine: `{SLOT} --status` shows them{way}")
                time.sleep(0.1)
            held.since(0)  # what the wrapper did until now
        start = last = time.monotonic()
        left = limit
        while left > 0 and last < start + MOST * limit:
            with contextlib.suppress(subprocess.TimeoutExpired):
                return child.wait(max(0.05, min(COUNTS, left, start + MOST * limit - last)))
            now = time.monotonic()
            left, last = left - (now - last) + held.since(now - last), now
        stop_groups(child)
        if last - start > limit + 1:
            say(f"{name}: other work held it back, so its limit of {limit} s came after {clock(last - start)}")
        return None

    def stop(self) -> None:
        with self.lock:
            self.stopped = True  # those that wait for their turn come to its end soon, and start nothing
        stop_groups(*self.running.copy())

    def end(self, ends: list[End]) -> None:
        """Ends the runs that listen to these, and keeps those from their start that wait for a turn. It returns when they are gone."""
        with self.lock:  # as for a stop
            for end in ends:
                end.asked = True
            children = [child for child, end in self.running.items() if end in ends]
        with self.turns.changed:
            self.turns.changed.notify_all()
        try:
            stop_groups(*children)
        finally:
            for end in ends:
                end.over.set()


def processes() -> dict[int, tuple[int, int]]:
    """The parent and the group of each process, but for those that are dead and only wait for their parent."""
    if sys.platform != "linux":
        listed = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid=", "-o", "pgid=", "-o", "stat="], capture_output=True, text=True, check=False).stdout
        rows = [line.split() for line in listed.splitlines()]
        return {int(pid): (int(parent), int(group)) for pid, parent, group, state, *_ in rows if state[0] != "Z"}
    found = {}
    for name in filter(str.isdigit, os.listdir("/proc")):  # a small image has no `ps`
        with contextlib.suppress(OSError):
            state, parent, group, *_ = Path("/proc", name, "stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()
            if state not in "ZX":
                found[int(name)] = int(parent), int(group)
    return found


def end_left(copy: Copy) -> None:
    """Ends what a gate that was killed left running in this copy. It would go on writing there; and go would keep what it builds now for
    the text that the file had then, for good and for every project. Only Linux says whose a process is."""
    noted, mark = copy.base / "running", f"TMPDIR={copy.base / 'tmp'}".encode()
    groups = {int(pid) for pid in noted.read_text(encoding="ascii").split()} if noted.is_file() else set()
    ours = set()
    for pid, (_, group) in processes().items() if groups else ():
        with contextlib.suppress(OSError):
            if group in groups and mark in Path("/proc", str(pid), "environ").read_bytes().split(b"\0"):
                ours.add(group)
    stop_groups(groups=ours)


def family(groups: set[int], ours: dict[int, int]) -> list[int]:
    """The processes of these groups and all that they started, also what has a group of its own. `ours` keeps those that were found, each
    with its group: whoever gets its number later has another one."""
    now, more = processes(), True
    while more:
        more = {pid: group for pid, (parent, group) in now.items() if pid not in ours and (group in groups or parent in ours)}
        ours.update(more)
    return [pid for pid, group in ours.items() if pid in now and now[pid][1] == group]


class Held:
    """How long other work held a check back. Linux says of each thread how long it ran and how long it waited for a processor."""

    def __init__(self, child: subprocess.Popen) -> None:
        self.groups, self.ours, self.known, self.ended = {child.pid}, {}, {}, 0.0

    def since(self, took: float) -> float:
        """Of the seconds since the last look, those that do not count: the share that its threads waited of the time in which they wanted
        to run. But no more than they waited, or a test that hangs and wakes up now and then would hardly count. What ended between two
        looks is seen in the processor time that its parent has of it, and waited like the others."""
        now, ended = {}, 0.0
        for pid in family(self.groups, self.ours) if sys.platform == "linux" else ():
            with contextlib.suppress(OSError, ValueError):
                ended += sum(map(int, Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()[13:15]))
                for thread in os.listdir(f"/proc/{pid}/task"):
                    with contextlib.suppress(OSError):
                        now[thread] = [int(x) / 1e9 for x in Path(f"/proc/{pid}/task/{thread}/schedstat").read_text(encoding="ascii").split()[:2]]
        ran, waited = (sum(max(0, its[n] - self.known.get(thread, (0, 0))[n]) for thread, its in now.items()) for n in (0, 1))
        unseen = max(0, ended - self.ended) / os.sysconf("SC_CLK_TCK")
        self.known, self.ended = now, ended
        return min(took * waited / (ran + waited), waited * (1 + unseen / ran) if ran else waited) if waited else 0


def stop_groups(*children: subprocess.Popen, groups: set[int] = frozenset()) -> None:
    """Ends these and all that they started, also what has a group of its own, such as a server that a test runs. It returns when they
    are gone: what still ran would write into the files of the next check. A process that has left them for good goes on, as the
    server of a compiler cache does: it has another parent and another group."""
    ours, groups = {}, {child.pid for child in children} | groups

    def send(sign: int) -> bool:
        found = family(groups, ours)
        for pid in found:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, sign)
        return bool(found)

    for sign in (signal.SIGTERM, signal.SIGKILL) if groups else ():
        some, until = send(sign), time.monotonic() + 5
        while time.monotonic() < until and (some if sign == signal.SIGKILL else any([child.poll() is None for child in children])):
            time.sleep(0.02)
            some = send(sign) if sign == signal.SIGKILL else some  # one that began meanwhile, too
    for child in children:
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.wait(1)


# ---------------------------------------------------------------- reading what the checkers print

HOLDS, BROKEN, FAILED, UNFINISHED = "holds", "broken", "failed", "unfinished"


@dataclass
class Result:
    """What one check says about one rule. FAILED: a safeguard refused it. UNFINISHED: no answer."""
    state: str
    text: str = ""


UNGUARDED = Result(UNFINISHED)  # an assumption that nothing can guard: the report says it with the assumption, and a repetition too


def out_of_time(done: Done) -> Result:
    return Result(UNFINISHED, done.tail() if NO_MEMORY in done.tail() else f"time limit after {done.limit} s")


def lines_with(text: str, results, end: str, name: str) -> list:
    """The lines in which the runner says that this test ended so: `pass` or `fail`."""
    style = RESULTS[results] if isinstance(results, str) else results
    return re.findall(style[end].replace("{test}", re.escape(name)), text, re.M)


def test_state(text: str, results, name: str) -> str:
    """HOLDS, BROKEN, or UNFINISHED when the runner printed no result for this test."""
    if lines_with(text, results, "fail", name):
        return BROKEN
    return HOLDS if lines_with(text, results, "pass", name) else UNFINISHED


def why_not(ran: list[tuple[Done, object]], name: str) -> str:
    """Why this test ran in none of these suites, each with its `results`: the reasons that they give, and the last line of the first one
    when there is none or something failed, too."""
    found = [reason for done, results in ran if isinstance(results, str)
             for reason in re.findall(REASONS[results].replace("{test}", re.escape(name)), done.out, re.M)]
    failed = any(done.code for done, _ in ran)
    return "; ".join([*([short("; ".join(dict.fromkeys(found)))] if found else []), *([ran[0][0].tail()] if failed or not found else [])])


def small(command, holds: list[str], others: list[str], cases: int, spread: bool = False):
    """The command of a suite with no more than a run of one test needs. `holds` are the test files that hold it, `others` those
    that do not. `cases` is how many cases it has where pytest runs it, else 0; `spread`: pytest takes several processes by itself."""
    words, folder = (command["run"], command["dir"]) if isinstance(command, dict) else (command, "")

    def names(word: str, files: list[str]) -> bool:
        return os.path.normpath(os.path.join(folder, word)) in map(os.path.normpath, files)
    if any(names(word, holds) for word in words):  # else it would run something else without them
        words = [word for before, word in zip(["", *words], words) if before.startswith("-") or not names(word, others)]
    at = max((n for n, word in enumerate(words, 1) if Path(word).name in ("pytest", "py.test")), default=0)
    if cases and at:
        told = words[at:]
        if cases <= FEW:
            several = [n for n, word in enumerate(told) if re.fullmatch(r"-n.*|--numprocesses(=.*)?", word)]
            for n in several:
                if told[n] in ("-n", "--numprocesses"):
                    told[n + 1:n + 2] = ["0"]
                else:
                    told[n] = "-n0"
            told = ["-n0", *told] if spread and not several else told
        words = [*words[:at], "-x", *told]
    return {**command, "run": words} if isinstance(command, dict) else words


NO_INPUT = "its property test fails; start its message with the rule's ID to see why here"
IN_MODEL = "in the TLA+ model, "
MISSED = f"; {FINAL} found this, {FAST} did not"


def counterexample(text: str, rule: str) -> str:
    """The input and both answers, from the last '<rule ID>: ...' line of the failing test."""
    found = []
    for line in text.splitlines():
        for part in re.split(rf"\b{re.escape(rule)}: ", line)[1:]:
            part = re.split(r"\\n|\\\"|[\"'`]\s*$", part)[0].strip()
            if part and not re.search(r"[{%$]\{?[a-z_]+[^ ]*|%[dvs]", part):  # the test's own source line
                found.append(part)
    return short(found[-1]) if found else NO_INPUT


STANDARD_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}


def axiom_words(name: str) -> str:
    if name == "sorryAx":
        return "`sorry`, a proof left open"
    if "native" in name or name in ("Lean.ofReduceBool", "Lean.ofReduceNat", "Lean.trustCompiler"):
        return "`native_decide`, which trusts the compiler"
    return f"the axiom `{name}`"


def judge_theorem(fact: dict | None, name: str, statement: str) -> str:
    """'' when the theorem proves what it must, on the standard axioms only."""
    if fact is None or not fact["theorem"]:
        return f"no theorem `{name}`"
    extra = [a for a in fact["axioms"] if a not in STANDARD_AXIOMS]
    if extra:
        return f"`{name}` uses {axiom_words(extra[0])}"
    if not fact["matches"]:
        return f"the type of `{name}` is not exactly `{statement}`"
    return ""


def judge_audit(rules: list[dict], facts: list[dict], statements: set[str]) -> tuple[dict[str, Result], list[str]]:
    """Per rule what Lean settled, and what is wrong with the project as a whole. `statements`: the modules that may
    hold a statement."""
    settled: dict[str, Result] = {}
    problems = [f"`{f['name']}` is a new axiom" for f in facts if f["kind"] == "axiom"]
    problems += [f"`{f['name']}` runs other code than the proofs are about (implemented_by or extern)"
                 for f in facts if f["kind"] == "override"]
    asked = {f["rule"]: f for f in facts if f["kind"] == "rule"}
    listed = {r["lean"]["statement"] for r in rules}
    problems += [f"no theorem settles the statement `{f['name']}`: no rule in the manifest names it"
                 for f in facts if f["kind"] == "statement" and f["name"] not in listed]
    named = {x for r in rules for x in (r["lean"].get("theorem"), r["lean"].get("reached"))}
    problems += [f"`{f['name']}` uses {axiom_words(f['axiom'])}" for f in facts
                 if f["kind"] == "uses" and f["axiom"] not in STANDARD_AXIOMS and f["name"] not in named]
    for rule in rules:
        lean, fact = rule["lean"], asked.get(rule["id"])
        if fact is None or not fact["statement"]:
            settled[rule["id"]] = Result(FAILED, f"`{lean['statement']}` is no `Rule` with `applies` and `holds`")
        elif fact["module"] not in statements:
            settled[rule["id"]] = Result(FAILED, f"`{lean['statement']}` is not in a statement file")
        elif "stuck" in lean:
            settled[rule["id"]] = Result(UNFINISHED, f"no proof yet: {lean['stuck']}")
        else:
            proof, against = fact["proof"], fact["against"]
            refuted = bool(against and against["matches"])
            wrong = judge_theorem(against if refuted else proof, lean["theorem"], lean["statement"])
            empty = judge_theorem(fact["reached"], lean["reached"], f"some input reaches {lean['statement']}")
            if wrong or empty:
                settled[rule["id"]] = Result(FAILED, wrong or f"the rule may be empty: {empty}")
            elif refuted:
                settled[rule["id"]] = Result(BROKEN, f"refuted in Lean by `{lean['theorem']}`")
            else:
                settled[rule["id"]] = Result(HOLDS)
    return settled, problems


def compare_cases(cases: list[str], product: list[str], model: list[str]) -> str:
    """'' when the code and the model answer every case the same, else the first difference."""
    for n, case in enumerate(cases):
        if n >= len(product) or n >= len(model):
            who, lines = ("the code", product) if n >= len(product) else ("the model", model)
            return f"{who} answered {len(lines)} of {len(cases)} cases; the first without an answer is {short(case)}"
        if product[n] != model[n] and parsed(product[n]) != parsed(model[n]):
            return f"case {n + 1} of {len(cases)}: {short(case)}, the code says {short(product[n])}, the model " \
                   f"says {short(model[n])}"
    if len(product) != len(cases) or len(model) != len(cases):
        return f"{len(cases)} cases, but {len(product)} answers of the code and {len(model)} of the model"
    return "" if cases else "the generator printed no case"


def stale_answers(saved: list[tuple], model: list[str], wanted: int, cases: dict) -> str:
    """'' when the saved answers are those the model gives now, enough of them and with every outcome."""
    for (case, answer), now in zip(saved, model):
        if parsed(now) != answer:
            return f"{short(compact(case))} is saved with {short(compact(answer))}, the model says {short(as_line(parsed(now)))}"
    if len(model) != len(saved):
        return f"the model answered {len(model)} of {len(saved)}"
    if len(saved) < wanted:
        return f"there are {len(saved)} of {wanted}"
    return rare_outcomes([compact(answer) for _, answer in saved], cases.get("outcome", "outcome"), dict.fromkeys(cases["outcomes"], 1))


def stale_runs(saved: dict[str, list[dict] | None], now: dict[str, list[dict]]) -> str:
    """'' when the saved runs are those the real code makes now, else the first difference."""
    for name in sorted({*saved, *now}):
        old, new = saved.get(name), now.get(name)
        if old is None or new is None:
            return f"the run `{name}` is {'not saved' if old is None else 'saved, but not recorded any more'}"
        for n in range(max(len(old), len(new))):
            if old[n:n + 1] != new[n:n + 1]:
                was, is_ = (short(compact(x[n])) if n < len(x) else "nothing" for x in (old, new))
                return f"event {n + 1} of the run `{name}` is saved as {was}, the real code now does {is_}"
    return ""


def pick(asked: list[str], answers: list[str], key: str, wanted: dict) -> list[int]:
    """The numbers of SAVED cases: some of every wanted outcome, however rare, then the first ones."""
    kinds: dict[str, list[int]] = {name: [] for name in wanted}
    for n, answer in enumerate(map(parsed, answers)):
        name = str(answer.get(key)) if isinstance(answer, dict) else ""
        if name in kinds and len(kinds[name]) < SAVED // (2 * len(kinds)):
            kinds[name].append(n)
    chosen = {n for numbers in kinds.values() for n in numbers}
    for n in range(len(asked)):
        if len(chosen) >= SAVED:
            break
        chosen.add(n)
    return sorted(chosen)


def filled(values: list) -> list[str]:
    """The values as JSON with commas between them, as many in a line as SAVED_WIDTH allows; one that is longer stays alone."""
    lines: list[str] = []
    for text in map(compact, values):
        if lines and len(lines[-1]) + len(text) + 3 <= SAVED_WIDTH:  # 3: the comma before it and the two brackets
            lines[-1] += f",{text}"
        else:
            lines.append(text)
    return lines


def rows(pairs: list[tuple]) -> list[str]:
    """The saved cases: each line a JSON list of [case, answer]."""
    return [f"[{line}]\n" for line in filled([list(x) for x in pairs])]


def run_text(events: list[dict]) -> str:
    """A saved run: one JSON list, on more than one line when it is long."""
    return "[" + ",\n".join(filled(events)) + "]\n"


def as_line(case) -> str:
    """A saved case as the generator printed it: JSON, or plain text."""
    return case if isinstance(case, str) else compact(case)


def compact(value) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def bent(value):
    """Another answer of the same shape: one number or one text in it is different. None when there is neither."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, (int, float)):
        return value + 1
    if isinstance(value, str):
        return value + "x"
    items = list(value.items()) if isinstance(value, dict) else list(enumerate(value)) if isinstance(value, list) else []
    for kinds in ((int, float), (str,), (dict, list)):  # a number first: every reader takes another number
        for key, item in items:
            if isinstance(item, kinds) and bent(item) is not None:
                new = dict(value) if isinstance(value, dict) else list(value)
                new[key] = bent(item)
                return new
    return None


def parsed(line: str):
    try:
        return json.loads(line)
    except ValueError:
        return line


def rare_outcomes(answers: list[str], key: str, wanted: dict[str, int]) -> str:
    """'' when every outcome appears often enough."""
    seen = Counter(str(answer.get(key)) for answer in map(parsed, answers) if isinstance(answer, dict))
    few = [f"`{name}` {seen[name]} times, at least {least} wanted" for name, least in wanted.items() if seen[name] < least]
    return "the cases do not reach every outcome: " + ", ".join(few) if few else ""


def world_state(done: Done, who: str) -> Result:
    """Both checkers print the same words and use TLC's exit codes: 0 no error; 12 a broken invariant; 13 a broken temporal
    or action property."""
    if done.late:
        return out_of_time(done)
    if done.code == 0 and "No error has been found" in done.out:
        return Result(HOLDS)
    if done.code in (12, 13):
        steps = re.findall(r"^State \d+: <?(\w+)", done.out, re.M)[1:]
        return Result(BROKEN, "after " + ", ".join(steps) if steps else "in the first state")
    if done.code and re.search(r"OutOfMemoryError|ran out of memory|Java heap space", done.out):
        return Result(UNFINISHED, f"{who} needs more memory than {MEMORY} for it")
    errors = re.findall(r"^(?:Error: |\*\*\* Errors?: ).*(?:\n.+)?", done.out, re.M)
    return Result(FAILED, f"{who} could not check it: {short(errors[0]) if errors else done.tail()}")


def warnings_in(text: str) -> list[str]:
    """What a checker warns about, but for TLC's advice to take the garbage collector that uses every core."""
    return [short(x) for x in re.findall(r"^Warning: (.+)", text, re.M) if "UseParallelGC" not in x]


def never_taken(text: str) -> list[str]:
    """The actions the model never takes, from the last coverage the checker printed."""
    last = text.rpartition("The coverage statistics at")[2]
    seen: Counter = Counter()
    for name, count in re.findall(r"^<(\w+) line [^>]*>: \d+:(\d+)", last, re.M):
        seen[name] += int(count)
    return [name for name, count in seen.items() if count == 0]


def judge_run(done: Done, events: int, who: str = FAST) -> Result:
    """HOLDS: the model accepts the recorded run. BROKEN: it refuses it. Only the words of the run module count, so a
    crash of the checker never reads as a refusal."""
    if done.late:
        return out_of_time(done)
    said = re.search(r'RUN (ACCEPTED, events (\d+)|REFUSED at event (\d+: .*?))"?$', done.out, re.M)
    if done.code == 0 and said and said[2]:
        return Result(HOLDS) if int(said[2]) == events \
            else Result(FAILED, f"the model read {said[2]} of {events} events")
    if done.code == 0 and said:
        return Result(BROKEN, "refused at event " + short(said[3].replace('\\"', '"')))  # a text inside a text
    if done.code in (12, 13):
        found = re.search(r"^Error: (.* (?:is|was|were) violated)", done.out, re.M)
        return Result(BROKEN, found[1] if found else "a promise is violated")
    found = world_state(done, who)
    return Result(FAILED, "the run module printed neither RUN ACCEPTED nor RUN REFUSED") if found.state == HOLDS else found


def damaged(events: list[dict], harm: dict) -> list[dict]:
    """A copy of a recorded run with one thing wrong. Stop when there is nothing to damage."""
    where = next((n for n, e in enumerate(events) if all(e.get(k) == v for k, v in harm["at"].items())), None)
    if where is None:
        raise Stop(f"no event {json.dumps(harm['at'])}")
    event, rest = events[where], events[where + 1:]
    if harm["do"] == "drop":
        result = events[:where] + rest
    elif harm["do"] == "double":
        result = events[:where] + [event, event] + rest
    elif harm["do"] == "swap":
        result = events[:where] + rest[:1] + [event] + rest[1:]
    else:
        result = events[:where] + [{**event, **harm["set"]}] + rest
    if result == events:
        raise Stop(f"{harm['do']} at {json.dumps(harm['at'])} changes nothing")
    return result


def spots(text: str, fault: dict) -> str:
    """'' when a fault can be planted: its text is there exactly once, and it changes something."""
    count = text.count(fault["find"])
    if count != 1:
        return f"its text is {'not' if not count else f'{count} times'} in {fault['file']}"
    return "it changes nothing" if fault["find"] == fault["replace"] else ""


# ---------------------------------------------------------------- the audit of a Lean project

AUDIT = r"""import Lean
%(imports)s
/-! Written by @PLUGIN@-logic-gate. It prints facts, one JSON object per line; the gate judges them. -/
open Lean Meta Elab Command

namespace LogicGate

def roots : List Name := [%(roots)s]
def standard : List Name := [``propext, ``Classical.choice, ``Quot.sound]

def fact (kind : String) (fields : List (String × Json)) : IO Unit :=
  IO.println ("LOGIC " ++ (Json.mkObj (("kind", .str kind) :: fields)).compress)

/-- `Rule α` with exactly the two fields of the template. -/
def isRule (env : Environment) (type : Expr) : Bool :=
  match type.getAppFn with
  | .const name _ => isStructure env name && getStructureFields env name == #[`applies, `holds]
  | _ => false

/-- The theorem `name`, its axioms, and whether its type is `expected`. -/
def theoremFact (name : Name) (expected : Expr) : MetaM Json := do
  let some info := (← getEnv).find? name | return .null
  let same ← try withoutModifyingState (isDefEq info.type expected) catch _ => pure false
  let axioms ← collectAxioms name
  return Json.mkObj [("theorem", .bool (info matches .thmInfo _)), ("matches", .bool same),
    ("axioms", toJson (axioms.map toString))]

def ruleFact (rule : String) (statement proof reached : Name) : MetaM Unit := do
  let env ← getEnv
  let base := [("rule", .str rule)]
  let some info := env.find? statement | fact "rule" (base ++ [("statement", .bool false)])
  unless isRule env info.type && info matches .defnInfo _ do
    fact "rule" (base ++ [("statement", .bool false)])
    return
  let module := (env.getModuleIdxFor? statement).bind fun i => env.header.moduleNames[i.toNat]?
  let it := mkConst statement
  let input := info.type.appArg!
  let (always, some') ← withLocalDeclD `x input fun x => do
    let applies := (mkApp (← mkProjection it `applies) x)
    let holds := (mkApp (← mkProjection it `holds) x)
    let always ← mkForallFVars #[x] (← mkArrow applies holds)
    let some' ← mkAppM ``Exists #[← mkLambdaFVars #[x] applies]
    return (always, some')
  fact "rule" (base ++ [("statement", .bool true), ("module", .str (toString (module.getD .anonymous))),
    ("proof", ← theoremFact proof always), ("against", ← theoremFact proof (mkNot always)),
    ("reached", ← theoremFact reached some')])

run_cmd do
  let env ← getEnv
  let modules := env.header.moduleNames.toList.filter fun m => roots.any (·.isPrefixOf m)
  fact "modules" [("names", toJson (modules.map toString))]
  let mut dirty := 0
  for module in modules do
    let some index := env.getModuleIdx? module | continue
    for info in env.header.moduleData[index.toNat]!.constants do
      if info matches .axiomInfo _ then fact "axiom" [("name", .str (toString info.name))]
      if info matches .defnInfo _ then
        if isRule env info.type then
          fact "statement" [("name", .str (toString info.name)), ("module", .str (toString module))]
      let other := (Lean.Compiler.getImplementedBy? env info.name).map toString
      if info.name matches .str _ "ctorIdx" then continue  -- Lean writes it for every inductive type
      if isExtern env info.name || (other.isSome && !(other.getD "").endsWith "_unsafe_rec") then
        fact "override" [("name", .str (toString info.name))]
      if dirty < 20 then
        for a in ← liftCoreM (collectAxioms info.name) do
          unless standard.contains a do
            dirty := dirty + 1
            fact "uses" [("name", .str (toString info.name)), ("axiom", .str (toString a))]
  liftTermElabM do
%(rules)s
  fact "end" []

end LogicGate
"""


def audit_text(lean: dict, rules: list[dict]) -> str:
    calls = [f"    ruleFact {json.dumps(r['id'])} `{r['lean']['statement']} `{r['lean'].get('theorem', 'none')} "
             f"`{r['lean'].get('reached', 'none')}" for r in rules]
    return AUDIT % {"imports": "\n".join(f"import {name}" for name in lean["modules"]),
                    "roots": ", ".join(f"`{name}" for name in lean["modules"]), "rules": "\n".join(calls or ["    pure ()"])}

# ---------------------------------------------------------------- the gate


class Gate:
    def __init__(self, manifest: Manifest, copy: Copy, args: argparse.Namespace, facts: Facts, there: bool = False) -> None:
        self.m, self.copy, self.args, self.facts, self.there = manifest, copy, args, facts, there
        self.runner = Runner(copy, there, way_out(args))
        if any(Path(name).name in ("go.mod", "go.work") for name in facts.names):
            self.runner.env["GOFLAGS"] = go_flags()
        self.kinds = set(args.kind or KINDS)
        self.rules = [r for r in manifest.rules if not args.rule or r["id"] in args.rule]
        self.seed = args.seed if args.seed is not None else secrets.randbelow(10**9)
        self.results: dict[str, dict[str, Result]] = {r["id"]: {} for r in self.rules}
        self.places: dict[tuple[str, str], int] = {}
        self.turn = itertools.count(1)  # of the TLA+ checkers
        self.links: dict[str, Result] = {}  # cases:<name> and runs:<name>: is the model still the code?
        self.confirmed: dict[str, Result] = {}  # runs:<name>: what TLC says about the runs that everystate accepted
        self.recorded: dict[str, dict[str, list[dict]]] = {}  # model -> its recorded runs
        self.problems: list[Result] = []  # what no single rule carries
        self.suites: dict[int, Done] = {}
        self.assumed: list[str] = []
        links = {f"cases:{r['lean']['cases']}" for r in self.rules if "lean" in r} \
            | {f"runs:{r['tla']['model']}" for r in self.rules if "tla" in r}
        self.keeps = [k for k in manifest.keeps() if k.link in links]
        self.stale: dict[str, Result] = {}  # what is saved for the project's own tests: is it still the proved side?
        names = {r["id"] for r in manifest.rules} - {r["id"] for r in self.rules}  # not picked with --rule
        picked = ({**f, "noticed_by": [n for n in f["noticed_by"] if n not in names]} for f in manifest.faults
                  if not names or any(r["id"] in f["noticed_by"] for r in self.rules))
        self.planned, known = list(picked), {r["id"] for r in manifest.rules if "known_broken" in r}
        # a test that fails already cannot notice a fault: it is planted again when the mark is gone
        self.waiting = [f"`{f['id']}` ({', '.join(f'`{n}`' for n in f['noticed_by'] if n in known)})" for f in self.planned
                        if known & {*f["noticed_by"]}]
        self.planned = [f for f in self.planned if not known & {*f["noticed_by"]}]
        self.faults = "none listed" if not self.planned and not self.waiting else "not run (quick)"
        self.pool = ThreadPoolExecutor(64)
        self.used: set[str] = set()  # the tools that ran
        self.warned: set[str] = set()
        self.lasts = False  # whether a repetition could not make the report better

    def put(self, rules: list[dict], check: str, result: Result, place: int = 0) -> None:
        """Keep the worst: a check that failed once is not made good by a later step. Of two that are equally bad the lower
        place is told, so the report does not depend on which of two checks side by side ends first."""
        order = (HOLDS, UNFINISHED, FAILED, BROKEN)
        with self.runner.lock:
            for rule in rules:
                key = (rule["id"], check)
                old = self.results[rule["id"]].get(check)
                if old is None or (order.index(result.state), -place) > (order.index(old.state), -self.places[key]):
                    self.results[rule["id"]][check], self.places[key] = result, place

    def work(self, what):
        """Does it in a thread, since a signal interrupts the main one wherever it is, also while a check is being started."""
        return self.pool.submit(what).result()

    def each(self, work, items) -> list:
        """An error of one comes at once, and not after those before it."""
        jobs = [self.pool.submit(work, item) for item in items]
        for job in as_completed(jobs):
            job.result()
        return [job.result() for job in jobs]

    def run(self) -> None:
        lean = [r for r in self.rules if "lean" in r]
        chains = []
        if self.there:
            self.load_crates()
        if self.prepare():
            if "property" in self.kinds:
                chains.append(self.property_tests)
            if lean and self.kinds & {"lean", "cases"}:
                chains.append(lambda: self.lean_and_cases(lean))
            for model in self.m.tla:
                rules = [r for r in self.rules if "tla" in r and r["tla"]["model"] == model["name"]]
                if rules and self.kinds & {"tla", "runs"}:
                    chains.append(lambda model=model, rules=rules: self.tla(model, rules))
            self.each(lambda chain: chain(), chains)
            self.saved()
            if self.planned or self.waiting:
                self.planted()
        if self.facts.changed is None:
            self.problems.append(Result(UNFINISHED, ""))

    def load_crates(self) -> None:
        """`cargo test --offline` takes the crates that cargo has loaded here already. Another computer may never have seen them."""
        wanted = {}
        for command in self.m.commands():
            words, folder = (command["run"], command["dir"]) if isinstance(command, dict) else (command, ".")
            if {"--offline", "--frozen"} & set(" ".join(words).split()) and re.search(r"(^|[\s/])cargo\s", " ".join(words)):
                named = re.search(r"--manifest-path[ =](\S+)", " ".join(words))
                wanted[folder, named[1] if named else ""] = None
        for folder, named in wanted:
            say("cargo: loads the crates")
            done = self.runner.run("load-crates", {"dir": folder, "run": ["cargo", "fetch", "--locked", "--config", "net.offline=false",
                                                                         *(["--manifest-path", named] if named else [])]}, 900)
            if done.code != 0:
                raise NotThere(f"cargo cannot load the crates there: {out_of_time(done).text if done.late else done.tail()}")

    def prepare(self) -> bool:
        """What the copy needs once, such as installed packages: again only when the inputs change."""
        stamps = self.copy.base / "prepare.json"
        known = json.loads(stamps.read_text(encoding="utf-8")) if stamps.exists() else {}
        for step in self.m.prepare:
            key = json.dumps([str(self.copy.home), step["command"]])
            state, heavy = hashlib.sha256(), builds(step["command"])
            for name in step["inputs"]:
                path = self.copy.home / name
                text = path.read_bytes() if path.is_file() else b"-"
                state.update(text)
                heavy = heavy or bool(NATIVE.search(text))
            if known.get(key) == state.hexdigest():
                continue
            done = self.runner.run("prepare", step["command"], step.get("timeout", 900), heavy=heavy)
            if done.code != 0:
                why = out_of_time(done).text if done.late else done.tail()
                if self.there:  # as when it needs an environment that somebody made by hand
                    raise NotThere(f"`prepare` failed there: {why}")
                self.problems.append(Result(UNFINISHED, f"nothing ran: `prepare` failed: {why}"))
                return False
            known[key] = state.hexdigest()
            stamps.write_text(json.dumps(known), encoding="utf-8")
        return True

    # property tests and the guards of the assumptions

    def property_tests(self) -> None:
        wanted = [n for n, suite in enumerate(self.m.tests) if not self.args.rule or self.in_suite(n, self.rules)
                  or any(self.holds_test(n, k.test) for k in self.keeps)]
        self.each(self.suite, wanted)
        for rule in self.rules:
            self.put([rule], "property", self.tests_of(rule, list(self.suites.items())))
        for n in wanted:
            done, suite = self.suites[n], self.m.tests[n]
            tests = [t for r in self.m.rules for t in r["tests"]] + [k.test for k in self.m.keeps()]
            if done.code not in (0, None) and not any(
                    test_state(done.out, suite["results"], t) == BROKEN for t in tests) and any(
                    test_state(done.out, suite["results"], t) == HOLDS for t in tests):
                self.problems.append(Result(FAILED, f"the test command of {suite['files'][0]} exited {done.code}, "
                                                    f"but no test of a rule failed: {done.tail()}"))
        if not self.args.rule:
            for assumption in self.m.assumptions:
                self.assumption(assumption)

    def in_suite(self, n: int, rules: list[dict]) -> bool:
        return any(self.holds_test(n, test) for rule in rules for test in rule["tests"])

    def holds_test(self, n: int, test: str) -> bool:
        return any(self.in_file(name, test) for name in self.m.tests[n]["files"])

    def in_file(self, name: str, test: str) -> bool:
        return bool(re.search(rf"{re.escape(test)}(?!\w)", (self.copy.home / name).read_text(encoding="utf-8")))

    def suite(self, n: int) -> None:
        suite = self.m.tests[n]
        say(f"property tests: {suite['files'][0]}")
        self.suites[n] = self.runner.run(f"tests-{n + 1}", suite["command"], suite.get("timeout", 600))
        if self.there:
            self.ran_there(n)

    def ran_there(self, n: int) -> None:
        """A test that did not run there may run here, as when it needs a variable, which does not go along. That is known as soon as the
        last suite that holds it has ended. One that ran out of time counts there as here."""
        tests = [t for rule in self.rules for t in rule["tests"]] + [k.test for k in self.keeps]
        if not self.args.rule:
            tests += [a["guard"]["test"] for a in self.m.assumptions if "test" in a.get("guard", {})]
        for test in tests:
            homes = [m for m in range(len(self.m.tests)) if self.holds_test(m, test)]
            ran = [(self.suites[m], self.m.tests[m]["results"]) for m in homes if m in self.suites]
            if n in homes and len(ran) == len(homes) and not any(
                    done.late or test_state(done.out, results, test) != UNFINISHED for done, results in ran):
                raise NotThere(f"the test {test} did not run there: {why_not(ran, test)}")

    def tests_of(self, rule: dict, suites: list[tuple[int, Done]]) -> Result:
        """What the finished runs, each with the number of its suite, say about the tests of one rule."""
        worst = Result(HOLDS)
        for test in rule["tests"]:
            states = [test_state(done.out, self.m.tests[n]["results"], test) for n, done in suites]
            if BROKEN in states:
                return Result(BROKEN, counterexample(suites[states.index(BROKEN)][1].out, rule["id"]))
            if HOLDS not in states:
                homes = [done for n, done in suites if self.in_suite(n, [rule])]
                late = next((done for done in homes if done.late), None)
                worst = out_of_time(late) if late else Result(
                    UNFINISHED, f"the test {test} did not run: {homes[0].tail() if homes else 'no suite holds it'}")
        return worst

    # what is saved for the project's own tests

    def saved(self) -> None:
        """The saved answers and runs must be those of the proved side, and the test that reads them must pass and read them."""
        for keep in self.keeps:
            there = (self.copy.home / keep.place).exists()
            stale = self.stale.get(keep.link, Result(HOLDS)) if there else Result(FAILED, "nothing is saved yet: run `@PLUGIN@-logic-gate save`")
            if stale.state != HOLDS:
                self.problems.append(Result(stale.state, f"{keep.what}: {stale.text}"))
                continue
            if "property" not in self.kinds:
                continue
            homes = [n for n in self.suites if self.holds_test(n, keep.test)]
            states = [test_state(self.suites[n].out, self.m.tests[n]["results"], keep.test) for n in homes]
            if BROKEN in states:
                if self.links.get(keep.link, Result(HOLDS)).state == HOLDS:  # else the difference is in the report already
                    self.problems.append(Result(FAILED, f"`{keep.test}` fails: the code no longer does what is saved in "
                                                        f"{keep.place}. {SAVE}"))
            elif HOLDS not in states:
                late = next((self.suites[n] for n in homes if self.suites[n].late), None)
                self.problems.append(Result(UNFINISHED, out_of_time(late).text) if late else
                                     Result(FAILED, f"the test `{keep.test}` of {keep.what} did not run"))
            elif self.args.full:
                self.reads(keep, homes[0])

    def reads(self, keep: Keep, n: int) -> None:
        """One saved thing damaged, in the copy: a test that still passes does not read it."""
        say(f"damaged: {keep.what}")
        if keep.link.startswith("cases:"):
            path = self.copy.home / keep.place
            pairs = saved_cases(path) or []
            changed = bent(pairs[-1][1]) if pairs else None
            text = "".join(rows([*pairs[:-1], (pairs[-1][0], changed)])) if changed is not None else ""
        else:
            path = sorted((self.copy.home / keep.place).glob("*.json"))[-1]
            text = run_text((saved_run(path) or [])[:-1])
        original = path.read_bytes()
        try:
            path.write_text(text, encoding="utf-8")
            suite = self.m.tests[n]
            done = self.tests(f"damaged-{keep.link}", n, (keep.test,) if "only" in suite else ())
        finally:
            path.write_bytes(original)
        state = test_state(done.out, suite["results"], keep.test)
        if state == BROKEN:
            self.runner.meant(done)
        if done.late or state != BROKEN:
            self.problems.append(out_of_time(done) if done.late else Result(
                FAILED, f"`{keep.test}` passes although {keep.place} was damaged: it does not compare all of it"
                if state == HOLDS else f"`{keep.test}` did not run on a damaged {keep.place}: {done.tail()}"))

    def answers_again(self, cases: dict) -> Result:
        """HOLDS when the saved answers are still the answers of the model."""
        path = self.copy.home / cases["saved"]["file"]
        saved = saved_cases(path) if path.is_file() else None
        if not saved:
            return Result(FAILED, "nothing is saved yet: run `@PLUGIN@-logic-gate save`")
        self.case_file(cases, "saved").write_text("".join(as_line(case) + "\n" for case, _ in saved), encoding="utf-8")
        done = self.answer(cases, "model", "saved")
        if done.code != 0:
            return out_of_time(done) if done.late else Result(FAILED, f"the model's program fails: {done.tail()}")
        wrong = stale_answers(saved, lines_of(self.case_file(cases, "saved-model")), min(SAVED, cases.get("count", 200_000)), cases)
        return Result(FAILED, f"{wrong}. Changed on purpose: run `@PLUGIN@-logic-gate save`. Else fix the model") if wrong else Result(HOLDS)

    def runs_again(self, model: dict, runs: dict[str, list[dict]]) -> Result:
        """HOLDS when the runs the real code makes now are the saved ones."""
        saved = {path.stem: saved_run(path) for path in (self.copy.home / model["runs"]["saved"]["dir"]).glob("*.json")}
        if not saved:
            return Result(FAILED, "nothing is saved yet: run `@PLUGIN@-logic-gate save`")
        wrong = stale_runs(saved, runs)
        return Result(FAILED, f"{wrong}. {SAVE}") if wrong else Result(HOLDS)

    def save(self) -> tuple[dict[Path, str], list[str], list[str]]:
        """The files to write, what they hold, and what stands in the way: only what code and model agree on is saved."""
        files, notes, wrong = {}, [], []
        if not self.prepare():
            return files, notes, [p.text for p in self.problems]
        problems = [lean_problem() if self.m.cases else "", everystate_problem() if self.m.tla else ""]
        if any(problems):
            raise Stop("; ".join(f"{p}: {SETUP}" for p in problems if p))
        built = self.build_lean() if self.m.cases else Result(HOLDS)
        for cases in self.m.cases:
            state = built if built.state != HOLDS else self.product(cases)
            state = self.against_model(cases) if state.state == HOLDS else state
            if state.state != HOLDS:
                wrong.append(f"cases {cases['name']}: {state.text}")
                continue
            asked, answers = lines_of(self.case_file(cases, "jsonl")), lines_of(self.case_file(cases, "model"))
            key = cases.get("outcome", "outcome")
            numbers = pick(asked, answers, key, cases["outcomes"])
            pairs = [(parsed(asked[n]), parsed(answers[n])) for n in numbers]
            seen = Counter(str(a.get(key)) for _, a in pairs if isinstance(a, dict))
            files[Path(cases["saved"]["file"])] = "".join(rows(pairs))
            notes.append(f"{cases['saved']['file']}: {len(pairs)} cases ({', '.join(f'{k} {v}' for k, v in sorted(seen.items()))})")
        for model in self.m.tla:
            state, runs = self.record(model)
            if state.state == HOLDS:
                state = self.accepted(model, runs)
            if state.state != HOLDS:
                wrong.append(f"tla {model['name']}: {state.text}")
                continue
            folder = Path(model["runs"]["saved"]["dir"])
            files.update({folder / f"{name}.json": run_text(events) for name, events in runs.items()})
            notes.append(f"{folder}: {len(runs)} runs ({', '.join(runs)})")
        return files, notes, wrong

    def assumption(self, assumption: dict) -> None:
        text, guard, where = assumption["text"], assumption.get("guard", {}), ""
        if "test" in guard:
            states = [test_state(d.out, self.m.tests[n]["results"], guard["test"]) for n, d in self.suites.items()]
            where = f"`{guard['test']}`"
            if BROKEN in states:
                self.problems.append(Result(FAILED, f"an assumption does not hold: {text} ({where} fails)"))
            elif HOLDS not in states:
                late = any(d.late for d in self.suites.values())
                self.problems.append(Result(UNFINISHED if late else FAILED, f"the guard {where} of an assumption did "
                                     f"not run{'' if late else ': no such test'}"))
        elif "alert" in guard and "file" in guard:
            where = f"the alert `{guard['alert']}`"
            path = self.copy.home / guard["file"]
            if not path.is_file() or guard["alert"] not in path.read_text(encoding="utf-8", errors="replace"):
                self.problems.append(Result(FAILED, f"{where} that guards an assumption is not in {guard['file']}"))
        elif "none" in guard:
            self.problems.append(UNGUARDED)
            where = f"none, {guard['none']}"
        else:
            self.problems.append(Result(FAILED, f"an assumption has no guard (a test, or an alert and its file): {text}"))
        self.assumed.append(f"{text} (guard: {where or 'none'})")

    # Lean and the shared cases

    def lean_and_cases(self, rules: list[dict]) -> None:
        sets = [c for c in self.m.cases if c["name"] in {r["lean"]["cases"] for r in rules}]
        answers = [self.pool.submit(self.product, c) for c in sets] if "cases" in self.kinds else []
        problem = lean_problem()
        if problem:
            self.put(rules, "Lean", Result(UNFINISHED, f"{problem}: {SETUP}"))
            return
        self.used.add(f"Lean {LEAN}")
        built = self.build_lean()
        if built.state != HOLDS:
            self.put(rules, "Lean", built)
        elif "lean" in self.kinds:
            self.audit(rules)
        for cases, answer in zip(sets, answers):
            link = f"cases:{cases['name']}"
            self.links[link] = answer.result() if answer.result().state != HOLDS else self.against_model(cases)
            self.stale[link] = self.answers_again(cases)

    def lake(self, name: str, *args: str) -> Done:
        return self.runner.run(name, ["lake", *args], self.m.lean.get("timeout", 900), folder=self.copy.home / self.m.lean["dir"])

    def build_lean(self) -> Result:
        say("Lean: build")
        done = self.lake("lean-build", "build")
        if done.late:
            return out_of_time(done)
        if done.code:
            errors = [x for x in re.findall(r"^error: (.*)", done.out, re.M)]
            return Result(FAILED, f"the build fails: {short(errors[0]) if errors else done.tail()}")
        return Result(HOLDS)

    def audit(self, rules: list[dict]) -> None:
        say("Lean: audit")
        folder = self.copy.home / self.m.lean["dir"]
        (self.copy.base / "Audit.lean").write_text(audit_text(self.m.lean, rules), encoding="utf-8")
        done = self.lake("lean-audit", "env", "lean", str(self.copy.base / "Audit.lean"))
        facts = [json.loads(x[6:]) for x in done.out.splitlines() if x.startswith("LOGIC ")]
        if done.late or done.code or not facts or facts[-1]["kind"] != "end":
            errors = re.findall(r"error[:(].*", done.out)
            self.put(rules, "Lean", out_of_time(done) if done.late
                     else Result(FAILED, f"the audit fails: {short(errors[0]) if errors else done.tail()}"))
            return
        modules = {name for f in facts if f["kind"] == "modules" for name in f["names"]}
        files = {str(Path(x).with_suffix("")).replace("/", "."): x for x in walk(folder)
                 if x.endswith(".lean") and x != "lakefile.lean"}
        everyone = [r for r in self.m.rules if "lean" in r]
        statements = {str(Path(x).relative_to(self.m.lean["dir"]).with_suffix("")).replace("/", ".")
                      for x in self.m.lean["statements"]}
        settled, problems = judge_audit(rules, [f for f in facts if f["kind"] != "statement" or f["name"] not in
                                                {r["lean"]["statement"] for r in everyone}], statements)
        problems += [f"{files[name]} is not part of the audited modules" for name in sorted(set(files) - modules)]
        for rule in rules:
            self.put([rule], "Lean", settled[rule["id"]])
        self.problems += [Result(FAILED, f"Lean: {text}") for text in problems]
        if self.args.full:
            say("Lean: second kernel check")
            done = self.lake("lean-kernel", "env", "leanchecker", *sorted(modules))
            if done.code != 0:
                self.put(rules, "Lean", out_of_time(done) if done.late
                         else Result(FAILED, f"the second kernel check refuses it: {done.tail()}"))

    def case_file(self, cases: dict, what: str) -> Path:
        folder = self.copy.base / "cases"
        folder.mkdir(exist_ok=True)
        return folder / f"{re.sub(r'[^A-Za-z0-9_-]', '-', cases['name'])}.{what}"

    def product(self, cases: dict) -> Result:
        """Fresh cases, answered by the real code."""
        count = cases.get("count", 200_000)
        say(f"shared cases {cases['name']}: {count}, seed {self.seed}")
        done = self.runner.run(f"cases-{cases['name']}", cases["generate"], cases.get("timeout", 600),
                               values={"count": count, "seed": self.seed}, stdout=self.case_file(cases, "jsonl"))
        if done.code != 0:
            return out_of_time(done) if done.late else Result(FAILED, f"the case generator fails: {done.tail()}")
        got = len(lines_of(self.case_file(cases, "jsonl")))
        if got != count:
            return Result(FAILED, f"the generator printed {got} of {count} cases")
        done = self.answer(cases, "product")
        if done.code != 0:
            return out_of_time(done) if done.late else Result(
                FAILED, f"the adapter of the code fails after {len(lines_of(self.case_file(cases, 'product')))} of "
                f"{count} cases: {done.tail()}")
        return Result(HOLDS)

    def answer(self, cases: dict, who: str, asked: str = "jsonl") -> Done:
        """The cases in one file answered by the code or the model, into another."""
        name = who if asked == "jsonl" else f"{asked}-{who}"
        return self.runner.run(f"cases-{cases['name']}-{name}", cases[who], cases.get("timeout", 600),
                               stdin=self.case_file(cases, asked), stdout=self.case_file(cases, name))

    def against_model(self, cases: dict) -> Result:
        done = self.answer(cases, "model")
        if done.code != 0:
            return out_of_time(done) if done.late else Result(FAILED, f"the model's program fails: {done.tail()}")
        asked, code, model = (lines_of(self.case_file(cases, x)) for x in ("jsonl", "product", "model"))
        wrong = compare_cases(asked, code, model) or rare_outcomes(code, cases.get("outcome", "outcome"),
                                                                   cases["outcomes"])
        return Result(FAILED, f"{wrong} (seed {self.seed})") if wrong else Result(HOLDS)

    # TLA+

    def checker(self, name: str, model: dict, module: str, config: str, limit: int, *, text: str | None = None, workers: int = 1,
                more: tuple[str, ...] = (), events: list[dict] | None = None, final: bool = False) -> Done:
        """One run of everystate, or with `final` of TLC, never two of those at a time. With `text`, `config` is the name of a
        configuration written for this run. All that the gate writes for it goes into a folder of its own, because many runs go
        on side by side and models may share a folder."""
        folder, who = self.copy.home / model["dir"], FINAL if final else FAST
        own, env = self.copy.checks / str(next(self.turn)), None
        own.mkdir(parents=True)
        if text is not None:
            (own / config).write_text(text, encoding="utf-8")
            config = str(own / config)
        if events is not None:
            (own / "run.ndjson").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
            env = {"RUN": str(own / "run.ndjson")}
        self.used.add(who)
        if final:
            states = own / "states"
            command = final_command(config, module, states, self.copy.base / "tmp", workers=workers, more=more)
            with self.runner.one_tlc:  # outside `run`, so the time limit starts with this TLC and not while it waits
                done = self.runner.run(name, command, limit, env=env, folder=folder, room=ROOM_CHECKER, short=True)
            shutil.rmtree(states, ignore_errors=True)
        else:
            done = self.runner.run(name, fast_command(config, module, workers=workers, more=more), limit, env=env, folder=folder,
                                   room=ROOM_CHECKER, short=True)
        for warning in warnings_in(done.out):
            self.once(warning, f"{who} warns ({name}): {warning}")
        return done

    def once(self, warning: str, text: str) -> None:
        with self.runner.lock:
            new = warning not in self.warned
            self.warned.add(warning)
        if new:
            say(text)

    def tla(self, model: dict, rules: list[dict]) -> None:
        problem = everystate_problem()
        if problem:
            self.put(rules, "TLA+", Result(UNFINISHED, f"{problem}: {SETUP}"))
            return
        chains, held = [], {}
        if "tla" in self.kinds:
            sizes = ("small", "full") if self.args.full else ("small",)
            chains += [*(lambda size=size: held.update({size: self.world(model, rules, size)}) for size in sizes),
                       lambda: self.each(lambda rule: self.switched_off(model, rule), rules)]
        if "runs" in self.kinds:
            chains.append(lambda: self.links.update({f"runs:{model['name']}": self.runs(model)}))
        self.each(lambda chain: chain(), chains)
        if self.args.full:
            self.final(model, rules, held)

    def final(self, model: dict, rules: list[dict], held: dict[str, list[dict]]) -> None:
        """TLC's word on what everystate passed: the small world, the full one, then each recorded run. A model with a broken
        rule waits until it is fixed; a rule that is known to be broken is left out, so the others need not wait."""
        wanted, link = [r for r in rules if "known_broken" not in r], f"runs:{model['name']}"
        ready = [size for size in ("small", "full") if size in held and wanted and all(r in held[size] for r in wanted)]
        tied = self.links.get(link, Result(UNFINISHED)).state == HOLDS
        if any(self.results[r["id"]].get("TLA+", Result(HOLDS)).state == BROKEN for r in wanted):
            self.problems.append(Result(UNFINISHED, f"TLC did not confirm the model `{model['name']}`: a rule is broken"))
            return
        problem = tlc_problem() if ready or tied else ""
        if problem:
            self.put([r for r in rules if any(r in held[size] for size in ready)], "TLA+", Result(UNFINISHED, problem))
            self.confirmed[link] = Result(UNFINISHED, problem) if tied else Result(HOLDS)
            return
        old = old_jars() if ready or tied else ""
        if old:
            self.once("old", old)
        for size in ready:
            self.world(model, held[size], size, final=True)
        if tied:
            say(f"TLA+ {model['name']}: recorded runs, confirmed by TLC")
            found = (self.confirm(model, name, events) for name, events in self.recorded[model["name"]].items())
            self.confirmed[link] = next((r for r in found if r.state != HOLDS), Result(HOLDS))

    def confirm(self, model: dict, name: str, events: list[dict]) -> Result:
        found = self.judge(model, name, events, final=True)
        if found.state == BROKEN:
            return Result(FAILED, f"the recorded run `{name}` of the real code is no behaviour of the model: {found.text}{MISSED}")
        return found if found.state == HOLDS else Result(found.state, f"the final check of the recorded run `{name}`: {found.text}")

    def world(self, model: dict, rules: list[dict], size: str, final: bool = False) -> list[dict]:
        """The rules that hold in one configuration. When something breaks, each rule runs alone, to see which."""
        say(f"TLA+ {model['name']}: the {size} model{', confirmed by TLC' if final else ''}")
        limit = model.get("timeout", 600) if size == "small" else model.get("full_timeout", 3600)
        name, workers = f"tla-{model['name']}-{size}{'-final' if final else ''}", 1 if size == "small" else 2
        place = 0 if size == "small" else 1
        everyone = [r for r in self.m.rules if "tla" in r and r["tla"]["model"] == model["name"]]
        text = (self.copy.home / model["dir"] / model[size]).read_text(encoding="utf-8")

        def result(done: Done) -> Result:
            found = world_state(done, FINAL if final else FAST)
            if found.state == BROKEN:
                return Result(BROKEN, IN_MODEL + found.text + (MISSED if final else ""))
            return Result(found.state, f"the final check: {found.text}") if final and found.state != HOLDS else found

        def only(some: list[dict], what: str) -> Done:
            own = cfg_for(text, list(dict.fromkeys(p for r in some for p in r["tla"]["properties"])), {})
            return self.checker(f"{name}-{what}", model, model["module"], f"gate-{size}{'-final' if final else ''}.cfg", limit, text=own,
                                workers=workers, final=final)

        whole = not final or rules == everyone  # else TLC is asked only about the rules that hold so far
        done = self.checker(name, model, model["module"], model[size], limit, workers=workers, final=final,
                            more=("-coverage", "1") if size == "small" and not final else ()) if whole \
            else only(rules, "some-rules")
        found = result(done)
        if found.state == BROKEN:
            each = self.each(lambda rule: result(only([rule], rule["id"])), rules)
            for rule, alone in zip(rules, each):
                self.put([rule], "TLA+", alone, place)
            if all(alone.state == HOLDS for alone in each) and (rules == everyone or not whole):
                why = re.search(r"^Error: (.*violated.*)", done.out, re.M)
                self.put(rules, "TLA+", Result(FAILED, f"the model breaks a promise no rule names: {why[1] if why else ''}"), place)
                return []
            return [rule for rule, alone in zip(rules, each) if alone.state == HOLDS]
        self.put(rules, "TLA+", found, place)
        idle = never_taken(done.out) if size == "small" and not final and found.state == HOLDS else []
        if idle:
            self.put(rules, "TLA+", Result(FAILED, f"the model never takes the action `{'`, `'.join(idle)}`"))
        return rules if found.state == HOLDS else []

    def switched_off(self, model: dict, rule: dict) -> None:
        """A rule that still holds without its protection says nothing about the protection. A rule that is broken with it
        shows nothing either way."""
        if "known_broken" in rule:
            return
        text = (self.copy.home / model["dir"] / model["small"]).read_text(encoding="utf-8")
        off = rule["tla"]["off"]
        done = self.checker(f"tla-{model['name']}-off-{rule['id']}", model, model["module"], "gate-off.cfg",
                            model.get("timeout", 600), text=cfg_for(text, rule["tla"]["properties"], off))
        found, what = world_state(done, FAST), ", ".join(f"{name} = {value}" for name, value in off.items())
        if found.state == HOLDS:
            self.put([rule], "TLA+", Result(FAILED, f"it still passes with {what}, so the model does not show it"), 2)
        elif found.state != BROKEN:
            self.put([rule], "TLA+", Result(found.state, f"with {what}: {found.text}"), 2)
        else:
            self.runner.meant(done)

    def record(self, model: dict) -> tuple[Result, dict[str, list[dict]]]:
        """The runs the real code makes now, by name."""
        out = self.copy.base / "runs" / model["name"]
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        limit = model["runs"].get("timeout", 120)
        done = self.runner.run(f"record-{model['name']}", model["runs"]["record"], limit, values={"out": out})
        if done.code != 0:
            return (out_of_time(done) if done.late else Result(FAILED, f"the recorder fails: {done.tail()}")), {}
        runs = {}
        for path in sorted(out.glob("*.ndjson")):
            try:
                runs[path.stem] = [json.loads(x) for x in lines_of(path)]
            except ValueError:
                return Result(FAILED, f"the recorded run {path.name} is not one JSON object per line"), {}
            if not runs[path.stem]:
                return Result(FAILED, f"the recorded run {path.name} has no events"), {}
        return (Result(HOLDS) if runs else Result(FAILED, "the recorder wrote no *.ndjson file")), runs

    def judge(self, model: dict, name: str, events: list[dict], final: bool = False, harmed: bool = False) -> Result:
        done = self.checker(f"run-{model['name']}-{name}{'-final' if final else ''}", model, model["runs"]["module"], model["runs"]["config"],
                            model["runs"].get("timeout", 120), events=events, final=final)
        found = judge_run(done, len(events), FINAL if final else FAST)
        if harmed and found.state == BROKEN:
            self.runner.meant(done)
        return found

    def runs(self, model: dict) -> Result:
        """HOLDS when the model accepts every recorded run and refuses every damaged one."""
        say(f"TLA+ {model['name']}: recorded runs")
        state, runs = self.record(model)
        if state.state != HOLDS:
            return state

        def bad(item: tuple[int, dict]) -> Result:
            n, harm = item
            what = f"the run `{harm['run']}` with {harm['do']} at {json.dumps(harm['at'])}"
            if harm["run"] not in runs:
                return Result(FAILED, f"there is no recorded run `{harm['run']}` to damage")
            try:
                found = self.judge(model, f"damaged-{n}", damaged(runs[harm["run"]], harm), harmed=True)
            except Stop as stop:
                return Result(FAILED, f"{what}: {stop}")
            if found.state == BROKEN:
                return Result(HOLDS)
            return Result(FAILED, f"the model accepts {what}: it checks too little") if found.state == HOLDS \
                else Result(found.state, f"{what}: {found.text}")

        found = self.accepted(model, runs)
        if found.state != HOLDS:
            return found
        self.recorded[model["name"]] = runs
        self.stale[f"runs:{model['name']}"] = self.runs_again(model, runs)
        return next((r for r in self.each(bad, enumerate(model["runs"]["damage"], 1)) if r.state != HOLDS), Result(HOLDS))

    def accepted(self, model: dict, runs: dict[str, list[dict]]) -> Result:
        """HOLDS when each recorded run is a behaviour of the model."""
        def good(name: str) -> Result:
            found = self.judge(model, name, runs[name])
            return found if found.state == HOLDS else Result(
                UNFINISHED if found.state == UNFINISHED else FAILED,
                f"the recorded run `{name}` of the real code is no behaviour of the model: {found.text}")

        return next((r for r in self.each(good, runs) if r.state != HOLDS), Result(HOLDS))

    # planted faults

    def planted(self) -> None:
        texts = {f["file"]: (self.copy.home / f["file"]) for f in self.planned}
        texts = {name: path.read_text(encoding="utf-8") if path.is_file() else "" for name, path in texts.items()}
        cannot = {f["id"]: spots(texts[f["file"]], f) for f in self.planned}
        cannot = {name: why for name, why in cannot.items() if why}
        if not self.args.full or "faults" not in self.kinds:
            stale = "; ".join(f"`{name}`: {why}" for name, why in cannot.items())
            self.faults = f"not run ({'not picked' if self.args.full else 'quick'}){'; ' + stale if stale else ''}"
            if stale:
                self.problems.append(Result(FAILED, f"a planted fault cannot be planted: {stale}"))
            return
        wrong, memory = [], Noticed()
        try:
            for fault in self.planned:
                why = cannot.get(fault["id"])
                say(f"planted fault {fault['id']}")
                before = dict(self.runner.failed)
                found = Result(FAILED, f"not a test: {why}") if why else self.plant(fault, texts[fault["file"]], memory)
                if found.state == HOLDS:
                    self.runner.failed = before  # what failed noticed the fault
                else:
                    wrong.append(f"`{fault['id']}` {found.text}")
                    self.problems.append(Result(found.state, ""))
        finally:
            memory.save()
        total = len(self.planned)
        self.faults = "; ".join([f"{total - len(wrong)} of {total} noticed", *wrong, *(
            [f"waiting for a known broken rule: {', '.join(self.waiting)}"] if self.waiting else [])])

    def plant(self, fault: dict, text: str, memory: Noticed) -> Result:
        path, in_lean = self.copy.home / fault["file"], self.m.in_lean(fault["file"])
        original = path.read_bytes()
        try:
            self.copy.put(path, text.replace(fault["find"], fault["replace"]).encode())
            for command in [] if in_lean else self.m.compile:
                done = self.runner.run(f"fault-{fault['id']}-compile", command, 900, heavy=builds(command))
                if done.code != 0:
                    return Result(UNFINISHED, f"not judged: {out_of_time(done).text}") if done.late \
                        else Result(FAILED, f"not a test: it does not compile: {done.tail()}")
            rules = [r for r in self.m.rules if r["id"] in fault["noticed_by"]]
            suites, first = self.faulted_tests(fault, rules, memory)
            found = self.each(lambda name: self.noticed(fault, name, suites), fault["noticed_by"])
            for rule in rules:
                if found[fault["noticed_by"].index(rule["id"])].state == HOLDS:
                    memory.put(fault, rule["id"], first[rule["id"]])
        finally:
            self.copy.put(path, original, planted=False)
            if in_lean:
                self.build_lean()
        return next((r for r in found if r.state != HOLDS), Result(HOLDS))

    def faulted_tests(self, fault: dict, rules: list[dict], memory: Noticed) -> tuple[list[tuple[int, Done]], dict[str, str]]:
        """The runs of the tests of these rules, each with the number of its suite, and the test that failed first of each rule. The
        test that noticed this fault the last time runs first, and all of a rule when there is none, or when it does not notice it
        now. A run ends as soon as each rule that it holds a test of has a failed one: it could only say the same."""
        ran: dict[tuple, Done] = {}
        first: dict[str, str] = {}
        ends: dict[tuple, End] = {}
        lock = threading.Lock()

        def jobs(tests: list[str]) -> list[tuple]:
            return list(dict.fromkeys((n, (test,) if "only" in suite else ()) for n, suite in enumerate(self.m.tests)
                                      for test in tests if self.holds_test(n, test)))

        def needed(job: tuple) -> bool:
            return any(self.holds_test(job[0], test) for rule in rules if rule["id"] not in first
                       for test in rule["tests"] if test in (job[1] or rule["tests"]))

        def answered(job: tuple, done: Done) -> None:
            with lock:
                ran[job] = done
                for rule in rules:
                    failed = [test for test in rule["tests"] if test_state(done.out, self.m.tests[job[0]]["results"], test) == BROKEN]
                    if failed:
                        first.setdefault(rule["id"], failed[0])
                self.runner.end([end for other, end in ends.items() if other not in ran and not end.asked and not needed(other)])

        def one(job: tuple) -> None:
            with contextlib.suppress(Ended):
                self.tests(f"fault-{fault['id']}", *job, end=ends[job], after=lambda done: answered(job, done))

        def go(tests: list[str]) -> None:
            new = [job for job in jobs(tests) if job not in ends]
            ends.update({job: End() for job in new})
            self.each(one, new)
        last = {rule["id"]: memory.get(fault, rule) for rule in rules}
        go([test for rule in rules for test in ([last[rule["id"]]] if last[rule["id"]] else rule["tests"])])
        go([test for rule in rules if rule["id"] not in first for test in rule["tests"]])
        return [(job[0], ran[job]) for job in jobs([test for rule in rules for test in rule["tests"]]) if job in ran], first

    def tests(self, name: str, n: int, tests: tuple[str, ...], end: End | None = None, after=lambda done: None) -> Done:
        """A suite once more, on what was changed in the copy; only the named test when the suite says how. That one gets the small
        command first. It answers when the test failed, or passed and nothing else failed: `-x` may end it at another test, and a
        project may need what was left out. Else the command runs as the manifest has it. Those that the first failure may `end` do not
        wait for a processor."""
        suite, limit = self.m.tests[n], self.m.tests[n].get("timeout", 600)
        name = f"{name}-tests-{n + 1}"

        def only(command):
            more = [x.replace("{test}", t) for t in tests for x in suite["only"]]
            return {**command, "run": command["run"] + more} if isinstance(command, dict) else command + more
        for test in tests:
            before = self.suites[n].out if n in self.suites else ""
            holds = [file for file in suite["files"] if self.in_file(file, test)]
            cases = max(1, len(lines_with(before, suite["results"], "pass", test))) if suite["results"] == "pytest" else 0
            command = small(suite["command"], holds, [x for x in suite["files"] if x not in holds], cases, "bringing up nodes" in before)
            if command == suite["command"]:
                continue

            def answers(done: Done) -> bool:
                state = test_state(done.out, suite["results"], test)
                return state == BROKEN or state == HOLDS and done.code == 0 or done.late and not 1 < cases <= FEW
            done = self.runner.run(name, only(command), limit, short=bool(end), end=end, after=lambda done: after(done) if answers(done) else None)
            if answers(done):
                return done
            self.runner.meant(done)
        return self.runner.run(name, only(suite["command"]), limit, short=bool(end), end=end, after=after)

    def noticed(self, fault: dict, name: str, suites: list[tuple[int, Done]]) -> Result:
        """HOLDS when this check, which passes on the code as it is, fails on the faulted code."""
        missed = Result(FAILED, f"was not noticed by {name}")
        rule = next((r for r in self.m.rules if r["id"] == name), None)
        if rule:
            before = self.tests_of(rule, list(self.suites.items()))
            if before.state != HOLDS:
                return Result(UNFINISHED, f"not judged: the tests of {name} do not pass on the code as it is")
            now = self.tests_of(rule, suites)
            return Result(HOLDS) if now.state == BROKEN else missed if now.state == HOLDS \
                else Result(FAILED, f"not a test: {now.text}")
        if name == "lean":
            done = self.lake(f"fault-{fault['id']}-lean", "build")
            own = str(Path(fault["file"]).relative_to(self.m.lean["dir"])) if self.m.in_lean(fault["file"]) else "?"
            if done.late:
                return Result(UNFINISHED, f"not judged: {out_of_time(done).text}")
            if f"error: {own}:" in done.out:
                return Result(FAILED, "not a test: it does not compile")
            return Result(HOLDS) if done.code and re.search(r"^error: \S+\.lean:\d+", done.out, re.M) else missed
        if self.links.get(name, Result(UNFINISHED)).state != HOLDS:
            return Result(UNFINISHED, f"not judged: {name} does not pass on the code as it is")
        if name.startswith("cases:"):
            cases = next(c for c in self.m.cases if f"cases:{c['name']}" == name)
            if self.m.in_lean(fault["file"]):
                return Result(FAILED, "not a test: name `lean` for a fault in the model")
            done = self.answer(cases, "product")
            asked, code, model = (lines_of(self.case_file(cases, x)) for x in ("jsonl", "product", "model"))
            if done.late:
                return Result(UNFINISHED, f"not judged: {out_of_time(done).text}")
            if not code:
                return Result(FAILED, f"not a test: the adapter does not run: {done.tail()}")
            return Result(HOLDS) if compare_cases(asked, code, model) else missed
        model = next(m for m in self.m.tla if f"runs:{m['name']}" == name)
        state, runs = self.record(model)
        if state.state != HOLDS:
            return Result(state.state, f"not a test: {state.text}")
        judged = self.each(lambda run: self.judge(model, run, runs[run]), runs)
        return Result(HOLDS) if any(r.state == BROKEN for r in judged) else \
            next((r for r in judged if r.state != HOLDS), missed)

    # the report

    def of(self, rule: dict) -> dict[str, Result]:
        """What each check says, in one order whatever ended first, a model's answer counting only while the model is tied to
        the code."""
        checks = {c: self.results[rule["id"]][c] for c in ("property", "Lean", "TLA+") if c in self.results[rule["id"]]}
        for check, link in (("Lean", f"cases:{rule.get('lean', {}).get('cases')}"),
                            ("TLA+", f"runs:{rule.get('tla', {}).get('model')}")):
            tie = self.links.get(link)
            tie = self.confirmed.get(link, tie) if tie and tie.state == HOLDS else tie
            if tie and tie.state != HOLDS and (check not in checks or checks[check].state in (HOLDS, BROKEN)):
                checks[check] = tie
        return checks

    def report(self, started: float) -> tuple[str, int]:
        holds, broken, open_, codes = [], [], [], set()
        for rule in self.rules:
            checks, name = self.of(rule), f"`{rule['id']}`"
            states = [r.state for r in checks.values()]
            known = rule.get("known_broken")
            if BROKEN in states:
                why = [r.text for r in checks.values() if r.state == BROKEN]
                if checks.get("property", Result(HOLDS)).state == BROKEN and why[0] != NO_INPUT:
                    why = ["also broken in the TLA+ model" + MISSED * text.endswith(MISSED) if text.startswith(IN_MODEL) else text
                           for text in why]
                why = "; ".join(why)
                broken.append(f"{name}: known, {known}" if known else f"{name}: {why}")
                codes.add(0 if known else 1)
            elif known and states and set(states) == {HOLDS}:
                open_.append((f"{name} holds now: remove its mark `known_broken` ({known})", [], ""))
                codes.add(1)
            elif FAILED in states or UNFINISHED in states:
                for check, result in checks.items():
                    if result.state in (FAILED, UNFINISHED):
                        tail = "property tests pass" if check != "property" and \
                            checks.get("property", Result(FAILED)).state == HOLDS else ""
                        open_.append((f"{check}: {result.text}", [name], tail))
                        codes.add(1 if result.state == FAILED else 2)
            elif states:
                holds.append(f"{name} ({', '.join(c for c in ('property', 'Lean', 'TLA+') if c in checks)})")
        self.lasts = not codes - {0} and all(problem is UNGUARDED for problem in self.problems)
        for problem in self.problems:
            codes.add(1 if problem.state == FAILED else 2)
            if problem.text and not problem.text.startswith("a planted fault cannot"):
                open_.append((problem.text, [], ""))
        grouped: dict[tuple[str, str], list[str]] = {}
        for text, names, tail in open_:
            grouped.setdefault((text, tail), []).extend(names)
        rest = [f"{', '.join(names)}{' ' if names else ''}{text}{f'; {tail}' if tail else ''}"
                for (text, tail), names in grouped.items()]
        skipped = [k for k in KINDS if k not in self.kinds and k != "faults"]
        rest += [f"not picked: {', '.join(skipped)}"] if skipped else []
        code = 1 if 1 in codes else 2 if 2 in codes else 0
        there = " on another computer" * self.there
        used = "; " + ", ".join(sorted(self.used)) if self.used else ""
        seed = f"; seed {self.seed}" if any(k.startswith("cases:") for k in self.links) else ""
        words = " ".join(["run", *(["--full"] if self.args.full else []), *(f"--rule {r}" for r in self.args.rule or []),
                          *(f"--kind {k}" for k in self.args.kind or [])])
        return "\n".join([
            "## Logic proof",
            f"- **Holds:** {', '.join(holds) or 'none'}",
            f"- **Broken:** {' | '.join(broken) or 'none'}",
            f"- **Not proved:** {' | '.join(rest) or 'none'}",
            f"- **Assumed:** {' | '.join(self.assumed) or 'none'}",
            f"- **Planted faults:** {self.faults}",
            *today(self.facts, self.args.base),
            f"- **Run:** `@PLUGIN@-logic-gate {words}` at {self.facts.at()}: exit {code}, {clock(time.monotonic() - started)}{there}"
            f"{used}{seed}",
        ]), code


def today(facts: Facts, base: str | None = None) -> list[str]:
    """The lines of the report that say something of the commits, and nothing of what was checked."""
    changed = facts.changed or f"not compared: no commit {base or 'origin/main'} here; name one with --base <ref>"
    return [f"- **Rules changed:** {changed}", *([f"- **Neighbours:** {', '.join(facts.beside)}"] if facts.beside else [])]


def lines_of(path: Path) -> list[str]:
    return [x for x in path.read_text(encoding="utf-8", errors="replace").split("\n") if x.strip()] \
        if path.exists() else []


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60} min {int(seconds) % 60} s" if seconds >= 60 else f"{int(seconds)} s"


def changed_rules(old: dict, new: dict) -> list[str]:
    """What a reviewer compares with the accepted plan: rules, what checks them, what is covered and assumed."""
    before = {r.get("id"): r for r in old.get("rules", [])}
    now = {r["id"]: r for r in new["rules"]}
    found = [f"`{name}` removed" for name in before if name not in now]
    for name, rule in now.items():
        was = before.get(name)
        if was is None:
            found.append(f"`{name}` new")
            continue
        for keys, word in ((("rule", "source", "allowed", "refused"), "wording"), (("tests", "lean", "tla"), "checks"),
                           (("known_broken",), "known-broken mark")):
            if [was.get(k) for k in keys] != [rule.get(k) for k in keys]:
                found.append(f"`{name}` {word}")
    for key, word in (("covered", "the covered files"), ("assumptions", "the assumptions"), ("cases", "the shared cases"),
                      ("tla", "the TLA+ settings")):
        if old.get(key, []) != new.get(key, []):
            found.append(word)
    left = {f["id"]: f for f in new.get("faults", [])}
    gone = [f["id"] for f in old.get("faults", []) if left.get(f["id"]) != f]
    return found + ([f"planted faults {', '.join(gone)}"] if gone else [])


# ---------------------------------------------------------------- the commands


def project(args: argparse.Namespace) -> tuple[Manifest, Path]:
    manifest = Manifest(Path(args.manifest))
    top = None if args.root else git(manifest.home, "rev-parse", "--show-toplevel")
    if top and git(manifest.home, "check-ignore", "-q", str(manifest.path)) is not None:
        top = None  # an ignored folder is no part of that repository's files
    root = Path(args.root or (top.strip() if top else manifest.home)).resolve()
    if not manifest.home.is_relative_to(root):
        raise Stop(f"--root {root} does not hold the manifest {manifest.path}")
    for fault in [] if manifest.problems else manifest.faults:
        path = (manifest.home / fault["file"]).resolve()  # a link too may lead into another repository
        between = [folder for folder in path.parents if folder != root and folder.is_relative_to(root)]
        if not path.is_relative_to(root) or any((folder / ".git").exists() for folder in between):
            manifest.problems.append(f"fault {fault['id']}: {fault['file']} is not a file of this project")
    if manifest.problems:
        raise Stop(f"{args.manifest} cannot be used:\n" + "\n".join(f"  {p}" for p in manifest.problems))
    unknown = [r for r in getattr(args, "rule", None) or [] if r not in [x["id"] for x in manifest.rules]]
    if unknown:
        raise Stop(f"no rule {', '.join(unknown)} in {args.manifest}")
    return manifest, root


@contextlib.contextmanager
def gate_of(args: argparse.Namespace, sent: Facts | None = None, work: Path | None = None, asked: Facts | None = None):
    """The gate on a fresh copy of the project; nobody else uses that copy meanwhile. `sent` and `work`, the folder for the
    copy, are there on another computer only; `asked` is what git has just said."""
    manifest, root = project(args)
    facts = sent or asked or facts_of(manifest, root, args.base)
    copy = Copy(root, manifest.home, facts.place, work)
    if not sent:
        Copy.forget_gone()
    with locked(copy.base.with_suffix(".lock"), f"the copy of {manifest.home}"):
        for old in (copy.logs, copy.checks):
            shutil.rmtree(old, ignore_errors=True)
        end_left(copy)
        copy.sync(facts.names)
        if not sent:
            say(f"logs: {copy.logs}")
        gate = Gate(manifest, copy, args, facts, bool(sent))
        try:
            yield gate
        finally:  # `timeout` sends its signal twice, and the second one must not end this
            before = {signum: signal.signal(signum, lambda *_: None) for signum in (signal.SIGTERM, signal.SIGHUP)}
            gate.runner.stop()
            gate.pool.shutdown(cancel_futures=True)  # the threads put back what they changed in the copy, before others may have it
            (copy.base / "running").unlink(missing_ok=True)
            for signum, what in before.items():
                signal.signal(signum, what)


def run(args: argparse.Namespace, sent: Facts | None = None, work: Path | None = None, asked: Facts | None = None) -> int:
    with gate_of(args, sent, work, asked) as gate:
        passed = None if sent or not args.full else Passed(gate.m, gate.copy.root, gate.copy.tree, gate.facts, args)
        started = time.monotonic()
        gate.work(gate.run)
        text, code = gate.report(started)
        if sent and code and gate.runner.failed:
            say(gate.runner.ends())
    if gate.lasts and passed:
        passed.keep(text, code)
    elif gate.lasts and sent:
        say(LASTS)
    print(text)
    return code


# ---------------------------------------------------------------- a full run that passed for the same files


class Passed:
    """A full run that passed, for the next one with the same words on the same files. `tree` holds the files: the checkout, or the copy
    in which they were checked."""

    def __init__(self, manifest: Manifest, root: Path, tree: Path, facts: Facts, args: argparse.Namespace) -> None:
        self.facts, tla, names = facts, bool(manifest.tla), sorted(facts.names)  # git tells new files before they are committed in another order
        tools = [LEAN, lean_problem(), FAST, everystate_problem()] + ([FINAL, java_version(), *(
            digest(cache() / name) if (cache() / name).exists() else "" for name in JARS)] if tla else [])
        programs = {word for command in manifest.commands() for word in (command["run"] if isinstance(command, dict) else command)}
        key = [content(tree, names), [name for name in names if os.access(tree / name, os.X_OK)], facts.place,
               os.path.relpath(manifest.path, root), args.rule, args.kind, args.seed, digest(Path(__file__)), tools, platform.platform(),
               platform.python_version(), sorted(filter(None, map(program, programs))),
               steering(os.environ)]
        self.path = cache() / "passed" / f"{hashlib.sha256(json.dumps(key).encode('utf-8', 'surrogatepass')).hexdigest()[:32]}.json"

    def keep(self, text: str, code: int) -> None:
        """What is older goes. Without a place for it the next run does it all again."""
        with contextlib.suppress(OSError):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            for old in self.path.parent.iterdir():
                if not 0 <= time.time() - old.stat().st_mtime < KEEP:
                    old.unlink(missing_ok=True)
            part = self.path.with_name(f"{self.path.name}.{os.getpid()}")
            part.write_text(json.dumps({"at": time.time(), "code": code, "text": text}), encoding="utf-8")
            part.replace(self.path)

    def again(self) -> tuple[str, int, str] | None:
        """The section, its exit code, with what is new today, and when it ran; None when it has to run."""
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
            at, code, lines = found["at"], found["code"], found["text"].split("\n")
            ran = re.fullmatch(r"(- \*\*Run:\*\* `[^`]+` at ).*?(: exit \d, .*)", lines[-1])
            fine = 0 <= time.time() - at < KEEP and code in (0, 2)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
        if not fine or not ran or self.facts.changed is None:  # nothing to compare the rules with: that is an answer of its own
            return None
        when = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(at))
        lines = [line for line in lines[:-1] if not line.startswith(("- **Rules changed:** ", "- **Neighbours:** "))]
        return "\n".join([*lines, *today(self.facts), f"{ran[1]}{self.facts.at()}{ran[2]}; it ran at {when} on the same files, "
                          "and nothing ran again"]), code, when


def steering(env) -> list[tuple[str, str]]:
    """The settings that make a full run another one: with another value a test may pass or fail."""
    found = {name: value for name, value in env.items() if STEERS.match(name) and not IDLE.fullmatch(name)}
    for name, idle in IDLE_WORDS.items():
        if name in found:
            found[name] = re.sub(rf"(?<!\S)({idle})(\s+|$)", "", found[name]).strip()
            if not found[name]:
                del found[name]
    return sorted(found.items())


def java_version() -> str:
    try:
        return subprocess.run(["java", "-version"], capture_output=True, text=True, timeout=60).stderr
    except (OSError, subprocess.TimeoutExpired):
        return ""


def program(word: str) -> str:
    """Which file a word of a command runs, and whether it is still the same one; "" when it is no program."""
    path = Path(shutil.which(word) or "").resolve() if "/" not in word else Path()
    return f"{path} {path.stat().st_size} {path.stat().st_mtime_ns}" if path.is_file() else ""


def full(args: argparse.Namespace) -> int:
    """A full run, or the section of the one that has passed for the same files."""
    manifest, root = project(args)
    facts = facts_of(manifest, root, args.base)
    found = Passed(manifest, root, root, facts, args).again()
    if found:
        say(f"a run that this computer made at {found[2]} passed on exactly these files: that counts as your own check, and nothing runs. "
            "For other random cases take the quick `run`")
        print(found[0])
        return found[1]
    return there(args, facts) if args.there else run(args, asked=facts)


# ---------------------------------------------------------------- the same run on another computer

# The command that is sent: this program and what it needs, packed, in arguments of at most PIECE characters, since one may have
# 128 KB. It is not read from the folder it runs in: that holds the project, whose modules may be called like those of Python.
START = ("import base64, json, sys, types, zlib; sent = json.loads(zlib.decompress(base64.b64decode(''.join(sys.argv[1:])))); "
         "gate = sys.modules['logic_gate'] = types.ModuleType('logic_gate'); "
         "exec(compile(sent['program'], 'logic_gate.py', 'exec'), gate.__dict__); sys.exit(gate.over_there(sent))")
PIECE = 100_000


def content(root: Path, names: list[str]) -> str:
    """One number for all files of the project, so that the commit in the report is the one that was checked."""
    found = hashlib.sha256()
    for name in names:
        path = root / name
        found.update(f"{name}\0{os.readlink(path) if path.is_symlink() else digest(path)}\0".encode("utf-8", "replace"))
    return found.hexdigest()


def slot_command() -> list[str]:
    """The command of the build-slot skill: the installed one, else the script beside this skill."""
    installed = shutil.which(SLOT)
    return [installed] if installed else [sys.executable, str(slot_script())] if slot_script().is_file() else []


def there(args: argparse.Namespace, asked: Facts | None = None) -> int:
    """The same run on another computer. It runs here when none takes it, or when it would not be the same there."""
    manifest, root = project(args)
    top, command = git(root, "rev-parse", "--show-toplevel"), slot_command()
    if not command or not top:
        say(f"{'this folder is in no git worktree' if command else f'there is no {SLOT} here'}: the check runs here")
        return run(args, asked=asked)
    facts = asked or facts_of(manifest, root, args.base)
    sent = {"args": {**vars(args), "manifest": os.path.relpath(manifest.path, root), "root": "."},
            "top": os.path.relpath(top.strip(), root), "content": content(root, facts.names), "facts": asdict(facts),
            "installed": installed(manifest), "program": Path(__file__).read_text(encoding="utf-8")}
    packed = base64.b64encode(zlib.compress(json.dumps(sent).encode(), 9)).decode()
    pieces = [packed[n:n + PIECE] for n in range(0, len(packed), PIECE)]
    passed = Passed(manifest, root, root, facts, args) if args.full else None
    code, text, lasts = send([*command, "--there", "--only-there", "python3", "-I", "-c", START, *pieces], root)
    if code in STAYS:
        return run(args)
    if code not in (0, 1, 2):
        why = {69: "the other computer was lost: run it once more", 137: "it was ended for memory there, or killed: run it without --there"}
        raise Stop(f"not finished: {why.get(code, f'it ended there with exit code {code}')}")
    if passed and lasts:
        passed.keep(text.rstrip("\n"), code)
    return code


def send(command: list[str], root: Path) -> tuple[int, str, bool]:
    """The exit code, the report, and whether a repetition could not make it better. What the command says goes on as it comes; only the
    line that nobody took it says what happens now. Whoever ends this program ends the run over there."""
    try:
        child = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as error:  # as when the names of the files do not fit into the arguments
        say(f"{command[0]}: {error.strerror}: the check runs here")
        return NOT_THERE, "", False
    unrun, lasts, told = b"", False, []
    reader = threading.Thread(target=lambda: told.append(child.stdout.read()), daemon=True)
    reader.start()  # the report may be longer than a pipe holds
    try:
        for line in child.stderr:
            if line.rstrip() == LASTS.encode():
                lasts = True
                continue
            if line.rstrip().endswith(UNRUN):
                unrun = line.rstrip()[:-len(UNRUN)]
                continue
            sys.stderr.buffer.write(line)
            sys.stderr.buffer.flush()
        code = child.wait()
        reader.join()
        text = b"".join(told).decode("utf-8", "replace")
        print(text, end="", flush=True)
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait()
    if code in STAYS:
        say(f"{unrun.decode('utf-8', 'replace')}: the check runs here" if unrun else "the check runs here")
    return code, text, lasts


def ends_in_order() -> None:
    """Whoever ends this program, or closes its terminal, ends its checks too, and it puts back what it changed in the copy."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:  # as under nohup
        signal.signal(signal.SIGHUP, lambda *_: sys.exit(129))


def over_there(sent: dict) -> int:
    """The program over there. It starts in the folder that is the root here, in a copy of the worktree without its git."""
    global SETUP
    SETUP += " on that computer, as the user of the builds"
    ends_in_order()
    root, facts = Path.cwd(), Facts(**sent["facts"])
    try:
        lost = [name for name in facts.names if not (root / name).is_symlink() and not (root / name).is_file()]
        if lost:
            raise NotThere(f"{', '.join(lost[:5])}{f' and {len(lost) - 5} more' if len(lost) > 5 else ''} did not go there")
        if content(root, facts.names) != sent["content"]:
            raise NotThere("the files changed while they were sent")
        missing = [f"`{word}`" for word in sent["installed"] if not shutil.which(word, path=search_path())]
        if missing:  # its tests would not run, and that reads like broken rules
            raise NotThere(f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} not installed there")
        # Beside the worktree and not in it, where cargo and others would also read the settings of the folders above.
        work = (root / sent["top"]).resolve().parent / ".@PLUGIN@-logic"
        return run(argparse.Namespace(**sent["args"]), facts, work)
    except NotThere as why:
        print(f"logic_gate: {why}", file=sys.stderr)
        return NOT_THERE
    except Stop as stop:
        print(f"logic_gate: {stop}", file=sys.stderr)
        return 2
    except Exception as error:  # as a full disk: Python would end with 1, which says that a rule is broken
        traceback.print_exc()
        print(f"logic_gate: not finished on that computer: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


def save(args: argparse.Namespace) -> int:
    """Write what the project's own tests compare the code with: all of it, or nothing."""
    args.kind, args.rule, args.full, args.seed, args.base = None, None, False, SAVED_SEED, None
    with gate_of(args) as gate:
        home = gate.m.home
        files, notes, wrong = gate.work(gate.save)
        wrong += [f"{name} is ignored by git, so nobody else would get it" for name in files
                  if git(home, "check-ignore", "-q", str(home / name)) is not None]
        if wrong:
            print("nothing was written:\n" + "\n".join(f"  {text}" for text in wrong))
            return 1
        for model in gate.m.tla:  # runs that are no longer recorded; `check` made sure that only runs are in there
            for path in (home / model["runs"]["saved"]["dir"]).glob("*.json"):
                if path.relative_to(home) not in files:
                    path.unlink()
        for name, text in files.items():
            (home / name).parent.mkdir(parents=True, exist_ok=True)
            (home / name).write_text(text, encoding="utf-8")
    print("\n".join(["saved, commit it with the change:", *(f"  {note}" for note in notes)]) if notes
          else "nothing to save: no shared cases and no TLA+ model")
    return 0


def covered(args: argparse.Namespace) -> int:
    manifest, root = project(args)
    base = base_of(root, args.base)
    if base is None:
        raise Stop(f"no commit {args.base or 'origin/main'} here; name one with --base <ref>")
    names = (git(root, "diff", "--name-only", "-z", "--no-renames", base) or "").split("\0")
    names += (git(root, "ls-files", "-z", "-o", "--exclude-standard") or "").split("\0")
    hits = sorted({x for x in names if x and manifest.covers(os.path.relpath(root / x, manifest.home))})
    print("\n".join(hits) if hits else "no covered file changed: this diff needs no gate")
    return 0


def parser_of() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    setup_ = sub.add_parser("setup", help="put the pinned Lean, everystate and TLC into the per-user cache, once")
    setup_.add_argument("--check", action="store_true", help="only say what is there and what is missing")
    for name, does in (("run", "check the rules and print the report"), ("save", "write what the proved model answers into the project"),
                       ("changed", "which covered files a diff touches"), ("check", "read the manifest only")):
        command = sub.add_parser(name, help=does, description=does)
        command.add_argument("--manifest", default="logic.json", help="the manifest (default: ./logic.json)")
        command.add_argument("--root", help="the folder to copy (default: the git repository around the manifest)")
        if name in ("run", "changed"):
            command.add_argument("--base", help="the commit to compare with (default: the merge base with origin/main)")
        if name == "run":
            command.add_argument("--full", action="store_true", help="also the large TLA+ model, TLC, every planted fault and a second kernel "
                                 "check. Whoever reviews or accepts work calls it just like this: what passed on this computer for exactly these "
                                 "files in the last 24 hours is shown again and counts as their own check")
            command.add_argument("--rule", action="append", help="only this rule; may be repeated")
            command.add_argument("--kind", action="append", choices=KINDS, help="only this kind of check; may be repeated")
            command.add_argument("--seed", type=int, help="the shared cases of an earlier report again (default: fresh ones)")
            command.add_argument("--there", action="store_true", help="on another computer of the team's list, else here")
            command.add_argument("--again", action="store_true", help="only when you doubt the run that passed for these files: it runs once "
                                 "more. Not for accepting work, and not for other random cases: the quick `run` has those in minutes")
    return parser


def main(argv: list[str]) -> int:
    if argv[:1] == ["--self-test"]:
        return self_test()
    args = parser_of().parse_args(argv)
    ends_in_order()
    try:
        if args.cmd == "setup":
            return setup(args.check)
        if args.cmd == "run":
            return full(args) if args.full and not args.again else there(args) if args.there else run(args)
        if args.cmd == "save":
            return save(args)
        if args.cmd == "changed":
            return covered(args)
        manifest, _ = project(args)
        print(f"{args.manifest}: usable")
        for keep in manifest.keeps():
            if not (manifest.home / keep.place).exists():
                print(f"  {keep.what}: nothing is saved yet: run `@PLUGIN@-logic-gate save`")
        return 0
    except Stop as stop:
        print(f"logic_gate: {stop}", file=sys.stderr)
        return 2

# ---------------------------------------------------------------- the self-test
#
# A small project with stand-ins for lake, everystate and java, so every safeguard is tried through the real `run` on a
# machine with none of them. What the real tools do is tried by tests/logic_proof_test.sh.

FAKE_LAKE = r'''#!/usr/bin/env python3
"""`lake build` compares the model with the word it was proved for; `lake env lean` prints the facts of facts.json."""
import json, pathlib, sys
if sys.argv[1] == "build":
    if "syntax error" in pathlib.Path("Model.lean").read_text():
        sys.exit("error: Model.lean:1:0: unexpected token")
    if "limit" not in pathlib.Path("Model.lean").read_text():
        sys.exit("error: Proofs.lean:3:2: unsolved goals")
elif sys.argv[2] == "lean":
    for fact in json.loads(pathlib.Path("facts.json").read_text()):
        print("LOGIC " + json.dumps(fact))
elif sys.argv[2] == "leanchecker":
    sys.exit(pathlib.Path("kernel.txt").read_text().strip() or 0)
'''
FAKE_CHECKER = r'''#!/usr/bin/env python3
"""Stands in for everystate, and as `java` for TLC: a world breaks when its protection is off, a run is fine when it equals
the one story. A word of mode.txt that starts with `tlc-` is for TLC alone, the others for everystate."""
import fcntl, json, os, pathlib, sys, time
me = pathlib.Path(sys.argv[0])
if "-version" in sys.argv or "--version" in sys.argv:
    print('openjdk version "17.0.1"' if me.name == "java" else me.name.replace("-", " "), file=sys.stderr); sys.exit(0)
path = pathlib.Path(sys.argv[sys.argv.index("-config") + 1])
name, words = path.name, pathlib.Path("mode.txt").read_text().split()
mode = [w for w in words if not w.startswith("tlc-")]
if me.name == "java":
    mode = [w[4:] for w in words if w.startswith("tlc-")]
    alone = open(pathlib.Path(os.environ["TMPDIR"], "tlc"), "w")
    try:
        fcntl.flock(alone, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("Error: a second TLC at the same time"); sys.exit(1)
    print(name, file=open(me.with_name("started"), "a"))
    if "late" in mode:
        time.sleep(1)
config = path.read_text()
if ("Jobs = " in config) != (sys.argv[-1] == "Tray"):
    print("Error: The configuration is not the one of this module"); sys.exit(150)
if "warns" in mode:
    print("Warning: the setting SYMMETRY is ignored")
if "late" in mode and name == "small.cfg" and me.name != "java":
    time.sleep(1)
if "fails" in mode:
    print("Error: Parsing failed"); sys.exit(150)
if "Judge" in config and "unread" in mode:
    print("Error: Unknown operator ndJsonDeserialize"); sys.exit(150)
if "large" in mode:
    print("Error: Java ran out of memory."); sys.exit(255)
if "slow" in mode and "Fence = TRUE" in config:
    time.sleep(30)
if "Judge" in config:
    events = [json.loads(x) for x in open(os.environ["RUN"])]
    story = [{"e": "claim", "t": 1}, {"e": "send"}, {"e": "finish", "ok": True}]
    if ("lax" in mode or events == story) and "refuses" not in mode:
        print(f'"RUN ACCEPTED, events {len(events) - ("blind" in mode)}"')
    elif "crash" in mode:
        print("Error: Parsing failed"); sys.exit(150)
    else:
        print('"RUN REFUSED at event 2: [e |-> \\"send\\"]"')
    sys.exit(0)
if ("Fence = FALSE" in config and "weak" not in mode) or "broken" in mode or ("half" in mode and "TWICE" in config):
    print("Error: Invariant ONCE is violated.\nState 1: <Initial predicate>\nState 2: <Claim(1) line 3, col 1>\n"
          "State 3: <Send(1) line 4, col 1>")
    sys.exit(12)
print("Model checking completed. No error has been found.\nThe coverage statistics at now:\n"
      "<Init line 1, col 1 to line 1, col 4 of module M>: 1:1\n<Claim line 2, col 1 to line 2, col 4 of module M>: 3:5\n"
      f"<Send line 3, col 1 to line 3, col 4 of module M>: {'0:0' if 'idle' in mode else '2:4'}")
'''
FAKE_SLOT = r'''#!/usr/bin/env python3
"""Has no build slot. With --there it does what the real command does: it copies the files of the worktree, without .git and
without a secret, to where the last worktree had its copy, clears that one, and runs the command there as in a new login."""
import os, pathlib, shutil, signal, subprocess, sys
if sys.argv[1] != "--there":
    print("it took a build slot"); sys.exit(1)
far = pathlib.Path(os.environ["FAR"])
mode = (far / "mode").read_text().split() if far.is_dir() else "no list of other computers".split()
if len(mode) > 1:
    print(f"slot: {' '.join(mode)}; the command did not run", file=sys.stderr); sys.exit(75)
if mode and mode[0].isdigit():
    sys.exit(int(mode[0]))
root = pathlib.Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
copy, tree, owner = far / "copy", far / "copy" / "project", far / "owner"
if owner.exists() and owner.read_text() != str(root):
    shutil.rmtree(copy)
owner.write_text(str(root))
shutil.rmtree(tree, ignore_errors=True)
for name in subprocess.check_output(["git", "-C", str(root), "ls-files", "-z", "-co", "--exclude-standard"], text=True).split("\0"):
    if (root / name).is_file() and not name.endswith(".pem"):
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(root / name, tree / name)
if (far / "path").exists():
    os.environ["PATH"] = (far / "path").read_text()
if mode == ["edited"]:
    (tree / "code_.py").write_text("changed while it was sent")
env = {**{name: os.environ[name] for name in ("PATH", "LOGIC_TOOLS")}, "HOME": str(far), "CARGO_BUILD_JOBS": "3",
       "SSH_CLIENT": "192.0.2.1 1 22"}
job = subprocess.Popen(sys.argv[sys.argv.index("--only-there") + 1:], cwd=tree / pathlib.Path.cwd().relative_to(root), env=env,
                       stdin=subprocess.DEVNULL)
signal.signal(signal.SIGTERM, lambda *_: job.terminate())
sys.exit(job.wait())
'''
FAKE_CARGO = r'''#!/usr/bin/env python3
"""Knows `cargo fetch` and `cargo test --offline`, which needs the crates that were fetched. Here they are all there."""
import os, pathlib, subprocess, sys
crates, words = pathlib.Path(os.environ["HOME"], "crates"), [x for x in sys.argv[2:] if x != "--offline"]
if sys.argv[1] == "fetch":
    if crates.with_name("no-login").exists():
        sys.exit("error: failed to authenticate")
    crates.touch()
elif "FAR" not in os.environ and not crates.exists():
    sys.exit("error: no matching package named `x` found")
else:
    sys.exit(subprocess.call(["python3", "t.py", *words]))
'''
FAKE_TESTS = r'''import json, os, sys, time
sys.path.insert(0, ".")
import code_
def check(name, ok, message):
    if len(sys.argv) < 2 or sys.argv[1] == name:
        print(("PASSED t.py::" if ok else "FAILED t.py::") + name + ("" if ok else " - AssertionError: " + message))
    return ok
def answers():
    if not os.path.exists("saved/pay.jsonl"):
        return False
    pairs = [pair for line in open("saved/pay.jsonl") for pair in json.loads(line)]
    return all(code_.pay(c["asked"], c["limit"]) == a["n"] for c, a in pairs)
def runs():
    return os.path.exists("saved/box/calm.json") and code_.work() == [e["e"] for e in json.load(open("saved/box/calm.json"))]
if code_.SLOW:
    time.sleep(30)
got, sent = code_.pay(9, 5), code_.work()
fine = [check("test_pay_r1", got <= 5, f"PAY-R1: asked 9, limit 5, expected 5, got {got}"),
        check("test_out_r1", sent.count("send") == 1, "OUT-R1: expected one send"),
        check("test_saved_pay", answers(), "not the saved answers"), check("test_saved_box", runs(), "not the saved runs"),
        check("test_contract", code_.CONTRACT and os.environ["LOGIC_CASES"] == "100000", "the other side changed")]
sys.exit(0 if all(fine) else 1)
'''
FAKE_CODE = r'''SLOW = False
CONTRACT = True
NAMES = {True: "paid", False: "cut"}
def pay(asked, limit):
    return min(asked, limit)
def work():
    return ["claim", "send", "finish"]
'''
FAKE_TOOLS = {
    "code_.py": FAKE_CODE, "t.py": FAKE_TESTS,
    "cases.py": "import json, random, sys\nr = random.Random(int(sys.argv[2]))\nfor _ in range(int(sys.argv[1])):\n"
                "    print(json.dumps({'asked': r.randint(1, 9), 'limit': r.randint(1, 9)}))\n",
    "adapter.py": "import json, sys\nfrom code_ import NAMES, pay\nfor line in sys.stdin:\n    c = json.loads(line)\n"
                  "    n = pay(c['asked'], c['limit'])\n    print(json.dumps({'outcome': NAMES[n == c['asked']], 'n': n}))\n",
    "model.py": "import json, sys\nfor line in sys.stdin:\n    c = json.loads(line)\n    n = min(c['asked'], c['limit'])\n"
                "    print(json.dumps({'n': n, 'outcome': 'paid' if n == c['asked'] else 'cut'}))\n",
    "record.py": "import json, pathlib, sys\nfrom code_ import work\nstep = {'claim': {'t': 1}, 'finish': {'ok': True}}\n"
                 "pathlib.Path(sys.argv[1], 'calm.ndjson').write_text(''.join(\n"
                 "    json.dumps({'e': e, **step.get(e, {})}) + '\\n' for e in work()))\n",
    "lean/lean-toolchain": TOOLCHAIN + "\n", "lean/Model.lean": "min asked limit\n", "lean/Spec.lean": "PAY_R1\n",
    "lean/Proofs.lean": "pay_r1\n", "lean/kernel.txt": "", "tla/M.tla": "Claim Send\n", "tla/Rules.tla": "ONCE == TRUE\nTWICE == TRUE\n",
    "tla/mode.txt": "", "tla/run.cfg": "SPECIFICATION RunSpec\nPOSTCONDITION Judge\n",
    "tla/small.cfg": "SPECIFICATION Spec\nCONSTANTS\n  Fence = TRUE\nINVARIANT ONCE\n",
    "tla/full.cfg": "SPECIFICATION Spec\nCONSTANTS\n  Fence = TRUE\nINVARIANTS ONCE\n",
}
PROOF = {"theorem": True, "matches": True, "axioms": ["propext"]}
FACTS = [{"kind": "modules", "names": ["Model", "Spec", "Proofs"]},
         {"kind": "statement", "name": "PAY_R1", "module": "Spec"},
         {"kind": "rule", "rule": "PAY-R1", "statement": True, "module": "Spec", "proof": PROOF,
          "against": {**PROOF, "matches": False}, "reached": PROOF}, {"kind": "end"}]


def fake_manifest() -> dict:
    words = {"source": "doc 1", "allowed": "asked 9, limit 5: 5", "refused": "the same: 9"}
    return {
        "covered": ["code_.py"], "compile": [["python3", "-c", "import ast; ast.parse(open('code_.py').read())"]],
        "tests": [{"command": ["python3", "t.py"], "only": ["{test}"], "results": "pytest", "files": ["t.py"]}],
        "lean": {"dir": "lean", "modules": ["Model", "Proofs"], "statements": ["lean/Spec.lean"]},
        "cases": [{"name": "pay", "generate": ["python3", "cases.py", "{count}", "{seed}"], "count": 300,
                   "product": ["python3", "adapter.py"], "model": ["python3", "model.py"], "outcomes": {"paid": 5, "cut": 5},
                   "saved": {"file": "saved/pay.jsonl", "test": "test_saved_pay"}}],
        "tla": [{"name": "box", "dir": "tla", "module": "Rules", "statements": ["tla/Rules.tla"], "small": "small.cfg",
                 "full": "full.cfg", "runs": {
                     "record": ["python3", "record.py", "{out}"], "module": "Run", "config": "run.cfg",
                     "saved": {"dir": "saved/box", "test": "test_saved_box"}, "damage": [
                         {"run": "calm", "do": "drop", "at": {"e": "claim"}}, {"run": "calm", "do": "swap", "at": {"e": "send"}},
                         {"run": "calm", "do": "change", "at": {"e": "claim"}, "set": {"t": 2}},
                         {"run": "calm", "do": "double", "at": {"e": "send"}}]}}],
        "rules": [
            {"id": "PAY-R1", "rule": "never above the limit", "tests": ["test_pay_r1"], **words, "lean": {
                "statement": "PAY_R1", "theorem": "pay_r1", "reached": "pay_r1_reached", "cases": "pay"}},
            {"id": "OUT-R1", "rule": "sent once", "tests": ["test_out_r1"], **words, "tla": {
                "model": "box", "properties": ["ONCE"], "off": {"Fence": "FALSE"}}}],
        "faults": [
            {"id": "F1", "file": "code_.py", "find": "min(asked, limit)", "replace": "asked", "noticed_by": ["PAY-R1", "cases:pay"]},
            {"id": "F2", "file": "code_.py", "find": '"send", ', "replace": '"send", "send", ', "noticed_by": ["OUT-R1", "runs:box"]},
            {"id": "F3", "file": "lean/Model.lean", "find": "min asked limit", "replace": "asked", "noticed_by": ["lean"]}],
        "assumptions": [{"text": "they keep their word", "guard": {"test": "test_contract"}}],
    }


FAKE_SAVED: dict[str, str] = {}  # what `save` wrote for the project as it is; the first case of the self-test fills it


class Case:
    """One project, changed in one way, and what the gate must say about it. `files` with the text None are left out;
    `resave` runs `save` on the changed project first; `writes` are the only files the command may write. `without` is the tool
    that is missing. `tlc` are the configurations TLC must run on, in this order: none, unless the whole gate runs. `aloud` must
    be on stderr exactly once. A run that is made `twice` must say the same with --there, but for time and place."""

    def __init__(self, name: str, code: int, *words: str, change=None, args: str = "", files: dict | None = None,
                 facts=None, uncommitted: dict | None = None, absent: str = "", without: str = "", resave: bool = False,
                 writes: tuple[str, ...] = (), tlc: tuple[str, ...] | None = None, aloud: str = "") -> None:
        self.twice = False
        self.resave, self.writes, self.aloud, self.without = resave, writes, aloud, without
        self.tlc = () if tlc is None and "--full" not in args else tlc
        self.name, self.code, self.words, self.change, self.args = name, code, words, change, args
        self.files, self.facts, self.uncommitted, self.absent = files or {}, facts, uncommitted, absent

    def lay(self, folder: Path) -> dict[str, str]:
        """Writes the project and the stand-ins, and gives the environment of the gate."""
        home, tools, programs = folder / "project", folder / "cache", folder / "bin"
        manifest, facts = fake_manifest(), json.loads(json.dumps(FACTS))
        if self.change:
            self.change(manifest)
        if self.facts:
            self.facts(facts)
        files = {**FAKE_TOOLS, "lean/facts.json": json.dumps(facts), "logic.json": json.dumps(manifest), **FAKE_SAVED, **self.files}
        write(home, {name: text for name, text in files.items() if text is not None})
        name = TOOLCHAIN.replace("/", "--").replace(":", "---")
        write(tools, {"tla2tools.jar": "", "CommunityModules-deps.jar": "", "lean.ok": "",
                      f"elan/toolchains/{name}/bin/lean": "", "elan/bin/lake": FAKE_LAKE, f"everystate-{EVERYSTATE}": FAKE_CHECKER})
        write(programs, {"java": FAKE_CHECKER, SLOT: FAKE_SLOT, "cargo": FAKE_CARGO})
        write(folder / "far", {"mode": ""})
        if self.without == "java":  # the machine may have a real one
            write(programs, {"java": "#!/bin/sh\necho called >>\"$0-called\"\nexit 127\n"})
        elif self.without:
            (tools / self.without).unlink()
        for path in (*tools.glob("elan/bin/lake"), *tools.glob("everystate-*"), *programs.glob("*")):
            path.chmod(0o755)
        return {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "LOGIC_TOOLS": str(tools),
                "SSH_CLIENT": "192.0.2.1 1 22",  # as for an agent in a login over ssh
                "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}", "GIT_CONFIG_GLOBAL": os.devnull,
                "SWE_JOBS_SLICE": "", "FAR": str(folder / "far")}

    @staticmethod
    def commit(home: Path, env: dict[str, str]) -> None:
        for command in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit",
                                                        "-qm", "base"]):
            subprocess.run(["git", "-C", str(home), *command], env=env, check=True, capture_output=True)

    def play(self, folder: Path) -> str:
        """'' when the gate answers as it must."""
        env, home, programs = self.lay(folder), folder / "project", folder / "bin"

        def gate(*words: str) -> subprocess.CompletedProcess:
            return gate_in(home, env, *words)
        if self.resave:
            done = gate("save")
            if done.returncode:
                return f"{self.name}: `save` first: {done.stdout}{done.stderr}"
        self.commit(home, env)
        before = {x: (home / x).read_bytes() for x in walk(home)}
        if self.uncommitted:
            write(home, {k: v if isinstance(v, str) else json.dumps(v(fake_manifest())) for k, v in self.uncommitted.items()})
            before = {x: (home / x).read_bytes() for x in walk(home)}
        words = self.args.split() if self.args.startswith(("changed", "check", "save")) else \
            ["run", "--base", "HEAD", "--seed", "7", *self.args.split()]
        done = gate(*words)
        said = done.stdout + (done.stderr if done.returncode == 2 and "## Logic proof" not in done.stdout else "")
        wrong = [] if done.returncode == self.code else [f"exit {done.returncode}, not {self.code}"]
        wrong += [f"does not say {word!r}" for word in self.words if word not in said]
        wrong += [f"says {self.absent!r}"] if self.absent and self.absent in said else []
        wrong += [f"stderr does not say {self.aloud!r} once"] if self.aloud and done.stderr.count(self.aloud) != 1 else []
        started = programs / "started"
        started = tuple(started.read_text(encoding="utf-8").split()) if started.exists() else ()
        wrong += [f"TLC ran on {started}, not {self.tlc}"] if self.tlc not in (None, started) else []
        wrong += ["it asked for Java"] if "--full" not in words and (programs / "java-called").exists() else []
        if self.twice and words[0] == "run":
            wrong += same_there(done, gate(*words, "--there", "--again"))
        after = {x: (home / x).read_bytes() for x in walk(home)}
        changed = {x for x in {*before, *after} if before.get(x) != after.get(x)}
        if changed != set(self.writes):
            wrong.append(f"it wrote {sorted(changed)} into the checkout, not {sorted(self.writes)}")
        if self.name == SAVES_BOTH:
            FAKE_SAVED.update({x: after[x].decode() for x in changed})
        return f"{self.name}: {'; '.join(wrong)}\n{said}{done.stderr[-1500:]}" if wrong else ""


def write(root: Path, texts: dict[str, str]) -> None:
    for name, text in texts.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


def gate_in(home: Path, env: dict[str, str], *words: str, gate: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, os.path.abspath(gate or __file__), *words], cwd=home, env=env, text=True,
                          capture_output=True, timeout=600)


ELSEWHERE = " on another computer"


def same_there(here: subprocess.CompletedProcess, far: subprocess.CompletedProcess, back: bool | None = None) -> list[str]:
    """What is wrong with a run on another computer: it says what the run here says, but for the time and the place. It came `back` here
    when a test did not run there; None: when it did not run here, too."""
    back = bool(re.search(r"the test \S+ did not run: ", here.stdout)) if back is None else back

    def report(done: subprocess.CompletedProcess) -> str:
        text = re.sub(r"(: exit \d), (\d+ min )?\d+ s", r"\1", done.stdout).replace(ELSEWHERE, "")
        return text.replace(" on that computer, as the user of the builds", "")

    if (here.returncode, report(here)) != (far.returncode, report(far)):
        return [f"with --there: exit {far.returncode}\n{far.stdout}{far.stderr[-1500:]}\nand here"]
    if here.stdout and (ELSEWHERE in far.stdout) == back:
        return [f"it {'ran' if back else 'did not run'} on another computer\n{far.stderr[-1500:]}"]
    return []


SAVES_BOTH = "save: both, when code and model agree"


def edit(*path, to):
    """A change of the manifest: the value at `path` becomes `to` (None removes it)."""
    def change(manifest: dict) -> dict:
        at = manifest
        for key in path[:-1]:
            at = at[key]
        if to is None:
            del at[path[-1]]
        else:
            at[path[-1]] = to
        return manifest
    return change


def prepares(program: str):
    return lambda manifest: manifest.update(prepare=[{"command": [program], "inputs": ["pyproject.toml"]}])


def fact(key: str, value):
    """A change of what Lean says about PAY-R1."""
    return lambda facts: facts[2].update({key: {**facts[2][key], **value} if isinstance(value, dict) else value})


def also(**values):
    return lambda facts: facts.insert(1, values)


def code(old: str, new: str) -> dict:
    assert old in FAKE_CODE, old
    return {"code_.py": FAKE_CODE.replace(old, new)}


def the_cases() -> list[Case]:
    held, both = "`PAY-R1` (property, Lean), `OUT-R1` (property, TLA+)", "**Not proved:** `PAY-R1` Lean: "
    out = "**Not proved:** `OUT-R1` TLA+: "
    quick = ("tests", 0, "timeout")
    answers, calm = "saved/pay.jsonl", "saved/box/calm.json"
    half = {**code("min(asked, limit)", "min(asked, limit) - (asked > 8)"),  # code and model changed together, and still in step
            "model.py": FAKE_TOOLS["model.py"].replace("min(c['asked'], c['limit'])", "min(c['asked'], c['limit']) - (c['asked'] > 8)")}
    above = {**code("min(asked, limit)", "min(asked, limit) + 1"), "model.py": FAKE_TOOLS["model.py"].replace(
        "min(c['asked'], c['limit'])", "min(c['asked'], c['limit']) + 1")}  # one more than the limit, in the model too
    bare = {**code('"send", ', '"send", "send", '), "tla/mode.txt": "lax", "tla/small.cfg": FAKE_TOOLS["tla/small.cfg"].replace(
        "TRUE", "FALSE")}  # sent twice, and the model says why
    worlds, final, missed = ("small.cfg", "full.cfg"), out + "the final check: ", f"; {FINAL} found this, {FAST} did not"
    second = {"id": "OUT-R2", "rule": "never twice", "source": "doc 2", "allowed": "1", "refused": "2", "tests": ["test_out_r1"],
              "tla": {"model": "box", "properties": ["TWICE"], "off": {"Fence": "FALSE"}}}

    def two_rules(**more):
        return lambda manifest: manifest["rules"].append({**second, **more})
    def two_models(manifest: dict) -> None:
        box = manifest["tla"][0]
        runs = {**box["runs"], "saved": {**box["runs"]["saved"], "dir": "saved/tray"}}
        manifest["tla"].append({**box, "name": "tray", "module": "Tray", "small": "tray-small.cfg", "full": "tray-full.cfg", "runs": runs})
        for model, name in (("box", "OUT-R2"), ("tray", "TRAY-R1"), ("tray", "TRAY-R2")):
            manifest["rules"].append({**second, "id": name, "tla": {**second["tla"], "model": model}})
    def long_names(manifest: dict) -> None:
        manifest["rules"] += [{**second, "id": f"{long}-R{n}"} for n in range(1, 5)]
    long = "-".join(["LONG"] * 20)
    both_worlds = {f"tla/{name}": FAKE_TOOLS[f"tla/{name}"].replace(" ONCE", " ONCE TWICE") for name in worlds}
    legal = {"record.py": FAKE_TOOLS["record.py"].replace("{'t': 1}", "{'t': 1, 'by': 'w1'}"), "tla/mode.txt": "lax"}
    blind = FAKE_TESTS.replace('return all(code_.pay(c["asked"], c["limit"]) == a["n"] for c, a in pairs)', "return True")
    deaf = FAKE_TESTS.replace("and code_.work() ==", "and json and")
    assert FAKE_TESTS not in (blind, deaf)
    return [
        Case(SAVES_BOTH, 0, f"{answers}: 300 cases (cut ", "saved/box: 1 runs (calm)", args="save", writes=(answers, calm)),
        Case("all holds", 0, held, "**Broken:** none", "**Not proved:** none", "not run (quick)", "exit 0",
             "they keep their word (guard: `test_contract`)", "**Rules changed:** none", f"Lean {LEAN}, {FAST}; seed", without="java"),
        Case("all holds, full", 0, held, "3 of 3 noticed", f"Lean {LEAN}, {FINAL}, {FAST}; seed", args="--full", tlc=(*worlds, "run.cfg"),
             aloud=f"not the pinned {FINAL}: {SETUP}"),
        # the two TLA+ checkers
        Case("final: TLC finds what everystate does not", 1, "**Broken:** `OUT-R1`: in the TLA+ model, after Claim, Send" + missed,
             files={"tla/mode.txt": "tlc-broken"}, args="--full --kind tla"),
        Case("final: TLC finds it, and so does the property test", 1, "expected one send; also broken in the TLA+ model" + missed,
             files={**code('"send", ', '"send", "send", '), "tla/mode.txt": "tlc-broken"}, args="--full --kind property --kind tla"),
        Case("final: TLC finds it for one of two rules", 1, "**Holds:** `OUT-R1` (TLA+)\n", "**Broken:** `OUT-R2`: in the TLA+ model",
             missed, change=two_rules(), files={**both_worlds, "tla/mode.txt": "tlc-half"}, args="--full --kind tla"),
        Case("final: TLC cannot check it", 1, final + f"{FINAL} could not check it: Error: Parsing failed", "**Broken:** none",
             files={"tla/mode.txt": "tlc-fails"}, args="--full --kind tla", tlc=worlds),
        Case("final: TLC needs more memory", 2, final + f"{FINAL} needs more memory than {MEMORY}", args="--full --kind tla",
             files={"tla/mode.txt": "tlc-large"}),
        Case("final: TLC is late", 2, final + "time limit after 6 s", args="--full --kind tla", files={"tla/mode.txt": "tlc-slow"},
             change=lambda manifest: manifest["tla"][0].update(timeout=6, full_timeout=6)),
        Case("final: no Java", 2, out + "the final check needs Java", "; property tests pass", "3 of 3 noticed", args="--full", without="java"),
        Case("final: no Java, only the runs", 2, out + "the final check needs Java", args="--full --kind runs", without="java"),
        Case("final: TLC refuses a run that everystate accepts", 1, out + "the recorded run `calm` of the real code is no behaviour of "
             'the model: refused at event 2: [e |-> "send"]' + missed, "3 of 3 noticed", args="--full",
             files={"tla/mode.txt": "tlc-refuses"}, tlc=(*worlds, "run.cfg")),
        Case("final: TLC cannot read the run module", 1, final[:-2] + f" of the recorded run `calm`: {FINAL} could not check it: Error: "
             "Unknown operator", args="--full --kind tla --kind runs", files={"tla/mode.txt": "tlc-unread"}, tlc=(*worlds, "run.cfg")),
        Case("final: runs that everystate refuses are not asked again", 1, out + "the model accepts the run", args="--full --kind runs",
             files={"tla/mode.txt": "lax"}, tlc=()),
        Case("final: no TLC", 2, out + "the final check needs tla2tools.jar", "run `@PLUGIN@-logic-gate setup`", args="--full --kind tla",
             without="tla2tools.jar", tlc=()),
        Case("final: it waits for a broken rule", 1, "**Broken:** `OUT-R1`: in the TLA+ model, after Claim, Send\n", "TLC did not "
             "confirm the model `box`: a rule is broken", args="--full --kind tla", files={"tla/mode.txt": "broken"}, tlc=()),
        Case("final: a known broken rule does not hold up the others", 0, "**Holds:** `OUT-R1` (TLA+)", "`OUT-R2`: known, #12",
             change=two_rules(known_broken="#12"), files={**both_worlds, "tla/mode.txt": "half"}, args="--full --kind tla",
             tlc=("gate-small-final.cfg", "gate-full-final.cfg")),
        Case("final: one rule of two", 0, "**Holds:** `OUT-R1` (TLA+)", change=two_rules(), files=both_worlds,
             args="--full --kind tla --rule OUT-R1", tlc=("gate-small-final.cfg", "gate-full-final.cfg")),
        Case("final: two models in one folder, a part of the rules of each", 0, "**Holds:** `OUT-R1` (TLA+), `TRAY-R1` (TLA+)",
             change=two_models, files={**both_worlds, "tla/mode.txt": "tlc-late", "tla/Tray.tla": FAKE_TOOLS["tla/Rules.tla"], **{
                 f"tla/tray-{name}": both_worlds[f"tla/{name}"].replace("Fence", "Jobs = 1\n  Fence") for name in worlds}},
             args="--full --kind tla --rule OUT-R1 --rule TRAY-R1", tlc=None, resave=True),
        Case("final: many rules with long names, a part of all", 0, f"`{long}-R3` (TLA+)", change=long_names, files=both_worlds,
             args=f"--full --kind tla --rule {long}-R1 --rule {long}-R2 --rule {long}-R3", tlc=("gate-small-final.cfg", "gate-full-final.cfg")),
        Case("everystate cannot check it", 1, out + f"{FAST} could not check it: Error: Parsing failed", args="--full --kind tla",
             files={"tla/mode.txt": "fails"}, tlc=()),
        Case("everystate cannot check it, the small world ends last", 1, out + f"{FAST} could not check it: Error: Parsing failed",
             args="--kind tla", files={"tla/mode.txt": "fails late"}),
        Case("a warning is said once", 0, args="--full --kind tla --kind runs", files={"tla/mode.txt": "warns tlc-warns"}, tlc=(*worlds, "run.cfg"),
             aloud="the setting SYMMETRY is ignored"),
        Case("no everystate", 2, out + f"{FAST}, the TLA+ checker, is not in", "run `@PLUGIN@-logic-gate setup`", "`PAY-R1` (property, Lean)",
             without=f"everystate-{EVERYSTATE}"),
        # Lean audit
        *[Case(f"audit: {axiom}", 1, both, words, "property tests pass", facts=fact("proof", {"axioms": ["propext", axiom]}))
          for axiom, words in (("sorryAx", "`sorry`"), ("pay_r1._native.native_decide.ax_1", "`native_decide`"),
                               ("Lean.ofReduceBool", "`native_decide`"), ("cheat", "the axiom `cheat`"))],
        Case("audit: a new axiom", 1, "`cheat` is a new axiom", facts=also(kind="axiom", name="cheat")),
        Case("audit: sorry in a lemma", 1, "`helper` uses `sorry`", facts=also(kind="uses", name="helper", axiom="sorryAx")),
        Case("audit: other code runs", 1, "`pay` runs other code", facts=also(kind="override", name="pay")),
        Case("audit: a file left out", 1, "Extra.lean is not part of the audited modules", files={"lean/Extra.lean": "x"}),
        Case("audit: cut short", 1, both + "the audit fails", facts=lambda facts: facts.pop()),
        Case("the second kernel check", 1, "the second kernel check refuses it", args="--full --kind lean",
             files={"lean/kernel.txt": "mismatch"}),
        # exact statement
        Case("statement: another type", 1, both, "is not exactly `PAY_R1`", facts=fact("proof", {"matches": False})),
        Case("statement: no theorem", 1, both, "no theorem `pay_r1`", facts=lambda facts: facts[2].update(proof=None, against=None)),
        Case("statement: only a definition", 1, both, "no theorem `pay_r1`", facts=fact("proof", {"theorem": False})),
        Case("statement: nothing settles it", 1, "no theorem settles the statement `PAY_R9`",
             facts=also(kind="statement", name="PAY_R9", module="Spec")),
        Case("statement: outside Spec", 1, both, "is not in a statement file", facts=fact("module", "Proofs")),
        Case("statement: no Rule", 1, both, "is no `Rule`", facts=fact("statement", False)),
        Case("statement: refuted", 1, "**Broken:** `PAY-R1`: refuted in Lean by `pay_r1`",
             facts=lambda facts: (fact("proof", {"matches": False})(facts), fact("against", {"matches": True})(facts))),
        Case("a stuck proof is said", 2, both + "no proof yet: nonlinear", "exit 2",
             change=edit("rules", 0, "lean", to={"statement": "PAY_R1", "cases": "pay", "stuck": "nonlinear"})),
        # empty proof
        Case("empty: no input reaches it", 1, both + "the rule may be empty", facts=fact("reached", {"matches": False})),
        Case("empty: reached by sorry", 1, both + "the rule may be empty", facts=fact("reached", {"axioms": ["sorryAx"]})),
        # shared cases
        Case("cases: the first difference", 1, both + "case ", '"asked"', "the code says", "the model says",
             files={"model.py": FAKE_TOOLS["model.py"].replace("min(c['asked'], c['limit'])", "c['limit']")}),
        Case("cases: an outcome never appears", 1, both, "`refused` 0 times", change=edit("cases", 0, "outcomes", "refused", to=1)),
        Case("cases: too few answers", 1, both + "the code answered 299 of 300 cases",
             files={"adapter.py": FAKE_TOOLS["adapter.py"].replace("for line in sys.stdin", "for line in list(sys.stdin)[:-1]")}),
        Case("cases: too few cases", 1, both + "the generator printed 299 of 300 cases",
             files={"cases.py": FAKE_TOOLS["cases.py"].replace("int(sys.argv[1])", "int(sys.argv[1]) - 1")}),
        # TLA+ reach
        Case("reach: an action never taken", 1, out + "the model never takes the action `Send`", files={"tla/mode.txt": "idle"}),
        Case("reach: holds without its protection", 1, out + "it still passes with Fence = FALSE", files={"tla/mode.txt": "weak"}),
        Case("a broken promise of the design", 1, "**Broken:** `OUT-R1`: in the TLA+ model, after Claim, Send",
             files={"tla/mode.txt": "broken"}),
        # recorded runs
        Case("runs: a damaged copy is accepted", 1, out + "the model accepts the run `calm` with drop", files={"tla/mode.txt": "lax"}),
        Case("runs: no events", 1, out + "the recorded run calm.ndjson has no events", files={"record.py": FAKE_TOOLS["record.py"].replace("in work()", "in []")}),
        Case("runs: no file", 1, out + "the recorder wrote no", files={"record.py": ""}),
        Case("runs: not the model", 1, out + "the recorded run `calm` of the real code is no behaviour", files=code('"claim", ', "")),
        Case("runs: a crash is no refusal", 1, out, "Parsing failed", files={"tla/mode.txt": "crash"}),
        Case("runs: events left unread", 1, out, "the model read 2 of 3 events", files={"tla/mode.txt": "blind"}),
        Case("runs: nothing to damage", 1, "no event", change=edit("tla", 0, "runs", "damage", 0, "at", to={"e": "x"})),
        # what is saved for the project's own tests
        Case("save: again changes nothing", 0, "saved, commit it", args="save", without="java"),
        Case("save: no everystate", 2, "run `@PLUGIN@-logic-gate setup`", args="save", without=f"everystate-{EVERYSTATE}"),
        Case("save: code and model differ", 1, "nothing was written", "case ", "the code says", "the model says", args="save",
             files=code("min(asked, limit)", "max(1, min(asked, limit) - 1)")),
        Case("save: a run the model refuses", 1, "nothing was written", '[e |-> "send"]', args="save",
             files={**code('"claim", ', ""), answers: None}),
        Case("save: a run that is gone", 0, args="save", files={"saved/box/old.json": FAKE_SAVED.get(calm, "")},
             writes=("saved/box/old.json",)),
        Case("save: ignored by git", 1, "is ignored by git", args="save", files={answers: None, ".gitignore": "*.jsonl\n"}),
        Case("save: no Lean", 2, "run `@PLUGIN@-logic-gate setup`", args="save", without="lean.ok"),
        Case("saved: no answers yet", 1, "the saved answers of `pay`: nothing is saved yet: run `@PLUGIN@-logic-gate save`", held,
             files={answers: None}),
        Case("saved: no runs yet", 1, "the saved runs of `box`: nothing is saved yet: run `@PLUGIN@-logic-gate save`", held, files={calm: None}),
        Case("saved: the model changed", 1, "is saved with", "the model says", "run `@PLUGIN@-logic-gate save`", held, files=half),
        Case("saved: the model changed, saved again", 0, held, files=half, resave=True),
        Case("saved: only some answers", 1, "there are 39 of 300", files={answers: FAKE_SAVED.get(answers, "").partition("\n")[0]}),
        Case("saved: the runs changed", 1, "event 1 of the run `calm` is saved as", "run `@PLUGIN@-logic-gate save`",
             files={**legal}, args="--kind property --kind runs"),
        Case("saved: a run too many", 1, "the run `old` is saved, but not recorded any more",
             files={"saved/box/old.json": FAKE_SAVED.get(calm, "")}),
        Case("saved: the code changed, seen without Lean", 1, "`test_saved_pay` fails: the code no longer does what is saved",
             files=code("min(asked, limit)", "max(1, min(asked, limit) - 1)"), args="--kind property"),
        Case("saved: a test that is not run", 1, "the test `test_saved_pay` of the saved answers of `pay` did not run",
             files={"t.py": FAKE_TESTS.replace('check("test_saved_pay", answers(), "not the saved answers")', '"test_saved_pay"')}),
        Case("saved: a test that does not read the answers", 1, "`test_saved_pay` passes although saved/pay.jsonl was damaged",
             "3 of 3 noticed", args="--full", files={"t.py": blind}),
        Case("saved: a test that does not read the runs", 1, "`test_saved_box` passes although saved/box was damaged",
             "3 of 3 noticed", args="--full", files={"t.py": deaf}),
        # planted faults
        Case("fault: nothing notices", 1, "2 of 3 noticed", "`F1` was not noticed by PAY-R1", args="--full",
             change=edit("faults", 0, "replace", to="min(limit, asked)")),
        Case("fault: does not compile", 1, "`F1` not a test: it does not compile", args="--full",
             change=edit("faults", 0, "replace", to="min(")),
        Case("fault: a model that does not compile", 1, "`F3` not a test: it does not compile", args="--full",
             change=edit("faults", 2, "replace", to="syntax error")),
        Case("fault: does not run", 1, "`F1` not a test", args="--full", change=edit("faults", 0, "replace", to="mim(asked, limit)")),
        Case("fault: text missing", 1, "`F1` not a test: its text is not in code_.py", args="--full",
             change=edit("faults", 0, "find", to="max(")),
        Case("fault: text twice", 1, "its text is 3 times in code_.py", change=edit("faults", 0, "find", to="im")),
        # rules changed
        Case("changed: wording", 0, "**Rules changed:** `PAY-R1` wording: compare with the accepted plan or the issue",
             uncommitted={"logic.json": edit("rules", 0, "rule", to="about the limit")}),
        Case("changed: a statement file", 0, "**Rules changed:** `lean/Spec.lean`: compare", "plus uncommitted changes",
             uncommitted={"lean/Spec.lean": "PAY_R1 weaker\n"}),
        Case("changed: a rule is gone", 0, "`OUT-R1` removed", args="--kind property",
             uncommitted={"logic.json": lambda m: edit("faults", 1, to=None)(edit("rules", 1, to=None)(m))}),
        Case("changed: nothing to compare with", 2, "not compared: no commit nowhere", args="--base nowhere --kind property"),
        # assumptions
        Case("assumption: no guard", 1, "an assumption has no guard", change=edit("assumptions", 0, "guard", to=None)),
        Case("assumption: said to have no guard", 2, "they keep their word (guard: none, the bank gives no test account; Ana asks "
             "monthly)", "**Not proved:** none", change=edit("assumptions", 0, "guard", to={
                 "none": "the bank gives no test account; Ana asks monthly"})),
        Case("assumption: no guard and a guard", 2, "nothing stands beside it", change=edit("assumptions", 0, "guard", "none", to="x")),
        Case("assumption: no such test", 1, "no such test", change=edit("assumptions", 0, "guard", "test", to="test_gone")),
        Case("assumption: broken", 1, "an assumption does not hold", files=code("CONTRACT = True", "CONTRACT = False")),
        Case("assumption: no such alert", 1, "is not in code_.py", change=edit("assumptions", 0, "guard", to={"alert": "Late", "file": "code_.py"})),
        Case("assumption: an alert", 0, "(guard: the alert `SLOW`)", change=edit("assumptions", 0, "guard", to={"alert": "SLOW", "file": "code_.py"})),
        # time
        Case("time: tests", 2, "`PAY-R1`, `OUT-R1` property: time limit after 1 s", "**Holds:** none", change=edit(*quick, to=1),
             files=code("SLOW = False", "SLOW = True")),
        Case("time: a model", 2, out + "time limit after 6 s; property tests pass", change=edit("tla", 0, "timeout", to=6),
             files={"tla/mode.txt": "slow"}),
        # the rest of the report
        Case("a broken rule", 1, "**Broken:** `PAY-R1`: asked 9, limit 5, expected 5, got 9", files=code("min(asked, limit)", "asked")),
        Case("a known broken rule", 0, "**Broken:** `PAY-R1`: known, #12", change=edit("rules", 0, "known_broken", to="#12"),
             args="--kind property", resave=True, files=above),
        Case("a known broken rule: its planted fault waits", 0, "2 of 2 noticed; waiting for a known broken rule: `F1` (`PAY-R1`)",
             change=edit("rules", 0, "known_broken", to="docs/open.md, 3"), args="--full", resave=True, files=above),
        Case("a broken rule: its planted fault does not wait", 1, "2 of 3 noticed; `F1` not judged", args="--full", resave=True,
             files=above),
        Case("a known broken rule: its protection is not there yet", 0, "**Broken:** `OUT-R1`: known, #12", args="--kind property "
             "--kind tla", resave=True, change=edit("rules", 1, "known_broken", to="#12"), files=bare),
        Case("broken in the code and in the model", 1, "`OUT-R1`: expected one send; also broken in the TLA+ model\n",
             args="--kind property --kind tla", files={**code('"send", ', '"send", "send", '), "tla/mode.txt": "broken"}),
        Case("a known broken rule that holds", 1, "`PAY-R1` holds now: remove its mark", change=edit("rules", 0, "known_broken", to="#12")),
        Case("a test that is gone", 2, "the test test_pay_r1 did not run", args="--kind property",
             files={"t.py": FAKE_TESTS.replace('check("test_pay_r1", got <= 5', 'True or check("test_pay_r1", got <= 5')}),
        Case("no Lean", 2, both, "run `@PLUGIN@-logic-gate setup`", "`OUT-R1` (property, TLA+)", without="lean.ok"),
        Case("one rule: only its planted faults", 0, "1 of 1 noticed", args="--full --rule OUT-R1"),
        Case("one rule, one kind", 0, "**Holds:** `PAY-R1` (property)", "not picked: lean", args="--rule PAY-R1 --kind property", absent="OUT-R1"),
        # the manifest
        Case("manifest: a typo", 2, "unknown field 'refuse'", change=edit("rules", 0, "refuse", to="x")),
        Case("manifest: no property test", 2, "no 'tests'", change=edit("rules", 0, "tests", to=None)),
        Case("manifest: a model without cases", 2, "nothing ties to the code", change=edit("rules", 0, "lean", "cases", to="x")),
        Case("manifest: a missing damage", 2, "none of the kind double", change=edit("tla", 0, "runs", "damage", 3, to=None)),
        Case("prepare: packages that are only fetched take no slot", 0, held, change=prepares("true"), files={"pyproject.toml": "hatchling"}),
        Case("prepare: a native package takes a slot", 2, "`prepare` failed: it took a build slot", change=prepares("true"),
             files={"pyproject.toml": '[build-system]\nrequires = ["maturin>=1.15"]\n'}),
        Case("prepare: a compiler takes a slot", 2, "`prepare` failed: it took a build slot", change=prepares("make"),
             files={"pyproject.toml": "hatchling"}),
        Case("manifest: no saved answers", 2, "cases pay: no 'saved'", args="check", change=edit("cases", 0, "saved", to=None)),
        Case("manifest: no saved runs", 2, "tla box, runs: no 'saved'", args="check", change=edit("tla", 0, "runs", "saved", to=None)),
        Case("manifest: no such test of the saved answers", 2, "no test test_gone", change=edit("cases", 0, "saved", "test", to="test_gone")),
        Case("manifest: saved outside", 2, "is not inside the folder", args="save", change=edit("cases", 0, "saved", "file", to="../pay.jsonl")),
        Case("manifest: saved over something else", 2, "code_.py was not written by `save`", args="save",
             change=edit("cases", 0, "saved", "file", to="code_.py")),
        Case("manifest: saved runs beside something else", 2, "tla/M.tla was not written by `save`", args="save",
             change=edit("tla", 0, "runs", "saved", "dir", to="tla")),
        Case("manifest: not saved yet is said", 0, "usable", "the saved runs of `box`: nothing is saved yet", args="check", files={calm: None}),
        Case("manifest: off changes nothing", 2, "has it already; is it a protection", change=edit("rules", 1, "tla", "off", "Fence", to="TRUE")),
        Case("manifest: another Lean", 2, "lean-toolchain must say", files={"lean/lean-toolchain": "leanprover/lean4:v4.1.0\n"}),
        Case("go: each test runs", 0, held, files={"go.mod": "", "t.py": "import os\nassert os.environ['GOFLAGS'].endswith('-count=1')\n" + FAKE_TESTS}),
        Case("changed: a covered file", 0, "code_.py", args="changed --base HEAD", uncommitted=code("False", "0"), without="java"),
        Case("changed: another file", 0, "needs no gate", args="changed --base HEAD", uncommitted={"README.md": "x"}),
    ]


APPLE = "Library"  # in the home folder, where the python3 of Apple keeps what it compiled


def goes_there(folder: Path) -> list[str]:
    """What is wrong with --there, beyond the report: tried with a stand-in for the build-slot command, which has another home
    folder and a copy of the worktree. tests/logic_there_test.py tries it with the real one."""
    case, wrong = Case("there", 0), []

    def project(name: str, files: dict[str, str], change=None) -> tuple[Path, dict[str, str], Path]:
        case.files, case.change = files, change
        env, home = case.lay(folder / name), folder / name / "project"
        case.commit(home, env)
        return home, env, folder / name / "far"

    def gate(home: Path, env: dict[str, str], *words: str) -> subprocess.CompletedProcess:
        return gate_in(home, env, "run", "--base", "HEAD", *words)

    def expect(what: str, done: subprocess.CompletedProcess, code: int, *said: str, far: bool, absent: str = "") -> None:
        if done.returncode != code or any(x not in done.stderr for x in said) or (ELSEWHERE in done.stdout) != far \
                or (absent and absent in done.stderr) or ("## Logic proof" in done.stdout) != (code != 2):
            wrong.append(f"--there, {what}: exit {done.returncode}, not {code}\n{done.stdout}{done.stderr[-3000:]}")

    # the files that the gate writes there lie beside the worktree, and go with the copy when another worktree comes
    home, env, far = project("one", {"t.py": "import os\nassert 'SSH_CLIENT' not in os.environ, 'bash reads more here'\n" + FAKE_TESTS})
    expect("all holds", gate(home, env, "--full", "--there"), 0, far=True, absent="--- ")
    work = far / "copy" / ".@PLUGIN@-logic"
    if {x.name for x in far.iterdir()} - {APPLE} != {"copy", "mode", "owner"} or not work.is_dir() or (folder / "one/cache/work").exists():
        wrong.append(f"--there leaves files elsewhere: {sorted(map(str, far.rglob('*')))[:40]}")
    else:
        left = next(work.glob("*/tree")) / "left"
        left.touch()
        expect("the same worktree again", gate(home, env, "--there"), 0, far=True)
        wrong += [] if left.exists() else ["--there builds all again for the same worktree"]
        other = shutil.copytree(home, folder / "one" / "other")
        expect("another worktree", gate(other, env, "--there"), 0, far=True)
        wrong += ["--there: another worktree finds what the one before left"] if left.exists() else []
    # an error that nobody expected, as on a full disk
    shutil.rmtree(work)
    work.write_text("in the way")
    expect("no folder can be made", gate(other, env, "--there"), 2, "not finished on that computer: FileExistsError", far=False)
    work.unlink()
    # who does not take it, and what may not go or came as something else: then it runs here
    for mode, reason in (("all 2 places are busy", "slot: all 2 places are busy: the check runs here\n"), ("64", "the check runs here\n"),
                         ("edited", "the files changed while they were sent\n")):
        write(far, {"mode": mode})
        expect(mode, gate(home, env, "--there"), 0, reason, far=False, absent="did not run;")
    shutil.rmtree(far)
    done = gate(home, env, "--there")
    expect("no list", done, 0, "slot: no list of other computers: the check runs here\n", far=False)
    if done.stderr.count("computer") != 1:
        wrong.append(f"--there without a list says more than one line about it: {done.stderr}")
    home, env, far = project("secret", {"key.pem": "x"})
    expect("a file that stays here", gate(home, env, "--there"), 0, "key.pem did not go there\n", "the check runs here\n", far=False)
    # a computer that is lost, and a job that is ended
    for code, reason in ((69, "run it once more"), (137, "ended for memory"), (9, "exit code 9")):
        write(far, {"mode": str(code)})
        (home / "key.pem").unlink(missing_ok=True)
        done = gate(home, env, "--there")
        if done.returncode != 2 or "not finished: " not in done.stderr or reason not in done.stderr:
            wrong.append(f"--there, the command exits {code}: {done.returncode} {done.stderr[-500:]}")
    # the log of what failed, and of nothing else
    home, env, far = project("broken", {"code_.py": FAKE_CODE.replace("min(asked, limit)", "asked")})
    done = gate(home, env, "--full", "--there")
    expect("a broken rule", done, 1, "-tests-1.log: exit code 1\n$ python3 t.py\n", "FAILED t.py::test_pay_r1 - AssertionError: PAY-R1: asked 9",
           far=True, absent="-off-")
    if "-fault-F2-" in done.stderr:
        wrong.append(f"--there shows the log of a check that noticed its planted fault:\n{done.stderr}")
    if "FAILED t.py" in gate(home, env).stderr:
        wrong.append("the log of a failed check is printed here, too")
    # crates that cargo has not loaded there
    def offline(manifest: dict) -> None:
        manifest["tests"][0]["command"] = ["env", "A=1", "cargo", "test", "--offline"]
    home, env, far = project("offline", {}, offline)
    expect("--offline", gate(home, env, "--there"), 0, "loads the crates", far=True)
    write(far, {"no-login": ""})
    (far / "crates").unlink(missing_ok=True)
    expect("crates that cannot be loaded", gate(home, env, "--there"), 0, "failed to authenticate\n", "the check runs here\n", far=False)
    # a program that is only here, and one that is nowhere
    def programs(manifest: dict) -> None:
        manifest["tests"][0]["command"], manifest["compile"] = ["env", "A=1", "only-here", "t.py"], [["nowhere"], ["./not-made-yet"]]
    home, env, far = project("program", {}, programs)
    write(folder, {"only/only-here": '#!/bin/sh\nexec python3 "$@"\n'})
    (folder / "only/only-here").chmod(0o755)
    write(far, {"path": env["PATH"]})
    env["PATH"] = f"{folder / 'only'}{os.pathsep}{env['PATH']}"
    expect("a program that is missing there", gate(home, env, "--there"), 0, "`only-here` is not installed there\n", "the check runs here\n", far=False,
           absent="nowhere")
    if (far / "copy/.@PLUGIN@-logic").exists():
        wrong.append("--there, a program that is missing there: a check ran there before it was found")
    (folder / "only/only-here").unlink()
    expect("a program that is missing here, too", gate(home, env, "--there", "--kind", "property"), 1, "the test test_pay_r1 did not run there: env: ",
           "the check runs here\n", far=False)
    # an environment that somebody made by hand, and only here
    home, env, far = project("prepare", {"pyproject.toml": "", "made.py": "import os\nassert 'FAR' in os.environ, 'no environment'\n"},
                             lambda manifest: manifest.update(prepare=[{"command": ["python3", "made.py"], "inputs": ["pyproject.toml"]}]))
    expect("`prepare` fails there", gate(home, env, "--there"), 0, "`prepare` failed there: AssertionError: no environment\n",
           "the check runs here\n", far=False)
    # an end in the middle
    pid = folder / "pid"
    home, env, far = project("ended", {"code_.py": FAKE_CODE.replace("SLOW = False", "SLOW = True"), "t.py": FAKE_TESTS.replace(
        "if code_.SLOW:", f"if code_.SLOW and open({str(pid)!r}, 'w').write(str(os.getpid())):")})
    running = subprocess.Popen([sys.executable, os.path.abspath(__file__), "run", "--there"], cwd=home, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT)
    until = time.monotonic() + 60
    while not (pid.exists() and pid.read_text()) and time.monotonic() < until:
        time.sleep(0.1)
    running.terminate()
    said = running.communicate(timeout=60)[0]
    try:
        os.kill(int(pid.read_text()), 0)
        wrong.append("--there: a check goes on over there when the gate has ended")
    except (OSError, ValueError):
        wrong += [] if pid.exists() and running.returncode == 143 else [f"--there, ended: exit {running.returncode}: {said.decode()}"]
    return wrong


def comes_back(folder: Path) -> list[str]:
    """What is wrong when a test does not run over there: the check runs here, before a planted fault, and one line says why. Only here is
    there a variable FAR. Two suites run side by side, however busy this computer is."""
    case, wrong, main_ = Case("back", 0), [], '\n\nif __name__ == "__main__":'
    write(folder, {"logic_gate.py": Path(__file__).read_text(encoding="utf-8").replace(main_, f"\n\nwaited = lambda _: None{main_}")})
    skips = "if name == {!r} and {}:\n        return print('SKIPPED [57] tests/browser/conftest.py:27: no browser') or True\n    if len(sys.argv)"

    def tried(what: str, back: str | None, *words: str, code: int = 0, tests: str = FAKE_TESTS, more: dict | None = None, change=None) -> None:
        """`back` is the test that is named, and None when the report has to be the one from there."""
        case.files, case.change = {"t.py": tests, **(more or {})}, change
        place = folder / what.replace(" ", "-")
        env, home = case.lay(place), place / "project"
        case.commit(home, env)
        with ThreadPoolExecutor(1) as pool:  # each has its own cache; nobody waits for the other
            alone = pool.submit(gate_in, home, {**env, "LOGIC_TOOLS": str(shutil.copytree(place / "cache", place / "cache-2"))},
                                "run", "--base", "HEAD", "--seed", "7", *words, gate=folder / "logic_gate.py")
            far = gate_in(home, env, "run", "--base", "HEAD", "--seed", "7", "--there", *words, gate=folder / "logic_gate.py")
            here = alone.result()
        said = [line for line in far.stderr.splitlines() if line.startswith("logic_gate: ") or "runs here" in line]
        if back is not None:
            found = same_there(here, far, True)
            found += [] if said == [f"logic_gate: the test {back}", "the check runs here"] else [f"it says {said}"]
        else:
            found = [] if ELSEWHERE in far.stdout and "runs here" not in far.stderr else ["the report is not the one from there"]
        found += [] if far.returncode == code else [f"exit {far.returncode}, not {code}"]
        logs = [path.name for path in place.glob("far/copy/.@PLUGIN@-logic/*/logs/*.log")]
        if not logs or back is not None and any("fault" in name or "damaged" in name for name in logs):
            found.append(f"over there ran {logs}")
        wrong.extend(f"--there, {what}: {text}\n{far.stdout}{far.stderr[-1500:]}" for text in found)

    def skipping(test: str, when: str = "'FAR' not in os.environ") -> str:
        return FAKE_TESTS.replace("if len(sys.argv)", skips.format(test, when), 1)
    reason = "did not run there: SKIPPED [57] tests/browser/conftest.py:27: no browser"
    tried("a test that is skipped there", f"test_pay_r1 {reason}", "--full", tests=skipping("test_pay_r1"))
    tried("one that is skipped here too", f"test_pay_r1 {reason}", "--full", code=2, tests=skipping("test_pay_r1", "True"))
    quick = ("--kind", "property")
    tried("the test of saved answers", f"test_saved_pay {reason}", *quick, tests=skipping("test_saved_pay"))
    tried("the guard of an assumption", f"test_contract {reason}", *quick, tests=skipping("test_contract"))
    tried("a test of a rule that is not picked", None, *quick, "--rule", "OUT-R1", tests=skipping("test_pay_r1"))
    tried("a test that fails there", None, *quick, code=1, tests=FAKE_TESTS.replace("got <= 5", "got <= 5 and 'FAR' in os.environ"))
    tried("a suite that is late there", None, *quick, code=2, tests=FAKE_TESTS.replace("if code_.SLOW:", "if 'FAR' not in os.environ:"),
          change=edit("tests", 0, "timeout", to=2))

    # two suites: the slow one, which is asked first, holds the same test, or another one
    def two(name: str):
        return lambda manifest: manifest["tests"].insert(0, {"command": ["python3", "slow.py"], "results": "pytest", "files": ["slow.py"]}) \
            or manifest["rules"][1].update(tests=["test_out_r1", name])
    began, over = folder / "began", folder / "over"
    slow = f"import os, pathlib, time\nif 'FAR' not in os.environ:\n    pathlib.Path({str(began)!r}).write_text(str(os.getpid()))\n    time.sleep(%s)\n" \
           f"    pathlib.Path({str(over)!r}).touch()\nprint('PASSED slow.py::%s')\n"
    waits = f"import os, pathlib, time\nwhile 'FAR' not in os.environ and not pathlib.Path({str(began)!r}).exists():\n    time.sleep(0.05)\n"
    tried("a slow suite beside it", f"test_pay_r1 {reason}", *quick, tests=waits + skipping("test_pay_r1"), more={"slow.py": slow % (15, "test_slow")},
          change=two("test_slow"))
    if over.exists() or not began.exists() or int(began.read_text()) in processes():
        wrong.append(f"--there, a slow suite beside it: it waited for that one, or that one goes on: {over.exists()}")
    began.unlink(missing_ok=True)
    tried("another suite that holds the test", None, *quick, tests=waits + skipping("test_out_r1"), more={"slow.py": slow % (1, "test_out_r1")},
          change=two("test_out_r1"))
    return wrong


def beside_it(folder: Path) -> list[str]:
    """What is wrong with a project that needs other repositories: they lie beside it in the copy, the report names them, and
    nothing is written into them. tests/logic_there_test.py makes the same report on another computer."""
    case, wrong, ws = Case("beside", 0), [], folder / "ws"
    case.files = {"t.py": "import pathlib\nsaid = pathlib.Path('../library/says.txt').read_text()\n"
                          "assert pathlib.Path('../library/../thing/t.py').samefile('t.py'), 'not called like its repository'\n"
                          "assert pathlib.Path('../far/off/x.txt').exists() and pathlib.Path('vendor/inner/x.txt').exists()\n"
                          "assert not pathlib.Path('../library/.env').exists() and not pathlib.Path('../plain').exists()\n"
                          "assert said != 'new' or not pathlib.Path('../library/old.txt').exists(), 'a file that is gone'\n"
                          "pathlib.Path('../library/written').touch()\n" + FAKE_TESTS}
    env = case.lay(folder)
    home, library, off, inner = folder / "project", ws / "library", ws / "far/off", ws / "issue-9/vendor/inner"
    write(ws, {"library/package.json": '{"dependencies": {"off": "file:../far/off/x", "us": "link:../thing"}}',
               "library/says.txt": "old", "library/old.txt": "", "library/.env": "", "far/off/x.txt": "", "plain/x.txt": ""})
    (off / "x").mkdir()
    home = home.rename(ws / "issue-9")
    (ws / "thing").symlink_to("issue-9")  # the project itself, and no neighbour
    write(home, {"vendor/inner/x.txt": "inner"})
    for root in (library, off, inner, home):
        case.commit(root, env)
    for root, name in ((home, "thing"), (library, "Library")):
        subprocess.run(["git", "-C", str(root), "remote", "add", "origin", f"git@example.invalid:some-org/{name}.git"], check=True)
    needs = {"dependencies": {"library": "file:../library", "inner": "file:vendor/inner"}}

    def tried(what: str, beside: str | None, *said: str, **more: str) -> Path | None:
        """Runs the property tests. `beside` is what the report says of the neighbours."""
        write(home, {"package.json": json.dumps({"dependencies": {**needs["dependencies"], **more}})})
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for root in (library, off, inner) for path in root.rglob("*")
                  if path.is_file()}
        done = gate_in(home, env, "run", "--base", "HEAD", "--kind", "property")
        after = {path: (path.read_bytes(), path.stat().st_mtime_ns) for root in (library, off, inner) for path in root.rglob("*")
                 if path.is_file()}
        line = re.search(r"^- \*\*Neighbours:\*\* (.*)\n- \*\*Run:", done.stdout, re.M)
        if done.returncode or (line and line[1]) != beside or any(x not in done.stderr for x in said) or before != after:
            wrong.append(f"a project with neighbours, {what}: exit {done.returncode}; it wrote into them: "
                         f"{before != after}; not {beside!r} in\n{done.stdout}{done.stderr[-2500:]}")
        return next((path for path in (folder / "cache/work").glob("issue-9-*") if path.is_dir()), None)

    def head(root: Path) -> str:
        return (git(root, "rev-parse", "HEAD") or "").strip()

    in_it, by_it, by_them = f"`inner` at {head(inner)}", f"`Library` at {head(library)}", f"`off` at {head(off)}"
    work = tried("all there", f"{by_it}, {in_it}, {by_them}")
    if work and (work / "beside/thing").is_dir():
        (work / "beside/thing/built").touch()
        write(library, {"says.txt": "new"})
        (library / "old.txt").unlink()
        dirty = f"{by_it} plus uncommitted changes, {in_it}, {by_them}"
        tried("changed", dirty)
        wrong += [] if (work / "beside/thing/built").exists() else ["what was built is gone when a neighbour changes"]
        tried("no repository", f"{dirty}, `../plain` is not in the copy: no git worktree, `{ws}/plain` is not in the copy: no git "
              "worktree", "../plain, which package.json names, is in no git worktree: it is not in the copy", x="file:../plain",
              y=f"file:{ws}/plain")
        tried("an absolute path", f"{dirty}, `{library}` is not in the copy: an absolute path", x=f"file:{library}")
    else:
        wrong.append("the copy of a project with neighbours is not called like its repository")
    # a planted fault stays in the project
    (home / "link.py").symlink_to(library / "says.txt")
    for path, why in (("../library/says.txt", 2), ("vendor/inner/x.txt", 2), ("link.py", 2), ("code_.py", 0)):
        manifest = fake_manifest()
        manifest["faults"][0]["file"] = path
        write(home, {"logic.json": json.dumps(manifest)})
        done = gate_in(home, env, "check")
        if done.returncode != why or (f"fault F1: {path} is not a file of this project" in done.stderr) != bool(why):
            wrong.append(f"a planted fault in {path}: exit {done.returncode}: {done.stderr}")
    # without a neighbour the report is as ever, and nothing of them stays in the copy
    needs["dependencies"].clear()
    (home / "link.py").unlink()
    write(home, {"t.py": FAKE_TESTS})
    write(work or folder, {"library/says.txt": "what `../library/says.txt` is from the new place of the copy"})
    tried("none any more", None)
    if work and ((work / "beside").exists() or not (work / "tree/t.py").is_file() or not (work / "library/says.txt").exists()):
        wrong.append("the copy of a project keeps the neighbours that it had, or something else is deleted")
    return wrong


CLOCK_STANDS = """
def stands(write):
    def wrote(path, *what, **how):
        done = write(path, *what, **how)
        if path.suffix == ".py":
            os.utime(path, (10**9, 10**9))
        return done
    return wrote
Path.write_bytes, Path.write_text = stands(Path.write_bytes), stands(Path.write_text)
signal.signal(signal.SIGHUP, signal.SIG_DFL)  # also when these tests run under nohup
"""
FAKE_IMPORTS = r'''import os, pathlib, signal, subprocess, sys, time
sys.path.insert(0, ".")
import other
def child(text, wait=True):
    """A program with an environment of its own, so it writes a .pyc."""
    job = subprocess.Popen([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, '.')\n" + text], env={}, start_new_session=True)
    assert not wait or job.wait() == 0
late = f"""import importlib.util as u, importlib._bootstrap_external as b, pathlib, time
path, wrote = pathlib.Path('code_.py'), pathlib.Path({WROTE!r})
time_, text = int(path.stat().st_mtime), path.read_bytes()
wrote.with_suffix('.read').touch()
while path.read_bytes() == text:
    time.sleep(0.01)
kept = pathlib.Path(u.cache_from_source('code_.py'))
kept.parent.mkdir(parents=True, exist_ok=True)
kept.write_bytes(b._code_to_timestamp_pyc(compile(text, 'code_.py', 'exec'), time_, len(text)))
wrote.touch()"""
def until(path):
    end = time.time() + 300  # only a mistake takes so long, also on a busy computer
    while not path.exists() and time.time() < end:
        time.sleep(0.01)
    assert path.exists(), path
BEFORE
import code_
AFTER
for name, fine in (("test_a", code_.LIMIT == 5), ("test_b", code_.LIMIT != 7)):
    if sys.argv[1:] in ([], [name]):
        print("PASSED" if fine else "FAILED", f"t.py::{name}")
'''


def runs_what_lies_there(folder: Path) -> list[str]:
    """What is wrong with a planted fault that is taken out: the code that runs is that of the file as it lies there. The clock stands
    still for the gate, so all that it writes has the same second, and each fault has the length of the right text."""
    wrong, text = [], Path(__file__).read_text(encoding="utf-8")
    write(folder, {"gate.py": text.replace('\n\nif __name__ == "__main__":', f'\n{CLOCK_STANDS}\n\nif __name__ == "__main__":')})
    first, twice, unseen = ("A-F1", "code_.py", "5", "6", "A-R1"), ("A-F2", "code_.py", "5", "7", "B-R1"), ("A-F3", "other.py", "a", "b", "A-R1")
    one, both, missed = "1 of 1 noticed\n", "2 of 2 noticed\n", "1 of 2 noticed; `A-F3` was not noticed by A-R1\n"
    in_fault, always = "if code_.LIMIT != 5:\n    child('import code_')", "child('import code_')"

    def project(name: str, faults: list[tuple], after: str, before: str = "", compiled: bool = False) -> tuple[Path, dict[str, str]]:
        case = Case(name, 0, files={"code_.py": "LIMIT = 5\n", "other.py": "WORD = 'a'\n", "t.py": FAKE_IMPORTS.replace(
            "{WROTE!r}", repr(str(folder / name / "wrote"))).replace("BEFORE", before).replace("AFTER", after)})
        env, home = case.lay(folder / name), folder / name / "project"
        rule = {"rule": "x", "source": "x", "allowed": "x", "refused": "x"}
        write(home, {"logic.json": json.dumps({
            "covered": ["code_.py"], "compile": [["python3", "-m", "compileall", "-q", "code_.py"] if compiled else ["true"]],
            "tests": [{"command": ["python3", "t.py"], "only": ["{test}"], "results": "pytest", "files": ["t.py"]}],
            "rules": [{"id": "A-R1", "tests": ["test_a"], **rule}, {"id": "B-R1", "tests": ["test_b"], **rule}],
            "faults": [{"id": name, "file": file, "find": find, "replace": to, "noticed_by": [by]} for name, file, find, to, by in faults]})})
        case.commit(home, env)
        return home, env

    def expect(what: str, home: Path, env: dict[str, str], code: int, *words: str, said: str = "") -> None:
        done = gate_in(home, env, "run", "--base", "HEAD", *words, gate=folder / "gate.py")
        if done.returncode != code or said not in done.stdout or ("--there" in words) != (ELSEWHERE in done.stdout):
            wrong.append(f"a planted fault, {what}: exit {done.returncode}, not {code} with {said!r}\n{done.stdout}{done.stderr[-1500:]}")

    place = project("next", [first], in_fault)
    expect("the run with it", *place, 0, "--full", said=one)
    expect("the next run", *place, 0, said="**Broken:** none")
    closed = in_fault + "\n    for path in ('__pycache__', '.'):\n        os.path.isdir('__pycache__') and os.chmod(path, 0o555)"
    late = f"if code_.LIMIT != 5:\n    child(late, wait=False)\n    until(pathlib.Path({str(folder / 'late/wrote.read')!r}))"
    waits = f"if other.WORD != 'a':\n    until(pathlib.Path({str(folder / 'late/wrote')!r}))"
    for what, name, faults, after, code, said, more in (
            ("and a later one that nothing notices", "later", [first, unseen], in_fault, 1, missed, {}),
            ("where nothing can be deleted", "closed", [first, unseen], closed, 1, missed, {}),
            ("and a program that writes when it is taken out", "late", [first, unseen], late, 1, missed, {"before": waits}),
            ("after the right code", "right", [first], always, 0, one, {}), ("and another one in the same file", "two", [first, twice], always, 0, both, {}),
            ("that does not compile", "bad", [("A-F1", "code_.py", "5", "(", "A-R1")], always, 1, "0 of 1 noticed; `A-F1` not a test: it does not compile", {"compiled": True})):
        place = project(name, faults, after, **more)
        expect(what, *place, code, "--full", said=said)
        if name in ("later", "two"):
            expect(f"{what}, on another computer", *place, code, "--full", "--again", "--there", said=said)

    # a gate that ends in the middle: the next run has the right code, and nothing of the first one goes on
    for name, sign, code in (("killed", signal.SIGKILL, -signal.SIGKILL), ("hung up", signal.SIGHUP, 129)):
        pid = folder / f"{name}.pid"
        home, env = project(name, [first], f"if code_.LIMIT != 5:\n    child('import code_')\n    open({str(pid)!r}, 'w').write(str(os.getpid()))\n"
                                           "    while str(os.getpid()) not in pathlib.Path('../running').read_text().split():\n        time.sleep(0.01)\n"
                                           f"    os.kill(os.getppid(), {int(sign)})\n    time.sleep(60)")
        done = gate_in(home, env, "run", "--base", "HEAD", "--full", gate=folder / "gate.py")
        left = next((folder / name / "cache/work").glob("*/tree/code_.py")).read_text(encoding="utf-8")
        if done.returncode != code or (left == "LIMIT = 5\n") != (sign != signal.SIGKILL):
            wrong.append(f"a gate that is {name} with a planted fault: exit {done.returncode}, and it leaves {left!r}\n{done.stderr[-1500:]}")
        expect(f"after a gate that was {name}", home, env, 0, said="**Broken:** none")
        if int(pid.read_text(encoding="ascii")) in processes() and (sys.platform == "linux" or sign != signal.SIGKILL):
            wrong.append(f"what a gate that was {name} had started still goes on in the next run")

    # what an earlier run left, also beside the files of a neighbour; nothing outside the copy is touched
    base, away = (folder / "base").resolve(), folder / "away"
    write(folder, {"root/a/x.py": "1", "root/b/x.py": "1", "root/c/x.py": "1", "root/d/x.txt": "1", "library/x.py": "1", "away/__pycache__/keep": "", "away/x.py": "1"})
    copy = Copy(folder / "root", folder / "root", "thing", base)
    copy.tree.mkdir(parents=True)
    write(copy.tree, {f"{name}/__pycache__/x.pyc": "" for name in ("a", "c", "d", "../library")})
    (copy.tree / "b").mkdir()
    (copy.tree / "b/__pycache__").symlink_to(away / "__pycache__")
    (copy.tree / "out").symlink_to(away)
    (copy.tree / "c/__pycache__").chmod(0o555)
    copy.sync(["a/x.py", "b/x.py", "c/x.py", "d/x.txt", "../library/x.py"])
    copy.forget_compiled([copy.tree / "out/x.py"])
    kept = sorted(os.path.relpath(path.parent, copy.tree) for path in (copy.tree / "..").resolve().rglob("__pycache__/x.pyc"))
    if kept != ["d/__pycache__"] or os.path.lexists(copy.tree / "b/__pycache__") or not (away / "__pycache__/keep").exists():
        wrong.append(f"what Python kept of an earlier run: {kept} is left, and outside the copy {sorted(map(str, away.rglob('*')))}")
    for name, texts, lengths in (("a/x.py", (b"2", b"3", b"44"), [2, 3, 4]), ("d/x.txt", (b"2", b"3", b"44"), [1, 1, 2])):
        found = []
        for text in texts:
            copy.put(copy.tree / name, text)
            found.append((copy.tree / name).stat().st_size)
        (copy.tree / name).unlink()
        copy.put(copy.tree / name, b"1", planted=False)
        if found != lengths or (copy.tree / name).read_bytes() != b"1":
            wrong.append(f"a planted fault in {name} has the lengths {found}, not {lengths}")
    return wrong


def builds_in_the_copy(folder: Path) -> list[str]:
    """What is wrong with the environment of a check: what cargo and Python make stays in the copy, and go skips no test."""
    wrong, before = [], dict(os.environ)
    write(folder, {"bin/go": "#!/bin/sh\necho -tags=mine\n", "none/x": "", "shared/config.toml": "[build]\ntarget-dir = '/all'\n", "other/config.toml": "[build]\njobs = 2\n",
                   "broken/config.toml": "["})
    (folder / "bin/go").chmod(0o755)
    try:
        os.environ.update({name: "/elsewhere" for name in (*TARGETS, "PYTHONPYCACHEPREFIX")}, PATH=f"{folder / 'bin'}{os.pathsep}{before['PATH']}")
        for cargo, target in (("none", None), ("other", None), ("broken", None), ("shared", str(folder / "target"))):
            os.environ["CARGO_HOME"] = str(folder / cargo)
            env = Runner(argparse.Namespace(base=folder)).env
            if [env.get(name) for name in TARGETS] != [target] * len(TARGETS) or "PYTHONPYCACHEPREFIX" in env:
                wrong.append(f"the environment of a check, cargo's settings {cargo}: {[env.get(name) for name in TARGETS]}")
        for flags, wanted in (("", "-tags=mine -count=1"), ("-tags=x", "-tags=x -count=1")):
            os.environ["GOFLAGS"] = flags
            wrong += [] if go_flags() == wanted else [f"the flags of go, of {flags!r}: {go_flags()!r}, not {wanted!r}"]
    finally:
        os.environ.clear()
        os.environ.update(before)
    return wrong


FAKE_PYTEST = r'''"""Runs the tests of the files it is told, as pytest does: `-k` picks by a part of the name, `-x` stops at the first that fails."""
import json, sys, time
sys.path.insert(0, ".")
import code_
words = sys.argv[1:]
print(json.dumps(words), file=open(LOG, "a"))
bad = code_.pay(9, 5) != 5
tests = {"a.py": [("test_quick", bad and QUICK), ("test_slow", bad)], "b.py": [("test_b", False)], "c.py": [("test_far", False)]}
code = 0
for name, fails in [test for file in words if file in tests for test in tests[file]]:
    if "-k" in words and words[words.index("-k") + 1] not in name:
        continue
    if name == "test_slow" and bad and QUICK:  # the other one ends it
        time.sleep(20)
        print("slow", file=open(LOG + ".end", "a"))
    print(f"{'FAILED' if fails else 'PASSED'} x.py::{name}")
    code = code or int(fails)
    if fails and "-x" in words:
        break
sys.exit(code)
'''


def plants_cheaply(folder: Path) -> list[str]:
    """What is wrong with the test runs that a planted fault costs: too many, too large ones, or another report for it."""
    case, wrong, log = Case("cheap", 0), [], folder / "log"
    few, held = ["-x", "-n", "0", "a.py", "-k"], "- **Planted faults:** 1 of 1 noticed\n"

    def two_suites(manifest: dict) -> None:
        manifest["rules"] = [{**manifest["rules"][0], "tests": ["test_slow", "test_quick", "test_far"]}]
        manifest["rules"][0].pop("lean")
        manifest["faults"] = [{**manifest["faults"][0], "noticed_by": ["PAY-R1"]}]
        manifest["tests"] = [{"command": ["python3", "pytest", "-n", "4", *files], "only": ["-k", "{test}"], "results": "pytest",
                              "files": files} for files in (["a.py", "b.py"], ["c.py"])]
        for name in ("lean", "cases", "tla", "assumptions"):
            manifest.pop(name)

    def fake(quick: bool) -> str:
        return FAKE_PYTEST.replace("LOG", repr(str(log))).replace("QUICK", str(quick))
    case.change, case.files = two_suites, {"a.py": "test_quick test_slow", "b.py": "test_b", "c.py": "test_far", "pytest": fake(True)}
    env = case.lay(folder)
    home, memory, ended = folder / "project", folder / "cache/noticed.json", folder / "log.end"
    case.commit(home, env)

    def tried(what: str, *runs: list[str], may: tuple[list[str], ...] = (), where: Path = home, noticed: str = held) -> None:
        """One full run: `runs` are what the test runs of the fault were told, those side by side in any order. Those that `may` be
        there are ended by one of these, or do not start."""
        log.write_text("", encoding="utf-8")
        done = gate_in(where, env, "run", "--full", "--again", "--base", "HEAD")
        told = [json.loads(line) for line in lines_of(log)][2:]  # the two suites, before the fault
        begun = [x for x in told if x not in may]
        if noticed not in done.stdout or done.returncode != int(noticed != held) or sorted(begun) != sorted(runs) or len(told) > len(runs) + len(may) \
                or not may and told[:1] != [*runs[:1]] or ended.exists():
            wrong.append(f"a planted fault, {what}: exit {done.returncode}, its tests ran with {told}, not {runs} and maybe {may}\n{done.stdout}{done.stderr[-1500:]}")

    quick, slow, far = [*few, "test_quick"], [*few, "test_slow"], ["-x", "-n", "0", "c.py", "-k", "test_far"]
    tried("the first time", quick, may=(slow, far))
    tried("the second time", quick)
    other = shutil.copytree(home, folder / "other")
    tried("in another worktree", quick, where=other)
    write(home, {"pytest": fake(False)})
    tried("when the test of the last time misses it", quick, slow, may=(far,))
    tried("after that", slow)
    write(home, {"pytest": fake(True)})
    for what, text in (("no JSON", "{"), ("another shape", "[1]"), ("another value", json.dumps(dict.fromkeys(json.loads(memory.read_text()), 1))),
                       ("a test that is gone", json.dumps(dict.fromkeys(json.loads(memory.read_text()), "test_gone")))):
        memory.write_text(text, encoding="utf-8")
        tried(f"with a broken memory: {what}", quick, may=(slow, far))
    tried("after a broken memory", quick)
    manifest = json.loads((home / "logic.json").read_text(encoding="utf-8"))
    manifest["faults"][0]["replace"] = "min(limit, asked)"
    write(home, {"logic.json": json.dumps(manifest)})
    memory.write_text(json.dumps({Noticed.key(manifest["faults"][0], "PAY-R1"): "test_quick"}), encoding="utf-8")
    tried("that nothing notices any more", quick, slow, far, noticed="0 of 1 noticed; `F1` was not noticed by PAY-R1\n")
    memory.unlink()
    memory.mkdir()
    tried("without a place for the memory", quick, may=(slow, far), where=other)
    return wrong


FAKE_RUN = r'''"""Runs one test as how.json says: when so many have begun, after so many seconds, with that end."""
import json, sys, time
name, many, seconds, says = sys.argv[-1], *json.load(open("how.json"))[sys.argv[-1]]
print("began", name, file=open("log", "a"))
until = time.time() + 15
while open("log").read().count("began") < many and time.time() < until:
    time.sleep(0.02)
time.sleep(seconds)
print("ended", name, file=open("log", "a"))
print(says)
sys.exit("FAILED" in says)
'''


def ends_when_noticed(folder: Path) -> list[str]:
    """What is wrong with the other tests of a planted fault once it is noticed: they end, those that wait do not start, and one whose
    rule has no failed test yet goes on."""
    wrong = []

    def tried(what: str, rules: dict[str, list[str]], how: dict[str, tuple], ends: set[str], first: dict[str, str], *,
              begin: int = 0, known: dict[str, str] | None = None, turns: Turns | None = None) -> list[Path]:
        """The tests called whole_* are one suite without `only`. `ends`: these run to their end. `begin`: no more than so
        many begin."""
        if wrong:  # with a mistake each of them may take long
            return []
        home = folder / f"{len(list(folder.glob('*')))}"
        tests = [test for some in rules.values() for test in some]
        write(home, {"pytest": FAKE_RUN, "log": "", "logs/x": "", "tmp/x": "", "a": " ".join(x for x in tests if x[:5] != "whole"),
                     "w": " ".join(x for x in tests if x[:5] == "whole"),
                     "how.json": json.dumps({name: (many, seconds, "\n".join(f"{end} x::{x}" for end, x in says)) for name, (many, seconds, *says) in how.items()})})
        gate = Gate.__new__(Gate)
        gate.copy, gate.suites, gate.pool = argparse.Namespace(home=home, base=home, logs=home / "logs"), {}, ThreadPoolExecutor(16)
        command = [sys.executable, "pytest"]
        gate.m = argparse.Namespace(tests=[{"command": command, "only": ["{test}"], "files": ["a"], "results": "pytest"},
                                           {"command": [*command, "whole"], "files": ["w"], "results": "pytest"}])
        gate.runner = Runner(gate.copy)
        gate.runner.limited, gate.runner.turns = [], turns or Turns(6)
        submit, sent = gate.pool.submit, []

        def in_order(work, item):
            """The next one comes when this one runs or stands in the line."""
            sent.append(submit(work, item))
            until = time.monotonic() + 0.5
            while len(gate.runner.turns.line) + len(gate.runner.turns.began) < sum(not job.done() for job in sent) and time.monotonic() < until:
                time.sleep(0.002)
            return sent[-1]

        def slowly(ends: list[End], end=gate.runner.end) -> None:
            """So that one whose turn came too early would begin."""
            time.sleep(0.2)
            end(ends)
        gate.pool.submit, gate.runner.end = in_order, slowly
        fault, memory = {"id": "F", "file": "a", "find": "x", "replace": "y"}, Noticed()
        memory.known = {memory.key(fault, rule): test for rule, test in (known or {}).items()}
        at = time.monotonic()
        ran, failed = gate.faulted_tests(fault, [{"id": rule, "tests": some} for rule, some in rules.items()], memory)
        gate.pool.shutdown()
        log = [line.split() for line in lines_of(home / "log")]
        began, over = ([name for did, name in log if did == x] for x in ("began", "ended"))
        logs = {path: path.read_text(encoding="utf-8").splitlines() for path in (home / "logs").glob("*.log")}
        cut = [lines for lines in logs.values() if lines[-1] == f"logic_gate: {ENOUGH}"]
        if {*over} != ends or failed != first or len(logs) > (begin or len(how)) or len(ran) != len(over) or len(cut) != len(logs) - len(over) \
                or len(began) != len({*began}) or gate.runner.running or time.monotonic() - at > 15 \
                or len(gate.runner.failed) != sum(done.code != 0 for _, done in ran):
            wrong.append(f"the tests of a fault, {what}: {log}, {len(ran)} count, failed first {failed}, {len(cut)} logs say it, {gate.runner.failed}")
        return sorted(logs, key=lambda path: path.stat().st_mtime)

    def fails(many: int, seconds: float, *tests: str) -> tuple:
        return many, seconds, *(("FAILED", test) for test in tests)
    slow, passes = (0, 20, ("PASSED", "x")), lambda name: (0, 0, ("PASSED", name))
    tried("one rule", {"R": ["t_slow", "t_fails"]}, {"t_slow": slow, "t_fails": fails(2, 0, "t_fails")}, {"t_fails"}, {"R": "t_fails"})
    logs = tried("two rules", {"R": ["t_slow", "t_fails"], "Q": ["t_later"]}, {"t_slow": slow, "t_fails": fails(3, 0, "t_fails"), "t_later": fails(3, 1.5, "t_later")},
                 {"t_fails", "t_later"}, {"R": "t_fails", "Q": "t_later"})
    if logs and "t_later" not in logs[-1].read_text(encoding="utf-8").splitlines()[0] or logs and logs[-1].stat().st_mtime - logs[-2].stat().st_mtime < 0.5:
        wrong.append("the tests of a fault: one whose rule has a failed test goes on until the other rule has one, too")
    tried("two rules share the one that goes on", {"R": ["t_fails", "t_both"], "Q": ["t_both"]}, {"t_fails": fails(2, 0, "t_fails"), "t_both": fails(2, 1, "t_both")},
          {"t_fails", "t_both"}, {"R": "t_fails", "Q": "t_both"})
    tried("two rules share the one that fails", {"R": ["t_slow", "t_both"], "Q": ["t_both", "t_slow2"]},
          {"t_slow": slow, "t_both": fails(3, 0, "t_both"), "t_slow2": slow}, {"t_both"}, {"R": "t_both", "Q": "t_both"})
    tried("a suite without `only` that nobody needs", {"R": ["t_fails", "whole_a"]}, {"t_fails": fails(2, 0, "t_fails"), "whole": slow}, {"t_fails"}, {"R": "t_fails"})
    tried("a suite without `only` that another rule needs", {"R": ["t_fails", "whole_a"], "Q": ["whole_b"]},
          {"t_fails": fails(2, 0, "t_fails"), "whole": fails(2, 1, "whole_a", "whole_b")}, {"t_fails", "whole"}, {"R": "t_fails", "Q": "whole_b"})
    tried("the one of the last time misses it", {"R": ["t_slow", "t_fails", "t_old"]}, {"t_slow": slow, "t_fails": fails(3, 0, "t_fails"), "t_old": passes("t_old")},
          {"t_old", "t_fails"}, {"R": "t_fails"}, known={"R": "t_old"})
    tried("nothing notices it", {"R": ["t_a", "t_b"]}, {"t_a": passes("t_a"), "t_b": passes("t_b")}, {"t_a", "t_b"}, {})
    names = [f"t_{x}" for x in "abcd"]
    tried("while work waits for a processor", {"R": [*names, "t_fails"]}, {**dict.fromkeys(names, slow), "t_fails": fails(5, 0, "t_fails")}, {"t_fails"}, {"R": "t_fails"},
          turns=Turns(6, waited=lambda: 90.0))
    waits = {**dict.fromkeys(names, slow), "t_fails": fails(0, 0.3, "t_fails")}
    tried("while there is no memory", {"R": ["t_fails", *names]}, waits, {"t_fails"}, {"R": "t_fails"}, begin=1, turns=Turns(6, Memory(0)))
    tried("while they wait for a turn", {"R": ["t_fails", *names]}, waits, {"t_fails"}, {"R": "t_fails"}, begin=2, turns=Turns(2))
    return wrong


def ends_all_of_it(folder: Path) -> list[str]:
    """What is wrong with the end of one run: all that it started ends with it, it counts nowhere, and others go on."""
    write(folder, {"tmp/x": "", "times": ""})
    wrong, done, alive = [], {}, {}
    runner = Runner(argparse.Namespace(base=folder, logs=folder, home=folder))
    runner.limited, runner.turns = [], Turns(4, Memory(64))

    def start(name: str, end: End, command: list[str], **how) -> threading.Thread:
        def check() -> None:
            try:
                done[name] = runner.run(name, command, 30, end=end, **how).code
            except (Ended, Stopped) as why:
                done[name] = type(why)
                alive[name] = set(processes())
        thread = threading.Thread(target=check, daemon=True)
        thread.start()
        return thread

    def comes(what) -> bool:
        until = time.monotonic() + 10
        while not (found := what()) and time.monotonic() < until:
            time.sleep(0.02)
        return found

    def there(name: str) -> int:
        """The number that a run wrote into this file, once it is there."""
        return int((folder / name).read_text(encoding="utf-8")) if comes(lambda: "".join(lines_of(folder / name))) else 0
    server = """import subprocess
child = subprocess.Popen(['sh', '-c', 'trap "" TERM; echo $$ >server; exec sleep 60'], start_new_session=True)
child.wait()"""
    left = "import subprocess, sys\nsubprocess.run([sys.executable, '-c', sys.argv[2], sys.argv[1]])\nopen(sys.argv[1] + '-ready', 'w').write('1\\n')\n" \
           "import time; time.sleep(60)"
    leaves = "import subprocess, sys\nprint(subprocess.Popen(['sleep', '60'], start_new_session=True).pid, file=open(sys.argv[1], 'w'))"
    full = f"{SLOT}: the command {NO_MEMORY} (exit code 137): the jobs in x.slice share 12 GB"
    end, other = End(), End()
    threads = [start("server", end, [sys.executable, "-c", server]), start("left", end, [sys.executable, "-c", left, "left", leaves]),
               start("full", end, ["sh", "-c", 'echo x >>times; trap \'echo "$0"; exit 137\' TERM; echo 1 >full; sleep 60 & wait', full])]
    pids = [there("server"), there("left"), there("left-ready"), there("full")][:2]
    threads += [start("goes on", other, ["sleep", "1"])]
    comes(lambda: len(runner.running) == 4)
    threads += [start("alone", end, ["true"], again=True)]
    comes(lambda: runner.turns.line)
    at = time.monotonic()
    runner.end([end])
    took, now = time.monotonic() - at, processes()
    for thread in threads:
        thread.join(10)
    if done != {"server": Ended, "left": Ended, "full": Ended, "alone": Ended, "goes on": 0} or runner.failed or runner.running or took > 4 \
            or (folder / "times").read_text(encoding="utf-8").count("x") != 1:
        wrong.append(f"the end of a run: {done}, {runner.failed}, after {took:.1f} s")
    if pids[0] in now or pids[0] in alive.get("server", ()) or pids[1] not in now:
        wrong.append(f"the end of a run: its server goes on, or one that has left it does not: {pids}, {[pid in now for pid in pids]}")
    with contextlib.suppress(OSError):
        os.kill(pids[1], signal.SIGKILL)
    last = [lines_of(log)[-1] for log in folder.glob("*.log")]
    if sorted(last) != sorted([f"logic_gate: {ENOUGH}"] * 3 + ["$ sleep 1"]):
        wrong.append(f"the end of a run: the logs end with {last}")

    heard, end = [], End()
    runner.run("none", ["/none"], 5, after=heard.append)
    twice = 'echo x >>"$0"; if [ $(wc -l <"$0") = 1 ]; then echo "$1"; exit 137; fi; '
    with contextlib.redirect_stderr(io.StringIO()):
        runner.run("twice", ["sh", "-c", twice + "echo fine", "twice", full], 5, after=heard.append)
        thread = start("again", end, ["sh", "-c", twice + "echo 1 >again; sleep 20", "tried", full])
        there("again")
        runner.end([end])
        thread.join(10)
    if [one.code for one in heard] != [127, 0] or done["again"] != Ended or len(runner.failed) != 1:
        wrong.append(f"a run whose program is not there, or that runs once more after a full memory: {heard}, {done}, {runner.failed}")

    end, runner.count = End(), 100
    threads = [start(f"both {n}", end, ["sleep", "60"]) for n in range(6)]  # two of them wait for a turn
    comes(lambda: len(runner.running) == 4 and len(runner.turns.line) == 2)
    threads.append(threading.Thread(target=runner.end, args=([end],), daemon=True))
    threads[-1].start()
    runner.stop()
    for thread in threads:
        thread.join(10)
    if any(thread.is_alive() for thread in threads) or len(list(folder.glob("1*.log"))) > 6 or runner.running:
        wrong.append(f"the whole gate is stopped while a fault's tests end: {done}, {runner.running}")
    return wrong


def remembers(folder: Path) -> list[str]:
    """What is wrong with the memory itself: it stays small, two gates at once lose nothing, and the oldest goes first."""
    global KEPT
    before, tools, wrong, KEPT = KEPT, os.environ.get("LOGIC_TOOLS"), [], 3
    os.environ["LOGIC_TOOLS"] = str(folder)
    faults = [{"file": "a", "find": str(n), "replace": "x"} for n in range(5)]
    rule = {"id": "R", "tests": ["t"]}
    try:
        one, two = Noticed(), Noticed()
        for memory, numbers in ((one, (0, 1)), (two, (2,)), (Noticed(), (0,)), (Noticed(), (3,))):
            for n in numbers:
                memory.put(faults[n], "R", "t")
            memory.save()
        found = [Noticed().get(fault, rule) for fault in faults]
        if found != ["t", None, "t", "t", None] or Noticed().get({**faults[0], "file": "b"}, rule) or Noticed().get(faults[0], {**rule, "id": "Q"}) \
                or Noticed().get(faults[0], {**rule, "tests": ["other"]}):
            wrong.append(f"the memory of planted faults keeps {found}")
    finally:
        KEPT = before
        os.environ.pop("LOGIC_TOOLS")
        if tools is not None:
            os.environ["LOGIC_TOOLS"] = tools
    return wrong


def runs_small() -> list[str]:
    """What is wrong with the command of a single test, and with when its answer counts."""
    wrong, a, b = [], ["t/a.py"], ["t/b.py", "t/run.py"]
    uv = ["uv", "run", "-n", "--with", "pytest", "python", "-m", "pytest"]
    for what, command, cases, small_one in (
            ("files", ["jest", "t/b.py", "./t/a.py", "t/c.py"], 0, ["jest", "./t/a.py", "t/c.py"]),
            ("a word after an option", ["x", "--setup", "t/b.py", "t/a.py", "t/b.py"], 0, ["x", "--setup", "t/b.py", "t/a.py"]),
            ("no file that holds it", ["x", "t/run.py", "t/b.py"], 0, ["x", "t/run.py", "t/b.py"]),
            ("a folder", {"run": ["x", "b.py", "a.py"], "dir": "t"}, 0, {"run": ["x", "a.py"], "dir": "t"}),
            ("no pytest", ["make", "-n", "4"], 1, ["make", "-n", "4"]),
            ("few cases", [*uv, "-q", "-n", "4", "t"], FEW, [*uv, "-x", "-q", "-n", "0", "t"]),
            ("many cases", [*uv, "-n", "4", "t"], FEW + 1, [*uv, "-x", "-n", "4", "t"]),
            ("other ways to say it", ["pytest", "-nauto", "--numprocesses=4", "--numprocesses", "4"], 1,
             ["pytest", "-x", "-n0", "-n0", "--numprocesses", "0"]), ("one process", ["pytest", "t"], 1, ["pytest", "-x", "t"])):
        if (got := small(command, a, b, cases)) != small_one:
            wrong.append(f"the command of a single test, {what}: {got}, not {small_one}")
    if small(["pytest", "t"], a, b, 1, True) != ["pytest", "-x", "-n0", "t"]:
        wrong.append("a single test takes the processes that the settings of the project name")
    good, bad = "PASSED t.py::test_a[1]\n", "FAILED t.py::test_a[2]\n"
    for what, code, text, cases, runs in (
            ("it failed", 1, good + bad, 2, 1), ("it passed", 0, good, 2, 1), ("another one failed, and the rest did not run", 1, good, 2, 2),
            ("no answer", 0, "", 2, 2), ("late in one process", None, "", 2, 2), ("late, and it is one case", None, "", 1, 1)):
        ran, meant = [], []

        def run(_name: str, command: list[str], _limit: int, short: bool, end: End | None, after) -> Done:
            ran.append(command)
            asked.append((short, end))
            done = Done(code, text) if len(ran) == 1 else Done(1, bad)
            after(done)
            return done
        gate = argparse.Namespace(m=argparse.Namespace(tests=[{"command": ["pytest", "-n", "4"], "only": ["-k", "{test}"], "files": [],
                                                               "results": "pytest"}]),
                                  suites={0: Done(0, good * cases)}, runner=argparse.Namespace(run=run, meant=meant.append))
        heard, asked, end = [], [], End() if runs == 2 else None  # with one it does not wait for a processor
        done = Gate.tests(gate, "x", 0, ("test_a",), end, heard.append)
        if len(ran) != runs or heard != [done] or asked != [(bool(end), end)] * runs or done.out != (text if runs == 1 else bad) or len(meant) != runs - 1 \
                or ran[-1] != (["pytest", "-n", "4", "-k", "test_a"] if runs == 2 else ["pytest", "-x", "-n", "0", "-k", "test_a"]):
            wrong.append(f"a single test, {what}: it ran {ran}")
    return wrong


def passes_once(folder: Path) -> list[str]:
    """What is wrong with a full run that has passed for the same files: it runs nothing, and says what is true today. Anything else runs."""
    case, wrong, log = Case("once", 0), [], folder / "log"

    def only_tests(manifest: dict) -> None:
        manifest["rules"] = [{k: v for k, v in manifest["rules"][0].items() if k != "lean"}]
        manifest["tests"][0]["timeout"] = 3
        for name in ("lean", "cases", "tla", "faults", "assumptions"):
            manifest.pop(name)
    case.change, case.files = only_tests, {"t.py": f"import sys, time, code_\nopen({str(log)!r}, 'a').write('x')\nif code_.SLOW:\n    time.sleep(9)\n"
                                           "fine = code_.pay(9, 5) <= 5\nprint(('PASSED' if fine else 'FAILED') + ' t.py::test_pay_r1')\nsys.exit(not fine)\n"}
    env = case.lay(folder)
    home, kept = folder / "project", folder / "cache/passed"

    def change(**more) -> None:
        write(home, {"logic.json": json.dumps({**json.loads((home / "logic.json").read_text(encoding="utf-8")), **more})})

    def git_(*words: str) -> None:
        subprocess.run(["git", "-C", str(home), "-c", "user.name=t", "-c", "user.email=t@example.com", *words], env=env, check=True, capture_output=True)
    rules = json.loads((home / "logic.json").read_text(encoding="utf-8"))["rules"]
    change(rules=[{**rules[0], "rule": "another wording"}])
    case.commit(home, env)
    change(rules=rules)
    git_("commit", "-qam", "the rule")

    def tried(what: str, runs: bool, *words: str, code: int = 0, where: Path = home, said: str = "", base: str = "HEAD", **more: str) -> str:
        log.write_text("", encoding="utf-8")
        done = gate_in(where, {**env, **more}, "run", "--base", base, *(words or ("--full",)))
        head = (git(where, "rev-parse", "HEAD") or "").strip()
        ran, again = log.read_text(encoding="utf-8") == "x", re.search(
            r" at " + head + r"( plus uncommitted changes)?: exit \d, \d+ s.*; it ran at \d{4}-\d\d-\d\d \d\d:\d\d UTC on the same files, and nothing ran again\n$", done.stdout)
        told = re.search(r"^a run that this computer made at \d{4}-\d\d-\d\d \d\d:\d\d UTC passed on exactly these files: that counts as your own check, and nothing runs", done.stderr, re.M)
        if ran != runs or bool(again) == runs or done.returncode != code or f": exit {code}, " not in done.stdout or said not in done.stdout \
                or runs == bool(told) or "--again" in done.stderr:
            wrong.append(f"a full run, {what}: exit {done.returncode}, it ran {ran}, not {runs}\n{done.stdout}{done.stderr[-1500:]}")
        return done.stdout.partition("- **Run:**")[0]

    first = tried("the first time", True)
    if tried("the second time", False) != first:
        wrong.append("the section of a full run that passed is another one the next time")
    tried("once more, when somebody asks for it", True, "--full", "--again")
    git_("commit", "-qm", "the same files", "--allow-empty")
    tried("at another commit with the same files", False)
    tried("against another base", False, base="HEAD~2", said="**Rules changed:** `PAY-R1` wording: compare")
    tried("against no base", True, code=2, base="nowhere")
    git_("reset", "-q", "--soft", "HEAD~2")
    tried("with the same files, not committed", False, said=" plus uncommitted changes: exit 0")
    git_("commit", "-qm", "the same files")
    tried("in another worktree", False, where=shutil.copytree(home, folder / "other"))
    tried("that is a quick one", True, "--kind", "property")
    tried("that is a quick one, again", True, "--kind", "property")
    for words in (("--full", "--rule", "PAY-R1"), ("--full", "--kind", "property"), ("--full", "--seed", "7")):
        tried(f"with {words[1]}", True, *words)
    write(home, {"new.txt": "x"})
    tried("with a new file", True)
    git_("add", "new.txt")
    tried("with the new file, added", False)
    git_("commit", "-qm", "new")
    for text, code, what in ((FAKE_CODE.replace("min(asked, limit)", "asked"), 1, "that is broken"), (FAKE_CODE.replace("SLOW = False", "SLOW = True"), 2, "that is late")):
        write(home, {"code_.py": text})
        tried(what, True, code=code)
        tried(f"{what}, again", True, code=code)
    write(home, {"code_.py": FAKE_CODE})
    tried("with the files of before", False)
    for text in (None, "{", "[]", json.dumps({"at": time.time(), "code": 0, "text": 3}), json.dumps({"at": time.time(), "code": 0, "text": "x"})):
        for path in kept.iterdir():
            path.unlink() if text is None else path.write_text(text, encoding="utf-8")
        tried(f"with {text} in the memory", True)
    for hours, runs in ((23.9, False), (24.1, True), (-0.1, True)):
        for path in kept.iterdir():
            path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "at": time.time() - hours * 3600}), encoding="utf-8")
        tried(f"{hours} hours later", runs)
    shutil.rmtree(kept)
    tried("on another computer", True, "--full", "--there", said=ELSEWHERE)
    tried("on another computer, again", False, "--full", "--there", said=ELSEWHERE)
    tried("here, after another computer", False, said=ELSEWHERE)
    change(assumptions=[{"text": "they pay", "guard": {"none": "nobody can"}}])
    tried("with an assumption that has no guard", True, code=2, said="(guard: none, nobody can)")
    tried("with an assumption that has no guard, again", False, code=2, said="(guard: none, nobody can)")
    kept.with_name("else").mkdir()
    shutil.rmtree(kept)
    kept.write_text("in the way")
    tried("without a place for it", True, code=2)
    return wrong


def same_run(folder: Path) -> list[str]:
    """What is wrong with what counts as the same full run: what an answer depends on, and nothing else."""
    case, before, wrong = Case("same", 0, change=edit("compile", to=[["compiler"]])), dict(os.environ), []
    env, home, gate = case.lay(folder), folder / "project", globals()["__file__"]
    names, words = [name for name in walk(home)], {"rule": None, "kind": None, "seed": None, "base": None, "there": False, "again": False}

    def key(place: str = "", files: list[str] = names, **more) -> Path:
        manifest = Manifest(home / "logic.json")
        return Passed(manifest, home, home, Facts(files, "", False, "none", [], place), argparse.Namespace(**{**words, **more})).path

    def changed(what: str, same: bool, now: Path) -> None:
        if (now == first) != same:
            wrong.append(f"{what}: it {'counts as another' if same else 'does not count as another'} full run")
    try:
        os.environ.update(env)
        (home / "code_.py").chmod(0o644)
        first = key()
        changed("the order of the files", True, key(files=names[::-1]))
        for what, how in (("--base", {"base": "x"}), ("--there", {"there": True})):
            changed(what, True, key(**how))
        for what, how in (("--rule", {"rule": ["PAY-R1"]}), ("--kind", {"kind": ["tla"]}), ("--seed", {"seed": 7}), ("a file less", {"files": names[1:]}),
                          ("the place beside a neighbour", {"place": "thing"})):
            changed(what, False, key(**how))
        (home / "code_.py").chmod(0o755)
        changed("a file that became a program", False, key())
        (home / "code_.py").chmod(0o664)
        changed("a file that the group may write", True, key())
        for name, value, same in (
                ("PYTEST_ADDOPTS", "-x", False), ("GOFLAGS", "-tags=other", False), ("GOOGLE_KEY", "x", True), ("ANY_SESSION", "x", True),
                ("CARGO_BUILD_JOBS", "4", True), ("GOFLAGS", "-p=4 -count=1", True), ("GOFLAGS", "-count=12", False), ("GOFLAGS", "-tags=p -p=4", False),
                ("UV_CONCURRENT_BUILDS", "4", True), *((name, "/other", True) for name in TARGETS), ("GOCACHE", "/other", True), ("UV_CACHE_DIR", "/other", True),
                ("CARGO_TERM_VERBOSE", "true", True), ("PYTEST_THEME", "x", True), ("UV_NO_PROGRESS", "1", True), ("UV_RUN_RECURSION_DEPTH", "1", True),
                ("PYTEST_ADDOPTS", "-o tmp_path_retention_policy=failed", True), ("PYTEST_ADDOPTS", "-o tmp_path_retention_policy=failed -x", False),
                ("PYTHONDONTWRITEBYTECODE", "1", True), ("PYTHONPYCACHEPREFIX", "/other", True), ("PYTHONHASHSEED", "1", False), ("RUST_TEST_THREADS", "1", False),
                ("GOMAXPROCS", "1", False), ("CARGO_BUILD_TARGET", "x", False), ("RUSTFLAGS", "", False), ("UV_PROJECT_ENVIRONMENT", "/other", False), ("LC_ALL", "C", False)):
            old = os.environ.pop(name, None)  # the build queue sets GOFLAGS
            os.environ[name] = value
            changed(f"the variable {name}={value}", same, key())
            os.environ.pop(name) if old is None else os.environ.update({name: old})
        for path in ("cache/tla2tools.jar", "cache/lean.ok", f"cache/everystate-{EVERYSTATE}", "bin/java", "bin/compiler"):
            old = (folder / path).read_bytes() if (folder / path).exists() else None
            (folder / path).write_text("#!/bin/sh\necho other >&2\n", encoding="utf-8") if path.startswith("bin") else \
                (folder / path).write_text("other", encoding="utf-8") if path.endswith("jar") else (folder / path).unlink()
            if path.startswith("bin"):
                (folder / path).chmod(0o755)
            changed(f"another {path}", False, key())
            (folder / path).unlink(missing_ok=True) if old is None else (folder / path).write_bytes(old)
        write(folder, {"gate.py": "another gate"})
        globals()["__file__"] = str(folder / "gate.py")
        changed("another gate", False, key())
        globals()["__file__"], system = gate, platform.platform
        platform.platform = lambda: "another system"
        changed("another platform", False, key())
        platform.platform = system
    finally:
        globals()["__file__"] = gate
        os.environ.clear()
        os.environ.update(before)
    return wrong


def helps() -> list[str]:
    """What is wrong with `--help`: every option says what it is for, and `--again` that it is not for accepting work."""
    commands = next(action for action in parser_of()._actions if action.dest == "cmd").choices
    bare = [f"{name} {action.option_strings[-1]}" for name, command in commands.items() for action in command._actions if not action.help]
    text = " ".join(commands["run"].format_help().split())
    return [f"--help says nothing of {', '.join(bare)}"] * bool(bare) + (
        [] if "only when you doubt the run that passed for these files" in text and "counts as their own check" in text else ["run --help does not say when --again is wrong"])


def sizes_there(folder: Path) -> list[str]:
    """What is wrong with how many checks run at once: what the job may take counts, and not the computer."""
    write(folder, {"memory.max": "max\n", "user/memory.max": f"{5 << 30}\n", "user/job/memory.max": "max\n"})
    found = [memory_limit(place, folder) for place in ("/user/job", "/user/job/gone", "/")]
    turns = [turns_there(*x) for x in (("3", 5 << 30), ("3", 0), ("16", 64 << 30), ("8", 1 << 30), ("", 0))]
    return [] if (found, turns) == ([5 << 30, 5 << 30, 0], [2, 3, 6, 1, 2]) else [f"checks at once there: {found}, {turns}"]


def waits_aloud(folder: Path) -> list[str]:
    """What is wrong with the wait for a build slot: it must be said once when it is long, and not at all when it is short. The way to
    another computer goes with it only when `run` was started without --there."""
    global SLOT_QUIET
    before, wrong, slot = SLOT_QUIET, [], folder / "slot"
    write(folder, {"slot": '#!/bin/sh\nsleep 0.6\nexec "$@"\n', "tmp/x": ""})
    slot.chmod(0o755)
    here, back, save = argparse.Namespace(there=False), argparse.Namespace(there=True), argparse.Namespace()
    for SLOT_QUIET, args, times, ways in ((0.2, here, 1, 1), (0.2, back, 1, 0), (0.2, save, 1, 0), (60, here, 0, 0)):
        runner = Runner(argparse.Namespace(base=folder, logs=folder, home=folder), way=way_out(args))
        runner.slot = str(slot)
        with contextlib.redirect_stderr(io.StringIO()) as said:
            runner.run("x", ["true"], 5, heavy=True)
        if (said.getvalue().count("waiting for a build slot"), said.getvalue().count("--there --status")) != (times, ways):
            wrong.append(f"a wait of 0.6 s for a slot, quiet for {SLOT_QUIET} s, {args}: said {said.getvalue()!r}")
    SLOT_QUIET = before
    return wrong


class Memory:
    """Stands in for the memory that all jobs share."""

    def __init__(self, gigabytes: float) -> None:
        self.gigabytes = gigabytes

    def free(self) -> int:
        return int(self.gigabytes * 2**30)

    def says(self, needed: int) -> str:
        return f"{self.gigabytes} GB free, {needed >> 30} GB needed"


class Checks:
    """Checks that take their turn, one after the other, and run until they are told to end."""

    def __init__(self, turns: Turns, count: int, room: int = 0) -> None:
        self.running, self.order, self.ends = set(), [], []
        self.turns, self.room, self.threads = turns, room or ROOM, []
        for _ in range(count):
            self.add()

    def add(self, **how) -> None:
        number = len(self.ends)
        self.ends.append(threading.Event())

        def check() -> None:
            with self.turns.one(self.room, **how):
                self.order.append(number)
                self.running.add(number)
                self.ends[number].wait(20)
                self.running.discard(number)
        before = len(self.turns.line) + len(self.order)
        self.threads.append(threading.Thread(target=check, daemon=True))
        self.threads[-1].start()
        while len(self.turns.line) + len(self.order) == before:
            time.sleep(0.001)

    def run(self, *numbers: int) -> bool:
        """Whether these run now or in a moment, and no other."""
        until = time.monotonic() + 5
        while self.running != set(numbers) and time.monotonic() < until:
            time.sleep(0.01)
        time.sleep(0.1)
        return self.running == set(numbers)

    def end(self) -> None:
        for event in self.ends:
            event.set()
        for thread in self.threads:
            thread.join(20)


def shares_memory(folder: Path) -> list[str]:
    """What is wrong with how many checks run at once where all jobs share a memory."""
    global FRESH, LOOK, SLOT_QUIET
    before, wrong, LOOK = (FRESH, LOOK, SLOT_QUIET), [], 0.02

    def expect(what: str, fine: bool) -> None:
        if not fine:
            wrong.append(f"checks that share the memory of all jobs: {what}")

    for what, memory, fresh, room, count in (
            ("a full one", Memory(0), 60, ROOM, 1), ("room for less than one more and the one that began", Memory(3.9), 60, ROOM, 1),
            ("room for one more and the one that began", Memory(4), 60, ROOM, 2), ("an empty one", Memory(64), 60, ROOM, 6),
            ("room for one more, and the others have taken theirs", Memory(2), 0, ROOM, 6),
            ("no room for one more, and the others have taken theirs", Memory(1.9), 0, ROOM, 1),
            ("small ones", Memory(6), 60, ROOM_CHECKER, 6), ("none", None, 60, ROOM, 6)):
        FRESH = fresh
        checks = Checks(Turns(6, memory), 8, room)
        expect(f"{what}: {checks.running} run, not {count}", checks.run(*range(count)))
        checks.end()
        expect(f"{what}: not each one ran, or not in turn", sorted(checks.order) == [*range(8)])
    FRESH, SLOT_QUIET, memory = 60, 0.2, Memory(0)
    with contextlib.redirect_stderr(io.StringIO()) as said:
        checks = Checks(Turns(6, memory, ". Elsewhere"), 6)
        expect("the first does not run", checks.run(0))
        time.sleep(0.3)
        checks.ends[0].set()
        expect("one ends, and the next does not start alone", checks.run(1))
        checks.ends[1].set()
        expect("one more ends, and the next does not start alone", checks.run(2))
        time.sleep(0.3)
        memory.gigabytes = 64
        expect("the job of somebody else ends, and the others go on waiting", checks.run(2, 3, 4, 5))
        checks.end()
    expect(f"a long wait is not said once: {said.getvalue()!r}", said.getvalue().count(
        f"waits for memory: 0 GB free, 4 GB needed. `{SLOT} --status` shows who uses it. Elsewhere\n") == 1 == said.getvalue().count("\n"))
    write(folder, {"tmp/x": ""})
    runner = Runner(argparse.Namespace(base=folder, logs=folder, home=folder))
    runner.limited, runner.turns.shared, runner.turns.waited, SLOT_QUIET = [], Memory(0), lambda: None, 60
    checks = Checks(runner.turns, 1)
    timer = threading.Timer(3, checks.end)
    timer.start()
    with contextlib.redirect_stderr(io.StringIO()) as said:
        done = runner.run("x", ["true"], 2)
    expect(f"the wait counts for the time limit, or a short one is said: {done} {said.getvalue()!r}", done.code == 0 and not said.getvalue())
    timer.join()
    group, jobs = folder / "group", argparse.Namespace(limit=5, folder=folder / "no-job-yet")
    found = Shared({"find_slice": lambda: argparse.Namespace(limit=5, folder=group), "in_use": lambda path: 3 if path == group else 0}, jobs)
    group.mkdir()
    expect("before the first job", found.free() == 2)
    FRESH, LOOK, SLOT_QUIET = before
    return wrong


def spares_the_processor(folder: Path) -> list[str]:
    """What is wrong with how many checks run at once while the work on the computer waits for a processor."""
    global APART, LOOK, SLOT_QUIET, PRESSURE
    before, wrong, LOOK = (APART, LOOK, SLOT_QUIET, PRESSURE), [], 0.02

    def expect(what: str, fine: bool) -> None:
        if not fine:
            wrong.append(f"checks while work waits for a processor: {what}")

    for what, share, apart, running in (("busy", 25.0, 0, [0]), ("room", 24.9, 0, range(6)), ("room, and one more has just begun", 0.0, 60, [0, 1]),
                                        ("nobody knows", None, 60, range(6))):
        APART = apart
        checks = Checks(Turns(6, waited=lambda share=share: share), 8)
        expect(f"{what}: {checks.running} run, not {[*running]}", checks.run(*running))
        checks.end()
        expect(f"{what}: not each one ran, or not in turn", sorted(checks.order) == [*range(8)])
    checks = Checks(Turns(6, waited=lambda: 0.0), 4)
    expect(f"two of four begin: {checks.running}", checks.run(0, 1))
    checks.ends[1].set()
    expect(f"the one that began beside another has ended: {checks.running}", checks.run(0, 2))
    checks.end()

    APART, SLOT_QUIET, share = 0, 0.2, [25.0]
    with contextlib.redirect_stderr(io.StringIO()) as said:
        checks = Checks(Turns(4, way=". Elsewhere", waited=lambda: share[0]), 3)
        for _ in range(4):
            checks.add(short=True)
        expect(f"the short ones do not pass, or more than four run: {checks.running}", checks.run(0, 3, 4, 5))
        checks.ends[3].set()
        expect(f"the next short one does not pass: {checks.running}", checks.run(0, 4, 5, 6))
        checks.ends[0].set()
        expect(f"no long one runs, and the next waits: {checks.running}", checks.run(1, 4, 5, 6))
        checks.ends[4].set()
        time.sleep(0.4)
        share[0] = 0.0
        expect(f"there is room again: {checks.running}", checks.run(1, 2, 5, 6))
        checks.end()
    expect(f"a long wait is not said once: {said.getvalue()!r}", said.getvalue().count(
        "the next check waits for a processor: work waited for one 25% of the last minute, and less than 25% is room. "
        f"`{SLOT} --status` shows who uses it. Elsewhere\n") == 1 == said.getvalue().count("\n"))
    APART = 60
    with contextlib.redirect_stderr(io.StringIO()) as said:
        checks = Checks(Turns(6, waited=lambda: 0.0), 3)
        time.sleep(0.4)
        checks.end()
    expect(f"it says that work waits while there is room: {said.getvalue()!r}", not said.getvalue())

    write(folder, {"tmp/x": "", "full": "some avg10=0.00 avg60=31.50 avg300=9.00 total=1\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=0\n",
                   "groups/a/cpu.weight": "100", "groups/a/b/cpu.weight": "100", "groups/a/b/cpu.pressure": "some avg10=9.00 avg60=7.00 avg300=9.00 total=1\n",
                   "groups/a/b/x.scope/cpu.weight": "20", "groups/low/cpu.weight": "20", "groups/low/b/cpu.weight": "100",
                   "groups/low/b/cpu.pressure": "some avg10=9.00 avg60=7.00 avg300=9.00 total=1\n"})
    PRESSURE, groups = folder / "full", folder / "groups"
    runner = Runner(argparse.Namespace(base=folder, logs=folder, home=folder))
    expect("a run here does not ask the kernel", runner.turns.waited() == 31.5)
    runner.limited, SLOT_QUIET = [], 60
    checks = Checks(runner.turns, 1)
    timer = threading.Timer(3, checks.end)
    timer.start()
    done = runner.run("x", ["true"], 2)
    timer.join()
    expect(f"the wait counts for the time limit: {done}", done.code == 0)
    checks = Checks(runner.turns, 1)
    timer = threading.Timer(3, checks.end)
    timer.start()
    runner.run("x", ["true"], 2, short=True)
    expect("a short run waits for the others", checks.running == {0})
    checks.end()
    timer.cancel()
    found = [waited(builds_in(place, groups)) for place in ("/a/b/x.scope", "/a/b/x.service", "/low/b/x.scope", "/x.scope", "/gone/x.scope")]
    expect(f"the cgroup of the builds there: {found}", found == [7.0, 31.5, 31.5, 31.5, 31.5])
    PRESSURE = folder / "none"
    expect("a kernel that does not say it", waited(None) is None)

    calls = []
    run = argparse.Namespace(one_tlc=threading.Lock(), run=lambda *_, **how: calls.append(how.get("short")) or Done(0, "", 1))
    gate = argparse.Namespace(copy=argparse.Namespace(home=folder, checks=folder / "checks", base=folder), turn=itertools.count(), used=set(), runner=run)
    for final in False, True:
        Gate.checker(gate, "x", {"dir": "."}, "M", "M.cfg", 1, final=final)
    expect("the runs of the TLA+ checkers wait for it", calls == [True, True])
    APART, LOOK, SLOT_QUIET, PRESSURE = before
    if slot_script().is_file():
        rule = runpy.run_path(str(slot_script()))
        expect("build-slot has another rule for one more build", (rule["ROOM_CPU"], rule["MORE_APART"]) == (ROOM_CPU, APART))
    return wrong


def runs_again_alone(folder: Path) -> list[str]:
    """What is wrong with a check that is ended for memory, or fails while another job is: it runs once more, with no other beside it.
    One that failed by itself, or by a limit of its own, does not."""
    wrong, checks = [], Checks(Turns(2, Memory(64)), 3)
    checks.add(alone=True)
    for running in (0, 1), (1,), (3,), (2,):
        if not checks.run(*running):
            wrong.append(f"beside a check that has to run alone: {checks.running}, not {running}")
        checks.ends[running[0]].set()
    checks.end()
    write(folder, {"tmp/x": ""})
    shared, own = "the jobs in x.slice share 12 GB", "it reached its own limit of 1 GB, not the one of x.slice"
    ended = f"{SLOT}: the command {NO_MEMORY} (exit code 137): "
    other = f"{SLOT}: a process in x.slice {NO_MEMORY} while the command ran, which may be why it failed: {shared}"
    for what, memory, first, second, code, times in (
            ("ended once", Memory(64), (137, ended + shared), (0, "fine"), 0, 2),
            ("ended once, then it fails", Memory(64), (137, ended + shared), (1, "bad"), 1, 2),
            ("ended twice", Memory(64), (137, ended + shared), (137, ended + shared), None, 2),
            ("ended by its own limit", Memory(64), (137, ended + own), (0, "fine"), None, 1),
            ("failed", Memory(64), (1, "bad"), (0, "fine"), 1, 1), ("killed", Memory(64), (137, "bad"), (0, "fine"), 137, 1),
            ("failed while another one was ended", Memory(64), (101, other), (0, "fine"), 0, 2),
            ("failed while another one was ended, then by itself", Memory(64), (101, other), (1, "bad"), 1, 2),
            ("failed twice while another one was ended", Memory(64), (101, other), (1, other), None, 2),
            ("failed while another one was ended, then ended", Memory(64), (101, other), (137, ended + shared), None, 2),
            ("ended, then failed while another one was ended", Memory(64), (137, ended + shared), (1, other), None, 2),
            ("fine while another one was ended", Memory(64), (0, other), (1, "bad"), 0, 1),
            ("ended without a slice", None, (137, ended + shared), (0, "fine"), None, 1),
            ("failed without a slice while another one was ended", None, (1, other), (0, "fine"), None, 1)):
        runner, log = Runner(argparse.Namespace(base=folder, logs=folder, home=folder)), folder / "times"
        runner.limited, runner.turns = [], Turns(6, memory)
        log.write_text("", encoding="utf-8")
        script = 'echo x >>"$0"; if [ $(wc -l <"$0") = 1 ]; then echo "$2"; exit $1; fi; echo "$4"; exit $3'
        with contextlib.redirect_stderr(io.StringIO()) as said:
            done = runner.run("x", ["sh", "-c", script, str(log), *map(str, (*first, *second))], 5)
        ran, last = len(lines_of(log)), first if times == 1 else second
        if (done.code, done.out.strip(), ran, len(runner.failed), said.getvalue().count("once more, alone")) != \
                (code, last[1], times, int(code != 0), times - 1):
            wrong.append(f"a check that is {what}: it ran {ran} times, {done}, {runner.failed}, {said.getvalue()!r}")
    return wrong


def stops(folder: Path) -> list[str]:
    """What is wrong with a stop: the checks that run end, and none starts after it, whatever it waits for."""
    write(folder, {"tmp/x": ""})
    wrong, began, start, done = [], folder / "began", subprocess.Popen, threading.Event()

    def check(runner: Runner, how: dict) -> None:
        with contextlib.suppress(Stopped):
            runner.run("x", ["sh", "-c", 'echo x >>"$0"; exec sleep 20', str(began)], 30, **how)

    def tried(what: str, turns: Turns, count: int, waiting: list[dict], reached: threading.Event | None = None) -> None:
        """`count` checks run and the others wait. With `reached` there is one, and the stop comes at that point of its start."""
        began.write_text("", encoding="utf-8")
        done.clear()
        runner = Runner(argparse.Namespace(base=folder, logs=folder, home=folder))
        runner.limited, runner.turns = [], turns
        threads = [threading.Thread(target=check, args=(runner, how), daemon=True) for how in [{}] * count + waiting]
        for number, thread in enumerate(threads, 1):
            thread.start()
            until = time.monotonic() + 5
            while not reached and len(lines_of(began)) + len(turns.line) < number and time.monotonic() < until:
                time.sleep(0.01)
        reached.wait(5) if reached else time.sleep(0.2)
        ran, at = len(lines_of(began)), time.monotonic()
        runner.stop()
        done.set()
        for thread in threads:
            thread.join(8)
        after, left = len(lines_of(began)) - ran, sum(thread.is_alive() for thread in threads)
        if left or time.monotonic() - at > 7 or not reached and (ran, after) != (count, 0):
            wrong.append(f"a stop while {what}: {ran} ran, {after} started after it, {left} still go on")

    tried("checks wait for a turn", Turns(2), 2, [{}] * 3)
    tried("checks wait for memory", Turns(6, Memory(0)), 1, [{}] * 3)
    tried("checks wait for a processor", Turns(6, waited=lambda: 90.0), 1, [{}] * 3)
    tried("one waits to run alone", Turns(6, Memory(64)), 2, [{"again": True}, {}])
    has_turn, is_there, turns = threading.Event(), threading.Event(), Turns(6)
    turn = turns.one

    @contextlib.contextmanager
    def slow_turn(*what, **how):
        with turn(*what, **how):
            has_turn.set()
            done.wait(5)
            yield

    def slow_start(*command, **how) -> subprocess.Popen:
        child = start(*command, **how)
        if str(began) in command[0]:  # not what the gate starts to look at the slice
            is_there.set()
            done.wait(1)  # it runs, and the gate does not know it yet: the stop has to wait for that
        return child
    turns.one = slow_turn
    tried("a check has its turn and did not start", turns, 1, [], has_turn)
    try:
        subprocess.Popen = slow_start
        tried("a check is being started", Turns(6), 1, [], is_there)
    finally:
        subprocess.Popen = start
    return wrong


def counts_fairly(folder: Path) -> list[str]:
    """What is wrong with the time limit of a check beside busy programs, all of them bound to one processor: it counts what other work
    takes from it, or what nobody takes."""
    write(folder, {"tmp/x": ""})
    runner, said, wrong, found = Runner(argparse.Namespace(base=folder, logs=folder, home=folder)), io.StringIO(), [], {}
    runner.limited, runner.turns = [], Turns(6)
    burn = "import subprocess, sys, threading, time\ndef burn(most):\n    while time.process_time() < most:\n        pass\n"
    inner = burn + "job = threading.Thread(target=burn, args=(1,))\njob.start()\njob.join()"
    # name: which processor, its limit, what it does, whether it passes, and between which seconds it ends
    tries = {"work in a thread of a program that it started": (0, 5, f"subprocess.run([sys.executable, '-c', {inner!r}], check=True)", True, (5, 20)),
             "sleeps": (0, 2, "time.sleep(60)", False, (2, 5)), "hangs, and wakes up now and then": (0, 2, "while True:\n    time.sleep(0.005)", False, (2, 5)),
             "short programs": (1, 3, f"for _ in range(5):\n    subprocess.run([sys.executable, '-c', {burn + 'burn(0.1)'!r}], check=True)", True, (3, 12)),
             "never ends": (1, 2, "burn(1e9)", False, (4, 11))}
    if sys.platform != "linux":  # nobody says there what other work takes, so all counts
        tries = {name: how for name, how in tries.items() if name in ("sleeps", "hangs, and wakes up now and then")}
    places = secrets.SystemRandom().sample(sorted(os.sched_getaffinity(0)) * 2, 2) if sys.platform == "linux" else [0, 0]
    pin = "import os\nos.sched_setaffinity(0, {%d})\n" if sys.platform == "linux" else "0, %d\n"

    def check(name: str) -> None:
        place, limit, text, *_ = tries[name]
        at = time.monotonic()
        found[name] = runner.run(name, [sys.executable, "-c", pin % places[place] + burn + text], limit).code, time.monotonic() - at
    others = [subprocess.Popen([sys.executable, "-c", pin % place + "while True:\n    pass"], start_new_session=True) for place in places for _ in range(6)]
    try:
        with contextlib.redirect_stderr(said), ThreadPoolExecutor(len(tries)) as pool:
            list(pool.map(check, tries))
    finally:
        for other in others:
            other.kill()
            other.wait()
    for name, (_, limit, _, passes, (least, most)) in tries.items():
        code, took = found[name]
        if code != (0 if passes else None) or not least <= took <= most or passes and name in said.getvalue():
            wrong.append(f"a check beside busy programs, {name}: exit {code} after {took:.1f} s, its limit is {limit} s: {said.getvalue()}")
    if sys.platform == "linux" and len(re.findall(r"^never ends: other work held it back, so its limit of 2 s came after \d+ s$", said.getvalue(), re.M)) != 1:
        wrong.append(f"a check that was held back and ended does not say so: {said.getvalue()!r}")
    return wrong


def sets_up(folder: Path) -> list[str]:
    """What is wrong with how `setup` gets everystate, tried on a stand-in: only the pinned bytes are kept, and `setup --check`
    names it when it is missing."""
    global EVERYSTATE_URL
    folder.mkdir()
    (folder / "everystate").write_text(f"#!/bin/sh\necho {FAST}\n", encoding="utf-8")
    with tarfile.open(folder / "x.tar.gz", "w:gz") as tar:
        tar.add(folder / "everystate", "everystate")
    before, wrong = (EVERYSTATE_URL, dict(EVERYSTATE_FILES), os.environ.get("LOGIC_TOOLS")), []
    EVERYSTATE_URL, os.environ["LOGIC_TOOLS"] = (folder / "x.tar.gz").as_uri(), str(folder / "cache")
    (folder / "cache").mkdir()
    for sha, fine in (("0" * 64, False), (digest(folder / "x.tar.gz"), True)):
        EVERYSTATE_FILES[triple()] = ("any", sha)
        with contextlib.redirect_stderr(io.StringIO()), contextlib.suppress(Stop):
            install_everystate(cache())
        with contextlib.redirect_stdout(io.StringIO()) as said:
            setup(only_check=True)
        named = f"missing: {FAST}" in said.getvalue()
        if everystate_problem() == "" and not fine or named == fine or [x.name for x in cache().iterdir()] != [everystate().name] * fine:
            wrong.append(f"setup of everystate with the {'right' if fine else 'wrong'} checksum: {said.getvalue()}")
    if set(before[1]) != set(ELAN_SHA):
        wrong.append("setup: everystate is not pinned for Linux and macOS, x64 and arm64")
    EVERYSTATE_URL = before[0]
    EVERYSTATE_FILES.clear()
    EVERYSTATE_FILES.update(before[1])
    os.environ.pop("LOGIC_TOOLS")
    if before[2] is not None:
        os.environ["LOGIC_TOOLS"] = before[2]
    return wrong + sets_up_the_rest(folder / "rest")


def sets_up_the_rest(folder: Path) -> list[str]:
    """What is wrong with `setup` when a file at its address is another one than the pin: the rest is installed all the same, what
    was refused is named, exit 2. A jar that is not the pinned one is replaced, and stays when the package with the new one is refused."""
    names = ("JARS", "TLC_PACKAGE", "EVERYSTATE_URL", "EVERYSTATE_FILES", "install_lean", "java_problem", "lean_problem")
    before, tools, wrong = {name: globals()[name] for name in names}, os.environ.get("LOGIC_TOOLS"), []
    place = folder / "cache"
    place.mkdir(parents=True)
    for name, text in (("one.jar", "new"), ("two.jar", "2"), ("everystate", f"#!/bin/sh\necho {FAST}\n")):
        (folder / name).write_text(text, encoding="utf-8")
    with tarfile.open(folder / "x.tar.gz", "w:gz") as tar:
        tar.add(folder / "everystate", "everystate")
    jars = {name: digest(folder / name) for name in ("one.jar", "two.jar")}
    with zipfile.ZipFile(folder / "x.vsix", "w") as package:
        for name in jars:
            package.write(folder / name, f"extension/tools/{name}")
    pinned = ((folder / "x.vsix").as_uri(), digest(folder / "x.vsix"))

    def tried(what: str, code: int, one: str | None, *said: str, check: bool = False) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            got = setup(check)
        have = (place / "one.jar").read_text(encoding="utf-8") if (place / "one.jar").exists() else None
        there = {path.name for path in place.iterdir()} - {"setup.lock"}
        rest = {"lean.ok", everystate().name} | ({"one.jar"} if one else set()) | ({"two.jar"} if one == "new" else set())
        if got != code or have != one or there != rest or any(x not in out.getvalue() for x in said):
            wrong.append(f"setup, {what}: exit {got}, one.jar {have!r}, there {sorted(there)}: {out.getvalue()}")

    try:
        os.environ["LOGIC_TOOLS"] = str(place)
        globals().update(EVERYSTATE_URL=(folder / "x.tar.gz").as_uri(), EVERYSTATE_FILES={triple(): ("any", digest(folder / "x.tar.gz"))},
                         install_lean=lambda root: (root / "lean.ok").touch(), java_problem=lambda: "",
                         lean_problem=lambda: "" if (place / "lean.ok").exists() else "no Lean", JARS=jars, TLC_PACKAGE=(pinned[0], "0" * 64))
        tried("a changed file on a new computer", 2, None, "refused: file:", "the pin is 000", "missing: the final check needs one.jar and two.jar,")
        (place / "one.jar").write_text("old", encoding="utf-8")
        tried("a changed file, and an old one is there", 2, "old", "refused: file:", "old: one.jar in ")
        globals()["TLC_PACKAGE"] = pinned
        tried("only asked", 2, "old", "old: one.jar in ", SETUP, check=True)
        tried("an old file", 0, "new", "ready in ")
    finally:
        globals().update(before)
        os.environ.pop("LOGIC_TOOLS")
        if tools is not None:
            os.environ["LOGIC_TOOLS"] = tools
    return wrong


def self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="logic-gate-") as folder:
        first = the_cases()[0].play(Path(folder, "first"))
        if first:
            print(first)
            return 1
        cases = the_cases()[1:]
        assert len({c.name for c in cases}) == len(cases)
        groups = {"prepare"}  # over there nothing waits for a build slot
        for case in cases:  # the first of each group, and all that git has a part in
            group = case.name.partition(":")[0]
            case.twice = group not in groups or group == "changed"
            groups.add(group)
        with ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 2) // 2))) as pool:
            jobs = [pool.submit(case.play, Path(folder, f"{n:02}")) for n, case in enumerate(cases)]
            others = [pool.submit(goes_there, Path(folder, "there")), pool.submit(comes_back, Path(folder, "back")), pool.submit(beside_it, Path(folder, "beside")),
                      pool.submit(plants_cheaply, Path(folder, "cheap")), pool.submit(passes_once, Path(folder, "once")), pool.submit(runs_what_lies_there, Path(folder, "lies"))]
            failures = [text for text in (job.result() for job in jobs) if text] + [text for job in others for text in job.result()]
        url = Path(folder, "file")
        url.write_text("not the pinned bytes", encoding="utf-8")
        with contextlib.redirect_stderr(open(os.devnull, "w", encoding="utf-8")):
            for sha, fine in (("0" * 64, False), (digest(url), True)):
                target = Path(folder, f"got-{fine}")
                try:
                    download(url.as_uri(), sha, target)
                except Stop:
                    pass
                if target.exists() != fine or list(Path(folder).glob("*.part")):
                    failures.append("download: only the pinned bytes may be kept")
        failures += sets_up(Path(folder, "setup")) + sizes_there(Path(folder, "groups")) + waits_aloud(Path(folder, "waits")) \
            + shares_memory(Path(folder, "memory")) + spares_the_processor(Path(folder, "processor")) + runs_again_alone(Path(folder, "again")) \
            + stops(Path(folder, "stops")) + counts_fairly(Path(folder, "fairly")) + remembers(Path(folder, "remembers")) \
            + same_run(Path(folder, "same")) + helps() + runs_small() \
            + builds_in_the_copy(Path(folder, "copy")) + ends_when_noticed(Path(folder, "ends")) + ends_all_of_it(Path(folder, "all"))
    for style, good, bad, other in (
            ("cargo", "test rules::pay_r1 ... ok", "test rules::pay_r1 ... FAILED", "test rules::pay_r10 ... ok"),
            ("go", "--- PASS: pay_r1 (0.10s)", "--- FAIL: pay_r1 (0.10s)", "--- SKIP: pay_r1 (0.00s)"),
            ("tap", "    ok 1 - pay_r1 never more", "not ok 1 - pay_r1 never more", "ok 1 - pay_r1 never more # SKIP"),
            ("pytest", "PASSED tests/t.py::pay_r1", "FAILED tests/t.py::pay_r1 - x", "SKIPPED [1] tests/t.py:3: pay_r1")):
        if [test_state(x, style, "pay_r1") for x in (good, bad, f"{good}\n{bad}", other)] != [HOLDS, BROKEN, BROKEN, UNFINISHED]:
            failures.append(f"results of {style} are misread")
    many = "SKIPPED [57] tests/conftest.py:27: no browser\nSKIPPED [1] t.py:3: only on macOS\n"
    for style, code, text, reason in (
            ("pytest", 0, f"PASSED t.py::other\n{many}1 passed, 58 skipped", "; ".join(many.splitlines())),
            ("pytest", 1, f"{many}1 failed, 58 skipped", "; ".join([*many.splitlines(), "1 failed, 58 skipped"])),
            ("pytest", 0, "t.py::pay_r1[1] SKIPPED (no browser)   [ 50%]\nt.py::pay_r1[2] SKIPPED (no browser)   [100%]\nt.py::pay_r2 SKIPPED (x) [100%]\n2 skipped",
             "SKIPPED (no browser)"),
            ("cargo", 0, "test a::pay_r1 ... ignored, no database\ntest pay_r2 ... ignored, x\nok", "no database"), ("cargo", 0, "test pay_r1 ... ignored\nok", "ok"),
            ("go", 0, "=== RUN   pay_r1\n    a_test.go:3: no database:\n        set PAY_DB\n--- SKIP: pay_r1 (0.00s)\n=== RUN   pay_r2\n    a_test.go:4: x\n--- SKIP: "
             "pay_r2 (0.00s)\nPASS\nok", "a_test.go:3: no database: set PAY_DB"),
            ("go", 0, "=== RUN   pay_r1\n=== PAUSE pay_r1\n=== CONT  pay_r1\n    a_test.go:3: no database\n--- SKIP: pay_r1 (0.00s)\nok", "a_test.go:3: no database"),
            ("go", 0, "=== RUN   pay_r1\n    --- SKIP: pay_r1/one (0.00s)\nok", "ok"),
            ("tap", 0, "ok 1 - t > pay_r1 # SKIP no database\nok 2 - pay_r2 # SKIP x\n1..2", "no database"), ("tap", 0, "ok 1 - pay_r1 # SKIP\n1..1", "1..1"),
            ({"pass": "x", "fail": "y"}, 0, "SKIPPED [1] t.py: x\nend", "end"), ("go", 1, "", "it printed nothing")):
        if (found := why_not([(Done(code, text), style)], "pay_r1")) != reason:
            failures.append(f"why a test of {style} did not run: {found!r}, wanted {reason!r}")
    for command, slot in ((["cargo", "test", "--no-run"], True), (["env", "-i", "GOFLAGS=-p=2", "/usr/bin/go", "vet"], True),
                          ({"run": ["make", "all"], "dir": "x"}, True), (["uv", "run", "ruff", "check", "go"], False),
                          (["npx", "tsc"], False), (["env", "A=1"], False)):
        if builds(command) != slot:
            failures.append(f"{command}: whether it takes a build slot is misread")
    named = [["python3", "t.py"], ["env", "-i", "A=1", sys.executable], {"run": ["./made"], "dir": "x"}, ["bin/python3"], ["nowhere"], ["env"], ["env", "A=1"], ["/nowhere"]]
    if (found := installed(argparse.Namespace(commands=lambda: named))) != ["python3", sys.executable]:
        failures.append(f"the programs that a manifest starts and that are here: {found}")
    ended = f"some output\n{SLOT}: the command {NO_MEMORY} (exit code 137): the jobs in x.slice share 12 GB"
    if [out_of_time(Done(None, text, 9)).text for text in (ended, "some output")] != [ended.splitlines()[1], "time limit after 9 s"]:
        failures.append("a check that was ended for memory is not reported as that")
    advice = 'Warning: Please run the Java VM with "-XX:+UseParallelGC"\nWarning: a setting is ignored\nno Warning: x\n'
    if warnings_in(advice) != ["a setting is ignored"]:
        failures.append(f"the warnings of a checker are misread: {warnings_in(advice)}")
    answers = ['{"outcome":"many"}'] * 5_000 + ['{"outcome":"rare"}', '{"outcome":"many"}']
    chosen = pick(answers, answers, "outcome", {"many": 1, "rare": 1})
    if len(chosen) != SAVED or 5_000 not in chosen:
        failures.append("saved cases: not SAVED of them, or not every outcome")
    long = [{"do": "pay", "note": "x" * (n % 90)} for n in range(400)]
    for name, text, back in (("run", run_text(long), json.loads(run_text(long))),
                             ("cases", "".join(rows([(x, 1) for x in long])), [x for line in rows([(x, 1) for x in long]) for x, _ in json.loads(line)])):
        widths = [len(line) for line in text.splitlines()]
        if back != long or max(widths) > SAVED_WIDTH or min(widths[:-1]) < SAVED_WIDTH - 120:
            failures.append(f"a long saved {name} reads back as something else, or its lines are longer than SAVED_WIDTH, or half empty")
    if run_text(long[:2]).count("\n") != 1 or json.loads(run_text([])) != []:
        failures.append("a short saved run is not one line")
    if "`rare` 0 times" not in stale_answers([(1, {"outcome": "many"})], answers[:1], 1, {"outcomes": {"many": 9, "rare": 9}}):
        failures.append("saved cases: an outcome that is not saved goes unsaid")
    if [bent(x) for x in ({"a": "x", "b": 1}, {"a": ["x"]}, True, {})] != [{"a": "x", "b": 2}, {"a": ["xx"]}, False, None]:
        failures.append("a damaged answer is not another answer of the same shape")
    cargo = "\n\nCaused by:\n  process didn't exit successfully: `wrapper rustc --crate-name x`"
    for text, reason in (("error[E0425]: no `x`\n --> a.rs:1\nerror: could not compile `x` (lib)", "error[E0425]: no `x`"),
                         (f"wrapper: error: no socket\nerror: could not compile `x` (lib){cargo}", "wrapper: error: no socket"),
                         ("Traceback\n  File x\nNameError: mim", "NameError: mim")):
        if Done(1, text).tail() != reason:
            failures.append(f"the reason of a failure is misread: {Done(1, text).tail()}, wanted {reason}")
    if failures:
        print("\n".join(failures))
        return 1
    print(f"logic_gate self-test: ok ({len(cases) + 1} projects)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
