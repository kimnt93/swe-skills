#!/usr/bin/env python3
"""Tests of the build-slot command with --there: a build on another computer. Linux only, standard library only.

    python3 tests/build_there_test.py [-j JOBS] [part of a test's name]...
    python3 tests/build_there_test.py --list FILE [-j 1] [part of a test's name]...

The first form needs no other computer. A stand-in for ssh runs what it is given on this machine as sshd would: in another
home folder, with the environment of a login, in a session of its own, and what is written goes through it. So a killed or a
stopped stand-in is a line that breaks or is silent. Every test has folders of its own, so they run at the same time.

The second form runs the same tests on the first two entries of a real list: two users of one computer that share two places,
each with `limit`. They start only small commands there, in a folder of their own, so that the command, which makes room on a full
disk, finds no copy there but theirs. They delete it at the end. What only the stand-in shows is skipped.
"""

from __future__ import annotations

import argparse
import ast
import builtins
import concurrent.futures
import hashlib
import importlib.util
import json
import os
import random
import re
import secrets
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WAIT = 60.0
REAL: list[dict] = []  # the two computers of --list
HAS_SYSTEMD = os.path.isdir(f"/run/user/{os.getuid()}/systemd") if hasattr(os, "getuid") else False
SCOPE = ["systemd-run", "--user", "--scope", "--quiet", "--collect"]
NOBODY = "192.0.2.1"  # an address that belongs to no computer
# Runs the command with other waiting times or limits, or as another computer, which the command itself lets nobody change.
LAUNCH = """
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("tool", sys.argv[1])
tool = sys.modules["tool"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
other = json.loads(sys.argv[2])
tool.in_memory = lambda folder: ""  # these folders may lie in memory: build_slot_test.py has a test for that line
waited = other.pop("waited", 0)  # how busy this computer is; what is sent there keeps its own look at that one
tool.pressure = lambda kind: waited
for name, value in other.items():
    assert hasattr(tool, name), name
    setattr(tool, name, value)
sys.exit(tool.main(sys.argv[3:]))
"""
# Runs the command as it is installed, on a computer of another name.
INSTALLED = """
import os, runpy, sys, types
os.uname = lambda: types.SimpleNamespace(nodename="caller")
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name="__main__")
"""
STAND_IN = """#!PYTHON
import json, os, subprocess, sys, threading, time
os.set_blocking(1, True)  # rsync gives it a socket that refuses what does not fit, and the real one tries again
words = sys.argv[1:]
while words[0].startswith("-"):
    name, _, path = words.pop(0).partition("=")
    if name == "-oControlPath":
        with open(os.environ["STAND_IN"] + ".paths", "a") as file:
            print(path, file=file)
with open(os.environ["STAND_IN"] + ".calls", "a") as file:
    print(words[0], file=file)
with open(os.environ["STAND_IN"]) as file:
    host = json.load(file).get(words[0])
if not host:
    sys.exit(f"ssh: connect to host {words[0]} port 22: Connection timed out" * (words[0] != "") or 255)
time.sleep(host.get("delay", 0))
while len(open(os.environ["STAND_IN"] + ".calls").readlines()) < host.get("together", 0):  # it waits until so many are asked
    time.sleep(0.05)
env = {"HOME": host["home"], "PATH": host.get("path", "") + "/usr/local/bin:/usr/bin:/bin", "USER": "builder", "LANG": "C.UTF-8",
       "SSH_CONNECTION": "x"}
machine = ("import os, pathlib, types; read = pathlib.Path.read_text; "  # how busy the real one is changes no test
           "pathlib.Path.read_text = lambda path, *a, **k: "
           f"\\"avg60=\\" + str({json.dumps(host.get('pressure', {}))}.get(path.name.partition(\\".\\")[0], 0)) "
           "if str(path).startswith(\\"/proc/pressure/\\") or str(path).startswith(\\"/sys/fs/cgroup/\\") "
           "and path.name == \\"cpu.pressure\\" else read(path, *a, **k); ")
if "machine" in host:
    machine += f"exec(open(\\"{host['machine']}\\").read()); "
if "uname" in host:
    machine += f"os.uname = lambda: types.SimpleNamespace(nodename=\\"{host['uname']}\\"); "
command = " ".join(words[1:]).replace("-c 'import ", f"-c '{machine}import ", 1)
cut, once = 0, os.environ["STAND_IN"] + ".cut"
if "rsync --server" in command:
    if "cut" in host and not os.path.exists(once):  # the line breaks after so many bytes of the next files that go there
        os.mkdir(once)
        cut = host["cut"]
    if os.path.exists(host.get("vanish", "")):  # somebody deletes this file before rsync looks for it
        os.unlink(host["vanish"])
child = subprocess.Popen([host.get("shell", "bash"), "-c", command], cwd=host["home"], env=env, start_new_session=True,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def pump(source, target, cut=0):
    passed = 0
    try:
        while data := os.read(source, 65536):
            late = host.get("vanish_late", "")  # or when rsync has named it
            if late and "rsync --server" in command and os.path.basename(late).encode() in data and os.path.exists(late):
                os.unlink(late)
            if cut and passed + len(data) > cut:
                os.write(target, data[:cut - passed])
                child.kill()
                os._exit(255)
            passed += len(data)
            while data:
                data = data[os.write(target, data):]
    except OSError:
        pass

threading.Thread(target=lambda: (pump(0, child.stdin.fileno(), cut), child.stdin.close()), daemon=True).start()
out = [threading.Thread(target=pump, args=(source.fileno(), target)) for source, target in ((child.stdout, 1), (child.stderr, 2))]
for thread in out:
    thread.start()
for thread in out:
    thread.join()
os.close(1)
code = child.wait()
os._exit(code if code >= 0 else 255)
"""
# Gives the end of an output and the note behind it to the command, cut at every place.
PIECES = """
import importlib.util, io, sys, types
spec = importlib.util.spec_from_file_location("tool", sys.argv[1])
tool = sys.modules["tool"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

class Pieces(io.RawIOBase):
    def readable(self):
        return True
    def readinto(self, buffer):
        piece = self.pieces.pop(0) if self.pieces else b""
        buffer[:len(piece)] = piece
        return len(piece)

mark = bytes(1) + b"0123456789abcdef"
output = b"a" + bytes(1) + b"b" + mark[:5] + b"c" + mark[:-1]
text = output + mark + b'{"code": 3}' + bytes([10])
for one in range(len(text)):
    for two in range(one, min(one + 4, len(text))):
        source, line = Pieces(), tool.Line.__new__(tool.Line)
        source.pieces = [piece for piece in (text[:one], text[one:two], text[two:]) if piece]
        line.mark, line.held, line.ssh = mark, b"", types.SimpleNamespace(stdout=io.BufferedReader(source))
        assert line.pass_on() == {"code": 3}, (one, two)
        sys.stdout.buffer.write(bytes([10]))
print(output)
"""
# Prints all files below the current folder and what is in them, but for the folders that it is given.
FILES = """
import hashlib, json, os, sys
found = {}
for folder, folders, names in os.walk("."):
    folders[:] = [name for name in folders if name not in sys.argv[1:]]
    for name in names + [name for name in folders if os.path.islink(os.path.join(folder, name))]:
        path = os.path.join(folder, name)
        found[path] = os.readlink(path) if os.path.islink(path) else [
            hashlib.sha256(open(path, "rb").read()).hexdigest(), os.access(path, os.X_OK)]
print(json.dumps(found, sort_keys=True))
"""
# What a command may leave there: things that it built, some of them read-only, and its own changes to what was sent.
LEAVES = r"""
make -s && mkdir -p node_modules/thing report target/nextest only/built folder/build "$ASIDE"
echo precious | tee "$ASIDE/x.txt" > "$ASIDE/y.txt"
for name in node_modules/thing/x.js report/r.txt generated.txt target/nextest/r.xml only/built/x.txt folder/build/x.txt same.txt
do echo of another > $name; done
printf 'Signature: 8a477f597d28d172789f06886806bc55\n# This file is a cache directory tag created by cargo.\n' > target/CACHEDIR.TAG
rm -r leads-out && ln -s "$ASIDE" leads-out && ln -s "$ASIDE" link-of-the-job && mkfifo pipe && chmod -R a-w node_modules folder-of-*/ && chmod 0 locked
"""
FACTS = """
import json, os, sys
print(json.dumps({"folder": os.getcwd(), "arguments": sys.argv[1:], "input": sys.stdin.read(), "env": dict(os.environ)}))
"""


