#!/usr/bin/env python3
"""Tests of `swe-cli computers`, which registers the computers that build for each other. Linux only, standard library only.

    python3 tests/computers_test.py [-j JOBS] [part of a test's name]...
    python3 tests/computers_test.py --throwaway    # makes users and changes /etc, so it runs on a hosted machine only

No computer, no user and no key of yours is touched. Each test has a small world in a folder of its own, where every computer
has its users, their home folders, a host key and an address. One stand-in plays ssh, sudo, useradd and the other programs that
change something. It lets in whom sshd would let in: by the lines of authorized_keys with their options, the address that a
login comes from, and the host key that the caller asks for. The jobs that try a way are real: swe-build-slot --there runs them.

With --throwaway two computers are registered with the real programs. Both are the machine where it runs, which a second sshd
gives a second name.
"""

from __future__ import annotations

import ast
import builtins
import concurrent.futures
import contextlib
import importlib.util
import io
import json
import os
import pty
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

import build_there_test as there

WAIT = 120.0
WRITES = ("make_key", "as_root", "let_in", "keep_list")  # what changes something on a computer
# How a Python program sees the computer that it runs on, and always enough room there for a job.
SEEN = """
import glob, os, pathlib, shutil, types
def patch(world, host, user):
    find, read, conf = glob.glob, pathlib.Path.read_text, os.sysconf
    os.uname = lambda: types.SimpleNamespace(nodename=host)
    os.getuid = lambda: 0 if user == "root" else 1000
    os.cpu_count = lambda: 6
    os.sysconf = lambda name: {"SC_PAGE_SIZE": 2**30, "SC_PHYS_PAGES": 1}.get(name) or conf(name)
    glob.glob = lambda path: find(f"{world}/{host}{path}")
    shutil.disk_usage = lambda path: types.SimpleNamespace(free=10**12)
    def read_text(path, *words, **more):
        if str(path) == "/proc/meminfo":
            return "MemAvailable: 100000000 kB"
        return "" if str(path).startswith("/proc/pressure/") else read(path, *words, **more)
    pathlib.Path.read_text = read_text
patch(os.environ["WORLD"], os.environ["COMPUTER"], os.environ["LOGIN"])
"""
SEE = 'import os; exec(open(os.environ["WORLD"] + "/seen.py").read()); '
PLAY = r"""#!PYTHON -IS
import fcntl, glob, ipaddress, json, os, sys
WORLD, HOST, USER = os.environ["WORLD"], os.environ["COMPUTER"], os.environ["LOGIN"]
name, words = os.path.basename(sys.argv[0]), sys.argv[1:]
with open(f"{WORLD}/world.json") as file:
    world = json.load(file)
here = world[HOST]
users = here["users"]

def note(what):
    with open(f"{WORLD}/calls", "a") as file:
        file.write(json.dumps([HOST, USER, *what]) + "\n")

def become(host, user, command, **more):
    home = f"{WORLD}/{host}/home/{user}"
    env = {"HOME": home, "USER": user, "PATH": f"{WORLD}/bin:/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8",
           "WORLD": WORLD, "COMPUTER": host, "LOGIN": user, "GIT_CONFIG_NOSYSTEM": "1", **more}
    os.chdir(home)
    os.execvpe(command[0], command, env)

def lets_in(line, key, address):
    # as sshd reads it: options, the key, a comment
    options, found, _ = line.partition(key)
    if not found or "restrict " not in options:
        return False
    if 'from="' not in options:
        return True
    places = options.split('from="')[1].split('"')[0].split(",")
    return any(ipaddress.ip_address(address) in ipaddress.ip_network(place) for place in places)

def ssh():
    options, asks = {}, False
    while words and words[0].startswith("-"):
        word = words.pop(0)
        if word.startswith("-o"):
            option, _, value = word[2:].partition("=")
            options[option] = value
        elif word == "-Oexit":
            return
        elif word == "-l":  # as rsync says the user
            options["User"] = words.pop(0)
        asks = asks or word == "-G"
    login = words.pop(0)
    user, _, place = login.rpartition("@")
    alias = here.get("ssh_config", {}).get(place, {})
    user, address = user or options.get("User") or alias.get("user", USER), alias.get("hostname", place)
    port = int(options.get("Port", alias.get("port", 22)))
    if asks:
        print(f"user {user}\nhostname {address}\nport {port}")
        return
    note(["ssh", user, address])
    host = next((host for host, one in world.items() if one["address"] == address), None)
    if not host:
        sys.exit(f"ssh: Could not resolve hostname {address}: Name or service not known")
    there = world[host]
    if not there["on"]:
        sys.exit(f"ssh: connect to host {address} port {port}: Connection timed out")
    if port != there["port"]:
        sys.exit(f"ssh: connect to host {address} port {port}: Connection refused")
    for shut in glob.glob(f"{WORLD}/{host}/shut-for-{here['address']}-*"):  # each file stands for one connection
        try:
            os.unlink(shut)
        except FileNotFoundError:
            continue
        sys.exit("kex_exchange_identification: read: Connection reset by peer")
    if options.get("BatchMode") != "yes" or options.get("StrictHostKeyChecking", "yes") != "yes":
        sys.exit("the stand-in: this login would ask, or trust any computer")
    if "IdentityFile" in options:
        with open(options["UserKnownHostsFile"]) as file:
            if f"{options['HostKeyAlias']} {there['host_key']}" not in file.read().splitlines():
                sys.exit("Host key verification failed.")
        if os.stat(options["IdentityFile"]).st_mode & 0o077:
            sys.exit(f"Load key {options['IdentityFile']}: bad permissions")
        with open(options["IdentityFile"]) as file:
            key = file.read().removeprefix("PRIVATE ").strip()
        home = f"{WORLD}/{host}/home/{user}"
        try:
            if any(os.stat(path).st_mode & 0o022 for path in (home, f"{home}/.ssh", f"{home}/.ssh/authorized_keys")):
                raise OSError("others can write there")
            with open(f"{home}/.ssh/authorized_keys") as file:
                welcome = options.get("IdentitiesOnly") == "yes" and any(lets_in(line, key, here["address"]) for line in file)
        except OSError:
            welcome = False
    else:
        welcome = {f"{user}@{host}", place} & set(here.get("logins", {}).get(USER, []))  # by keys of the user's own
    if not welcome:
        sys.exit(f"{user}@{address}: Permission denied (publickey).")
    command = " ".join(words).replace("-c 'import ", "-c '" + SEE + "import ", 1)
    if there["users"][user].get("banner"):
        print("Welcome! {\"said\": 1}", flush=True)
    become(host, user, ["sh", "-c", command], SSH_CONNECTION=f"{here['address']} 50000 {there['address']} {port}")

def ssh_keygen():
    path, comment = words[words.index("-f") + 1], words[words.index("-C") + 1]
    count = sum(line.startswith(json.dumps([HOST, USER, "key"])) for line in open(f"{WORLD}/calls")) if os.path.exists(f"{WORLD}/calls") else 0
    note(["key"])
    key = f"ssh-ed25519 AAAA{HOST}{USER}{count}"
    with open(path, "x") as file:
        file.write(f"PRIVATE {key}\n")
    os.chmod(path, 0o644)  # so it comes out in a folder with a default ACL
    with open(path + ".pub", "w") as file:
        file.write(f"{key} {comment}\n")

def sudo():
    if words[0] == "-l":
        print(f"User {words[2]} {'may run the following' if users[words[2]].get('sudo') else 'is not allowed to run'} commands")
        return
    asked = words[0] != "-n"  # somebody sits there and types the password
    if not asked and users[USER].get("sudo") != "free":
        sys.exit("sudo: a password is required")
    become(HOST, "root", words[not asked:])

def id():
    user = words[-1] if not words[-1].startswith("-") else USER
    if user not in users:
        sys.exit(f"id: '{user}': no such user")
    print({"-un": user, "-nG": " ".join(users[user]["groups"]), "-u": users[user]["uid"]}.get(words[0], user))

def useradd():
    user = words[-1]
    if USER != "root" or user in users or "*" not in words or "--create-home" not in words:
        sys.exit("useradd: wrong use")
    with open(f"{WORLD}/lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with open(f"{WORLD}/world.json") as file:
            world = json.load(file)
        world[HOST]["users"][user] = {"groups": [user], "uid": 2000 + len(world[HOST]["users"])}
        with open(f"{WORLD}/world.new", "w") as file:
            json.dump(world, file)
        os.replace(f"{WORLD}/world.new", f"{WORLD}/world.json")
    os.mkdir(f"{WORLD}/{HOST}/home/{user}", 0o755)
    note(["useradd", user])

def passwd():
    print(words[1], users[words[1]].get("password", "L"), "2026-01-01 0 99999 7 -1")

def su():
    if USER != "root":
        sys.exit("su: Authentication failure")
    become(HOST, words[2], [words[1], *words[3:]])

def systemctl():
    note(["systemctl", *words])

def systemd_run():
    if not here.get("scopes", True):
        sys.exit("Failed to connect to user scope bus via local transport: No medium found")
    while words[0].startswith("--"):
        words.pop(0)
    os.execvp(words[0], words)

def here_runs():  # a program of the command itself, on the computer where somebody typed it
    os.execvp(PYTHON, [PYTHON, "-I", "-S", "-c", SEE + "import sys; exec(compile(sys.argv[1], 'here', 'exec'))", words[0]])

globals()[name.replace("-", "_")]()
"""
# The command as swe-cli starts it, on one of these computers. BREAK stops it after so many changes, before the answer comes.
# With JOBS=0 no job tries a way: each one works. That is enough where a test is about something else.
COMMAND = """
import importlib.util, json, os, sys, tempfile
exec(open(os.environ["WORLD"] + "/seen.py").read())
spec = importlib.util.spec_from_file_location("computers", sys.argv[1])
command = sys.modules["computers"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(command)
other = json.loads(sys.argv[2])
stop, writes, jobs = other.pop("BREAK", -1), other.pop("WRITES"), other.pop("JOBS", 1)
for name, value in other.items():
    assert hasattr(command, name), name
    setattr(command, name, value)
make, tempfile.mkdtemp = tempfile.mkdtemp, lambda prefix, dir: make(prefix=prefix, dir=os.environ["WORLD"])
reach, count = command.reach, 0
def counted(words, name, *given, **more):
    global count
    said = reach(words, name, *given, **more)
    if name in writes:
        count += 1
        if count == stop:
            os._exit(9)
    return said
command.reach = counted
if not jobs:
    with open(os.environ["WORLD"] + "/world.json") as file:
        address = {host: computer["address"] for host, computer in json.load(file).items()}
    command.Team.small_job = lambda team, host, entry: {"works": True, "from": address[host], "why": "", "seconds": 0}
code = command.main(sys.argv[3:])
if stop == 0:
    print(f"{count} changes")
sys.exit(code)
"""


