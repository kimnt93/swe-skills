#!/usr/bin/env python3
"""Tests of the build-slot command (src/skills/build-slot/scripts/@PLUGIN@-build-slot.py, run as built) and of its
install by scripts/install.py, on Linux, macOS and Windows.

    python3 tests/build_slot_test.py [-v]

It builds dist/<name> first. Each test uses its own temporary queue directory, home and tiny Python commands,
never a real build, and never touches the user's own queue, bin directory or Go settings. Standard library only.

On Linux with a systemd for the user, SliceTest runs all of it again inside a small slice of its own (300 MB, no swap), which
it makes and stops; never in the user's jobs.slice. SLICE_REQUIRED=1 makes a machine without one a failure, not a skip. So it does for one test there
that needs a pytest of 7.3 or later in this Python.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
DISK = ROOT.anchor  # where the commands run: /tmp lies in memory on many systems, and there they have one more line to say


def build() -> tuple[str, Path]:
    """Builds the plugin (as make build does) and returns its name and dist directory."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PLUGIN_")}
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")], env=env, capture_output=True, text=True)
    if run.returncode:
        sys.exit(f"build failed:\n{run.stdout}{run.stderr}")
    name = re.search(r"built dist/(\S+):", run.stdout).group(1)
    return name, ROOT / "dist" / name


NAME, DIST = build()
COMMAND = f"{NAME}-build-slot"
SCRIPT = DIST / "skills" / "build-slot" / "scripts" / f"{COMMAND}.py"
INSTALLER = DIST / "scripts" / "install.py"
WAIT = 30.0
GATE_WAIT = 240.0  # a run of the whole logic gate: two seconds alone, but it was seen to wait half a minute for a busy disk


# The command on a computer whose kernel says what a file says: the shares of the last minute (`jobs`: that of the slice for the
# disk, else as the computer's), and the memory that is available.
# After the file comes how long the first in the queue waits for one more slot, and how much time lies between two such starts;
# nothing: as long as it does.
KERNEL = """
import importlib.util, json, pathlib, sys
spec = importlib.util.spec_from_file_location("tool", sys.argv[1])
tool = sys.modules["tool"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
read, look, seen = pathlib.Path.read_text, tool.no_room, None
def at_once(more):  # one look sees the facts of one moment, though a test replaces them meanwhile
    global seen
    seen = json.loads(read(pathlib.Path(sys.argv[2])))
    try:
        return look(more)
    finally:
        seen = None
tool.no_room = at_once
def said(path, *how, **more):
    if path.parent.name == "pressure" or path.name == "meminfo":
        facts = seen or json.loads(read(pathlib.Path(sys.argv[2])))
        if path.name == "meminfo":
            return f"MemAvailable: {int(facts['gb'] * 2**20)} kB"
        if facts[path.name] is None:
            raise FileNotFoundError(path)
        return line(facts[path.name])
    if path.name == "io.pressure" and path.parent.exists():
        facts = seen or json.loads(read(pathlib.Path(sys.argv[2])))
        if (jobs := facts.get("jobs", facts["io"])) is None:
            raise FileNotFoundError(path)
        return line(jobs)
    return read(path, *how, **more)
def line(share):
    return f"some avg10=99.00 avg60={share} avg300=99.00 total=1\\nfull avg10=99.00 avg60=99.00 avg300=99.00 total=1"
pathlib.Path.read_text = said
if sys.argv[3]:
    (tool.MORE_AFTER, tool.MORE_APART), tool.ROOM_AGAIN = map(float, sys.argv[3].split()), 0.1
sys.exit(tool.main(sys.argv[4:]))
"""
# The command two hours later, for which the files with these inodes belong to somebody else.
LATER = """
import importlib.util, os, sys, time
spec = importlib.util.spec_from_file_location("tool", sys.argv[1])
tool = sys.modules["tool"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
others, now = set(map(int, sys.argv[2].split())), time.time
def owner(look):
    def looked(*what, **how):
        found = look(*what, **how)
        return os.stat_result([*found[:4], found.st_uid + 1, *found[5:]]) if found.st_ino in others else found
    return looked
os.stat, os.fstat, time.time = owner(os.stat), owner(os.fstat), lambda: now() + 7200
sys.exit(tool.main(sys.argv[3:]))
"""
OLDER = "5ab30548fb0e976419697b9a997d5e7b86760cb1"  # the last commit whose command knows two slots and no more


def wait_until(predicate, timeout: float = WAIT, what: str = "condition") -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


def py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