def build() -> Path:
    """Builds the plugin (as make build does) and returns the command."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PLUGIN_")}
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")], env=env, capture_output=True, text=True)
    if run.returncode:
        sys.exit(f"build failed:\n{run.stdout}{run.stderr}")
    name = re.search(r"built dist/(\S+):", run.stdout).group(1)
    return ROOT / "dist" / name / "skills" / "build-slot" / "scripts" / f"{name}-build-slot.py"


def closing_server(case: unittest.TestCase) -> tuple[int, list[bool]]:
    """The port of a server that takes no connection, as sshd after some failed logins, and one entry for each that it closed.
    Every second one it closes at once. Then ssh says something only when it had already written its first line."""
    server, closed = socket.create_server(("127.0.0.1", 0), backlog=50), []

    def serve() -> None:
        while True:
            try:
                line, _ = server.accept()
            except OSError:
                return
            closed.append(len(closed) % 2 == 1)
            if closed[-1]:
                line.recv(100)
            line.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))  # so that it is a reset
            line.close()

    threading.Thread(target=serve, daemon=True).start()
    case.addCleanup(server.close)
    return server.getsockname()[1], closed


def silent_ssh(path: Path) -> None:
    """What the real one does when the reset comes before its own first line. It writes a line for each call beside itself."""
    path.write_text('#!/bin/sh\necho >> "$0.calls"\nexit 255\n')
    path.chmod(0o755)


def wait_until(predicate, timeout: float = WAIT, what: str = "condition") -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for {what}")


class ThereTest(unittest.TestCase):
    maxDiff = None
    script: Path

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="there-test-"))
        self.addCleanup(subprocess.run, f"chmod -R u+rwX '{self.tmp}'; rm -rf '{self.tmp}'", shell=True)
        self.mark = self.tmp.name.rpartition("-")[2].replace("_", "x")
        self.procs: list[subprocess.Popen] = []
        self.count = 0
        for folder in ("bin", "a", "b"):
            (self.tmp / folder).mkdir()
        self.hosts = {"host-a": {"home": str(self.tmp / "a")}, "host-b": {"home": str(self.tmp / "b")}}
        if REAL:
            self.a, self.b = ({**entry, "repositories": ["some-org/*"], "folder": f"there-test-{self.mark}"} for entry in REAL)
        else:
            locks = self.tmp / "locks"
            locks.mkdir()
            for number in (1, 2):
                (locks / f"place-{number}.lock").touch()
            common = {"host": os.uname().nodename, "folder": "builds", "locks": str(locks), "jobs": 3, "memory_gb": 0.1,
                      "disk_gb": 0.1, "repositories": ["some-org/*"], **({"limit": [*SCOPE, "--"]} if HAS_SYSTEMD else {})}
            self.a, self.b = ({"name": name, "ssh": f"host-{name}", **common} for name in ("a", "b"))
            (self.tmp / "bin" / "ssh").write_text(STAND_IN.replace("PYTHON", sys.executable, 1))
            (self.tmp / "bin" / "ssh").chmod(0o755)
        own = ("SWE_", "BUILD_SLOT", "CARGO_", "GOFLAGS", "CMAKE_BUILD", "RUSTC_", "SCCACHE_", "PLUGIN_", "GIT_")
        self.env = {name: value for name, value in os.environ.items() if not name.startswith(own)}
        self.env.update(PATH=f"{self.tmp / 'bin'}:{os.environ['PATH']}", STAND_IN=str(self.tmp / "hosts.json"), GOENV="off",
                        SWE_CONFIG=str(self.tmp / "config.json"), SWE_BUILD_SLOT_DIR=str(self.tmp / "queue"), SWE_JOBS_SLICE="",
                        SWE_BUILD_SLOT_GRACE="1", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        (self.tmp / "config.json").write_text('{"agent_table": "x.md", "computers": "computers.json"}')
        self.know(self.a, self.b)
        self.root = self.worktree("one")
        self.addCleanup(self.clean)

    def clean(self) -> None:
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        if REAL:
            for computer in (self.a, self.b):
                self.far(f"chmod -R u+rwX there-test-{self.mark}; rm -rf there-test-{self.mark}", computer)

    # --- helpers ------------------------------------------------------------------------------------

    def know(self, *computers: object, **more: object) -> None:
        """Writes the list of computers, and what the stand-in knows."""
        (self.tmp / "computers.json").write_text(json.dumps({"computers": computers, **more}))
        (self.tmp / "hosts.json").write_text(json.dumps(self.hosts))

    def git(self, *words: str, root: Path | None = None) -> None:
        subprocess.run(["git", "-C", str(root or self.root), "-c", "user.name=x", "-c", "user.email=x@example.invalid", *words],
                       env=self.env, check=True, capture_output=True)

    def worktree(self, name: str, repository: str = "some-org/thing") -> Path:
        root = self.tmp / f"{name}-{self.mark}"
        root.mkdir()
        self.git("init", "-q", root=root)
        self.git("remote", "add", "origin", f"git@example.invalid:{repository}-{self.mark}.git", root=root)
        (root / "a.txt").write_text("one\n")
        return root

    def write(self, name: str, text: str = "x\n", mode: int = 0o644) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)
        return path

    def command(self, words: tuple[object, ...], other: dict[str, object]) -> list[str]:
        other = {"BEAT": 0.3, "AGAIN": 0.3, "ROOM_MEMORY": 0, "MORE_APART": 0, **({"FULL": 1000.0} if REAL else {"HOST": "caller"}), **other}
        option = other.pop("option", ("--there",))
        return [sys.executable, "-c", LAUNCH, str(self.script), json.dumps(other), *option, *map(str, words)]

    def there(self, *words: object, root: Path | None = None, env: dict[str, str] | None = None, input: str = "",
              **other: object) -> subprocess.CompletedProcess:
        """Runs `--there <words>` in the worktree; `other` are other waiting times and limits."""
        return subprocess.run(self.command(words, other), cwd=root or self.root, env={**self.env, **(env or {})}, text=True,
                              capture_output=True, input=input, timeout=WAIT, encoding="utf-8", errors="surrogateescape")

    def start(self, *words: object, root: Path | None = None, **other: object) -> subprocess.Popen:
        self.count += 1
        log = self.tmp / f"{self.count}.log"
        with open(log, "w") as file:
            proc = subprocess.Popen(self.command(words, other), cwd=root or self.root, env=self.env, stdin=subprocess.DEVNULL,
                                    stdout=file, stderr=subprocess.STDOUT, start_new_session=True)
        proc.log = log
        self.procs.append(proc)
        return proc

    def far(self, command: str, computer: dict | None = None) -> str:
        """What a shell command prints over there; it starts in the home folder."""
        ssh = [shutil.which("ssh", path=self.env["PATH"]), "-T", "-oBatchMode=yes", (computer or self.a)["ssh"], "bash -s"]
        return subprocess.run(ssh, input=command, env=self.env, text=True, capture_output=True, timeout=WAIT).stdout.strip()

    def copy(self, number: int = 1, name: str = "some-org-thing") -> str:
        """A copy of a repository over there. What belongs to it lies beside it."""
        return f"{self.a['folder']}/work/{name}-{self.mark}-{number}"

    def tree(self, number: int = 1) -> str:
        """The worktree in it, called like the repository."""
        return f"{self.copy(number)}/thing-{self.mark}"

    def tool(self) -> object:
        """The command as a module, to call its functions."""
        spec = importlib.util.spec_from_file_location(f"tool_{self.mark}", self.script)
        tool = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        return tool

    def nap(self) -> str:
        """The seconds of a sleep that no other test has."""
        self.count += 1
        return f"300.{int(hashlib.sha256(f'{self.mark}{self.count}{secrets.token_hex(4)}'.encode()).hexdigest()[:10], 16)}"

    def alive(self, nap: str, computer: dict | None = None) -> int:
        return int(self.far(f"pgrep -fc '^sleep {nap}$'", computer) or 0)

    def assertSays(self, run: subprocess.CompletedProcess, *texts: str) -> None:
        for text in texts:
            self.assertRegex(run.stderr, text)

    def assertHere(self, run: subprocess.CompletedProcess, why: str, more: str = "") -> None:
        """`pwd` ran here, and one line says why."""
        self.assertEqual((run.returncode, run.stdout), (0, f"{self.root}\n"), run.stderr)
        self.assertRegex(run.stderr, rf"^\S+-build-slot: {why}: it runs here\n{more}$")

    def calls(self) -> list[str]:
        """The names that the stand-in was called with."""
        path = self.tmp / "hosts.json.calls"
        return path.read_text().split() if path.exists() else []

    # --- what goes there ----------------------------------------------------------------------------

    def test_the_second_build_sends_only_what_changed(self) -> None:
        """The command as it is installed, with its own waiting times."""
        job = ["sh", "-c", "mkdir -p build; [ -e build/done ] && echo built before; cat a.txt | tee build/done"]
        plain = [sys.executable, *([] if REAL else ["-c", INSTALLED]), str(self.script), "--there", *job]

        def run() -> tuple[str, str]:
            done = subprocess.run(plain, cwd=self.root, env=self.env, capture_output=True, text=True, timeout=WAIT)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertRegex(done.stderr, r"ended over there after \d+\.\d s, exit code 0")
            return done.stdout, done.stderr

        self.know(self.a)
        first, said = run()
        self.assertEqual(first, "one\n")
        self.assertRegex(said, rf"makes a new copy on {self.a['name']}: 1 files, 0\.0 MB\n")
        self.assertRegex(said, rf"runs on {self.a['name']}, place \d of \d+; sent 1 of 1 files, 0\.\d\d MB in \d+\.\d s\n")
        again, said = run()
        self.assertEqual(again, "built before\none\n")
        self.assertRegex(said, "sent 0 of 1 files")
        self.assertNotRegex(said, "new copy|another worktree")
        before = os.stat(self.root / "a.txt")
        (self.root / "a.txt").write_text("two\n")  # as long and as old as before
        os.utime(self.root / "a.txt", ns=(before.st_mtime_ns, before.st_mtime_ns))
        self.assertEqual(run()[0], "built before\ntwo\n")
        self.assertFalse((self.root / "build").exists(), "what was built came back without being asked for")

    def test_the_worktree_goes_as_it_is_now(self) -> None:
        list_there, list_here = ("python3", "-c", FILES, "build"), [sys.executable, "-c", FILES, ".git", "build"]

        def same() -> None:
            run = self.there(*list_there)
            self.assertEqual(run.returncode, 0, run.stderr)
            here = subprocess.run(list_here, cwd=self.root, capture_output=True, text=True, check=True).stdout
            self.assertEqual({name: value for name, value in json.loads(run.stdout).items()},
                             {name: value for name, value in json.loads(here).items() if not name.endswith(".log")})

        self.write(".gitignore", "*.log\nbuild/\n")
        self.write("changed.txt")
        self.write("deleted.txt")
        self.write("becomes-a-folder")
        self.write("becomes-a-file/inner.txt")
        self.write("run.sh", "#!/bin/sh\necho ran\n", 0o755)
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        self.write("changed.txt", "not committed\n")
        (self.root / "deleted.txt").unlink()
        self.write("only/one/new.txt")
        self.write("ignored.log")
        self.write("build/ignored.txt")
        (self.root / "link").symlink_to("changed.txt")
        (self.root / "folder-link").symlink_to("only")
        (self.root / "nowhere").symlink_to("/does/not/exist")
        for name in ("with space.txt", "#hash.txt", "-dash.txt", ";semi.txt", "new\nline.txt", "ünï.txt", "'quote\".txt", "back\\slash"):
            self.write(name, name)
        (self.root / os.fsdecode(b"\xff\xfe.bin")).write_bytes(b"\0\xff")
        same()
        self.assertEqual(self.there("./run.sh").stdout, "ran\n")
        self.assertEqual(self.far(f"cd {self.tree()}/ && ls -d .git build ignored.log 2>/dev/null; mkdir -p build/sub only/built; "
                                  "echo kept > build/sub/x"), "")
        shutil.rmtree(self.root / "only")
        (self.root / "folder-link").unlink()
        (self.root / "changed.txt").rename(self.root / "moved.txt")
        (self.root / "becomes-a-folder").unlink()
        self.write("becomes-a-folder/inner.txt")
        shutil.rmtree(self.root / "becomes-a-file")
        self.write("becomes-a-file")
        same()
        self.assertEqual(self.far(f"cd {self.tree()}/ && cat build/sub/x && ls only"), "kept\nbuilt", "what was built there is gone")

    def test_a_link_that_a_job_made_there_leads_no_deletion_out_of_the_worktree(self) -> None:
        self.write("folder/x.txt")
        self.assertEqual(self.there("true").returncode, 0)
        aside = f"{self.a['folder']}/test-{self.mark}"
        self.far(f"mkdir -p {aside} && echo precious > {aside}/x.txt && cd {self.tree()}/ && rm -r folder && ln -s ~/{aside} folder")
        shutil.rmtree(self.root / "folder")
        self.assertEqual(self.there("true").returncode, 0)
        self.assertEqual(self.far(f"cat {aside}/x.txt"), "precious")

    def test_a_file_with_the_name_of_a_secret_never_goes(self) -> None:
        secret = [".env", "config/.env.production", "deploy.pem", "ID_RSA_trial", "credentials.json", ".npmrc", "keys/server.key"]
        for name in secret:
            self.write(name, "not-a-real-secret\n")
        settings = [".env.example", "deploy/stg.env", "environment.txt"]
        for name in settings:
            self.write(name)
        self.git("add", "-Af")
        self.git("commit", "-qm", "x")
        self.write("local.env", "not-a-real-secret\n")  # new, so nobody has looked at it
        run = self.there("sh", "-c", "grep -rl not-a-real-secret . ; find . -type f")
        self.assertEqual(sorted(run.stdout.split()), sorted(f"./{name}" for name in [*settings, "a.txt"]), run.stderr)
        said = re.search(r"never sent, for their names: (.*)\n", run.stderr).group(1)
        self.assertEqual(set(said.split(", ")), {*secret, "local.env"})
        (self.root / "environment.txt").rename(self.root / "secrets.toml")
        self.assertNotIn("environment", self.there("ls").stdout, "it stayed there under its old name")

    def test_a_repository_in_the_worktree_stays_here_and_is_named(self) -> None:
        inner = self.root / "vendor" / "thing"
        inner.mkdir(parents=True)
        self.git("init", "-q", root=inner)
        (inner / "x.txt").write_text("x")
        run = self.there("find", ".", "-name", "x.txt")
        self.assertEqual((run.returncode, run.stdout), (0, ""), run.stderr)
        self.assertSays(run, "not sent, repositories of their own: vendor/thing/")
        self.git("remote", "add", "origin", "git@example.invalid:some-org/inner.git", root=inner)
        run = self.there("--with", "vendor/thing", "find", ".", "-name", "x.txt")
        self.assertEqual((run.returncode, run.stdout), (0, "./vendor/thing/x.txt\n"), run.stderr)
        self.assertNotIn("not sent", run.stderr)

    def test_a_worktree_beside_this_one_goes_along(self) -> None:
        """For a build that reads ../library: there it lies as it does here."""
        library = self.worktree("library", "some-org/library")
        (library / "x.txt").write_text("of the library\n")
        (library / ".env").write_text("not-a-real-secret\n")
        self.write("deep/y.txt")
        beside = f"../../{library.name}"
        job = f"cat {beside}/x.txt > ../out.txt; ls -A {beside}; mkdir -p {beside}/build; pwd"
        for files in (r"a\.txt\nx\.txt\n", r"a\.txt\nbuild\n"):  # the second time what was built is there, and x.txt went
            run = self.there("--with", beside, "-o", "../out.txt", "sh", "-c", job, root=self.root / "deep")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertRegex(run.stdout, rf"^{files}/.*/{self.tree()}/deep\n$")
            self.assertSays(run, rf"never sent, for their names: \.\./{library.name}/\.env\n")
            self.assertEqual((self.root / "out.txt").read_text(), "of the library\n" if (library / "x.txt").exists() else "")
            (library / "x.txt").unlink(missing_ok=True)
        beside = f"../{library.name}"
        self.assertEqual(self.there("--with", beside, "-o", f"{beside}/a.txt", "true").returncode, 64)
        self.git("remote", "set-url", "origin", "git@example.invalid:other-org/library.git", root=library)
        self.assertHere(self.there("--with", beside, "pwd"), "no computer of the list takes other-org/library")
        self.assertHere(self.there("--with", "../missing", "pwd"),
                        r"\.\./missing is in no git worktree whose remote `origin` is owner/name on a host")

    def test_the_neighbours_that_a_manifest_names_go_along(self) -> None:
        """Also those that they name, in a circle too. Each manifest here is a new file that git does not know yet."""
        names = ("cargo", "uv", "npm", "gomod", "gowork", "last")
        cargo, uv, npm, gomod, gowork, last = (self.worktree(name, f"some-org/{name}") for name in names)
        unnamed = self.worktree("unnamed", "some-org/unnamed")
        self.write("crates/own/Cargo.toml", "[package]\nname = 'own'\n")
        self.write("Cargo.toml", f"[workspace.dependencies]\nx = {{ path = '../{cargo.name}/crates/x', version = '1' }}\n"
                                 f"own = {{ path = 'crates/own' }}\n# y = {{ path = '../{unnamed.name}' }}\n[lib]\npath = '../missing/lib.rs'\n")
        self.write("template/Cargo.toml", f"[package]\nname = {{{{ name }}}}\n[dependencies]\nx = {{ path = '../../{unnamed.name}' }}\n")
        self.write("pyproject.toml", f"[tool.other]\npath = '../{unnamed.name}'\n")
        (cargo / "crates/x").mkdir(parents=True)
        (cargo / ".env").write_text("not-a-real-secret\n")
        (cargo / "crates/x/pyproject.toml").write_text(f"[tool.uv.sources]\nx = [{{ path = '../../../{uv.name}', editable = true }}]\n")
        (uv / "package.json").write_text(json.dumps({"devDependencies": {"x": f"file:../{npm.name}", "y": f"link:../{self.root.name}"}}))
        (npm / "go.mod").write_text(f"module x\nreplace example.invalid/x v1.0.0 => ../{gomod.name} // ../{unnamed.name}\n")
        (gomod / "go.work").write_text(f"go 1.24\nuse (\n\t.\n\t../{gowork.name}\n)\n")
        (gowork / "Cargo.toml").write_text(f"[patch.crates-io]\nx = {{ path = '../{last.name}' }}\n")
        run = self.there("--only-there", "sh", "-c", "ls ..; ls -A ../cargo-*")
        self.assertEqual(run.stdout.split(), sorted([*(f"{name}-{self.mark}" for name in names), f"thing-{self.mark}"]) + ["a.txt", "crates"],
                         run.stderr)
        self.assertSays(run, rf"runs on .*; sent .* s, also of {', '.join(rf'../{name}-{self.mark}' for name in names)}\n",
                        rf"never sent, for their names: \.\./{cargo.name}/\.env\n")
        self.assertNotIn("also of", self.there("true", root=last).stderr)

    def test_what_a_manifest_names(self) -> None:
        tool, folder = self.tool(), self.worktree("manifests")
        for name, text, named in (
                ("Cargo.toml", "[target.'cfg(unix)'.build-dependencies]\na = {path = '../a'}\n[dev-dependencies.b]\npath = '../b'\n"
                               "[patch.'https://example.invalid/x']\nc = { path = \"../c\" }\n", ["../a", "../b", "../c"]),
                ("Cargo.toml", "[dependencies]\na = { path = '../a' }\nbroken", []), ("Cargo.toml", "", []),
                ("pyproject.toml", "[tool.uv.sources]\na = { path = '../a.whl' }\nb = { git = 'https://example.invalid/b' }\n", ["../a.whl"]),
                ("pyproject.toml", "tool = 'path'\n", []), ("pyproject.toml", "[tool.x]\npath = '../a'\n", []),
                ("package.json", '{"overrides": {"x": {"y": "file:../a"}}, "dependencies": {"b": "link:/b", "c": "file:///c", "d": "^1"}}',
                 ["../a", "/b", "/c"]),
                ("package.json", '["file:../a"', []), ("package.json", '{"files": ["../a"]}', []),
                ("go.mod", 'module x/y\nreplace (\n\ta/b => ../a // see ../c\n\tc/d v1.2.3 => "../b"\n\te/f => g/h v1.0.0\n)\nreplace i/j => ..\n',
                 ["../a", "../b", ".."]),
                ("go.work", "go 1.24\nuse ./own\nuse ../a\nreplace b/c => /b\n", ["./own", "../a", "/b"])):
            with self.subTest(text):
                (folder / name).write_text(text)
                self.assertEqual(tool.named_in(folder / name), named)
        (folder / "go.mod").write_bytes(b"replace a => ../\xff\n")
        self.assertEqual([tool.named_in(folder / name) for name in ("go.mod", "Cargo.lock")], [[], []])

    def test_a_neighbour_that_cannot_go_keeps_the_command_here(self) -> None:
        """Without it the command would fail over there, after minutes perhaps. The line says which one it is, and what names it."""
        library = self.worktree("library", "other-org/library")
        (self.tmp / "plain").mkdir()
        for path, why in ((f"../../{library.name}/x", None), ("../../plain", r"is in no git worktree whose remote `origin` is owner/name on a host"),
                          (str(self.tmp / "plain"), "is an absolute path"), (str(self.root), "is an absolute path"), ("/missing/x", None)):
            with self.subTest(path):
                self.write("deep/Cargo.toml", f"[dependencies]\nx = {{ path = '{path}' }}\n")
                run = self.there("pwd")
                if why:
                    self.assertHere(run, rf"{re.escape(path)}, which deep/Cargo\.toml names, {why}")
                else:  # there is nothing at this path here either
                    self.assertSays(run, "runs on ")
        (library / "x").mkdir()
        self.write("deep/Cargo.toml", f"[dependencies]\nx = {{ path = '../../{library.name}/x' }}\n")
        self.assertHere(self.there("pwd"), f"no computer of the list takes other-org/library-{self.mark}")

    def test_a_neighbour_behind_a_link_or_in_this_worktree(self) -> None:
        """A link beside the worktree is no part of it, so what it leads to lies in its place there. One in the worktree goes along."""
        library, inner, far = (self.worktree(name, f"some-org/{name}") for name in ("library", "inner", "far"))
        for root in (library, inner, far):
            (root / "x.txt").write_text(f"of {root.name}\n")
        (self.tmp / "aside").mkdir()
        library.rename(self.tmp / "aside/library")
        (self.tmp / "link").symlink_to("aside/library")
        (self.root / "vendor").mkdir()
        inner.rename(self.root / "vendor/inner")
        (self.root / "vendor/far").symlink_to(f"../../{far.name}")
        self.write("package.json", '{"dependencies": {"a": "file:../link", "b": "file:vendor/inner", "c": "file:vendor/far"}}')
        run = self.there("--only-there", "sh", "-c", "cat ../link/x.txt vendor/inner/x.txt vendor/far/x.txt; readlink vendor/far")
        self.assertEqual(run.stdout, f"of {library.name}\nof {inner.name}\nof {far.name}\n../../{far.name}\n", run.stderr)
        self.assertNotIn("not sent", run.stderr)

    def test_too_much_to_send_is_refused(self) -> None:
        self.write("forgotten.bin", "x" * 5000)
        self.write("small.bin", "x" * 50)
        run = self.there("true", MOST=1000)
        self.assertEqual(run.returncode, 64, run.stderr)
        self.assertSays(run, r"more than 0 go only with --big. The largest is forgotten.bin: what was built belongs into .gitignore")
        self.assertEqual(self.far(f"ls -d {self.copy()} 2>/dev/null"), "")
        self.assertEqual(self.there("--big", "wc", "-c", "forgotten.bin", MOST=1000).stdout, "5000 forgotten.bin\n")
        self.write(".gitignore", "*.bin\n")
        self.assertEqual(self.there("true", MOST=1000).returncode, 0)

    # --- one copy for each repository: one worktree after the other has it --------------------------

    def files(self, root: Path, *but: str) -> dict:
        """What is in this folder here, but for the folders of these names."""
        run = subprocess.run([sys.executable, "-c", FILES, ".git", *but], cwd=root, capture_output=True, text=True, check=True)
        return json.loads(run.stdout)

    def test_the_next_worktree_finds_only_its_own_files(self) -> None:
        """In the same folder, and as in a new one, whatever the one before left there. The names of its files are other ones, and
        what is a file for one is a folder for the other. Its files are older than what the other one built."""
        one, two = self.root, self.worktree("two")
        for root, name, other in ((one, "one", "two"), (two, "two", "one")):
            self.root = root
            self.write(".gitignore", "out.txt\nnode_modules/\nreport/\ngenerated.txt\ntarget/\nbuild/\n")
            self.write("Makefile", "out.txt: in.txt\n\tcat in.txt > out.txt\n")
            for path in ("in.txt", f"only/of/{name}.txt", f"folder-of-{name}/x.txt", f"folder-of-{other}", "leads-out/x.txt", "locked/x.txt"):
                self.write(path, f"of {name}\n")
            self.write("same.txt")
            (root / "link").symlink_to(f"only/of/{name}.txt")
            for path in root.rglob("*.txt"):
                os.utime(path, (1e9, 1e9), follow_symlinks=False)
        aside = f"{self.a['folder']}/test-{self.mark}/aside"
        env = {"ASIDE": f"{self.far('echo $HOME')}/{aside}"}
        look = f"pwd; python3 -c {shlex.quote(FILES)}; make -s; cat out.txt"
        takes = "another worktree had the copy on"
        for root, name, said in ((one, "one", "makes a new copy on"), (two, "two", takes), (one, "one", takes)):
            run = self.there("-o", "report/r.txt", "-o", "target/nextest/r.xml", "sh", "-c", look, root=root)
            place, found, built = run.stdout.splitlines()
            self.assertEqual((json.loads(found), built), (self.files(root), f"of {name}"), run.stderr)
            self.assertTrue(place.endswith(f"/{self.tree()}"), place)
            self.assertEqual(run.returncode, 66, run.stderr)
            self.assertSays(run, f"{said} {self.a['name']}", "no result: report/r.txt is not there\n", "no result: target/nextest/r.xml is not")
            self.assertEqual(self.far(f"cat {aside}/*"), "precious\nprecious" if said == takes else "", "it followed a link out of the copy")
            run = self.there("-e", "ASIDE", "sh", "-c", LEAVES, root=root, env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertNotRegex(run.stderr, "another worktree|new copy")
        wait_until(lambda: self.far(f"ls -d {self.copy()}*.old {self.copy()}*.gone 2>/dev/null") == "", what="the rest to go")

    def test_whatever_happened_before_a_worktree_finds_only_what_is_its_own(self) -> None:
        """Three worktrees in any order, whose files change, and commands that leave anything anywhere. Without a computer: only
        what makes a copy ready for the files that come, and rsync."""
        if REAL:
            self.skipTest("it needs no computer")
        tool, copy, aside, home = self.tool(), self.tmp / "copy-1", self.tmp / "aside", self.tmp / "home"
        aside.mkdir()
        (aside / "x").write_text("precious")
        tree, seed = copy / "thing", secrets.randbelow(10**6)
        random_ = random.Random(seed)

        def any_path() -> str:
            return "/".join(random_.choices("abc", k=random_.randint(1, 3)))

        def related(one: str, other: str) -> bool:
            return f"{one}/".startswith(f"{other}/") or f"{other}/".startswith(f"{one}/")

        def put(root: Path, name: str) -> None:
            """A file, a link, or a folder with something in it, whatever is there now."""
            path = root / name
            for part in (*reversed(path.relative_to(root).parents), path.relative_to(root)):
                if (root / part).is_symlink() or not (root / part).is_dir():
                    (root / part).unlink(missing_ok=True)
                    break
            if path.is_dir():
                shutil.rmtree(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            if random_.random() < 0.3:
                path.symlink_to(random_.choice(["a", "../b", "/nowhere", str(aside)]))
            else:
                path.write_text(random_.choice("xyz"))

        def listed(root: Path) -> dict[str, str]:
            found = {}
            for folder, folders, names in os.walk(root):
                for name in (*names, *(name for name in folders if os.path.islink(os.path.join(folder, name)))):
                    path = Path(folder, name)
                    found[str(path.relative_to(root))] = f"-> {os.readlink(path)}" if path.is_symlink() else path.read_text()
                if not folders and not names and folder != str(root):
                    found[os.path.relpath(folder, root)] = "an empty folder"
            return found

        roots, sent, last, closed = [self.tmp / name for name in ("w1", "w2", "w3")], {}, None, set()
        for root in roots:
            root.mkdir()
        for step in range(120):
            root = random_.choice(roots)
            for _ in range(random_.randint(0, 3)):
                put(root, any_path())
            for name in random_.sample(sorted(listed(root)), k=min(len(listed(root)), random_.randint(0, 2))):
                (root / name).unlink()
                while (name := os.path.dirname(name)) and not os.listdir(root / name):
                    (root / name).rmdir()
            now, before, names = listed(root), listed(tree) if copy.exists() else {}, sent.get(root, {})
            job = {"main": "thing", "marks": {"thing": root.name}, "files": {"thing": list(now)}, "results": []}
            whose = tool.make_ready(copy, job, {"CARGO_HOME": str(home)})
            subprocess.run(["rsync", "-lp", "--checksum", "--from0", "--files-from=-", f"{root}/", f"{tree}/"], check=True,
                           input="\0".join(now).encode())
            why = f"seed {seed}, step {step}: {root.name} after {last}"
            if root == last:  # what a command left there stays, but where a file of the worktree is, or was the last time
                folders = {str(folder) for name in now for folder in Path(name).parents}
                stays = {name: text for name, text in before.items() if not any(related(name, other) for other in now)
                         and not any(f"{name}/".startswith(f"{other}/") for other in names if other not in folders)}
                self.assertEqual({name: text for name, text in listed(tree).items() if text != "an empty folder"},
                                 {name: text for name, text in {**stays, **now}.items() if text != "an empty folder"}, why)
            else:
                self.assertEqual(listed(tree), now, why)
            self.assertEqual(whose, "new" if last is None else "own" if root == last else "another")
            sent[root], last = now, root
            folders = [tree, *(path for path in tree.rglob("*") if path.is_dir() and not path.is_symlink())]
            for folder in closed & {*folders}:  # the command, which may close its folders at the end
                folder.chmod(0o700)
            for _ in range(random_.randint(0, 4)):
                put(tree, any_path())
            closed = {folder for folder in folders if folder.is_dir() and not folder.is_symlink() and random_.random() < 0.1}
            for folder in sorted(closed, reverse=True):
                folder.chmod(0o500)
        self.assertEqual(listed(aside), {"x": "precious"}, f"seed {seed}")

    def test_the_same_worktree_finds_what_it_built(self) -> None:
        """And make builds what changed, also when that is older than the last build, and nothing else."""
        self.write(".gitignore", "*.out\n/built/\n")
        self.write("Makefile", "two.out: a.out b.out\n\tcat a.out b.out > two.out\n%.out: %.in\n\tcat $< > $@\n")
        for name in ("a.in", "b.in"):
            self.write(name)
        job = ("sh", "-c", "mkdir -p built/deep; ls built/deep; echo x > built/deep/x; make")
        self.assertEqual(self.there(*job).stdout, "cat a.in > a.out\ncat b.in > b.out\ncat a.out b.out > two.out\n")
        os.utime(self.write("a.in", "y\n"), (1e9, 1e9))
        os.utime(self.write("b.in"), (4e9, 4e9))  # it is as it was
        self.assertEqual(self.there(*job).stdout, "x\ncat a.in > a.out\ncat a.out b.out > two.out\n")
        self.assertEqual(self.there(*job).stdout, "x\nmake: 'two.out' is up to date.\n")

    def test_a_worktree_that_is_made_again_in_its_folder_is_another_one(self) -> None:
        """As agents do it for the next issue, with `git worktree` or with a clone."""
        self.write(".gitignore", "generated.txt\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        linked, clone = self.tmp / f"linked-{self.mark}", self.tmp / f"clone-{self.mark}"

        def cloned(*more: str) -> None:
            shutil.rmtree(clone, ignore_errors=True)
            self.git("clone", "-q", *more, str(self.root), str(clone))
            self.git("remote", "set-url", "origin", f"git@example.invalid:some-org/thing-{self.mark}.git", root=clone)

        def added() -> None:
            shutil.rmtree(linked, ignore_errors=True)
            self.git("worktree", "add", "-f", "--detach", str(linked))

        for root, make in ((linked, added), (clone, cloned)):
            for _ in range(2):
                make()
                self.assertEqual(self.there("sh", "-c", "ls; echo x > generated.txt", root=root).stdout, "a.txt\n")
                self.assertEqual(self.there("ls", root=root).stdout, "a.txt\ngenerated.txt\n", "it does not know it again")
        cloned("--template=")  # nothing says when this one was made
        for _ in range(2):
            self.assertEqual(self.there("sh", "-c", "ls; echo x > generated.txt", root=clone).stdout, "a.txt\n")

    def test_what_a_tool_built_elsewhere_for_another_worktree_is_older_than_every_file(self) -> None:
        """uv keeps what it built of a package in the home folder, and knows it by the path and the time of `pyproject.toml`, which
        is the same in both. For the same worktree that counts, as it does here."""
        aside, two = f"{self.a['folder']}/test-{self.mark}", self.worktree("two")
        self.far(f"mkdir -p {aside}")
        job = f"""known=~/{aside}/$(stat -c "$PWD %z" pyproject.toml | md5sum | cut -c1-32); [ -e $known ] || cp a.txt $known; cat $known"""
        for root in (self.root, two):
            (root / "pyproject.toml").write_text("x")
        for root, text, there in ((self.root, "one\n", "one\n"), (self.root, "changed\n", "one\n"), (two, "two\n", "two\n"),
                                  (two, "changed\n", "two\n"), (self.root, "three\n", "three\n")):
            (root / "a.txt").write_text(text)
            run = self.there("--only-there", "--on", self.a["name"], "sh", "-c", job, root=root)
            self.assertEqual(run.stdout, there, run.stderr)

    def test_go_forgets_the_results_of_its_tests_when_another_worktree_comes(self) -> None:
        """It keeps them in the home folder by the path of the package, and does not see what a program reads that a test starts."""
        aside, two = f"{self.a['folder']}/test-{self.mark}", self.worktree("two")
        self.far(f"mkdir -p {aside} && cat > {aside}/go <<'END'\n#!/bin/sh\n[ ! -e ~/{aside}/kill ] || kill -9 $PPID\n"
                 f"printf noise; cat; echo \"$*\" >> ~/{aside}/log; exit 1\nEND\nchmod +x {aside}/go")
        self.know({**self.a, "path": [f"~/{aside}", *self.a.get("path", [])]})
        job, cleans = ("--only-there", "sh", "-c", f"cat ~/{aside}/log; rm -f ~/{aside}/log"), "clean -testcache\n"
        for root, module, says in ((self.root, "", ""), (two, "deep/go.mod", cleans), (two, "go.mod", ""), (self.root, "go.mod", cleans),
                                   (self.root, "go.mod", "")):
            if module:
                (root / "deep").mkdir(exist_ok=True)
                (root / module).write_text("module x\n")
            run = self.there(*job, root=root)
            self.assertEqual((run.returncode, run.stdout), (0, says), run.stderr)
        self.far(f"touch {aside}/kill")  # the program over there, before it is done
        self.assertNotEqual(self.there(*job, root=two).returncode, 0)
        self.far(f"rm {aside}/kill {aside}/log")
        self.assertEqual(self.there(*job, root=two).stdout, cleans)
        self.far(f"chmod -R u+rwX {self.copy()} && rm -r {self.copy()}")
        run = self.there(*job)
        self.assertSays(run, "makes a new copy on")
        self.assertEqual(run.stdout, cleans, "the path is an old one, although the copy is new")

    def test_two_commands_at_once_have_a_copy_each(self) -> None:
        """Of two worktrees, or of the same one. Afterwards a worktree gets the copy that it had."""
        two = self.worktree("two")
        (two / "a.txt").write_text("two\n")
        nap = self.nap()
        for other, text in ((two, "two\n"), (self.root, "one\n")):
            with self.subTest(other=other.name):
                first = self.start("--only-there", "--on", self.a["name"], "sh", "-c", f"echo x > first; sleep {nap}; echo end; cat a.txt")
                wait_until(lambda: self.alive(nap) == 1, what="the first command")
                run = self.there("--only-there", "--on", self.a["name"], "sh", "-c", "pwd; ls; cat a.txt", root=other)
                self.assertRegex(run.stdout, rf"/{self.tree(2)}\na\.txt\n{text}$")
                self.assertSays(run, "makes a new copy on" if other == two else "another worktree had the copy on")
                self.far(f"pkill -f '^sleep {nap}$'")
                self.assertEqual(first.wait(WAIT), 0, first.log.read_text())
                self.assertRegex(first.log.read_text(), r"(?ms)^end$.*^one$")
        self.assertRegex(self.there("sh", "-c", "pwd; ls").stdout, rf"/{self.tree(1)}\na\.txt\nfirst\n$")
        for root, number in ((two, 1), (self.root, 2), (two, 1), (self.root, 2)):
            self.assertIn(f"/{self.tree(number)}\n", self.there("pwd", root=root).stdout)

    def test_nobody_gets_the_copy_of_a_command_that_still_runs(self) -> None:
        """Also when the program over there that looks after it is killed."""
        nap = self.nap()
        proc = self.start("--only-there", "--on", self.a["name"], "sleep", nap)
        wait_until(lambda: self.alive(nap) == 1, what="the command")
        pwd, parent = ("--only-there", "--on", self.a["name"], "pwd"), f"ps -o ppid= -p $(pgrep -of 'some-org-thing-{self.mark}-1[.]job')"
        looks_after = self.far(parent)
        self.far(f"kill -9 {looks_after}")
        wait_until(lambda: self.far(parent) != looks_after, what="that program to end")
        self.assertIn(f"/{self.tree(2)}\n", self.there(*pwd, root=self.worktree("two")).stdout)
        self.assertEqual(self.alive(nap), 1)
        self.far(f"pkill -f '^sleep {nap}$'")
        self.assertEqual(proc.wait(WAIT), 69, proc.log.read_text())
        self.assertIn(f"/{self.tree(1)}\n", self.there(*pwd, root=self.worktree("three")).stdout)

    def test_a_worktree_beside_this_one_counts_too(self) -> None:
        """The main one lies in the same folder with and without it. One that is not named any more, and what is built in one
        that was there before, is gone."""
        library, other = self.worktree("library", "some-org/library"), self.worktree("other", "some-org/library")
        for root in (library, other):
            (root / ".gitignore").write_text("built.txt\n")
        beside, seen = f"../{library.name}", f"ls ../{library.name} 2>/dev/null; pwd; ls -d ../*/vendor/thing/x.txt 2>/dev/null; exit 0"
        self.write("vendor/thing/x.txt")
        self.git("init", "-q", root=self.root / "vendor/thing")
        self.git("remote", "add", "origin", "git@example.invalid:some-org/inner.git", root=self.root / "vendor/thing")
        for options, files in (((), ""), (("--with", beside), "a.txt\n"), (("--with", beside, "--with", "vendor/thing"), "a.txt\nbuilt.txt\n"),
                               ((), ""), (("--with", beside), "a.txt\n")):
            inner = f"../thing-{self.mark}/vendor/thing/x.txt\n" if "vendor/thing" in options else ""
            run = self.there(*options, "sh", "-c", seen)
            self.assertRegex(run.stdout, rf"^{files}/.*/{self.tree()}\n{inner}$", run.stderr)
            self.assertNotRegex(run.stderr, "another worktree")
            self.there(*options, "sh", "-c", f"[ ! -d {beside} ] || echo x > {beside}/built.txt")
        shutil.rmtree(library)
        other.rename(library)
        self.assertRegex(self.there("--with", beside, "sh", "-c", seen).stdout, rf"^a\.txt\n/.*/{self.tree()}\n$")
        # A build of the neighbour finds this one by the name of its repository: here that is a link, or only true in CI.
        self.assertEqual(self.there("--with", beside, "cat", f"{beside}/../thing-{self.mark}/a.txt").stdout, "one\n")

    def test_another_worktree_beside_this_one_makes_a_difference(self) -> None:
        """What cargo builds of ../library lies in the `target` of this worktree. So that goes when the library is made again in its
        folder, also when a command came between that did not name it."""
        library = self.worktree("library", "some-org/library")
        beside = ("--with", f"../{library.name}")
        for made_again, options, there in ((False, beside, ""), (False, beside, "built\n"), (False, (), "built\n"), (False, beside, "built\n"),
                                           (True, beside, ""), (False, beside, "built\n"), (False, (), "built\n"), (True, beside, "")):
            if made_again:
                shutil.rmtree(library)
                self.worktree("library", "some-org/library")
            run = self.there(*options, "sh", "-c", "ls; touch built")
            self.assertEqual(run.stdout, f"a.txt\n{there}", run.stderr)

    def test_a_neighbour_keeps_its_name(self) -> None:
        """Also one that is called like the repository of this worktree, or lies in a folder that is, or has a space in its name."""
        library = self.worktree("thing", "some-org/library")  # the name of the main repository
        (library / "x.txt").write_text("of the library\n")
        run = self.there("--with", f"../{library.name}", "sh", "-c", f"cat ../{library.name}/x.txt; pwd")
        self.assertRegex(run.stdout, rf"^of the library\n/.*/{self.copy()}/{self.root.name}\n$", run.stderr)
        inner = self.tmp / "aside" / f"thing-{self.mark}" / "my $HOME library"
        inner.parent.mkdir(parents=True)
        library.rename(inner)
        self.root = self.root.rename(self.tmp / "aside" / self.root.name)
        beside = f"../{inner.parent.name}/{inner.name}"
        for _ in range(2):
            run = self.there("--with", beside, "sh", "-c", f"cat '{beside}/x.txt' a.txt; pwd")
            self.assertRegex(run.stdout, rf"^of the library\none\n/.*/{self.copy()}/{self.root.name}\n$", run.stderr)
        self.assertSays(run, "sent 0 of 3 files")

    def test_each_repository_has_copies_of_its_own(self) -> None:
        """Two owners have one of the same name, and a name may have dots in it."""
        self.know({**self.a, "repositories": ["*-org/*"]})
        names = ("some-org/thing", "other-org/thing", "some-org/thing.v2", "some-org/thing.v3")
        roots = [self.worktree(f"root-{index}", name) for index, name in enumerate(names)]
        for ls in ("a.txt\n", "a.txt\nbuilt\n"):
            for name, root in zip(names, roots):
                run = self.there("sh", "-c", "pwd; ls; echo x > built", root=root)
                place = f"{self.copy(name=name.replace('/', '-'))}/{name.partition('/')[2]}-{self.mark}"
                self.assertEqual(run.stdout.partition(self.a["folder"])[2], f"{place.removeprefix(self.a['folder'])}\n{ls}", run.stderr)

    def test_a_copy_that_broke_in_the_middle_is_made_whole(self) -> None:
        """For the same worktree, and for another one that does not have the file that was on its way."""
        if REAL:
            self.skipTest("the stand-in breaks the line at a certain byte")
        two = self.worktree("two")
        self.write("c.txt")
        for size in (300, 100000):
            for root in (self.root, two):
                with self.subTest(size=size, root=root.name):
                    self.write("b.txt", "\n".join(secrets.token_hex(32) for _ in range(8000)))
                    self.cut(size)
                    run = self.there("--only-there", "--on", "a", "touch", "ran")
                    self.assertEqual(run.returncode, 75, run.stderr)
                    self.assertSays(run, "a: the copy failed: ")
                    self.assertEqual(json.loads(self.there("python3", "-c", FILES, root=root).stdout), self.files(root))

    def test_a_file_that_goes_away_meanwhile_is_not_that_of_another_worktree(self) -> None:
        if REAL:
            self.skipTest("the stand-in deletes the file at the right moment")
        two = self.worktree("two")
        self.write("gone.txt", "of one\n")
        for moment in ("vanish", "vanish_late"):
            with self.subTest(moment):
                self.assertEqual(self.there("--only-there", "cat", "gone.txt").stdout, "of one\n")
                (two / "gone.txt").write_text("of two\n")
                self.hosts["host-a"] = {"home": str(self.tmp / "a"), moment: str(two / "gone.txt")}
                self.know(self.a)
                run = self.there("--only-there", "ls", root=two)
                self.assertEqual((run.stdout, (two / "gone.txt").exists()), ("a.txt\n", False), run.stderr)

    def test_a_copy_goes_a_week_after_it_was_made(self) -> None:
        """Also when it is in use every day, but never under a command that runs. So do those that an older version made."""
        nap = self.nap()
        first = self.start("--only-there", "--on", self.a["name"], "sleep", nap)
        wait_until(lambda: self.alive(nap) == 1, what="the command")
        self.there("--on", self.a["name"], "true", root=self.worktree("two"))
        work = f"{self.a['folder']}/work"
        self.far(f"cd {work} && for name in old young; do mkdir $name-{self.mark}-x && touch $name-{self.mark}-x.files $name-{self.mark}-x.lock; done; "
                 f"touch -d '8 days ago' old-{self.mark}-x.lock {self.copy(1).rpartition('/')[2]}.lock")

        def left() -> list[str]:
            return re.sub(rf"(some-org-thing)?-{self.mark}(-x)?", "", self.far(f"cd {work} && ls -d *-{self.mark}-*")).split()

        self.there("--status")
        young = ["young", "young.files", "young.lock"]
        kept = ["-1", "-1.json", "-1.lock", "-1.start", "-2", "-2.json", "-2.lock", "-2.start", *young]
        wait_until(lambda: sorted(left()) == kept, what=f"the old copy to go; there is {left()}")
        self.far(f"pkill -f '^sleep {nap}$'")
        first.wait(WAIT)
        self.there("--status")
        wait_until(lambda: sorted(left()) == kept[4:], what=f"the first copy to go; there is {left()}")
        age = f"stat -c %Y {self.copy(2)}.lock"
        before = self.far(f"touch -d '6 days ago' {self.copy(2)}.lock; {age}")
        self.assertSays(self.there("--on", self.a["name"], "true"), "another worktree had the copy on")
        self.assertEqual(self.far(age), before, "a command made it younger")

    def test_nobody_waits_until_old_things_are_deleted(self) -> None:
        """That may take minutes. The place and the copy are free as soon as the command has ended."""
        if REAL:
            self.skipTest("the stand-in has an rm that takes its time")
        nap = self.nap()
        (self.tmp / "slow").mkdir()
        (self.tmp / "slow/rm").write_text(f'#!/bin/sh\nsleep {nap}\nexec /bin/rm "$@"\n')
        (self.tmp / "slow/rm").chmod(0o755)
        self.hosts["host-a"]["path"] = f"{self.tmp}/slow:"
        self.know(self.a)
        self.far("mkdir -p builds/work/old.gone")
        for _ in range(2):
            run = self.there("pwd")
            self.assertIn(f"/{self.tree(1)}\n", run.stdout)
            self.assertSays(run, "place 1 of 2")
        self.assertEqual(self.alive(nap), 1)
        wait_until(lambda: self.cleaners() == 1, timeout=5, what="the other cleaners to leave it to the first one")
        self.far(f"pkill -f '^sleep {nap}$'")
        wait_until(lambda: self.far("ls builds/work | grep gone") == "", what="it to go")

    def full(self, megabytes: int, **places: object) -> None:
        """Both users share a disk of that size, and 20 MB of it have to be free for each of the two places."""
        if REAL:
            self.skipTest("the stand-in plays the full disk")
        (self.tmp / "disk.py").write_text(f"""
