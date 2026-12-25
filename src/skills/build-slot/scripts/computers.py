#!/usr/bin/env python3
"""@PLUGIN@-cli computers: the computers that build for each other, for `@PLUGIN@-build-slot --there`.

    computers                       show the list; this contacts nobody
    computers add NAME --ssh LOGIN [--takes OWNER/NAME]... [--sends]
                                    register a computer, or change what it does
    computers check                 try every way with a small job, and name what is missing; this changes nothing
    computers apply                 make every computer as the list says: after a change of it, or when one was off
    computers remove NAME           take a computer out

add, apply and remove first show each step on each computer. They go on after a yes at the terminal, or with --yes. They can
be repeated: a second run does only what is missing. No computer is contacted that is not in the list or named with --ssh.

    --ssh LOGIN     your own login on that computer, as you use it with ssh; it is never used for a build
    --here          instead of --ssh: the computer you are on
    --takes REPO    it takes builds of this repository: owner/name of the remote `origin`; owner/* is all of an owner.
                    Name all of them each time: they replace those in the list
    --sends         bots or people start builds there
    --user NAME     the user that builds there (default: build-<name of the entry>); one that is missing is made
    --address HOST  how the others reach it (default: what ssh makes of LOGIN)
    --yes           the owner has seen the steps and said yes

Every computer that sends gets the same list and makes a key of its own, only for this: ~/.ssh/@PLUGIN@-builds. Its private
half never leaves the computer. The public half goes to the build users of the computers that take builds, and to nobody
else: without a terminal, without forwarding, and only from the address of that computer. A build user has no rights. Making
it needs root there, once: by `sudo` over your login when that asks for no password, else you get the one line to run.

Exit codes: 0 all is as the list says; 1 something is missing, or was not done without a yes; 2 wrong use.
Linux computers take builds, Linux and macOS send them. Standard library only.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import glob
import inspect
import ipaddress
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path
from typing import Callable, NamedTuple

NAME = "@PLUGIN@"  # the build writes the plugin's name here; in the source tree the placeholder is still there
if NAME.startswith("@"):
    NAME = os.environ.get("PLUGIN_NAME", "swe")
KEY = f"{NAME}-builds"  # the key in ~/.ssh, and the mark of a line that this command wrote
ANSWER = f"{KEY} answers: "
LOCKS, SYSTEMD = "/var/lib/build-places", "/etc/systemd/system"
HERE = [sys.executable, "-I", "-S", "-c"]  # how a program runs on this computer
# The seconds between two tries when a computer takes no connection. After about four failed logins a new sshd takes none from
# that address for 15 seconds and more, also none that would be right.
PAUSE = 5.0
# Groups that lead to root.
RIGHTS = {"root", "sudo", "wheel", "admin", "adm", "docker", "lxd", "incus-admin", "libvirt", "disk", "shadow"}


def load_tool() -> types.ModuleType:
    """The command that sends the builds. How the list is written and how a login works stands there, once."""
    path, = Path(__file__).resolve().parent.glob("*-build-slot.py")
    tool = sys.modules["build_slot"] = types.ModuleType("build_slot")
    tool.__file__ = str(path)
    exec(compile(path.read_text(encoding="utf-8").replace("@" + "PLUGIN@", NAME), str(path), "exec"), tool.__dict__)
    return tool


tool = load_tool()
SHUT = ("kex_exchange_identification", "Connection reset by peer", tool.CLOSED)  # what is said then


class Problem(Exception):
    """Something could not be done. The text says what."""

    def __init__(self, why: str, code: int = 1) -> None:
        super().__init__(why)
        self.code = code


class Away(Problem):
    """No login. `refused`: the computer is there and does not let this user in."""

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.refused = "Permission denied" in why


# --- what runs on each computer ------------------------------------------------------------------------
#
# These functions are sent over the login, so they use only each other and the names that program() sets.

def put(path: Path, text: str, mode: int) -> None:
    """Writes the whole file or nothing of it; one that is there keeps its rights."""
    path = path.resolve()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    new = path.with_name(f".{path.name}.{os.getpid()}")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as file:
        file.write(text.encode("utf-8", "surrogateescape"))
    os.chmod(new, stat.S_IMODE(path.stat().st_mode) if path.exists() else mode)
    os.replace(new, path)


def settings() -> tuple[Path, dict, Path]:
    """config.json, what is in it, and the list of computers that it names, or that it will."""
    base = os.environ.get("XDG_CONFIG_HOME", "").strip() or "~/.config"
    config = Path(os.environ.get("SWE_CONFIG", "").strip() or f"{base}/{NAME}/config.json").expanduser()
    found = json.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
    return config, found, config.parent / Path(str(found.get("computers") or "computers.json")).expanduser()


def text_of(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="surrogateescape")
    except OSError:
        return ""


def output(*command: str) -> str:
    """What it prints; nothing when it fails or is not there."""
    try:
        run = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return run.stdout.strip() if run.returncode == 0 else ""


def works(*command: str) -> bool:
    return output("sh", "-c", '"$@" >/dev/null 2>&1 && echo yes', "sh", *command) == "yes"


def our_lines() -> list[str]:
    """The lines of this command among those that let somebody in as this user."""
    lines = text_of(Path.home() / ".ssh/authorized_keys").splitlines()
    return [line for line in lines if line.split()[-1:] and line.split()[-1].startswith(f"{KEY}:")]


def build_command() -> str:
    path = f"{Path.home()}/.local/bin:{os.environ.get('PATH', os.defpath)}"
    return shutil.which(f"{NAME}-build-slot", path=path) or ""


def look(more: bool = False) -> dict:
    """This user on this computer; with `more` also what an entry of the list says about the computer."""
    key, way = Path.home() / ".ssh" / KEY, [*os.environ.get("SSH_CONNECTION", "").split(), "", "", ""]
    found = {"host": os.uname().nodename, "user": output("id", "-un"), "groups": output("id", "-nG").split(),
             "key": " ".join(text_of(key.with_name(f"{KEY}.pub")).split()[:2]) if key.exists() else "",
             "lets_in": our_lines(), "from": way[0], "at": way[2], "command": build_command(), "list": None}
    try:
        _, values, path = settings()
        found["list"] = path.read_text(encoding="utf-8") if values.get("computers") else None
    except (OSError, ValueError, AttributeError):  # keep_list() says what is wrong
        pass
    if more:
        keys = [text_of(Path(path)).split()[:2] for path in sorted(glob.glob("/etc/ssh/ssh_host_*_key.pub"))]
        found.update(system=sys.platform, host_key=[" ".join(words) for words in keys if len(words) == 2],
                     missing=[name for name in ("git", "ssh", "rsync") if not shutil.which(name)],
                     cpus=os.cpu_count() or 1, memory=os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30,
                     scope=works("systemd-run", "--user", "--scope", "--quiet", "true"))
    return found


def make_key() -> str:
    """The public half of this computer's own key."""
    path = Path.home() / ".ssh" / KEY
    if not path.exists():
        path.parent.mkdir(mode=0o700, exist_ok=True)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"{KEY}:{os.uname().nodename}", "-f", str(path)],
                       check=True, stdin=subprocess.DEVNULL, capture_output=True)
        path.chmod(0o600)  # in a folder with a default ACL its umask did not count, and ssh takes no key that others can read
    return " ".join(text_of(path.with_name(f"{KEY}.pub")).split()[:2])