class WrapperTest(unittest.TestCase):
    """What the tests of the command share."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="build-slot-test-"))
        self.queue = self.tmp / "queue"
        self.procs: list[subprocess.Popen] = []
        self.releases: list[Path] = []
        own = ("BUILD_SLOT", "SWE_BUILD_SLOT", "CARGO_BUILD_", "RUSTC_WRAPPER", "SCCACHE_", "CMAKE_BUILD_PARALLEL_LEVEL", "GOFLAGS",
               "PLUGIN_", "PYTEST_ADDOPTS")  # the last one as when this suite is itself a job of the installed command
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(own)}
        self.env["SWE_CONFIG"] = str(self.tmp / "config.json")  # not there: never the user's list of computers and their places
        self.env["GOENV"] = "off"  # never the user's `go env -w` settings
        self.env["SWE_BUILD_SLOT_DIR"] = str(self.queue)
        self.env["SWE_BUILD_SLOT_MAX"] = "1"
        self.env["SWE_JOBS_SLICE"] = ""  # never the user's own slice, nor their sccache
        self.env["CARGO_HOME"] = str(self.tmp / "cargo")
        self.env["TMPDIR"] = str(self.tmp / "temp")  # never what the user's own test runs left in memory
        (self.tmp / "temp").mkdir()
        self.count = 0

    def tearDown(self) -> None:
        for release in self.releases:
            release.touch()
        for proc in self.procs:
            try:
                proc.wait(timeout=WAIT)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        time.sleep(0.2)
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- helpers ------------------------------------------------------------------------------------

    def start(self, command: list[str], wrapper: list[str] | None = None, group: bool = False, **env: str):
        self.count += 1
        log = open(self.tmp / f"wrapper-{self.count}.log", "w")
        kwargs = {}
        if group and WINDOWS:
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        elif group:  # a shell running this in the background may have set SIGINT to ignored
            kwargs["preexec_fn"] = lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)
        wrapper = [sys.executable, str(SCRIPT)] if wrapper is None else wrapper
        proc = subprocess.Popen(wrapper + command, env={**self.env, **env}, cwd=DISK,
                                stdout=log, stderr=subprocess.STDOUT, **kwargs)
        proc.log = self.tmp / f"wrapper-{self.count}.log"
        log.close()
        self.procs.append(proc)
        return proc

    def run_wrapper(self, command: list[str], **env: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT)] + command, env={**self.env, **env}, cwd=DISK,
                              capture_output=True, text=True, timeout=WAIT)

    def holder(self, name: str, **env: str):
        """A build that holds its slot until its release file exists; writes <name>.started and .done."""
        started, release, done = (self.tmp / f"{name}.{s}" for s in ("started", "release", "done"))
        self.releases.append(release)
        code = (f"import os, time\nopen({str(started)!r}, 'w').write(str(os.getpid()))\n"
                f"while not os.path.exists({str(release)!r}): time.sleep(0.05)\n"
                f"open({str(done)!r}, 'w').close()\n")
        return self.start(py(code), **env), started, release, done

    def appender(self, name: str) -> list[str]:
        order = self.tmp / "order.txt"
        return py(f"open({str(order)!r}, 'a').write({name + chr(10)!r})")

    def order(self) -> list[str]:
        path = self.tmp / "order.txt"
        return path.read_text().split() if path.exists() else []

    def tickets(self) -> list[Path]:
        return sorted((self.queue / "tickets").glob("*.ticket"))

    def enqueue(self, command: list[str], group: bool = False, **env: str):
        before = len(self.tickets())
        proc = self.start(command, group=group, **env)
        wait_until(lambda: len(self.tickets()) > before, what="the waiter's ticket")
        return proc

    def wait_ok(self, proc, code: int = 0) -> None:
        self.assertEqual(proc.wait(timeout=WAIT), code, proc.log.read_text())


    def mark(self, starter: int, calls: int = 1, **env: str) -> str:
        """The oom_score_adj of a job that is started by a program with this one, through so many calls inside each other. A file
        plays the one of the kernel, since only root may set a low one."""
        file = self.tmp / "mark"
        file.write_text(f"{starter}\n")
        other = ("import pathlib, runpy, sys\nread, write = pathlib.Path.read_text, pathlib.Path.write_text\n"
                 "place = lambda path, file=pathlib.Path(sys.argv.pop(1)): file if str(path) == '/proc/self/oom_score_adj' else path\n"
                 "pathlib.Path.read_text = lambda path, **how: read(place(path), **how)\n"
                 "pathlib.Path.write_text = lambda path, *text, **how: write(place(path), *text, **how)\n"
                 "sys.argv.pop(0)\nrunpy.run_path(sys.argv[0], run_name='__main__')")
        run = subprocess.run([*[sys.executable, "-c", other, str(file), str(SCRIPT), "--no-slot"] * calls, *py("pass")], cwd=DISK,
                             env={**self.env, **env}, capture_output=True, text=True, timeout=WAIT)
        self.assertEqual(run.returncode, 0, run.stderr)
        return file.read_text().strip()


class BuildSlotTest(WrapperTest):

    def test_exit_code_is_the_commands(self) -> None:
        self.assertEqual(self.run_wrapper(py("raise SystemExit(3)")).returncode, 3)
        self.assertEqual(self.run_wrapper(py("pass")).returncode, 0)
        missing = self.run_wrapper(["no-such-command-build-slot-test"])
        self.assertEqual(missing.returncode, 127, missing.stderr)
        self.assertEqual(self.run_wrapper([]).returncode, 2)
        self.assertEqual(self.run_wrapper(["--bogus"]).returncode, 2)
        self.assertEqual(self.run_wrapper(["--", *py("raise SystemExit(4)")]).returncode, 4)
        if not WINDOWS:
            plain = self.tmp / "not-executable"
            plain.write_text("x")
            self.assertEqual(self.run_wrapper([str(plain)]).returncode, 126)
            killed = self.run_wrapper(py("import os, signal; os.kill(os.getpid(), signal.SIGTERM)"))
            self.assertEqual(killed.returncode, 128 + signal.SIGTERM)

    def test_the_arguments_arrive_as_they_are(self) -> None:
        """In a slice systemd-run passes them on, and a newer one puts its own values for ${x} and $$ into them."""
        arguments = ["${HOME}", "a${x}b", "$$", "$HOME", "%h", "a b", "", "'", '"', "\\", "*", "~", "new\nline", "-x", "--"]
        run = self.run_wrapper([*py("import json, sys; print(json.dumps(sys.argv[1:]))"), *arguments])
        self.assertEqual((json.loads(run.stdout), run.stderr), (arguments, ""))

    def test_cargo_jobs_default_and_never_overridden(self) -> None:
        show = py("import os, sys; sys.stdout.write(os.environ['CARGO_BUILD_JOBS'])")
        self.assertEqual(self.run_wrapper(show).stdout, "6")
        self.assertEqual(self.run_wrapper(show, CARGO_BUILD_JOBS="3").stdout, "3")
        self.assertEqual(self.run_wrapper(show, SWE_BUILD_SLOT_JOBS="4").stdout, "4")
        self.assertEqual(self.run_wrapper(show, SWE_BUILD_SLOT_JOBS="4", CARGO_BUILD_JOBS="2").stdout, "2")
        self.assertEqual(self.run_wrapper(show, SWE_BUILD_SLOT_MAX="0").returncode, 2)

    def test_job_limits_for_cmake_and_go_never_override(self) -> None:
        show = py("import os, sys; sys.stdout.write(os.environ.get(sys.argv[1], '<unset>'))")
        cmake, goflags = show + ["CMAKE_BUILD_PARALLEL_LEVEL"], show + ["GOFLAGS"]
        self.assertEqual(self.run_wrapper(cmake).stdout, "6")
        self.assertEqual(self.run_wrapper(cmake, CMAKE_BUILD_PARALLEL_LEVEL="").stdout, "")
        self.assertEqual(self.run_wrapper(cmake, SWE_BUILD_SLOT_JOBS="3").stdout, "3")
        self.assertEqual(self.run_wrapper(goflags).stdout, "-p=6")
        self.assertEqual(self.run_wrapper(goflags, GOFLAGS="-mod=mod -tags=a,b").stdout, "-mod=mod -tags=a,b -p=6")
        self.assertEqual(self.run_wrapper(goflags, GOFLAGS="-p=2 -mod=mod").stdout, "-p=2 -mod=mod")
        self.assertEqual(self.run_wrapper(goflags, GOFLAGS="-mod=mod --p=3").stdout, "-mod=mod --p=3")
        for untouched in ("GOMAXPROCS", "MAKEFLAGS"):  # passed on exactly as the caller has them (make sets MAKEFLAGS)
            self.assertEqual(self.run_wrapper(show + [untouched]).stdout, self.env.get(untouched, "<unset>"))
        # GOFLAGS set with `go env -w` lives in the Go env file; the wrapper keeps it
        go_env = self.tmp / "go-env"
        go_env.write_text("GOFLAGS=-mod=vendor -trimpath\nGOPROXY=off\n")
        self.assertEqual(self.run_wrapper(goflags, GOENV=str(go_env)).stdout, "-mod=vendor -trimpath -p=6")
        go_env.write_text("GOFLAGS=-p=1\n")
        self.assertEqual(self.run_wrapper(goflags, GOENV=str(go_env)).stdout, "<unset>")

    @unittest.skipUnless(shutil.which("go"), "go is not installed")
    def test_go_reads_the_goflags_it_gets(self) -> None:
        go_env = self.tmp / "go-env"
        go_env.write_text("GOFLAGS=-mod=mod\n")
        result = self.run_wrapper(["go", "env", "GOFLAGS"], GOENV=str(go_env))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "-mod=mod -p=6")

    def test_old_setting_names_are_reported(self) -> None:
        del self.env["SWE_BUILD_SLOT_MAX"]
        result = self.run_wrapper(py("pass"), BUILD_SLOT_SLOTS="5")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("no longer read", self.run_wrapper(py("pass"), BUILD_SLOT_SLOTS="5",
                                                            SWE_BUILD_SLOT_MAX="2").stderr)
        self.assertIn("BUILD_SLOT_SLOTS is no longer read: set SWE_BUILD_SLOT_MAX", result.stderr)

    def test_help_lists_the_settings(self) -> None:
        result = self.run_wrapper(["--help"])
        self.assertEqual(result.returncode, 0)
        for word in ("SWE_BUILD_SLOT_MAX", "SWE_BUILD_SLOT_JOBS", "SWE_BUILD_SLOT_TIMEOUT", "SWE_BUILD_SLOT_DIR",
                     "CARGO_BUILD_JOBS", "CMAKE_BUILD_PARALLEL_LEVEL", "GOFLAGS", f"{COMMAND} <command>"):
            self.assertIn(word, result.stdout)
        self.assertNotIn("@PLUGIN@", result.stdout)

    def concurrent(self, builds: int) -> tuple[list, list[Path]]:
        holders = [self.holder(f"c{i}") for i in range(builds)]
        return holders, [h[1] for h in holders]

    def test_default_max_is_two(self) -> None:
        del self.env["SWE_BUILD_SLOT_MAX"]
        holders, started = self.concurrent(3)
        wait_until(lambda: sum(p.exists() for p in started) == 2, what="two builds running")
        wait_until(lambda: len(self.tickets()) == 1, what="the third build queued")
        time.sleep(0.5)
        self.assertEqual(sum(p.exists() for p in started), 2)

    def test_max_raised_by_the_environment(self) -> None:
        self.env["SWE_BUILD_SLOT_MAX"] = "3"
        holders, started = self.concurrent(4)
        wait_until(lambda: sum(p.exists() for p in started) == 3, what="three builds running together")
        wait_until(lambda: len(self.tickets()) == 1, what="the fourth build queued")
        time.sleep(0.5)
        running = [h for h in holders if h[1].exists()]
        self.assertEqual(len(running), 3)
        self.assertTrue(all(h[0].poll() is None for h in running), "the three builds must run at the same time")
        running[0][2].touch()
        wait_until(lambda: all(p.exists() for p in started), what="the fourth build to start")

    def test_queueing_with_two_slots(self) -> None:
        self.env["SWE_BUILD_SLOT_MAX"] = "2"
        a, a_started, a_release, _ = self.holder("a")
        b, b_started, b_release, _ = self.holder("b")
        wait_until(lambda: a_started.exists() and b_started.exists(), what="two builds in two slots")
        c, c_started, c_release, _ = self.holder("c")
        wait_until(lambda: len(self.tickets()) == 1, what="the third build queued")
        time.sleep(0.6)
        self.assertFalse(c_started.exists(), "a third build ran with two slots")
        status = self.run_wrapper(["--status"]).stdout
        self.assertIn("slot 0: busy", status)
        self.assertIn("slot 1: busy", status)
        self.assertIn("1 waiting", status)
        wait_until(lambda: "position 1 in the queue" in c.log.read_text(), what="the queue position on stderr")
        a_release.touch()
        self.wait_ok(a)
        wait_until(c_started.exists, what="the queued build to start")
        b_release.touch()
        c_release.touch()
        self.wait_ok(b)
        self.wait_ok(c)
        self.assertIn("got slot", c.log.read_text())
        self.assertEqual(self.tickets(), [])

    def test_never_more_builds_than_slots(self) -> None:
        self.env["SWE_BUILD_SLOT_MAX"] = "2"
        running = self.tmp / "running"
        running.mkdir()
        peaks = self.tmp / "peaks"  # one file per build: two builds run at once, and a shared append can lose a line
        peaks.mkdir()
        code = (f"import os, time, uuid\nmine = os.path.join({str(running)!r}, uuid.uuid4().hex)\n"
                f"open(mine, 'w').close()\nn = len(os.listdir({str(running)!r}))\n"
                f"time.sleep(0.3)\nn = max(n, len(os.listdir({str(running)!r})))\n"
                f"open(os.path.join({str(peaks)!r}, os.path.basename(mine)), 'w').write(str(n))\nos.remove(mine)\n")
        procs = [self.start(py(code)) for _ in range(8)]
        for proc in procs:
            self.wait_ok(proc)
        counts = [int(p.read_text()) for p in peaks.iterdir()]
        self.assertEqual(len(counts), 8)
        self.assertLessEqual(max(counts), 2, counts)
        self.assertEqual(self.tickets(), [])

    # --- one more while this computer has room --------------------------------------------------------------------

    ROOM = {"cpu": 24.9, "io": 39.9, "gb": 6}
    HERE = "work on this computer"
    WHO = HERE  # whose waiting for the disk counts

    def kernel(self, after: str = "0.3 0", **facts: float | None) -> list[str]:
        """The start of a call on a computer that has room, but for these facts; the calls that run already see them, too."""
        path = self.tmp / "kernel.json"
        path.with_suffix(".new").write_text(json.dumps({**self.ROOM, **facts}))
        wait_until(lambda: self.replaced(path), what="the facts")
        return [sys.executable, "-c", KERNEL, str(SCRIPT), str(path), after]

    @staticmethod
    def replaced(path: Path) -> bool:
        try:
            os.replace(path.with_suffix(".new"), path)
        except PermissionError:  # Windows: a call reads it just now
            return False
        return True

    def status(self, wrapper: list[str], **env: str) -> str:
        run = subprocess.run([*wrapper, "--status"], env={**self.env, **env}, cwd=DISK, capture_output=True, text=True, timeout=WAIT)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def both_busy(self) -> list[tuple]:
        self.env.pop("SWE_BUILD_SLOT_MAX", None)
        holders = [self.holder(name) for name in ("a", "b")]
        wait_until(lambda: all(holder[1].exists() for holder in holders), what="two builds in two slots")
        return holders

    def test_one_more_build_runs_only_while_there_is_room(self) -> None:
        holders = self.both_busy()
        call = self.kernel(cpu=25)
        waiting, started, release, _ = self.holder("c", wrapper=call)
        for facts, why in (({"cpu": 25}, f"{self.HERE} waited for a processor 25% of the last minute, and less than 25% is room"),
                           ({"io": 40}, f"{self.WHO} waited for the disk 40% of the last minute, and less than 40% is room"),
                           ({"gb": 5.5}, "5.5 GB of memory available, 6 GB needed"),
                           ({"cpu": None}, "this system does not say how long its work waits"),
                           ({"io": None}, "this system does not say how long its work waits")):
            with self.subTest(**facts):
                self.kernel(**facts)
                time.sleep(1.0)
                self.assertFalse(started.exists(), waiting.log.read_text())
                self.assertRegex(self.status(call), rf"\nslot 1: busy .*\none more: no room now, {why}\n(waited in .*\n)?1 waiting\n")
        self.assertIn("2 of 2 slots busy", waiting.log.read_text())
        self.kernel()
        wait_until(started.exists, what="one more build")
        self.assertRegex(waiting.log.read_text(), r"got slot 2 after \d+s: one more, since this computer has room\n")
        wait_until(lambda: ", build pid " in self.status(call).split("slot 2: ")[1], what="its pid")
        self.assertRegex(self.status(call), rf"\nslot 2: busy  \S+, wrapper pid {waiting.pid}, build pid \d+\none more: there is room now\n"
                         rf"waited in the last minute: {self.HERE} 25% for a processor, {self.WHO} 40% for the disk\n0 waiting\n")
        fourth = self.holder("d", wrapper=call)
        wait_until(fourth[1].exists, what="a second one more")
        self.assertRegex(self.status(call), r"\nslot 3: busy .*\n0 waiting\n")
        fifth = self.holder("e", wrapper=call)
        wait_until(lambda: "4 of 4 slots busy" in fifth[0].log.read_text(), what="the fifth build in the queue")
        time.sleep(1.0)
        self.assertFalse(fifth[1].exists(), "there are only two more")
        release.touch()
        wait_until(fifth[1].exists, what="the fifth build in the slot of the third")
        for one in (*holders, fourth, fifth):
            one[2].touch()
        for proc in self.procs:
            self.wait_ok(proc)
        self.assertIn("\nslot 1: free\none more: there is room now\n", self.status(call))

    def test_between_two_starts_of_one_more_lies_time(self) -> None:
        """So that the pressure shows the first one before the second. Also in the slot of one that has ended meanwhile."""
        self.both_busy()
        call = self.kernel(after="0.3 3")
        begun = []
        for name in ("c", "d", "e", "f"):
            proc, started, release, _ = self.holder(name, wrapper=call)
            wait_until(started.exists, what=name)
            begun.append(time.monotonic())
            if name != "c":
                release.touch()
                self.wait_ok(proc)
        for one, two in zip(begun, begun[1:]):
            self.assertGreater(two - one, 2)
        call = self.kernel(after="")
        for file in ("slot-2.lock", "slot-3.lock"):
            for ago, said in ((27, r"one more: no room now, one more started 2[789] s ago, and 30 s lie between two such starts"),
                              (31, "one more: there is room now"), (-3600, "one more: there is room now")):
                for other in ("slot-2.lock", "slot-3.lock"):
                    os.utime(self.queue / other, (0, 0))
                os.utime(self.queue / file, (time.time() - ago,) * 2)
                self.assertRegex(self.status(call), said)

    def test_the_first_waits_ten_seconds_for_one_more(self) -> None:
        self.both_busy()
        proc, started, _, _ = self.holder("c", wrapper=self.kernel(after=""))
        begun = time.monotonic()
        wait_until(started.exists, what="one more build")
        self.assertGreater(time.monotonic() - begun, 8.5)
        self.assertLess(time.monotonic() - begun, 20)

    def test_who_sets_the_number_of_builds_gets_that_number(self) -> None:
        self.both_busy()
        call = self.kernel()
        for number, code in (("2", 75), ("", 0)):
            proc = self.start(self.appender(f"max{number}"), wrapper=call, SWE_BUILD_SLOT_MAX=number, SWE_BUILD_SLOT_TIMEOUT="3")
            self.wait_ok(proc, code)
            self.assertEqual("one more" in self.status(call, SWE_BUILD_SLOT_MAX=number), not number)
        self.assertEqual(self.order(), ["max"])

    def test_a_call_inside_the_one_more_takes_no_other_slot(self) -> None:
        self.both_busy()
        inner = [*py("import os; print(os.environ['BUILD_SLOT_HOLDER'][:2])")]
        for env in ([], ["SWE_BUILD_SLOT_MAX=1"]):
            code = f"import os, subprocess, sys\nos.environ.update(x.split('=') for x in {env!r})\n" \
                   f"sys.exit(subprocess.call({[sys.executable, str(SCRIPT), *inner]!r}))"
            proc = self.start(py(code), wrapper=self.kernel(), SWE_BUILD_SLOT_TIMEOUT="5")
            self.wait_ok(proc)
            self.assertRegex(proc.log.read_text(), r"got slot 2 .*\n2:\n$")

    def test_nobody_takes_the_one_more_out_of_turn(self) -> None:
        """Who came later and may take it at once waits behind one that may not take it yet."""
        holders, call = self.both_busy(), self.kernel()
        first = self.enqueue(self.appender("first"))
        late = self.start(self.appender("late"), wrapper=call)
        last = self.start(self.appender("last"), wrapper=call) if len(self.wait_tickets(2)) else None
        time.sleep(1.5)
        self.assertEqual(self.order(), [])
        holders[0][2].touch()
        for proc in (first, late, last):
            self.wait_ok(proc)
        self.assertEqual(self.order(), ["first", "late", "last"])

    def test_one_more_passes_those_that_may_not_take_it(self) -> None:
        """Who sets the number of builds waits for the first two slots, and the next free one of these is still its own."""
        holders, call = self.both_busy(), self.kernel(cpu=99)
        first = self.start(self.appender("two"), wrapper=call, SWE_BUILD_SLOT_MAX="2")
        self.wait_tickets(1)
        others = []
        for name in ("c", "d"):
            others.append(self.holder(name, wrapper=call))
            self.wait_tickets(len(others) + 1)
        last = self.start(self.appender("last"), wrapper=call)
        self.wait_tickets(4)
        self.kernel()
        wait_until(lambda: all(other[1].exists() for other in others), what="two more builds")
        time.sleep(1.0)
        self.assertEqual((self.order(), len(self.tickets())), ([], 2), first.log.read_text())
        self.assertRegex(others[0][0].log.read_text(), "position 2 in the queue")
        self.kernel(cpu=99)
        holders[1][2].touch()
        for proc in (first, last):
            self.wait_ok(proc)
        self.assertEqual(self.order(), ["two", "last"])
        self.assertRegex(first.log.read_text(), "got slot [01] ")

    def wait_tickets(self, count: int) -> list[Path]:
        wait_until(lambda: len(self.tickets()) == count, what=f"{count} waiting")
        return self.tickets()

    def test_an_older_copy_that_knows_two_slots_shares_the_queue(self) -> None:
        old = self.tmp / "older.py"
        shown = subprocess.run(["git", "-C", str(ROOT), "show", f"{OLDER}:src/skills/build-slot/scripts/@PLUGIN@-build-slot.py"],
                               capture_output=True)
        if shown.returncode and not os.environ.get("CI"):
            self.skipTest(f"this clone does not have {OLDER}")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        old.write_bytes(shown.stdout.replace(b"@PLUGIN@", NAME.encode()))
        older, inner = [sys.executable, str(old)], py("print('inside')")
        self.env.pop("SWE_BUILD_SLOT_MAX")
        a, a_started, a_release, _ = self.holder("a", wrapper=older)
        b, b_started, b_release, _ = self.holder("b")
        wait_until(lambda: a_started.exists() and b_started.exists(), what="one build of each")
        call = self.kernel()
        c, c_started, c_release, _ = self.holder("c", wrapper=call)
        wait_until(c_started.exists, what="one more build")
        waits = self.start(self.appender("older"), wrapper=older)
        self.wait_tickets(1)
        behind = self.start(self.appender("newer"), wrapper=call)  # only this one may take one more, and passes the older one
        c_release.touch()
        self.wait_ok(c)
        self.wait_ok(behind)
        self.assertRegex(behind.log.read_text(), r"position 2 in the queue(.*\n)+.*got slot [23] ")
        self.assertIn("1 waiting", self.status(older))
        self.assertEqual(self.order(), ["newer"])
        a_release.touch()
        for proc in (a, waits):
            self.wait_ok(proc)
        self.assertEqual(self.order(), ["newer", "older"])
        for outer, inside in ((older, call), (call, older)):  # a call inside knows the slot of the other kind
            proc = self.start([*inside, *inner], wrapper=outer, SWE_BUILD_SLOT_TIMEOUT="5")
            self.wait_ok(proc)
            self.assertEqual(proc.log.read_text(), "inside\n")
        d = self.holder("d")
        wait_until(d[1].exists, what="two builds again")
        proc = self.start([*older, *inner], wrapper=call)  # in the third one it does not, waits for its turn and gets it
        wait_until(lambda: "got slot 2" in proc.log.read_text() and self.tickets(), what="the older call inside")
        b_release.touch()
        self.wait_ok(proc)
        self.assertIn("inside\n", proc.log.read_text())

    def test_fifo_order(self) -> None:
        h, started, release, _ = self.holder("h")
        wait_until(started.exists, what="the holder")
        names = [f"w{i}" for i in range(1, 7)]
        waiters = [self.enqueue(self.appender(name)) for name in names]
        release.touch()
        self.wait_ok(h)
        for proc in waiters:
            self.wait_ok(proc)
        self.assertEqual(self.order(), names)

    def test_dead_waiter_is_skipped(self) -> None:
        h, started, release, _ = self.holder("h")
        wait_until(started.exists, what="the holder")
        dead = self.enqueue(self.appender("dead"))
        alive = self.enqueue(self.appender("alive"))
        dead.kill()
        dead.wait(timeout=WAIT)
        # it could not remove its ticket itself: the waiter behind it does, at its next look at the queue
        wait_until(lambda: len(self.tickets()) == 1, what="the killed waiter's ticket to be removed")
        release.touch()
        self.wait_ok(h)
        self.wait_ok(alive)
        self.assertEqual(self.order(), ["alive"])
        self.assertEqual(self.tickets(), [])

    def test_interrupt_while_waiting_leaves_the_queue(self) -> None:
        h, started, release, _ = self.holder("h")
        wait_until(started.exists, what="the holder")
        first = self.enqueue(self.appender("first"), group=True)
        second = self.enqueue(self.appender("second"))
        os.kill(first.pid, signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGINT)
        self.assertEqual(first.wait(timeout=WAIT), 130, first.log.read_text())
        self.assertIn("left the queue", first.log.read_text())
        self.assertEqual(len(self.tickets()), 1)
        if not WINDOWS:
            third = self.enqueue(self.appender("third"))
            third.terminate()
            self.assertEqual(third.wait(timeout=WAIT), 128 + signal.SIGTERM, third.log.read_text())
            self.assertEqual(len(self.tickets()), 1)
        release.touch()
        self.wait_ok(h)
        self.wait_ok(second)
        self.assertEqual(self.order(), ["second"])
        self.assertEqual(self.tickets(), [])

    def test_timeout_exits_75_without_running(self) -> None:
        h, started, release, _ = self.holder("h")
        wait_until(started.exists, what="the holder")
        begin = time.monotonic()
        result = self.run_wrapper(self.appender("late"), SWE_BUILD_SLOT_TIMEOUT="1")
        self.assertEqual(result.returncode, 75, result.stderr)
        self.assertLess(time.monotonic() - begin, 15)
        self.assertIn("did not run", result.stderr)
        self.assertEqual(self.order(), [])
        self.assertEqual(self.tickets(), [])
        release.touch()
        self.wait_ok(h)

    def test_nested_call_reuses_the_slot(self) -> None:
        inner = [sys.executable, str(SCRIPT)] + py("raise SystemExit(7)")
        # with one slot, an inner call that queued would wait for itself; the timeout makes that exit 75, not hang
        result = self.run_wrapper([sys.executable, str(SCRIPT)] + inner, SWE_BUILD_SLOT_TIMEOUT="10")
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertNotIn("waiting", result.stderr)

    def test_a_forged_holder_does_not_skip_the_queue(self) -> None:
        h, started, release, _ = self.holder("h")
        wait_until(started.exists, what="the holder")
        result = self.run_wrapper(self.appender("forged"), SWE_BUILD_SLOT_TIMEOUT="1", BUILD_SLOT_HOLDER="0:forged")
        self.assertEqual(result.returncode, 75, result.stderr)
        release.touch()
        self.wait_ok(h)

    # --- cancel: what an agent's stop does (SIGTERM, SIGHUP, SIGKILL; to the wrapper or its process group) ---------

    def build_tree(self, name: str, ignore_term: bool = False, session: bool = True, options: list[str] = ()):
        """A wrapper in its own session running a build that starts a child; returns (wrapper, build pid, child pid)."""
        pids = self.tmp / f"{name}.pids"
        code = ("import os, signal, subprocess, sys, time\n"
                + ("signal.signal(signal.SIGTERM, signal.SIG_IGN)\n" if ignore_term else "")
                + "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                + f"open({str(pids)!r}, 'w').write(f'{{os.getpid()}} {{child.pid}}')\n"
                + "time.sleep(60)\n")
        wrapper = subprocess.Popen([sys.executable, str(SCRIPT), *options] + py(code), env=self.env, start_new_session=session,
                                   preexec_fn=None if session else os.setpgrp,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        self.procs.append(wrapper)
        wait_until(lambda: pids.exists() and len(pids.read_text().split()) == 2, what="the build and its child")
        build, child = (int(x) for x in pids.read_text().split())
        return wrapper, build, child

    def gone(self, pid: int) -> bool:
        """The process may end at any point in here: before the signal, before the open, or before the read."""
        try:
            os.kill(pid, 0)
            stat = Path(f"/proc/{pid}/stat").read_text()
        except ProcessLookupError:
            return True
        except FileNotFoundError:
            return Path("/proc/self/stat").exists()  # without /proc (macOS) a missing file says nothing
        return stat.rsplit(")", 1)[1].split()[0] in "ZX"  # ended, but not reaped yet or just being reaped

    def test_gone_when_the_process_ends_during_the_look(self) -> None:
        for read, proc, expected in ((FileNotFoundError, True, True), (ProcessLookupError, True, True),
                                     (FileNotFoundError, False, False), (["7 (a) b) Z 1"], True, True),
                                     (["7 (a) b) X 1"], True, True), (["7 (a) Z) S 1"], True, False)):
            with self.subTest(read=read, proc=proc), mock.patch("os.kill"), \
                    mock.patch.object(Path, "read_text", side_effect=read), \
                    mock.patch.object(Path, "exists", return_value=proc):
                self.assertIs(self.gone(7), expected)

    def slot_free(self) -> bool:
        return self.run_wrapper(py("pass"), SWE_BUILD_SLOT_TIMEOUT="1").returncode == 0

    @unittest.skipIf(WINDOWS, "POSIX signals")
    def test_sigterm_or_sighup_to_the_wrapper_stops_the_build_and_frees_the_slot(self) -> None:
        for signum in (signal.SIGTERM, signal.SIGHUP):
            wrapper, build, child = self.build_tree(f"t{signum}")
            wrapper.send_signal(signum)
            self.assertEqual(wrapper.wait(timeout=WAIT), 128 + signum, wrapper.stderr.read())
            wait_until(lambda: self.gone(build) and self.gone(child), what="the build and its child to stop")
            self.assertTrue(self.slot_free())

    @unittest.skipIf(WINDOWS, "POSIX signals")
    def test_a_build_that_ignores_sigterm_gets_sigkill_after_the_grace(self) -> None:
        self.env["SWE_BUILD_SLOT_GRACE"] = "1"
        wrapper, build, child = self.build_tree("stubborn", ignore_term=True)
        begin = time.monotonic()
        wrapper.terminate()
        self.assertEqual(wrapper.wait(timeout=WAIT), 128 + signal.SIGTERM)
        self.assertLess(time.monotonic() - begin, 10)
        self.assertTrue(self.gone(build) and self.gone(child))
        self.assertTrue(self.slot_free())

    @unittest.skipIf(WINDOWS, "POSIX signals")
    def test_a_stop_of_the_process_group_stops_everything(self) -> None:
        for signum in (signal.SIGTERM, signal.SIGKILL):
            wrapper, build, child = self.build_tree(f"g{signum}")
            os.killpg(wrapper.pid, signum)
            wrapper.wait(timeout=WAIT)
            wait_until(lambda: self.gone(build) and self.gone(child), what="the whole group to stop")
            wait_until(self.slot_free, what="the slot to be free")

    @unittest.skipIf(WINDOWS, "POSIX signals")
    def test_cancel_never_signals_a_process_it_did_not_start(self) -> None:
        wrapper, build, child = self.build_tree("own", session=False)  # its own group in this session
        neighbour = subprocess.Popen(py("import time; time.sleep(60)"),
                                     preexec_fn=lambda: os.setpgid(0, wrapper.pid))  # same process group, not ours
        self.procs.append(neighbour)
        wrapper.terminate()
        wrapper.wait(timeout=WAIT)
        wait_until(lambda: self.gone(build) and self.gone(child), what="the build to stop")
        self.assertIsNone(neighbour.poll(), "a process the wrapper did not start was signalled")
        neighbour.kill()

    @unittest.skipIf(WINDOWS, "POSIX signals")
    def test_sigkill_leaves_the_build_holding_its_slot_and_status_names_it(self) -> None:
        wrapper, build, child = self.build_tree("orphan")
        wrapper.kill()
        wrapper.wait(timeout=WAIT)
        self.assertFalse(self.gone(build), "the build should run on after SIGKILL of the wrapper alone")
        self.assertFalse(self.slot_free(), "its slot should stay held while it runs")
        status = self.run_wrapper(["--status"]).stdout
        self.assertIn(f"build pid {build} (wrapper gone: stop the build you started with `kill {build}`)", status)
        self.assertNotIn("time.sleep", status)
        os.kill(build, signal.SIGTERM)
        os.kill(child, signal.SIGTERM)  # its own child: the build was killed without a chance to stop it
        wait_until(self.slot_free, what="the slot after stopping the orphan")

    def test_killed_wrapper(self) -> None:
        h, started, release, done = self.holder("h")
        wait_until(started.exists, what="the holder")
        h.kill()
        h.wait(timeout=WAIT)
        if WINDOWS:
            # the Job Object ends the build with its wrapper: the slot is free and the build never finishes
            result = self.run_wrapper(self.appender("next"), SWE_BUILD_SLOT_TIMEOUT="20")
            self.assertEqual(result.returncode, 0, result.stderr)
            release.touch()
            time.sleep(1.0)
            self.assertFalse(done.exists(), "the build kept running after its wrapper was killed")
            return
        # the build inherited the slot's lock: it keeps the slot until it ends
        result = self.run_wrapper(self.appender("next"), SWE_BUILD_SLOT_TIMEOUT="1")
        self.assertEqual(result.returncode, 75, result.stderr)
        release.touch()
        wait_until(done.exists, what="the orphaned build to finish")
        result = self.run_wrapper(self.appender("next"), SWE_BUILD_SLOT_TIMEOUT="20")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.order(), ["next"])

    def test_no_argument_in_queue_files_or_status(self) -> None:
        secret = "tok-" + "9f3Kq2xLw7Zs"
        started, release = self.tmp / "s.started", self.tmp / "s.release"
        self.releases.append(release)
        code = (f"import os, time\nopen({str(started)!r}, 'w').close()\n"
                f"while not os.path.exists({str(release)!r}): time.sleep(0.05)\n")
        proc = self.start(py(code) + ["--build-arg", f"TOKEN={secret}", f"--password={secret}"])
        wait_until(started.exists, what="the build holding a slot")

        def leaks() -> list[str]:
            found = []
            for path in (p for p in self.queue.rglob("*") if p.is_file()):
                try:
                    data = path.read_bytes()
                except PermissionError:  # Windows: a held lock file cannot be read; lock files stay empty
                    data = b"" if path.stat().st_size == 0 else secret.encode()
                if secret.encode() in data:
                    found.append(str(path))
            status = self.run_wrapper(["--status"]).stdout
            return found + (["--status"] if secret in status else [])

        status = self.run_wrapper(["--status"]).stdout
        self.assertIn(f"slot 0: busy  {Path(sys.executable).name}, wrapper pid {proc.pid}, build pid ", status)
        self.assertEqual(leaks(), [])
        release.touch()
        self.wait_ok(proc)
        self.assertEqual(leaks(), [])
        # an owner file written by an older copy holds the whole command line: --status shows only the program
        held = self.holder("h")
        wait_until(held[1].exists, what="the next build")
        (self.queue / "slot-0.owner").write_text(f"old\n{held[0].pid}\n/usr/bin/docker build --build-arg TOKEN={secret} .\n")
        status = self.run_wrapper(["--status"]).stdout
        self.assertIn(f"slot 0: busy  docker, wrapper pid {held[0].pid}\n", status)
        self.assertNotIn(secret, status)

    @unittest.skipIf(WINDOWS, "POSIX file modes")
    def test_queue_is_readable_by_the_user_only(self) -> None:
        self.queue.mkdir(mode=0o755)
        (self.queue / "queue.lock").touch()
        old_owner = self.queue / "slot-0.owner"
        old_owner.write_text("old\n1\nmake\n")
        os.chmod(self.queue, 0o755)
        os.chmod(old_owner, 0o644)
        proc, started, release, _ = self.holder("h")
        wait_until(started.exists, what="the build")
        modes = {str(p.relative_to(self.queue)): p.stat().st_mode & 0o777 for p in [self.queue, *self.queue.rglob("*")]}
        release.touch()
        self.wait_ok(proc)
        self.assertIn("slot-0.owner", modes)
        for name, mode in modes.items():
            self.assertEqual(mode & 0o077, 0, f"{name} is {oct(mode)}")
        self.assertEqual(modes["."], 0o700)
        # a directory that is not a queue is never chmodded
        other = self.tmp / "other"
        other.mkdir(mode=0o755)
        os.chmod(other, 0o755)
        self.assertEqual(self.run_wrapper(py("pass"), SWE_BUILD_SLOT_DIR=str(other)).returncode, 0)
        self.assertEqual(other.stat().st_mode & 0o777, 0o755)

    # --- without a slot ------------------------------------------------------------------------------------------

    def test_no_slot_runs_at_once_and_changes_nothing(self) -> None:
        h, started, release, _ = self.holder("h")
        wait_until(started.exists, what="the holder")
        show = py("import os, sys; print('CARGO_BUILD_JOBS' in os.environ, 'BUILD_SLOT_HOLDER' in os.environ); sys.exit(6)")
        for argv in (["--no-slot", *show], ["--no-slot", "--", *show]):
            result = self.run_wrapper(argv, SWE_BUILD_SLOT_TIMEOUT="1")
            self.assertEqual((result.returncode, result.stdout.split(), result.stderr), (6, ["False", "False"], ""))
        self.assertEqual(self.run_wrapper(["--no-slot"]).returncode, 2)
        self.assertEqual(self.run_wrapper(["--no-slot", "--status"]).returncode, 2)
        release.touch()
        self.wait_ok(h)

    def test_a_wrong_size_or_a_systemd_run_with_it_is_refused(self) -> None:
        for size in ("3", "0G", "x", "50%", "3 apples", "-1G", ""):
            for form in (["--memory", size], [f"--memory={size}"], ["--no-slot", "--memory", size]):
                result = self.run_wrapper([*form, *self.appender("ran")])
                self.assertEqual((result.returncode, result.stderr),
                                 (2, f"{COMMAND}: --memory needs a size such as 3G or 500M, and not {size!r}\n"), form)
        self.assertEqual(self.run_wrapper(["--memory"]).returncode, 2)
        result = self.run_wrapper(["--memory", "3G", "/usr/bin/systemd-run", "--user", "--scope", *self.appender("ran")])
        self.assertEqual(result.returncode, 2)
        self.assertIn("systemd-run would take the command out of the limit that --memory sets: leave it out\n", result.stderr)
        self.assertEqual(self.order(), [])

    def test_there_with_a_systemd_run_is_refused_and_shows_the_right_call(self) -> None:
        scope = ["systemd-run", "--user", "--scope"]
        for words, right in (
                ([*scope, "-p", "MemoryMax=3G", "-p", "MemorySwapMax=0", "make", "a b"], "--there --memory 3G make 'a b'"),
                (["-o", "r.txt", "--", *scope, "--property=MemoryMax=500M", "--", "make", "-j2"], "--there --memory 500M -o r.txt -- make -j2"),
                (["--memory", "2G", *scope, "-qpMemoryMax=3G", "make"], "--there --memory 2G make"),
                ([*scope, "-p", "MemoryMax=50%", "make"], "--there make"), ([*scope, "make", "-p", "MemoryMax=3G"], "--there make -p MemoryMax=3G"),
                ([*scope, "--of-the-future", "make"], "--there <command>")):
            result = self.run_wrapper(["--there", *words])
            self.assertEqual((result.returncode, result.stderr), (64, f"{COMMAND}: systemd-run would take the command out of the "
                                                                      f"memory limit over there. Instead: {COMMAND} {right}\n"))

    def gate(self) -> tuple[list[str], dict[str, str]]:
        """A stand-in for the logic gate that shows whether it holds a slot, and the way to find the installed command."""
        path, folder = self.tmp / "logic_gate.py", self.tmp / "programs"
        path.write_text("import os, sys; print('BUILD_SLOT_HOLDER' in os.environ, *sys.argv[1:]); sys.exit(6)\n")
        folder.mkdir(exist_ok=True)
        for name in (COMMAND, f"{COMMAND}.cmd"):
            (folder / name).write_text("")
            (folder / name).chmod(0o755)
        command = folder / f"{NAME}-logic-gate"
        command.write_text(f"#!/bin/sh\nexec {shlex.join([sys.executable, str(path)])} \"$@\"\n")
        command.chmod(0o755)
        return [sys.executable, str(path), "run", "--full"], {"PATH": f"{folder}{os.pathsep}{self.env['PATH']}"}

    def test_a_whole_logic_check_holds_no_slot(self) -> None:
        h, started, release, _ = self.holder("h")
        wait_until(started.exists, what="the holder")
        gate, env = self.gate()
        env["SWE_BUILD_SLOT_TIMEOUT"] = "1"
        said = f"{COMMAND}: the logic gate takes a slot for each of its builds by itself, so this call holds none: it runs as with --no-slot\n"
        launcher = [*py("import subprocess, sys; sys.exit(subprocess.call(sys.argv[2:]))"), "3600"]  # as `timeout 3600`
        name = f"{NAME}-logic-gate"
        command = [str(self.tmp / "programs" / name), *gate[2:]]
        commands = [] if WINDOWS else [command, [name, *gate[2:]], ["env", "A=b c", *command]]
        if shutil.which("timeout") and not WINDOWS:
            commands += [["timeout", "-k", "5", "1m", *command], ["nice", "timeout", "3600", name, *gate[2:]]]
        for words in (gate, [gate[0], "-I", *gate[1:]], [*launcher, *gate], *commands):
            with self.subTest(words=words):
                result = self.run_wrapper(words, **env)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (6, "False run --full\n", said))
        for words in ([*py("pass"), gate[1]], [gate[0], "-m", "py_compile", gate[1]], [gate[0], f"{gate[1]}.txt"]):
            with self.subTest(words=words):  # it only reads the file
                self.assertEqual(self.run_wrapper(words, **env).returncode, 75)
        for words in ([] if WINDOWS else [["cat", command[0]], ["sh", "-c", "exit 0", name], ["timeout", "9", "cat", command[0]], [f"{name}s"]]):
            with self.subTest(words=words):  # another program that is told this name
                self.assertEqual(self.run_wrapper(words, **env).returncode, 75)
        self.assertEqual(self.run_wrapper(gate, SWE_BUILD_SLOT_TIMEOUT="1", PATH=str(self.tmp)).returncode, 75,
                         "without the installed command the gate takes no slot")
        release.touch()
        self.wait_ok(h)
        inside = self.run_wrapper(py(f"import subprocess, sys; sys.exit(subprocess.call({[sys.executable, str(SCRIPT), *gate]!r}))"), **env)
        self.assertEqual((inside.returncode, inside.stdout, inside.stderr), (6, "True run --full\n", ""), "it is in a slot already")

    def test_there_with_a_whole_logic_check_is_refused_and_shows_the_right_call(self) -> None:
        why = f"{COMMAND}: the logic gate would have no git history over there; it goes there by itself. Instead: "
        for words, right in ((["python3", "a b/logic_gate.py", "run", "--full"], "python3 'a b/logic_gate.py' run --full --there"),
                             ([f"{NAME}-logic-gate", "run", "--full"], f"{NAME}-logic-gate run --full --there"),
                             (["python3", f"/a/{NAME}-logic-gate", "run"], f"python3 /a/{NAME}-logic-gate run --there"),
                             (["--wait", "9", "timeout", "1h", f"/a b/{NAME}-logic-gate", "run"], f"timeout 1h '/a b/{NAME}-logic-gate' run --there"),
                             (["-o", "r.txt", "timeout", "3600", "python3.13", "x/logic_gate.py", "run", "--there", "--full"],
                              "timeout 3600 python3.13 x/logic_gate.py run --there --full")):
            result = self.run_wrapper(["--there", *words])
            self.assertEqual((result.returncode, result.stderr), (64, f"{why}{right}\n"))
        gate, env = self.gate()
        result = self.run_wrapper(["--there", *gate[:2], "--self-test"], **env)
        self.assertEqual((result.returncode, result.stdout), (6, "False --self-test\n"), "it needs no history")

    def test_there_without_another_computer_runs_here_and_says_so(self) -> None:
        """The rest of --there: tests/build_there_test.py."""
        why = "Windows cannot use another computer" if WINDOWS else f'no list of other computers ("computers" in {self.tmp / "config.json"})'
        result = self.run_wrapper(["--there", *py("print('here'); raise SystemExit(6)")])
        self.assertEqual((result.returncode, result.stdout, result.stderr), (6, "here\n", f"{COMMAND}: {why}: it runs here\n"))
        result = self.run_wrapper(["--there", "--only-there", *py("print('here')")])
        self.assertEqual((result.returncode, result.stdout, result.stderr), (75, "", f"{COMMAND}: {why}; the command did not run\n"))
        self.assertEqual(self.run_wrapper(["--there"]).returncode, 64)

    @unittest.skipUnless(sys.platform == "linux", "only Linux says where a folder lies")
    def test_a_build_folder_in_memory_is_named_and_the_command_runs(self) -> None:
        def said(folder: str, *options: str, **env: str) -> str:
            run = subprocess.run([sys.executable, str(SCRIPT), *options, *py("print('built')")], cwd=folder, capture_output=True,
                                 text=True, env={**self.env, **env}, timeout=WAIT)
            self.assertEqual((run.returncode, run.stdout), (0, "built\n"), run.stderr)
            return run.stderr
        for options in [], ["--no-slot"]:
            for folder, env, named in [
                    ("/dev/shm", {}, "the current folder /dev/shm"),
                    (DISK, {"CARGO_TARGET_DIR": "/dev/shm/not/there/yet"}, "CARGO_TARGET_DIR /dev/shm/not/there/yet"),
                    (DISK, {"CARGO_TARGET_DIR": "dev/shm/target"}, "CARGO_TARGET_DIR /dev/shm/target"),
                    ("/dev/shm", {"CARGO_TARGET_DIR": "a"}, "the current folder /dev/shm and CARGO_TARGET_DIR /dev/shm/a")]:
                with self.subTest(options=options, folder=folder, env=env):
                    line, = said(folder, *options, **env).splitlines()
                    self.assertIn(f"this is memory, not a disk: {named}. ", line)
            for env in {}, {"CARGO_TARGET_DIR": "/proc"}, {"CARGO_TARGET_DIR": ""}, {"TMPDIR": "/dev/shm"}:
                with self.subTest(options=options, folder=DISK, env=env):
                    self.assertEqual(said(DISK, *options, **env), "")
        self.assertFalse(Path("/dev/shm/not").exists())
        inside = shlex.join([sys.executable, str(SCRIPT), "true"])
        run = subprocess.run([sys.executable, str(SCRIPT), "sh", "-c", f"{inside}; {inside.replace(' true', ' --no-slot true')}"],
                             cwd="/dev/shm", capture_output=True, text=True, env=self.env, timeout=WAIT)
        self.assertEqual((run.returncode, run.stderr.count("this is memory")), (0, 1), "once for a job, not for each call in it")

    @unittest.skipIf(WINDOWS, "POSIX signals")
    def test_sigterm_stops_a_command_without_a_slot(self) -> None:
        wrapper, build, child = self.build_tree("free", options=["--no-slot"])
        wrapper.terminate()
        self.assertEqual(wrapper.wait(timeout=WAIT), 128 + signal.SIGTERM)
        self.assertIn("stopped by SIGTERM: the command is gone\n", wrapper.stderr.read())
        wait_until(lambda: self.gone(build) and self.gone(child), what="the command and its child to stop")

    # --- make: the BUILD_SLOT prefix variable of a project's Makefile --------------------------------------

    def makefile(self) -> Path:
        """A project whose verify target compiles (prefixed line) and then tests (unprefixed line)."""
        project = self.tmp / "project"
        project.mkdir()
        (project / "record.py").write_text(
            "import os, sys\nopen(sys.argv[1] + '.txt', 'w').write(os.environ.get('BUILD_SLOT_HOLDER', 'none'))\n")
        (project / "Makefile").write_text(
            "BUILD_SLOT ?=\nPY ?= python3\n\nverify:\n"
            "\t$(BUILD_SLOT) \"$(PY)\" record.py compile\n"
            "\t\"$(PY)\" record.py test\n")
        return project

    def make(self, project: Path, prefix: list[str] | None = None) -> list[str]:
        command = [shutil.which("make"), "-s", "-C", str(project), "verify", f"PY={sys.executable}"]
        return (prefix or []) + command

    def spaced_wrapper(self) -> str:
        """The wrapper copied to a path with spaces, as the BUILD_SLOT value an agent passes."""
        copy = self.tmp / "skill dir" / "scripts" / "build-slot.py"
        copy.parent.mkdir(parents=True)
        shutil.copy(SCRIPT, copy)
        return f'"{sys.executable}" "{copy}"'

    def recorded(self, project: Path) -> tuple[str, str]:
        return (project / "compile.txt").read_text(), (project / "test.txt").read_text()

    @unittest.skipUnless(shutil.which("make"), "make is not installed")
    def test_make_with_an_empty_prefix_runs_unchanged(self) -> None:
        project = self.makefile()
        result = subprocess.run(self.make(project), env=self.env, capture_output=True, text=True, timeout=WAIT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.recorded(project), ("none", "none"))
        self.assertFalse(self.queue.exists(), "an empty BUILD_SLOT must not touch the queue")

    @unittest.skipUnless(shutil.which("make"), "make is not installed")
    def test_make_prefix_queues_only_the_compile_line(self) -> None:
        project = self.makefile()
        h, started, release, _ = self.holder("h")
        wait_until(started.exists, what="the holder")
        proc = self.start(self.make(project), wrapper=[], BUILD_SLOT=self.spaced_wrapper())
        wait_until(lambda: len(self.tickets()) == 1, what="the prefixed compile line queued")
        time.sleep(0.5)
        self.assertFalse((project / "compile.txt").exists(), "the compile line ran without a slot")
        self.assertFalse((project / "test.txt").exists(), "the test line ran before the compile line")
        release.touch()
        self.wait_ok(h)
        self.wait_ok(proc)
        compiled, tested = self.recorded(project)
        self.assertNotEqual(compiled, "none", "the compile line did not run in a slot")
        self.assertEqual(tested, "none", "the test line held a slot")

    @unittest.skipUnless(shutil.which("make"), "make is not installed")
    def test_make_wrapped_and_prefixed_does_not_deadlock(self) -> None:
        project = self.makefile()
        wrapper = [sys.executable, str(SCRIPT)]
        result = subprocess.run(self.make(project, prefix=wrapper), capture_output=True, text=True, timeout=WAIT,
                                env={**self.env, "BUILD_SLOT": self.spaced_wrapper(), "SWE_BUILD_SLOT_TIMEOUT": "10"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        compiled, tested = self.recorded(project)
        self.assertNotEqual(compiled, "none")
        self.assertEqual(compiled, tested, "both lines run in the outer slot when make itself is wrapped")

    @unittest.skipUnless(WINDOWS, "Windows .cmd tools")
    def test_windows_cmd_tool_by_bare_name(self) -> None:
        tools = self.tmp / "tools"
        tools.mkdir()
        (tools / "slot-tool.cmd").write_text('@echo %~1>"%~dp0arg.txt"\r\n@exit /b 5\r\n')
        path = str(tools) + os.pathsep + self.env.get("PATH", "")
        result = self.run_wrapper(["slot-tool", "hello"], PATH=path)
        self.assertEqual(result.returncode, 5, result.stderr)
        self.assertEqual((tools / "arg.txt").read_text().strip(), "hello")


OWN_MARK = Path("/proc/self/oom_score_adj").read_text().strip() if sys.platform == "linux" else ""
FACTS = """
import json, os, resource
fields = dict(line.split(":", 1) for line in open("/proc/self/status"))
print(json.dumps({"pid": os.getpid(), "cwd": os.getcwd(), "env": dict(os.environ), "umask": os.umask(0),
    "signals": [fields[x].strip() for x in ("SigBlk", "SigIgn")], "group": os.getpgrp(), "session": os.getsid(0),
    "limits": [resource.getrlimit(x) for x in range(16)], "fds": sorted(os.listdir("/proc/self/fd")), "nice": os.nice(0),
    "oom": open("/proc/self/oom_score_adj").read().strip(), "cgroup": open("/proc/self/cgroup").read()}))