import itertools, os, shutil, subprocess, time, types
def disk_usage(path):
    count = 0
    for folder, _, names in itertools.chain(*map(os.walk, {[str(self.tmp / 'a'), str(self.tmp / 'b')]!r})):
        for name in names:
            try:
                count += os.lstat(os.path.join(folder, name)).st_size
            except OSError:  # it goes just now
                pass
    return types.SimpleNamespace(free={megabytes} * 1e6 - count)
def slow(command, run=subprocess.run, **more):  # so that two at once see the same full disk
    time.sleep(0.5 if "rm -rf" in str(command) else 0)
    return run(command, **more)
shutil.disk_usage, subprocess.run = disk_usage, slow
""")
        for host in self.hosts.values():
            host["machine"] = str(self.tmp / "disk.py")
        self.a, self.b = ({**computer, "disk_gb": 0.02, **places} for computer in (self.a, self.b))

    def old_copy(self, name: str, minutes: int, megabytes: int = 20, computer: dict | None = None) -> None:
        """A copy that was made two days ago, and used so many minutes ago."""
        name = f"builds/work/{name}-1"
        self.far(f"mkdir -p {name}/thing/target && truncate -s {megabytes}M {name}/thing/target/built && echo '{{}}' > {name}.json && "
                 f"touch {name}.start && touch -d '{minutes} minutes ago' {name}.json && touch -d '2 days ago' {name}.lock", computer)

    def names(self, computer: dict | None = None) -> str:
        return " ".join(sorted(self.far("cd builds/work && ls -d *-1", computer).replace("-1", "").split()))

    def cleaners(self) -> int:
        """How many programs of this test run over there: the cleaners, when no call is under way."""
        return sum(self.read(path).startswith(b"python3\0-I\0-S\0-c") and str(self.tmp).encode() in self.read(path.with_name("environ"))
                   for path in Path("/proc").glob("[0-9]*/cmdline"))

    def cleaned(self) -> str:
        """Asks the computers, so that they clean, and says what is there when no cleaner is at work any more."""
        self.assertNotIn("not reachable", self.there("--status").stdout)
        time.sleep(0.2)
        wait_until(lambda: self.cleaners() == 0, what="the cleaners to end")
        self.assertEqual(self.far("ls builds/work | grep gone"), "")
        return self.names()

    def test_copies_go_before_their_week_when_the_disk_gets_full(self) -> None:
        self.full(105)
        self.know(self.a)
        for name, minutes in (("three", 180), ("five", 300), ("two", 120), ("now", 30)):
            self.old_copy(name, minutes)
        self.assertEqual(self.cleaned(), "now three two", "not only the one that nobody used for the longest time went")
        self.assertEqual(self.cleaned(), "now three two", "one went though there was room enough")
        self.assertEqual(self.far("ls -d builds/work/five*"), "", "something of the copy stayed")
        self.far("truncate -s 5M more")  # now there is not enough for both places
        self.assertEqual(self.cleaned(), "now two")
        self.far("truncate -s 45M more")
        self.assertEqual(self.cleaned(), "now", "the last hour counts as long as a job can start")
        self.far("truncate -s 70M more")
        self.assertSays(self.there("--only-there", "true"), "a: 1[0-9] GB of disk free|a: 0 GB of disk free, 0.02 needed")
        self.assertEqual(self.cleaned(), "", "a computer that takes no job keeps its copies")

    def test_a_job_that_fills_the_disk_makes_room_for_the_next_one(self) -> None:
        self.full(105)
        self.know(self.a)
        self.old_copy("old", 180)
        self.assertEqual(self.there("--only-there", "truncate", "-s", "50M", "built").returncode, 0)
        wait_until(lambda: "old" not in self.names(), what="the old copy to go")

    def test_a_copy_under_a_command_never_goes(self) -> None:
        """Not even when nothing is free at all. It counts as used until the command has ended."""
        nap = self.nap()
        proc = self.start("--only-there", "--on", self.a["name"], "sleep", nap)
        wait_until(lambda: self.alive(nap) == 1, what="the command")
        self.there("--only-there", "--on", self.a["name"], "true", root=self.worktree("two"))
        work, note = f"{self.a['folder']}/work", f"{self.copy(1)}.json"
        self.far(f"touch -d '5 days ago' {note} {self.copy(2)}.json")
        self.know({**self.a, "disk_gb": 1000000})
        self.assertRegex(self.there("--status").stdout, "GB of disk free, 1000000 needed")

        def left() -> str:
            return self.far(f"cd {work} && ls -d *-{self.mark}-?")

        wait_until(lambda: left() == self.copy(1).rpartition("/")[2], what=f"the other copy to go; there is {left()}")
        self.assertEqual(self.far(f"flock -w {WAIT} {work} echo done"), "done")  # the cleaner, for which this one is next
        self.assertEqual(self.alive(nap), 1)
        self.know(self.a)
        self.far(f"pkill -f '^sleep {nap}$'")
        proc.wait(WAIT)
        self.assertLess(int(self.far(f"echo $(($(date +%s) - $(stat -c %Y {note})))")), 60, "it counts as unused since it began")

    def test_two_cleaners_do_not_delete_twice_as_much(self) -> None:
        """Neither those of two users of one computer, nor two of one user. Each deletes only its own copies."""
        for users, places in (("two", {}), ("one", {"places": 2})):
            with self.subTest(users=users):
                self.full(105, **places)
                if places:
                    self.a.pop("locks")
                for number, computer in enumerate((self.a, self.b if users == "two" else self.a)):
                    for age in (1, 2):
                        self.old_copy(f"{'xy'[number]}{age}", 60 * age + 60 + number, computer=computer)
                self.know(self.a, {**(self.b if users == "two" else self.a), "name": "b"})
                self.cleaned()
                left = f"{self.names(self.a)} {self.names(self.b)}".split()
                self.assertEqual(len(left), 3, left)
                self.assertTrue({"x1", "y1"} <= set(left), "a younger copy went before an older one")
                self.far("rm -r builds/work", self.a)
                self.far("rm -r builds/work", self.b)

    def test_a_copy_that_cannot_be_cleared_goes_as_a_whole(self) -> None:
        """As when a job left files of another user there. Nothing of it may stay, and the command runs all the same."""
        if REAL:
            self.skipTest("it needs no computer")
        tool, copy = self.tool(), self.tmp / "copy-1"

        def refused(*_: object) -> None:
            raise PermissionError(13, "Permission denied")

        for mark, clear, whose in (("x", tool.clear, "new"), ("y", tool.clear, "another"), ("y", refused, "new"), ("y", tool.clear, "own")):
            tool.clear = clear
            job = {"main": "thing", "marks": {"thing": mark}, "files": {"thing": ["a"]}, "results": []}
            self.assertEqual(tool.make_ready(copy, job, {"CARGO_HOME": str(self.tmp)}), whose)
            self.assertEqual(sorted(path.name for path in copy.rglob("*")), ["built", "thing"] if whose == "own" else ["thing"])
            (copy / "thing/built").touch()

    # --- what cargo needs from private repositories -------------------------------------------------

    def private(self, *owners: str) -> dict[str, list[str]]:
        """Repositories that this computer has in its cargo cache and nobody can read elsewhere: at their address nobody answers.
        Returns the revisions of each. Over there cargo has a home of its own, so that nothing of ours is touched."""
        self.far_cargo = f"{self.a['folder']}/test-{self.mark}/cargo"
        env = {**self.a.get("env", {}), "CARGO_HOME": f"~/{self.far_cargo}", "CARGO_NET_RETRY": "0", "RUSTC_WRAPPER": ""}
        self.a, self.b = ({**entry, "env": env} for entry in (self.a, self.b))
        self.know(self.a, self.b)
        self.env["CARGO_HOME"] = str(self.tmp / "cargo")
        found = {}
        for owner in owners:
            root = self.tmp / f"{owner}-library"
            (root / "src").mkdir(parents=True)
            self.git("init", "-qb", "main", root=root)
            (root / "Cargo.toml").write_text('[package]\nname = "library"\nversion = "0.1.0"\nedition = "2021"\n')
            for number in (41, 42, 43):
                (root / "src/lib.rs").write_text(f"pub fn answer() -> u32 {{ {number} }} // of {owner}\n")
                self.git("add", "-A", root=root)
                self.git("commit", "-qm", f"answer {number}", root=root)
            found[owner] = self.said("rev-list", "--reverse", "main", root=root).split()
        return found

    def said(self, *words: str, root: Path) -> str:
        return subprocess.run(["git", "-C", str(root), *words], env=self.env, check=True, capture_output=True, text=True).stdout

    def in_cache(self, owner: str, number: str) -> Path:
        """What cargo keeps of such a repository here: all of it, and the address with a token."""
        folder = self.tmp / "cargo/git/db" / f"library-{number}"
        self.git("clone", "-q", "--bare", str(self.tmp / f"{owner}-library"), str(folder), root=self.tmp)
        self.git("config", "remote.origin.url", f"https://me:dummy-token@localhost:1/{owner}/library.git", root=folder)
        (folder / "FETCH_HEAD").write_text(f"{'0' * 40}\t\thttps://me:dummy-token@localhost:1/{owner}/library.git\n")
        return folder

    def lock(self, *sources: tuple[str, str], name: str = "Cargo.lock") -> None:
        self.write(name, "version = 4\n" + "".join(
            f'\n[[package]]\nname = "library"\nversion = "0.1.0"\nsource = "git+https://localhost:1/{owner}/library.git?branch=main#{revision}"\n'
            for owner, revision in sources))

    def objects(self, folder: str) -> list[str]:
        """All that a repository over there has."""
        return self.far(f"git --git-dir={self.far_cargo}/git/db/{folder} cat-file --batch-all-objects --batch-check='%(objectname)'").split()

    def fetch(self, revision: str) -> None:
        """As somebody who may read the repository of some-org: the lock file gets this revision, and the cargo cache here too."""
        home = self.tmp / "home"
        home.mkdir(exist_ok=True)
        (home / ".gitconfig").write_text(f'[url "file://{self.tmp}/some-org-library"]\n\tinsteadOf = https://localhost:1/Some-Org/library.git\n')
        login = {**self.env, "PATH": f"{self.tools}:{self.env['PATH']}", "HOME": str(home), "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"),
                 "RUSTC_WRAPPER": ""}
        self.write("Cargo.toml", '[package]\nname = "project"\nversion = "0.1.0"\nedition = "2021"\n\n[dependencies]\n'
                                 f'library = {{ git = "https://localhost:1/Some-Org/library.git", rev = "{revision}" }}\n')
        subprocess.run(["cargo", "fetch"], cwd=self.root, env=login, check=True, capture_output=True)

    def test_what_stays_of_cargos_folder_in_both_of_its_layouts(self) -> None:
        """A computer has only one cargo. A package of the worktree may be called like one that cargo loaded: then both go."""
        if REAL:
            self.skipTest("it needs no computer")
        home, target, one, two = self.tmp / "home", self.tmp / "target", "0123456789abcdef", "fedcba9876543210"
        loaded, own, no = f"{home}/registry/src/index/x/src/lib.rs", "src/lib.rs", ""
        for whose, older, newer in (
                (loaded, "debug/build/lib-a-{one}/x.d", "debug/build/lib-a/{one}/out/x.d"), (no, "debug/build/lib-a-{two}/out/made.rs", "debug/build/lib-a/{two}/run/x"),
                (no, "other/debug/build/lib-a-{one}/out/made.rs", "other/debug/build/lib-a/{one}/out/made.rs"),  # with --target
                (own, "debug/build/own-{one}/x.d", "debug/build/own/{one}/out/x.d"), (no, "other/debug/build/own-{two}/out/x", "other/debug/build/own/{two}/out/x"),
                (loaded, "debug/build/both-{one}/x.d", "debug/build/both/{one}/out/x.d"), (own, "debug/build/both-{two}/x.d", "debug/build/both/{two}/out/x.d"),
                (own, "debug/build/same-{one}/x.d", "debug/build/same/{one}/out/x.d"), (loaded, "debug/build/same-{two}/x.d", "debug/build/same/{two}/out/x.d"),
                (loaded, "other/debug/deps/liba-{one}.d", "units/lib-a/{one}/x.d"), (no, "other/debug/deps/libliba-{one}.rlib", "debug/x"),
                (own, "other/debug/deps/own-{one}.d", "debug/own.d"), (no, "other/debug/deps/own-{one}", "debug/own"),
                (no, "other/debug/.fingerprint/liba-{one}/x", "debug/incremental/x"), (no, "debug/.fingerprint/own-{one}/x", "debug/examples/x")):
            for path in (target / "older" / older.format(one=one, two=two), target / "newer" / newer.format(one=one, two=two)):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"{path}: {whose} build.rs\n\n" if whose else "x")
        for layout, stays in (("older", (f"debug/build/lib-a-{one}", f"debug/build/lib-a-{two}", f"other/debug/build/lib-a-{one}", f"other/debug/deps/liba-{one}.d",
                                         f"other/debug/deps/libliba-{one}.rlib", "other/debug/.fingerprint")), ("newer", ("debug/build/lib-a", "other/debug/build/lib-a"))):
            for link, to in (("one", "debug"), ("two", "other"), ("three/build", "debug/build"), ("four/deps", "other/debug/deps")):
                (target / layout / link).parent.mkdir(exist_ok=True)
                (target / layout / link).symlink_to(target / layout / to)  # what lies behind a link is not of this copy
            (target / layout / "four/build").mkdir()
            found = self.tool().loaded(target / layout, home)
            self.assertEqual(sorted(str(path.relative_to(target / layout)) for path in found), sorted(stays))

    def with_cargo(self) -> None:
        """For a test with the real one."""
        rustc = shutil.which("rustc")
        if not rustc and not os.environ.get("CI"):
            self.skipTest("no cargo here")
        self.tools = Path(subprocess.run([rustc, "--print", "sysroot"], check=True, capture_output=True, text=True).stdout.strip(), "bin")
        if not REAL:  # what stands in PATH may be rustup, which looks into the home folder
            self.a, self.b = ({**entry, "path": [str(self.tools)]} for entry in (self.a, self.b))

    def test_cargo_builds_again_all_that_is_of_the_worktree_itself(self) -> None:
        """It would not know better: a file that the build script wrote for the worktree before, and the program of that one, are
        still there, so the next one would pass here and fail anywhere else. What cargo loaded stays built."""
        self.with_cargo()
        self.private("some-org")
        library = self.tmp / "some-org-library"
        (library / "build.rs").write_text('fn main() { std::fs::write(std::env::var("OUT_DIR").unwrap() + "/made.rs", "pub fn answer() -> u32 { 42 }").unwrap(); }\n')
        (library / "src/lib.rs").write_text('include!(concat!(env!("OUT_DIR"), "/made.rs"));\n')
        self.git("add", "-A", root=library)
        self.git("commit", "-qm", "with a build script", root=library)
        self.write("build.rs", """fn main() { // it copies all of parts/, and deletes nothing
    let out = std::path::PathBuf::from(std::env::var("OUT_DIR").unwrap());
    for entry in std::fs::read_dir("parts").unwrap() { let path = entry.unwrap().path(); std::fs::copy(&path, out.join(path.file_name().unwrap())).unwrap(); }
}
""")
        self.write(".gitignore", "target/\n")
        self.write("parts/one.rs", "pub const ONE: u32 = 1;\n")
        self.write("parts/two.rs", "pub const TWO: u32 = 2;\n")
        self.write("src/lib.rs", 'include!(concat!(env!("OUT_DIR"), "/one.rs"));\ninclude!(concat!(env!("OUT_DIR"), "/two.rs"));\n')
        self.write("src/main.rs", 'fn main() { println!("{} {}", library::answer(), project::ONE); }\n')
        self.fetch(self.said("rev-parse", "main", root=library).strip())
        two = self.tmp / f"two-{self.mark}"
        shutil.copytree(self.root, two, symlinks=True)
        (two / "parts/two.rs").unlink()  # and its lib.rs still needs it
        for profile, option in (("debug", ""), ("release", "--release")):
            build = (f"cd target/{profile} 2>/dev/null && ls -d * */* | sed 's/-[0-9a-f]*//' | sort -u && cd ../..; "
                     f"cargo build --locked -v {option}")
            run = self.there("--only-there", "--on", self.a["name"], "sh", "-c", build)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertSays(run, "Compiling project ")
            run = self.there("--only-there", "--on", self.a["name"], "sh", "-c", build, root=two)
            stays = ["build", "build/library", "deps", "deps/liblibrary.rlib", "deps/liblibrary.rmeta", "deps/library.d"]
            self.assertIn((run.returncode, run.stdout.split()), [(101, stays), (101, stays[:2])], run.stderr)  # the second since cargo 1.100
            self.assertSays(run, "Fresh library ", r"error: couldn't .*/two\.rs")
        (two / "src/lib.rs").write_text('include!(concat!(env!("OUT_DIR"), "/one.rs"));\n')
        self.assertEqual(self.there("--on", self.a["name"], "cargo", "run", "--locked", "--quiet", root=two).stdout, "42 1\n")
        run = self.there("--on", self.a["name"], "-o", "target", "true")
        self.assertEqual((run.returncode, (self.root / "target").exists()), (66, False), run.stderr)

    def test_cargo_builds_there_with_a_private_repository(self) -> None:
        """The real cargo, where nobody has a login: it fails, and with the revision from the cache here it builds."""
        self.with_cargo()
        _, one, two = self.private("some-org")["some-org"]
        self.write("src/main.rs", 'fn main() { println!("{}", library::answer()); }\n')
        self.fetch(one)
        aside = self.tmp / "aside"
        (self.tmp / "cargo").rename(aside)
        build = ("--only-there", "--on", self.a["name"], "cargo", "run", "--locked", "--quiet")
        run = self.there(*build)
        self.assertEqual((run.returncode, run.stdout), (101, ""), run.stderr)
        self.assertRegex(run.stderr, rf"\n\S+: cargo on {self.a['name']} lacks some-org/library at {one[:8]} \(the cargo cache here does not "
                                     r"have it either\), and has no login to load it\. So --there is the cause: run the command here, without it\n$")
        aside.rename(self.tmp / "cargo")
        for revision, answer, there in ((one, "42\n", "what the cargo that failed left"), (two, "43\n", "the other revision"), (two, "43\n", "")):
            self.fetch(revision)
            if not there:
                self.far(f"rm -r {self.far_cargo}/git")
            run = self.there(*build)
            self.assertEqual((run.returncode, run.stdout), (0, answer), run.stderr)
            self.assertSays(run, rf"sent to {self.a['name']} for cargo, which has no login there: some-org/library at {revision[:8]}\n")
            run = self.there(*build)
            self.assertEqual((run.returncode, run.stdout), (0, answer), run.stderr)
            self.assertNotIn("for cargo", run.stderr, "it went a second time")
        db = f"{self.far_cargo}/git/db/library-*"
        self.assertNotRegex(self.far(f"git --git-dir=$(echo {db}) fsck 2>&1; echo $?"), "missing|broken|error|[1-9]$")

    def test_only_the_locked_revision_of_a_repository_goes(self) -> None:
        """Not what was before it, no other branch, no address, no settings; and only what the lock files that travel name."""
        ours, others = self.private("some-org", "other-org").values()
        cache, kept_back = self.in_cache("some-org", "0123456789abcdef"), self.in_cache("other-org", "aaaaaaaaaaaaaaaa")
        self.write(".gitignore", "old/\n")
        self.lock(("some-org", ours[0]), name="old/Cargo.lock")
        self.lock(("Some-Org", ours[1]), ("other-org", others[1]))
        self.lock(("some-org", ours[1]), name="tools/Cargo.lock")
        subprocess.run(["chmod", "-R", "a-w", str(cache)], check=True)  # it is only read
        run = self.there("true")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertSays(run, rf"sent to {self.a['name']} for cargo, which has no login there: some-org/library at {ours[1][:8]}\n")
        self.assertNotIn("other-org", run.stderr)
        self.assertEqual(self.far(f"ls {self.far_cargo}/git/db"), cache.name)
        wanted = self.said("rev-list", "--objects", "--no-walk", ours[1], root=cache)
        self.assertEqual(sorted(self.objects(cache.name)), sorted(line.split()[0] for line in wanted.splitlines()))
        self.assertEqual(self.far(f"cd {self.a['folder']} && grep -rl dummy-token test-{self.mark} work/*-{self.mark}-*"), "")
        self.assertEqual(self.far(f"cat {self.far_cargo}/git/db/{cache.name}/config; ls -d {self.a['folder']}/work/*-{self.mark}-*.cargo"),
                         "[core]\n\tbare = true\n\trepositoryformatversion = 0")
        self.assertNotIn("the cause", self.there("sh", "-c", "exit 101").stderr, "no cargo looked for it")
        tried = f"mkdir -p $CARGO_HOME/git/db/{kept_back.name}/objects; exit"  # what a cargo leaves that got nothing
        for code, sure in ((101, "So"), (2, "If the command needs it,")):  # make hides the code of cargo
            self.assertRegex(self.there("sh", "-c", f"{tried} {code}").stderr,
                             rf"lacks other-org/library at {others[1][:8]} \(its entry in the list does not take this repository\), and has no "
                             rf"login to load it\. {sure} --there is the cause: run the command here, without it\n$")
        self.assertNotIn("the cause", self.there("true").stderr, "it did not fail")
        self.assertNotIn("the cause", self.there("sh", "-c", "kill -9 $$").stderr)

    def test_a_revision_that_is_too_large_or_not_whole_stays_here(self) -> None:
        _, one, two = self.private("some-org")["some-org"]
        cache = self.in_cache("some-org", "0123456789abcdef")
        tried = ("--on", self.a["name"], "sh", "-c", f"mkdir -p $CARGO_HOME/git/db/{cache.name}/objects; exit 101")
        self.lock(("some-org", two))
        run = self.there(*tried, MOST=300)
        self.assertRegex(run.stderr, rf"lacks some-org/library at {two[:8]} \(0 MB go only with --big\), .* So --there is the cause: .*\n$")
        self.assertSays(self.there("--big", *tried, MOST=300), "sent to .* for cargo")
        for file in [*cache.glob("objects/pack/*")]:
            file.chmod(0o600)
        packs = [(file, file.read_bytes()) for file in cache.glob("objects/pack/*.pack")]
        for file, _ in packs:
            file.unlink()
        for file, content in packs:
            subprocess.run(["git", "-C", str(cache), "unpack-objects", "-q"], input=content, env=self.env, check=True)
        blob = self.said("rev-parse", f"{one}:src/lib.rs", root=cache).strip()
        (cache / "objects" / blob[:2] / blob[2:]).unlink()
        self.lock(("some-org", one))
        self.assertSays(self.there(*tried), rf"at {one[:8]} \(git here cannot pack it\)")

    def test_jobs_at_once_and_a_broken_line_leave_the_cache_whole(self) -> None:
        """They wait for the lock that cargo itself takes."""
        revisions = self.private("some-org")["some-org"]
        cache = self.in_cache("some-org", "0123456789abcdef")
        there = f"{self.far_cargo}/git/db/{cache.name}"
        self.lock(("some-org", revisions[1]))
        holder = subprocess.Popen([shutil.which("ssh", path=self.env["PATH"]), "-T", "-oBatchMode=yes", self.a["ssh"],
                                   f"mkdir -p {self.far_cargo} && flock {self.far_cargo}/.package-cache sh -c 'echo up; cat'"],
                                  env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.procs.append(holder)
        self.assertEqual(holder.stdout.readline(), b"up\n")
        two = self.worktree("two")
        (two / "Cargo.lock").write_text((self.root / "Cargo.lock").read_text())
        waits = "waits until another cargo over there has loaded what it needs"
        for end in (lambda proc: proc.terminate(), lambda proc: os.kill(self.lines(proc)[0], signal.SIGKILL)):
            proc = self.start("--only-there", "--on", self.a["name"], "touch", "ran")
            wait_until(lambda: waits in proc.log.read_text(), what="the wait")
            end(proc)
            self.assertIn(proc.wait(WAIT), (143, 69), proc.log.read_text())
        self.assertEqual(self.far(f"ls -d {there} {self.tree()}/ran 2>/dev/null"), "")
        jobs = [self.start("--only-there", "--wait", "30", "--on", self.a["name"], "true", root=root) for root in (self.root, two)]
        wait_until(lambda: all(waits in job.log.read_text() for job in jobs), what="both to wait")
        self.assertEqual(self.far(f"ls -d {there} 2>/dev/null"), "")
        holder.communicate(b"")
        for job in jobs:
            self.assertEqual(job.wait(WAIT), 0, job.log.read_text())
        self.assertEqual(len(self.objects(cache.name)), 5)
        self.assertNotRegex(self.far(f"git --git-dir={there} fsck 2>&1; ls {there}/objects/pack | grep tmp"), "missing|broken|error|tmp")

    def cut(self, size: int) -> None:
        """The line to the first computer breaks after so many bytes of the next files that go there."""
        self.hosts["host-a"]["cut"] = size
        self.know(self.a)
        if os.path.exists(self.tmp / "hosts.json.cut"):
            os.rmdir(self.tmp / "hosts.json.cut")

    def test_a_line_that_breaks_on_the_way_to_cargo_leaves_nothing_there(self) -> None:
        if REAL:
            self.skipTest("the stand-in breaks the line at a certain byte")
        self.private("some-org")
        large = self.tmp / "some-org-library"
        (large / "large.txt").write_text("\n".join(hashlib.sha256(str(index).encode()).hexdigest() for index in range(8000)))
        self.git("add", "-A", root=large)
        self.git("commit", "-qm", "large", root=large)
        cache = self.in_cache("some-org", "0123456789abcdef")
        self.lock(("some-org", self.said("rev-parse", "main", root=large).strip()))
        for cut in (400, 100000, 280000):  # the names, the pack, and almost all of it
            with self.subTest(cut=cut):
                self.cut(cut)
                run = self.there("sh", "-c", f"ls -A $CARGO_HOME; mkdir -p $CARGO_HOME/git/db/{cache.name}; exit 101")
                self.assertEqual((run.returncode, run.stdout), (101, "" if cut == 400 else "git\n"), run.stderr)
                self.assertRegex(run.stderr, r"\(the copy failed: .*\), .* So --there is the cause: .*\n$")
                self.assertEqual(self.far(f"cd {self.far_cargo} && find . -type f"), "")
        self.assertSays(self.there("true"), "sent to a for cargo")
        self.assertEqual(len(self.objects(cache.name)), 6)

    # --- how it runs --------------------------------------------------------------------------------

    def test_it_runs_in_the_same_folder_with_the_same_arguments(self) -> None:
        self.write("deep/er/x.txt")
        arguments = ["a b", "", "$HOME", "`id`", "'", '"', "\\", "*", "~", "ü", "new\nline", "-x", "--there", "--", "{}", "%s"]
        run = self.there("--", "python3", "-c", FACTS, *arguments, root=self.root / "deep" / "er", input="not for it")
        self.assertEqual(run.returncode, 0, run.stderr)
        facts = json.loads(run.stdout)
        self.assertEqual(facts["arguments"], arguments)
        self.assertRegex(facts["folder"], rf"/{self.tree()}/deep/er$")
        self.assertEqual(facts["input"], "")

    def test_no_variable_goes_along_but_the_named_ones(self) -> None:
        aside = f"{self.a['folder']}/test-{self.mark}"
        self.far(f"mkdir -p {aside} && printf '#!/bin/sh\\necho from the list\\n' > {aside}/tool-of-ours && chmod +x {aside}/tool-of-ours")
        self.know({**self.a, "env": {"CACHE": "~/cache", "WORDS": "a ~ b", "BOTH": "list"}, "path": [f"~/{aside}"]})
        mine = {"TOKEN_OF_THIS_COMPUTER": "x", "GIVEN": "a 'b' \"c\"\n$d", "BOTH": "caller", "CARGO_BUILD_JOBS": "99"}
        run = self.there("-e", "GIVEN", "-e", "BOTH", "python3", "-c", FACTS, env=mine)
        env, home = json.loads(run.stdout)["env"], self.far("echo $HOME")
        self.assertEqual([env.get(name) for name in ("GIVEN", "BOTH", "CACHE", "WORDS", "HOME")],
                         [mine["GIVEN"], "caller", f"{home}/cache", "a ~ b", home])
        jobs = self.a["jobs"]
        self.assertEqual([env.get(name) for name in ("CARGO_BUILD_JOBS", "CMAKE_BUILD_PARALLEL_LEVEL", "GOFLAGS")],
                         [str(jobs), str(jobs), f"-p={jobs}"])
        self.assertNotIn("TOKEN_OF_THIS_COMPUTER", env)
        self.assertEqual([name for name in env if name.startswith("SWE_")], ["SWE_BUILD_SLOT_SENT"])
        self.assertEqual(self.there("tool-of-ours").stdout, "from the list\n")
        self.assertEqual(self.there("-e", "NOT_SET", "true").returncode, 64)

    def test_a_test_that_passed_leaves_nothing_in_the_memory_that_jobs_share_there(self) -> None:
        """Only where something limits a job and its temporary folder lies in memory."""
        failed, shows = "-o tmp_path_retention_policy=failed", ["python3", "-c", "import os; print(os.environ.get('PYTEST_ADDOPTS'))"]
        self.write("tool.py", self.script.read_text())
        free = {name: value for name, value in self.a.items() if name != "limit"}
        for computer, folder, told in (({**free, "limit": ["env"]}, "/dev/shm", failed), ({**free, "limit": ["env"]}, "/var/tmp", None),
                                       (free, "/dev/shm", None)):
            self.know({**computer, "env": {"TMPDIR": folder}})
            for given in None, "-x":
                more = {"env": {"PYTEST_ADDOPTS": given}} if given else {}
                for inside in [], ["python3", "tool.py", "--no-slot"]:
                    with self.subTest(limit=computer.get("limit"), folder=folder, given=given, inside=inside):
                        run = self.there("--only-there", *(["-e", "PYTEST_ADDOPTS"] if given else []), *inside, *shows, **more)
                        self.assertEqual((run.returncode, run.stdout), (0, f"{' '.join(filter(None, (told, given))) or None}\n"), run.stderr)

    def test_the_exit_code_is_that_of_the_command(self) -> None:
        for code in (1, 64, 66, 69, 75, 143, 255):  # also those that --there and ssh use themselves
            run = self.there("--only-there", "sh", "-c", f"echo it ran; exit {code}")
            self.assertEqual((run.returncode, run.stdout), (code, "it ran\n"), run.stderr)
        self.assertEqual(self.there("--only-there", "sh", "-c", "kill -9 $$").returncode, 137)
        self.assertEqual(self.there("--only-there", "no-such-program").returncode, 127)
        self.assertEqual(self.there("--only-there", "./a.txt").returncode, 126)

    def test_output_comes_back_as_it_is(self) -> None:
        run = self.there("sh", "-c", "echo out; echo err >&2")
        self.assertEqual(run.stdout, "out\n")
        self.assertIn("\nerr\n", run.stderr)
        code = "import random, sys; random.seed(7); sys.stdout.buffer.write(random.randbytes(3 << 20))"
        run = subprocess.run(self.command(("python3", "-c", code), {}), cwd=self.root, env=self.env, capture_output=True, timeout=WAIT)
        here = subprocess.run([sys.executable, "-c", code], capture_output=True).stdout
        self.assertEqual(hashlib.sha256(run.stdout).hexdigest(), hashlib.sha256(here).hexdigest())

    def test_the_note_behind_the_output_is_found_in_any_pieces(self) -> None:
        run = subprocess.run([sys.executable, "-c", PIECES, str(self.script)], capture_output=True, timeout=WAIT)
        *outputs, one, _ = run.stdout.split(b"\n")
        self.assertEqual((run.returncode, set(outputs)), (0, {ast.literal_eval(one.decode())}), run.stderr)

    def test_a_reader_that_stops_ends_the_command(self) -> None:
        word = f"yes-{self.mark}"
        line = f"{shlex.join(self.command(('yes', word), {}))} | head -n 1; exit ${{PIPESTATUS[0]}}"
        run = subprocess.run(["bash", "-c", line], cwd=self.root, env=self.env, capture_output=True, text=True, timeout=WAIT)
        self.assertEqual((run.stdout, run.returncode), (f"{word}\n", 141), run.stderr)
        self.assertEqual(self.far(f"pgrep -fc '^yes {word}$'"), "0")

    def test_results_come_back_only_when_they_are_named(self) -> None:
        self.write("sub/x.txt")
        (self.root / "sub").chmod(0o700)
        job = ("mkdir -p out/deep && printf 'a\\0b' > out/deep/r.bin && echo text > '#report one.txt' && echo no > unnamed.txt && "
               "chmod 755 out/deep/r.bin && ln -s deep/r.bin out/link && echo made > sub/made.txt")
        run = self.there("-o", "../out", "-o", "../#report one.txt", "-o", "made.txt", "sh", "-c", f"cd .. && {job}", root=self.root / "sub")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((self.root / "out/deep/r.bin").read_bytes(), b"a\0b")
        self.assertTrue(os.access(self.root / "out/deep/r.bin", os.X_OK))
        self.assertEqual(os.readlink(self.root / "out/link"), "deep/r.bin")
        self.assertEqual([(self.root / name).read_text() for name in ("#report one.txt", "sub/made.txt")], ["text\n", "made\n"])
        self.assertFalse((self.root / "unnamed.txt").exists())
        self.assertEqual((self.root / "sub").stat().st_mode & 0o777, 0o700, "a folder here got the rights of the one over there")

    def test_a_result_that_does_not_come_back_is_said(self) -> None:
        run = self.there("-o", "missing.txt", "-o", "there.txt", "sh", "-c", "echo x > there.txt")
        self.assertEqual(run.returncode, 66, run.stderr)
        self.assertSays(run, "no result: missing.txt is not there")
        self.assertTrue((self.root / "there.txt").exists(), "the other one did not come")
        self.assertEqual(self.there("-o", "missing.txt", "sh", "-c", "exit 3").returncode, 3, "the command's own code is lost")
        large = ("-o", "large.bin", "sh", "-c", "head -c 3000000 /dev/urandom | tee large.bin | sha256sum")
        run = self.there(*large, MOST_BACK=1e6)
        self.assertEqual(run.returncode, 66, run.stderr)
        self.assertSays(run, "no result: 3 MB, and more than 1 come back only with --big")
        self.assertFalse((self.root / "large.bin").exists())
        run = self.there("--big", *large, MOST_BACK=1e6)
        self.assertEqual((run.returncode, run.stdout.split()[0]), (0, hashlib.sha256((self.root / "large.bin").read_bytes()).hexdigest()), run.stderr)

    # --- how it ends --------------------------------------------------------------------------------

    def stubborn(self, nap: str) -> tuple[str, ...]:
        """Four processes that a SIGTERM does not end, one of them in a session of its own and without its parent."""
        aside = f"(setsid sleep {nap} &);" if REAL or HAS_SYSTEMD else f"sleep {nap} &"
        return "sh", "-c", f"trap '' TERM; sleep {nap} & sleep {nap} & {aside} echo up; wait; sleep {nap} & sleep {nap}"

    def test_a_cancel_ends_every_process_there(self) -> None:
        for signum, code in ((signal.SIGTERM, 143), (signal.SIGINT, 130), (signal.SIGHUP, 129)):
            with self.subTest(signum=signum):
                nap = self.nap()
                proc = self.start("--only-there", *self.stubborn(nap))
                wait_until(lambda: self.alive(nap) == 3, what="the command")
                self.assertIn("up\n", proc.log.read_text(), "the output did not come while the command ran")
                begun = time.monotonic()
                proc.send_signal(signum)
                self.assertEqual(proc.wait(WAIT), code, proc.log.read_text())
                self.assertGreater(time.monotonic() - begun, 0.9, "nobody got the time to end by itself")
                self.assertEqual(self.alive(nap), 0)
                self.assertRegex(proc.log.read_text(), r"stopped over there after .*\n\S+-build-slot: cancelled\n$")

    def test_a_cancelled_command_can_end_by_itself(self) -> None:
        nap = self.nap()
        proc = self.start("--only-there", "sh", "-c", f"trap 'echo bye; exit 0' TERM; echo up; sleep {nap} & wait")
        wait_until(lambda: "up\n" in proc.log.read_text(), what="the command")
        proc.terminate()
        self.assertEqual(proc.wait(WAIT), 143)
        self.assertIn("\nbye\n", proc.log.read_text())
        self.assertEqual(self.alive(nap), 0)

    def test_a_second_cancel_does_not_wait(self) -> None:
        nap = self.nap()
        self.env["SWE_BUILD_SLOT_GRACE"] = "8"
        proc = self.start("--only-there", *self.stubborn(nap))
        wait_until(lambda: "up\n" in proc.log.read_text(), what="the command")
        proc.terminate()
        time.sleep(1)
        self.assertIsNone(proc.poll())
        proc.terminate()
        begun = time.monotonic()
        self.assertEqual(proc.wait(WAIT), 143)
        self.assertLess(time.monotonic() - begun, 3)
        self.assertIn("ends by itself within 3 minutes", proc.log.read_text())
        wait_until(lambda: self.alive(nap) == 0, what="the processes to end")

    def test_a_caller_that_is_killed_leaves_nothing_there(self) -> None:
        nap = self.nap()
        proc = self.start("--only-there", *self.stubborn(nap))
        wait_until(lambda: self.alive(nap) == 3, what="the command")
        proc.kill()
        proc.wait()
        wait_until(lambda: self.alive(nap) == 0, what="the processes to end")

    def lines(self, proc: subprocess.Popen) -> list[int]:
        return [int(pid) for pid in Path(f"/proc/{proc.pid}/task/{proc.pid}/children").read_text().split()]

    def test_a_line_that_breaks_ends_the_command_there(self) -> None:
        nap = self.nap()
        proc = self.start("--only-there", *self.stubborn(nap))
        wait_until(lambda: self.alive(nap) == 3, what="the command")
        line, = self.lines(proc)
        os.kill(line, signal.SIGKILL)
        self.assertEqual(proc.wait(WAIT), 69, proc.log.read_text())
        self.assertIn(" was lost while the command ran", proc.log.read_text())
        wait_until(lambda: self.alive(nap) == 0, what="the processes to end")

    def test_a_silent_line_ends_the_command_there(self) -> None:
        nap = self.nap()
        proc = self.start("--only-there", *self.stubborn(nap), SILENCE=2.0)
        wait_until(lambda: self.alive(nap) == 3, what="the command")
        time.sleep(3)
        self.assertEqual(self.alive(nap), 3, "it ended although signs of life came")
        both = [proc.pid, *self.lines(proc)]
        for signum in (signal.SIGSTOP, signal.SIGCONT):
            for pid in both:
                os.kill(pid, signum)
            time.sleep(1)
        self.assertEqual(self.alive(nap), 3, "it ended although the line was silent only for a moment")
        for pid in both:
            os.kill(pid, signal.SIGSTOP)
        try:
            wait_until(lambda: self.alive(nap) == 0, what="the processes to end")
        finally:
            for pid in both:
                os.kill(pid, signal.SIGCONT)
        self.assertEqual(proc.wait(WAIT), 69, proc.log.read_text())
        self.assertIn("(nothing was heard from here any more)", proc.log.read_text())

    def test_a_slow_line_has_three_minutes(self) -> None:
        """Both ends: the program over there, and ssh here. That a closed line ends the job at once, the tests above show: they do
        not wait that long."""
        tool = self.tool()
        self.assertEqual(tool.SILENCE, 180)
        options = dict(re.findall(r"-o(ServerAlive\w+)=(\d+)", " ".join(tool.ssh({"name": "x"}))))
        self.assertGreaterEqual(int(options["ServerAliveInterval"]) * int(options["ServerAliveCountMax"]), 120)
        self.assertLess(WAIT, tool.SILENCE)

    def test_what_the_command_leaves_running_ends_with_it(self) -> None:
        if not REAL and not HAS_SYSTEMD:
            self.skipTest("no systemd for this user")
        nap = self.nap()
        run = self.there("--only-there", "sh", "-c", f"(setsid sleep {nap} >/dev/null 2>&1 &); sleep 0.5; exit 5")
        self.assertEqual(run.returncode, 5, run.stderr)
        self.assertEqual(self.alive(nap), 0)

    def test_too_much_memory_ends_the_command(self) -> None:
        """A limit of its own, so that nobody else over there is touched."""
        if not REAL and not HAS_SYSTEMD:
            self.skipTest("no systemd for this user")
        limit, hog = [*SCOPE, "--property=MemoryMax=80M", "--property=MemorySwapMax=0", "--"], ["python3", "-c", "x = bytearray(300 << 20)"]
        run = self.there("--only-there", "sh", "-c", f"{shlex.join([*limit, *hog])}; exit 143")
        self.assertEqual(run.returncode, 143, "the memory of another job in the same slice counted")
        self.know({**self.a, "limit": limit})
        run = self.there("--only-there", *hog)
        self.assertEqual(run.returncode, 137, run.stderr)
        self.assertSays(run, r"exit code 137, .* and at most (7\d|80) MB of its 80 MB of memory \(ended for memory, or killed\)")
        nap = self.nap()  # a part of the job is ended, and the rest would go on, as make or cargo do
        run = self.there("--only-there", "sh", "-c", f"{shlex.join(hog)}; echo went on; sleep {nap}")
        self.assertEqual(run.returncode, 137, run.stderr)
        self.assertEqual(self.alive(nap), 0)

    def test_a_run_that_needs_more_than_a_job_gets_there_goes_elsewhere(self) -> None:
        small, large = {**self.a, "memory_gb": 0.05}, {**self.b, "memory_gb": 0.2}
        self.know(small, large)
        for options, runs in ((["--memory", "40M"], ""), (["--memory", "100M"], large["name"]), (["--memory=100M", "--big"], large["name"])):
            self.assertSays(self.there("--only-there", *options, "true"), f"runs on {runs}")
        run = self.there("--there", "--only-there", "true", option=("--memory", "100M"))
        self.assertSays(run, f"runs on {large['name']}")
        run = self.there("--memory", "1G", "pwd")
        self.assertEqual((run.returncode, run.stdout), (0, f"{self.root}\n"), run.stderr)
        self.assertRegex(run.stderr, rf"^\S+: no job gets 1 GB of memory on {small['name']}, {large['name']}: it runs here\n"
                                     r"\S+: nothing limits this run to 1 GB: SWE_JOBS_SLICE is empty\n$")
        run = self.there("--memory", "3", "true")
        self.assertEqual((run.returncode, run.stdout), (64, ""))
        self.assertSays(run, "--memory needs a size such as 3G or 500M, and not '3'; ")

    def test_the_memory_of_a_job_is_what_it_needs_itself(self) -> None:
        """Not the files that the kernel keeps for it as long as there is room: with them every long build shows its limit."""
        if not REAL and not HAS_SYSTEMD:
            self.skipTest("no systemd for this user")
        aside = f"{self.far('echo $HOME')}/{self.a['folder']}/test-{self.mark}"
        if not REAL:
            aside = f"/var/tmp/there-test-{self.mark}"  # on a disk: a file in /tmp may be memory itself
            self.addCleanup(self.far, f"rm -r {aside}")
        self.far(f"mkdir -p {aside} && truncate -s 400M {aside}/large.bin")
        reads = f"x = bytearray(60 << 20); f = open('{aside}/large.bin', 'rb')\nwhile f.read(1 << 20): pass\nimport time; time.sleep(1)"
        for limit, text in ((["--property=MemoryMax=200M"], "of its 200 MB "), ([], "(of its .* GB )?")):  # the user may have one
            if REAL and not limit:
                continue  # never a job without a limit there
            self.know({**self.a, "limit": [*SCOPE, *limit, "--"]})
            run = self.there("--only-there", "python3", "-c", reads)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertSays(run, rf"exit code 0, \d+ s of processor and at most [67]\d MB {text}of memory\n")
            note = self.far(f"cat {self.copy()}.start")
            self.assertGreater(int(re.search(r"memory.peak (\d+)", note)[1]), 150 << 20, "the kernel kept no files, so this shows nothing")

    # --- which computer -----------------------------------------------------------------------------

    def test_a_computer_that_is_off_is_passed_by(self) -> None:
        off = {**self.a, "name": "gone", "ssh": NOBODY}
        self.know(off, self.a)
        run = self.there("--only-there", "pwd")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertSays(run, rf"gone: not reachable: ssh: connect to host {NOBODY} port 22: .*\n", rf"runs on {self.a['name']}")
        self.know(off)
        run = self.there("pwd")
        self.assertEqual((run.returncode, run.stdout), (0, f"{self.root}\n"), run.stderr)
        self.assertSays(run, "no other computer has a place: it runs here\n")
        run = self.there("--only-there", "touch", "ran")
        self.assertEqual(run.returncode, 75, run.stderr)
        self.assertSays(run, "no other computer has a place; the command did not run\n")
        self.assertFalse((self.root / "ran").exists())

    def test_one_that_does_not_answer_holds_nobody_up(self) -> None:
        self.hosts["host-a"]["delay"] = 30
        self.know(self.a, self.b) if not REAL else self.know(self.a)
        run = self.there("--only-there", "true", ASK=0.01 if REAL else 3.0)
        self.assertSays(run, rf"{self.a['name']}: no answer in \d s\n")
        self.assertEqual(run.returncode, 75 if REAL else 0, run.stderr)

    def test_a_connection_that_is_closed_at_once_is_called_so(self) -> None:
        ssh = self.tmp / "bin/ssh"
        ssh.unlink(missing_ok=True)
        silent_ssh(ssh)
        self.know(self.a)
        self.assertIn(": no: not reachable: the connection was closed at once; takes ", self.there("--status").stdout)
        ssh.unlink()  # the real one now, which is silent only when the reset comes early enough
        if not shutil.which("ssh"):
            self.skipTest("no ssh here")
        port, closed = closing_server(self)
        self.know(*({**self.a, "name": f"n{number}", "ssh": "x@127.0.0.1", "port": port} for number in range(40)))
        said = [line.partition(": ")[2].partition("; takes")[0] for line in self.there("--status", ASK=40.0).stdout.splitlines()]
        self.assertEqual((len(said), len(closed)), (40, 40))
        self.assertEqual([text for text in said if not re.fullmatch("no: not reachable: (the connection was closed at once|"
                                                                    ".*: Connection reset by peer)", text)], [])

    def test_all_are_asked_at_once(self) -> None:
        if REAL:
            self.skipTest("the stand-in answers only when all four are asked")
        for host in self.hosts.values():
            host["together"] = 4
        self.know(self.a, self.b, {**self.a, "name": "c"}, {**self.a, "name": "d"})
        self.assertEqual(self.there("--status", ASK=30).stdout.count("places free"), 4)

    def test_it_takes_the_one_with_the_most_free_places(self) -> None:
        if REAL:
            self.skipTest("the stand-in has two computers")
        a, b = ({**{name: value for name, value in computer.items() if name != "locks"}, "places": 2} for computer in (self.a, self.b))
        self.hosts["host-b"]["uname"] = b["host"] = "another"
        self.know(a, b)
        nap = self.nap()
        self.start("--only-there", "--on", a["name"], "sleep", nap)
        wait_until(lambda: self.alive(nap, a) == 1, what="the command")
        self.assertSays(self.there("true", root=self.worktree("two")), rf"runs on {b['name']}, place 1 of 2")
        three = self.worktree("three")
        self.assertSays(self.there("--on", a["name"], "true", root=three), rf"runs on {a['name']}, place 2 of 2")
        self.assertSays(self.there("true", root=three), rf"runs on {a['name']}, place 2 of 2")  # what it built is there already
        self.assertSays(self.there("true", root=self.worktree("four")), rf"runs on {b['name']}, place 1 of 2")  # each has a copy
        self.far("rm -r builds/work", b)
        self.assertSays(self.there("true", root=self.worktree("five")), rf"runs on {a['name']}, place 2 of 2")  # only this one has

    def test_all_users_of_a_computer_share_its_places(self) -> None:
        """One job as each of two users, and a third one has to wait."""
        naps = [self.nap(), self.nap()]
        jobs = []
        for computer, nap, root in ((self.a, naps[0], self.root), (self.b, naps[1], self.worktree("two"))):
            jobs.append(self.start("--only-there", "--on", computer["name"], "sleep", nap, root=root))
            wait_until(lambda: self.alive(nap, computer) == 1, what="the command")
        third = self.worktree("three")
        run = self.there("--only-there", "touch", "ran", root=third)
        self.assertEqual(run.returncode, 75, run.stderr)
        for computer in (self.a, self.b):
            self.assertSays(run, rf"{computer['name']}: all 2 places are busy\n")
        run = self.there("pwd", root=third)
        self.assertEqual((run.returncode, run.stdout), (0, f"{third}\n"), run.stderr)
        waiting = self.start("--only-there", "--wait", "50", "echo", "got it", root=third)
        wait_until(lambda: "waits up to 50 s for a place there" in waiting.log.read_text(), what="the wait")
        self.assertRegex(self.there("--status").stdout, "no: all 2 places are busy; .* GB of memory")
        time.sleep(1)
        self.assertIsNone(waiting.poll())
        jobs[1].terminate()
        self.assertEqual(waiting.wait(WAIT), 0, waiting.log.read_text())
        self.assertRegex(waiting.log.read_text(), rf"runs on {self.a['name']}|runs on {self.b['name']}")
        self.assertEqual(waiting.log.read_text().count("places are busy"), 2, "it says the same again and again")

    def test_a_computer_sends_nothing_to_itself(self) -> None:
        """The same list is on every computer, so each one finds itself in it."""
        if REAL:
            self.skipTest("the stand-in plays the computer that calls, too")
        own = {"HOST": self.a["host"]}
        self.assertHere(self.there("pwd", **own), f"only this computer of the list takes some-org/thing-{self.mark}")
        self.assertHere(self.there("--on", "a", "pwd", **own), "a is this computer")
        self.assertEqual(self.there("--only-there", "touch", "ran", **own).returncode, 75)
        self.assertFalse((self.root / "ran").exists())
        self.assertRegex(self.there("--status", **own).stdout, r"^a: this computer, see \S+-build-slot --status; takes some-org/\*\nb: this")
        self.assertEqual(self.calls(), [], "it asked itself")
        self.hosts["host-b"]["uname"] = "another"
        self.know(self.a, {**self.b, "host": "another"})
        self.assertSays(self.there("true", **own), "runs on b, ")
        self.assertEqual(set(self.calls()), {"host-b"})

    def test_a_wrong_host_name_in_the_list_is_said(self) -> None:
        """With it that computer would not know its own entry."""
        self.know({**self.a, "host": "wrong"})
        run = self.there("--only-there", "true")
        self.assertEqual(run.returncode, 75, run.stderr)
        self.assertSays(run, rf"{self.a['name']}: `hostname` prints {re.escape(self.a['host'])} there, and the list says wrong\n")

    def on(self, computer: dict, *words: str, env: str = "") -> str:
        """The command, as this computer itself runs it for its own user, with the same list."""
        folder = f"{self.a['folder']}/test-{self.mark}"
        files = {"tool.py": self.script.read_text(), "config.json": '{"computers": "computers.json"}',
                 "computers.json": (self.tmp / "computers.json").read_text()}
        self.far(f"mkdir -p {folder}", computer)
        for name, text in files.items():
            self.far(f"cat > {folder}/{name} <<'END OF {self.mark}'\n{text}\nEND OF {self.mark}", computer)
        env += " SWE_BUILD_SLOT_DIR=queue" if REAL else ""
        return f"cd {folder} && {env} SWE_CONFIG=config.json SWE_JOBS_SLICE= python3 tool.py {shlex.join(words)}"

    def test_own_and_sent_jobs_share_the_places(self) -> None:
        """One job of the computer itself and one that was sent have both places, whoever comes third."""
        alone = {**{name: value for name, value in self.a.items() if name != "locks"}, "places": 2}
        for computers in ((self.a, self.b), (alone,)):  # shared by all users, and those of this user
            if REAL and len(computers) == 1:
                continue  # the user over there may have jobs of its own
            with self.subTest(computers=len(computers)):
                self.know(*computers)
                first, last, own, sent = computers[0], computers[-1], self.nap(), self.nap()
                if not REAL:  # as a build leaves it whose build-slot was killed, and other processes have its numbers now
                    self.far(f"mkdir -p .cache/build-slot && printf 'x\\n%s\\nold\\n' {os.getpid()} > .cache/build-slot/slot-1.owner", first)
                self.far(f"({self.on(first, 'sleep', own)}) >/dev/null 2>&1 &", first)
                wait_until(lambda: self.alive(own, first) == 1, what="the job of the computer itself")
                job = self.start("--only-there", "--on", last["name"], "sleep", sent)
                wait_until(lambda: self.alive(sent, last) == 1, what="the job that is sent")
                self.assertRegex(job.log.read_text(), "place 2 of 2")
                run = self.there("--only-there", "true", root=self.worktree(f"third-{len(computers)}"))
                self.assertEqual(run.returncode, 75, run.stderr)
                self.assertSays(run, f"{first['name']}: all 2 places are busy")
                said = self.far(f"{self.on(first, 'true', env='SWE_BUILD_SLOT_TIMEOUT=1')} 2>&1; echo $?", first)
                self.assertRegex(said, r"(?s)position 1 in the queue, 2 of 2 slots busy.*no slot after 1s.*\n75$")
                said = self.far(self.on(first, "--status"), first)
                self.assertRegex(said, r"slot 0: busy  sleep, wrapper pid \d+, build pid \d+\n"
                                       r"slot 1: busy  with a job of another user, or one that another computer sent\n")
                self.assertEqual("the places of this computer in" in said, len(computers) == 2)
                self.far(f"pkill -f '^sleep {own}$'", first)
                self.assertEqual(self.there("--only-there", "--wait", "20", "true", root=self.worktree(f"next-{len(computers)}")).returncode, 0)
                job.terminate()
                job.wait(WAIT)

    def test_a_job_that_was_sent_goes_no_further(self) -> None:
        """Neither to another computer nor to a second place: it has one, and here that is the only one."""
        aside = f"{self.a['folder']}/test-{self.mark}"
        home = self.far(f"mkdir -p {aside}/one && touch {aside}/one/place-1.lock && echo $HOME")
        here = {**self.a, "locks": f"{home}/{aside}/one", "path": [str(self.tmp / "bin")]}
        here.pop("places", None)
        self.write("tool.py", self.script.read_text())
        self.write("config.json", '{"computers": "computers.json"}')
        self.write("computers.json", json.dumps({"computers": [here, {**self.b, "host": "elsewhere"}]}))
        inner = "SWE_BUILD_SLOT_TIMEOUT=2 python3 tool.py"
        for options in ("--there", "--there --only-there -o x", "", "--no-slot"):
            with self.subTest(options=options):
                run = self.there("--only-there", "--on", here["name"], "-e", "SWE_CONFIG", "-e", "STAND_IN", "sh", "-c",
                                 f"{inner} {options} pwd", env={"SWE_CONFIG": "config.json"})
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(run.stdout, f"{home}/{self.tree()}\n")
                self.assertEqual(run.stderr.count("it goes no further: it runs here"), "--there" in options)
                self.assertNotIn("waiting for", run.stderr)
        self.assertEqual(set(self.calls()), set() if REAL else {"host-a"})

    def test_its_own_builds_take_the_places_of_the_list(self) -> None:
        """Without --there: a nested call has its place already, a lower limit holds, and a folder that is no use stops nobody."""
        config = {"SWE_CONFIG": str(self.tmp / "config.json")}
        locks = self.tmp / "places"
        locks.mkdir()
        (locks / "place-1.lock").touch(0o444)
        entry = {**self.a, "host": os.uname().nodename, "locks": str(locks)}
        plain = [sys.executable, str(self.script)]

        def own(*words: str, **env: str) -> subprocess.CompletedProcess:
            return subprocess.run([*plain, *words], env={**self.env, **config, **env}, cwd="/", capture_output=True, text=True,
                                  timeout=WAIT)

        self.know(entry)
        run = own(*plain, *plain, "echo", "in one place", SWE_BUILD_SLOT_TIMEOUT="5")
        self.assertEqual((run.returncode, run.stdout, run.stderr), (0, "in one place\n", ""))
        self.assertIn(f"1 slots: the places of this computer in {locks}\nslot 0: free\n", own("--status").stdout)
        ended = own("sh", "-c", "echo $BUILD_SLOT_HOLDER").stdout.strip()
        take = "import fcntl, sys, time; f = open(sys.argv[1]); fcntl.flock(f, fcntl.LOCK_EX); print('up', flush=True); time.sleep(60)"
        self.procs.append(subprocess.Popen([sys.executable, "-c", take, str(locks / "place-1.lock")], stdout=subprocess.PIPE))
        self.assertEqual(self.procs[-1].stdout.readline(), b"up\n")
        run = own("echo", "x", BUILD_SLOT_HOLDER=ended, SWE_BUILD_SLOT_TIMEOUT="1")  # a daemon that an ended build left behind
        self.assertEqual((run.returncode, run.stdout), (75, ""), "it took the place of another user for its own")
        self.procs[-1].terminate()
        self.procs[-1].communicate()
        (locks / "place-2.lock").touch()
        self.assertIn(", 2 slots: ", own("--status").stdout)
        self.assertIn(", 1 slots: ", own("--status", SWE_BUILD_SLOT_MAX="1").stdout)
        self.assertIn(", 2 slots: ", own("--status", SWE_BUILD_SLOT_MAX="9").stdout)
        self.assertEqual(sorted(path.name for path in locks.iterdir()), ["place-1.lock", "place-2.lock"])
        here = {"option": (), "HOST": os.uname().nodename, "MORE_AFTER": 0.1}  # it has room, and still there is no more
        self.assertNotIn("one more", self.there("--status", **here).stdout)
        naps = [self.nap(), self.nap()]
        busy = [self.start("sleep", nap, **here) for nap in naps]
        wait_until(lambda: all(subprocess.run(["pgrep", "-f", f"^sleep {nap}$"], capture_output=True).returncode == 0 for nap in naps),
                   what="a build in each place")
        run = self.there("true", env={"SWE_BUILD_SLOT_TIMEOUT": "2"}, **here)
        self.assertEqual(run.returncode, 75, run.stderr)
        for proc in busy:
            proc.terminate()
            proc.wait(WAIT)
        for change in (lambda: (locks / "place-1.lock").chmod(0), lambda: shutil.rmtree(locks)):
            change()
            run = own("echo", "still runs")
            self.assertEqual((run.returncode, run.stdout), (0, "still runs\n"), run.stderr)
            self.assertRegex(run.stderr, rf"^\S+: {locks}\S*: .*; so this build does not count with the others on this computer\n$")
        self.know({**entry, "host": "another"})
        self.assertEqual(own("echo", "x").stderr, "")

    def test_a_wait_can_be_cancelled(self) -> None:
        self.know({**self.a, "memory_gb": 1e6})
        proc = self.start("--wait", "50", "touch", "ran")
        wait_until(lambda: "waits up to" in proc.log.read_text(), what="the wait")
        proc.terminate()
        self.assertEqual(proc.wait(WAIT), 143)
        self.assertIn("cancelled; the command did not run\n", proc.log.read_text())
        self.assertFalse((self.root / "ran").exists())

    def test_the_places_are_the_files_that_are_there(self) -> None:
        """Files that this user can only read, in a folder where it can create none, as root makes them."""
        aside = f"{self.a['folder']}/test-{self.mark}"
        self.far(f"mkdir -p {aside}/three {aside}/none && cd {aside}/three && touch place-1.lock place-2.lock place-3.lock notes.txt "
                 "&& chmod 444 * && chmod 555 .")
        three, none = ({**self.a, "locks": f"{self.far('echo $HOME')}/{aside}/{name}"} for name in ("three", "none"))
        three.pop("places", None)
        self.know(three)
        self.assertSays(self.there("--only-there", "true"), "place 1 of 3;")
        self.assertRegex(self.there("--status").stdout, "3 of 3 places free")
        for entry, why in (({**three, "places": 2}, "the list says 2 places, but /.*/three has 3"),
                           (none, "/none: no file place-<number>.lock is in it"),
                           ({**none, "locks": "/does/not/exist"}, "/does/not/exist: No such file or directory")):
            self.know(entry)
            run = self.there("--only-there", "true")
            self.assertEqual(run.returncode, 75, run.stderr)
            self.assertSays(run, why)
        self.far(f"chmod 755 {aside}/three")

    def test_another_linux_user_made_the_place(self) -> None:
        """In a folder where Linux refuses to open the file of another user when the program asks to create it if missing."""
        if REAL or os.environ.get("TWO_USERS") != "1":
            self.skipTest("needs sudo; the hosted checks run it, and --list with two users")
        locks = self.tmp / "shared"
        locks.mkdir()
        locks.chmod(0o1777)
        self.tmp.chmod(0o755)
        other = ["sudo", "-n", "-u", "nobody"]
        subprocess.run([*other, "touch", str(locks / "place-1.lock")], check=True)
        self.know({**self.a, "locks": str(locks)})
        self.assertSays(self.there("--only-there", "true"), "place 1 of 1;")
        holder = subprocess.Popen([*other, "flock", str(locks / "place-1.lock"), "sleep", "5"])
        time.sleep(1)
        self.assertSays(self.there("--only-there", "true"), "all 1 places are busy")
        holder.wait(WAIT)
        nap = self.nap()
        self.start("--only-there", "sleep", nap)
        wait_until(lambda: self.alive(nap) == 1, what="the command")
        self.assertEqual(subprocess.run([*other, "flock", "-n", str(locks / "place-1.lock"), "true"]).returncode, 1)

    def test_one_short_of_memory_or_disk_gets_no_job(self) -> None:
        for change, why in (({"memory_gb": 1000000}, r"\d+\.\d GB of memory free, 1000000 needed"),
                            ({"disk_gb": 1000000}, r"\d+ GB of disk free, 1000000 needed")):
            self.know({**self.a, **change})
            run = self.there("--only-there", "true")
            self.assertEqual(run.returncode, 75, run.stderr)
            self.assertSays(run, rf"{self.a['name']}: {why}\n")

    def test_one_whose_work_waits_for_memory_gets_no_job(self) -> None:
        if REAL:
            self.skipTest("the stand-in says how busy a computer is")
        self.hosts["host-a"]["pressure"] = {"memory": 35}
        self.know(self.a, self.b)
        run = self.there("true")
        self.assertSays(run, "a: its work waited for memory 35% of the last minute\n", "runs on b, ")

    def test_none_goes_to_a_full_computer_while_a_build_can_run_here(self) -> None:
        if REAL:
            self.skipTest("the stand-in says how busy a computer is")
        self.hosts["host-a"]["pressure"] = {"cpu": 50, "io": 99}
        self.know(self.a)
        full = "work waited for a processor 50% of the last minute on a, and "
        self.assertHere(self.there("pwd"), f"{full}a slot is free here")
        run = self.there("--only-there", "--wait", "50", "touch", "ran")
        self.assertEqual((run.returncode, run.stderr.partition(": ")[2]), (75, f"{full}a slot is free here; the command did not run\n"))
        self.assertFalse((self.root / "ran").exists())
        self.assertSays(self.there("--on", "a", "true"), "runs on a, ")
        self.start("sleep", self.nap(), option=())
        wait_until(lambda: self.held(0), what="a build here")
        self.assertHere(self.there("pwd"), f"{full}a slot is free here")  # the other one
        self.start("sleep", self.nap(), option=())
        wait_until(lambda: self.held(1), what="two builds here")
        self.assertSays(self.there("--only-there", "true", waited=25), "runs on a, ")  # all is busy here, too
        self.assertSays(self.there("--only-there", "true", env={"SWE_BUILD_SLOT_MAX": "2"}), "runs on a, ")
        self.assertHere(self.there("pwd", MORE_AFTER=0.1), f"{full}there is room for one more build here",
                        r"\S+: waiting for .*\n\S+: got slot 2 .*\n")
        self.env["SWE_BUILD_SLOT_MAX"] = "2"  # who waits with this does not wait for one more
        two = self.start("true", option=())
        wait_until(lambda: "waiting for a build slot" in two.log.read_text(), what="one that takes no more than two")
        del self.env["SWE_BUILD_SLOT_MAX"]
        self.assertHere(self.there("pwd", MORE_AFTER=0.1), f"{full}there is room for one more build here",
                        r"\S+: waiting for .*\n\S+: got slot 2 .*\n")
        waiting = self.start("true", option=(), waited=25)
        wait_until(lambda: "waiting for a build slot" in waiting.log.read_text(), what="somebody who waits here")
        self.assertSays(self.there("--only-there", "true"), "runs on a, ")
        self.assertIsNone(waiting.poll())
        two.send_signal(signal.SIGSTOP)
        for build in self.procs[:2]:
            build.terminate()
            build.wait(WAIT)
        self.assertSays(self.there("--only-there", "true"), "runs on a, ")  # the free slots are for those who wait
        two.send_signal(signal.SIGCONT)
        self.assertEqual((two.wait(WAIT), waiting.wait(WAIT)), (0, 0))

    def held(self, slot: int) -> bool:
        """A build of this queue here runs in this slot."""
        owner = self.tmp / f"queue/slot-{slot}.owner"
        return owner.exists() and owner.read_text().count("\n") == 4

    def test_a_full_computer_is_passed_by_for_one_that_is_not(self) -> None:
        if REAL:
            self.skipTest("the stand-in says how busy a computer is")
        self.hosts["host-b"]["uname"] = self.b["host"] = "another"
        self.b["locks"] = str(shutil.copytree(self.tmp / "locks", self.tmp / "locks-b"))
        self.know(self.a, self.b)
        self.assertSays(self.there("--on", "a", "true"), "runs on a, ")  # so it is the first choice
        self.hosts["host-a"]["pressure"] = {"cpu": 49.9}
        self.know(self.a, self.b)
        self.assertSays(self.there("--only-there", "true"), "runs on a, ")
        self.hosts["host-a"]["pressure"] = {"cpu": 71}
        self.know(self.a, self.b)
        self.assertSays(self.there("--only-there", "true"), "runs on b, ")
        self.hosts["host-b"]["pressure"] = {"cpu": 62}
        self.know(self.a, self.b)
        self.assertHere(self.there("pwd"), "work waited for a processor 71% of the last minute on a and 62% of the last minute on b, "
                                           "and a slot is free here")

    def group(self, path: str, waited: float, *weights: int) -> dict[str, str]:
        """Computer a has this cgroup, whose jobs waited so long; the weights are its own and those above it. Returns what makes
        the command look for it there."""
        if REAL:
            self.skipTest("the stand-in says how busy a computer is")
        root = self.tmp / "cgroups"
        shutil.rmtree(root, ignore_errors=True)
        folder = root / path.lstrip("/")
        folder.mkdir(parents=True)
        (folder / "cpu.pressure").write_text(f"some avg10=99.00 avg60={waited} avg300=99.00 total=1\nfull avg10=0.00 avg60=98.00\n")
        (root / "cpu.pressure").write_text("some avg10=0.00 avg60=1.00 avg300=0.00 total=1\n")  # of the whole computer
        for one, weight in zip((folder, *folder.parents), weights):
            (one / "cpu.weight").write_text(f"{weight}\n")
        return {"CGROUPS": str(root)}

    def note(self, text: str | bytes | None) -> None:
        """What the last job there wrote down."""
        path = self.tmp / "a/builds/work/group"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        if text is not None:
            path.write_bytes(text if isinstance(text, bytes) else text.encode())

    def test_what_the_builds_there_waited_decides_and_not_the_other_work(self) -> None:
        self.hosts["host-a"]["pressure"] = {"cpu": 63}
        self.know(self.a)
        quiet = self.group("/all.slice/builds.slice", 3, 100, 100)
        self.note("/all.slice/builds.slice")
        self.assertSays(self.there("--only-there", "true", **quiet), "runs on a, ")
        busy = self.group("/all.slice/builds.slice", 50, 100, 100)
        self.hosts["host-a"]["pressure"] = {"cpu": 10}
        self.know(self.a)
        self.note("/all.slice/builds.slice")
        self.assertHere(self.there("pwd", **busy), "work waited for a processor 50% of the last minute on a, and a slot is free here")
        self.assertSays(self.there("--on", "a", "true", **busy), "runs on a, ")
        self.hosts["host-a"]["pressure"] = {"cpu": 63}
        self.know(self.a)
        light = self.group("/all.slice/builds.slice", 3, 99, 100)
        self.note("/all.slice/builds.slice")
        self.assertHere(self.there("pwd", **light), "work waited for a processor 63% of the last minute on a, and a slot is free here")

    def test_the_status_says_which_share_counts(self) -> None:
        self.hosts["host-a"]["pressure"] = {"cpu": 63}
        self.know(self.a)
        path, own = "/all.slice/builds.slice", r"63% for a processor \(the builds there {}%, and that counts\), 0% for memory"
        whole = "63% for a processor, 0% for memory"
        for name, note, waited, weights, says in (
            ("quiet", path, 0, (100, 100), own.format(0)),
            ("busy", path, 71, (100, 100), own.format(71)),
            ("more than the usual weight", path, 5, (300, 10000), own.format(5)),
            ("the same", path, 63.2, (100, 100), whole),
            ("a small weight", path, 0, (99, 100), whole),
            ("a small one above it", path, 0, (100, 50), whole),
            ("idle: only when nobody else wants it", path, 0, (0, 100), whole),
            ("no weights", path, 0, (), whole),
            ("no note", None, 0, (100, 100), whole),
            ("a job without a cgroup of its own", "", 0, (100, 100), whole),
            ("gone", "/all.slice/other.slice", 0, (100, 100), whole),
            ("the folder of all", "/", 0, (100, 100, 100), whole),
            ("no text", b"\xff\xfe\x00", 0, (100, 100), whole),
            ("a zero", path + "\0", 0, (100, 100), whole),
            ("too long", "x" * 5000, 0, (100, 100), whole),
            ("another file", "/../../../etc", 0, (100, 100), whole),
        ):
            with self.subTest(name):
                where = self.group(path, waited, *weights)
                self.note(note)
                run = self.there("--status", **where)
                self.assertEqual(run.stderr, "")
                self.assertRegex(run.stdout, f"; in the last minute its work waited {says}, ")
        where = self.group(path, 0, 100, 100)
        self.note(path)
        (self.tmp / "cgroups" / path.lstrip("/") / "cpu.pressure").unlink()  # a kernel that does not count it
        self.assertIn(f"waited {whole}, ", self.there("--status", **where).stdout)

    def test_a_job_notes_the_group_that_the_next_call_looks_at(self) -> None:
        if not HAS_SYSTEMD:
            self.skipTest("no systemd for this user")
        note = self.tmp / "a/builds/work/group"
        self.hosts["host-a"]["pressure"] = {"cpu": 63}
        self.know(self.a)
        self.assertHere(self.there("pwd"), "work waited for a processor 63% .*")
        self.assertFalse(note.exists())
        run = self.there("--on", "a", "cat", "/proc/self/cgroup")
        path = re.search(r"0::(/.+)/[^/]+\.scope$", run.stdout.strip())[1]
        self.assertEqual(note.read_text(), path)
        quiet = self.group(path, 0, *[100] * path.count("/"))
        self.assertSays(self.there("--only-there", "true", **quiet), "runs on a, ")
        self.know({**self.a, "limit": []})  # the next job has none of its own, so the last one says nothing about it
        self.assertSays(self.there("--on", "a", "true"), "runs on a, ")
        self.assertEqual(note.read_text(), "")

    def test_a_note_that_cannot_be_written_stops_no_job(self) -> None:
        if REAL:
            self.skipTest("it is about a file there")
        (self.tmp / "a/builds/work/group").mkdir(parents=True)
        self.assertSays(self.there("--on", "a", "true"), "runs on a, ", "ended over there after .*, exit code 0")

    def test_a_job_with_a_limit_ends_after_a_program_that_fills_the_computer(self) -> None:
        if REAL:
            self.skipTest("the limit command there may set another mark")
        mark = self.tmp / "mark"  # it plays the one of the kernel, since only root may set a low one
        (self.tmp / "mark.py").write_text(f"""
