#!/usr/bin/env python3
"""@PLUGIN@-build-slot: run a heavy build command of any language in one of a few shared build slots.

    @PLUGIN@-build-slot <command> [args...]              run the command (as given, no shell) when a slot is free
    @PLUGIN@-build-slot --no-slot <command> [args...]    run it now, without a slot, under the memory limit below: tests
    @PLUGIN@-build-slot --there [options] <command>      run it on another computer of the team that has a place, else here
    @PLUGIN@-build-slot --memory 3G ...                  with each of these: this one run gets no more than that
    @PLUGIN@-build-slot --status                         print the slots, who waits, and the memory limit and its use
    @PLUGIN@-build-slot --help                           print this help

Callers wait in arrival order (FIFO). Every copy on a machine shares one queue per user, with two slots. When both are busy,
the first in the queue that may takes one more after 10 seconds if this computer has room (Linux), up to two more: in the last
minute all its work waited less than 25% of the time for a processor, and the jobs less than 40% for the disk, 6 GB of memory are
available, a third of the memory limit below is free, and the last such start is 30 seconds ago. Without the slice below, all work
counts for the disk, too. --status says whether there is room, why not, and who waited how long. Where
the team's list of computers (--there, below) names a folder with the places of this one, these places are the slots, and there
is never one more: for all its users, and for the builds that other computers send. Who has waited for 10 seconds is told once
when a computer of that list has a free place.

The logic gate (`@PLUGIN@-logic-gate`, also behind `timeout`) holds no slot: it takes one for each of its builds by
itself. It runs as with --no-slot, and one line says so. Behind --there its `run` is refused: it goes there with a --there of
its own.

Environment (exported by the caller):
    SWE_BUILD_SLOT_MAX      builds that run at once: exactly so many (default: 2, and up to 2 more while there is room);
                            every caller of one queue should use the same value: the oldest waiter takes the next slot
                            within its own MAX, so mixed values run up to the largest MAX at once and a waiter with a
                            smaller one holds back those behind it. Not from the slots there are while there is room:
                            who sets this gets none of them, and they go to the oldest waiter that does not.
                            Of the places in the team's list it can only leave some out (default: all)
    SWE_BUILD_SLOT_JOBS     job count given to the build tools below (default 6)
    SWE_BUILD_SLOT_TIMEOUT  seconds to wait for a slot, then exit 75 without running (default: no limit)
    SWE_BUILD_SLOT_DIR      the queue directory (default ~/.cache/build-slot)
    SWE_BUILD_SLOT_GRACE    seconds a cancelled build gets after SIGTERM before SIGKILL (default 10)
    SWE_JOBS_SLICE          the systemd slice that limits the memory of all jobs (default jobs.slice; empty: none)

Memory (Linux): when the user's systemd knows that slice and it has a MemoryMax, the command runs in it, in a scope of
its own; its pid, signals, exit code, working directory, environment and slot stay as they are. All jobs in the slice
share the limit. When it is reached the kernel ends the largest process there and the rest of its job (exit code 137,
and one line that says so), never what started it. Without the slice the command runs as it is.
When the computer itself has no memory left, the program that fills it ends first, and a job before the small programs of a
session: its oom_score_adj is 100 more than that of what started it, and at least 300. A call inside a job adds nothing. Without
the slice a job may fill the computer itself, with many processes of which none is large. So there it has 1000, and ends first.
With --memory <size> (500M, 3G) this run has a limit of its own in that slice, without swap: when it reaches it, all of it is
ended, with exit code 137 and one line that says which limit it was. So has each such call that a script inside a job makes.
Where nothing can limit it, one line says so and the command runs. With --there the limit of that computer for a job counts,
and one whose memory_gb is less than <size> does not get it. Use no systemd-run instead: it takes the command out of the
slice. In front of the command, as `systemd-run --user --scope` without a slice, it is given this one; --there refuses it.
Files in memory count, too, and stay when their job has ended (--status says how much they are). Those of pytest go by
themselves. When the temporary folder ($TMPDIR, else /tmp) lies in memory, a command in the slice has
`-o tmp_path_retention_policy=failed` in front of what is in PYTEST_ADDOPTS: pytest 7.3 and later then deletes the folder of
each test that passed, also in a --basetemp. So it does over there (--there), where the computer has a limit for a job. Your own
option wins, a setting in a file of the project does not: PYTEST_ADDOPTS='-o tmp_path_retention_policy=all' keeps all files
(with --there also -e PYTEST_ADDOPTS).
What tests that failed or were ended leave stays until three later runs have left something, too. Before that pytest wants the
.lock gone that an ended run leaves. So before a command starts in the slice this removes it, when the temporary folder lies in
memory, the process of the run is gone, and nothing changed in its folder for an hour.
A daemon that the command leaves behind stays in that scope: it is not ended with the command, and its memory counts
until it exits (--status names it). The server of sccache, when Cargo is set to use it, gets a scope of its own before
the command starts, so it holds no slot and does not end with a job. All builds share the one on sccache's own port, so it
keeps the store of the user, whatever HOME, XDG_CACHE_HOME or SCCACHE_DIR a job has: ~/.cache/sccache, or the dir that
[cache.disk] in ~/.config/sccache/config names. It never ends by itself: stop it once after a change of that file or an
update of sccache. One that already takes connections there is used as it is, also when a service of yours runs it. A job
that sets SCCACHE_SERVER_PORT or SCCACHE_SERVER_UDS gets a server of its own, with the job's environment.

Cancel (Linux, macOS): SIGTERM or SIGHUP to this command while it waits leaves the queue; while it builds, the
signal goes to the build and the processes below it (nothing else), SIGKILL follows after the grace period, and the
slot is freed once they are gone. A stop of the whole process group reaches the build directly. SIGKILL of this
command alone leaves the build running with its slot: --status then shows "wrapper gone" and the build's pid to stop.
Windows: ending this command (Stop-Process, taskkill) ends the build through a Job Object and frees the slot.

Another computer (--there; Linux, macOS): copies this worktree, as its files are now, to a computer of the team's list and
runs the command in the same folder there, with that computer's places, memory limit and job count. The output comes back
as it is written, then the exit code. A command that runs on no other computer runs here, and one line says why. So does one
that would get a slot here at once while work over there waited for a processor half of the last minute or more, but not with --on.
The builds there count for that, by the cgroup of the last one, and not what else runs there, unless that goes before them: then,
or when nothing says so yet, the whole computer counts.
    --on NAME            only this computer               --wait SECONDS   wait that long for a place there (default 0)
    -o PATH              bring this result back; again for another one      --only-there     never run it here: exit 75
    -e NAME              pass this variable; no other one is passed         --big            allow more than 200 MB to send
    --with PATH          a worktree that it reads and no manifest names                       and 100 MB of results
    --there --status     ask the computers what is free
Sent is what git does not ignore, never .git and never a file whose name says that it holds a secret; later only what differs.
Other worktrees that a manifest names by path go along, and those that they name (Cargo.toml, tool.uv.sources in pyproject.toml,
file: and link: in package.json, go.mod, go.work). When one of them cannot go, the command runs here.
The copy there belongs to the repository: a worktree finds in it what it built the last time, unless another one had it since.
Of what that one left only the crates stay that cargo had loaded. A week after it was made the copy goes, and earlier when the
disk there gets full: first the one that nobody used for the longest time. Nobody has a login there, so cargo gets the
revisions that a Cargo.lock names from the cargo cache here, of the repositories that the computer takes. A cancelled command
ends there too, as one does whose caller is gone or silent for three minutes. A command that was sent goes no further: a call of
this inside it runs right there, in the place that it has.
"computers" in config.json ($SWE_CONFIG, else ~/.config/@PLUGIN@/config.json) names the list, a JSON file outside every
repository: references/another-computer.md of this skill describes it.

Job limits set for the command, each only when you have not set it yourself:
    CARGO_BUILD_JOBS            Cargo (build.jobs)
    CMAKE_BUILD_PARALLEL_LEVEL  cmake --build
    GOFLAGS -p=<jobs>           Go, appended only when GOFLAGS (or `go env -w GOFLAGS`) has no -p, other flags
                                kept; -p also limits how many test binaries `go test` runs at once
Not set: GOMAXPROCS (it changes the program and tests that run) and MAKEFLAGS -j (not every Makefile is
parallel-safe). Pass those, or another tool's own limit, yourself: make -j6, ninja -j6, gradle
--max-workers=6, mvn -T 6, bazel build --jobs=6, dotnet build -maxcpucount:6.

Exit codes: the command's own; 75 the wait timed out (the command did not run); 128 + the signal when
cancelled (129 SIGHUP, 143 SIGTERM, 130 SIGINT while waiting); 127 command not found; 126 command not
executable; 2 usage error. With --there also: 75 no other computer ran it (--only-there); 69 the computer was lost while it
ran; 66 a result did not come back; 64 wrong use, or too much to send; 137 ended for memory over there, or killed.

Layout of the queue directory (stable; other copies of this script rely on it):
    queue.lock         locked briefly while joining, checking or leaving the queue
    counter            the last ticket number given out
    tickets/<12-digit number>-<pid>.ticket
                       one per waiter, locked by it for as long as it waits; an unlocked ticket is dead. Something is
                       in it when its waiter may take a slot that there is while there is room; an older copy leaves it empty
    slot-<n>.lock      one per slot (n from 0; without SWE_BUILD_SLOT_MAX 2 and 3 are those while there is room,
                       and the time of the file is the last such start), locked while a build holds the slot; with the places of the team's list the files place-<n>.lock in their folder instead
    slot-<n>.owner     token, wrapper pid and program name (never the arguments) of the holder, then the build's
                       pid once it starts; a nested call checks its token. Only builds of this user here have one
On Linux and macOS the directory and its files are readable by the user only (0700 and 0600).

Liveness uses OS file locks (fcntl.flock on Linux and macOS, msvcrt.locking on Windows), never PIDs,
so a reused PID cannot keep a dead ticket or slot alive. Only the oldest live waiter may take a free
slot, and one more only the oldest live waiter whose ticket is not empty. On Linux and macOS the command inherits the slot's lock, so a wrapper killed by SIGKILL leaves
the slot held until the build ends. On Windows the wrapper and the build run in a Job Object that is killed
when the wrapper's handle closes, so the build cannot outlive its slot. Standard library only.
"""

from __future__ import annotations

import base64
import fnmatch
import functools
import getopt
import hashlib
import itertools
import json
import os
import queue
import re
import secrets
import select
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

WINDOWS = os.name == "nt"
if WINDOWS:
    import msvcrt
else:
    import fcntl
    import pwd

HOST = "" if WINDOWS else os.uname().nodename  # by this name a computer knows its own entries in the team's list
EXIT_TIMEOUT = 75
EXIT_USAGE = 2
EXIT_WRONG, EXIT_NO_RESULT, EXIT_LOST = 64, 66, 69  # of --there
HOLDER_ENV = "BUILD_SLOT_HOLDER"  # shared with older copies, so a nested call of either reuses the slot
SENT_ENV = "SWE_BUILD_SLOT_SENT"  # set for a job that another computer sent: it has its place, and goes no further
QUEUE = ".cache/build-slot"  # below the home folder
PROG = "@PLUGIN@-build-slot"
GATE = "@PLUGIN@-logic-gate"  # the command of the logic-proof skill
SLICE_ENV = "SWE_JOBS_SLICE"
MAX_ENV, JOBS_ENV, TIMEOUT_ENV, DIR_ENV, GRACE_ENV = (
    f"SWE_BUILD_SLOT_{k}" for k in ("MAX", "JOBS", "TIMEOUT", "DIR", "GRACE"))
RENAMED = {"BUILD_SLOT_SLOTS": MAX_ENV, "BUILD_SLOT_JOBS": JOBS_ENV, "BUILD_SLOT_TIMEOUT": TIMEOUT_ENV,
           "BUILD_SLOT_DIR": DIR_ENV}
# Variables that get the job count, each only when the caller has not set it: Cargo's build.jobs and cmake --build.
JOB_LIMITS = ("CARGO_BUILD_JOBS", "CMAKE_BUILD_PARALLEL_LEVEL")
POLL = 0.2
REPORT_MIN = 5.0
REPORT_EVERY = 60.0
# Seconds that a call waits here before it asks whether another computer has a place; the second when --there has just asked.
ELSEWHERE, ASKED = 10.0, 300.0
# When both slots are busy the first in the queue may take one more, up to so many: after so many seconds, so many after the last
# such start, which the shares below have to show first, and while all work waited for a processor and the jobs for the disk less
# than these shares of the last minute (in percent) and so many bytes of memory are available.
MORE, MORE_APART = 2, 30.0
MORE_AFTER, ROOM_CPU, ROOM_DISK, ROOM_MEMORY = 10.0, 25.0, 40.0, 6 * 2**30
FULL = 50.0  # from this share on, for a processor, --there leaves another computer alone while a build can run here
ROOM_AGAIN = 2.0  # seconds between two looks for it: the kernel counts these shares anew as often
TESTS_QUIET = 3600.0  # seconds without a change before the folder of a test run may be one that nobody needs