BOTH = ("--takes", "some-org/*", "--sends")


class World:
    """Three computers: ann looks after all of them, her agents live there, and from alpha she can log in to the others."""
    script: Path  # computers.py as it is built
    tool: Path  # the command that sends a build, beside it
    full: World | None = None  # what three() gives a copy of
    lock, keeper = threading.Lock(), unittest.TestCase()

    def __init__(self, test: unittest.TestCase, like: World | None = None) -> None:
        self.test, self.folder, self.said = test, Path(tempfile.mkdtemp(prefix="computers-test-")), ""
        self.hosts: dict[str, str] = {}  # the computer behind the name of an entry, where it has another one
        test.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        if like:
            shutil.copytree(like.folder, self.folder, symlinks=True, dirs_exist_ok=True)
            for path in self.folder.glob("*/home/*/.config/*/computers.json"):
                path.write_text(path.read_text().replace(str(like.folder), str(self.folder)))
            return
        (self.folder / "seen.py").write_text(SEEN)
        (self.folder / "bin").mkdir()
        play = self.folder / "bin" / "play"
        play.write_text(PLAY.replace("PYTHON", sys.executable, 1).replace("PYTHON", repr(sys.executable)).replace("SEE +", f"{SEE!r} +"))
        play.chmod(0o755)
        for name in ("ssh", "ssh-keygen", "sudo", "id", "useradd", "passwd", "su", "systemctl", "systemd-run", "here-runs"):
            (self.folder / "bin" / name).symlink_to("play")
        root, ann = {"groups": ["root"], "uid": 0}, {"groups": ["ann", "sudo"], "uid": 1000, "password": "P", "sudo": "free"}
        computers = {name: {"address": f"10.0.0.{number}", "port": 22, "on": True, "host_key": f"ssh-ed25519 AAAAhost{name}",
                            "users": {"root": root, "ann": ann}} for number, name in enumerate(("alpha", "beta", "gamma"), 1)}
        computers["gamma"]["users"]["ann"] = {**ann, "banner": True}
        computers["alpha"].update(logins={"ann": ["ann@beta", "ann@gamma"]}, ssh_config={
            name: {"hostname": computers[name]["address"], "user": "ann"} for name in ("beta", "gamma")})
        self.write(computers)
        for name, computer in computers.items():
            keys = self.folder / name / "etc" / "ssh"
            keys.mkdir(parents=True)
            (keys / "ssh_host_ed25519_key.pub").write_text(f"{computer['host_key']} root@{name}\n")
            for user in computer["users"]:
                self.home(name, user).mkdir(parents=True)
            command = self.home(name) / ".local" / "bin" / self.tool.stem  # the plugin is installed there
            command.parent.mkdir(parents=True)
            start = SEE + 'import runpy, sys; sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")'
            command.write_text(f"#!/bin/sh\nexec '{sys.executable}' -c '{start}' '{self.tool}' \"$@\"\n")
            command.chmod(0o755)

    # --- what is there ------------------------------------------------------------------------------

    def home(self, host: str, user: str = "ann") -> Path:
        return self.folder / host / "home" / user

    def computers(self) -> dict:
        return json.loads((self.folder / "world.json").read_text())

    def write(self, computers: dict) -> None:
        (self.folder / "world.json").write_text(json.dumps(computers))

    def change(self, host: str, **fields: object) -> None:
        """Something happens to a computer: it is off, it has a new address."""
        computers = self.computers()
        computers[host].update(fields)
        self.write(computers)

    def user(self, host: str, name: str, **fields: object) -> None:
        """A user that is there, or a change of one."""
        users = self.computers()[host]["users"]
        self.change(host, users={**users, name: {"groups": [name], "uid": 1500, **users.get(name, {}), **fields}})
        self.home(host, name).mkdir(exist_ok=True)

    def list_path(self, host: str) -> Path:
        return self.home(host) / ".config" / self.tool.stem.split("-")[0] / "computers.json"

    def list_of(self, host: str) -> dict | None:
        return json.loads(self.list_path(host).read_text()) if self.list_path(host).exists() else None

    def names(self, host: str) -> list[str]:
        return [entry["name"] for entry in self.list_of(host)["computers"]]

    def entry(self, name: str) -> dict:
        return next(entry for entry in self.list_of("alpha")["computers"] if entry["name"] == name)

    def welcome(self, host: str, user: str = "") -> Path:
        return self.home(host, user or f"build-{host}") / ".ssh" / "authorized_keys"

    def lines(self, host: str, user: str = "") -> dict[str, str]:
        """Who comes in as the build user: the computer in the mark of a line, and the rest of the line."""
        path = self.welcome(host, user)
        lines = [line.rsplit(" ", 1) for line in path.read_text().splitlines()] if path.exists() else []
        return {mark.rpartition(":")[2]: line for line, mark in lines}

    def state(self) -> dict:
        """All that the command can change: lists, settings, keys, logins, users, places and limits."""
        found = {}
        for path in sorted(self.folder.rglob("*")):
            name = str(path.relative_to(self.folder))
            if path.is_file() and not re.search(r"/\.cache/|/builds/|^calls$|^lock$|^bin/|^seen.py$|^there-", name):
                found[name] = f"{path.stat().st_mode & 0o777:o} {path.read_text()}".replace(str(self.folder), "WORLD")
        return found

    def calls(self, kind: str) -> list[list[str]]:
        path = self.folder / "calls"
        lines = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [line for line in lines if line[2] == kind]

    # --- what somebody does -------------------------------------------------------------------------

    def environment(self, host: str, user: str = "ann") -> dict[str, str]:
        return {"HOME": str(self.home(host, user)), "USER": user, "PATH": f"{self.folder}/bin:/usr/local/bin:/usr/bin:/bin",
                "LANG": "C.UTF-8", "WORLD": str(self.folder), "COMPUTER": host, "LOGIN": user,
                "PLUGIN_NAME": self.tool.stem.split("-")[0]}

    def command(self, host: str, words: tuple[str, ...], other: dict[str, object]) -> list[str]:
        name = words[1] if words[0] == "add" else host  # these computers have one disk, so each has a folder of its own in it
        other = {"LOCKS": f"{self.folder}/{self.hosts.get(name, name)}/places", "SYSTEMD": "$WORLD/$COMPUTER/systemd",
                 "HERE": [f"{self.folder}/bin/here-runs"], "WRITES": WRITES, **other}
        return [sys.executable, "-c", COMMAND, str(self.script), json.dumps(other), *words]

    def run_on(self, host: str, *words: str, code: int | None = 0, **other: object) -> str:
        """Runs `swe-cli computers <words>` there, and returns all that it says."""
        run = subprocess.run(self.command(host, words, other), env=self.environment(host), cwd=self.folder, text=True,
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=WAIT)
        self.said = run.stdout + run.stderr
        if code is not None:
            self.test.assertEqual(run.returncode, code, self.said)
        self.test.assertNotIn("Traceback", self.said)
        return self.said

    def do(self, *words: str, code: int | None = 0, **other: object) -> str:
        """On alpha, after the yes of the owner."""
        return self.run_on("alpha", *words, *(["--yes"] if words[0] in ("add", "apply", "remove") else []), code=code, **other)

    def shell(self, host: str, command: str) -> None:
        """Ann types it there."""
        subprocess.run(["sh", "-c", command], env=self.environment(host), cwd=self.home(host), check=True)

    def all_three(self, **other: object) -> World:
        """All three send and take."""
        self.do("add", "beta", "--ssh", "beta", *BOTH, **other)
        self.do("add", "gamma", "--ssh", "gamma", *BOTH, **other)
        self.do("add", "alpha", "--here", "--takes", "some-org/*", "--address", "10.0.0.1", **other)
        return self

    @classmethod
    def three(cls, test: unittest.TestCase) -> World:
        """A copy of a world where all three do both. It is made once."""
        with cls.lock:
            cls.full = cls.full or cls(cls.keeper).all_three(JOBS=0)
        return cls(test, cls.full)