import pathlib
def place(path):
    return pathlib.Path({str(mark)!r}) if str(path) == "/proc/self/oom_score_adj" else path
pathlib.Path.read_text = lambda path, *a, read=pathlib.Path.read_text, **k: read(place(path), *a, **k)
pathlib.Path.write_text = lambda path, *a, write=pathlib.Path.write_text, **k: write(place(path), *a, **k)
""")
        self.hosts["host-a"]["machine"] = str(self.tmp / "mark.py")
        for limit, starter, of_job in ((["env"], 0, "300"), (["env"], 250, "350"), (None, 0, "1000")):  # None: it can fill the computer
            mark.write_text(f"{starter}\n")
            self.know({name: value for name, value in {**self.a, "limit": limit}.items() if value})
            self.assertSays(self.there("--only-there", "true"), "runs on a, ")
            self.assertEqual(mark.read_text().strip(), of_job)

    def test_a_limit_command_that_fails_runs_nothing(self) -> None:
        for limit, why, status in ((["false"], "failed with exit code 1, so the command did not run", "fails with exit code 1"),
                                   (["/does/not/exist"], "does not start: .*No such file", "fails: .*No such file")):
            self.know({**self.a, "limit": limit})
            run = self.there("--only-there", "touch", "ran")
            self.assertEqual(run.returncode, 75, run.stderr)
            self.assertSays(run, f"the limit command over there {why}")
            self.assertEqual(self.far(f"ls {self.tree()}/ran 2>/dev/null"), "")
            self.assertRegex(self.there("--status").stdout, f"{self.a['name']}: no: its limit command {status}")
        run = self.there("pwd")
        self.assertEqual((run.returncode, run.stdout), (0, f"{self.root}\n"), run.stderr)

    # --- the list -----------------------------------------------------------------------------------

    def test_only_the_repositories_that_an_entry_names_go_there(self) -> None:
        """By the remote, not by the name of a folder."""
        taken = (f"git@example.invalid:Some-Org/Thing-{self.mark}.git", f"https://me:dummy-token@example.invalid/some-org/{self.mark}",
                 f"ssh://git@example.invalid:22/some-org/group/thing-{self.mark}.git/")
        others = ("git@example.invalid:other-org/thing.git", "https://me:dummy-token@example.invalid/other-org/thing", "/srv/some-org/thing.git",
                  "file:///srv/some-org/thing.git", "../some-org/thing", "thing")
        self.root = self.worktree("some-org")
        for origin in (*taken, *others):
            with self.subTest(origin=origin):
                self.git("remote", "set-url", "origin", origin)
                run = self.there("pwd")
                if origin in taken:
                    self.assertSays(run, "runs on ")
                elif "other-org" in origin:
                    self.assertHere(run, "no computer of the list takes other-org/thing")
                else:
                    self.assertHere(run, "this folder is in no git worktree whose remote `origin` is owner/name on a host")
                self.assertNotIn("token", run.stderr)

    def test_without_a_list_it_runs_here_and_says_so(self) -> None:
        config, table = self.tmp / "config.json", self.tmp / "computers.json"
        none = rf"no list of other computers \(\"computers\" in {re.escape(str(config))}\)"
        broken = rf"\S+: {self.tmp}/\S+ .*; so this build may not count with the others on this computer\n"
        for text, why in (('{"agent_table": "x.md"}', none), (None, none), ("{broken", rf"{config} cannot be read \(.*\)")):
            config.unlink(missing_ok=True)
            if text:
                config.write_text(text)
            self.assertHere(self.there("pwd"), why, broken if text == "{broken" else "")
            run = self.there("--only-there", "touch", "ran")
            self.assertEqual((run.returncode, run.stderr.count("\n")), (75, 1), run.stderr)
            self.assertFalse((self.root / "ran").exists())
            self.assertRegex(self.there("--status").stdout, why)
        self.assertEqual(self.there("sh", "-c", "exit 7").returncode, 7)
        config.write_text('{"computers": "computers.json"}')
        for text, why in (("[]", 'has no list "computers"'), ("", "cannot be read")):
            table.write_text(text)
            self.assertHere(self.there("pwd"), rf"{table} {why}.*", broken)
        table.unlink()
        self.assertHere(self.there("pwd"), rf"{table} cannot be read \(.*No such file.*\)", broken)

    def test_here_means_in_the_queue(self) -> None:
        (self.tmp / "config.json").write_text("{}")
        queue = {"SWE_BUILD_SLOT_MAX": "1", "SWE_BUILD_SLOT_TIMEOUT": "1"}
        holder = subprocess.Popen([sys.executable, str(self.script), "sh", "-c", "echo up; sleep 60"], env={**self.env, **queue},
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.procs.append(holder)
        self.assertEqual(holder.stdout.readline(), b"up\n")
        run = self.there("true", env=queue)
        holder.terminate()
        holder.communicate(timeout=WAIT)
        self.assertEqual(run.returncode, 75, run.stderr)
        self.assertSays(run, "no slot after 1s")

    def in_line(self, seconds: float = 0.5, **other: object) -> tuple[subprocess.Popen, subprocess.Popen]:
        """A build that has the only slot here, and a call behind it that asks the others after so many seconds."""
        self.env["SWE_BUILD_SLOT_MAX"] = "1"
        holder = self.start("sleep", self.nap(), option=())
        slot = self.tmp / "queue/slot-0.owner"
        wait_until(lambda: slot.exists() and slot.read_text().count("\n") == 4, what="the build in the slot")
        return holder, self.start("echo", "ran", option=(), ELSEWHERE=seconds, **other)

    def test_who_waits_here_is_told_once_of_a_free_place(self) -> None:
        holder, proc = self.in_line()
        wait_until(lambda: "a place is free" in proc.log.read_text(), what="the word")
        time.sleep(2)
        holder.terminate()
        self.assertEqual(proc.wait(WAIT), 0, proc.log.read_text())
        self.assertRegex(proc.log.read_text(), rf"^\S+: waiting for a build slot: .*\n\S+: a place is free on {self.a['name']} and on "
                         rf"{self.b['name']}: stop this call and start it with `\S+-build-slot --there <command>`, unless it needs the git "
                         r"history, a secret or a service of this computer\n\S+: got slot 0 after \d+s\nran\n$")
        self.assertEqual(self.open_lines(), [], "a connection stayed open")
        for path in [] if REAL else (self.tmp / "hosts.json.paths").read_text().split():
            self.assertFalse(Path(path).parent.exists(), "the folder of its connections stayed")

    def open_lines(self) -> list[str]:
        """What is left of the way to other computers; what is just ending gets a moment for it."""
        def left() -> list[str]:
            return [self.read(path).replace(b"\0", b" ").decode()[:200] for path in Path("/proc").glob("[0-9]*/cmdline")
                    if str(self.tmp).encode() in self.read(path.with_name("environ")) and b"ControlPath" in self.read(path)]
        for _ in range(50):
            if not left():
                break
            time.sleep(0.1)
        return left()

    @staticmethod
    def read(path: Path) -> bytes:
        try:
            return path.read_bytes()
        except OSError:
            return b""

    def test_nothing_is_said_when_no_other_place_would_do(self) -> None:
        """Not of its repository or not of its neighbour, all busy, too small for it, or no list at all: that is no news for a call
        that runs here."""
        library = self.worktree("library", "other-org/library")
        for name, entry, options in (("repository", {**self.a, "repositories": ["other-org/*"]}, ()),
                                     ("busy", {**self.a, "memory_gb": 1e6}, ()), ("fault", {**self.a, "jobs": 0}, ()),
                                     ("small", self.a, ("--memory", "4000G")), ("neighbour", self.a, ()), ("no list", None, ())):
            with self.subTest(name):
                self.write("package.json", json.dumps({"dependencies": {"x": f"file:../{library.name}"} if name == "neighbour" else {}}))
                self.know(entry)
                if not entry:
                    (self.tmp / "config.json").write_text("{}")
                self.env["SWE_BUILD_SLOT_TIMEOUT"] = "4"
                self.in_line(60)
                calls = len(self.calls())
                proc = self.start("true", option=options, ELSEWHERE=0.1)
                self.assertEqual(proc.wait(WAIT), 75)
                self.assertRegex(proc.log.read_text(), r"^(\S+: computer .* is not used: .*\n)?\S+: waiting for .*\n\S+: no slot after 4s .*\n$")
                if not REAL:
                    self.assertEqual(len(self.calls()) - calls, name == "busy", "it asked one that cannot take it, or nobody")
                for one in self.procs:
                    one.kill()
                    one.wait()

    def test_who_asks_the_others_still_takes_a_slot_at_once(self) -> None:
        """And its question ends with the wait, also when that is cancelled."""
        if REAL:
            self.skipTest("the stand-in takes its time to answer")
        for host in self.hosts.values():
            host["delay"] = 30
        self.know(self.a, self.b)
        for cancel in (False, True):
            with self.subTest(cancel=cancel):
                calls = len(self.calls())
                holder, proc = self.in_line(ASK=40.0)
                wait_until(lambda: len(self.calls()) == calls + 2, what="the question")
                begun = time.monotonic()
                (proc if cancel else holder).terminate()
                self.assertEqual(proc.wait(WAIT), 143 if cancel else 0, proc.log.read_text())
                self.assertLess(time.monotonic() - begun, 5)
                self.assertNotIn("a place is free", proc.log.read_text())
                self.assertEqual(self.open_lines(), [], "the question goes on")
                holder.terminate()
                holder.wait(WAIT)

    def test_who_found_no_place_there_does_not_ask_again_at_once(self) -> None:
        self.know({**self.a, "memory_gb": 1e6})
        self.env["SWE_BUILD_SLOT_TIMEOUT"] = "3"
        self.in_line(60)
        for asked, count in ((300.0, 0), (0.1, 1)):  # much later it does
            proc = self.start("true", ELSEWHERE=0.1, ASKED=asked)
            wait_until(lambda: "it runs here" in proc.log.read_text(), what="the answer")
            self.know(self.a)
            self.assertEqual(proc.wait(WAIT), 75)
            self.assertEqual(proc.log.read_text().count("a place is free"), count, proc.log.read_text())
            self.know({**self.a, "memory_gb": 1e6})

    def test_an_entry_with_a_fault_is_named_and_not_used(self) -> None:
        good = {**self.a, "repositories": ["some-org/*"]}
        good.setdefault("places", 2)

        def without(name: str) -> dict:
            return {key: value for key, value in good.items() if key != name}

        for entry, why in ((without("jobs"), "it has no jobs"), (without("host"), "it has no host"),
                           ({**good, "host": "a b"}, "host must be what `hostname` prints on that computer"),
                           ({**good, "locks": "~/locks"}, "locks must be a whole path"),
                           ({**good, "admin": "-x"}, "admin must be a host alias, or user@host"),
                           ({**good, "jobs": "3"}, 'jobs cannot be "3"'), ({**good, "jobs": True}, "jobs cannot be true"),
                           ({**good, "places": 0}, "places must be at least 1"), ({**good, "on": 0}, "on cannot be 0"),
                           ({**good, "ssh": "-oProxyCommand=x"}, "ssh must be a host alias, or user@host"),
                           ({**good, "folder": "/builds"}, "folder must be a path below the home folder over there"),
                           ({**good, "folder": "a/../../b"}, "folder must be a path below"),
                           ({**good, "folder": "a b"}, "folder must be a path below"), ({**good, "locks": "locks"}, "locks must be a whole path"),
                           ({**good, "repositories": ["thing*"]}, "a repository is written as owner/name, and all of an owner as owner/*"),
                           ({**good, "limit": "nice"}, 'limit cannot be "nice"'), ({**good, "env": {"A": 1}}, 'env cannot be {"A": 1}'),
                           ({key: value for key, value in good.items() if key not in ("places", "locks")}, "it has no locks or places"),
                           ({**good, "port": 0}, "port must be at least 1"), ({**good, "sends": "yes"}, 'sends cannot be "yes"'),
                           ({**good, "host_key": ["AAAA"]}, "a host key is written as in /etc/ssh/ssh_host_ed25519_key.pub"),
                           ({**good, "host_key": ["ssh-ed25519 AAAA\nssh-ed25519 BBBB"]}, "a host key is written as in"),
                           ({"name": "x", "host": "x"}, "it has no ssh, folder, "), ({"name": "x", "sends": True}, "it has no host"),
                           ("x", "it is not an object")):
            with self.subTest(why=why):
                self.know(entry)
                run = self.there("pwd")
                name = re.escape(entry["name"]) if isinstance(entry, dict) else "1"
                self.assertRegex(run.stderr, rf"^\S+: computer {name} in \S+/computers.json is not used: {re.escape(why)}")
                self.assertEqual(run.stdout, f"{self.root}\n")
        self.know({**self.b, "ssh": "-x"}, self.a)
        self.assertSays(self.there("true"), f"{self.b['name']} in .* is not used", f"runs on {self.a['name']}")
        self.know(self.a, {**self.b, "name": self.a["name"]})
        self.assertSays(self.there("true"), "is not used: this name is there twice", f"runs on {self.a['name']}")
        for more in ({"locks": "/elsewhere"}, {"locks": None, "places": 2}):  # each user would count alone
            other = {name: value for name, value in {**self.b, **more}.items() if value is not None}
            self.know(self.a, other)
            self.assertSays(self.there("true"), f"{self.b['name']} in .* is not used: it is the same computer as {self.a['name']}, "
                            "so both need the same `locks`", f"runs on {self.a['name']}")

    def test_a_computer_is_taken_out_with_one_word(self) -> None:
        self.know({**self.a, "on": False})
        self.assertHere(self.there("pwd"), f"off in the list: {self.a['name']}")
        self.know({**self.a, "on": False}, self.b)
        self.assertSays(self.there("true"), f"runs on {self.b['name']}")

    def test_one_that_only_sends_gets_no_job(self) -> None:
        sender = {"name": "sender", "host": self.a["host"], "sends": True, "repositories": ["some-org/*"]}
        self.know(sender)
        self.assertHere(self.there("pwd"), f"no computer of the list takes some-org/thing-{self.mark}")
        self.assertHere(self.there("--on", "sender", "pwd"), f"no computer of the list is called sender and takes some-org/thing-{self.mark}")
        self.assertEqual(self.there("--status").stdout, "sender: takes no builds, it only sends them\n")
        self.know(sender, self.b)  # two entries of one computer: one for who sends there, one for who builds there
        self.assertSays(self.there("--only-there", "true"), rf"runs on {self.b['name']}, ")

    def test_one_computer_can_be_asked_for(self) -> None:
        for computer in (self.a, self.b):
            self.assertSays(self.there("--on", computer["name"], "true"), f"runs on {computer['name']}")
        self.assertHere(self.there("--on", "nobody", "pwd"), f"no computer of the list is called nobody and takes some-org/thing-{self.mark}")

    def test_wrong_use_is_refused(self) -> None:
        for words, why in ((["--no-such-option", "true"], "option --no-such-option not recognized"), ([], "no command"), (["--"], "no command"),
                           (["--wait", "soon", "true"], "invalid literal"), (["--on"], "option --on requires argument"),
                           (["-e", "NOT_SET_ANYWHERE", "true"], "NOT_SET_ANYWHERE is not set here"),
                           (["-o", "../x", "true"], "-o names a file or a folder inside this worktree"),
                           (["-o", "/etc/hosts", "true"], "-o names a file or a folder inside this worktree"),
                           (["-o", ".", "true"], "-o names a file or a folder inside this worktree")):
            with self.subTest(words=words):
                run = self.there(*words)
                self.assertEqual((run.returncode, run.stdout), (64, ""), run.stderr)
                self.assertSays(run, why)

    def test_the_status_names_every_computer(self) -> None:
        self.know(self.a, {**self.a, "name": "gone", "ssh": NOBODY}, {**self.b, "on": False, "admin": "x@y", "limits": 1, "later": {}})
        run = self.there("--status", root=self.tmp)
        self.assertEqual(run.stderr, "")
        a, gone, b = run.stdout.splitlines()
        self.assertRegex(a, rf"^{self.a['name']}: \d of \d places free; \d+\.\d GB of memory and \d+ GB of disk free; in the last minute its "
                            r"work waited \d+% for a processor, \d+% for memory, \d+% for the disk; takes some-org/\*$")
        self.assertRegex(gone, r"^gone: no: not reachable: .*; takes some-org/\*$")
        self.assertEqual(b, f"{self.b['name']}: no: off in the list; fields it does not know: limits, later; takes some-org/*")

    # --- the program that is sent -------------------------------------------------------------------

    def test_the_program_that_is_sent_is_complete_and_small(self) -> None:
        tool = self.tool()
        text = tool.there_program()
        nodes = list(ast.walk(ast.parse(text)))
        known = {node.id for node in nodes if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}
        known |= {node.name for node in nodes if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.ExceptHandler))}
        known |= {node.arg for node in nodes if isinstance(node, ast.arg)}
        known |= {name.name for node in nodes if isinstance(node, (ast.Import, ast.ImportFrom)) for name in node.names}
        used = {node.id for node in nodes if isinstance(node, ast.Name)}
        self.assertEqual(used - known - set(dir(builtins)), set(), "it uses names that are not sent")
        self.assertNotIn("def run_on", text)
        *_, line = tool.over_ssh({"name": "x", "ssh": "x"})
        self.assertLess(len(line), 32000, "one argument of a command may have 128 KB")
        self.assertEqual((line.count("'"), line.count("\\")), (2, 0))

    def test_any_login_shell_will_do(self) -> None:
        if REAL:
            self.skipTest("the stand-in has them all")
        shells = [shell for shell in ("bash", "dash", "zsh", "fish", "tcsh") if shutil.which(shell)]
        for shell in shells:
            with self.subTest(shell=shell):
                self.hosts["host-a"]["shell"] = shell
                self.know(self.a)
                run = self.there("--only-there", "-o", "r.txt", "sh", "-c", "echo there > r.txt; pwd")
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn(f"/{self.tree()}\n", run.stdout)


def run(case: unittest.TestCase) -> tuple[unittest.TestCase, unittest.TestResult, float]:
    result, begun = unittest.TestResult(), time.monotonic()
    case.run(result)
    return case, result, time.monotonic() - begun


def run_all(tests: type[unittest.TestCase], names: list[str], jobs: int) -> int:
    """Runs the tests at the same time, and says of each how it went and how long it took."""
    signal.signal(signal.SIGINT, signal.default_int_handler)  # a shell that runs this in the background may have it ignored
    cases = [case for case in unittest.defaultTestLoader.loadTestsFromTestCase(tests)
             if not names or any(name in case.id() for name in names)]
    begun, bad = time.monotonic(), 0
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        for done in concurrent.futures.as_completed([pool.submit(run, case) for case in cases]):
            case, result, took = done.result()
            faults, name = [text for _, text in result.failures + result.errors], case.id().rpartition(".")[2]
            state = "FAILED" if faults else f"skipped: {result.skipped[0][1]}" if result.skipped else "ok"
            print(f"{state:8} {took:5.1f} s  {name}", *faults, sep="\n" if faults else "", flush=True)
            bad += bool(faults)
    print(f"{len(cases)} tests in {time.monotonic() - begun:.0f} s, {bad} failed")
    return 1 if bad or not cases else 0


def options(about: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=about.split("\n", 1)[0])
    parser.add_argument("-j", "--jobs", type=int, default=8, help="tests that run at the same time")
    parser.add_argument("names", nargs="*", help="only the tests with one of these in their name")
    return parser


def main() -> int:
    parser = options(__doc__)
    parser.add_argument("--list", type=Path, help="a real list of computers: the first two are used")
    given = parser.parse_args()
    if sys.platform != "linux":
        print("build_there_test: skipped, the other computers run Linux")
        return 0
    for signum in (signal.SIGINT, signal.SIGHUP):
        if signal.getsignal(signum) == signal.SIG_IGN:  # so a script starts what runs in its background, and the command keeps to it
            signal.signal(signum, signal.SIG_DFL)
    if given.list:
        REAL.extend(json.loads(given.list.read_text())["computers"][:2])
    ThereTest.script = build()
    return run_all(ThereTest, given.names, given.jobs)


if __name__ == "__main__":
    sys.exit(main())
