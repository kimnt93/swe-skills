#!/usr/bin/env python3
"""Tests of the logic gate as its installed command, `run` and `run --there`, with the real build-slot command. Linux only, standard library only.

    python3 tests/logic_there_test.py [-j JOBS] [part of a test's name]...

The gate's own --self-test tries --there with a stand-in for that command. Here only ssh is one (build_there_test.py has it), so
these tests show what the two make together: what is cleared, what a job may take, how it ends. The checks themselves are the
stand-ins of the self-test.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import build_there_test as there

GATE_WAIT = 240.0  # a run of the whole gate, also while the disk is busy; shorter than the sleeps that a run is ended in


class LogicThereTest(there.ThereTest):
    gate: object  # the module
    installed: Path  # the command

    def setUp(self) -> None:
        super().setUp()
        case = self.gate.Case("there", 0)
        self.gate_env = case.lay(self.tmp / "lay")
        shutil.copytree(self.tmp / "lay" / "project", self.root, dirs_exist_ok=True)
        tools, programs = self.gate_env["LOGIC_TOOLS"], self.tmp / "lay" / "bin"
        for computer in (self.a, self.b):  # there it finds the same stand-ins, but not the command that sent it
            computer.update(path=[str(programs)], env={"LOGIC_TOOLS": tools})
        self.know(self.a)
        other = json.dumps({"BEAT": 0.3, "AGAIN": 0.3, "HOST": "caller"})
        slot = programs / self.gate.SLOT
        slot.write_text(f"#!/bin/sh\nexec {shlex.join([sys.executable, '-c', there.LAUNCH, str(self.script), other])} \"$@\"\n")
        slot.chmod(0o755)
        self.env.update(LOGIC_TOOLS=tools, PATH=f"{programs}:{self.env['PATH']}")
        self.words = [str(self.installed), "run", "--base", "HEAD", "--seed", "7"]
        self.save()

    def save(self) -> None:
        """Commits the project with its saved answers."""
        done = subprocess.run([self.words[0], "save"], cwd=self.root, env=self.env, capture_output=True, text=True, timeout=GATE_WAIT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.commit(self.root)

    def commit(self, root: Path) -> None:
        self.git("add", "-A", root=root)
        self.git("commit", "-qm", "x", "--allow-empty", root=root)

    def check(self, *words: str, root: Path | None = None, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run([*self.words, *words], cwd=root or self.root, env={**self.env, **env}, capture_output=True, text=True,
                              timeout=GATE_WAIT)

    def work(self, number: int = 1) -> Path:
        """The folder over there with the gate's own copy."""
        return self.tmp / "a" / self.copy(number) / ".swe-logic"

    def only_tests(self, count: int, text: str) -> None:
        """A project with one rule and nothing but suites of this Python text."""
        shutil.rmtree(self.root / "lean")
        names = [f"t{n}.py" for n in range(count)]
        for name in names:
            (self.root / name).write_text(f"{text}\nprint('PASSED {name}::test_a')\n")
        (self.root / "logic.json").write_text(json.dumps({
            "covered": ["code_.py"], "tests": [{"command": ["python3", name], "results": "pytest", "files": [name]} for name in names],
            "rules": [{"id": "A-R1", "rule": "x", "source": "x", "allowed": "x", "refused": "x", "tests": ["test_a"]}]}))
        self.commit(self.root)

    def test_the_report_is_the_same_here_and_there(self) -> None:
        for _ in range(2500):  # so that their names take more than one argument
            (self.root / f"{secrets.token_hex(40)}.txt").touch()
        self.commit(self.root)
        for change in ("", "plus uncommitted changes"):
            with self.subTest(change=change):
                if change:
                    (self.root / "new.txt").write_text("x")
                here, far = self.check("--full"), self.check("--full", "--there", "--again")
                self.assertEqual(here.returncode, 0, here.stdout + here.stderr)
                self.assertEqual(self.gate.same_there(here, far), [])
                self.assertIn(f"{change}: exit 0", far.stdout)
                self.assertNotIn("--- ", far.stderr, "the log of a check that had to fail")
                passed = self.check("--full")  # what ran there counts here, too
                self.assertRegex(passed.stdout, rf"{change}: exit 0, .* on another computer; .*; it ran at .* and nothing ran again\n$")
                self.assertEqual(passed.returncode, 0)
        self.assertRegex(far.stderr, r"runs on a, place 1 of 2; sent \d+ of")

    def test_the_next_worktree_finds_nothing_of_the_one_before(self) -> None:
        self.assertEqual(self.check("--there").returncode, 0)
        left = next(self.work().glob("*/tree")) / "left"
        left.touch()
        self.assertEqual(self.check("--there").returncode, 0)
        self.assertTrue(left.exists(), "the same worktree has to build all again")
        other = self.worktree("two")
        shutil.copytree(self.tmp / "lay" / "project", other, dirs_exist_ok=True)
        shutil.copytree(self.root / "saved", other / "saved")
        self.commit(other)
        run = self.check("--there", root=other)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertSays(run, "another worktree had the copy on a")
        self.assertTrue(next(self.work().glob("*/tree")))
        self.assertFalse(left.exists())
        self.assertEqual({path.name for path in (self.tmp / "a").iterdir()} - {self.gate.APPLE}, {"builds"}, "it left something at home")

    def test_neighbours_go_along_and_the_report_is_the_same(self) -> None:
        """Also those of a neighbour, also with a file in one that is never sent, and with changes that are not committed."""
        library, far = self.worktree("library", "some-org/library"), self.worktree("far", "some-org/far")
        (library / "go.mod").write_text(f"module x\nreplace far => ../{far.name}\n")
        (library / ".env").write_text("not-a-real-secret\n")
        for root in (library, far):
            self.commit(root)
        (self.root / "package.json").write_text(json.dumps({"dependencies": {"x": f"file:../{library.name}"}}))
        tests = self.root / "t.py"
        tests.write_text(f"import pathlib\nassert [pathlib.Path('..', x, 'a.txt').read_text() for x in ('{library.name}', '{far.name}', "
                         f"'thing-{self.mark}')] == ['one\\n'] * 3\nassert not pathlib.Path('../{library.name}/.env').exists()\n"
                         + tests.read_text())
        self.commit(self.root)
        for change in ("", " plus uncommitted changes"):
            with self.subTest(change=change):
                if change:
                    (far / "new.txt").write_text("x")
                here, far_away = self.check("--full"), self.check("--full", "--there", "--again")
                self.assertEqual(here.returncode, 0, here.stdout + here.stderr)
                self.assertEqual(self.gate.same_there(here, far_away), [])
                self.assertRegex(far_away.stdout, rf"\n- \*\*Neighbours:\*\* `library-{self.mark}` at [0-9a-f]{{40}}, "
                                                  rf"`far-{self.mark}` at [0-9a-f]{{40}}{change}\n")
        left = next(self.work().glob("*/beside/*")) / "left"
        left.touch()
        self.assertEqual(self.check("--there").returncode, 0)
        self.assertTrue(left.exists(), "the same worktree has to build all again")

    def gate_that_sees(self, waited: float | None) -> Path:
        """The gate, for which this is how much of the last minute work waited for a processor, here and there."""
        skills = Path(self.gate.__file__).parents[2]
        for name in ("logic-proof", "build-slot"):
            shutil.copytree(skills / name, self.tmp / "skills" / name, dirs_exist_ok=True)
        path = self.tmp / "skills" / "logic-proof" / "scripts" / "logic_gate.py"
        main = '\n\nif __name__ == "__main__":'
        path.write_text(Path(self.gate.__file__).read_text().replace(main, f"\n\nwaited = lambda _: {waited}{main}"))
        return path

    def test_a_program_that_is_missing_there(self) -> None:
        """The check runs here and says so, before any check ran there; missing here too, that is said here."""
        self.only_tests(1, "")
        manifest = json.loads((self.root / "logic.json").read_text())
        manifest["tests"][0]["command"] = ["env", "A=1", "only-here", "t0.py"]
        (self.root / "logic.json").write_text(json.dumps(manifest))
        self.commit(self.root)
        only = self.tmp / "only" / "only-here"
        only.parent.mkdir()
        only.write_text('#!/bin/sh\nexec python3 "$@"\n')
        only.chmod(0o755)
        run = self.check("--there", PATH=f"{only.parent}:{self.env['PATH']}")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertNotIn("another computer", run.stdout)
        self.assertRegex(run.stderr, r"(?m)^logic_gate: `only-here` is not installed there$(\n.*)*\nthe check runs here$")
        self.assertFalse(self.work().exists(), "a check ran there")
        run = self.check("--there")
        self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
        self.assertNotIn("another computer", run.stdout)
        self.assertRegex(run.stderr, r"(?m)^logic_gate: the test test_a did not run there: env: .*(\n.*)*\nthe check runs here$")

    def test_a_test_that_is_skipped_there(self) -> None:
        """The check runs here and says why, before any planted fault ran there; it waits for no other suite, and ends it."""
        self.words = [sys.executable, str(self.gate_that_sees(None)), *self.words[-5:]]  # both suites start, however busy this computer is
        nap = self.nap()
        self.only_tests(2, "")
        (self.root / "code_.py").write_text("LIMIT = 1\n")
        (self.root / "t0.py").write_text(  # asked first; without the variable it does not end in time
            f"import os, subprocess\nif 'PAGE' not in os.environ:\n    subprocess.run(['sleep', '{nap}'], start_new_session=True)\n"
            "print('PASSED t0.py::test_b')\n")
        (self.root / "t1.py").write_text(
            f"import os, subprocess, sys, time\nfrom code_ import LIMIT\nuntil = time.time() + 60\n"
            f"while 'PAGE' not in os.environ and subprocess.run(['pgrep', '-f', '^sleep {nap}$'], stdout=-3).returncode and time.time() < until:\n"
            "    time.sleep(0.1)\nif not os.environ.get('PAGE'):\n    sys.exit(print('SKIPPED [1] t1.py:3: no browser'))\n"
            "print('PASSED' if LIMIT == 1 else 'FAILED', 't1.py::test_a')\nsys.exit(LIMIT == 2)\n")
        manifest = json.loads((self.root / "logic.json").read_text())
        manifest["compile"] = [["true"]]
        manifest["rules"].append({**manifest["rules"][0], "id": "A-R2", "tests": ["test_b"]})
        manifest["faults"] = [{"id": "A-F1", "file": "code_.py", "find": "1", "replace": "2", "noticed_by": ["A-R1"]}]
        (self.root / "logic.json").write_text(json.dumps(manifest))
        self.commit(self.root)
        for page, code, said in (("1", 0, "1 of 1 noticed"), ("", 2, "`A-R1` property: the test test_a did not run: SKIPPED [1] t1.py:3: no browser")):
            with self.subTest(page=page):
                run, here = self.check("--full", "--there", "--again", PAGE=page), self.check("--full", "--again", PAGE=page)
                self.assertEqual((run.returncode, here.returncode), (code, code), run.stdout + run.stderr)
                self.assertIn(said, run.stdout)
                self.assertEqual(self.gate.same_there(here, run, True), [])
                self.assertRegex(run.stderr, r"(?m)^logic_gate: the test test_a did not run there: SKIPPED \[1\] t1\.py:3: no browser$"
                                             r"(\n.*)*\nthe check runs here$")
                self.assertEqual(run.stderr.count("logic_gate: "), 1, run.stderr)
                self.assertEqual(self.alive(nap), 0)
                logs = [path.name for path in self.work().glob("*/logs/*.log")]
                self.assertTrue(logs and not [name for name in logs if "fault" in name], logs)

    def test_as_many_checks_at_once_as_the_job_has_room_for(self) -> None:
        self.only_tests(6, "import os, time\nlog = open(os.path.expanduser('~/times'), 'a')\n"
                           "print(time.time(), 1, file=log, flush=True)\ntime.sleep(0.7)\nprint(time.time(), -1, file=log, flush=True)")
        limits = [([], None, 3), ([], 90.0, 1)] + ([([*there.SCOPE, "--property=MemoryMax=5G", "--"], None, 2)] if there.HAS_SYSTEMD else [])
        for limit, waited, most in limits:
            with self.subTest(limit=limit, waited=waited):
                self.words = [sys.executable, str(self.gate_that_sees(waited)), *self.words[-5:]]
                self.know({**self.a, "jobs": 3, "limit": limit})
                times = self.tmp / "a" / "times"
                times.unlink(missing_ok=True)
                run = self.check("--there")
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                now = found = 0
                for _, step in sorted((float(when), int(step)) for when, step in map(str.split, times.read_text().splitlines())):
                    now += step
                    found = max(found, now)
                self.assertEqual(found, most)

    def test_a_time_limit_does_not_count_what_other_work_takes(self) -> None:
        """Six busy programs of somebody else on the one processor that the suite may use: on the clock it takes more than its limit."""
        pin = f"import os, time\nos.sched_setaffinity(0, {{{secrets.choice(sorted(os.sched_getaffinity(0)))}}})\n"
        self.only_tests(1, f"{pin}at = time.time()\nwhile time.process_time() < 1:\n    pass\nprint('it took', time.time() - at)")
        manifest = json.loads((self.root / "logic.json").read_text())
        manifest["tests"][0]["timeout"] = 5
        (self.root / "logic.json").write_text(json.dumps(manifest))
        self.commit(self.root)
        self.know({**self.a, "limit": []})  # no control group of its own: the kernel would give that as much as all six
        self.procs += [subprocess.Popen([sys.executable, "-c", f"{pin}while True:\n    pass"], start_new_session=True) for _ in range(6)]
        run = self.check("--there")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("on another computer", run.stdout)
        log = next(self.work().glob("*/logs/*tests-1.log")).read_text()
        self.assertGreater(float(log.partition("it took ")[2].split()[0]), 5, "nobody held it back")

    def test_a_job_that_is_ended_for_memory_is_said(self) -> None:
        if not there.HAS_SYSTEMD:
            self.skipTest("no systemd for this user")
        self.only_tests(1, "x = bytearray(400 << 20)")
        self.know({**self.a, "limit": [*there.SCOPE, "--property=MemoryMax=200M", "--property=MemorySwapMax=0", "--"]})
        run = self.check("--there")
        self.assertEqual((run.returncode, run.stdout), (2, ""), run.stderr)
        self.assertSays(run, "it was ended for memory there, or killed: run it without --there")

    def test_an_end_here_ends_the_checks_there(self) -> None:
        for signum, code in ((signal.SIGTERM, 143), (signal.SIGHUP, 129)):
            with self.subTest(signum=signum):
                nap = self.nap()
                self.only_tests(1, f"import subprocess\nsubprocess.run(['sleep', '{nap}'])") if signum == signal.SIGTERM else \
                    self.rewrite(nap)
                with open(self.tmp / "log", "w") as log:
                    proc = subprocess.Popen([*self.words, "--there"], cwd=self.root, env=self.env, stdout=log, stderr=log)
                self.procs.append(proc)
                there.wait_until(lambda: self.alive(nap) == 1, GATE_WAIT, "the check")
                proc.send_signal(signum)
                self.assertEqual(proc.wait(GATE_WAIT), code, (self.tmp / "log").read_text())
                self.assertEqual(self.alive(nap), 0)

    def test_a_planted_fault_that_is_noticed_ends_its_other_test(self) -> None:
        """Here and there, with what that test started, and the report is the same."""
        nap = self.nap()
        self.only_tests(1, "")
        (self.root / "code_.py").write_text("LIMIT = 1\n")
        (self.root / "t0.py").write_text(
            f"import subprocess, sys, time\nfrom code_ import LIMIT\nname, until = sys.argv[-1], time.time() + 30\n"
            f"if LIMIT == 2 and name == 'test_a':\n    subprocess.run(['sleep', '{nap}'], start_new_session=True)\n"
            f"while LIMIT == 2 and subprocess.run(['pgrep', '-f', '^sleep {nap}$'], stdout=-3).returncode and time.time() < until:\n    time.sleep(0.1)\n"
            "for test in ('test_a', 'test_b') if name[:5] != 'test_' else (name,):\n"
            "    print('FAILED' if LIMIT == 2 and test == 'test_b' else 'PASSED', f't0.py::{test}')\nsys.exit(LIMIT == 2 and name == 'test_b')\n")
        manifest = json.loads((self.root / "logic.json").read_text())
        manifest["compile"], manifest["tests"][0]["only"] = [["true"]], ["{test}"]
        manifest["rules"][0]["tests"] = ["test_a", "test_b"]
        manifest["faults"] = [{"id": "A-F1", "file": "code_.py", "find": "1", "replace": "2", "noticed_by": ["A-R1"]}]
        (self.root / "logic.json").write_text(json.dumps(manifest))
        self.commit(self.root)
        self.know({**self.a, "jobs": 3, "limit": []})
        runs = []
        for words in ((), ("--there",)):
            with self.subTest(words=words):
                for memory in self.tmp.rglob("noticed.json"):
                    memory.unlink()
                runs.append(self.check("--full", "--again", *words))
                self.assertIn("1 of 1 noticed\n", runs[-1].stdout, runs[-1].stderr)
                self.assertEqual(self.alive(nap), 0)
        self.assertEqual(self.gate.same_there(*runs), [])

    def rewrite(self, nap: str) -> None:
        path = self.root / "t0.py"
        path.write_text(re.sub(r"'300\.\d+'", f"'{nap}'", path.read_text()))

    def test_it_does_not_go_to_a_full_computer_while_a_build_can_run_here(self) -> None:
        self.hosts["host-a"]["pressure"] = {"cpu": 63}
        self.know(self.a)
        run = self.check("--there")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertNotIn("another computer", run.stdout)
        self.assertRegex(run.stderr, r"(?m)^\S+-build-slot: work waited for a processor 63% of the last minute on a, and a slot is free here: "
                                     r"the check runs here$")
        self.assertNotIn("runs on a", run.stderr)

    def test_without_a_list_it_runs_here_and_takes_no_slot(self) -> None:
        (self.tmp / "config.json").write_text("{}")
        queue = {"SWE_BUILD_SLOT_MAX": "1", "SWE_BUILD_SLOT_TIMEOUT": "1"}
        holder = subprocess.Popen([sys.executable, str(self.script), "sh", "-c", "echo up; sleep 60"], env={**self.env, **queue},
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.procs.append(holder)
        self.assertEqual(holder.stdout.readline(), b"up\n")
        run, here = self.check("--there", **queue), self.check(**queue)
        holder.terminate()
        holder.communicate(timeout=there.WAIT)
        self.assertEqual((run.returncode, here.returncode), (0, 0), run.stdout + run.stderr)
        self.assertNotIn("another computer", run.stdout)
        first, *rest = run.stderr.splitlines()
        self.assertRegex(first, r"^\S+-build-slot: no list of other computers \(.*\): the check runs here$")
        self.assertEqual(sorted(rest), sorted(here.stderr.splitlines()))


for inherited in dir(there.ThereTest):  # only its helpers are wanted here
    if inherited.startswith("test_"):
        setattr(LogicThereTest, inherited, None)


def main() -> int:
    given = there.options(__doc__).parse_args()
    if sys.platform != "linux":
        print("logic_there_test: skipped, the other computers run Linux")
        return 0
    LogicThereTest.script = there.build()
    path = LogicThereTest.script.parents[2] / "logic-proof" / "scripts" / "logic_gate.py"
    spec = importlib.util.spec_from_file_location("logic_gate", path)
    LogicThereTest.gate = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(LogicThereTest.gate)
    with tempfile.TemporaryDirectory(prefix="logic-there-") as home:
        subprocess.run([sys.executable, str(path.parents[3] / "scripts" / "install.py"), "install", "--bin-only", "--bin-dir", f"{home}/bin"],
                       env={**os.environ, "PLUGIN_HOME": home}, check=True, stdout=subprocess.DEVNULL)
        LogicThereTest.installed = Path(home, "bin", LogicThereTest.gate.SLOT.replace("build-slot", "logic-gate"))
        return there.run_all(LogicThereTest, given.names, given.jobs)


if __name__ == "__main__":
    sys.dont_write_bytecode = True  # dist/ holds what the build made, and no more
    sys.exit(main())