class Interrupted(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def say(message: str) -> None:
    print(f"{PROG}: {message}", file=sys.stderr, flush=True)


def env_int(name: str, default: int, minimum: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        say(f"{name}={raw!r} is not a whole number")
        sys.exit(EXIT_USAGE)
    if value < minimum:
        say(f"{name}={value} must be at least {minimum}")
        sys.exit(EXIT_USAGE)
    return value


def queue_dir() -> Path:
    raw = os.environ.get(DIR_ENV, "").strip()
    path = Path(raw).expanduser() if raw else Path.home() / QUEUE
    try:
        new = not path.exists()
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not WINDOWS and (new or (path / "queue.lock").exists()):  # never chmod a directory that is not a queue
            os.chmod(path, 0o700)
        (path / "tickets").mkdir(mode=0o700, exist_ok=True)
        if not WINDOWS:
            os.chmod(path / "tickets", 0o700)
    except OSError as exc:
        say(f"cannot use the queue directory {path} ({DIR_ENV}): {exc}")
        sys.exit(EXIT_USAGE)
    return path.resolve()


def write_private(path: Path, text: str) -> None:
    """Writes path readable by the user only, also when an older copy created it with the default umask."""
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        if not WINDOWS:
            os.fchmod(fd, 0o600)
        os.write(fd, text.encode("utf-8"))
    finally:
        os.close(fd)


def shown(line: str) -> str:
    """The program name from an owner file; an older copy wrote the whole command line there."""
    return os.path.basename(line.split(" ", 1)[0]) if line else ""


# --- OS locks ---------------------------------------------------------------------------------------

def open_lock(path: Path) -> int:
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
    if not WINDOWS:
        try:
            os.fchmod(fd, 0o600)  # also a lock file made with a wider mode
        except OSError:
            pass
    return fd


def try_lock(fd: int) -> bool:
    try:
        if WINDOWS:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def lock(fd: int) -> None:
    if not WINDOWS:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return
    while not try_lock(fd):
        time.sleep(0.02)


def unlock(fd: int) -> None:
    try:
        if WINDOWS:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass


def is_locked(path: Path) -> bool:
    """True when another open file holds the lock on path."""
    try:
        fd = os.open(str(path), os.O_RDWR if os.access(path, os.W_OK) else os.O_RDONLY)
    except OSError:
        return False
    try:
        if try_lock(fd):
            unlock(fd)
            return False
        return True
    finally:
        os.close(fd)


class QueueLock:
    def __init__(self, base: Path) -> None:
        self.fd = open_lock(base / "queue.lock")

    def __enter__(self) -> "QueueLock":
        lock(self.fd)
        return self

    def __exit__(self, *exc: object) -> None:
        unlock(self.fd)

    def close(self) -> None:
        os.close(self.fd)


# --- the queue --------------------------------------------------------------------------------------

def ticket_number(path: Path) -> int:
    try:
        return int(path.name.split("-", 1)[0])
    except ValueError:
        return -1


def tickets(base: Path) -> list[Path]:
    found = [p for p in (base / "tickets").glob("*.ticket") if ticket_number(p) >= 0]
    return sorted(found, key=ticket_number)


def next_number(base: Path) -> int:
    counter = base / "counter"
    try:
        last = int(counter.read_text(encoding="ascii").strip() or "0")
    except (OSError, ValueError):
        last = 0
    last = max([last] + [ticket_number(p) for p in tickets(base)]) + 1
    tmp = base / f"counter.{os.getpid()}.tmp"
    write_private(tmp, f"{last}\n")
    os.replace(tmp, counter)
    return last


def drop_if_dead(path: Path) -> bool:
    """Called under the queue lock: removes a ticket nobody holds. True when it was dead."""
    try:
        fd = os.open(str(path), os.O_RDWR)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    try:
        if not try_lock(fd):
            return False
        unlock(fd)
    finally:
        os.close(fd)
    try:
        path.unlink()
    except OSError:
        pass
    return True


def may_take_more(ticket: Path) -> bool:
    """By its size: on Windows nobody else can read a locked file."""
    try:
        return ticket.stat().st_size > 0
    except OSError:  # it has just left
        return False


class Ticket:
    def __init__(self, base: Path, queue: QueueLock, more: bool) -> None:
        self.base = base
        self.queue = queue
        with queue:
            self.number = next_number(base)
            self.path = base / "tickets" / f"{self.number:012d}-{os.getpid()}.ticket"
            self.fd = open_lock(self.path)
            lock(self.fd)
            if more:
                os.write(self.fd, b"more\n")

    def ahead(self) -> tuple[int, int]:
        """Called under the queue lock: live waiters before this one, and how many of them may take one more slot; dead tickets
        are removed."""
        count = rivals = 0
        for path in tickets(self.base):
            if ticket_number(path) >= self.number:
                break
            if not drop_if_dead(path):
                count += 1
                rivals += may_take_more(path)
        return count, rivals

    def leave(self) -> None:
        if self.fd < 0:
            return
        unlock(self.fd)
        os.close(self.fd)
        self.fd = -1
        try:
            self.path.unlink()
        except OSError:
            pass


def slot_files(base: Path) -> list[Path]:
    """The lock file of each slot. When the team's list names a folder with the places of this computer, these are the slots:
    so its own builds count together with those of its other users and those that others send."""
    folder = own_places()
    if folder:
        try:
            files = place_files(folder)
            for file in files:
                os.close(os.open(file, os.O_RDONLY))
            return files[:env_int(MAX_ENV, len(files), 1)]
        except OSError as error:
            say(f"{error.filename}: {error.strerror}; so this build does not count with the others on this computer")
    return [base / f"slot-{index}.lock" for index in range(env_int(MAX_ENV, 2, 1))]


def more_slots(base: Path, files: list[Path]) -> list[Path]:
    """The lock files of the slots that there are only while this computer has room. The places of a computer are shared with
    others, and who sets the number of builds gets that number: then there are none."""
    if files[0].parent != base or os.environ.get(MAX_ENV, "").strip():
        return []
    return [base / f"slot-{len(files) + index}.lock" for index in range(MORE)]


def shares(jobs: Slice | None) -> list[tuple[str, str, float | None, float]]:
    """Who waited for what, which share of the last minute, and from which share on there is no room. For the disk these are the
    jobs, where a slice knows them apart: one search through all files makes the share of the whole computer large, while the
    disk answers the builds as fast as ever."""
    here, own = "work on this computer", pressure("io", jobs.folder) if jobs else None
    disk = (here, pressure("io")) if own is None else (f"the jobs in {jobs.name}", own)
    return [(here, "a processor", pressure("cpu"), ROOM_CPU), (disk[0], "the disk", disk[1], ROOM_DISK)]


def no_room(more: list[Path]) -> str:
    """Why this computer has no room for one more build now; nothing when it has."""
    started = time.time() - max((file.stat().st_mtime for file in more if file.exists()), default=0)
    if 0 <= started < MORE_APART:  # below 0 somebody has set the clock back
        return f"one more started {started:.0f} s ago, and {MORE_APART:.0f} s lie between two such starts"
    jobs = find_slice()
    for whose, what, waited, most in shares(jobs):
        if waited is None:
            return "this system does not say how long its work waits"
        if waited >= most:
            return f"{whose} waited for {what} {waited:.0f}% of the last minute, and less than {most:.0f}% is room"
    available = number(Path("/proc/meminfo"), "MemAvailable:") * 1024
    if available < ROOM_MEMORY:
        return f"{size(available)} of memory available, {size(ROOM_MEMORY)} needed"
    left = max(0, jobs.limit - in_use(jobs.folder)) if jobs else 0
    if jobs and left < jobs.limit // 3:
        return f"{size(left)} left in {jobs.name}, a third of its {size(jobs.limit)} needed"
    return ""


def free_here() -> str:
    """What a new call would find here now; nothing when it had to wait for another one."""
    base = queue_dir()
    files = slot_files(base)
    waiting = list(filter(is_locked, tickets(base)))
    if not all(map(is_locked, files)):
        return "" if waiting else "a slot is free here"
    more = more_slots(base, files)
    return "there is room for one more build here" if not any(map(may_take_more, waiting)) \
        and not all(map(is_locked, more)) and not no_room(more) else ""


def place_files(folder: str) -> list[Path]:
    """The places that all users of a computer share: a file for each. They are made once, and nothing here makes one."""
    found = [Path(folder) / name for name in sorted(os.listdir(folder)) if re.fullmatch(r"place-\d+\.lock", name)]
    if not found:
        raise FileNotFoundError(0, "no file place-<number>.lock is in it", folder)
    return found


def take_free_slot(base: Path, files: list[Path]) -> tuple[int, int] | None:
    for index, file in enumerate(files):
        try:
            fd = open_lock(file) if file.parent == base else os.open(file, os.O_RDONLY)
        except OSError:
            if file.parent == base:
                raise
            continue  # this place of the computer was taken away meanwhile
        if try_lock(fd):
            return index, fd
        os.close(fd)
    return None


def wait_for_slot(base: Path, files: list[Path], timeout: int, memory: int | None, patience: float) -> tuple[int, int]:
    queue = QueueLock(base)
    more = more_slots(base, files)
    ticket = Ticket(base, queue, bool(more))
    started = time.monotonic()
    reported_at = 0.0
    reported = None
    asks = 0
    rivals, looked = None, 0.0
    try:
        while True:
            room = False  # looked for without the lock of the queue, since systemd may take its time to answer
            now = time.monotonic()
            if rivals == 0 and now - started >= MORE_AFTER and now - looked >= ROOM_AGAIN and not all(map(is_locked, more)):
                room, looked = not no_room(more), now
            with queue:
                ahead, rivals = ticket.ahead()
                taken = take_free_slot(base, files) if ahead == 0 else None
                if not taken and room and rivals == 0 and (extra := take_free_slot(base, more)):
                    os.utime(more[extra[0]])  # the next one sees when this one started
                    taken = len(files) + extra[0], extra[1]
                if taken:
                    ticket.leave()
            if taken:
                waited = time.monotonic() - started
                if reported is not None:
                    say(f"got slot {taken[0]} after {waited:.0f}s"
                        + (": one more, since this computer has room" if taken[0] >= len(files) else ""))
                return taken
            now = time.monotonic()
            if timeout and now - started >= timeout:
                say(f"no slot after {timeout}s ({TIMEOUT_ENV}); the command did not run")
                raise Interrupted(EXIT_TIMEOUT)
            position = ahead + 1
            if reported is None or (position != reported and now - reported_at >= REPORT_MIN) \
                    or now - reported_at >= REPORT_EVERY:
                there_are = [*files, *filter(is_locked, more)]
                busy = sum(map(is_locked, there_are))
                say(f"waiting for a build slot: position {position} in the queue, {busy} of {len(there_are)} "
                    f"slots busy, {now - started:.0f}s so far ({files[0].parent})")
                reported, reported_at = position, now
            if not asks and now - started >= patience and hasattr(os, "fork"):
                asks = look_elsewhere(ticket.path, memory)
            time.sleep(POLL)
    finally:
        if asks:
            os.kill(asks, signal.SIGTERM)  # it may have ended: nobody else gets its number before this process looks after it
            os.waitpid(asks, os.WNOHANG)
        ticket.leave()
        queue.close()


# --- nested calls -----------------------------------------------------------------------------------

def in_slot(base: Path, files: list[Path]) -> bool:
    """An outer build-slot already holds a slot for this process tree."""
    raw = os.environ.get(HOLDER_ENV, "")
    index, _, token = raw.partition(":")
    if not index.isdigit() or not token:
        return False
    file = files[int(index)] if int(index) < len(files) else base / f"slot-{index}.lock"  # one while there was room, or a larger MAX outside
    try:
        owner = (base / f"slot-{index}.owner").read_text(encoding="utf-8").split("\n", 1)[0]
    except OSError:
        return False
    return owner == token and is_locked(file)


# --- Windows Job Object -----------------------------------------------------------------------------

def windows_job() -> object | None:
    """Puts this process (and so every process it starts) in a job killed when this process ends."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Io(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in ("ReadOperationCount", "WriteOperationCount",
                    "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel32.SetInformationJobObject.restype = wintypes.BOOL
    kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = Extended()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        return None
    if not kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess()):
        return None
    return job


# --- the memory limit of all jobs: a systemd slice (Linux) --------------------------------------------

CGROUPS = Path("/sys/fs/cgroup")
# Runs in the new scope, as the pid that the command gets. systemd-run changes the two variables; Python ignores the two
# signals; the pipe tells the wrapper which cgroup this is and why the command could not start, and closes when it did.
JOIN = """
import json, os, signal, sys
pipe, argv = int(sys.argv[1]), sys.argv[3:]
for name, value in json.loads(sys.argv[2]).items():
    os.environ.pop(name, None)
    if value is not None:
        os.environ[name] = value
os.set_inheritable(pipe, False)
with open("/proc/self/cgroup") as file:
    os.write(pipe, next((x[3:] for x in file if x.startswith("0::")), "\\n").encode())
signal.signal(signal.SIGPIPE, signal.SIG_DFL)
signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
try:
    os.execvp(argv[0], argv)
except OSError as error:
    os.write(pipe, str(error.errno).encode())
"""


class Slice(NamedTuple):
    name: str
    limit: int
    swap: int | None  # None: no limit of its own
    folder: Path  # its cgroup; not there before its first job

    def says(self) -> str:
        return f"the jobs in {self.name} share {size(self.limit)}" + (f" and {size(self.swap)} of swap" if self.swap else "")


def memory_size(text: str) -> int:
    """The bytes of 3G or 500M, as systemd reads them."""
    found = re.fullmatch(r"(\d+(?:\.\d+)?)([KMGT]?)(?:i?B)?", text, re.I)
    count = int(float(found[1]) * 1024 ** " KMGT".index(found[2].upper() or " ")) if found else 0
    if count < 16 << 20:  # as `--memory 3`, with which nothing would start
        raise ValueError(f"--memory needs a size such as 3G or 500M, and not {text!r}")
    return count


def size(count: int) -> str:
    return f"{count / 2**30:.1f}".removesuffix(".0") + " GB" if count >= 2**30 else f"{count / 2**20:.0f} MB"


def number(path: Path, key: str = "") -> int:
    """The number in a cgroup file, or the one behind `key`; 0 when it cannot be read."""
    try:
        words = path.read_text(encoding="ascii").split()
        return int(words[words.index(key) + 1] if key else words[0])
    except (OSError, ValueError, IndexError):
        return 0


def in_use(group: Path) -> int:
    """The memory that the processes of a cgroup need themselves. The kernel also counts the files that it keeps in memory for
    them as long as there is room, so after a long build memory.current and memory.peak only show the limit."""
    return number(group / "memory.stat", "anon") + number(group / "memory.stat", "shmem")


def slice_name() -> str:
    name = os.environ.get(SLICE_ENV, "jobs.slice").strip()
    return name + ".slice" if name and not name.endswith(".slice") else name


def bus_env(env: dict[str, str]) -> dict[str, str]:
    """env with the way to the user's systemd, which a service or a login without a session does not have."""
    folder = f"/run/user/{os.getuid()}"
    return env if env.get("XDG_RUNTIME_DIR") or not os.path.isdir(folder) else {**env, "XDG_RUNTIME_DIR": folder}


def no_slice() -> str:
    """Why nothing limits the memory, when find_slice() finds none."""
    name = slice_name()
    return f"{SLICE_ENV} is empty" if not name else "only Linux with systemd has one" if sys.platform != "linux" \
        else f"this user's systemd has no slice {name} with a MemoryMax"


def find_slice() -> Slice | None:
    """The slice, when this user's systemd knows it and it has a memory limit."""
    name = slice_name()
    if not name or sys.platform != "linux" or not shutil.which("systemd-run"):
        return None
    asked = [f"--property={x}" for x in ("LoadState", "MemoryMax", "MemorySwapMax", "ControlGroup")]
    try:
        out = subprocess.run(["systemctl", "--user", "show", *asked, "--", name], env=bus_env(dict(os.environ)),
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30).stdout
    except subprocess.TimeoutExpired:
        say(f"systemd does not answer: no memory limit from {name}")
        return None
    except OSError:
        return None
    has = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    if has.get("LoadState") != "loaded" or not has.get("MemoryMax", "").isdigit():
        return None
    swap = has.get("MemorySwapMax", "")
    return Slice(name, int(has["MemoryMax"]), int(swap) if swap.isdigit() else None,
                 CGROUPS / (has.get("ControlGroup", "").lstrip("/") or "no-job-yet"))  # else the folder of the whole computer


def cgroup(pid: int | str) -> str:
    try:
        lines = Path(f"/proc/{pid}/cgroup").read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    return next((line[3:] for line in lines if line.startswith("0::")), "")


def in_job() -> bool:
    """Whether this call runs inside a job, whose scope and mark for the kernel count for it, too."""
    return SENT_ENV in os.environ or f"/{slice_name()}/" in cgroup("self")


def slice_to_join() -> Slice | None:
    """The slice for a new job; None also for a call inside a job, which stays in the scope of that job."""
    return None if in_job() else find_slice()


def scope_command(jobs: Slice, program: str, on_memory: str, memory: int | None = None) -> list[str]:
    """The start of a command line that runs in a scope of the slice. The description replaces the default, which is the
    whole command line and would put its arguments into the journal. The name replaces one that a newer systemd makes from the
    pid: a command that is a systemd-run itself has the same pid, and would not get a scope."""
    command = ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--slice={jobs.name}",
               f"--unit={PROG}-{secrets.token_hex(6)}",
               f"--description={PROG}: {program}"]
    if memory:
        command += [f"--property=MemoryMax={memory}", "--property=MemorySwapMax=0"]
    try:
        version = subprocess.run(["systemd-run", "--version"], capture_output=True, text=True, timeout=10).stdout.split()[1]
        version = int(re.match(r"\d+", version).group())
    except (OSError, subprocess.SubprocessError, IndexError, AttributeError):
        version = 0
    if version >= 253:  # the first with this setting for a scope
        command.append(f"--property=OOMPolicy={on_memory}")
    if version >= 254:  # the first with this option; a later one puts its own values for ${x} and $$ into the arguments
        command.append("--expand-environment=no")
    return [*command, "--"]


# The options of systemd-run, as getopt wants them: behind the last one starts the command.
RUN_SHORT = "hH:M:C:u:p:rdRE:tTPqvGS"
RUN_LONG = """help version no-ask-password user system host= machine= capsule= scope unit= property= description= slice=
slice-inherit expand-environment= no-block remain-after-exit wait send-sighup service-type= uid= gid= nice= working-directory=
same-dir root-directory= same-root-dir setenv= pty pty-late pipe quiet verbose json= output= collect shell job-mode=
ignore-failure background= no-pager path-property= socket-property= timer-property= on-active= on-boot= on-startup=
on-unit-active= on-unit-inactive= on-calendar= on-timezone-change on-clock-change""".split()


def is_systemd_run(argv: list[str]) -> bool:
    return bool(argv) and os.path.basename(argv[0]) == "systemd-run"


def run_options(argv: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """What a systemd-run is told, and the command behind that; nothing of both when it has an option that is not known here."""
    try:
        return getopt.getopt(argv[1:], RUN_SHORT, RUN_LONG)
    except getopt.GetoptError:
        return [], []


def gate_words(argv: list[str]) -> list[str]:
    """The logic gate and what it is told, when this command runs it, also behind `timeout 3600`; else nothing. It has a command,
    and its file is run by Python."""
    at = next((index for index, word in enumerate(argv) if os.path.basename(word) in (GATE, "logic_gate.py")), len(argv))
    before = [os.path.basename(word) for word in argv[:at] if not word.startswith("-")]
    if before and re.fullmatch(r"(python[\d.]*|py)(\.exe)?", before[-1]):
        return argv[at:]
    starts = all(re.fullmatch(r"timeout|nohup|nice|ionice|setsid|env|time|\d+(\.\d+)?[smhd]?|\w+=.*", word, re.S) for word in before)
    return argv[at:] if starts and os.path.basename("".join(argv[at:at + 1])) == GATE else []


def leaves_slice(argv: list[str]) -> bool:
    """A `systemd-run --user --scope` that names no slice: it would take its command out of the limit that all jobs share."""
    options = run_options(argv)[0] if is_systemd_run(argv) else []
    names = {name for name, _ in options}
    return {"--user", "--scope"} <= names and not names & {"--slice", "--slice-inherit"} \
        and not any(value.startswith("Slice=") for _, value in options)


# When memory runs out the kernel ends the process that has the most of it, and adds to each its mark, in thousandths of all
# memory and swap of the computer, or of the slice when that is full. systemd gives 200 to the programs of a session.

def first_to_go(limited: bool) -> None:
    """Between fork and exec: the mark of a job. With the highest one a job of 100 MB goes before any program, however much that
    has. Only a job without a limit needs that: it can fill the computer with processes that are all small. Another one goes
    before the small programs of a session, and after one that has a tenth of the memory more."""
    mark = Path("/proc/self/oom_score_adj")
    try:
        mark.write_text(str(min(1000, max(200, number(mark)) + 100) if limited else 1000), encoding="ascii")
    except OSError:
        pass


def last_to_go() -> None:
    """The same for the server that compiles for all jobs: less than any of them, whoever started it."""
    mark = Path("/proc/self/oom_score_adj")
    try:
        if number(mark) > 200:
            mark.write_text("200", encoding="ascii")
    except OSError:  # it was given by somebody whom only root overrules
        pass


def cargo_home(env: dict[str, str]) -> Path:
    return Path(env.get("CARGO_HOME") or Path.home() / ".cargo")


def sccache_program(env: dict[str, str]) -> str | None:
    """sccache's path when Cargo compiles through it: the environment, else Cargo's own config file."""
    wrapper = env.get("RUSTC_WRAPPER", env.get("CARGO_BUILD_RUSTC_WRAPPER"))
    if wrapper is None:
        try:
            text = (cargo_home(env) / "config.toml").read_text(encoding="utf-8")
        except (OSError, ValueError):
            text = ""
        found = re.search(r"""^\s*rustc-wrapper\s*=\s*["'](.+?)["']""", text, re.M)
        wrapper = found.group(1) if found else ""
    return shutil.which(wrapper, path=env.get("PATH")) if os.path.basename(wrapper) == "sccache" else None


SCCACHE_PORT = "4226"  # sccache's default: the server there works for all builds of the user
# What a job may set for itself and that server must not get: the places of its store, settings and temporary files. Each of
# the last four makes sccache ignore [cache.disk] in the user's settings file.
SCCACHE_PLACES = ("XDG_CACHE_HOME", "XDG_CONFIG_HOME", "SCCACHE_CONF", "TMPDIR",
                  "SCCACHE_DIR", "SCCACHE_CACHE_SIZE", "SCCACHE_DIRECT", "SCCACHE_LOCAL_RW_MODE")


def sccache_address(env: dict[str, str]) -> str:
    """Where a program with this environment looks for its server."""
    return env.get("SCCACHE_SERVER_UDS") or env.get("SCCACHE_SERVER_PORT") or SCCACHE_PORT


def listening(address: str) -> set[str]:
    """The sockets that take connections there, as /proc/<pid>/fd names them. Only such a socket shows a server that works:
    one that is stopping still runs for some seconds, but has closed its own."""
    found = set()
    for table in ("tcp", "tcp6") if address.isdigit() else ("unix",):
        try:
            lines = Path(f"/proc/net/{table}").read_text(encoding="utf-8", errors="replace").splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            if table == "unix":  # a socket without a file is \x00name to sccache and @name here
                _, _, _, flags, _, _, inode, *path = line.split(None, 7)
                takes = int(flags, 16) & 0x10000 and path == [re.sub(r"^\\x00", "@", address)]
            else:
                words = line.split()
                (host, _, port), inode = words[1].rpartition(":"), words[9]
                takes = words[3] == "0A" and int(port, 16) == int(address) \
                    and host.strip("0") in ("", "100007F", "FFFF00000100007F")  # every address, or 127.0.0.1
            if takes:
                found.add(f"socket:[{inode}]")
    return found


def start_sccache(jobs: Slice, env: dict[str, str]) -> None:
    """Its server does the compiling for every build of the user. Started by a build it would hold that build's slot, end
    with that job when memory runs out, and count wherever the first build ran. It also outlives that job: with the job's
    places, all builds would lose their store when the job is cleaned up, and fail without the folder for temporary files."""
    program = sccache_program(env)
    if not program:
        return
    address = sccache_address(env)
    sockets = listening(address)
    if sockets:  # also one that a service of the user runs
        for proc in Path("/proc").glob("[0-9]*"):
            try:
                if os.path.basename((proc / "cmdline").read_bytes().split(b"\0")[0]) != b"sccache" \
                        or sockets.isdisjoint(os.readlink(x) for x in (proc / "fd").iterdir()):
                    continue
            except OSError:
                continue
            if f"/{jobs.name}/" not in cgroup(proc.name):
                say(f"the sccache server (pid {proc.name}) runs outside {jobs.name}, so what it compiles has no memory limit"
                    "; `sccache --stop-server` when nobody builds, and the next build starts it inside")
            break
        return
    try:
        if address == SCCACHE_PORT:
            env = {name: value for name, value in env.items() if name not in SCCACHE_PLACES}
            env["HOME"] = pwd.getpwuid(os.getuid()).pw_dir
            # 0: it never ends. By default it does after 10 idle minutes, and then the next compile of a job that still runs
            # starts one with the environment of that job.
            env["SCCACHE_IDLE_TIMEOUT"] = "0"
        subprocess.run([*scope_command(jobs, "sccache", "continue"), program, "--start-server"], env=bus_env(env),
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
                       preexec_fn=last_to_go)
    except (KeyError, OSError, subprocess.SubprocessError):  # KeyError: this user is not in the password database
        pass  # the build starts it, as it does without this


def ended(folder: Path) -> tuple[int, int, int]:
    """How many processes of the slice the kernel has ended for memory, how often the limit of the slice was the reason, and how
    often a limit in it, too: that of the slice or of one job."""
    events = folder / "memory.events"
    return number(events, "oom_kill"), number(folder / "memory.events.local", "oom"), number(events, "oom")


def say_memory(jobs: Slice, code: int, before: tuple[int, int, int], now: tuple[int, int, int], memory: int | None) -> None:
    kills, shared, any_limit = (new - old for old, new in zip(before, now))
    if not kills:
        return
    if any_limit and not shared:  # else it was another job with a limit of its own, and that one says it
        if code == 137:
            say("the command was ended for memory (exit code 137): it reached "
                + (f"its own limit of {size(memory)}" if memory else "a limit of its own") + f", not the one of {jobs.name}")
    elif code == 137:
        say(f"the command was ended for memory (exit code 137): {jobs.says()}")
    else:
        say(f"a process in {jobs.name} was ended for memory while the command ran, which may be why it failed: {jobs.says()}")


# --- running the command ----------------------------------------------------------------------------

def in_memory(folder: str) -> str:
    """The whole path of a folder whose files lie in memory and not on a disk; else nothing. Only Linux tells."""
    try:
        path = made = Path(os.path.abspath(folder))
        while not made.exists():  # the build will make it
            made = made.parent
        device = made.stat().st_dev
        mounts = Path("/proc/self/mountinfo").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    place = f"{os.major(device)}:{os.minor(device)}"
    kinds = {mount.partition(" - ")[2].split()[0] for mount in mounts if mount.split()[2] == place}
    return str(path) if kinds & {"tmpfs", "ramfs"} else ""


def say_in_memory() -> None:
    """What a build writes there stays in memory after the job, and in the share of the slice that did it."""
    target = os.environ.get("CARGO_TARGET_DIR", "")
    folders = (("the current folder", in_memory(".")), ("CARGO_TARGET_DIR", target and in_memory(target)))
    found = " and ".join(f"{what} {folder}" for what, folder in folders if folder)
    if found:
        say(f"this is memory, not a disk: {found}. What is built there counts against the limit of all builds until somebody "
            "deletes it. Build in the worktree, or in a folder on the disk that you delete with the job")


def lives(pid: int, wrote: float) -> bool:
    """Whether the process that wrote its number down at that time still runs. One that began later only got the same number."""
    if not running(pid):
        return False
    try:
        ticks = int(Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace").rsplit(")", 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        return True
    booted = number(Path("/proc/stat"), "btime")
    return not booted or booted + ticks / os.sysconf("SC_CLK_TCK") < wrote + 60  # both clocks are not exact


def left_behind(run: int) -> bool:
    """Whether the folder of a pytest run, open as `run`, still has the .lock of a run that was ended. When in doubt: no."""
    old, lock = time.time() - TESTS_QUIET, os.stat(".lock", dir_fd=run, follow_symlinks=False)
    if not stat.S_ISREG(lock.st_mode) or {lock.st_uid, os.fstat(run).st_uid} != {os.getuid()}:
        return False
    if lock.st_size:  # an empty one is from a run that could not write its number, as on a full disk
        file = os.open(".lock", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=run)
        try:
            text = os.read(file, 32)
        finally:
            os.close(file)
        if not re.fullmatch(rb"\d{1,9}", text) or lives(int(text), lock.st_mtime):
            return False
    with os.scandir(run) as entries:
        return os.fstat(run).st_mtime <= old and all(x.stat(follow_symlinks=False).st_mtime <= old for x in entries)


def temporary_folder(env: dict[str, str]) -> str:
    """Where the tests of a job write. Not from tempfile: it tries to write there, and takes the next folder when this one is full."""
    return next((x for x in map(env.get, ("TMPDIR", "TEMP", "TMP")) if x and os.path.isdir(x)), "/tmp")


def tests_env(env: dict[str, str]) -> dict[str, str]:
    """The environment of a job whose memory has a limit. Where its temporary folder lies in memory, pytest then deletes the
    folder of each test that passed, and not only those of the fourth last run. It stands first, so an option of the caller wins."""
    if not in_memory(temporary_folder(env)):
        return env
    return {**env, "PYTEST_ADDOPTS": f"-o tmp_path_retention_policy=failed {env.get('PYTEST_ADDOPTS', '')}".strip()}


def unlock_ended_tests(env: dict[str, str]) -> None:
    """pytest deletes the folder of every run but the last three, only not one with a .lock, for three days. A run that was ended
    leaves its .lock, so where these folders lie in memory they take room from all jobs. Without it the next runs delete them."""
    folder = temporary_folder(env)
    if not in_memory(folder):
        return
    real = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        user = next(filter(None, map(env.get, ("LOGNAME", "USER", "LNAME", "USERNAME"))), "") or pwd.getpwuid(os.getuid()).pw_name
        root = os.open(os.path.join(folder, f"pytest-of-{user}"), real)
    except (OSError, KeyError):
        return
    try:
        # garbage-...: what a run was deleting when it was ended
        names = os.listdir(root) if os.fstat(root).st_uid == os.getuid() else []
        for name in filter(re.compile(r"pytest-\d+|garbage-.+").fullmatch, names):
            try:
                run = os.open(name, real, dir_fd=root)
            except OSError:
                continue
            try:
                if left_behind(run):
                    os.unlink(".lock", dir_fd=run)
            except OSError:  # as when there is none
                pass
            finally:
                os.close(run)
    except OSError:
        pass
    finally:
        os.close(root)


def resolve(argv: list[str]) -> list[str]:
    """On Windows find npm.cmd and the like by PATHEXT; CreateProcess alone finds only .exe."""
    if WINDOWS:
        found = shutil.which(argv[0])
        if found:
            return [found] + argv[1:]
    return argv


def descendants(root: int) -> set[int]:
    """The processes below root (Linux: /proc, macOS: ps). Empty when they cannot be read."""
    parents: dict[int, int] = {}
    proc = Path("/proc")
    if proc.is_dir():
        for entry in proc.iterdir():
            if entry.name.isdigit():
                try:
                    stat = (entry / "stat").read_text()
                    parents[int(entry.name)] = int(stat.rsplit(")", 1)[1].split()[1])
                except (OSError, ValueError, IndexError):
                    pass
    else:
        try:
            out = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        for line in out.splitlines():
            fields = line.split()
            if len(fields) == 2 and fields[0].isdigit() and fields[1].isdigit():
                parents[int(fields[0])] = int(fields[1])
    found, todo = set(), [root]
    while todo:
        parent = todo.pop()
        for pid, ppid in parents.items():
            if ppid == parent and pid not in found:
                found.add(pid)
                todo.append(pid)
    return found


class Build:
    """The command, run in this process group so that a stop of the whole group reaches it too.

    A SIGTERM or SIGHUP sent to this wrapper alone is passed to the build and to the processes below it, and only to
    them; after the grace period those still running get SIGKILL. The wrapper returns, and frees the slot, only
    once they are gone. SIGKILL of the wrapper cannot be handled: the build runs on and keeps the slot (--status shows
    its pid).
    """

    def __init__(self, child: subprocess.Popen, grace: int, slot: bool) -> None:
        self.child = child
        self.grace = grace
        self.slot = slot
        self.cancelled = 0
        self.started: set[int] = set()

    def ours(self) -> set[int]:
        """Started processes still alive in this process group (a reused pid would sit in another group)."""
        alive = set()
        for pid in self.started:
            try:
                if os.getpgid(pid) == os.getpgrp():
                    alive.add(pid)
            except OSError:
                pass
        return alive

    def signal(self, signum: int) -> None:
        if self.child.poll() is None:
            self.started |= {self.child.pid} | descendants(self.child.pid)
        for pid in self.ours():
            try:
                os.kill(pid, signum)
            except OSError:
                pass

    def cancel(self, signum: int, _frame: object) -> None:
        if self.cancelled:  # a second cancel: stop it now
            self.signal(signal.SIGKILL)
            return
        self.cancelled = signum
        self.signal(signum)

    def wait(self) -> int:
        deadline = None
        while True:
            try:
                code = self.child.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                code = None
            if self.cancelled and deadline is None:
                deadline = time.monotonic() + self.grace
            if code is not None and not (self.cancelled and self.ours()):
                break
            if deadline is not None and time.monotonic() >= deadline:
                self.signal(signal.SIGKILL)
                deadline = time.monotonic() + self.grace
        if self.cancelled:
            say(f"stopped by {signal.Signals(self.cancelled).name}: "
                + ("the build is gone and its slot is free" if self.slot else "the command is gone"))
            return 128 + self.cancelled
        return 128 - code if code < 0 else code


def run(argv: list[str], env: dict[str, str], slot_fd: int | None, started=None, memory: int | None = None) -> int:
    jobs, sent, in_slice = slice_to_join(), SENT_ENV in os.environ, env
    if jobs:
        start_sccache(jobs, env)
        unlock_ended_tests(env)
        in_slice = tests_env(env)
    if memory or leaves_slice(argv):  # also inside a job, which else stays in the scope that it has
        limited = jobs or (None if sent else find_slice())
        if memory and limited:
            jobs = limited
        elif limited:
            argv = [argv[0], f"--slice={limited.name}", *argv[1:]]
        elif memory:
            say(f"nothing limits this run to {size(memory)}: "
                + ("the job was sent here, and the limit for a whole job counts" if sent else no_slice()))
    if jobs:
        code = run_in(jobs, argv, in_slice, slot_fd, started, memory)
        if code is not None:
            return code
        say(f"cannot start the command in {jobs.name}: it runs without a memory limit")
    return run_in(None, argv, env, slot_fd, started)


def run_in(jobs: Slice | None, argv: list[str], env: dict[str, str], slot_fd: int | None, started=None,
           memory: int | None = None) -> int | None:
    """The exit code. None: systemd did not make the scope, and the command did not run."""
    command, fds, report = resolve(argv), [] if slot_fd is None else [slot_fd], None
    program, kwargs = argv[0], {}
    if jobs:
        report, pipe = os.pipe()
        fds.append(pipe)
        back = json.dumps({name: env.get(name) for name in ("INVOCATION_ID", "XDG_RUNTIME_DIR")})
        command = [*scope_command(jobs, os.path.basename(program), "kill", memory), sys.executable, "-I", "-S", "-c", JOIN,
                   str(pipe), back, *command]
        env = bus_env(env)
    if not WINDOWS:
        kwargs["pass_fds"] = fds
    if sys.platform == "linux" and not in_job():
        kwargs["preexec_fn"] = lambda: first_to_go(jobs is not None)
    try:
        child = subprocess.Popen(command, env=env, **kwargs)
    except OSError as exc:
        return cannot_start(program, exc)
    finally:
        if jobs:
            os.close(pipe)
    # Ctrl+C at a terminal reaches the build itself (same process group or console); the wrapper only waits for it.
    before = {signal.SIGINT: signal.signal(signal.SIGINT, lambda *_: None)}
    if WINDOWS:  # the Job Object ends the build with this process
        if started:
            started(child.pid)
        code = child.wait()
        return 128 - code if code < 0 else code
    build = Build(child, env_int(GRACE_ENV, 10, 0), slot_fd is not None)
    for signum in (signal.SIGTERM, signal.SIGHUP):
        before[signum] = signal.signal(signum, build.cancel)
    if jobs:
        place, _, error = joined(report, build).partition("\n")
        if not place and not build.cancelled and child.wait() >= 0:  # by a signal it was stopped, not refused
            for signum, handler in before.items():
                signal.signal(signum, handler)
            return None
        if error:
            child.wait()
            return cannot_start(program, OSError(int(error), os.strerror(int(error))))
        if memory:
            try:  # an older systemd leaves it to the kernel to end only the largest process
                (CGROUPS / place.lstrip("/") / "memory.oom.group").write_text("1", encoding="ascii")
            except OSError:
                pass
        folder = CGROUPS / place.partition(f"/{jobs.name}/")[0].lstrip("/") / jobs.name
        before_it = ended(folder)
    if started:
        started(child.pid)
    code = build.wait()
    if jobs and code and not build.cancelled:
        say_memory(jobs, code, before_it, ended(folder), memory)
    return code


def cannot_start(program: str, error: OSError) -> int:
    if isinstance(error, FileNotFoundError):
        say(f"command not found: {program}")
        return 127
    say(f"command not executable: {program}" if isinstance(error, PermissionError) else f"cannot start {program}: {error}")
    return 126


def joined(report: int, build: Build) -> str:
    """What JOIN wrote; the end of the pipe is the start of the command. Empty when it never ran."""
    text = b""
    with os.fdopen(report, "rb", buffering=0) as pipe:
        while not build.cancelled:
            if select.select([pipe], [], [], 0.2)[0]:
                more = pipe.read(4096)
                if not more:
                    break
                text += more
    return text.decode("utf-8", "replace")


def go_env_file() -> Path | None:
    """The file `go env -w` writes: $GOENV, else <user config dir>/go/env (`go help environment`)."""
    named = os.environ.get("GOENV", "")
    if named == "off":
        return None
    if named:
        return Path(named)
    if WINDOWS:
        base = os.environ.get("APPDATA", "")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "go" / "env" if base else None


def go_flags(env: dict[str, str], jobs: int) -> str | None:
    """GOFLAGS with -p=<jobs> appended, or None when -p is set already. An empty GOFLAGS counts as unset, as in Go."""
    flags = env.get("GOFLAGS", "")
    if not flags:
        path = go_env_file()
        try:
            lines = path.read_text(encoding="utf-8").splitlines() if path else []
        except OSError:
            lines = []
        flags = next((line.split("=", 1)[1] for line in lines if line.startswith("GOFLAGS=")), "")
    if any(flag == "-p" or flag.startswith(("-p=", "--p=")) or flag == "--p" for flag in flags.split()):
        return None
    return f"{flags} -p={jobs}".strip()


def command_env(jobs: int, extra: dict[str, str]) -> dict[str, str]:
    env = dict(os.environ)
    for name in JOB_LIMITS:
        env.setdefault(name, str(jobs))
    goflags = go_flags(env, jobs)
    if goflags is not None:
        env["GOFLAGS"] = goflags
    env.update(extra)
    return env


def warn_renamed() -> None:
    for old, new in RENAMED.items():
        if old in os.environ and new not in os.environ:
            say(f"{old} is no longer read: set {new}")


def raise_interrupted(signum: int, _frame: object) -> None:
    if signum == getattr(signal, "SIGBREAK", None):  # Ctrl+Break on Windows counts as Ctrl+C
        raise KeyboardInterrupt
    raise Interrupted(128 + signum)


def main_run(argv: list[str], memory: int | None, patience: float) -> int:
    base = queue_dir()
    warn_renamed()
    timeout = env_int(TIMEOUT_ENV, 0, 0)
    jobs = env_int(JOBS_ENV, 6, 1)
    files = [] if SENT_ENV in os.environ else slot_files(base)
    if not files or in_slot(base, files):
        return run(argv, command_env(jobs, {}), None, memory=memory)
    if gate_words(argv) and shutil.which(PROG):  # by this name it finds the command, and without it takes no slot
        say("the logic gate takes a slot for each of its builds by itself, so this call holds none: it runs as with --no-slot")
        return main_no_slot(argv, memory)
    say_in_memory()
    previous = {}
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            previous[name] = signal.signal(getattr(signal, name), raise_interrupted)
    try:
        index, slot_fd = wait_for_slot(base, files, timeout, memory, patience)
    except KeyboardInterrupt:
        say("interrupted while waiting; left the queue, the command did not run")
        return 130
    except Interrupted as exc:
        if exc.code != EXIT_TIMEOUT:
            say("stopped while waiting; left the queue, the command did not run")
        return exc.code
    for name, handler in previous.items():
        signal.signal(getattr(signal, name), handler)
    token = secrets.token_hex(8)
    owner = base / f"slot-{index}.owner"
    write_private(owner, f"{token}\n{os.getpid()}\n{os.path.basename(argv[0])}\n")
    if WINDOWS and windows_job() is None:
        say("warning: no Job Object; if this wrapper is killed the build keeps running without a slot")
    def started(pid: int) -> None:
        fd = os.open(str(owner), os.O_WRONLY | os.O_APPEND)
        try:
            os.write(fd, f"{pid}\n".encode())
        finally:
            os.close(fd)

    try:
        return run(argv, command_env(jobs, {HOLDER_ENV: f"{index}:{token}"}), slot_fd, started, memory)
    finally:
        try:
            owner.unlink()  # the next one in this slot may be a job that writes none
        except OSError:
            pass
        unlock(slot_fd)
        os.close(slot_fd)


def main_no_slot(argv: list[str], memory: int | None) -> int:
    if WINDOWS:
        windows_job()
    if HOLDER_ENV not in os.environ:  # a call inside a job: the job was told
        say_in_memory()
    return run(argv, dict(os.environ), None, memory=memory)


def running(pid: int) -> bool:
    if WINDOWS:
        return True  # only shown as gone where that can be told
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def holder(base: Path, index: int, file: Path) -> list[str]:
    """The lines of the owner file; none when somebody else has the slot: another user, or a job that was sent here."""
    try:
        lines = (base / f"slot-{index}.owner").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    if sys.platform != "linux":
        return lines
    for pid in lines[1:2] + lines[3:4]:
        for opened in Path(f"/proc/{pid}/fd").glob("*"):
            try:
                if os.path.samefile(opened, file):
                    return lines
            except OSError:
                pass
    return []


def main_status() -> int:
    base = queue_dir()
    warn_renamed()
    files = slot_files(base)
    shared = "" if files[0].parent == base else f": the places of this computer in {files[0].parent}"
    print(f"queue {base}, {len(files)} slots{shared}")
    more = more_slots(base, files)
    for index, file in enumerate([*files, *more]):
        detail = "free"
        if file in more and not is_locked(file):
            continue
        if is_locked(file):
            lines = holder(base, index, file)
            detail = f"busy  {shown(lines[2])}, wrapper pid {lines[1]}" if len(lines) > 2 \
                else "busy  with a job of another user, or one that another computer sent"
            if len(lines) > 3:
                detail += f", build pid {lines[3]}"
                if not running(int(lines[1])):
                    detail += f" (wrapper gone: stop the build you started with `kill {lines[3]}`)"
        print(f"slot {index}: {detail}")
    if not all(map(is_locked, more)):
        why = no_room(more)
        print(f"one more: {f'no room now, {why}' if why else 'there is room now'}")
        waits = [f"{whose} {waited:.0f}% for {what}" for whose, what, waited, _ in shares(find_slice()) if waited is not None]
        if waits:
            print(f"waited in the last minute: {', '.join(waits)}")
    waiting = [p for p in tickets(base) if is_locked(p)]
    print(f"{len(waiting)} waiting")
    for position, path in enumerate(waiting, 1):
        print(f"  {position}. ticket {ticket_number(path)}, pid {path.stem.split('-', 1)[1]}")
    print_memory()
    return 0


def print_memory() -> None:
    jobs = find_slice()
    if not jobs:
        print(f"memory limit: none ({no_slice()})")
    else:
        swap = number(jobs.folder / "memory.swap.current")
        files = number(jobs.folder / "memory.stat", "shmem")  # as in a /tmp that lies in memory: they stay when their job has ended
        print(f"memory limit: {jobs.name}, {size(in_use(jobs.folder))} of {size(jobs.limit)} used, {size(files)} of it by files in memory"
              + ("" if jobs.swap is None else f", {size(swap)} of {size(jobs.swap)} swap"))
        for scope in sorted(jobs.folder.glob("*.scope")):  # also a daemon that a job left behind
            try:
                pids = (scope / "cgroup.procs").read_text(encoding="ascii").split()
                first = Path(f"/proc/{pids[0]}/comm").read_text(encoding="utf-8", errors="replace").strip()
            except (OSError, IndexError):
                continue
            print(f"  {first}, pid {pids[0]}: {size(in_use(scope))}, {len(pids)} processes")
    if sys.platform == "linux":
        print(f"memory available on this machine: {size(number(Path('/proc/meminfo'), 'MemAvailable:') * 1024)}")


# --- another computer: what runs over there -----------------------------------------------------------
#
# there_program() sends the functions of OVER_THERE and nothing else of this file: one argument of a command may have 128 KB,
# and this file grows. So they use only each other and the names that there_program() sets.

def pressure(kind: str, group: Path | None = None) -> float | None:
    """The share of the last minute in which work waited for it, on the whole computer or in a cgroup, in percent; None when the
    kernel does not say."""
    file = group / f"{kind}.pressure" if group else Path(f"/proc/pressure/{kind}")
    try:
        return float(re.search(r"avg60=([\d.]+)", file.read_text(encoding="ascii"))[1])
    except (OSError, TypeError):
        return None


def work_folder(computer: dict) -> Path:
    folder = Path.home() / computer["folder"] / "work"
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


def places_there(computer: dict) -> list[Path]:
    """The lock file of each place: those that all users of this computer share, else the slots of this user's own queue. So
    a job that is sent here counts together with the builds of this computer itself."""
    if "locks" in computer:
        return place_files(computer["locks"])
    found = [Path.home() / QUEUE / f"slot-{index}.lock" for index in range(computer["places"])]
    found[0].parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    for file in found:
        file.touch(mode=0o600)
    return found


def lock_file(path: Path, how: int, make: bool = False) -> int | None:
    """The file, open and locked, or None when somebody else has the lock. It is free again when the process that holds it
    ends. Who may read a file may lock it, so it does not matter which user made it."""
    fd = os.open(path, os.O_RDONLY | (os.O_CREAT if make else 0), 0o600)
    try:
        fcntl.flock(fd, how | fcntl.LOCK_NB)
        if os.fstat(fd).st_ino == os.stat(path).st_ino:  # else clean() has just removed it
            return fd
    except (BlockingIOError, FileNotFoundError):
        pass
    os.close(fd)
    return None


def there_env(computer: dict, given: dict[str, str]) -> dict[str, str]:
    """The environment of a job: that of a login here, what the list and the caller set, the job counts, and the mark."""
    os.environ.update({name: os.path.expanduser(value) for name, value in computer.get("env", {}).items()}, **given)
    paths = [*map(os.path.expanduser, computer.get("path", [])), os.environ.get("PATH", os.defpath)]
    return bus_env({**command_env(computer["jobs"], {SENT_ENV: "1"}), "PATH": ":".join(paths)})


def jobs_waited(computer: dict) -> float | None:
    """The share of the last minute in which the jobs that were sent here waited for a processor: in the cgroup that the last
    one noted. None when the whole computer counts: without such a cgroup, and when it or one above it has less than the usual
    weight, since then the others here go first, and a job gets what they leave."""
    try:
        group = CGROUPS / (work_folder(computer) / "group").read_text(encoding="utf-8").lstrip("/")
    except (OSError, ValueError):
        return None
    if group == CGROUPS or any(number(one / "cpu.weight") < 100 for one in (group, *group.parents) if CGROUPS in one.parents):
        return None
    return pressure("cpu", group)


def look(computer: dict, thorough: bool = False) -> dict:
    """What is free here, and in `why` what keeps this computer from taking a job now. `cpu` is what a job would meet here, and
    `cpu_all` what all work here does."""
    found = {"host": os.uname().nodename, "free": 0, "places": 0, "why": "", "disk_gb": 0.0,
             "memory_gb": number(Path("/proc/meminfo"), "MemAvailable:") / 2**20,
             **{kind: pressure(kind) or 0.0 for kind in ("cpu", "memory", "io")}}
    found["cpu_all"] = found["cpu"]
    try:
        waited = jobs_waited(computer)
        found["cpu"] = found["cpu"] if waited is None else waited
        found["disk_gb"] = shutil.disk_usage(work_folder(computer)).free / 1e9
        files = places_there(computer)
        for file in files:
            fd = lock_file(file, fcntl.LOCK_SH)  # shared: two that only count do not see each other
            if fd is not None:
                found["free"] += 1
                os.close(fd)
    except OSError as error:
        return {**found, "why": f"{error.filename}: {error.strerror}"}
    found["places"] = len(files)
    if len(files) != computer.get("places", len(files)):
        found["why"] = f"the list says {computer['places']} places, but {computer['locks']} has {len(files)}"
    elif not shutil.which("rsync"):
        found["why"] = "it has no rsync"
    elif found["memory_gb"] < computer["memory_gb"]:
        found["why"] = f"{found['memory_gb']:.1f} GB of memory free, {computer['memory_gb']} needed"
    elif found["disk_gb"] < computer["disk_gb"]:
        found["why"] = f"{found['disk_gb']:.0f} GB of disk free, {computer['disk_gb']} needed"
    elif found["memory"] > 20:
        found["why"] = f"its work waited for memory {found['memory']:.0f}% of the last minute"
    elif thorough and "limit" in computer:
        try:
            run = subprocess.run([*map(os.path.expanduser, computer["limit"]), "true"], env=there_env(computer, {}),
                                 stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
            if run.returncode:
                found["why"] = f"its limit command fails with exit code {run.returncode}: {run.stderr.strip()[-160:]}"
        except (OSError, subprocess.TimeoutExpired) as error:
            found["why"] = f"its limit command fails: {error}"
    if not found["why"] and not found["free"]:
        found["why"] = f"all {len(files)} places are busy"
    return found


def put_away(path: Path) -> None:
    """Out of the way at once, however much is in it: clean() deletes it."""
    if os.path.lexists(path):
        path.rename(f"{path}-{time.time_ns()}.gone")


def made(lock: Path) -> float:
    """When this copy was made: the file of its lock is as old."""
    return lock.stat().st_mtime


def used(lock: Path) -> float:
    """When the last command in this copy began or ended: then its note is written."""
    note = lock.with_name(f"{lock.name[:-len('.lock')]}.json")
    return note.stat().st_mtime if note.exists() else made(lock)


def give_up(lock: Path, when, before: float) -> bool:
    """Puts a copy away, when no command has it and `when` says a time before that one."""
    if when(lock) >= before or (held := lock_file(lock, fcntl.LOCK_EX)) is None:
        return False
    try:
        if when(lock) >= before:  # a command came and went meanwhile
            return False
        tree = str(lock)[:-len(".lock")]
        for folder in (tree, f"{tree}.cargo", f"{tree}.old"):
            put_away(Path(folder))
        for suffix in ("json", "new", "files", "job", "start", "lock"):  # files: of an older version of this command
            Path(f"{tree}.{suffix}").unlink(missing_ok=True)
        return True
    finally:
        os.close(held)


def delete(work: Path) -> None:
    """Deletes what was put away, also what comes meanwhile, and tries each only once."""
    tried = set()
    while new := set(work.glob("*.gone")) - tried:
        for gone in new:
            subprocess.run(["sh", "-c", 'chmod -R u+rwX "$1"; rm -rf "$1"', "sh", str(gone)])
        tried |= new


def make_room(computer: dict, work: Path) -> None:
    """While less than disk_gb for each place is free, the copy goes that nobody used for the longest time. One of the last hour
    stays, unless so little is free that this computer takes no job at all."""
    while True:
        free = shutil.disk_usage(work).free / 1e9
        if free >= computer["disk_gb"] * len(places_there(computer)):
            return
        before = time.time() - (3600 if free >= computer["disk_gb"] else 0)
        if not any(give_up(lock, used, before) for lock in sorted(work.glob("*.lock"), key=used)):
            return
        delete(work)
        subprocess.run(["sync", "-f", str(work)])  # some file systems count what was deleted as free only then


def clean(computer: dict) -> None:
    """In the background: a copy goes a week after it was made, however often it is used, since cargo never deletes anything
    that it built, and earlier when the disk gets full."""
    if os.fork():
        return
    try:
        os.setsid()
        nothing = os.open(os.devnull, os.O_RDWR)
        for fd in range(3):
            os.dup2(nothing, fd)  # ssh waits for whoever has them open
        os.closerange(3, 1024)  # the job that starts this has locks
        os.nice(19)
        work = work_folder(computer)
        if lock_file(work, fcntl.LOCK_EX) is None:  # one for each user, and it also takes what comes meanwhile
            return
        if "locks" in computer:  # and one at a time for all users: two that see the same full disk would delete twice as much
            fcntl.flock(os.open(computer["locks"], os.O_RDONLY), fcntl.LOCK_EX)
        for lock in work.glob("*.lock"):
            give_up(lock, made, time.time() - 7 * 86400)
        delete(work)
        make_room(computer, work)
    finally:
        os._exit(0)


class Caller:
    """The other end of the line. Each word comes on a line of its own; an empty one is a sign of life."""

    def __init__(self) -> None:
        self.silence, self.heard, self.text, self.gone = 30.0, time.monotonic(), b"", False

    def word(self, wait: float) -> str | None:
        """The next one, or None when none came in that time. STOP also when the line is closed or was silent for too long."""
        until = time.monotonic() + wait
        while b"\n" not in self.text:
            if self.gone or time.monotonic() - self.heard > self.silence:
                self.gone = True
                time.sleep(0.05)
                return "STOP"
            if not select.select([0], [], [], max(0.0, until - time.monotonic()))[0]:
                return None
            data = os.read(0, 65536)
            self.gone, self.text, self.heard = not data, self.text + data, time.monotonic()
        word, _, self.text = self.text.partition(b"\n")
        return word.decode()


# The copies of a repository are the folders <owner>-<repository>-<n>. One worktree after the other has them, so that the path
# stays the same, as a compile cache needs it. Beside each lie files with its name: .lock, held while a command has the copy;
# .json, the note of whose files are in it; .job and .start of its command; .cargo, what comes for cargo; .old, what goes.
# The file `group` beside them all names the cgroup in which the last command had its own.

def note_of(tree: Path) -> dict:
    """The files of the worktrees in this copy, and their marks; these also of what lay beside the main one before."""
    try:
        return json.loads(Path(f"{tree}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"marks": {}, "files": {}}


def is_own(note: dict, wanted: dict) -> bool:
    """Whether this worktree had the copy last. Not when one beside it is another one than then: what cargo built of that one
    lies in the `target` of this one."""
    known, marks = note["marks"], wanted["marks"]
    return wanted["main"] in known and all(known.get(place, marks[place]) == marks[place] for place in marks)


def copies(work: Path, wanted: dict) -> dict[int, int]:
    """The numbers of the copies of this repository that are free, in the order in which this worktree takes them: first, with
    a 2, those that it had last, then, with a 1, those that another one had."""
    found = {}
    for file in work.glob(f"{wanted['name']}-*.lock"):
        number, tree = file.stem[len(wanted["name"]) + 1:], work / file.stem
        if number.isdigit() and tree.is_dir() and (lock := lock_file(file, fcntl.LOCK_SH, make=True)) is not None:
            os.close(lock)
            found[int(number)] = 1 + is_own(note_of(tree), wanted)
    return dict(sorted(found.items(), key=lambda copy: (-copy[1], copy[0])))


def loaded(target: Path, home: Path) -> list[Path]:
    """What cargo built there from crates that it loaded itself. Their sources are the same for every worktree, and cargo checks
    the rest. Of a crate of the worktree it does not check all: a file that its build script once wrote stays, and so does a
    finished program. How the folder is laid out is cargo's own matter: in one that this does not know it finds nothing, and
    cargo builds all of it again."""
    ours, number = tuple(f"{home}/{folder}/" for folder in ("registry/src", "git/checkouts")), "[0-9a-f]" * 16
    found, folders, good = [], [], {}  # good: by the name of the package

    def is_loaded(note: Path) -> bool:  # it starts with `<output>: <first source> `
        return note.read_text(encoding="utf-8", errors="replace").partition(": ")[2].startswith(ours)

    for build in (*target.glob("*/build"), *target.glob("*/*/build")):
        profile, deps = build.parent, build.parent / "deps"
        if any(path.is_symlink() for path in (profile.parent, profile, deps, build)):
            continue
        # Since 1.100 cargo has all of a package in build/<package>/<number>/. Before, it had there only the build script, in
        # build/<package>-<number>/, and the rest in deps/ and .fingerprint/.
        for folder in build.glob("*"):
            package = re.sub(f"-{number}$", "", folder.name)
            folders.append((package, folder))  # what a build script wrote may lie apart from it, and says not whose it is
            for note in (*folder.glob(f"{number}/out/*.d"), *folder.glob("*.d")):
                good[package] = good.get(package, True) and is_loaded(note)
        crates = {note.stem for note in deps.glob("*.d") if is_loaded(note)}
        crates |= {f"lib{name}" for name in crates}
        found += [path for path in deps.glob("*") if path.name.partition(".")[0] in crates]
        if crates:
            found += profile.glob(".fingerprint")  # what else it speaks of is not there any more, so cargo builds it again
    return found + [folder for package, folder in folders if good.get(package)]


def clear(tree: Path, job: dict, note: dict, home: Path) -> None:
    """Takes out of the copy all that the worktrees which come now do not send and, by the note, did not leave there themselves.
    So no command passes because of what another one left there; of that only loaded() stays. A file that both have gets a new
    time: a tool may keep elsewhere what it built for the other one, and know it by the path and the time of that file."""
    sent, had, main, old, count = job["files"], note["files"], job["main"], Path(f"{tree}.old"), itertools.count()
    files, folders = {f"{place}/{name}" for place in sent for name in sent[place]}, set()
    for name in (*files, *(f"{place}/" for place in sent)):
        while (name := os.path.dirname(name)) and name not in folders:
            folders.add(name)

    def is_folder(path: Path) -> bool:
        """A folder of this copy, and not a link that leads out of it. It is open then: a job may have closed it."""
        if path.is_symlink() or not path.is_dir():
            return False
        if not os.access(path, os.R_OK | os.W_OK | os.X_OK):
            path.chmod(0o700)
        return True

    def move(path: Path, all_of_it: bool = False) -> None:
        aside, was_folder = old / str(next(count)), is_folder(path)
        old.mkdir(exist_ok=True)
        path.rename(aside)
        tag = aside / "CACHEDIR.TAG"
        if was_folder and not all_of_it and tag.is_file() and b"created by cargo" in tag.read_bytes():
            parts = loaded(aside, home)
            for part in (*parts, tag) if parts else ():
                back = path / part.relative_to(aside)
                back.parent.mkdir(parents=True, exist_ok=True)
                part.rename(back)

    def sweep(folder: str) -> None:
        for name in sorted(os.listdir(tree / folder)):  # so that their new times are in the order of a new copy
            name = os.path.join(folder, name)
            if name in folders and is_folder(tree / name):
                sweep(name)
            elif name in folders or (is_folder(tree / name) if name in files else main not in had):
                move(tree / name)
            elif main not in had:
                os.utime(tree / name, follow_symlinks=False)

    if is_folder(tree):
        sweep("")
    gone = {f"{place}/{name}" for place in had for name in had[place]}  # its own, and it does not have them any more
    gone.update(place for place in had if place not in sent)  # one beside it that this call does not name
    if main not in had:  # what another one built never comes back as a result
        gone.update(f"{main}/{name}" for name in job["results"])
    for path in (tree / name for name in gone - files - folders):
        above = [folder for folder in path.parents if folder != tree and tree in folder.parents]
        if all(map(is_folder, reversed(above))) and os.path.lexists(path):
            move(path, all_of_it=True)
            try:
                for folder in above:
                    folder.rmdir()
            except OSError:  # it has something else in it
                pass
    put_away(old)


def make_ready(tree: Path, job: dict, env: dict[str, str]) -> str:
    """Prepares the copy for the files that come now, and says whose it was: own, another or new."""
    note = note_of(tree)
    put_away(Path(f"{tree}.old"))  # of one that was killed in the middle
    whose = "new" if not tree.is_dir() else "own" if is_own(note, job) else "another"
    if whose != "own":
        note = {"marks": {}, "files": {}}
    if whose != "new":
        try:
            clear(tree, job, note, cargo_home(env))
        except OSError:  # as when a job left files of another user there
            put_away(tree)
            put_away(Path(f"{tree}.old"))
            whose = "new"
    names = {os.path.basename(name) for place in job["files"].values() for name in place}
    if whose != "own" and "go.mod" in names and (go := shutil.which("go", path=env["PATH"])):
        # It keeps the results of tests by their path, and does not know all that a test reads.
        subprocess.run([go, "clean", "-testcache"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    for place in job["files"]:
        (tree / place).mkdir(parents=True, exist_ok=True)
    note = {"marks": {**note["marks"], **job["marks"]}, "files": job["files"]}
    Path(f"{tree}.new").write_text(json.dumps(note), encoding="utf-8")
    Path(f"{tree}.new").replace(f"{tree}.json")
    return whose


def cached(home: Path, pattern: str) -> list[Path]:
    """The repositories of that name in cargo's cache. Behind the name stands a number that cargo makes from the address."""
    return [folder for folder in home.glob("git/db/*") if fnmatch.fnmatchcase(folder.name.lower(), pattern.lower())]


def has_revision(folder: Path, revision: str) -> bool:
    """Whether this repository has it: more cargo does not ask. Without git, which may be missing over there."""
    try:
        return (folder / "objects" / revision[:2] / revision[2:]).exists() or any(
            index.with_suffix(".pack").exists() and bytes.fromhex(revision) in index.read_bytes()
            for index in folder.glob("objects/pack/*.idx"))
    except OSError:
        return False


def lacking(home: Path, wanted: list[list[str]], tried: bool) -> list[int]:
    """Which of these revisions cargo's cache here does not have. With `tried` only those that cargo looked for in vain: that
    leaves a repository without them."""
    found = []
    for index, (pattern, revision) in enumerate(wanted):
        folders = cached(home, pattern)
        if not any(has_revision(folder, revision) for folder in folders) and (folders or not tried):
            found.append(index)
    return found


def bring_in(new: Path, home: Path, caller: Caller) -> bool:
    """Puts the packs that came for cargo into its cache as cargo does: under its lock, and a file gets its name when it is
    complete. The index comes last, since git finds a pack by that. False: the caller took the command back meanwhile."""
    came = [index for index in new.glob("*/*.idx") if index.with_suffix(".pack").exists()]  # both, or the line broke
    if not came:
        return True
    guard, lock = None, home / ".package-cache"
    try:
        home.mkdir(parents=True, exist_ok=True)
        guard = lock_file(lock, fcntl.LOCK_EX, make=True)
        if guard is None:
            say("waits until another cargo over there has loaded what it needs")
        while guard is None:
            if caller.word(0.2) == "STOP":
                return False
            guard = lock_file(lock, fcntl.LOCK_EX, make=True)
        for index in came:
            folder = home / "git/db" / index.parent.name
            for name in ("objects/info", "objects/pack", "refs/heads", "refs/tags"):
                (folder / name).mkdir(parents=True, exist_ok=True)
            for name, text in (("config", "[core]\n\tbare = true\n\trepositoryformatversion = 0\n"),
                               ("HEAD", "ref: refs/heads/main\n")):
                if not (folder / name).exists():
                    (folder / name).write_text(text)
            for file in (index.with_suffix(".pack"), index):
                half = folder / "objects/pack" / f"tmp_{file.name}"
                shutil.copyfile(file, half)
                half.replace(half.with_name(file.name))
        shutil.rmtree(new)
    except OSError as error:
        say(f"cargo's cache over there does not take what came for it: {error}")
    finally:
        if guard is not None:  # else the command would wait for this lock
            os.close(guard)
    return True


def job_processes(child: int, scope: Path | None) -> set[int]:
    """What runs of the job: the processes below its first one, in its session, and in the scope that was made for it."""
    found = descendants(child)
    for facts in Path("/proc").glob("[0-9]*/stat"):
        try:
            state, _, _, session = facts.read_text().rsplit(")", 1)[1].split()[:4]
        except (OSError, ValueError):
            continue
        if session == str(child) and state not in "ZX":
            found.add(int(facts.parent.name))
    for listed in scope.rglob("cgroup.procs") if scope else ():
        try:
            found.update(map(int, listed.read_text().split()))
        except OSError:
            pass
    return found


def run_there(computer: dict, job: dict, caller: Caller, tree: Path, lock: int) -> tuple[bool, int]:
    """Whether the command ran, and its exit code. It gets no input, and what it leaves running ends with it."""
    def end(signum: int) -> None:
        for pid in sorted(job_processes(child.pid, scope)):  # the parent first, else it goes on when its child has ended
            try:
                os.kill(pid, signum)
            except OSError:
                pass

    folder, start, started = tree / job["main"] / job["at"], Path(f"{tree}.job"), Path(f"{tree}.start")
    folder.mkdir(parents=True, exist_ok=True)
    started.unlink(missing_ok=True)
    # What the limit command gets is this file. So it cannot change the arguments, as systemd-run does with ${x}, and no log
    # of the system shows them. It runs beside the command: wherever the limit command puts the job, this writes down in
    # which cgroup that is, and at the end what the job used there, before the cgroup goes with the last process in it.
    start.write_text(f"""import os, signal, subprocess, sys
os.unlink(sys.argv[0])
signal.signal(signal.SIGTERM, lambda *_: None)  # the command gets it too, and its exit code counts
command = {job["command"]!a}
with open("/proc/self/cgroup") as source, open({str(started)!a}, "w") as note:
    place = source.read().rpartition("::")[2].strip()
    note.write(place)
try:
    code = subprocess.call(command)
except OSError as error:
    print(f"{PROG}: {{error.strerror}}: {{command[0]}}", file=sys.stderr)
    code = 127 if isinstance(error, FileNotFoundError) else 126
with open({str(started)!a}, "a") as note:
    for name in ("cpu.stat", "memory.events", "memory.peak"):
        try:
            with open(f"{CGROUPS}{{place}}/{{name}}") as source:
                note.write(f"\\n{{name}} {{source.read()}}")
        except OSError:
            pass
sys.exit(128 - code if code < 0 else code)
""")
    command = [*map(os.path.expanduser, computer.get("limit", [])), sys.executable, "-I", "-S", str(start)]
    env = there_env(computer, job["env"])
    begun = time.monotonic()
    try:
        child = subprocess.Popen(command, cwd=folder, env=tests_env(env) if "limit" in computer else env, stdin=subprocess.DEVNULL,
                                 start_new_session=True, preexec_fn=lambda: first_to_go("limit" in computer),
                                 pass_fds=[lock])  # if this is killed, nobody else gets the copy while the command still runs
    except OSError as error:
        say(f"the limit command over there does not start: {error}")
        return False, EXIT_TIMEOUT
    scope, place, need, peak, limit, cpu = None, "", 0, 0, 0, 0  # scope: the job's own cgroup, when it has one
    cancelled = memory = ended = False
    stop = 0.0  # since when it is being ended
    try:
        while True:
            if caller.word(0.2 if place else 0.02) == "STOP" and not cancelled:
                cancelled, stop = True, stop or time.monotonic()
                end(signal.SIGTERM)
            ended = ended or child.poll() is not None
            if not place and started.exists():
                place = started.read_text().partition("\n")[0]
                if place.endswith(".scope") and place != cgroup("self"):  # else others may be in it too
                    scope = CGROUPS / place.lstrip("/")
                    limit = min(filter(None, (number(group / "memory.max") for group in (scope, *scope.parents))), default=0)
                try:  # for jobs_waited(); empty when this job has no cgroup of its own
                    (tree.parent / "group").write_text(os.path.dirname(place) if scope else "", encoding="utf-8")
                except OSError:
                    pass
            if scope:
                need = max(need, in_use(scope))
                peak = max(peak, number(scope / "memory.peak"), number(started, "memory.peak"))
                cpu = max(cpu, number(scope / "cpu.stat", "usage_usec"), number(started, "usage_usec"))
                if not memory and (number(scope / "memory.events", "oom_kill") or number(started, "oom_kill")):
                    memory, stop = True, stop or time.monotonic()  # the kernel ended a part of the job: now the rest goes
                    end(signal.SIGKILL)
            if ended:
                left = job_processes(child.pid, scope)
                if not left:
                    break
                if not stop:
                    stop = time.monotonic()
                    end(signal.SIGTERM)
            if stop and time.monotonic() - stop > job["grace"]:
                end(signal.SIGKILL)
                if ended and time.monotonic() - stop > 2 * job["grace"] + 5:
                    say(f"over there {len(left)} processes of the command do not end")
                    break
    finally:
        if child.poll() is None:
            end(signal.SIGKILL)
    code = child.returncode if child.returncode >= 0 else 128 - child.returncode
    if cancelled:
        code = EXIT_LOST if caller.gone else 143
    elif memory:  # systemd may have ended the rest with SIGTERM before this looked
        code = 137
    if not started.exists() and not cancelled:
        say(f"the limit command over there failed with exit code {code}, so the command did not run")
        return False, EXIT_TIMEOUT
    if memory:  # it was full with what the job needs, which may have come since the last look
        need = peak
    used = f", {cpu / 1e6:.0f} s of processor and at most {size(need)} {f'of its {size(limit)} ' if limit else ''}of memory" \
        if scope else ""
    say(f"{'stopped' if cancelled else 'ended'} over there after {time.monotonic() - begun:.1f} s, exit code {code}{used}"
        + (" (ended for memory, or killed)" if code == 137 else "")
        + (" (nothing was heard from here any more)" if cancelled and caller.gone else ""))
    return True, code


def over_there() -> int:
    """The program over there. What it is asked comes as one line of JSON, so nothing of it stands in a list of processes."""
    caller, asked = Caller(), None
    while asked is None:
        asked = caller.word(1)
    if asked == "STOP":
        return 143
    asked = json.loads(asked)
    computer, job = asked["computer"], asked.get("job")
    state = look(computer, asked.get("thorough", False))
    if not job:
        found = copies(work_folder(computer), asked["wanted"]) if asked["wanted"] and not state["why"] else {}
        print(json.dumps({**state, "has": max(found.values(), default=0)}), flush=True)
        clean(computer)
        return 0
    caller.silence, place = job["silence"], 0
    if not state["why"]:
        for _ in range(10):  # who only counts the places has each of them for a moment
            place = next((index for index, file in enumerate(places_there(computer), 1)
                          if lock_file(file, fcntl.LOCK_EX) is not None), 0)
            if place:
                break
            time.sleep(0.05)
        else:
            state["why"] = f"all {state['places']} places are busy"
    if not state["why"]:
        try:
            work = work_folder(computer)
            for number in itertools.chain(copies(work, job), itertools.count(1)):  # a new one gets the first free number
                tree = work / f"{job['name']}-{number}"
                lock = lock_file(Path(f"{tree}.lock"), fcntl.LOCK_EX, make=True)
                if lock is not None:
                    break
            env = there_env(computer, job["env"])
            whose, home = make_ready(tree, job, env), cargo_home(env)
            put_away(Path(f"{tree}.cargo"))  # from a line that broke
            lacks = lacking(home, job["cargo"], tried=False)
            clean(computer)
        except OSError as error:  # as when the disk is full
            state["why"] = str(error)
    if state["why"]:
        print("FULL", state["why"], flush=True)
        return EXIT_TIMEOUT
    print("READY", json.dumps({"place": place, "places": state["places"], "copy": number, "whose": whose, "lacks": lacks}),
          flush=True)
    while (word := caller.word(1)) != "GO":
        if word == "STOP":
            return 143
    try:
        came = bring_in(Path(f"{tree}.cargo"), home, caller)
        ran, code = run_there(computer, job, caller, tree, lock) if came else (False, 143)
        lacks = lacking(home, job["cargo"], tried=True) if ran and 0 < code < 126 else []
        sizes = {}
        for name in job["results"]:
            result = tree / job["main"] / name
            found = [result, *result.rglob("*")] if os.path.lexists(result) else []
            sizes[name] = sum(os.lstat(path).st_size for path in found) if found else None
        if ran:
            Path(f"{tree}.json").touch()  # used until now
    except Exception as error:
        say(f"it broke over there: {error!r}")
        return EXIT_LOST
    if caller.gone:
        return EXIT_LOST
    # The end of the output is this note, and without it the caller counts the command as lost. It is no exit code, since
    # that may also come from ssh, and not the end of the line, since ssh does not show that when it shares a connection.
    print("\0" + job["id"] + json.dumps({"ran": ran, "code": code, "results": sizes, "lacks": lacks}), flush=True)
    clean(computer)  # the command may have filled the disk
    while job["results"] and caller.word(1) not in ("BYE", "STOP"):  # nobody else gets this copy until they are back
        pass
    return 0


OVER_THERE = (say, number, in_use, size, cgroup, bus_env, first_to_go, in_memory, temporary_folder, tests_env, descendants,
              go_env_file, go_flags, command_env, place_files, pressure, work_folder, places_there, lock_file, there_env, jobs_waited, look, put_away, made,
              used, give_up, delete, make_room, clean, Caller, note_of, is_own, copies, loaded, clear, make_ready,
              cargo_home, cached, has_revision, lacking, bring_in, job_processes, run_there, over_there)


# --- another computer: what runs here -----------------------------------------------------------------

SSH = ("ssh", "-T", *(f"-o{option}" for option in (
    "BatchMode=yes", "ConnectTimeout=4", "ServerAliveInterval=15", "ServerAliveCountMax=12", "ForwardAgent=no",
    "ForwardX11=no", "ClearAllForwardings=yes", "ControlPersist=60", "LogLevel=ERROR")))
LINES = Path()  # the folder with the socket of each open connection; main_there() makes it
KEY = "@PLUGIN@-builds"  # in ~/.ssh: the key of this computer for the others, when `@PLUGIN@-cli computers` made it
# Seconds: for the answer of a computer, between two signs of life, without one, between two tries for a place. A line that
# carries a large file, or a computer with too much to do, lets a sign of life wait for a minute and more. So ssh waits as long.
ASK, BEAT, SILENCE, AGAIN = 8.0, 5.0, 180.0, 5.0
MOST, MOST_BACK = 200e6, 100e6  # bytes that go there, and come back, without --big
# Never sent, also when git tracks them: the names that secrets have, in lower case.
SECRET_NAMES = """.env .env.* *.pem *.key *.p12 *.pfx *.jks *.keystore *.kdbx *.mobileprovision *.tfstate *.tfstate.* id_rsa*
id_dsa* id_ecdsa* id_ed25519* .netrc _netrc .npmrc .pypirc .git-credentials .pgpass .htpasswd credentials credentials.json
auth.json kubeconfig settings.local.json secrets.json secrets.y*ml secrets.toml service-account*.json""".split()
EXAMPLES = (".env.example", ".env.sample", ".env.template")
# The fields of a computer in the list; references/another-computer.md says what each one means.
FIELDS = {"name": (str,), "host": (str,), "ssh": (str,), "folder": (str,), "jobs": (int,), "memory_gb": (int, float),
          "disk_gb": (int, float), "repositories": (list,), "on": (bool,), "locks": (str,), "places": (int,),
          "limit": (list,), "path": (list,), "env": (dict,), "admin": (str,), "sends": (bool,), "host_key": (list,),
          "port": (int,)}
OPTIONAL = ("on", "locks", "places", "limit", "path", "env", "admin", "sends", "host_key", "port")
SHAPES = {"name": (r"\S.*", "a name"), "host": (r"\S+", "what `hostname` prints on that computer"),
          "ssh": (r"\w[\w.@-]*", "a host alias, or user@host"), "admin": (r"\w[\w.@-]*", "a host alias, or user@host"),
          "folder": (r"(?!.*\.\.)\w[\w./-]*", "a path below the home folder over there"), "locks": (r"/.+", "a whole path")}
HOST_KEY = r"[a-z][a-z0-9@.-]+ [A-Za-z0-9+/]+=*"
MANIFESTS = ("Cargo.toml", "pyproject.toml", "package.json", "go.mod", "go.work")  # they name other packages by path
LOCKED = r'^source = "git\+([^"?#]+)[^"#]*#([0-9a-f]{40})"'  # in a Cargo.lock: the address and the revision


class Nowhere(Exception):
    """The command ran on no other computer. The text says why."""


class NoList(Nowhere):
    """This user has no list of computers."""


def read_json(path: Path) -> dict:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Nowhere(f"{path} cannot be read ({error})") from None
    return found if isinstance(found, dict) else {}


def fault(entry: object, others: list[dict]) -> str:
    """What is wrong with a computer in the list, or nothing. `others` are those before it."""
    if not isinstance(entry, dict):
        return "it is not an object"
    only_sends = entry.get("sends") is True and "ssh" not in entry
    missing = [name for name in (("name", "host") if only_sends else FIELDS) if name not in entry and name not in OPTIONAL]
    if not only_sends and "locks" not in entry and "places" not in entry:
        missing.append("locks or places")
    if missing:
        return f"it has no {', '.join(missing)}"
    for name, value in entry.items():
        if name not in FIELDS:  # another tool may use it; --status names it, since it may also be a mistake
            continue
        texts = value if isinstance(value, list) else value.values() if isinstance(value, dict) else ()
        if type(value) not in FIELDS[name] or not all(isinstance(text, str) for text in texts):
            return f"{name} cannot be {json.dumps(value)}"
        if name in SHAPES and not re.fullmatch(SHAPES[name][0], value):
            return f"{name} must be {SHAPES[name][1]}"
        if name in ("jobs", "places", "port") and value < 1:
            return f"{name} must be at least 1"
    if not all("/" in pattern for pattern in entry.get("repositories", [])):
        return "a repository is written as owner/name, and all of an owner as owner/*"
    if not all(re.fullmatch(HOST_KEY, key) for key in entry.get("host_key", [])):
        return "a host key is written as in /etc/ssh/ssh_host_ed25519_key.pub over there, without the comment"
    for other in others:
        if other["name"] == entry["name"]:
            return "this name is there twice"
        both_take = other["host"] == entry["host"] and "ssh" in other and not only_sends
        if both_take and other.get("locks", "") != entry.get("locks"):
            return f"it is the same computer as {other['name']}, so both need the same `locks`"
    return ""


def the_list() -> tuple[Path, list]:
    """The file with the team's computers, and what is in it. It is the same on all of them."""
    named = os.environ.get("SWE_CONFIG", "").strip()
    base = os.environ.get("XDG_CONFIG_HOME", "").strip() or "~/.config"
    config = Path(named or f"{base}/@PLUGIN@/config.json").expanduser()
    path = read_json(config).get("computers") if config.exists() else None
    if not path:
        raise NoList(f'no list of other computers ("computers" in {config})')
    path = config.parent / Path(str(path)).expanduser()
    entries = read_json(path).get("computers")
    if not isinstance(entries, list):
        raise Nowhere(f'{path} has no list "computers"')
    return path, entries


def own_places() -> str:
    """The folder with the places of this computer, when the list names one."""
    try:
        entries = the_list()[1]
    except NoList:
        return ""
    except Nowhere as error:
        say(f"{error}; so this build may not count with the others on this computer")
        return ""
    return next((entry["locks"] for entry in entries if isinstance(entry, dict) and entry.get("host") == HOST != ""
                 and isinstance(entry.get("locks"), str)), "")


def computers() -> list[dict]:
    """The computers of the list. One with a fault is not used, and that is said."""
    path, entries = the_list()
    good = []
    for index, entry in enumerate(entries, 1):
        wrong = fault(entry, good)
        if wrong:
            say(f"computer {isinstance(entry, dict) and entry.get('name') or index} in {path} is not used: {wrong}")
        else:
            good.append(entry)
    return good


def takes(computer: dict, repository: str) -> bool:
    return any(fnmatch.fnmatchcase(repository.lower(), pattern.lower()) for pattern in computer["repositories"])


def takers(known: list[dict], repositories: list[str], name: str | None, memory: int | None) -> list[dict]:
    """The other computers that take all of these repositories, and a job of that size."""
    found = [computer for computer in known if name in (None, computer["name"]) and "ssh" in computer]
    nobody = [repository for repository in repositories if not any(takes(computer, repository) for computer in found)]
    what = " and ".join(dict.fromkeys(nobody or repositories))
    for repository in repositories:
        found = [computer for computer in found if takes(computer, repository)]
    if not found:
        raise Nowhere(f"no computer of the list {f'is called {name} and ' if name else ''}takes {what}")
    others = [computer for computer in found if computer["host"] != HOST]
    if not others:
        raise Nowhere(f"{name} is this computer" if name else f"only this computer of the list takes {what}")
    on = [computer for computer in others if computer.get("on", True)]
    if not on:
        raise Nowhere(f"off in the list: {', '.join(computer['name'] for computer in others)}")
    large = [computer for computer in on if (memory or 0) <= computer["memory_gb"] * 2**30]
    if not large:
        raise Nowhere(f"no job gets {size(memory)} of memory on {', '.join(computer['name'] for computer in on)}")
    return large


def look_elsewhere(ticket: Path, memory: int | None) -> int:
    """Says when another computer has a free place, once and only if this call still waits. A process of its own does it, so the
    call takes a slot here as soon as there is one, however long the others need for an answer. Returns its number."""
    global LINES
    if child := os.fork():
        return child
    try:
        try:
            errors, nothing = os.dup(2), os.open(os.devnull, os.O_RDWR)
            for fd in range(3):
                os.dup2(nothing, fd)  # what is wrong with the list says --there
            os.closerange(3, errors)  # the locks of the call
            os.closerange(errors + 1, 1024)
            able = takers(computers(), worktrees(["."])[1], None, memory)
            LINES = Path(tempfile.mkdtemp(prefix="there-", dir="/tmp"))
            free = [state["computer"]["name"] for state in ask(able) if not state["why"]]
            if free and ticket.exists():
                os.dup2(errors, 2)
                say(f"a place is free on {' and on '.join(free)}: stop this call and start it with `{PROG} --there <command>`, "
                    "unless it needs the git history, a secret or a service of this computer")
        finally:
            for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):  # a second one must not end this before the end
                signal.signal(signum, signal.SIG_IGN)
            hang_up()
    finally:
        os._exit(0)


def git(folder: Path | str, *arguments: str) -> str:
    """What git prints; nothing when it fails."""
    run = subprocess.run(["git", "-C", str(folder), *arguments], stdin=subprocess.DEVNULL, capture_output=True)
    return os.fsdecode(run.stdout) if run.returncode == 0 else ""


def owner_name(address: str) -> str:
    """owner/name of a repository, as they are written there. The whole address is never shown: it may hold a token."""
    found = re.fullmatch(r"(?:[\w+.-]+://[^/]+|[^/:]+:(?!//))/*(.+?)(?:\.git)?/*", address)
    return found.group(1) if found else ""


def origin(root: Path) -> str:
    return owner_name(git(root, "config", "--get", "remote.origin.url").strip())


def mark(root: Path) -> str:
    """Tells this worktree from others, also from the next one that is made in the same folder: by the time of a file that git
    writes only when it makes one. A clone without git's templates has none, and is another one each time."""
    own = Path(git(root, "rev-parse", "--absolute-git-dir").rstrip("\n"))
    made = [file.stat().st_mtime_ns for file in (own / "commondir", own / "description") if file.is_file()]
    return hashlib.sha256(os.fsencode(f"{HOST}:{root}:{made or secrets.token_hex()}")).hexdigest()[:16]


def places_in(roots: list[Path], repository: str) -> list[str]:
    """The folder of each worktree in a copy. They lie as they do here, for a command that reads ../library. Only the first one
    is called like its repository: here its name may be that of an issue, and a compile cache needs the same path each time.
    It keeps the name from here when it would be in the way of another one."""
    def is_in(place: str, other: str) -> bool:
        return f"{place}/".startswith(f"{other}/")

    base = os.path.commonpath([root.parent for root in roots])
    here, *others = (os.path.relpath(root, base) for root in roots)
    main = os.path.join(os.path.dirname(here), re.sub(r"[^\w.-]+|^\.+$", "-", repository.rpartition("/")[2]))
    if any(is_in(place, main) or is_in(main, place) for place in others if not is_in(place, here)):
        main = here
    return [main, *(main + place[len(here):] if is_in(place, here) else place for place in others)]


def texts(found: object, key: str = "") -> Iterator[tuple[str, str]]:
    """Each text in what a TOML or JSON file holds, and the name in front of it."""
    if isinstance(found, (dict, list)):
        for name, value in found.items() if isinstance(found, dict) else ((key, value) for value in found):
            yield from texts(value, name)
    elif isinstance(found, str):
        yield key, found


def named_in(manifest: Path) -> list[str]:
    """The packages that it names by path. One that cannot be read names none: it may be a template."""
    try:
        text = manifest.read_text(encoding="utf-8")
        if manifest.name.startswith("go."):  # there only a path starts with a dot or a slash
            return re.findall(r"""(?<![^\s"`])(?:\.{0,2}/[^\s"`]*|\.\.(?![^\s"`]))""", re.sub("//.*", "", text))
        if manifest.suffix == ".json":
            found = texts(json.loads(text)) if '"file:' in text or '"link:' in text else ()
            return [re.sub("^....:(//)?", "", value) for _, value in found if value.startswith(("file:", "link:"))]
        import tomllib  # here: over there Python may be too old for it
        found = tomllib.loads(text) if "path" in text else {}
        if manifest.name == "pyproject.toml":
            found = found["tool"]["uv"]["sources"]
        return [value for key, value in texts(found) if key == "path"]
    except (OSError, ValueError, LookupError, TypeError):
        return []


def checkout(path: str) -> Path | None:
    """The git worktree that it is in. Unlike git this leaves a link in the path as it is: the command goes through it."""
    return next((folder for folder in (Path(path), *Path(path).parents) if (folder / ".git").exists()), None)


def neighbours(root: Path, start: Path) -> Iterator[tuple[Path | None, str, str]]:
    """What the manifests of this worktree name by path and is there: the worktree that it is in, the path, and who names it, as
    seen from `start`. The logic gate uses this too."""
    names = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
                *(f":(glob)**/{name}" for name in MANIFESTS)).split("\0")
    for manifest in (root / name for name in names if name):
        for path in named_in(manifest):
            full = os.path.normpath(os.path.join(manifest.parent, path))
            if os.path.exists(full):
                if Path(full).is_relative_to(root):  # a link in there goes along as a link
                    full = os.path.realpath(full)
                yield checkout(full), path, f"{path}, which {os.path.relpath(manifest, start)} names,"


def worktrees(folders: list[str]) -> tuple[list[Path], list[str]]:
    """Those of these folders, and each other one that a manifest in them names by path. And the repository of each."""
    roots, repositories = [], []

    def add(top: Path | None, what: str) -> None:
        if top in roots:
            return
        repository = origin(top) if top and top.name else ""
        if not repository:
            raise Nowhere(f"{what} is in no git worktree whose remote `origin` is owner/name on a host")
        roots.append(top)
        repositories.append(repository)

    for folder in folders:
        add(Path(git(folder, "rev-parse", "--show-toplevel").rstrip("\n")), "this folder" if folder == "." else folder)
    for root in roots:  # it grows meanwhile
        for top, path, what in neighbours(root, roots[0]):
            if os.path.isabs(path):
                raise Nowhere(f"{what} is an absolute path")
            add(top, what)
    return roots, repositories


def to_send(roots: list[Path], big: bool, tell: bool) -> list[dict[str, int]]:
    """The files of each worktree as they are now, without what git ignores, and their sizes. Tells what stays here."""
    found, secret, others, largest = [], [], [], (0, "")
    for root in roots:
        files, folder = {}, "" if root == roots[0] else f"{os.path.relpath(root, roots[0])}/"
        found.append(files)
        tracked = set(git(root, "ls-files", "-z").split("\0"))
        for name in sorted(tracked.union(git(root, "ls-files", "-z", "--others", "--exclude-standard").split("\0")) - {""}):
            try:
                info = os.lstat(os.path.join(root, name))
            except OSError:  # git knows it and it is deleted here
                continue
            last = os.path.basename(name).lower()
            if stat.S_ISDIR(info.st_mode):
                if root / name not in roots:
                    others.append(folder + name)
            elif last not in EXAMPLES and any(fnmatch.fnmatchcase(last, pattern) for pattern in SECRET_NAMES) \
                    or last.endswith(".env") and name not in tracked:  # a committed deploy/stg.env holds settings only
                secret.append(folder + name)
            else:
                files[name] = info.st_size
                largest = max(largest, (info.st_size, folder + name))
    for what, names in (("never sent, for their names", secret), ("not sent, repositories of their own", others)):
        if names and tell:
            say(f"{what}: {', '.join(names[:8])}" + (f" and {len(names) - 8} more" if len(names) > 8 else ""))
    if not found[0]:
        raise Nowhere("git names no file of this worktree")
    total = sum(sum(files.values()) for files in found)
    if total > MOST and not big:
        say(f"{total / 1e6:.0f} MB to send, and more than {MOST / 1e6:.0f} go only with --big. The largest is {largest[1]}: "
            "what was built belongs into .gitignore")
        sys.exit(EXIT_WRONG)
    return found


@functools.lru_cache(maxsize=None)
def there_program() -> str:
    """The source of the program that runs over there."""
    import inspect
    return "\n\n".join((
        "from __future__ import annotations",
        "import fcntl, fnmatch, itertools, json, os, re, select, shutil, signal, subprocess, sys, time",
        "from pathlib import Path",
        f"PROG, JOB_LIMITS, WINDOWS, CGROUPS = {PROG!r}, {JOB_LIMITS!r}, False, Path({str(CGROUPS)!r})\n"
        f"SENT_ENV, QUEUE = {SENT_ENV!r}, {QUEUE!r}\n"
        f"EXIT_TIMEOUT, EXIT_LOST = {EXIT_TIMEOUT}, {EXIT_LOST}",
        *map(inspect.getsource, OVER_THERE),
        "os._exit(over_there())\n"))


def ssh(computer: dict, first: bool = False) -> list[str]:
    """All that goes to a computer takes the connection that the first question opened: on a slow line a login takes seconds.
    Where there is none, each one logs in by itself. An entry with a host key was made by `@PLUGIN@-cli computers`: then only
    that key counts, and the one that this command made for this computer logs in. Else the user's own settings of ssh do."""
    socket, own = LINES / hashlib.sha256(computer["name"].encode()).hexdigest()[:8], Path.home() / ".ssh" / KEY
    words = [*SSH, f"-oControlPath={socket}", f"-oControlMaster={'auto' if first else 'no'}"]
    if "port" in computer:
        words.append(f"-oPort={computer['port']}")
    if "host_key" in computer:
        known = socket.with_suffix(".known")
        if not known.exists():  # else another ssh may just read it
            known.write_text("".join(f"{KEY} {key}\n" for key in computer["host_key"]), encoding="ascii")
        words += [f"-oHostKeyAlias={KEY}", f"-oUserKnownHostsFile={known}", "-oStrictHostKeyChecking=yes"]
        if own.exists():
            words += ["-oIdentitiesOnly=yes", f"-oIdentityFile={own}"]
    return words


def hang_up() -> None:
    """Else each connection would stay open for a minute."""
    if not LINES.name:
        return
    for socket in LINES.glob("????????"):
        try:
            subprocess.run(["ssh", f"-oControlPath={socket}", "-Oexit", "x"], stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
    shutil.rmtree(LINES, ignore_errors=True)


def starts(program: str) -> str:
    """The command that runs this Python program. Any login shell reads it alike: between its quotes is no other one like
    them, and no backslash. Without exec, some would stay and keep the output open."""
    packed = base64.b64encode(zlib.compress(program.encode(), 9)).decode()
    start = f'import base64, zlib; exec(compile(zlib.decompress(base64.b64decode("{packed}")), "over there", "exec"))'
    return f"exec python3 -I -S -c '{start}'"


def over_ssh(computer: dict, first: bool = False) -> list[str]:
    return [*ssh(computer, first), computer["ssh"], starts(there_program())]


@functools.lru_cache(maxsize=None)
def say_once(text: str) -> None:
    """Who waits for a place hears the same answer every few seconds."""
    say(text)


# After some failed logins sshd closes every connection from that address for a while. When it does so before ssh here has
# written its first line, ssh prints nothing, and only its exit code tells.
CLOSED = "the connection was closed at once"


def ssh_says(code: int, text: bytes) -> str:
    """Why ssh did not get through."""
    return CLOSED if code == 255 and not text.strip() else last_line(text)


def last_line(text: bytes) -> str:
    return (text.decode("utf-8", "replace").strip().splitlines() or ["it does not say why"])[-1][:200]


def ask(asked: list[dict], wanted: dict | None = None, thorough: bool = False) -> list[dict]:
    """What look() says on each computer, all asked at once, and in `has` what copies() says of the best one. In `why` also that
    one did not answer."""
    until, lines, states = time.monotonic() + ASK, [], []
    try:
        for computer in asked:
            said = tempfile.TemporaryFile()  # not a pipe: the connection that stays open may keep it open, too
            line = subprocess.Popen(over_ssh(computer, first=True), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=said, start_new_session=True)
            line.said = said
            lines.append(line)
            try:
                line.stdin.write(json.dumps({"computer": computer, "wanted": wanted, "thorough": thorough}).encode() + b"\n")
                line.stdin.close()
            except OSError:  # it has ended already; why comes below
                pass
            line.stdin = None
        for computer, line in zip(asked, lines):
            state = {"computer": computer, "free": 0}
            try:
                out = line.communicate(timeout=max(0.1, until - time.monotonic()))[0]
                state.update(json.loads(out[out.rfind(b"\n", 0, -1) + 1:]))
                if state["host"] != computer["host"]:  # it would not know its own entry, and send jobs to itself
                    state["why"] = f"`hostname` prints {state['host']} there, and the list says {computer['host']}"
            except subprocess.TimeoutExpired:
                state["why"] = f"no answer in {ASK:.0f} s"
            except (ValueError, TypeError):  # TypeError: the login shell printed a number, and nothing else came
                line.said.seek(0)
                state["why"] = f"not reachable: {ssh_says(line.returncode, line.said.read())}"
            states.append(state)
    finally:
        for line in lines:
            if line.poll() is None:
                line.kill()
    return states


class Line:
    """The way to the program over there. One thread writes: what is told, and a sign of life in every pause."""

    def __init__(self, computer: dict, job: dict) -> None:
        self.words, self.mark, self.held = queue.SimpleQueue(), b"\0" + job["id"].encode(), b""
        self.ssh = subprocess.Popen(over_ssh(computer), stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
        self.tell(json.dumps({"computer": computer, "job": job}))
        threading.Thread(target=self.write, daemon=True).start()

    def tell(self, word: str | None) -> None:
        self.words.put(word)

    def write(self) -> None:
        word = ""
        while word is not None:
            try:
                word = self.words.get(timeout=BEAT)
            except queue.Empty:
                word = ""
            try:
                if word is None:
                    self.ssh.stdin.close()
                else:
                    data = f"{word}\n".encode()
                    while data:
                        data = data[os.write(self.ssh.stdin.fileno(), data):]
            except OSError:  # the line is gone, as whoever reads finds out
                return

    def answer(self) -> str:
        for line in iter(self.ssh.stdout.readline, b""):  # a login shell may print something of its own first
            if line.startswith((b"READY ", b"FULL ")):
                return line.decode().strip()
        return "FULL the line broke before the command ran"

    def pass_on(self) -> dict | None:
        """The output of the command as it comes, and then the note at its end; None when the line broke before."""
        while data := self.ssh.stdout.read1(65536):
            output, found, note = (self.held + data).partition(self.mark)
            self.held = b""
            if not found:  # the first part of the mark may be there
                part = next((n for n in range(len(self.mark) - 1, 0, -1) if output.endswith(self.mark[:n])), 0)
                output, self.held = output[:len(output) - part], output[len(output) - part:]
            try:
                sys.stdout.buffer.write(output)
                sys.stdout.buffer.flush()
            except BrokenPipeError:  # nobody reads it any more, as in `... | head`
                os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
                raise Interrupted(128 + signal.SIGPIPE) from None
            if found:
                note += self.ssh.stdout.readline() if b"\n" not in note else b""
                return json.loads(note) if note.endswith(b"\n") else None
        return None

    def end(self) -> None:
        self.tell(None)
        self.ssh.wait()  # so that all it says is out


def rsync(computer: dict, names: list[str] | dict[str, int], *arguments: str) -> subprocess.CompletedProcess:
    """It compares contents and passes on no times. So a file that is the same keeps its time, and another one gets that of its
    arrival: no build tool takes it for older than what was built before, whatever the clocks say. Without ./ in front it
    takes a name that starts with # for a comment, and without -s an old one lets a shell over there read the folder."""
    return subprocess.run(["rsync", "-lpzs", "--checksum", "--from0", "--files-from=-", "-e", " ".join(ssh(computer)),
                           *arguments], input=b"\0".join(os.fsencode(f"./{name}") for name in names), capture_output=True,
                          env={**os.environ, "LC_ALL": "C"}, start_new_session=True)


class Locked(NamedTuple):
    """A revision in a git repository that a Cargo.lock names."""
    repository: str  # owner/name
    revision: str
    source: Path  # the folder of cargo's cache here that has it; when none has, only a pattern for the one over there

    def __str__(self) -> str:
        return f"{self.repository} at {self.revision[:8]}"


def locked(roots: list[Path], files: list[dict[str, int]]) -> list[Locked]:
    """What the lock files among them name."""
    home, named, found = cargo_home(dict(os.environ)), set(), []
    for file in (root / name for root, names in zip(roots, files) for name in names if os.path.basename(name) == "Cargo.lock"):
        try:
            text = file.read_text(encoding="utf-8")
        except (OSError, ValueError):
            continue
        named.update((owner_name(address).lower(), revision) for address, revision in re.findall(LOCKED, text, re.M))
    for repository, revision in sorted(named):
        pattern = f"{repository.rpartition('/')[2]}-{'?' * 16}"
        here = [folder for folder in cached(home, pattern) if has_revision(folder, revision)]
        found += [Locked(repository, revision, folder) for folder in here or [Path(pattern)]]
    return found


def pack(one: Locked, into: Path) -> bool:
    """Writes the files of this revision as git packs them, without what was before it and without the address. The cache here
    is only read: `pack-objects` with the name of a file would write its first copy there."""
    into.mkdir(exist_ok=True)
    git = ["git", f"--git-dir={one.source}"]
    objects = subprocess.run([*git, "rev-list", "--objects", "--no-walk", one.revision], capture_output=True)
    packed = subprocess.run([*git, "pack-objects", "-q", "--stdout"], input=objects.stdout, capture_output=True)
    if objects.returncode or packed.returncode:
        return False
    file = into / f"pack-{packed.stdout[-20:].hex()}.pack"  # as git names it, by the checksum at its end
    file.write_bytes(packed.stdout)
    return subprocess.run([*git, "index-pack", str(file)], capture_output=True).returncode == 0


def send_locked(computer: dict, lacks: list[Locked], folder: str, big: bool) -> dict[str, str]:
    """Cargo has no login over there, so it gets what a Cargo.lock names from its cache here: only from repositories that the
    computer takes, and nothing else of the cache, where an address may hold a token. Returns why the others stay here."""
    stay, went, why = {}, [], ""
    with tempfile.TemporaryDirectory(prefix="there-") as new:
        for one in lacks:
            if not takes(computer, one.repository):
                stay[str(one)] = "its entry in the list does not take this repository"
            elif "?" in one.source.name:
                stay[str(one)] = "the cargo cache here does not have it either"
            elif not pack(one, Path(new, one.source.name)):
                stay[str(one)] = "git here cannot pack it"
            else:
                went.append(str(one))
        names = [str(path.relative_to(new)) for path in Path(new).glob("*/*") if path.suffix in (".pack", ".idx")]
        size = sum(os.path.getsize(os.path.join(new, name)) for name in names)
        if size > MOST and not big:
            why = f"{size / 1e6:.0f} MB go only with --big"
        elif names:
            copy = rsync(computer, names, f"{new}/", f"{computer['ssh']}:{folder}.cargo/")
            why = f"the copy failed: {last_line(copy.stderr)}" if copy.returncode else ""
    if why:
        stay.update(dict.fromkeys(went, why))
    elif went:
        say(f"sent to {computer['name']} for cargo, which has no login there: {', '.join(dict.fromkeys(went))}")
    return stay


def run_on(computer: dict, job: dict, roots: list[Path], files: list[dict[str, int]], big: bool) -> int | None:
    """The exit code, or None when the command did not run there."""
    name, wanted = computer["name"], locked(roots, files)
    job = {**job, "cargo": [(one.source.name, one.revision) for one in wanted]}
    line, running = Line(computer, job), False
    try:
        word, _, rest = line.answer().partition(" ")
        if word == "FULL":
            say_once(f"{name}: {rest}")
            return None
        state = json.loads(rest)
        folder, count, sent = f"{computer['folder']}/work/{job['name']}-{state['copy']}", sum(map(len, files)), [0, 0]
        if state["whose"] == "new":
            say(f"makes a new copy on {name}: {count} files, {sum(sum(names.values()) for names in files) / 1e6:.1f} MB")
        elif state["whose"] == "another":
            say(f"another worktree had the copy on {name}: of what was built there only the crates stay that cargo had loaded")
        stay, begun = send_locked(computer, [wanted[index] for index in state["lacks"]], folder, big), time.monotonic()
        for root, place, names in zip(roots, job["files"], files):
            for _ in range(5):
                copy = rsync(computer, names, "--delete-missing-args", "--stats", f"{root}/",
                             f"{computer['ssh']}:{folder}/{place}/")
                if copy.returncode != 24:  # 24: a file went away here meanwhile, and by the next try it goes there, too
                    break
            if copy.returncode:
                say(f"{name}: the copy failed: {last_line(copy.stderr)}")
                return None
            for index, text in enumerate(("files transferred", "Total bytes sent")):
                sent[index] += int(re.sub(r"\D", "", re.search(rf"{text}: ([\d,.]+)", copy.stdout.decode())[1]))
        beside = ", also of " * (len(roots) > 1) + ", ".join(os.path.relpath(root, roots[0]) for root in roots[1:])
        say(f"runs on {name}, place {state['place']} of {state['places']}; sent {sent[0]} of {count} files, "
            f"{sent[1] / 1e6:.2f} MB in {time.monotonic() - begun:.1f} s{beside}")
        running = True
        line.tell("GO")
        note = line.pass_on()
        running = False
        if not note:
            line.end()
            say(f"{name} was lost while the command ran; what still runs there ends by itself within {SILENCE / 60:.0f} "
                "minutes")
            return EXIT_LOST
        code = note["code"] if note["ran"] else None
        if job["results"]:
            if note["ran"] and not bring_back(computer, f"{folder}/{job['main']}/", roots[0], note["results"], big):
                code = code or EXIT_NO_RESULT
            line.tell("BYE")
        line.end()
        if note["lacks"]:
            lacks = dict.fromkeys(str(wanted[index]) for index in note["lacks"])
            what = ", ".join(f"{one} ({stay.get(one, 'it did not arrive')})" for one in lacks)
            so = "So" if code == 101 else "If the command needs it,"  # 101 is cargo's own; make and scripts hide it
            say(f"cargo on {name} lacks {what}, and has no login to load it. {so} --there is the cause: run the command here, "
                "without it")
        return code
    except Interrupted as stop:
        gone = not running
        if running:
            line.tell("STOP")
            try:
                gone = bool(line.pass_on())
                line.end()
            except Interrupted:  # the second one does not wait
                pass
        say("cancelled" + ("" if gone else f"; what still runs on {name} ends by itself within {SILENCE / 60:.0f} minutes"))
        return stop.code
    finally:
        line.tell(None)


def bring_back(computer: dict, folder: str, root: Path, sizes: dict[str, int | None], big: bool) -> bool:
    found, total = [name for name in sizes if sizes[name] is not None], sum(size or 0 for size in sizes.values())
    if total > MOST_BACK and not big:
        say(f"no result: {total / 1e6:.0f} MB, and more than {MOST_BACK / 1e6:.0f} come back only with --big")
        return False
    copy = rsync(computer, found, "-r", "--no-implied-dirs", f"{computer['ssh']}:{folder}", f"{root}/")
    if copy.returncode:
        say(f"no result: {last_line(copy.stderr)}")
    for name in sizes:
        if name not in found:
            say(f"no result: {name} is not there")
    return len(found) == len(sizes) and not copy.returncode


def there(command: list[str], name: str | None, wait: int, results: list[str], env: dict[str, str], big: bool,
          beside: list[str], memory: int | None) -> int:
    """The exit code. Raises Nowhere when the command ran on no other computer."""
    known, (roots, repositories) = computers(), worktrees([".", *beside])
    able, here = takers(known, repositories, name, memory), os.getcwd()
    results = [os.path.relpath(os.path.join(here, result), roots[0]) for result in results]
    if any(result.split("/")[0] in (".", "..") for result in results):
        say("-o names a file or a folder inside this worktree")
        sys.exit(EXIT_WRONG)
    places = places_in(roots, repositories[0])
    wanted = {"name": re.sub(r"[^\w.-]+", "-", repositories[0].lower()), "main": places[0],
              "marks": {place: mark(root) for place, root in zip(places, roots)}}
    job = {**wanted, "id": secrets.token_hex(8), "at": os.path.relpath(here, roots[0]), "command": command, "env": env,
           "results": results, "silence": SILENCE, "grace": env_int(GRACE_ENV, 10, 0)}
    until, first = time.monotonic() + wait, True
    while True:
        files = to_send(roots, big, first)
        job["files"] = {place: list(names) for place, names in zip(places, files)}
        states = ask(able, wanted)
        for state in states:
            if state["why"] and first:
                say(f"{state['computer']['name']}: {state['why']}")
        good = [state for state in states if not state["why"]]
        full = [state for state in good if state["cpu"] >= FULL]
        if full and not name and (free := free_here()):
            good = [state for state in good if state not in full]
            if not good:
                waited = " and ".join(f"{state['cpu']:.0f}% of the last minute on {state['computer']['name']}" for state in full)
                raise Nowhere(f"work waited for a processor {waited}, and {free}")
        # First where this worktree has a copy, so that a build has only to do what changed, then where its repository has one,
        # then the most free places.
        for state in sorted(good, key=lambda x: (-x["has"], -x["free"], x["cpu"])):
            code = run_on(state["computer"], job, roots, files, big)
            if code is not None:
                return code
        if time.monotonic() >= until:
            raise Nowhere("no other computer has a place")
        if first:
            say(f"waits up to {wait} s for a place there")
        first = False
        time.sleep(max(0.0, min(AGAIN, until - time.monotonic())))


def there_status() -> int:
    known = computers()
    others = [computer for computer in known if computer.get("on", True) and "ssh" in computer and computer["host"] != HOST]
    states = {state["computer"]["name"]: state for state in ask(others, thorough=True)}
    for computer in known:
        if "ssh" not in computer:
            print(f"{computer['name']}: takes no builds, it only sends them")
            continue
        state = states.get(computer["name"], {"why": "off in the list"})
        text = f"no: {state['why']}" if state["why"] else f"{state['free']} of {state['places']} places free"
        if computer["host"] == HOST:
            text = f"this computer, see {PROG} --status"
        unknown = [name for name in computer if name not in FIELDS]
        text += f"; fields it does not know: {', '.join(unknown)}" if unknown else ""
        if "memory_gb" in state:
            everything, builds, memory, disk = (f"{state[kind]:.0f}%" for kind in ("cpu_all", "cpu", "memory", "io"))
            counts = f" (the builds there {builds}, and that counts)" if builds != everything else ""
            text += (f"; {state['memory_gb']:.1f} GB of memory and {state['disk_gb']:.0f} GB of disk free; in the last minute "
                     f"its work waited {everything} for a processor{counts}, {memory} for memory, {disk} for the disk")
        print(f"{computer['name']}: {text}; takes {', '.join(computer['repositories'])}")
    return 0


def without_systemd_run(options: list[str], command: list[str]) -> str:
    """The same call, with --memory for the MemoryMax of a systemd-run in front of the command."""
    told, inner = run_options(command)
    limits = [value.partition("=")[2] for _, value in told if value.startswith("MemoryMax=")]
    try:
        memory_size(limits[-1])
    except (IndexError, ValueError):  # it has none, or a share of the memory
        limits = []
    memory = ["--memory", limits[-1]] if limits and not any(word.startswith("--memory") for word in options) else []
    return shlex.join([PROG, "--there", *memory, *options]) + " " + (shlex.join(inner) or "<command>")


def main_there(argv: list[str], memory: int | None = None) -> int:
    global LINES
    problem, given, options, command, wait = "", {}, [], [], 0
    try:
        options, command = getopt.getopt(argv, "o:e:", ["on=", "wait=", "with=", "memory=", "only-there", "big", "status"])
        given = dict(options)
        wait = int(given.get("--wait", 0))
        memory = memory_size(given["--memory"]) if "--memory" in given else memory
    except (getopt.GetoptError, ValueError) as error:
        problem = str(error)
    names, results, beside = ([value for option, value in options if option == wanted] for wanted in ("-e", "-o", "--with"))
    if not problem and not command and "--status" not in given:
        problem = "no command"
    for name in names:
        if name not in os.environ:
            problem = f"{name} is not set here"
    if problem:
        say(f"{problem}; `{PROG} --help` lists the options of --there")
        return EXIT_WRONG
    if is_systemd_run(command):
        say("systemd-run would take the command out of the memory limit over there. Instead: "
            + without_systemd_run(argv[:len(argv) - len(command)], command))
        return EXIT_WRONG
    if "run" in (told := gate_words(command)):
        say("the logic gate would have no git history over there; it goes there by itself. Instead: "
            + shlex.join([*command, *["--there"] * ("--there" not in told)]))
        return EXIT_WRONG
    if command and SENT_ENV in os.environ:
        say("another computer sent this job here, and it goes no further: it runs here")
        return main_run(command, memory, ELSEWHERE)
    before = {}
    for signum in {signal.SIGINT, signal.SIGTERM, getattr(signal, "SIGHUP", signal.SIGTERM)}:
        if signal.getsignal(signum) != signal.SIG_IGN:  # as under nohup
            before[signum] = signal.signal(signum, raise_interrupted)
    try:
        for program in ("git", "ssh", "rsync"):
            if WINDOWS or not shutil.which(program):
                raise Nowhere("Windows cannot use another computer" if WINDOWS else f"this computer has no {program}")
        LINES = Path(tempfile.mkdtemp(prefix="there-", dir="/tmp"))  # not in TMPDIR: the path of a socket has to be short
        if "--status" in given:
            return there_status()
        return there(command, given.get("--on"), wait, results, {name: os.environ[name] for name in names}, "--big" in given,
                     beside, memory)
    except Interrupted as stop:
        say("cancelled; the command did not run")
        return stop.code
    except Nowhere as error:
        why = str(error)
    finally:
        for signum, handler in before.items():
            signal.signal(signum, handler)
        hang_up()
    if "--status" in given:
        print(why)
        return 0
    if "--only-there" in given:
        say(f"{why}; the command did not run")
        return EXIT_TIMEOUT
    say(f"{why}: it runs here")
    return main_run(command, memory, ASKED)


def main(argv: list[str]) -> int:
    no_slot, memory = False, None
    while argv and (argv[0] == "--no-slot" or argv[0].partition("=")[0] == "--memory"):
        (word, equals, value), argv = argv[0].partition("="), argv[1:]
        if word == "--no-slot":
            no_slot = True
            continue
        if not equals:
            value, argv = "".join(argv[:1]), argv[1:]
        try:
            memory = memory_size(value)
        except ValueError as error:
            say(str(error))
            return EXIT_USAGE
    if argv[:1] == ["--"]:
        argv = argv[1:]
    elif no_slot:
        pass
    elif argv[:1] == ["--there"]:
        return main_there(argv[1:], memory)
    elif argv[:1] == ["--status"]:
        return main_status()
    elif argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    if not argv or argv[0].startswith("-"):
        say(f"usage: {PROG} [--no-slot | --there] [--memory <size>] <command> [args...]   or   {PROG} --status | --help")
        return EXIT_USAGE
    if memory and is_systemd_run(argv):
        say("systemd-run would take the command out of the limit that --memory sets: leave it out")
        return EXIT_USAGE
    return main_no_slot(argv, memory) if no_slot else main_run(argv, memory, ELSEWHERE)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