"""
ADDOPTS = "import os; print(os.environ.get('PYTEST_ADDOPTS'))"
FAILED = "-o tmp_path_retention_policy=failed"  # pytest deletes the folder of a test that passed


@unittest.skipUnless(sys.platform == "linux", "a systemd slice is a thing of Linux")
class NoSliceTest(WrapperTest):
    """What a machine without a usable slice does, tried with stand-ins for systemctl and systemd-run."""

    def programs(self, answer: str, systemd_run: str = "exit 1") -> dict[str, str]:
        folder = self.tmp / "programs"
        folder.mkdir(exist_ok=True)
        for name, body in (("systemctl", f"echo \"$*\" >>{self.tmp}/asked\nprintf '{answer}'"),
                           ("systemd-run", f"echo called >>{self.tmp}/called\n{systemd_run}")):
            (folder / name).write_text(f"#!/bin/sh\n{body}\n")
            (folder / name).chmod(0o755)
        return {"PATH": f"{folder}{os.pathsep}{self.env['PATH']}"}

    def test_it_looks_for_jobs_slice_or_the_name_it_is_given(self) -> None:
        del self.env["SWE_JOBS_SLICE"]
        asked, here = self.tmp / "asked", Path("/proc/self/cgroup").read_text()
        for more, name in (({}, "jobs.slice"), ({"SWE_JOBS_SLICE": "other"}, "other.slice"), ({"SWE_JOBS_SLICE": "a.slice"}, "a.slice")):
            calls = [["--status"], ["--no-slot", *py("pass")]]
            for call in calls[:1] if f"/{name}/" in here else calls:  # a job started in the slice stays there and asks nobody
                self.run_wrapper(call, **self.programs(""), **more)
                self.assertTrue(asked.read_text().splitlines()[-1].endswith(f" -- {name}"), (name, call))
                asked.unlink()
        self.run_wrapper(["--no-slot", *py("pass")], **self.programs(""), SWE_JOBS_SLICE="")
        self.assertFalse(asked.exists(), "an empty name turns it off")

    def test_without_a_limit_it_runs_as_before_and_says_nothing(self) -> None:
        for answer in ("", "LoadState=not-found\\nMemoryMax=infinity\\n", "LoadState=loaded\\nMemoryMax=infinity\\n"):
            result = self.run_wrapper(py("raise SystemExit(3)"), **self.programs(answer), SWE_JOBS_SLICE="mine")
            self.assertEqual((result.returncode, result.stdout, result.stderr), (3, "", ""), answer)
            status = self.run_wrapper(["--status"], **self.programs(answer), SWE_JOBS_SLICE="mine").stdout
            self.assertIn("memory limit: none (this user's systemd has no slice mine.slice with a MemoryMax)\n", status)
        self.assertFalse((self.tmp / "called").exists())
        self.assertIn("memory limit: none (SWE_JOBS_SLICE is empty)\n", self.run_wrapper(["--status"]).stdout)

    def test_a_slice_without_a_job_yet_uses_nothing(self) -> None:
        """systemd then names no cgroup for it."""
        status = self.run_wrapper(["--status"], SWE_JOBS_SLICE="mine", **self.programs(
            "LoadState=loaded\\nMemoryMax=8589934592\\nMemorySwapMax=0\\nControlGroup=\\n")).stdout
        self.assertIn("\nmemory limit: mine.slice, 0 MB of 8 GB used, 0 MB of it by files in memory, 0 MB of 0 MB swap\nmemory available on this machine: ", status)

    @unittest.skipUnless(sys.platform == "linux", "only Linux says how long work waits")
    def test_before_the_first_job_of_a_slice_the_computer_counts_for_the_disk(self) -> None:
        answer = self.programs("LoadState=loaded\\nMemoryMax=8589934592\\nMemorySwapMax=0\\nControlGroup=\\n")
        (self.tmp / "kernel.json").write_text(json.dumps({"cpu": 1, "io": 41, "jobs": 2, "gb": 60}))
        run = subprocess.run([sys.executable, "-c", KERNEL, str(SCRIPT), str(self.tmp / "kernel.json"), "", "--status"], cwd=DISK,
                             env={**self.env, **answer, "SWE_JOBS_SLICE": "mine", "SWE_BUILD_SLOT_MAX": ""},
                             capture_output=True, text=True, timeout=WAIT)
        self.assertIn("\none more: no room now, work on this computer waited for the disk 41% of the last minute, and less than 40% is room\n"
                      "waited in the last minute: work on this computer 1% for a processor, work on this computer 41% for the disk\n",
                      run.stdout, run.stderr)

    def test_a_limit_that_nothing_can_set_is_said_and_the_command_runs(self) -> None:
        nothing = f"{COMMAND}: nothing limits this run to 3 GB: "
        for options in ([], ["--no-slot"]):
            for env, why in (({"SWE_JOBS_SLICE": ""}, "SWE_JOBS_SLICE is empty"),
                             ({**self.programs(""), "SWE_JOBS_SLICE": "mine"}, "this user's systemd has no slice mine.slice with a MemoryMax"),
                             ({"SWE_BUILD_SLOT_SENT": "1"}, "the job was sent here, and the limit for a whole job counts")):
                result = self.run_wrapper([*options, "--memory", "3G", *py("raise SystemExit(3)")], **env)
                self.assertEqual((result.returncode, result.stderr), (3, f"{nothing}{why}\n"))
        self.assertFalse((self.tmp / "called").exists())

    def test_a_systemd_run_stays_as_it_is_without_a_slice(self) -> None:
        self.run_wrapper(["systemd-run", "--user", "--scope", "true"], **self.programs("", f'echo "$@" >{self.tmp}/options'), SWE_JOBS_SLICE="mine")
        self.assertEqual((self.tmp / "options").read_text(), "--user --scope true\n")

    def test_a_scope_that_cannot_be_made_is_said_and_the_command_runs_once(self) -> None:
        ready = self.programs("LoadState=loaded\\nMemoryMax=1048576\\nMemorySwapMax=0\\nControlGroup=/x\\n")
        result = self.run_wrapper(self.appender("ran"), **ready, SWE_JOBS_SLICE="mine")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.order(), ["ran"])
        self.assertEqual(result.stderr, f"{COMMAND}: cannot start the command in mine.slice: it runs without a memory limit\n")

    def runs_in(self, folder: str) -> Path:
        """The place of the folders that pytest makes for each run, in a temporary folder of this test."""
        temp = tempfile.TemporaryDirectory(prefix="build-slot-test-", dir=folder)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name, "pytest-of-tester")
        root.mkdir(0o700)
        return root

    def ended_run(self, root: Path, name: str, number: str = "999999999") -> Path:
        """What a run leaves when it is ended; the number is that of no process."""
        run = root / name
        (run / "test_a0" / "deep").mkdir(parents=True)
        (run / "test_a0" / "large").write_text("x")
        (run / ".lock").write_text(number)
        return run

    def locks_gone(self, root: Path, others: tuple[Path, ...] = (), **env: str) -> set[str]:
        """The runs that lose their .lock when a job starts two hours later. Nothing else may go, and the job runs as ever."""
        def files() -> set[str]:
            return {str(path.relative_to(root)) for path in root.rglob("*")}
        before, slice_, inodes = files(), "LoadState=loaded\\nMemoryMax=1048576\\nControlGroup=/x\\n", [str(x.lstat().st_ino) for x in others]
        given = {"TMPDIR": str(root.parent), "LOGNAME": "tester", "SWE_JOBS_SLICE": "mine", **self.programs(slice_), **env}
        run = subprocess.run([sys.executable, "-c", LATER, str(SCRIPT), " ".join(inodes), "--no-slot", *py("raise SystemExit(3)")],
                             cwd=DISK, env={**self.env, **given}, capture_output=True, text=True, timeout=WAIT)
        said = f"{COMMAND}: cannot start the command in mine.slice: it runs without a memory limit\n" if given["SWE_JOBS_SLICE"] else ""
        self.assertEqual((run.returncode, run.stderr), (3, said))
        after = files()
        self.assertLessEqual(after, before)
        self.assertEqual({Path(name).name for name in before - after} - {".lock"}, set())
        return {str(Path(name).parent) for name in before - after}

    @unittest.skipUnless(sys.platform == "linux", "only Linux tells what lies in memory")
    def test_an_ended_test_run_in_memory_loses_its_lock(self) -> None:
        root, elsewhere = self.runs_in("/dev/shm"), self.runs_in("/dev/shm")
        sleeps = subprocess.Popen(["sleep", "60"])
        self.addCleanup(sleeps.wait)
        self.addCleanup(sleeps.kill)
        now = time.time()

        def aged(name: str, minutes: float, *inside: str, number: str = "999999999") -> None:
            """What was changed so many minutes before the job starts."""
            when = now + 7200 - 60 * minutes
            os.utime(self.ended_run(root, name, number).joinpath(*inside), (when, when))

        self.ended_run(root, "pytest-0")
        self.ended_run(root, "pytest-1", str(sleeps.pid))
        aged("pytest-2", 240, ".lock", number=str(sleeps.pid))  # the process with this number began two hours later
        self.ended_run(root, "pytest-3", "")
        aged("pytest-4", 1)
        aged("pytest-5", 1, "test_a0")
        aged("pytest-6", 1, ".lock")
        aged("pytest-7", 59)
        aged("pytest-8", 61)
        aged("pytest-9", 1, "test_a0", "deep")
        self.ended_run(root, "pytest-10", "12 or so")
        self.ended_run(root, "garbage-1b2c")  # it was ended while it deleted this one
        self.ended_run(root, "notes-1")
        link = self.ended_run(root, "pytest-11") / ".lock"
        link.rename(link.with_name("number"))
        link.symlink_to("number")
        (root / "pytest-12").symlink_to(self.ended_run(elsewhere, "pytest-12"))
        closed = self.ended_run(root, "pytest-13")
        closed.chmod(0)
        self.ended_run(root, "pytest-14", "0")
        pipe = self.ended_run(root, "pytest-16") / ".lock"
        pipe.unlink()
        os.mkfifo(pipe)
        (self.ended_run(root, "pytest-15") / ".lock").unlink()
        try:
            gone = self.locks_gone(root)
        finally:
            closed.chmod(0o700)
        self.assertEqual(gone, {"pytest-0", "pytest-2", "pytest-3", "pytest-8", "pytest-9", "garbage-1b2c"})
        self.assertTrue((elsewhere / "pytest-12" / ".lock").exists(), "it followed a link")

    @unittest.skipUnless(sys.platform == "linux", "only Linux tells what lies in memory")
    def test_only_the_own_runs_in_a_memory_that_jobs_share_lose_their_lock(self) -> None:
        root, disk = self.runs_in("/dev/shm"), self.runs_in("/var/tmp")
        run = self.ended_run(root, "pytest-0")
        self.ended_run(disk, "pytest-0")
        self.assertEqual(self.locks_gone(disk), set(), "on a disk")
        self.assertEqual(self.locks_gone(root, SWE_JOBS_SLICE=""), set(), "without a slice")
        for other in root, run, run / ".lock":
            self.assertEqual(self.locks_gone(root, (other,)), set(), f"{other} belongs to somebody else")
        linked = root.parent / "linked"
        linked.mkdir()
        (linked / root.name).symlink_to(root)
        self.assertEqual(self.locks_gone(root, TMPDIR=str(linked)), set(), "it followed a link")
        self.assertEqual(self.locks_gone(root, LOGNAME="nobody-here"), set())
        self.assertEqual(self.locks_gone(root, LOGNAME="", USER="tester", TMPDIR="/not/there", TEMP=str(root.parent)), {"pytest-0"})

    def test_pytest_keeps_its_files_where_nothing_limits_the_memory(self) -> None:
        broken = self.programs("LoadState=loaded\\nMemoryMax=1048576\\nMemorySwapMax=0\\nControlGroup=/x\\n")
        for env in {"SWE_JOBS_SLICE": ""}, {**broken, "SWE_JOBS_SLICE": "mine"}, {"SWE_BUILD_SLOT_SENT": "1", "SWE_JOBS_SLICE": "mine"}:
            for options in [], ["--no-slot"], ["--memory", "3G"]:
                for given in None, "-x":
                    with self.subTest(env=env, options=options, given=given):
                        more = {**env, "TMPDIR": "/dev/shm", **({"PYTEST_ADDOPTS": given} if given else {})}
                        run = self.run_wrapper([*options, *py(ADDOPTS)], **more)
                        self.assertEqual((run.returncode, run.stdout), (0, f"{given}\n"), run.stderr)

    def test_each_systemd_gets_only_the_options_it_knows(self) -> None:
        for version, options in ((252, ()), (253, ("OOMPolicy=kill",)), (259, ("OOMPolicy=kill", "--expand-environment=no"))):
            body = f'[ "$1" = --version ] && echo "systemd {version} (x)" && exit 0\necho "$@" >{self.tmp}/options\nexit 1'
            ready = self.programs("LoadState=loaded\\nMemoryMax=1048576\\nControlGroup=/x\\n", body)
            self.assertEqual(self.run_wrapper(py("pass"), **ready, SWE_JOBS_SLICE="mine").returncode, 0)
            given = (self.tmp / "options").read_text()
            self.assertEqual([x for x in ("OOMPolicy=kill", "--expand-environment=no") if x in given], list(options), version)

    def test_a_job_that_nothing_limits_ends_before_any_other_program(self) -> None:
        """It can fill the computer with processes that are all small."""
        broken = self.programs("LoadState=loaded\\nMemoryMax=1048576\\nMemorySwapMax=0\\nControlGroup=/x\\n")
        for more in ({}, {**broken, "SWE_JOBS_SLICE": "mine"}):
            for options in ([], ["--no-slot"]):
                self.assertEqual(json.loads(self.run_wrapper([*options, *py(FACTS)], **more).stdout)["oom"], "1000")
            for starter in (-500, 0, 200, 950, 1000):
                self.assertEqual(self.mark(starter, **more), "1000", starter)

    def test_a_job_that_was_sent_keeps_its_mark(self) -> None:
        self.assertEqual(json.loads(self.run_wrapper(py(FACTS), SWE_BUILD_SLOT_SENT="1").stdout)["oom"], OWN_MARK)
        self.assertEqual(self.mark(300, SWE_BUILD_SLOT_SENT="1"), "300")


def systemd_slice(name: str, limit: int) -> str:
    """'' when the slice is there now, else why not. A transient unit: no file, and nothing is loaded again."""
    try:
        run = subprocess.run(["busctl", "--user", "call", "org.freedesktop.systemd1", "/org/freedesktop/systemd1",
                              "org.freedesktop.systemd1.Manager", "StartTransientUnit", "ssa(sv)a(sa(sv))", name, "fail",
                              "2", "MemoryMax", "t", str(limit), "MemorySwapMax", "t", "0", "0"],
                             capture_output=True, text=True, timeout=WAIT)
    except (OSError, subprocess.SubprocessError) as error:
        return str(error)
    return run.stderr.strip() if run.returncode else ""


class SliceTest(BuildSlotTest):
    """Every test above once more inside a slice, and what only a slice does."""
    slice = f"slottest{os.getpid()}.slice"

    @classmethod
    def setUpClass(cls) -> None:
        problem = systemd_slice(cls.slice, 300 << 20) if sys.platform == "linux" else "not Linux"
        if problem and os.environ.get("SLICE_REQUIRED"):
            raise AssertionError(f"no slice to test in: {problem}")
        if problem:
            raise unittest.SkipTest(f"no slice to test in: {problem}")
        cls.addClassCleanup(subprocess.run, ["systemctl", "--user", "stop", cls.slice], capture_output=True)

    def setUp(self) -> None:
        super().setUp()
        self.env["SWE_JOBS_SLICE"] = self.slice
        self.WHO = f"the jobs in {self.slice}"
        self.pids: Path | None = None
        self.stand_ins: set[int] = set()

    def hog(self, megabytes: int = 400) -> list[str]:
        """A job whose child takes too much, and that would go on without it."""
        child = f"x = bytearray({megabytes} << 20)"
        return py(f"import subprocess, sys, time\nsubprocess.run([sys.executable, '-c', {child!r}])\n"
                  f"open({str(self.tmp / 'went-on')!r}, 'w').close()\ntime.sleep(20)")

    def test_the_command_is_the_same_but_for_its_cgroup(self) -> None:
        def facts(name: str, *options: str) -> dict:
            run = subprocess.run([sys.executable, str(SCRIPT), *options, *py(FACTS)], cwd=DISK, capture_output=True, text=True,
                                 env={**self.env, "SWE_JOBS_SLICE": name, "TMPDIR": "/var/tmp", "A": "a b\n$c"}, timeout=WAIT,
                                 preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN))
            self.assertEqual((run.returncode, run.stderr), (0, ""))
            return json.loads(run.stdout)
        for options in ([], ["--no-slot"]):
            plain, inside = facts("", *options), facts(self.slice, *options)
            if not options:
                for run in (plain, inside):
                    self.assertRegex(run["env"].pop("BUILD_SLOT_HOLDER"), "^0:")
            self.assertIn(f"/{self.slice}/", inside["cgroup"])
            self.assertNotIn(self.slice, plain["cgroup"])
            for run in (plain, inside):
                del run["cgroup"], run["pid"], run["group"], run["env"]["SWE_JOBS_SLICE"], run["oom"]
            self.assertEqual(inside, plain)
        proc, started, release, _ = self.holder("h")
        wait_until(lambda: started.exists() and started.read_text(), what="the build")
        wait_until(lambda: (self.queue / "slot-0.owner").read_text().split("\n")[3] == started.read_text(), what="its pid in the owner file")
        release.touch()
        self.wait_ok(proc)

    def test_a_job_goes_before_the_small_programs_of_a_session_and_after_a_large_one(self) -> None:
        for starter, mark in ((-500, "300"), (0, "300"), (100, "300"), (200, "300"), (201, "301"), (300, "400"), (900, "1000"), (950, "1000"),
                              (1000, "1000")):
            self.assertEqual(self.mark(starter), mark, starter)
        self.assertEqual([self.mark(200, calls) for calls in (2, 3)], ["300", "300"], "a call inside a job adds nothing")
        for options in ([], ["--no-slot"], ["--no-slot", "--memory", "100M"]):  # and what the kernel says of a real one
            self.assertEqual(json.loads(self.run_wrapper([*options, *py(FACTS)]).stdout)["oom"], str(min(1000, max(200, int(OWN_MARK)) + 100)))

    def test_without_the_variables_of_a_login_it_finds_systemd_and_adds_none(self) -> None:
        for name in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "INVOCATION_ID"):
            self.env.pop(name, None)
        facts = json.loads(self.run_wrapper(py(FACTS)).stdout)
        self.assertIn(self.slice, facts["cgroup"])
        self.assertFalse({"XDG_RUNTIME_DIR", "INVOCATION_ID"} & set(facts["env"]))

    def test_a_job_that_takes_too_much_ends_alone_and_says_so(self) -> None:
        good, started, release, _ = self.holder("good")
        bad_started, bad_release = self.tmp / "bad.started", self.tmp / "bad.release"
        self.releases.append(bad_release)
        bad = self.start(["--no-slot", *py(f"import os, sys, time\nopen({str(bad_started)!r}, 'w').close()\n"
                                           f"while not os.path.exists({str(bad_release)!r}): time.sleep(0.05)\nsys.exit(3)")])
        wait_until(lambda: started.exists() and bad_started.exists(), what="two jobs in the slice")
        result = self.run_wrapper(["--no-slot", *self.hog()])
        self.assertEqual(result.returncode, 137, result.stderr)
        self.assertEqual(result.stderr, f"{COMMAND}: the command was ended for memory (exit code 137): the jobs in {self.slice} share 300 MB\n")
        self.assertFalse((self.tmp / "went-on").exists(), "a part of the job ran on")
        self.assertIsNone(good.poll(), "a neighbour in the slice was ended")
        release.touch()
        self.wait_ok(good)
        self.assertEqual(good.log.read_text(), "")
        bad_release.touch()
        self.wait_ok(bad, 3)  # it cannot know whose process that was
        self.assertIn(f"a process in {self.slice} was ended for memory while the command ran, which may be why it failed",
                      bad.log.read_text())

    def test_one_more_build_runs_only_while_a_third_of_the_limit_is_free(self) -> None:
        self.both_busy()
        large = self.tmp / "large.release"
        self.releases.append(large)
        self.start(["--no-slot", *py(f"import os, time\nx = bytearray(200 << 20)\nprint('up', flush=True)\n"
                                     f"while not os.path.exists({str(large)!r}): time.sleep(0.05)")])
        wait_until(lambda: "up" in self.procs[-1].log.read_text(), what="a job that takes much")
        call = self.kernel()
        waiting, started, _, _ = self.holder("c", wrapper=call)
        time.sleep(1.5)
        self.assertFalse(started.exists(), waiting.log.read_text())
        self.assertRegex(self.status(call), rf"\none more: no room now, \d+ MB left in {self.slice}, a third of its 300 MB needed\n")
        large.touch()
        wait_until(started.exists, what="one more build")

    def test_for_the_disk_the_jobs_count_and_not_the_whole_computer(self) -> None:
        """One search through all files makes the share of the computer large, while no build waits."""
        self.both_busy()
        call = self.kernel(io=1, jobs=40)
        waiting, started, _, _ = self.holder("c", wrapper=call)
        time.sleep(1.5)
        self.assertFalse(started.exists(), waiting.log.read_text())
        self.assertIn(f"\none more: no room now, {self.WHO} waited for the disk 40% of the last minute, and less than 40% is room\n"
                      f"waited in the last minute: {self.HERE} 25% for a processor, {self.WHO} 40% for the disk\n", self.status(call))
        self.kernel(io=57, jobs=6)
        wait_until(started.exists, what="one more build while something else reads the disk")
        self.kernel(io=57, jobs=None)  # a kernel that does not say it for a slice
        self.assertIn(f"no room now, {self.HERE} waited for the disk 57% of the last minute", self.status(call))

    def test_a_run_with_a_limit_of_its_own_ends_by_that_one(self) -> None:
        good, started, release, _ = self.holder("good")
        waits = self.tmp / "waits.release"
        self.releases.append(waits)
        other = self.start(["--no-slot", *py(f"import os, sys, time\nwhile not os.path.exists({str(waits)!r}): time.sleep(0.05)\nsys.exit(3)")])
        wait_until(started.exists, what="another job in the slice")
        for options in (["--memory", "80M", "--no-slot"], ["--no-slot", "--memory=80M"]):
            result = self.run_wrapper([*options, *self.hog(150)])
            self.assertEqual((result.returncode, result.stderr), (137, f"{COMMAND}: the command was ended for memory (exit code 137): "
                             f"it reached its own limit of 80 MB, not the one of {self.slice}\n"))
            self.assertFalse((self.tmp / "went-on").exists(), "a part of the run went on")
        self.assertEqual(self.run_wrapper(["--memory", "250M", *py("x = bytearray(150 << 20)")], SWE_BUILD_SLOT_MAX="2").returncode, 0)
        result = self.run_wrapper(["--no-slot", "--memory", "1G", *self.hog()])  # here the shared one comes first
        self.assertEqual((result.returncode, result.stderr), (137, f"{COMMAND}: the command was ended for memory (exit code 137): "
                                                                   f"the jobs in {self.slice} share 300 MB\n"))
        release.touch()
        self.wait_ok(good)
        self.assertEqual(good.log.read_text(), "")
        waits.touch()
        self.wait_ok(other, 3)
        self.assertEqual(other.log.read_text().count("which may be why it failed"), 1)

    def test_another_run_that_reaches_its_own_limit_is_no_reason_for_this_one(self) -> None:
        release = self.tmp / "fails.release"
        self.releases.append(release)
        fails = self.start(["--no-slot", *py(f"import os, sys, time\nprint('up', flush=True)\nwhile not os.path.exists({str(release)!r}): "
                                             "time.sleep(0.05)\nsys.exit(3)")])
        wait_until(lambda: "up" in fails.log.read_text(), what="the job")
        self.assertEqual(self.run_wrapper(["--no-slot", "--memory", "80M", *self.hog(150)]).returncode, 137)
        release.touch()
        self.wait_ok(fails, 3)
        self.assertEqual(fails.log.read_text(), "up\n")

    def test_an_older_systemd_ends_the_whole_run_too(self) -> None:
        """Before 253 it has no OOMPolicy for a scope, and the kernel alone ends only the largest process."""
        folder, real = self.tmp / "older", shutil.which("systemd-run")
        folder.mkdir()
        (folder / "systemd-run").write_text(f'#!/bin/sh\n[ "$1" = --version ] && echo "systemd 249 (x)" && exit 0\n'
                                            f'first=$1; shift; exec {real} "$first" --property=OOMPolicy=continue "$@"\n')
        (folder / "systemd-run").chmod(0o755)
        result = self.run_wrapper(["--no-slot", "--memory", "80M", *self.hog(150)], PATH=f"{folder}{os.pathsep}{self.env['PATH']}")
        self.assertEqual(result.returncode, 137, result.stderr)
        self.assertFalse((self.tmp / "went-on").exists(), "a part of the run went on")

    def test_each_run_of_a_script_has_its_own_limit_in_the_slice(self) -> None:
        """Also a script that is a job itself, and also with the `systemd-run` that briefs had before there was --memory."""
        shows = ("import pathlib\ngroup = pathlib.Path('/sys/fs/cgroup' + open('/proc/self/cgroup').read().strip()[3:])\n"
                 "print(group, *[(group / x).read_text().strip() for x in ('memory.max', 'memory.swap.max')], flush=True)")
        call = [sys.executable, str(SCRIPT)]
        scope = ["systemd-run", "--user", "--scope", "--quiet", "-p", "MemoryMax=80M"]
        for how, swap in (([*call, "--no-slot", "--memory", "80M"], "0"), ([*call, "--memory", "80M"], "0"), ([*call, *scope], "max"),
                          ([*call, "--no-slot", *scope, "--"], "max")):
            code = (f"import subprocess\nexec({shows!r})\n"
                    f"runs = [subprocess.Popen({[*how, *py(shows)]!r}) for _ in range(4)]\nraise SystemExit(sum(x.wait() for x in runs))")
            for outer in (["--no-slot"], ["--memory", "200M"]):
                result = self.run_wrapper([*outer, *py(code)], SWE_BUILD_SLOT_MAX="6")
                said = re.sub(r"(?m)^swe-build-slot: (waiting for a build|got) slot.*\n", "", result.stderr)  # four at once may queue
                self.assertEqual((result.returncode, said), (0, ""), how)
                job, *runs = [line.split() for line in result.stdout.splitlines()]
                self.assertEqual(job[1:], ["209715200", "0"] if "--memory" in outer else ["max", "max"])
                self.assertEqual([run[1:] for run in runs], [["83886080", swap]] * 4)
                self.assertEqual(len({job[0], *(run[0] for run in runs)}), 5, "some share a scope")
                for group, *_ in (job, *runs):
                    self.assertIn(f"/{self.slice}/", group)

    def test_a_systemd_run_keeps_the_slice_that_it_names(self) -> None:
        where = "print(open('/proc/self/cgroup').read())"
        for words in (["--slice=app.slice"], ["--slice", "app.slice"], ["-p", "Slice=app.slice"]):
            result = self.run_wrapper(["--no-slot", "systemd-run", "--user", "--scope", "--quiet", *words, *py(where)])
            self.assertIn("/app.slice/", result.stdout, result.stderr)
        result = self.run_wrapper(["--no-slot", "systemd-run", "--user", "--scope", "--quiet", *py(where), "--slice=x"])
        self.assertIn(f"/{self.slice}/", result.stdout, "what is behind the command is not for systemd-run")

    def test_a_call_inside_a_job_stays_in_its_scope(self) -> None:
        inner = [sys.executable, str(SCRIPT), "--no-slot", *py(FACTS)]
        code = f"import subprocess\nprint(open('/proc/self/cgroup').read().strip(), flush=True)\nsubprocess.run({inner!r})"
        outer, facts = self.run_wrapper(["--no-slot", *py(code)]).stdout.split("\n", 1)
        self.assertIn(self.slice, outer)
        self.assertEqual(json.loads(facts)["cgroup"].strip(), outer)

    def test_systemd_never_gets_the_arguments(self) -> None:
        started, release = self.tmp / "s.started", self.tmp / "s.release"
        self.releases.append(release)
        proc = self.start(["--no-slot", *py(f"import os, time\nopen({str(started)!r}, 'w').close()\n"
                                            f"while not os.path.exists({str(release)!r}): time.sleep(0.05)"), "tok-secret"])
        wait_until(started.exists, what="the job")
        unit = Path(f"/proc/{proc.pid}/task/{proc.pid}/children").read_text().split()[0]
        unit = Path(f"/proc/{unit}/cgroup").read_text().strip().rsplit("/", 1)[1]
        shown = subprocess.run(["systemctl", "--user", "show", unit], capture_output=True, text=True, timeout=WAIT).stdout
        self.assertIn(f"Description={COMMAND}: {os.path.basename(sys.executable)}\n", shown)
        self.assertNotIn("tok-secret", shown)

    def test_a_daemon_outlives_its_job_and_status_names_it(self) -> None:
        pid_file = self.tmp / "daemon.pid"
        code = ("import subprocess\np = subprocess.Popen(['sleep', '60'], start_new_session=True, stdin=-3, stdout=-3, stderr=-3)\n"
                f"open({str(pid_file)!r}, 'w').write(str(p.pid))")
        self.assertEqual(self.run_wrapper(py(code)).returncode, 0)
        daemon = int(pid_file.read_text())
        try:
            self.assertFalse(self.gone(daemon), "the daemon ended with its job")
            self.assertTrue(self.slot_free(), "a daemon that closes what it inherited holds no slot")
            status = self.run_wrapper(["--status"]).stdout
            self.assertRegex(status, rf"memory limit: {self.slice}, \d+ MB of 300 MB used, 0 MB of it by files in memory, 0 MB of 0 MB swap\n")
            self.assertRegex(status, rf"  sleep, pid {daemon}: \d+ MB, 1 processes\n")
            self.assertRegex(status, r"memory available on this machine: \d+(\.\d)? [GM]B\n")
        finally:
            os.kill(daemon, signal.SIGKILL)

    def test_a_job_unlocks_the_ended_test_runs_of_its_own_temporary_folder(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build-slot-test-", dir="/dev/shm") as temp:
            run = Path(temp, "pytest-of-tester", "pytest-0")
            run.mkdir(parents=True)
            for name in ".lock", "data":
                (run / name).write_text("999999999")
            for path in run / ".lock", run / "data", run:
                os.utime(path, (time.time() - 3700,) * 2)
            result = self.run_wrapper(["--no-slot", *py("raise SystemExit(3)")], TMPDIR=temp, LOGNAME="tester")
            self.assertEqual((result.returncode, result.stderr, os.listdir(run)), (3, "", ["data"]))

    def test_pytest_is_told_to_keep_less_only_where_its_files_lie_in_memory(self) -> None:
        for options in [], ["--no-slot"], ["--memory", "80M"]:
            for env, told in [
                    ({"TMPDIR": "/dev/shm"}, FAILED), ({"TMPDIR": "/dev/shm", "PYTEST_ADDOPTS": ""}, FAILED),
                    ({"TMPDIR": "/dev/shm", "PYTEST_ADDOPTS": "-x -k 'a b'"}, f"{FAILED} -x -k 'a b'"),
                    ({"TMPDIR": "/not/there", "TEMP": "/dev/shm"}, FAILED), ({"TMPDIR": "/not/there", "TEMP": "/var/tmp"}, "None"),
                    ({"TMPDIR": "/var/tmp"}, "None"), ({"TMPDIR": "/var/tmp", "PYTEST_ADDOPTS": "-x"}, "-x")]:
                with self.subTest(options=options, env=env):
                    run = self.run_wrapper([*options, *py(ADDOPTS)], **env)
                    self.assertEqual((run.returncode, run.stdout, run.stderr), (0, f"{told}\n", ""))

    def test_a_call_inside_a_job_tells_pytest_nothing_more(self) -> None:
        for options in ["--no-slot"], ["--no-slot", "--memory", "80M"], []:
            for inside, told in ({}, f"{FAILED} -x"), ({"PYTEST_ADDOPTS": "-v"}, "-v"), ({"PYTEST_ADDOPTS": ""}, ""):
                with self.subTest(options=options, inside=inside):
                    call = [sys.executable, str(SCRIPT), *options, *py(ADDOPTS)]
                    code = f"import os, subprocess\nraise SystemExit(subprocess.call({call!r}, env={{**os.environ, **{inside!r}}}))"
                    run = self.run_wrapper(py(code), TMPDIR="/dev/shm", PYTEST_ADDOPTS="-x")
                    self.assertEqual((run.returncode, run.stdout, run.stderr), (0, f"{told}\n", ""))

    def test_a_test_that_passed_leaves_nothing_in_the_shared_memory(self) -> None:
        """With the real pytest."""
        if not importlib.util.find_spec("pytest"):
            if os.environ.get("SLICE_REQUIRED"):
                self.fail("this Python has no pytest")
            self.skipTest("this Python has no pytest")
        (self.tmp / "test_it.py").write_text(
            "import os\ndef test_good(tmp_path): (tmp_path / 'data').write_text('x')\n"
            "def test_all(tmp_path_factory): (tmp_path_factory.mktemp('session') / 'data').write_text('x')\n"
            "def test_bad(tmp_path):\n    (tmp_path / 'data').write_text('x')\n    assert 'BREAK' not in os.environ\n")
        call = ["--no-slot", sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(self.tmp / "test_it.py")]
        everything, keep = ["session0", "test_bad0", "test_good0"], "-o tmp_path_retention_policy=all"
        for env, options, left in [({}, [], []), ({"BREAK": "1"}, [], ["session0", "test_bad0"]),
                                   ({"PYTEST_ADDOPTS": keep}, [], everything), ({}, keep.split(), everything)]:
            with self.subTest(env=env, options=options), tempfile.TemporaryDirectory(prefix="build-slot-test-", dir="/dev/shm") as temp:
                run = self.run_wrapper([*call, *options], TMPDIR=temp, **env)
                self.assertEqual(run.returncode, int("BREAK" in env), run.stdout + run.stderr)
                files = [path for path in Path(temp).rglob("data") if not any(x.is_symlink() for x in path.parents)]
                self.assertEqual(sorted(path.parent.name for path in files), left)

    def test_the_status_counts_what_the_jobs_need_themselves(self) -> None:
        """Not the files that the kernel keeps for them as long as there is room."""
        folder = tempfile.TemporaryDirectory(dir="/var/tmp")  # on a disk: a file in /tmp may be memory itself
        self.addCleanup(folder.cleanup)
        large, group, release = Path(folder.name, "large.bin"), self.tmp / "group", self.tmp / "release"
        with open(large, "wb") as file:
            file.truncate(200 << 20)
        self.releases.append(release)
        job = self.start(["--no-slot", *py(f"import os, time\nfile = open({str(large)!r}, 'rb')\nwhile file.read(1 << 20): pass\n"
                                           f"open({str(group)!r}, 'w').write(open('/proc/self/cgroup').read())\n"
                                           f"while not os.path.exists({str(release)!r}): time.sleep(0.05)")])
        wait_until(lambda: group.exists() and group.read_text().endswith("\n"), what="the job")
        status = self.run_wrapper(["--status"]).stdout
        counted = Path("/sys/fs/cgroup" + group.read_text().strip().partition("::")[2], "memory.current").read_text()
        self.assertGreater(int(counted), 150 << 20, "the kernel kept no file, so this shows nothing")
        self.assertRegex(status, rf"memory limit: {self.slice}, \d\d? MB of 300 MB used, ")
        self.assertRegex(status, r"\n  python\S*, pid \d+: \d\d? MB, 1 processes\n")
        release.touch()
        self.wait_ok(job)

    def test_the_status_says_how_much_of_it_is_files_in_memory(self) -> None:
        """What a job wrote there stays when it has ended."""
        with tempfile.TemporaryDirectory(prefix="build-slot-test-", dir="/dev/shm") as temp:
            keeper, started, release, _ = self.holder("keeper")
            wait_until(started.exists, what="a job that keeps the slice")
            self.assertEqual(self.run_wrapper(["--no-slot", *py(f"open({temp!r} + '/data', 'wb').write(bytes(50 << 20))")]).returncode, 0)
            text = rf"\nmemory limit: {self.slice}, [56]\d MB of 300 MB used, 50 MB of it by files in memory, "
            wait_until(lambda: re.search(text, self.run_wrapper(["--status"]).stdout), 15, "the kernel to count it, some seconds late")
            release.touch()
            self.wait_ok(keeper)

    def test_the_gate_of_logic_proof_goes_on_when_a_check_is_ended(self) -> None:
        """It runs once more, alone, and when it is ended again there is no answer."""
        home, large = self.tmp / "project", "bytearray(400 << 20)"
        home.mkdir()
        (home / "hog.py").write_text("import resource\nprint('own limit', resource.getrlimit(resource.RLIMIT_AS)[0], flush=True)\n"
                                     f"x = {large}\nprint('PASSED t::test_a')\n")
        (home / "logic.json").write_text(json.dumps({
            "covered": ["hog.py"], "compile": [["true"]],
            "tests": [{"command": ["sh", "-c", f"ulimit -v 900000; exec '{sys.executable}' hog.py"], "results": "pytest", "files": ["hog.py"]}],
            "rules": [{"id": "A-R1", "rule": "x", "source": "x", "allowed": "x", "refused": "x", "tests": ["test_a"]}],
            "faults": [{"id": "A-F1", "file": "hog.py", "find": "400", "replace": "401", "noticed_by": ["A-R1"]}]}))
        gate = DIST / "skills" / "logic-proof" / "scripts" / "logic_gate.py"
        check = [sys.executable, str(gate), "run", "--root", str(home)]
        env, ended = {**self.env, "LOGIC_TOOLS": str(self.tmp / "tools")}, "was ended for memory (exit code 137): the jobs in"
        run = subprocess.run(check, cwd=home, capture_output=True, text=True, env=env, timeout=GATE_WAIT)
        self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
        self.assertIn(f"{ended} {self.slice} share 300 MB", run.stdout)
        logs = [log.read_text() for log in (self.tmp / "tools").rglob("*tests-1.log")]
        self.assertEqual([(f"own limit {900000 * 1024}\n" in log, ended in log) for log in logs], [(True, True)] * 2, logs)
        once = f"try: open({str(self.tmp / 'once')!r}, 'x')\nexcept FileExistsError: pass\nelse: x = {large}"  # too much only the first time
        (home / "hog.py").write_text((home / "hog.py").read_text().replace(f"x = {large}", once))
        run = subprocess.run(check, cwd=home, capture_output=True, text=True, env=env, timeout=GATE_WAIT)
        self.assertIn("**Holds:** `A-R1`", run.stdout, run.stderr)
        self.assertIn("tests-1 was ended for memory: it runs once more, alone\n", run.stderr)

    def test_the_gate_of_logic_proof_tries_a_fault_again_when_another_job_was_ended_meanwhile(self) -> None:
        """A planted fault has to fail, so without that each job that is ended for memory would leave one that is not judged."""
        home, runs = self.tmp / "project", self.tmp / "runs"
        home.mkdir()
        other = ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--slice={self.slice}", *py("x = bytearray(400 << 20)")]
        (home / "pay.py").write_text("LIMIT = 1\n")
        (home / "check.py").write_text(
            "import subprocess, sys\nfrom pay import LIMIT\nif LIMIT == 1:\n    sys.exit(print('PASSED t::test_a'))\n"
            f"with open({str(runs)!r}, 'a+') as file:\n    print('x', file=file)\n    file.seek(0)\n    count = len(file.readlines())\n"
            f"if count <= int(sys.argv[1]):\n    assert subprocess.run({other!r}).returncode, 'the other job was not ended'\n"
            "    sys.exit(101)  # as cargo does when its compiler is gone: no test ran\n"
            "sys.exit(print('FAILED t::test_a - x') or 1)\n")
        gate = DIST / "skills" / "logic-proof" / "scripts" / "logic_gate.py"
        for disturbed, says in ((1, "1 of 1 noticed"), (2, f"0 of 1 noticed; `A-F1` not a test: {COMMAND}: a process in {self.slice} was ended for memory")):
            runs.unlink(missing_ok=True)
            (home / "logic.json").write_text(json.dumps({
                "covered": ["pay.py"], "compile": [["true"]],
                "tests": [{"command": [sys.executable, "check.py", str(disturbed)], "results": "pytest", "files": ["check.py"]}],
                "rules": [{"id": "A-R1", "rule": "x", "source": "x", "allowed": "x", "refused": "x", "tests": ["test_a"]}],
                "faults": [{"id": "A-F1", "file": "pay.py", "find": "1", "replace": "2", "noticed_by": ["A-R1"]}]}))
            run = subprocess.run([sys.executable, str(gate), "run", "--full", "--root", str(home)], cwd=home, capture_output=True, text=True,
                                 env={**self.env, "LOGIC_TOOLS": str(self.tmp / "tools")}, timeout=GATE_WAIT)
            self.assertIn(says, run.stdout, run.stderr)
            self.assertIn("A-F1-tests-1 failed while another job was ended for memory: it runs once more, alone\n", run.stderr)
            self.assertEqual(runs.read_text().count("x"), 2, run.stdout)

    def gate_that_sees(self, waited: float | None) -> str:
        """The gate of logic-proof, for which this is how much of the last minute work waited for a processor."""
        for name in ("logic-proof", "build-slot"):
            shutil.copytree(DIST / "skills" / name, self.tmp / "skills" / name, dirs_exist_ok=True)
        path = self.tmp / "skills" / "logic-proof" / "scripts" / "logic_gate.py"
        main = '\n\nif __name__ == "__main__":'
        text = (DIST / "skills" / "logic-proof" / "scripts" / "logic_gate.py").read_text()
        path.write_text(text.replace(main, f"\n\nwaited = lambda _: {waited}{main}"))
        return str(path)

    def test_the_gate_of_logic_proof_starts_one_more_check_only_while_the_slice_has_room(self) -> None:
        home, times = self.tmp / "project", self.tmp / "times"
        home.mkdir()
        times.mkdir()
        (home / "code.py").touch()
        for name in "ab":
            (home / f"{name}.py").write_text(f"import time\nbegan = time.time()\ntime.sleep(1)\nprint('PASSED t::test_{name}')\n"
                                             f"open({str(times / name)!r}, 'w').write(f'{{began}} {{time.time()}}')\n")
        (home / "logic.json").write_text(json.dumps({
            "covered": ["code.py"],
            "tests": [{"command": [sys.executable, f"{x}.py"], "results": "pytest", "files": [f"{x}.py"]} for x in "ab"],
            "rules": [{"id": "A-R1", "rule": "x", "source": "x", "allowed": "x", "refused": "x", "tests": ["test_a", "test_b"]}]}))
        for what, waited, start, env, at_once in (("in 300 MB", None, [], {}, False),  # and also when the gate is one of the jobs
                                                  ("inside a job", None, [sys.executable, str(SCRIPT), "--no-slot"], {}, False),
                                                  ("without a slice", None, [], {"SWE_JOBS_SLICE": ""}, True),
                                                  ("a busy processor", 90.0, [], {"SWE_JOBS_SLICE": ""}, False)):
            gate = [sys.executable, self.gate_that_sees(waited), "run", "--root", str(home)]
            run = subprocess.run([*start, *gate], cwd=home, capture_output=True, text=True, timeout=GATE_WAIT,
                                 env={**self.env, "LOGIC_TOOLS": str(self.tmp / "tools"), **env})
            self.assertIn("**Holds:** `A-R1`", run.stdout, run.stderr)
            (first, end), (second, _) = sorted([float(x) for x in (times / name).read_text().split()] for name in "ab")
            self.assertEqual(second < end, at_once, f"{what}: {first} to {end}, then {second}")

    def test_a_logic_check_that_is_stopped_starts_no_other_check(self) -> None:
        """Whether the others wait for memory or for a turn, or the signal comes while the first one is being started."""
        early = ("import os, runpy, signal, subprocess, sys, time\nstart, sys.argv = subprocess.Popen, sys.argv[1:]\n"
                 "def popen(command, *more, **how):\n    child = start(command, *more, **how)\n"
                 "    if 'sleeps.py' in command: os.kill(os.getpid(), signal.SIGTERM); time.sleep(0.5)\n    return child\n"
                 "subprocess.Popen = popen\nrunpy.run_path(sys.argv[0], run_name='__main__')")
        gate = self.gate_that_sees(None)
        for what, slice_, start, more in (("memory", self.slice, [], {}), ("turn", "", [], {}),
                                          ("start", "", ["-c", early], {"prepare": [{"command": [sys.executable, "sleeps.py", "0"], "inputs": ["sleeps.py"]}]})):
            with self.subTest(what):
                home, began = self.tmp / what, self.tmp / f"{what}-began"
                home.mkdir()
                began.mkdir()
                (home / "sleeps.py").write_text(f"import os, signal, sys, time\nopen(os.path.join({str(began)!r}, sys.argv[1]), 'w').write(str(os.getpid()))\n"
                                                f"signal.signal(signal.SIGTERM, signal.{'SIG_IGN' if what == 'turn' else 'SIG_DFL'})\ntime.sleep({2 * GATE_WAIT})\n")
                (home / "logic.json").write_text(json.dumps({
                    "covered": ["sleeps.py"], **more,
                    "tests": [{"command": [sys.executable, "sleeps.py", str(n)], "results": "pytest", "files": ["sleeps.py"]} for n in range(9)],
                    "rules": [{"id": "A-R1", "rule": "x", "source": "x", "allowed": "x", "refused": "x", "tests": ["time"]}]}))
                run = subprocess.Popen([sys.executable, *start, gate, "run", "--root", str(home)], cwd=home, text=True, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, env={**self.env, "SWE_JOBS_SLICE": slice_, "LOGIC_TOOLS": str(self.tmp / "tools")})
                self.procs.append(run)
                if what != "start":
                    most = 1 if what == "memory" else max(2, min(6, (os.cpu_count() or 2) // 2))
                    wait_until(lambda: len(list(began.iterdir())) >= most, GATE_WAIT, "the checks that may run")
                    time.sleep(0.5)
                    self.assertEqual(len(list(began.iterdir())), most)
                    run.send_signal(signal.SIGTERM)
                    if what == "turn":  # `timeout` sends two; here the checks ignore them, so the second comes while the gate still ends
                        time.sleep(0.3)
                        run.send_signal(signal.SIGTERM)
                try:
                    out, said = run.communicate(timeout=GATE_WAIT)
                except subprocess.TimeoutExpired:
                    run.kill()
                    for pid in began.iterdir():
                        if not self.gone(int(pid.read_text())):
                            os.kill(int(pid.read_text()), signal.SIGKILL)
                    self.fail(f"it goes on, and {len(list(began.iterdir()))} checks began")
                self.assertEqual((run.returncode, out), (143, ""), said)
                self.assertNotIn("Traceback", said)
                self.assertLessEqual(len(list(began.iterdir())), 1 if what == "start" else most, "one more started")
                for pid in began.iterdir():
                    wait_until(lambda pid=pid: not pid.read_text() or self.gone(int(pid.read_text())), what="the end of a check")

    SERVER = """