class ComputersTest(unittest.TestCase):
    maxDiff = None

    def ways(self, said: str) -> dict[str, str]:
        """How each way went, as the command says it."""
        return {f"{sender} -> {taker}": f"{mark} {text}" for mark, sender, taker, text in
                re.findall(r"^([✓✗]) (\S+)(?: \(this computer\))? -> (\S+): (.*)$", said, re.M)}

    # --- to register --------------------------------------------------------------------------------

    def test_three_computers_that_do_both_have_six_ways(self) -> None:
        w = World(self).all_three()
        self.assertIn("6 of 6 ways work.", w.said)
        self.assertEqual(set(self.ways(w.said)), {f"{a} -> {b}" for a in w.computers() for b in w.computers() if a != b})
        address = {name: computer["address"] for name, computer in w.computers().items()}
        for host in address:
            self.assertEqual(w.list_of(host), w.list_of("alpha"), host)
            # who comes in, and only from there. Its own computer does, so that each of them can write down who else does
            self.assertEqual(w.lines(host), {sender: f'from="{address[sender]}{own}",restrict ssh-ed25519 AAAA{sender}ann0'
                                             for sender in address
                                             for own in [",127.0.0.1,::1" if sender == host != "alpha" else ""]})
            private = w.home(host) / ".ssh" / w.tool.stem.replace("-build-slot", "-builds")
            self.assertEqual(private.stat().st_mode & 0o777, 0o600)
            self.assertEqual([path for path in w.folder.rglob("*") if path.is_file() and f"PRIVATE ssh-ed25519 AAAA{host}"
                              in path.read_text(errors="replace")], [private], "the private half is there and nowhere else")
            self.assertEqual({path.name for path in (w.folder / host / "home").iterdir()}, {"root", "ann", f"build-{host}"})
            welcome = w.welcome(host)
            self.assertEqual([f"{path.stat().st_mode & 0o777:o}" for path in (welcome.parents[1], welcome.parent, welcome)],
                             ["700", "700", "600"], "nobody else looks into the folder of the build user")
        people = {(host, address) for host, _, _, user, address in w.calls("ssh") if user == "ann"}
        self.assertEqual(people, {("alpha", "10.0.0.2"), ("alpha", "10.0.0.3")}, "only the logins that ann made by hand")
        self.assertIn("6 of 6 ways work.", w.do("check"))
        self.assertIn("gamma (gamma): sends; takes some-org/* as build-gamma@10.0.0.3\n", w.do("show"))
        self.assertEqual(len(w.calls("useradd")), 3)

    def test_one_only_takes_and_another_only_sends(self) -> None:
        w = World(self)
        w.do("add", "beta", "--ssh", "beta", "--takes", "some-org/*")
        self.assertIn("1 of 1 ways work.", w.said)
        w.do("add", "gamma", "--ssh", "gamma", "--sends")
        self.assertEqual(set(self.ways(w.said)), {"alpha -> beta", "gamma -> beta"})
        self.assertIn("2 of 2 ways work.", w.said)
        self.assertEqual(set(w.lines("beta")), {"alpha", "gamma"})
        self.assertEqual(w.list_of("gamma"), w.list_of("alpha"))
        self.assertEqual(w.entry("gamma"), {"name": "gamma", "host": "gamma", "admin": "gamma", "sends": True})
        self.assertIsNone(w.list_of("beta"), "it starts no builds, so it needs no list")
        self.assertFalse((w.home("beta") / ".ssh").exists(), "and no key")
        self.assertEqual([call[0] for call in w.calls("useradd")], ["beta"], "builds go to beta only")

    def test_two_teams_on_one_computer(self) -> None:
        w = World(self)
        w.hosts = {"beta-a": "beta", "beta-b": "beta"}
        w.do("add", "beta-a", "--ssh", "beta", "--takes", "team-a/*")
        w.do("add", "beta-b", "--ssh", "beta", "--takes", "team-b/*", "--takes", "team-a/shared", LOCKS="/elsewhere")
        self.assertIn("2 of 2 ways work.", w.said)
        one, two = w.entry("beta-a"), w.entry("beta-b")
        self.assertEqual((one["locks"], one["places"]), (two["locks"], two["places"]), "the places belong to the computer")
        self.assertEqual(sorted(path.name for path in (w.folder / "beta" / "places").iterdir()), ["place-1.lock", "place-2.lock"])
        self.assertEqual((one["ssh"], two["ssh"]), ("build-beta-a@10.0.0.2", "build-beta-b@10.0.0.2"))
        w.do("remove", "beta-a")
        self.assertEqual((set(w.lines("beta", "build-beta-a")), set(w.lines("beta", "build-beta-b"))), (set(), {"alpha"}))
        self.assertIn("1 of 1 ways work.", w.do("check"))

    def test_another_port(self) -> None:
        w = World(self)
        w.change("beta", port=2222)
        aliases = w.computers()["alpha"]["ssh_config"]
        w.change("alpha", ssh_config={**aliases, "beta": {**aliases["beta"], "port": 2222}})
        w.do("add", "beta", "--ssh", "beta", "--takes", "some-org/*")
        self.assertEqual(w.entry("beta")["port"], 2222)
        self.assertIn("1 of 1 ways work.", w.said)

    def test_an_entry_made_by_hand_is_taken_over(self) -> None:
        w = World(self)
        w.user("beta", "builder")
        w.welcome("beta", "builder").parent.mkdir()
        w.welcome("beta", "builder").write_text("ssh-ed25519 AAAAann ann@alpha")  # and no end of line
        aliases = w.computers()["alpha"]["ssh_config"]
        w.change("alpha", ssh_config={**aliases, "builds.beta": {"hostname": "10.0.0.2", "user": "builder"}},
                 logins={"ann": ["ann@beta", "ann@gamma", "builds.beta"]})  # with a key that only this alias names
        places = w.folder / "beta" / "places"
        places.mkdir(mode=0o750)
        (places / "place-1.lock").touch()
        (places / "place-1.lock").chmod(0o640)
        by_hand = {"name": "beta", "host": "beta", "ssh": "builds.beta", "repositories": ["some-org/*"], "folder": "work", "jobs": 2,
                   "locks": str(places), "limit": ["env"], "memory_gb": 1, "disk_gb": 1, "nice": "kept"}
        w.list_path("alpha").parent.mkdir(parents=True)
        w.list_path("alpha").with_name("config.json").write_text('{"agent_table": "mine.md", "computers": "computers.json"}')
        w.list_path("alpha").write_text(json.dumps({"note": "ours", "computers": [
            {"name": "alpha", "host": "alpha", "sends": True}, by_hand]}))
        self.assertIn("1 of 1 ways work.", w.do("check"), "it is used as it is")
        w.do("add", "beta", "--ssh", "beta")
        self.assertEqual(w.entry("beta"), {**by_hand, "admin": "beta", "ssh": "builder@10.0.0.2",
                                           "host_key": ["ssh-ed25519 AAAAhostbeta"]})
        self.assertIn("1 of 1 ways work.", w.said)
        self.assertEqual(w.list_of("alpha")["note"], "ours")
        self.assertEqual(w.welcome("beta", "builder").read_text().splitlines()[0], "ssh-ed25519 AAAAann ann@alpha")
        self.assertEqual((w.calls("useradd"), "root makes" in w.said), ([], False), "all that needs root was there")
        self.assertEqual([(path.name, path.stat().st_mode & 0o777) for path in places.iterdir()], [("place-1.lock", 0o640)])
        self.assertEqual(json.loads(w.list_path("alpha").with_name("config.json").read_text())["agent_table"], "mine.md")

    # --- the yes, and root --------------------------------------------------------------------------

    def test_nothing_changes_without_a_yes(self) -> None:
        w = World(self)
        before, words = w.state(), ("add", "beta", "--ssh", "beta", *BOTH)
        said = w.run_on("alpha", *words, code=1)
        self.assertIn("Nothing was changed. Show the owner these steps; after a yes, run the same command with --yes.", said)
        for step in ("alpha (this computer):\n  - its list: new: alpha, beta\n  - makes its own key for builds, ~/.ssh/",
                     "beta:\n  - makes its own key for builds", "  - root makes the user build-beta without rights, places and a limit",
                     "useradd --create-home", "  - build-beta lets in alpha (this computer), its own computer\n"):
            self.assertIn(step, said)
        self.assertEqual(w.state(), before)
        for word, code in ("no", 1), ("y", 1), ("", 1), ("yes", 0):  # at a terminal
            with self.subTest(word=word):
                ours, theirs = pty.openpty()
                run = subprocess.Popen(w.command("alpha", words, {}), env=w.environment("alpha"), cwd=w.folder, stdin=theirs,
                                       stdout=theirs, stderr=theirs)
                os.close(theirs)
                os.write(ours, f"{word}\n".encode())
                said = b""
                try:
                    while part := os.read(ours, 65536):
                        said += part
                except OSError:  # the end of a terminal
                    pass
                os.close(ours)
                self.assertEqual(run.wait(WAIT), code, said.decode())
                self.assertIn(b"Only the owner of these computers says yes", said)
                self.assertEqual(w.state() == before, word != "yes")

    def test_where_sudo_asks_root_runs_one_line(self) -> None:
        w = World(self)
        for host, login in ("beta", ["--ssh", "beta"]), ("alpha", ["--here", "--address", "10.0.0.1"]):
            with self.subTest(host=host):
                w.user(host, "ann", sudo="asks")
                words = ("add", host, *login, "--takes", "some-org/*", "--sends")
                said = w.do(*words, code=1)
                self.assertIn("sudo asks for a password there. Run this line once, then the same command again:\n", said)
                start, line = re.search(r"^ +(ssh -t \S+ |)(sudo sh \S+)$", said, re.M).groups()
                self.assertEqual(start, "ssh -t beta " if host == "beta" else "")
                self.assertEqual(w.lines(host), {})
                w.shell(host, line)
                w.do(*words)
        self.assertIn("2 of 2 ways work.", w.said)

    def test_a_user_with_rights_gets_no_key(self) -> None:
        for fields, why in (({"groups": ["build-beta", "docker"]}, "is in the group docker"), ({"password": "P"}, "can log in with a password, or without any"),
                            ({"password": "NP"}, "can log in with a password, or without any"), ({"sudo": "free"}, "may use sudo")):
            with self.subTest(why=why):
                w = World(self)
                w.user("beta", "build-beta", **fields)
                said = w.do("add", "beta", "--ssh", "beta", "--takes", "some-org/*", code=1)
                self.assertIn(f"build-beta {why}: builds need a user of their own, without rights", said)
                self.assertEqual(w.lines("beta"), {})
        w = World(self)
        self.assertIn("cannot be ann", w.do("add", "beta", "--ssh", "beta", "--takes", "x/y", "--user", "ann", code=1))
        w.do("add", "beta", "--ssh", "beta", "--takes", "some-org/*")
        w.user("beta", "build-beta", groups=["build-beta", "sudo"])  # later somebody gives it more
        w.do("add", "gamma", "--ssh", "gamma", "--sends", code=1)
        self.assertIn("beta: build-beta is in the group sudo, which leads to root: nothing is opened to it", w.said)
        self.assertEqual(set(w.lines("beta")), {"alpha"})

    def test_a_computer_with_another_host_key_is_not_trusted(self) -> None:
        w = World(self)
        w.do("add", "beta", "--ssh", "beta", "--takes", "some-org/*")
        w.change("beta", host_key="ssh-ed25519 AAAAanother")
        self.assertIn("beta did not answer: Host key verification failed.", w.do("check", code=1))
        self.assertIn("Host key verification failed", self.ways(w.said)["alpha -> beta"])
        # it was installed again, and ann has looked at the key and trusts it: her own login works
        (w.folder / "beta" / "etc" / "ssh" / "ssh_host_ed25519_key.pub").write_text("ssh-ed25519 AAAAanother root@beta\n")
        w.do("add", "beta", "--ssh", "beta")
        self.assertIn("1 of 1 ways work.", w.said)

    # --- again, and after a break -------------------------------------------------------------------

    def test_a_second_run_changes_nothing(self) -> None:
        w = World.three(self)
        before = w.state()
        for words in ["apply"], ["add", "beta", "--ssh", "beta", *BOTH], ["add", "gamma", "--ssh", "gamma"], ["check"]:
            with self.subTest(words=words):
                said = w.run_on("alpha", *words)  # nothing to do, so nobody has to say yes
                self.assertIn("6 of 6 ways work.", said)
                self.assertIn("Every computer is as the list says." if words != ["check"] else "", said)
                self.assertEqual(w.state(), before)

    def broken(self, before: World, *words: str) -> None:
        """Stops the command after each of its changes. The same command again gives what one whole run gives, and so does
        `apply` when a computer was added."""
        whole = World(self, before)
        count = int(re.search(r"^(\d+) changes$", whole.do(*words, BREAK=0, JOBS=0), re.M)[1])
        self.assertGreater(count, 5)
        wanted = whole.state()

        def one(at: int) -> None:
            w = World(self, before)
            w.do(*words, BREAK=at, JOBS=0, code=9)
            again = ["apply"] if words[0] == "add" and at % 2 else words
            w.do(*again, JOBS=0, code=None)  # to take out what is out already is no success
            self.assertEqual(w.state(), wanted, f"stopped after change {at} of {count}: {w.said}")

        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            list(pool.map(one, range(1, count + 1)))

    def test_a_break_while_one_is_added(self) -> None:
        w = World(self)
        w.do("add", "beta", "--ssh", "beta", *BOTH, JOBS=0)
        self.broken(w, "add", "gamma", "--ssh", "gamma", *BOTH)

    def test_a_break_while_one_is_taken_out(self) -> None:
        self.broken(World.three(self), "remove", "gamma")

    def test_one_that_is_off_is_done_by_the_next_run(self) -> None:
        w = World(self)
        w.do("add", "beta", "--ssh", "beta", *BOTH)
        w.change("beta", on=False)
        said = w.do("add", "gamma", "--ssh", "gamma", *BOTH, code=1)
        self.assertIn("beta did not answer: ssh: connect to host 10.0.0.2 port 22: Connection timed out\n", said)
        self.assertRegex(said, r"When beta answers again, `\S+-cli computers apply` does its part\.")
        ways = self.ways(said)
        self.assertRegex(ways["alpha -> gamma"], "✓ works")
        self.assertRegex(ways["gamma -> beta"], "✗ .*Connection timed out")
        self.assertRegex(ways["beta -> gamma"], "✗ not tried: .*Connection timed out")
        self.assertIn("1 of 4 ways work.", said)
        self.assertEqual((set(w.lines("gamma")), w.names("beta")), ({"alpha", "gamma"}, ["alpha", "beta"]))
        w.do("check", code=1)
        w.change("beta", on=True)
        self.assertIn("4 of 4 ways work.", w.do("apply"))
        w.do("add", "alpha", "--here", "--takes", "some-org/*", "--address", "10.0.0.1")
        self.assertEqual(w.state(), World.three(self).state())

    def test_check_names_what_is_missing_and_apply_repairs_it(self) -> None:
        w = World.three(self)
        before = w.state()
        w.welcome("beta").write_text("".join(line for line in w.welcome("beta").open() if ":gamma" not in line))
        entries = w.list_of("gamma")["computers"]
        w.list_path("gamma").write_text(json.dumps({"computers": [{**entries[0], "jobs": 1}, entries[1]]}))
        broken = w.state()
        said = w.do("check", code=1)
        self.assertIn("✗ beta, missing: build-beta lets in gamma\n", said)
        self.assertIn("✗ gamma, missing: its list: alpha changes (jobs); new: gamma\n", said)
        self.assertRegex(self.ways(said)["gamma -> beta"], "✗ .*Permission denied")
        self.assertIn("5 of 6 ways work.", said)
        self.assertEqual(w.state(), broken, "to check changes nothing")
        w.do("apply")
        w.welcome("beta").write_text(re.sub('from="10.0.0.3",', "", w.welcome("beta").read_text()))
        self.assertRegex(self.ways(w.do("check", code=1))["gamma -> beta"], "✓ works, .*, and its key counts from any address")
        self.assertIn("6 of 6 ways work.", w.do("apply"))
        self.assertEqual(w.state(), before)

    def test_the_list_changed_by_hand(self) -> None:
        w = World.three(self)
        whole = w.list_of("alpha")
        for entry in whole["computers"]:
            if entry["name"] == "beta":
                entry.update({"on": False, "jobs": 1})
            if entry["name"] == "gamma":
                del entry["sends"]
        w.list_path("alpha").write_text(json.dumps(whole))
        said = w.do("apply")
        self.assertEqual(set(self.ways(said)), {"alpha -> gamma", "beta -> alpha", "beta -> gamma"})
        self.assertIn("3 of 3 ways work.", said)
        self.assertEqual(w.list_of("beta"), w.list_of("alpha"))
        self.assertEqual({host: set(w.lines(host)) for host in w.computers()}, dict.fromkeys(w.computers(), {"alpha", "beta"}))
        self.assertIn("as build-beta@10.0.0.2, off now", w.do("show"))

    def test_a_computer_takes_no_connection_for_a_while(self) -> None:
        w = World(self)
        w.do("add", "beta", "--ssh", "beta", "--takes", "some-org/*", JOBS=0)
        w.do("add", "gamma", "--ssh", "gamma", "--sends", JOBS=0)

        def shut(address: str, times: int) -> None:
            for number in range(times):
                (w.folder / "beta" / f"shut-for-{address}-{number}").touch()

        shut("10.0.0.1", 3)
        shut("10.0.0.3", 1)
        self.assertIn("2 of 2 ways work.", w.do("check", PAUSE=0.05))
        self.assertIn("build-beta@10.0.0.2 takes no connection just now, as sshd does for a while after some failed logins", w.said)
        self.assertEqual(list(w.folder.glob("beta/shut-*")), [])
        shut("10.0.0.1", 99)
        self.assertIn("beta did not answer: kex_exchange_identification: read: Connection reset by peer\n",
                      w.do("check", code=1, PAUSE=0.01))
        self.assertEqual(len(list(w.folder.glob("beta/shut-*"))), 89, "it does not go on for ever, and no job tries it, too")

    def test_a_connection_that_is_closed_without_a_word_is_tried_again(self) -> None:
        """First with an ssh that never says a word, then with the real one, which does so when the reset comes early enough."""
        spec = importlib.util.spec_from_file_location("computers_closed", World.script)
        module = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.PAUSE, module.tool.LINES = 0, Path(self.enterContext(tempfile.TemporaryDirectory()))
        silent = Path(self.enterContext(tempfile.TemporaryDirectory())) / "ssh"
        there.silent_ssh(silent)
        with unittest.mock.patch.dict(os.environ, PATH=f"{silent.parent}:{os.environ['PATH']}"):
            with self.assertRaisesRegex(module.Away, "^the connection was closed at once$"), contextlib.redirect_stderr(io.StringIO()):
                module.reach(module.into({"name": "x", "ssh": "x@127.0.0.1"}), "look")
        self.assertEqual(len(Path(f"{silent}.calls").read_text()), 10, "it gave up early")
        if not shutil.which("ssh"):
            self.skipTest("no ssh here")
        port, closed = there.closing_server(self)
        for number in range(1, 6):
            with self.assertRaises(module.Away) as away, contextlib.redirect_stderr(io.StringIO()) as said:
                module.reach(module.into({"name": "x", "ssh": "x@127.0.0.1", "port": port}), "look")
            self.assertRegex(str(away.exception), "^(the connection was closed at once|.*: Connection reset by peer)$")
            self.assertEqual(len(closed), 10 * number, "it gave up early")
            self.assertEqual(said.getvalue().count("takes no connection just now"), 1)

    def test_a_computer_gets_another_address(self) -> None:
        w = World(self)
        w.do("add", "beta", "--ssh", "beta", "--takes", "some-org/*")
        w.do("add", "gamma", "--ssh", "gamma", "--sends")
        aliases = w.computers()["alpha"]["ssh_config"]
        w.change("alpha", ssh_config={**aliases, "gamma": {**aliases["gamma"], "hostname": "10.0.0.33"}})
        w.change("gamma", address="10.0.0.33")
        self.assertIn("1 of 2 ways work.", w.do("check", code=1))
        self.assertIn("2 of 2 ways work.", w.do("apply"))
        self.assertTrue(w.lines("beta")["gamma"].startswith('from="10.0.0.33",restrict '))
        w.user("beta", "build-beta", sudo="free")  # its root gave it a rule for the program that limits its memory
        w.change("alpha", address="10.0.0.11")  # of the one where the command runs, root has to let it in once more
        self.assertIn("beta, missing: root makes the user build-beta without rights", w.do("check", code=1))
        self.assertIn("2 of 2 ways work.", w.do("apply"))
        self.assertEqual({sender: line.partition(",")[0] for sender, line in w.lines("beta").items()},
                         {"alpha": 'from="10.0.0.11"', "gamma": 'from="10.0.0.33"'})

    def test_a_login_that_leads_somewhere_else_changes_nothing_there(self) -> None:
        w = World(self)
        w.do("add", "beta", "--ssh", "beta", *BOTH, JOBS=0)
        aliases = w.computers()["alpha"]["ssh_config"]
        w.change("alpha", ssh_config={**aliases, "beta": aliases["gamma"]})
        before = w.state()
        self.assertIn("beta did not answer: `hostname` prints gamma there, and the list says beta", w.do("apply", code=1))
        self.assertEqual(w.state(), before)

    # --- to take one out ----------------------------------------------------------------------------

    def test_a_computer_is_taken_out(self) -> None:
        w = World.three(self)
        for host in w.computers():
            with w.welcome(host).open("a") as file:
                file.write("ssh-ed25519 AAAAhand somebody else\n")
        built = w.home("gamma", "build-gamma") / "builds" / "work" / "built.txt"
        built.parent.mkdir(parents=True, exist_ok=True)
        built.touch()
        said = w.do("remove", "gamma")
        self.assertEqual({host: set(w.lines(host)) for host in w.computers()},
                         {"alpha": {"alpha", "beta", "else"}, "beta": {"alpha", "beta", "else"}, "gamma": {"else"}})
        self.assertEqual([w.names(host) for host in w.computers()], [["alpha", "beta"], ["alpha", "beta"], []])
        self.assertIn("On gamma stay the user build-gamma with its files, the places and the limit.", said)
        self.assertIn("userdel --remove build-gamma\ngamma keeps its key. No computer that answered lets it in any more.\n", said)
        self.assertIn("build-gamma", w.computers()["gamma"]["users"])
        self.assertTrue(built.exists(), "it deletes no file")
        self.assertIn("2 of 2 ways work.", w.do("check"))
        self.assertIn("gamma is not in the list. In it: alpha, beta", w.do("remove", "gamma", code=2))
        w.do("add", "gamma", "--ssh", "gamma", *BOTH)
        self.assertIn("6 of 6 ways work.", w.said)

    def test_one_that_is_off_is_taken_out(self) -> None:
        w = World.three(self)
        w.change("gamma", on=False)
        said = w.do("remove", "gamma", code=1)
        self.assertEqual([w.names(host) for host in ("alpha", "beta")], [["alpha", "beta"]] * 2)
        self.assertEqual([set(w.lines(host)) for host in ("alpha", "beta")], [{"alpha", "beta"}] * 2)
        self.assertIn("build-gamma there still lets the others in, since it was not reached", said)
        self.assertIn("gamma keeps its key and its list, since it was not reached. No computer that answered lets it in", said)
        self.assertNotIn("answers again", said)
        self.assertIn("2 of 2 ways work.", w.do("check"))
        w.change("gamma", on=True)
        ways = self.ways(w.run_on("gamma", "check", code=1))
        self.assertRegex(ways["gamma -> alpha"], "✗ .*Permission denied")
        self.assertRegex(ways["gamma -> beta"], "✗ .*Permission denied")

    def test_a_step_that_fails_is_done_by_the_same_command(self) -> None:
        w, whole = World.three(self), World.three(self)
        whole.do("remove", "gamma", JOBS=0)
        folder = w.welcome("beta").parent
        folder.chmod(0o500)
        said = w.do("remove", "gamma", code=1)
        self.assertRegex(said, "✗ beta: build-beta no longer lets in gamma: PermissionError")
        self.assertIn("its list: gone: gamma: not yet, so that the same command does the rest", said)
        folder.chmod(0o700)
        w.do("remove", "gamma")
        self.assertEqual(w.state(), whole.state())

    def test_the_others_are_off_while_one_is_taken_out(self) -> None:
        w = World.three(self)
        w.change("beta", on=False)
        self.assertIn("When beta answers again", w.do("remove", "gamma", code=1))
        self.assertEqual((set(w.lines("beta")), w.names("beta")), ({"alpha", "beta", "gamma"}, ["alpha", "beta", "gamma"]))
        w.change("beta", on=True)
        w.do("apply")
        self.assertEqual((set(w.lines("beta")), w.names("beta")), ({"alpha", "beta"}, ["alpha", "beta"]))

    # --- what it refuses ----------------------------------------------------------------------------

    def test_wrong_use(self) -> None:
        w = World(self)
        before = w.state()
        for words, code, text in (
                ([], 0, "No computer is registered ("), (["check"], 0, "No computer is registered."),
                (["remove", "delta"], 2, "delta is not in the list. In it: no computer"), (["add"], 2, "add needs the name of a computer"),
                (["check", "beta"], 2, "check takes no name"), (["add", "beta"], 2, "add needs either --ssh LOGIN or --here"),
                (["add", "beta", "--ssh", "beta", "--here"], 2, "add needs either"),
                (["add", "beta", "--ssh=-oProxyCommand=touch x"], 2, "--ssh is a host alias, or user@host"),
                (["add", "beta", "--ssh", "beta"], 1, "say what it does: --takes OWNER/NAME, --sends, or both"),
                (["add", "beta", "--ssh", "beta", "--takes", "thing"], 1, "a repository is written as owner/name"),
                (["add", "beta", "--ssh", "beta", "--takes", "x/y", "--user", "a b"], 1, "cannot be a b"),
                (["add", "delta", "--ssh", "delta", "--sends"], 1, "Could not resolve hostname delta"),
                (["add", "alpha", "--here", "--takes", "x/y"], 1, "--address HOST: how do the others reach this computer?")):
            with self.subTest(words=words):
                self.assertIn(text, w.do(*words or ["show"], code=code))
        self.assertEqual({user for _, _, _, user, _ in w.calls("ssh")}, {"ann"})
        self.assertEqual(w.state(), before)
        w.do("add", "beta", "--ssh", "beta", "--takes", "some-org/*")
        self.assertIn("beta is the computer beta in the list, and this one is gamma: take another name",
                      w.do("add", "beta", "--ssh", "gamma", "--sends", code=1))
        self.assertIn("it sends no builds, so it has no way to the others", self.taker_asks(w))

    def taker_asks(self, w: World) -> str:
        """What beta says, which takes builds only, when somebody gives it the list and asks there."""
        w.list_path("beta").parent.mkdir(parents=True, exist_ok=True)
        for name in ("config.json", "computers.json"):
            shutil.copy(w.list_path("alpha").with_name(name), w.list_path("beta").with_name(name))
        return w.run_on("beta", "check", code=1)

    def test_what_a_computer_must_have(self) -> None:
        w = World(self)
        (w.home("beta") / ".local" / "bin" / w.tool.stem).unlink()
        w.change("gamma", scopes=False)
        self.assertIn("gamma: `systemd-run --user` does not work in that login, so a job gets no limit of its own",
                      w.do("add", "gamma", "--ssh", "gamma", "--takes", "some-org/*"))
        self.assertNotIn("limit", w.entry("gamma"))
        self.assertRegex(w.do("add", "beta", "--ssh", "beta", "--sends", code=1),
                         r"✗ beta -> gamma: not tried: \S+-build-slot is not there\. Install the plugin on that computer")
        self.assertIn("1 of 2 ways work.", w.said)
        w.change("beta", users={"root": {"groups": ["root"], "uid": 0}})
        w.change("alpha", logins={"ann": ["root@beta", "ann@gamma"]})
        self.assertIn("a user starts the builds, not root", w.do("add", "beta", "--ssh", "root@10.0.0.2", "--sends", code=1))
        w.do("remove", "beta", code=None)
        w.do("add", "beta", "--ssh", "root@10.0.0.2", "--takes", "some-org/*")  # but root may look after one that takes them
        self.assertIn("2 of 2 ways work.", w.said)

    # --- without a world ----------------------------------------------------------------------------

    def load(self):
        spec = importlib.util.spec_from_file_location("computers", World.script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_an_address_becomes_an_option_of_the_key(self) -> None:
        only_from = self.load().only_from
        self.assertEqual(only_from("192.0.2.7"), 'from="192.0.2.7",')
        self.assertEqual(only_from("2001:db8:1:2:aaaa::7"), 'from="2001:db8:1:2::/64",')  # it takes a new one every day
        self.assertEqual(only_from("fe80::1%eth0", "127.0.0.1", "::1"), 'from="fe80::/64,127.0.0.1,::1",')
        for address in "", "*", 'x",command="y', "192.0.2.7\nssh-ed25519 AAAA":
            self.assertEqual(only_from(address), "")

    def test_the_program_that_is_sent_is_complete(self) -> None:
        text = self.load().program()
        nodes = list(ast.walk(ast.parse(text)))
        known = {node.name for node in nodes if isinstance(node, ast.FunctionDef)} | {node.arg for node in nodes if isinstance(node, ast.arg)}
        known |= {node.id for node in nodes if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}
        known |= {alias.asname or alias.name for node in nodes if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
        known |= {node.name for node in nodes if isinstance(node, ast.ExceptHandler) and node.name}
        used = {node.id for node in nodes if isinstance(node, ast.Name)}
        self.assertEqual(used - known - set(dir(builtins)), set(), "it uses names that are not sent")


# A second computer out of this one: an sshd that says another name, and bob, who looks after it and whose agents live there.
SECOND = r"""
[ -x /usr/sbin/sshd ] || sudo apt-get install -y -qq openssh-server >/dev/null
sudo ssh-keygen -A >/dev/null
sudo mv /etc/skel /opt/skel && sudo mkdir /etc/skel  # a hosted machine has gigabytes of tools there, for every new user
sudo cp -r "$SKILL" /opt/skill
sudo chmod -R a+rX /opt/skill
echo "127.0.1.1 second" | sudo tee -a /etc/hosts >/dev/null
sudo sed -i '/^XDG_/d' /etc/environment  # there these are the folders of one user, for all (actions/runner-images#14649)
sudo useradd --create-home --shell /bin/bash bob
echo "bob ALL=(ALL) NOPASSWD: ALL" | sudo tee /etc/sudoers.d/bob >/dev/null
umask 077
mkdir -p ~/.ssh ~/.local/bin
ssh-keygen -q -t ed25519 -N "" -f ~/.ssh/by-hand
printf 'Host second\n  HostName 127.0.0.1\n  Port 2222\n  User bob\n  IdentityFile ~/.ssh/by-hand\n' >>~/.ssh/config
printf '#!/bin/sh\nexec /usr/bin/python3 /opt/skill/scripts/%s.py "$@"\n' "$NAME" >~/.local/bin/$NAME
chmod 755 ~/.local/bin/$NAME
sudo install -d -m 700 -o bob -g bob /home/bob/.ssh /home/bob/.local /home/bob/.local/bin
sudo install -m 600 -o bob -g bob ~/.ssh/by-hand.pub /home/bob/.ssh/authorized_keys
sudo install -m 755 -o bob -g bob ~/.local/bin/$NAME /home/bob/.local/bin/$NAME
sudo mkdir -p /run/sshd
sudo systemctl start ssh || sudo /usr/sbin/sshd
sudo unshare --uts sh -c 'hostname second && exec /usr/sbin/sshd -p 2222 -o PidFile=none'
for try in 1 2 3 4 5 6 7 8 9 10; do
  keys=$(ssh-keyscan -p 2222 127.0.0.1 2>/dev/null) || true
  [ -n "$keys" ] && break
  sleep 0.5
done
echo "$keys" >>~/.ssh/known_hosts
[ "$(ssh -o BatchMode=yes second hostname)" = second ]
"""


class ThrowawayTest(unittest.TestCase):
    """The real sshd, sudo, useradd, su and systemd. The parts build on each other, so they are one test."""
    maxDiff = None

    def sh(self, command: str, code: int | None = 0) -> str:
        for _ in range(12):
            begun = time.monotonic()
            run = subprocess.run(["bash", "-euc", command], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=WAIT,
                                 env={**os.environ, "NAME": World.tool.stem, "SKILL": str(World.tool.parents[1])})
            print(f"{time.monotonic() - begun:5.1f} s  exit {run.returncode}  {command.strip().splitlines()[0][:150]}", flush=True)
            shut = not run.stderr.strip() or re.search("kex_exchange_identification|Connection (reset|closed) by", run.stderr)
            if not command.startswith("ssh ") or run.returncode != 255 or not shut:
                break
            time.sleep(5)  # after some failed logins the sshd takes no connection for a while; the command waits by itself
        if code is not None:
            self.assertEqual(run.returncode, code, f"{command}\n{run.stdout}{run.stderr}")
        return run.stdout + run.stderr

    def do(self, words: str, code: int | None = 0) -> str:
        return self.sh(f"'{there.ROOT}/cli/bin/main' computers {words}", code)

    def test_two_computers(self) -> None:
        try:
            self.parts()
        except AssertionError:
            print(self.sh("sudo journalctl --no-pager -q -n 40 -t sshd -t sshd-session -t sshd-auth", None))
            print(self.sh("ls -la ~/.ssh; ssh second ls -la .ssh; sudo sh -c 'ls -la /home/build-*/.ssh'", None))
            raise

    def parts(self) -> None:
        self.sh(SECOND)
        name, path = World.tool.stem.split("-")[0], Path.home() / ".config" / World.tool.stem.split("-")[0] / "computers.json"

        def by_hand() -> None:  # a hosted machine has less disk than `add` asks for
            path.write_text(path.read_text().replace('"disk_gb": 30', '"disk_gb": 1'))

        # one login made by hand, and both ways are open
        self.do("add second --ssh second --takes 'some-org/*' --sends --yes", None)
        by_hand()
        self.assertIn("1 of 1 ways work.", self.do("apply --yes"))
        first = json.loads(path.read_text())["computers"][0]["name"]
        self.do(f"add {first} --here --takes 'some-org/*' --address 127.0.0.1 --yes", None)
        by_hand()
        self.assertIn("2 of 2 ways work.", self.do("apply --yes"))
        self.assertIn("2 of 2 ways work.", self.do("check"))
        said = self.do("add second --ssh second")  # nothing is missing, so it asks for no yes
        self.assertIn("Every computer is as the list says.\n", said)
        self.assertEqual(self.sh(f"ssh second cat .config/{name}/computers.json"), path.read_text())

        # a job in both directions: over there, as the build user, in its slice and in a scope of its own
        job = (f"cd $(mktemp -d) && git init -q && git remote add origin https://x.invalid/some-org/thing && echo sent >a.txt && "
               f"~/.local/bin/{name}-build-slot --there --only-there -o back.txt sh -c "
               "'hostname; id -un; cat a.txt /proc/self/cgroup; id -un >back.txt' 2>/dev/null && cat back.txt")
        here = os.uname().nodename
        for command, host, user in (job, "second", "build-second"), (f"ssh second {shlex.quote(job)}", here, f"build-{first}"):
            uid = self.sh(f"id -u {user}").strip()
            self.assertRegex(self.sh(command), rf"\A{re.escape(host)}\n{user}\nsent\n0::/user\.slice/user-{uid}\.slice/user@{uid}\.service/.*\.scope\n"
                                                rf"{user}\n\Z")
            self.assertRegex(self.sh(f"systemctl show user-{uid}.slice -p MemoryMax --value"), r"\A\d+\n\Z")
            self.assertEqual(self.sh(f"sudo passwd --status {user}").split()[1], "L")
            self.assertEqual(self.sh(f"id -Gn {user}"), f"{user}\n")
            self.assertEqual(self.sh(f"sudo stat -c '%a %U %G' ~{user} ~{user}/.ssh ~{user}/.ssh/authorized_keys"),
                             f"700 {user} {user}\n700 {user} {user}\n600 {user} {user}\n")
            lines = self.sh(f"sudo cat ~{user}/.ssh/authorized_keys").splitlines()
            self.assertEqual({line.rpartition(":")[2] for line in lines}, {here, "second"})
            for line in lines:
                self.assertRegex(line, r'\Afrom="127\.0\.0\.1[^"]*",restrict ssh-ed25519 \S+ \S+\Z')
        self.assertEqual(self.sh("cd /var/lib/build-places && stat -c '%a %U %n' . *"),
                         "755 root .\n644 root place-1.lock\n644 root place-2.lock\n")

        # what the key opens, and what not
        login = f"-F none -i ~/.ssh/{name}-builds -o IdentitiesOnly=yes -o BatchMode=yes -p 2222 build-second@127.0.0.1"
        self.assertEqual(self.sh(f"ssh {login} id -un"), "build-second\n")
        self.assertIn("PTY allocation request failed", self.sh(f"ssh -tt {login} tty", 255))
        self.assertIn("prohibited", self.sh(f"ssh -W 127.0.0.1:22 {login}", 255))
        self.assertIn("Permission denied", self.sh(f"ssh -b 127.0.0.2 {login} true", 255), "it came from another address")

        # a user with rights gets no key
        for user, more, why in (("a", "sudo usermod -aG adm build-a", "is in the group adm"),
                                ("b", "echo build-b:$(openssl rand -hex 9) | sudo chpasswd", "can log in with a password, or without any"),
                                ("c", "echo 'build-c ALL=(ALL) NOPASSWD: /bin/true' | sudo tee /etc/sudoers.d/c", "may use sudo")):
            self.sh(f"sudo useradd --create-home build-{user}; {more}")
            self.assertIn(f"build-{user} {why}", self.do(f"add {user} --ssh second --takes x/y --yes", 1))
            self.sh(f"sudo test ! -e ~build-{user}/.ssh")
            self.do(f"remove {user} --yes", None)

        # out again
        said = self.do("remove second --yes")
        self.assertIn("On second stay the user build-second with its files, the places and the limit.", said)
        self.assertIn("Permission denied", self.sh(f"ssh {login} true", 255))
        self.assertEqual(json.loads(self.sh(f"ssh second cat .config/{name}/computers.json")), {"computers": []})
        self.assertNotIn("second", self.sh(f"sudo cat ~build-{first}/.ssh/authorized_keys"))
        said = self.do("add second --ssh second --takes 'some-org/*' --yes", None)  # with the user that is there
        self.assertRegex(said, r"✓ second: root makes the user build-second without rights")


def main() -> int:
    parser = there.options(__doc__)
    parser.add_argument("--throwaway", action="store_true", help="only on a hosted machine: it gets new users, logins and "
                        "files in /etc")
    given = parser.parse_args()
    if given.throwaway and os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        parser.error("--throwaway makes users and changes /etc: only a hosted machine is thrown away after it")
    if sys.platform != "linux":
        print("computers_test: skipped, the other computers run Linux")
        return 0
    World.tool = there.build()
    World.script = World.tool.with_name("computers.py")
    try:
        return there.run_all(ThrowawayTest if given.throwaway else ComputersTest, given.names, given.jobs)
    finally:
        World.keeper.doCleanups()


if __name__ == "__main__":
    sys.exit(main())