def keep_list(text: str) -> None:
    config, values, path = settings()
    put(path, text, 0o600)
    if not values.get("computers"):
        put(config, json.dumps({**values, "computers": path.name}, indent=2, ensure_ascii=False) + "\n", 0o600)


def let_in(lines: list[str]) -> None:
    """Of the lines that let somebody in as this user, those of this command are now these. Every other line stays."""
    path, ours = Path.home() / ".ssh/authorized_keys", set(our_lines())
    others = [line for line in text_of(path).splitlines() if line not in ours]
    put(path, "".join(f"{line}\n" for line in [*others, *lines]), 0o600)


def may_root() -> bool:
    return os.getuid() == 0 or works("sudo", "-n", "true")


def as_root(script: str) -> str:
    """Nothing, or why it failed."""
    sudo = [] if os.getuid() == 0 else ["sudo", "-n"]
    run = subprocess.run([*sudo, "sh", "-s"], input=script, capture_output=True, text=True)
    return "" if run.returncode == 0 else (run.stderr.strip() or f"exit code {run.returncode}")[-300:]


def keep_script(script: str) -> str:
    path = Path.home() / f".cache/{KEY}/as-root.sh"
    put(path, script, 0o600)
    return str(path)


def try_way(entry: str, repository: str) -> dict:
    """A small real job for that entry, from a worktree that is there only for this. The job prints from where it came."""
    tree = Path.home() / f".cache/{KEY}/trial"
    tree.mkdir(mode=0o700, parents=True, exist_ok=True)
    (tree / "trial.txt").write_text("trial\n")
    for words in ["init", "-q"], ["config", "remote.origin.url", f"https://trial.invalid/{repository}"]:
        subprocess.run(["git", "-C", str(tree), *words], check=True, stdin=subprocess.DEVNULL, capture_output=True)
    begun, job = time.monotonic(), ["sh", "-c", "cat trial.txt; echo $SSH_CONNECTION"]
    for wait in "0", "20":
        run = subprocess.run([build_command(), "--there", "--only-there", "--on", entry, "--wait", wait, *job], cwd=tree,
                             stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if any(text in run.stderr for text in SHUT):
            time.sleep(4 * PAUSE)
        elif "places are busy" not in run.stderr:  # nothing else gets better in a few seconds
            break
    said = [line.partition(": ")[2].removeprefix(f"{entry}: ") for line in run.stderr.splitlines()]
    why, lines = [text for text in said if not text.startswith("no other computer has a place")], run.stdout.splitlines()
    return {"works": run.returncode == 0 and lines[:1] == ["trial"], "from": lines[1].split(" ")[0] if len(lines) > 1 else "",
            "why": "; ".join(why)[-400:] or f"exit code {run.returncode}", "seconds": time.monotonic() - begun}


def answer() -> None:
    """The program: one line of JSON says which function runs. The answer has a mark, since a login may print more."""
    name, given = json.loads(sys.stdin.readline())
    try:
        said = {"said": globals()[name](*given)}
    except Exception as error:
        said = {"error": f"{type(error).__name__}: {getattr(error, 'stderr', None) or error}"}
    print("\n" + ANSWER + json.dumps(said), flush=True)


SENT = (put, settings, text_of, output, works, our_lines, build_command, look, make_key, keep_list, let_in, may_root, as_root,
        keep_script, try_way, answer)


def program() -> str:
    return "\n\n".join((
        "from __future__ import annotations",
        "import glob, json, os, shutil, stat, subprocess, sys, time\nfrom pathlib import Path",
        f"NAME, KEY, ANSWER, SHUT, PAUSE = {(NAME, KEY, ANSWER, SHUT, PAUSE)!r}",
        *map(inspect.getsource, SENT),
        "answer()\n"))


# --- the way to a computer -----------------------------------------------------------------------------

def reach(words: list[str] | None, name: str, *given: object, seconds: float = 40) -> object:
    """What one of the functions above says: on this computer, or on the one behind these words of ssh."""
    command = [*HERE, program()] if words is None else [*words, tool.starts(program())]
    for tries in range(10):
        if tries:
            time.sleep(PAUSE)
        with tempfile.TemporaryFile() as said:  # no pipe: the connection that stays open would keep it open, too
            try:
                run = subprocess.run(command, input=f"{json.dumps([name, given])}\n".encode(), timeout=seconds,
                                     stdout=subprocess.PIPE, stderr=said, start_new_session=True)
            except subprocess.TimeoutExpired:
                raise Away(f"no answer in {seconds:.0f} s") from None
            _, mark, found = run.stdout.decode("utf-8", "replace").rpartition(f"\n{ANSWER}")
            said.seek(0)
            why = "" if mark else tool.ssh_says(run.returncode, said.read())
        if not any(text in why for text in SHUT):
            break
        if not tries:
            print(f"{command[-2]} takes no connection just now, as sshd does for a while after some failed logins: trying again "
                  "for up to a minute", file=sys.stderr, flush=True)
    if why:
        raise Away(why)
    answered = json.loads(found)
    if "error" in answered:
        raise Problem(answered["error"])
    return answered["said"]


def over(login: str) -> list[str]:
    """The user's own login, with the user's own settings of ssh."""
    return [*tool.ssh({"name": f"login {login}"}, first=True), login]


def into(entry: dict) -> list[str]:
    """The login of the builds."""
    return [*tool.ssh(entry, first=True), entry["ssh"]]


def meant(login: str) -> dict[str, str]:
    """What ssh makes of a login: the others do not know the names in this user's settings."""
    return dict(line.split(" ", 1) for line in output("ssh", "-G", "--", login).splitlines() if " " in line)


def mark_of(line: str) -> str:
    return line.split()[-1].removeprefix(f"{KEY}:")


def only_from(*addresses: str) -> str:
    """The option that lets a key in from there only. In IPv6 that is the network: a computer changes its address there."""
    parts = []
    for address in addresses:
        try:
            found = ipaddress.ip_address(address.partition("%")[0])
        except ValueError:
            return ""
        same = found.version == 4 or found.is_loopback
        parts.append(str(found if same else ipaddress.ip_network((found, 64), strict=False)))
    return f'from="{",".join(dict.fromkeys(parts))}",'


def root_script(entry: dict, key: str) -> str:
    """What root does where builds are taken. It can run again, and it leaves alone what is there. In the home folder of the
    build user it does nothing itself: a build could have put a link there. A user who builds already may have got a rule of
    sudo from its root since, for the program that limits its memory."""
    locks, places = shlex.quote(entry.get("locks", "")), range(1, entry.get("places", 0) + 1) if "locks" in entry else ()
    return f"""set -eu
export LC_ALL=C
umask 022
user={shlex.quote(user_of(entry))}
stop() {{ echo "$user $1: builds need a user of their own, without rights" >&2; exit 1; }}
if id "$user" >/dev/null 2>&1; then
  for group in $(id -nG "$user"); do
    case " {" ".join(sorted(RIGHTS))} " in *" $group "*) stop "is in the group $group";; esac
  done
  if ! su -s /bin/sh "$user" -c 'grep -qs " {KEY}:" ~/.ssh/authorized_keys'; then
    case "$(passwd --status "$user")" in "$user L"*) ;; *) stop "can log in with a password, or without any";; esac
    if sudo -l -U "$user" 2>/dev/null | grep -q "may run"; then stop "may use sudo"; fi
  fi
else
  useradd --create-home --shell /bin/bash --password "*" --comment "builds of other computers" "$user"
fi
su -s /bin/sh "$user" <<'END'
set -eu
umask 077
cd
mkdir -p .ssh
touch .ssh/authorized_keys
chmod 700 . .ssh
chmod 600 .ssh/authorized_keys
sed -i -e '/ {KEY}:{tool.HOST.replace(".", chr(92) + ".")}$/d' -e '$a\\' .ssh/authorized_keys
echo 'restrict {key} {KEY}:{tool.HOST}' >>.ssh/authorized_keys
END
""" + (f"""# whoever builds here, for whatever user, holds one of these files while the build runs
[ -d {locks} ] || install -d -m 755 {locks}
for number in {" ".join(map(str, places))}; do
  [ -e {locks}/place-$number.lock ] || install -m 644 /dev/null {locks}/place-$number.lock
done
""" if places else "") + f"""limits={SYSTEMD}/user-$(id -u "$user").slice.d
if [ -d /run/systemd/system ] && [ ! -e "$limits/{KEY}.conf" ]; then
  install -d -m 755 "$limits"
  echo '# all that this user runs, together
[Slice]
MemoryMax=75%
MemorySwapMax=0
CPUWeight=50
IOWeight=50
TasksMax=8192' >"$limits/{KEY}.conf"
  systemctl daemon-reload
fi
"""


def user_of(entry: dict) -> str:
    return entry["ssh"].rpartition("@")[0]


# --- what is, what shall be, and the steps between them ------------------------------------------------

# The order of the steps. The list here is the first, so that `apply` can finish what broke; when a computer goes it is the
# last, so that the same command finds the entry again.
FIRST, KEYS, ROOT, LET_IN, LISTS, LAST = range(6)


class Step(NamedTuple):
    order: int
    host: str
    text: str
    do: Callable[[], object]


class Team:
    """The computers as the list shall be. `leaving` are the entries that go. `by_hand` is, by the name of an entry, the login
    that it had before this command took it over."""

    def __init__(self, entries: list[dict], leaving: list[dict], by_hand: dict[str, str], more: dict) -> None:
        self.entries, self.leaving, self.by_hand, self.more = entries, leaving, by_hand, more
        self.seen: dict[str, dict] = {}  # by host: look(), as whoever looks after the computer
        self.inside: dict[str, dict] = {}  # by name of the entry: look(), as its build user
        self.unseen: dict[str, Away] = {}  # by host, and
        self.closed: dict[str, Away] = {}  # by name of the entry: why not
        self.doors: dict[str, list[str]] = {}  # by name of the entry: the login of its build user that worked
        self.keys: dict[str, str] = {}  # by host: the public half
        self.writes = threading.Lock()
        self.logins = {entry["host"]: entry["admin"] for entry in [*leaving, *entries] if "admin" in entry}
        self.hosts = list(dict.fromkeys(entry["host"] for entry in [*entries, *leaving]))
        self.senders = [host for host in self.hosts if any(entry.get("sends") for entry in entries if entry["host"] == host)]
        self.stopped = [entry["host"] for entry in leaving if entry.get("sends") and entry["host"] not in self.senders]
        self.takers = [entry for entry in entries if "host_key" in entry]  # an entry without one was made by hand

    def called(self, host: str) -> str:
        names = [entry["name"] for entry in [*self.entries, *self.leaving] if entry["host"] == host]
        return (", ".join(names) or host) + (" (this computer)" if host == tool.HOST else "")

    def way(self, host: str) -> list[str] | None:
        if host == tool.HOST:
            return None
        if host not in self.logins:
            raise Away("the list names no `admin` login for it")
        return over(self.logins[host])

    def look(self) -> None:
        """Asks all of them at once."""
        def as_admin(host: str) -> None:
            try:
                seen = reach(self.way(host), "look")
                if seen["host"] != host:
                    raise Away(f"`hostname` prints {seen['host']} there, and the list says {host}")
                self.seen[host] = seen
                self.learn(host, seen["key"])
            except Problem as error:
                self.unseen[host] = error if isinstance(error, Away) else Away(str(error))

        def as_builder(entry: dict) -> None:
            for words in [into(entry), *([over(self.by_hand[entry["name"]])] if entry["name"] in self.by_hand else [])]:
                try:
                    return self.enter(entry, words)
                except Problem as error:
                    self.closed.setdefault(entry["name"], error if isinstance(error, Away) else Away(str(error)))
            if self.closed[entry["name"]].refused and entry["host"] not in admins:
                as_admin(entry["host"])  # its root has to let this computer in

        admins = {*self.senders, *self.stopped}
        with concurrent.futures.ThreadPoolExecutor(16) as pool:
            for done in [*(pool.submit(as_admin, host) for host in admins),
                         *(pool.submit(as_builder, entry) for entry in [*self.takers, *self.leaving] if "host_key" in entry)]:
                done.result()
        if tool.HOST in self.unseen:
            raise Problem(f"this computer: {self.unseen[tool.HOST]}")

    def enter(self, entry: dict, words: list[str]) -> None:
        self.inside[entry["name"]] = reach(words, "look")
        self.doors[entry["name"]] = words
        self.closed.pop(entry["name"], None)

    def let_in(self, entry: dict, lines: list[str]) -> None:
        reach(self.doors[entry["name"]], "let_in", lines)
        self.inside[entry["name"]]["lets_in"] = lines

    def learn(self, host: str, key: str) -> None:
        if key and not re.fullmatch(tool.HOST_KEY, key):  # it goes into a file that lets people in
            raise Problem(f"its public key cannot be read: ~/.ssh/{KEY}.pub")
        if key:
            self.keys[host] = key

    def away(self) -> dict[str, Away]:
        """Which computers did not answer, by host. One that only refuses the login of the builds waits for its root."""
        host_of = {entry["name"]: entry["host"] for entry in [*self.entries, *self.leaving]}
        return {**{host_of[name]: why for name, why in self.closed.items() if not why.refused}, **self.unseen}

    # --- the steps ---

    def text(self) -> str:
        return json.dumps({**self.more, "computers": self.entries}, indent=2, ensure_ascii=False) + "\n"

    def change(self, old: str | None) -> str:
        """What the list of a computer gains and loses; nothing when it is the same."""
        try:
            before = json.loads(old or "{}")
            if before == json.loads(self.text()):
                return ""
            there = {entry["name"]: entry for entry in before.get("computers", [])}
        except (ValueError, AttributeError, KeyError, TypeError):
            there = {}
        now, parts = {entry["name"]: entry for entry in self.entries}, []
        for name in now:
            if name in there and there[name] != now[name]:
                fields = [key for key in {**there[name], **now[name]} if there[name].get(key) != now[name].get(key)]
                parts.append(f"{name} changes ({', '.join(fields)})")
        for what, names in (("new", now.keys() - there.keys()), ("gone", there.keys() - now.keys())):
            if names:
                parts.append(f"{what}: {', '.join(sorted(names))}")
        return "; ".join(parts) or "in another order"

    def steps(self) -> list[Step]:
        steps = []
        for host in self.senders:
            seen = self.seen.get(host)
            if not seen:
                continue
            if not seen["key"] and self.takers:
                steps.append(Step(KEYS, host, f"makes its own key for builds, ~/.ssh/{KEY}",
                                  lambda host=host: self.learn(host, reach(self.way(host), "make_key"))))
            change = self.change(seen["list"])
            if change:
                order = LISTS if host != tool.HOST else LAST if self.leaving else FIRST
                steps.append(Step(order, host, f"its list: {change}", lambda host=host: self.give(host, self.text())))
        for host in self.stopped:
            if host in self.seen and self.seen[host]["list"]:
                empty = json.dumps({"computers": []}) + "\n"
                if json.loads(empty) != json.loads(self.seen[host]["list"]):
                    steps.append(Step(LISTS, host, "its list becomes empty", lambda host=host: self.give(host, empty)))
        for entry in self.takers:
            steps += self.steps_inside(entry)
        for entry in self.leaving:
            if self.inside.get(entry["name"], {}).get("lets_in"):
                steps.append(Step(LISTS, entry["host"], f"{user_of(entry)} lets nobody in any more",
                                  lambda entry=entry: self.let_in(entry, [])))
        return sorted(steps, key=lambda step: step.order)

    def steps_inside(self, entry: dict) -> list[Step]:
        """What a computer that takes builds needs: its user, and who comes in as this user."""
        name, host, user, there = entry["name"], entry["host"], user_of(entry), self.inside.get(entry["name"])
        if not there and not (self.closed[name].refused and host in self.seen):
            return []
        steps = []
        if not there:
            script = root_script(entry, self.keys.get(tool.HOST, "<the key of this computer>")).splitlines()
            what = f"root makes the user {user} without rights, places and a limit, where they are missing, and lets this " \
                   "computer in:"
            steps.append(Step(ROOT, host, "\n      ".join([what, *script]), lambda: self.root(entry)))
        elif self.rights(there):
            return [Step(ROOT, host, f"{user} {self.rights(there)}: nothing is opened to it", lambda: self.refuse())]
        old = {mark_of(line): line for line in there["lets_in"]} if there else {}
        new = [one for one in self.senders if one in self.seen and self.keys.get(one, "?") not in old.get(one, "")]
        gone = [one for one in old if one not in self.senders]
        parts = [f"{user} {what} {', '.join('its own computer' if one == host else self.called(one) for one in ones)}"
                 for what, ones in (("lets in", new), ("no longer lets in", gone)) if ones]
        return steps + ([Step(LET_IN, host, "; ".join(parts), lambda: self.open(entry))] if parts else [])

    def rights(self, there: dict) -> str:
        """What a build user must not have; nothing when all is well."""
        groups = sorted(RIGHTS.intersection(there["groups"]))
        return f"is in the group {groups[0]}, which leads to root" if groups else ""

    def refuse(self) -> None:
        raise Problem("take it out of that group, or name another user with --user")

    def give(self, host: str, text: str) -> None:
        reach(self.way(host), "keep_list", text)

    def root(self, entry: dict) -> None:
        if tool.HOST not in self.keys:
            raise Problem("this computer has no key yet")
        way, script = self.way(entry["host"]), root_script(entry, self.keys[tool.HOST])
        if not reach(way, "may_root"):
            line = f"sudo sh {reach(way, 'keep_script', script)}"
            raise Problem(f"sudo asks for a password there. Run this line once, then the same command again:\n      "
                          + (f"ssh -t {self.logins[entry['host']]} {line}" if way else line))
        why = reach(way, "as_root", script, seconds=120)
        if why:
            raise Problem(why)
        self.enter(entry, into(entry))

    def open(self, entry: dict) -> None:
        """All computers that send stand in authorized_keys, its own too: so each of them can write down who else comes in."""
        there, lines = self.inside.get(entry["name"]), []
        if not there:
            raise Problem("this waits for its root")
        if self.rights(there):
            self.refuse()
        old = {mark_of(line): line for line in there["lets_in"]}
        for host in self.senders:
            line, key = old.get(host, ""), self.keys.get(host)
            if key and key not in line:
                line = f"restrict {key} {KEY}:{host}"
            if line and "from=" not in line:  # of any other computer the first job tells the address
                line = (only_from(there["from"]) if host == tool.HOST else
                        only_from(there["at"], "127.0.0.1", "::1") if host == entry["host"] else "") + line
            lines += [line] if line else []  # one that is away keeps what it has
        self.let_in(entry, lines)

    # --- the ways ---

    def try_ways(self, change: bool) -> bool:
        """A small job from every computer that sends to every other one that takes. Says how each went."""
        takers = [entry for entry in self.entries if "ssh" in entry and entry.get("on", True)]
        with concurrent.futures.ThreadPoolExecutor(16) as pool:  # from each computer one after the other
            tried = pool.map(lambda host: [(host, entry, *self.try_way(host, entry, change)) for entry in takers
                                           if entry["host"] != host], self.senders)
            ways = [way for from_one in tried for way in from_one]
        for host, entry, fine, text in ways:
            print(f"{'✓' if fine else '✗'} {self.called(host)} -> {entry['name']}: {text}")
        if ways:
            print(f"{sum(fine for _, _, fine, _ in ways)} of {len(ways)} ways work.")
        return all(fine for _, _, fine, _ in ways)

    def try_way(self, host: str, entry: dict, change: bool) -> tuple[bool, str]:
        if host not in self.seen:
            return False, f"not tried: {self.unseen[host]}"
        if not self.seen[host]["command"]:
            return False, f"not tried: {NAME}-build-slot is not there. Install the plugin on that computer"
        if host == tool.HOST and entry["name"] in self.closed:  # a job would knock with the same login again
            return False, str(self.closed[entry["name"]])
        try:
            tried = self.small_job(host, entry)
            if change and not tried["works"] and "Permission denied" in tried["why"] and "from=" in self.line(entry, host):
                self.narrow(entry, host, "")  # it may have a new address
                tried = self.small_job(host, entry)
            if change and tried["from"] and self.wide(entry, host):
                self.narrow(entry, host, tried["from"])
                tried = self.small_job(host, entry)
        except Problem as error:
            return False, str(error)
        if not tried["works"] and "places are busy" in tried["why"]:
            return True, "it answers, and all its places are busy: no job was tried"
        text = f"works, {tried['seconds']:.1f} s" if tried["works"] else tried["why"]
        if not change and self.wide(entry, host):
            text += ", and its key counts from any address"
        return tried["works"], text

    def small_job(self, host: str, entry: dict) -> dict:
        return reach(self.way(host), "try_way", entry["name"], re.sub("[*?]", "x", entry["repositories"][0]), seconds=200)

    def line(self, entry: dict, host: str) -> str:
        lines = self.inside.get(entry["name"], {"lets_in": []})["lets_in"]
        return next((line for line in lines if mark_of(line) == host), "")

    def wide(self, entry: dict, host: str) -> bool:
        """No job has told its address yet."""
        line = self.line(entry, host)
        return bool(line) and "from=" not in line

    def narrow(self, entry: dict, host: str, address: str) -> None:
        """The key of a computer counts only from the address that it comes from; with no address from any."""
        with self.writes:
            old = self.line(entry, host)
            new = f"{only_from(address) if address else ''}{old[old.index('restrict '):]}"
            self.let_in(entry, [new if line == old else line for line in self.inside[entry["name"]]["lets_in"]])


# --- the commands --------------------------------------------------------------------------------------

def go_on(yes: bool) -> bool:
    if yes:
        return True
    if sys.stdin.isatty() and sys.stdout.isatty():
        try:
            return input("Do this? Only the owner of these computers says yes [yes/no]: ").strip().lower() == "yes"
        except EOFError:
            return False
    print("Nothing was changed. Show the owner these steps; after a yes, run the same command with --yes.")
    return False


def settle(team: Team, yes: bool) -> int:
    """Shows the steps, does them after a yes, and tries every way."""
    team.look()
    steps, away = team.steps(), team.away()
    for host in team.hosts:
        texts = [step.text for step in steps if step.host == host]
        if texts:
            print(f"{team.called(host)}:", *(f"  - {text}" for text in texts), sep="\n")
    for host, why in away.items():
        print(f"{team.called(host)} did not answer: {why}")
    if not steps:
        print(f"Every computer {'that answers ' if away else ''}is as the list says.")
    elif not go_on(yes):
        return 1
    fine = True
    for step in steps:
        what = f"{team.called(step.host)}: {step.text.splitlines()[0].rstrip(':')}"
        try:
            if step.order == LAST and not fine:
                raise Problem("not yet, so that the same command does the rest")
            step.do()
            print(f"✓ {what}", flush=True)
        except (Problem, OSError, ValueError, KeyError) as error:
            fine = False
            print(f"✗ {what}: {error if isinstance(error, Problem) else repr(error)}", flush=True)
            if step.order == FIRST:  # nothing else would find what the next steps make
                return 1
    if team.leaving:
        farewell(team, away)
    else:
        fine = team.try_ways(change=True) and fine
    for host in away.keys() - {entry["host"] for entry in team.leaving}:
        print(f"When {team.called(host)} answers again, `{NAME}-cli computers apply` does its part.")
    return 0 if fine and not away else 1


def farewell(team: Team, away: dict[str, Away]) -> None:
    """What stays on a computer that was taken out."""
    for entry in team.leaving:
        name, user = entry["name"], user_of(entry) if "host_key" in entry else ""
        if user:
            print(f"On {name} stay the user {user} with its files, the places and the limit. Its root deletes the user with\n"
                  f"      userdel --remove {user}")
        elif "ssh" in entry:
            print(f"The login of {name} was made by hand, and stays.")
        if user and name in team.closed and not team.closed[name].refused:
            print(f"{user} there still lets the others in, since it was not reached: by the lines in its "
                  f"~/.ssh/authorized_keys that end in {KEY}:<computer>.")
        if entry.get("sends"):
            print(f"{name} keeps its key{' and its list, since it was not reached' if entry['host'] in away else ''}. "
                  "No computer that answered lets it in any more.")


def this_computer(entries: list[dict]) -> list[dict]:
    """The entries, with the computer you are on among those that send."""
    mine = [entry for entry in entries if entry["host"] == tool.HOST]
    if not mine:
        return [{"name": plain(tool.HOST), "host": tool.HOST, "sends": True}, *entries]
    if not any(entry.get("sends") for entry in mine):
        name = mine[0]["name"]
        raise Problem(f"{name} is this computer, and it sends no builds, so it has no way to the others. Run this on one "
                      f"that sends, or first: {NAME}-cli computers add {shlex.quote(name)} --here --sends")
    return entries


def plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def registered(args: argparse.Namespace, entries: list[dict]) -> dict:
    """The entry of a computer: what the options say, what the list says already, and else what the computer says itself."""
    seen = reach(over(args.ssh) if args.ssh else None, "look", True)
    old = next((entry for entry in entries if entry["name"] == args.name), {})
    takes, sends, host = args.takes or old.get("repositories"), args.sends or old.get("sends", False), seen["host"]
    if args.ssh and host == tool.HOST:
        raise Problem(f"{args.ssh} is the computer you are on, or has the same name, {host}: use --here, or rename one")
    if old and old["host"] != host:
        raise Problem(f"{args.name} is the computer {old['host']} in the list, and this one is {host}: take another name")
    if not takes and not sends:
        raise Problem("say what it does: --takes OWNER/NAME, --sends, or both")
    if sends and seen["user"] == "root":
        raise Problem("a user starts the builds, not root: use the login of that user")
    missing = [name for name in seen["missing"] if sends or name == "rsync"]
    if missing:
        raise Problem(f"it has no {' and no '.join(missing)}: install that there first")
    entry = {"name": args.name, "host": host, **old}
    if args.ssh:
        entry["admin"] = args.ssh
    if sends:
        entry["sends"] = True
    return {**entry, **taking(args, entries, old, seen, takes)} if takes else entry


def taking(args: argparse.Namespace, entries: list[dict], old: dict, seen: dict, takes: list[str]) -> dict:
    """The part of an entry that a computer needs to take builds."""
    if seen["system"] != "linux":
        raise Problem("only a Linux computer takes builds")
    if not seen["host_key"]:
        raise Problem("its host keys cannot be read in /etc/ssh")
    now, first = meant(old["ssh"]) if "ssh" in old else {}, meant(args.ssh) if args.ssh else {}
    address = args.address or now.get("hostname") or first.get("hostname")
    if not address:
        raise Problem("--address HOST: how do the others reach this computer?")
    user = args.user or now.get("user") or f"build-{plain(args.name)}"[:32]
    if not re.fullmatch(r"[a-z_][a-z0-9_.-]{0,31}", user) or user == seen["user"]:
        raise Problem(f"builds need a user of their own, and that cannot be {user}")
    found = {"ssh": f"{user}@{address}", "host_key": seen["host_key"], "repositories": takes}
    port = int(first.get("port") or old.get("port") or now.get("port") or 22)
    if port != 22:
        found["port"] = port
    if "ssh" in old:
        return found
    memory = max(2, int(seen["memory"] * 0.3))
    if seen["scope"]:
        found["limit"] = ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--property=MemoryMax={memory}G",
                          "--property=MemorySwapMax=0", "--"]
    else:
        print(f"{args.name}: `systemd-run --user` does not work in that login, so a job gets no limit of its own, only the one "
              "for all jobs of the build user.")
    on_it = [entry for entry in entries if entry["host"] == seen["host"] and "ssh" in entry]  # they share the places
    same = on_it[0] if on_it else {"locks": LOCKS, "places": 2}
    return {**found, **{name: same[name] for name in ("locks", "places") if name in same}, "folder": "builds",
            "jobs": max(1, seen["cpus"] // 2), "memory_gb": memory, "disk_gb": 30, "path": ["~/.cargo/bin", "~/.local/bin"]}


def the_list() -> tuple[Path, list[dict], dict]:
    """The file, its computers, and what else stands in it."""
    _, values, path = settings()
    if not values.get("computers") or not path.exists():
        return path, [], {}
    whole = json.loads(path.read_text(encoding="utf-8"))
    entries = whole.pop("computers")
    good = []
    for entry in entries:
        wrong = tool.fault(entry, good)
        if wrong:
            raise Problem(f"{entry.get('name', entry) if isinstance(entry, dict) else entry} in {path}: {wrong}")
        good.append(entry)
    return path, good, whole


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog=f"{NAME}-cli computers", usage=f"see `{NAME}-cli computers --help`", add_help=False)
    parser.add_argument("what", nargs="?", default="show", choices=("show", "add", "check", "apply", "remove"))
    parser.add_argument("name", nargs="?", default="")
    parser.add_argument("--ssh", default="")
    parser.add_argument("--here", action="store_true")
    parser.add_argument("--takes", action="append", default=[])
    parser.add_argument("--sends", action="store_true")
    parser.add_argument("--user", default="")
    parser.add_argument("--address", default="")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("-h", "--help", action="store_true")
    args = parser.parse_args(argv)
    if args.help:
        print(__doc__.strip().replace("@" + "PLUGIN@", NAME))
        return 0
    if bool(args.name) != (args.what in ("add", "remove")):
        parser.error(f"{args.what} {'needs the name of a computer' if not args.name else 'takes no name'}")
    if args.what == "add" and bool(args.ssh) == args.here:
        parser.error("add needs either --ssh LOGIN or --here")
    if args.ssh and not re.fullmatch(tool.SHAPES["admin"][0], args.ssh):  # never an option for ssh
        parser.error(f"--ssh is {tool.SHAPES['admin'][1]}")
    if tool.WINDOWS:
        parser.error("a computer with Windows cannot send builds yet")
    tool.LINES = Path(tempfile.mkdtemp(prefix="there-", dir="/tmp"))  # not in TMPDIR: the path of a socket has to be short
    try:
        return run(args)
    except (Problem, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"{NAME}-cli computers: {error if isinstance(error, Problem) else repr(error)}", file=sys.stderr)
        return getattr(error, "code", 1)
    except KeyboardInterrupt:
        print("\nStopped. The same command does the rest.", file=sys.stderr)
        return 130
    finally:
        tool.hang_up()


def run(args: argparse.Namespace) -> int:
    path, entries, more = the_list()
    if args.what == "show":
        return show(path, entries)
    leaving = [entry for entry in entries if entry["name"] == args.name] if args.what == "remove" else []
    by_hand = {entry["name"]: entry["ssh"] for entry in entries if "ssh" in entry and "host_key" not in entry}
    if args.what == "remove":
        if not leaving:
            names = ", ".join(entry["name"] for entry in entries)
            raise Problem(f"{args.name} is not in the list. In it: {names or 'no computer'}", 2)
        if leaving[0]["host"] == tool.HOST:
            raise Problem(f"{args.name} is the computer you are on: run this on another one. If it shall only take no builds "
                          f'for a while: `"on": false` in {path}, and then `{NAME}-cli computers apply`')
        entries = [entry for entry in entries if entry["name"] != args.name]
    elif args.what == "add":
        entry = registered(args, entries)
        wrong = tool.fault(entry, [other for other in entries if other["name"] != args.name])
        if wrong:
            raise Problem(f"{args.name}: {wrong}")
        entries = [entry if other["name"] == args.name else other for other in entries]
        entries += [] if entry in entries else [entry]
        print(f"{args.name} in the list:")
        for field, value in entry.items():
            keys = f"{len(value)}, read {'over that login' if args.ssh else 'here'}" if field == "host_key" else ""
            print(f"    {field}: {keys or json.dumps(value, ensure_ascii=False)}")
    if not entries and not leaving:
        print(f"No computer is registered. `{NAME}-cli computers --help` says how to add one.")
        return 0
    team = Team(this_computer(entries), leaving, by_hand, more)
    if args.what != "check":
        return settle(team, args.yes)
    team.look()
    steps, away = team.steps(), team.away()
    for step in steps:
        print(f"✗ {team.called(step.host)}, missing: {step.text.splitlines()[0].rstrip(':')}")
    for host, why in away.items():
        print(f"✗ {team.called(host)} did not answer: {why}")
    fine = team.try_ways(change=False)
    rest = steps or [host for entry in team.takers for host in team.senders if team.wide(entry, host)]
    if rest:
        print(f"`{NAME}-cli computers apply` shows what it will do, and does it after a yes.")
    return 0 if fine and not rest and not away else 1


def show(path: Path, entries: list[dict]) -> int:
    if not entries:
        print(f"No computer is registered ({path}): every build runs where it was started.")
        return 0
    print(path)
    for entry in entries:
        does = ["sends"] if entry.get("sends") else []
        if "ssh" in entry:
            off = "" if entry.get("on", True) else ", off now"
            does.append(f"takes {', '.join(entry['repositories'])} as {entry['ssh']}{off}")
        print(f"{entry['name']} ({entry['host']}): {'; '.join(does)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