import os, signal, socket
port, path = os.environ.get("SCCACHE_SERVER_PORT"), os.environ.get("SCCACHE_SERVER_UDS", "")
place = socket.socket(socket.AF_INET if port else socket.AF_UNIX)
place.bind(("127.0.0.1", int(port)) if port else path.replace("\\\\x00", "\\0"))
place.listen()
signal.signal(signal.SIGUSR1, lambda *_: place.close())
with open(os.environ["STAND_IN_PIDS"], "a") as pids:
    pids.write(f"{os.getpid()}\\n")
while True:
    signal.pause()
"""

    def stand_in(self, address: dict[str, str]) -> None:
        """An sccache whose server is, like the real one, a process of that name without arguments that has a socket. SIGUSR1
        does to it what a stop does first: the socket is closed and the process still runs."""
        tools, self.pids = self.tmp / "tools", self.tmp / "server.pids"
        tools.mkdir(exist_ok=True)
        self.pids.write_text("")
        (tools / "server.py").write_text(self.SERVER)
        self.server_command = ["bash", "-c", f"export PYTHONHOME='{sys.base_prefix}' STAND_IN_PIDS='{self.pids}'; "
                               f"exec -a sccache '{os.path.realpath(sys.executable)}' <'{tools}/server.py'"]
        (tools / "sccache").write_text(
            "#!/bin/bash\n[ \"$1\" = --start-server ] || exit 9\n"
            f"lines=$(wc -l <'{self.pids}')\nsetsid {shlex.join(self.server_command)} >/dev/null 2>&1 &\n"
            f"for i in $(seq 100); do [ $(wc -l <'{self.pids}') -gt $lines ] && exit 0; sleep 0.05; done\nexit 2\n")
        (tools / "sccache").chmod(0o755)
        for name in ("SCCACHE_SERVER_PORT", "SCCACHE_SERVER_UDS"):
            self.env.pop(name, None)
        self.env.update(PATH=f"{tools}{os.pathsep}{os.environ['PATH']}", RUSTC_WRAPPER="sccache", **address)

    def servers(self) -> list[int]:
        found = [int(x) for x in self.pids.read_text().split()] if self.pids else []
        self.stand_ins |= set(found)
        return found

    def tearDown(self) -> None:
        self.servers()
        for pid in self.stand_ins:
            if not self.gone(pid):
                os.kill(pid, signal.SIGKILL)
        super().tearDown()

    def addresses(self) -> list[dict[str, str]]:
        """A free port, a socket in a folder and one without a file; never sccache's own port, where the user has a server."""
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        return [{"SCCACHE_SERVER_PORT": str(port)}, {"SCCACHE_SERVER_UDS": str(self.tmp / "socket")},
                {"SCCACHE_SERVER_UDS": f"\\x00{self.tmp.name}"}]

    def test_the_sccache_server_gets_a_scope_of_its_own(self) -> None:
        self.stand_in(self.addresses()[0])
        del self.env["RUSTC_WRAPPER"]
        self.assertEqual(self.run_wrapper(py("pass")).returncode, 0)
        self.assertEqual(self.servers(), [], "Cargo does not use sccache here")
        (self.tmp / "cargo").mkdir()
        (self.tmp / "cargo" / "config.toml").write_text('[build]\nrustc-wrapper = "sccache"\n')
        self.assertEqual(self.run_wrapper(self.hog()).returncode, 137)
        server, = self.servers()
        self.assertFalse(self.gone(server), "the server ended with the job")
        self.assertIn(self.slice, Path(f"/proc/{server}/cgroup").read_text())
        self.assertLess(int(Path(f"/proc/{server}/oom_score_adj").read_text()), int(json.loads(self.run_wrapper(py(FACTS)).stdout)["oom"]),
                        "it goes before a job of the same size")
        self.assertTrue(self.slot_free(), "the server holds the slot")
        self.assertEqual(self.run_wrapper(py("pass"), RUSTC_WRAPPER="").stderr, "")
        self.assertEqual(self.servers(), [server], "one server is enough")

    def test_an_sccache_server_that_runs_already_is_used(self) -> None:
        """One that somebody started by hand is named, because it has no memory limit; a service in the slice is not."""
        for address in self.addresses():
            for service in (False, True):
                with self.subTest(service=service, **address):
                    self.stand_in(address)
                    (self.tmp / "socket").unlink(missing_ok=True)
                    if service:
                        name, value = next(iter(address.items()))
                        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit=sccache-{self.tmp.name}",
                                        f"--slice={self.slice}", f"--setenv={name}={value}", *self.server_command],
                                       check=True, timeout=WAIT)
                        wait_until(self.servers, what="the service")
                    else:
                        subprocess.run([str(self.tmp / "tools" / "sccache"), "--start-server"], env=self.env, check=True, timeout=WAIT)
                    server, = self.servers()
                    result = self.run_wrapper(py("pass"))
                    self.assertEqual(result.returncode, 0, result.stderr)
                    outside = "" if service else f"{COMMAND}: the sccache server (pid {server}) runs outside {self.slice}, "
                    self.assertEqual(result.stderr[:len(outside) or None], outside)
                    self.assertEqual(self.servers(), [server], "it started a second server")
                    os.kill(server, signal.SIGKILL)
                    wait_until(lambda: self.gone(server), what="the server to end")

    def test_an_sccache_server_that_is_stopping_does_not_count(self) -> None:
        for address in self.addresses():
            with self.subTest(**address):
                self.stand_in(address)
                subprocess.run([str(self.tmp / "tools" / "sccache"), "--start-server"], env=self.env, check=True, timeout=WAIT)
                stopping, = self.servers()
                open_before = len(os.listdir(f"/proc/{stopping}/fd"))
                os.kill(stopping, signal.SIGUSR1)
                wait_until(lambda: len(os.listdir(f"/proc/{stopping}/fd")) == open_before - 1, what="its socket to be closed")
                (self.tmp / "socket").unlink(missing_ok=True)
                result = self.run_wrapper(py("pass"))
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                self.assertFalse(self.gone(stopping), "the test needs both at the same time")
                self.assertEqual(len(self.servers()), 2, "a server that takes no connections any more was counted")
                self.assertIn(self.slice, Path(f"/proc/{self.servers()[1]}/cgroup").read_text())

    def first_server(self, **env: str) -> dict[str, str]:
        """The environment that the sccache server gets from the first build. The user of this machine may have a server on
        the shared port: the command does not see it here, so the test neither finds nor touches it."""
        tools, seen = self.tmp / "tools", self.tmp / "seen"
        tools.mkdir(exist_ok=True)
        (tools / "sccache").write_text(f'#!/bin/sh\n[ "$1" = --start-server ] && env -0 >"{seen}"\n')
        (tools / "sccache").chmod(0o755)
        alone = ("import pathlib, runpy, sys\nread = pathlib.Path.read_text\n"
                 "pathlib.Path.read_text = lambda path, **how: '' if '/proc/net/' in str(path) else read(path, **how)\n"
                 "sys.argv.pop(0)\nrunpy.run_path(sys.argv[0], run_name='__main__')")
        env = {**self.env, "PATH": f"{tools}{os.pathsep}{self.env['PATH']}", "RUSTC_WRAPPER": "sccache", **env}
        run = subprocess.run([sys.executable, "-c", alone, str(SCRIPT), "--no-slot", *py("pass")], env=env, cwd=DISK,
                             capture_output=True, text=True, timeout=WAIT)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        return dict(x.split("=", 1) for x in seen.read_text().split("\0") if x)

    # a job that keeps everything to itself, as a test with a home of its own does
    OWN = {"HOME": "/job/home", "XDG_CACHE_HOME": "/job/cache", "XDG_CONFIG_HOME": "/job/config", "TMPDIR": "/job/tmp",
           "SCCACHE_CONF": "/job/sccache.toml", "SCCACHE_DIR": "/job/store", "SCCACHE_CACHE_SIZE": "1G", "SCCACHE_DIRECT": "true",
           "SCCACHE_LOCAL_RW_MODE": "READ_ONLY"}

    def test_the_sccache_server_of_all_builds_keeps_the_store_of_the_user(self) -> None:
        import pwd
        home = {"HOME": pwd.getpwuid(os.getuid()).pw_dir}
        for port in ({}, {"SCCACHE_SERVER_PORT": ""}, {"SCCACHE_SERVER_PORT": "4226"}):  # three ways to say its own port
            with self.subTest(**port):
                server = self.first_server(**self.OWN, **port)
                self.assertEqual({name: server[name] for name in self.OWN if name in server}, home)

    def test_an_sccache_server_of_its_own_keeps_the_environment_of_its_job(self) -> None:
        for own in ({"SCCACHE_SERVER_PORT": "4227"}, {"SCCACHE_SERVER_UDS": "/job/socket"}):
            with self.subTest(**own):
                server = self.first_server(**self.OWN, **own)
                self.assertEqual({name: server.get(name) for name in {**self.OWN, **own}}, {**self.OWN, **own})

    def test_the_sccache_server_has_a_lower_mark_than_every_job(self) -> None:
        """Whoever started it: that is only the first of all who use it."""
        tools, seen = self.tmp / "tools", self.tmp / "seen"
        tools.mkdir()
        (tools / "sccache").write_text(f'#!/bin/sh\ncat "{self.tmp}/mark" >"{seen}"\n')
        (tools / "sccache").chmod(0o755)
        env = {"PATH": f"{tools}{os.pathsep}{self.env['PATH']}", "RUSTC_WRAPPER": "sccache", **self.addresses()[0]}
        for starter, mark in ((0, "0"), (200, "200"), (300, "200"), (1000, "200")):
            self.mark(starter, **env)
            self.assertEqual(seen.read_text().strip(), mark, starter)
            seen.unlink()

    def test_the_sccache_server_of_all_builds_never_ends_by_itself(self) -> None:
        """When it did, the next compile of a job that still ran started one with the environment of that job."""
        for job in ({}, {"SCCACHE_IDLE_TIMEOUT": "30"}):
            its_own = job.get("SCCACHE_IDLE_TIMEOUT")
            for place, expected in (({}, "0"), ({"SCCACHE_SERVER_PORT": "4226"}, "0"),
                                    ({"SCCACHE_SERVER_PORT": "4227"}, its_own), ({"SCCACHE_SERVER_UDS": "/job/socket"}, its_own)):
                with self.subTest(**job, **place):
                    self.assertEqual(self.first_server(**job, **place).get("SCCACHE_IDLE_TIMEOUT"), expected)


class BuildTest(unittest.TestCase):
    def test_build_keeps_line_endings(self) -> None:
        """A Windows checkout has CRLF files; the build must not turn them into CR CR LF (it broke the script)."""
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import build as build_module
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.py"
            path.write_bytes(b"x = 1 + \\\r\n    2  # @PLUGIN@\r\nprint(x)\n")
            build_module.substitute(path, {"@PLUGIN@": "acme"})
            self.assertEqual(path.read_bytes(), b"x = 1 + \\\r\n    2  # acme\r\nprint(x)\n")
        compile(SCRIPT.read_bytes(), str(SCRIPT), "exec")


class InstallTest(unittest.TestCase):
    """scripts/install.py puts the command in a bin directory of a temporary home; never the real one."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="build-slot-install-"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        own = ("BUILD_SLOT", "SWE_BUILD_SLOT", "PLUGIN_", "BIN_DIR")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(own)}
        self.env.update(PLUGIN_HOME=str(self.home), SWE_BUILD_SLOT_DIR=str(self.tmp / "queue"), GOENV="off",
                        SWE_CONFIG=str(self.tmp / "config.json"), SWE_JOBS_SLICE="")
        self.bin = self.home / ".local" / "bin"
        self.files = [f"{COMMAND}.cmd", f"{COMMAND}.py"] if WINDOWS else [COMMAND]
        if (DIST / "skills" / "github" / "scripts" / "work.py").exists():  # the installer's second command
            self.files += [f"{NAME}-work.cmd", f"{NAME}-work.py"] if WINDOWS else [f"{NAME}-work"]
        self.files += [] if WINDOWS else [f"{NAME}-logic-gate"]  # it runs on Linux and macOS

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def installer(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(INSTALLER), *args], env={**self.env, **env}, cwd=self.tmp,
                              capture_output=True, text=True, timeout=120)

    def test_install_status_reinstall_and_uninstall(self) -> None:
        result = self.installer("install", "--bin-only")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(sorted(p.name for p in self.bin.iterdir()), sorted(self.files))
        if not WINDOWS:
            self.assertTrue(os.access(self.bin / COMMAND, os.X_OK))
        self.assertIn("is not on PATH", result.stdout)
        self.assertIn("SetEnvironmentVariable" if WINDOWS else "fish_add_path", result.stdout)
        self.assertIn(f"{COMMAND:15} installed", self.installer("status", "--bin-only").stdout)
        self.assertEqual(self.installer("install", "--bin-only").returncode, 0, "a reinstall replaces its own files")
        result = self.installer("uninstall", "--bin-only")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(list(self.bin.iterdir()), [])
        self.assertIn("not installed", self.installer("status", "--bin-only").stdout)

    def test_dry_run_writes_nothing(self) -> None:
        result = self.installer("install", "--bin-only", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("would write", result.stdout)
        self.assertFalse(self.bin.exists())
        self.installer("install", "--bin-only")
        self.assertIn("would remove", self.installer("uninstall", "--bin-only", "--dry-run").stdout)
        self.assertEqual(sorted(p.name for p in self.bin.iterdir()), sorted(self.files))

    def test_the_work_command_starts_the_script_of_the_build(self) -> None:
        """With a stand-in for the script, in a copy of the build; the launcher has a Windows form too."""
        build = self.tmp.resolve() / "a build"  # Windows: the long form of a short folder name, as the installer has it
        shutil.copytree(DIST, build)
        script = build / "skills" / "github" / "scripts" / "work.py"
        script.write_text("import os, sys; print('|'.join(sys.argv[1:]), os.path.dirname(__file__)); sys.exit(3)\n")
        run = subprocess.run([sys.executable, str(build / "scripts" / "install.py"), "install", "--bin-only"], env=self.env,
                             cwd=self.tmp, capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        command = str(self.bin / (f"{NAME}-work" + (".cmd" if WINDOWS else "")))
        result = subprocess.run([command, "start", "a b"], cwd=self.home, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual((result.returncode, result.stdout.strip()), (3, f"start|a b {script.parent}"), result.stderr)
        script.unlink()
        result = subprocess.run([command, "start"], cwd=self.home, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1, result.stderr)
        self.assertIn("the source folder was moved or deleted; install the skills again", result.stderr)

    def test_never_overwrites_a_file_it_did_not_write(self) -> None:
        self.bin.mkdir(parents=True)
        foreign = self.bin / self.files[0]
        foreign.write_text("someone else's command\n")
        result = self.installer("install", "--bin-only")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("did not write", result.stdout)
        self.assertEqual(foreign.read_text(), "someone else's command\n")
        self.assertEqual(self.installer("uninstall", "--bin-only").returncode, 0)
        self.assertEqual(foreign.read_text(), "someone else's command\n")

    def test_no_warning_when_on_path_and_project_scope_installs_no_command(self) -> None:
        path = str(self.bin) + os.pathsep + self.env.get("PATH", "")
        result = self.installer("install", "--bin-only", PATH=path)
        self.assertNotIn("not on PATH", result.stdout)
        other = self.tmp / "project"
        other.mkdir()
        self.installer("uninstall", "--bin-only")
        result = self.installer("install", "--agent", "hermes", "--plugin", "no", "--scope", "project",
                                "--project-dir", str(other))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(list(self.bin.iterdir()), [], "a project install must not write the user's bin directory")

    def test_installed_command_runs_from_another_directory(self) -> None:
        bin_dir = self.tmp / "my bin"
        result = self.installer("install", "--bin-only", "--bin-dir", str(bin_dir))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        work = self.tmp / "some project"
        work.mkdir()
        code = ("import os, sys; open('out.txt', 'w').write('|'.join(sys.argv[1:]) + '|' + os.environ['CARGO_BUILD_JOBS'])"
                "; sys.exit(5)")
        command = [sys.executable, "-c", code, "a b", "c(d)", "e=f"]
        path = str(bin_dir) + os.pathsep + self.env.get("PATH", "")
        found = shutil.which(COMMAND, path=str(bin_dir))
        self.assertIsNotNone(found)
        if WINDOWS:
            self.assertTrue(found.lower().endswith(".cmd"), found)
            runs = [[found] + command, ["cmd", "/d", "/c", COMMAND] + command]
        else:
            runs = [[COMMAND] + command]
        for argv in runs:
            (work / "out.txt").unlink(missing_ok=True)
            result = subprocess.run(argv, cwd=work, env={**self.env, "PATH": path}, capture_output=True, text=True,
                                    timeout=60)
            self.assertEqual(result.returncode, 5, f"{argv[:4]}: {result.stdout}{result.stderr}")
            self.assertEqual((work / "out.txt").read_text(), "a b|c(d)|e=f|6")
        status = subprocess.run((runs[0][:1]) + ["--status"], cwd=work, env={**self.env, "PATH": path},
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("2 slots", status.stdout)

    @unittest.skipUnless(shutil.which("make") and not WINDOWS, "make is not installed")
    def test_make_passes_bin_dir_only_when_given(self) -> None:
        given = subprocess.run(["make", "-n", "-C", str(ROOT), "install", "BIN_DIR=/x/y"], capture_output=True,
                               text=True, env=self.env)
        self.assertIn('--bin-dir "/x/y"', given.stdout)
        default = subprocess.run(["make", "-n", "-C", str(ROOT), "install"], capture_output=True, text=True,
                                 env=self.env)
        self.assertNotIn("--bin-dir", default.stdout)


if __name__ == "__main__":
    unittest.main()
