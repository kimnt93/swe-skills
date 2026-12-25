#!/usr/bin/env python3
"""Free disk space: delete what a build or a download makes again and nobody uses. Everything else stays.

    python3 clean.py [folder ...]            report: what would go, how large it is, and why. Changes nothing.
    python3 clean.py --apply [folder ...]    delete it, and write a log.
    ssh <login> python3 - --apply < clean.py    the same on another computer; nothing has to be there but Python 3.9.

Looks for git worktrees and clones in the folders (default: your home folder without the hidden folders in it, and ~/.cache
without the stores of known tools).

What goes, and only when nothing uses it and it is older than --days:
  build output   in a worktree where no file was changed or read for that long, ignored by git, and with the mark of
                 its tool: a Rust target, node_modules, a Python environment, .next, Gradle and Expo output, the caches of
                 pytest, mypy and ruff, object files of make and CMake. Inside it only what the tool puts there goes.
                 Outside every worktree only a Rust target that cargo marked, where nothing was changed and none of its programs
                 was read for that long, in ~/.cache and in the folders that you name.
  test runs      there too: each run in a `pytest-of-<user>` folder where nothing was changed for that long.
  Docker         containers, counted from the time they stopped; images without a name or with a newer image of the same
                 repository; volumes without a name; networks of Compose; build cache.
  package caches what `uv cache prune` and `pnpm store prune` find unused.
What stays, whatever its age: every other file, a volume with a name, the newest image of each repository, whatever a
process, a container, a cron line, a service or a link from elsewhere uses, whatever --keep names, and whatever a check
fails for. No command of a repository is ever run.

When less than --min-free of a disk is free after the run, it lists the largest folders that stay.
Deletes nothing at all when more than --max-gb is due, when it cannot list what is in use, and on a member of a Docker
swarm. One run at a time, at the lowest priority.

Exit code: 0 all is well; 1 somebody has to look (the lines with PROBLEM say at what); 2 wrong use.
The log and the record of what was seen in use: ~/.local/state/disk-cleanup (--state).
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import datetime
import fnmatch
import json
import os
import pwd
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

DAY = 86400
GB = 10**9
TOOL_DIRS = ("/usr/local/bin", "/opt/homebrew/bin", "~/.local/bin", "~/.cargo/bin", "~/.local/share/pnpm")  # ssh has a short PATH
PATH_IN_TEXT = re.compile(r"/[^\s\0\"'`=:;,()<>|&]+")
RUNS = "test run of pytest"
MIXED = "pytest did not make everything in it"
DOCKER = "/var/lib/docker"
MOUNTS = "/proc/self/mountinfo"
CACHE_TAG = b"Signature: 8a477f597d28d172789f06886806bc55"  # https://bford.info/cachedir/
LOCKS = ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb")
PYTHON_LOCKS = ("uv.lock", "poetry.lock", "pdm.lock", "Pipfile.lock", "requirements*.txt", "requirements*.lock", "pylock*.toml")
OUTPUTS = {"node_modules", "target", ".venv", "venv", ".next"}  # not worth a look in a worktree that stays anyway
HISTORY = (".git", ".hg", ".svn", ".jj")
# in a cache folder: large, and no worktree of a person in them
STORES = {"uv", "pnpm", "pip", "npm", "yarn", "bun", "deno", "node", "node-gyp", "electron", "electron-builder", "typescript", "pypoetry",
          "pdm", "virtualenv", "pre-commit", "go-build", "goimports", "golangci-lint", "sccache", "ccache", "bazel", "Homebrew", "huggingface",
          "torch", "ms-playwright", "ms-playwright-go", "puppeteer", "selenium", "mozilla", "google-chrome", "chromium", "microsoft-edge",
          "BraveSoftware", "JetBrains", "fontconfig", "mesa_shader_cache", "thumbnails"}
MAKEFILES = {"Makefile", "makefile", "GNUmakefile"}

RUST = {"CACHEDIR.TAG", ".rustc_info.json", ".rustdoc_fingerprint.json", ".future-incompat-report.json", "doc", "package", "maturin",
        "wheels"}
PROFILE = {".fingerprint", "build", "deps", "examples", "incremental"}
CARGO_LOCK = re.compile(r"\.cargo-([a-z]+-)?lock")
CARGO_HASH = re.compile(r".+-[0-9a-f]{16}(\..*)?")
RUST_FILE = re.compile(CARGO_LOCK.pattern + r"|.*\.(d|rlib|rmeta|so|a|dylib|wasm|exe|dll|pdb|dwp)")
VENV_FILE = re.compile(r"bin/(activate|deactivate|python|pydoc|\U0001d70bthon)[^/]*|bin/Activate\.ps1"
                       r"|(.*/)?__pycache__/[^/]*\.(pyc|nbi|nbc)|lib/python3\.\d+t?/site-packages/_virtualenv\.(py|pth)")
NODE = {".bin", ".package-lock.json", ".modules.yaml", ".pnpm", ".pnpm-workspace-state.json", ".pnpm-workspace-state-v1.json",
        ".yarn-integrity", ".yarn-state.yml", ".cache", ".vite", ".vite-temp", ".bun"}
VENV = {"bin", "include", "lib64", "share", ".gitignore", ".lock", "CACHEDIR.TAG", "pyvenv.cfg"}
NEXT = {"BUILD_ID", "build", "cache", "dev", "diagnostics", "export", "lock", "node_modules", "package.json", "postcss.js", "server",
        "standalone", "static", "trace", "trace-build", "turbopack", "types"}
NEXT_FILE = re.compile(r".*(manifest|export-detail|export-marker|required-server-files|prefetch-hints)\.(js|json)"
                       r"|.*\.nft\.json|(postcss|transform)\.js(\.map)?")
GRADLE = {"classes", "generated", "intermediates", "kotlin", "libs", "outputs", "reports", "resources", "test-results", "tmp"}
EXPO = {"_expo", "assets", "assetmap.json", "metadata.json"}
CHECKERS = {".pytest_cache": r"v|README\.md", ".mypy_cache": r"\d+\.\d+|missing_stubs", ".ruff_cache": r"\d+\.\d+\.\d+"}
SWARM = "Docker is part of a swarm here: this computer runs services, and it is not for this script"
BUSY = re.compile(r"in use|is using|being used|active endpoints|dependent child|is running|no such|not found|conflict", re.I)


class Keep(Exception):
    """This one stays; the text says why."""


class Nothing(Exception):
    """Nothing at all may be deleted; the text says why."""


class Halt(Exception):
    """The run ends here: its time is over, or it was told to stop."""


def now() -> float:
    return time.time()


def inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def size(count: float) -> str:
    return f"{count / GB:.1f} GB" if count >= GB / 10 else f"{count / 10**6:.1f} MB"


def to_bytes(text: str) -> float:
    """Docker's '1.355GB (27%)' as bytes."""
    found = re.match(r"([\d.]+)\s*([kKMGTP]?)i?B", text or "")
    if not found:
        raise Nothing(f"a size of docker cannot be read: {text!r}")
    return float(found[1]) * 1000 ** "_KMGTP".index(found[2].upper() or "_")


def when(text: str) -> float:
    """A time of docker (RFC 3339, or Go's '2026-12-01 02:25:52.88 +0000 UTC') as seconds; 0 for 'never'."""
    found = re.match(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)(?:\.\d+)?\s*(Z|[+-]\d\d:?\d\d)", text or "")
    if not found:
        raise Nothing(f"a time of docker cannot be read: {text!r}")
    if found[1].startswith("0001"):
        return 0
    zone = "+0000" if found[3] == "Z" else found[3].replace(":", "")
    return datetime.datetime.strptime(f"{found[1]} {found[2]} {zone}", "%Y-%m-%d %H:%M:%S %z").timestamp()


def read(path: str, count: int = 4096) -> bytes:
    """The start of a regular file, b'' for anything else. Leaves the date of the last reading alone where it can."""
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return b""
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        try:
            handle = os.open(path, flags | getattr(os, "O_NOATIME", 0))
        except PermissionError:  # only the owner of a file may ask for that
            handle = os.open(path, flags)
        with open(handle, "rb") as file:
            return file.read(count)
    except OSError:
        return b""


def table(path: str) -> dict:
    """The JSON object in a file, or {}."""
    try:
        found = json.loads(read(path, 1 << 26))
        return found if isinstance(found, dict) else {}
    except ValueError:
        return {}


def tool(name: str) -> str | None:
    return shutil.which(name) or shutil.which(name, path=os.pathsep.join(os.path.expanduser(folder) for folder in TOOL_DIRS))


def run(command: list[str], timeout: float = 600, text: str | None = None, **variables: str) -> subprocess.CompletedProcess:
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    environment.update(variables, LC_ALL="C")
    return subprocess.run(command, capture_output=True, input=text or "", text=True, errors="surrogateescape", timeout=timeout,
                          env=environment, cwd="/")


# --- what is in use ---------------------------------------------------------------------------------------------------

class Uses:
    """Every path that a process, a container, a cron line, a service or a command on the PATH names."""

    def __init__(self, docker: Docker | None):
        self.home = os.path.expanduser("~")
        self.paths: set[str] = set()  # with every folder above, so `folder in paths` means: something in it is used
        self.mounts: dict[str, str] = {}
        self.taken = now()
        self.named: set[str] = set()
        if os.path.isdir("/proc/self/fd"):
            self.by_proc()
        else:
            self.by_lsof()
        self.by_text()
        for container in docker.containers if docker else ():
            for mount in container.get("Mounts") or []:
                source = mount.get("Source") or ""
                if mount.get("Type") == "bind" and not (source == "/" and not mount.get("RW")):  # a monitor sees "/" and uses none of it
                    self.add(source)
                    self.mounts[source.rstrip("/")] = str(container.get("Name", "")).lstrip("/")

    def add(self, path: str) -> None:
        path = os.path.normpath(path.removesuffix(" (deleted)"))
        while path not in self.paths and path not in ("/", "."):
            self.paths.add(path)
            path = os.path.dirname(path)

    def text(self, text: str) -> None:
        for short in ("${HOME}", "$HOME", "%h"):
            text = text.replace(short, self.home)
        for path in set(PATH_IN_TEXT.findall(re.sub(r"(?<![\w/])~(?=/)", self.home, text))) - self.named:
            self.named.add(path)
            self.add(path)
            self.add(os.path.realpath(path))

    def by_proc(self) -> None:
        mine, pid, seen = set(), os.getpid(), 0
        with contextlib.suppress(OSError):  # this script and the shells that started it name our folders on their command lines
            while pid > 1:
                mine.add(pid)
                pid = int(Path(f"/proc/{pid}/stat").read_text(errors="replace").rpartition(")")[2].split()[1])
        self.by_mounts()
        for pid in filter(str.isdigit, os.listdir("/proc")):
            folder = f"/proc/{pid}"
            for link in ("cwd", "exe", "root"):
                with contextlib.suppress(OSError):  # it ended, or it is another user's: then only its command line is seen
                    self.add(os.readlink(f"{folder}/{link}"))
                    seen += int(pid) == os.getpid()
            with contextlib.suppress(OSError):
                for handle in os.listdir(f"{folder}/fd"):
                    with contextlib.suppress(OSError):
                        target = os.readlink(f"{folder}/fd/{handle}")
                        if target.startswith("/"):
                            self.add(target)
            with contextlib.suppress(OSError):
                for line in Path(f"{folder}/maps").read_text(errors="replace").splitlines():
                    part = line.split(None, 5)
                    if len(part) == 6 and part[5].startswith("/"):
                        self.add(part[5])
            for name in ("cmdline", "environ"):
                if int(pid) not in mine:
                    with contextlib.suppress(OSError):
                        self.text(Path(f"{folder}/{name}").read_bytes().decode("utf-8", "replace"))
        if not seen:
            raise Nothing("the list of processes cannot be read")

    def by_mounts(self) -> None:
        """Whatever is mounted, also from the same disk (`mount --bind`), where no number of a device tells it."""
        if os.path.exists(MOUNTS):  # a blank in a path is written as \040 there
            for line in Path(MOUNTS).read_text(errors="surrogateescape").splitlines():
                self.add(re.sub(r"\\([0-7]{3})", lambda code: chr(int(code[1], 8)), line.split()[4]))

    def by_lsof(self) -> None:
        """macOS has no /proc. lsof ends with 1 as soon as it may not see one of the processes."""
        command = tool("lsof")
        listed = run([command, "-nP", "-Fpn"]).stdout if command else ""
        for line in listed.splitlines():
            if line.startswith("n/"):
                self.add(line[1:])
        if f"p{os.getpid()}\n" not in listed:
            raise Nothing("the list of open files cannot be read: lsof is missing or does not answer")
        self.text(run(["ps", "-axo", "command="]).stdout.replace(" ".join(sys.argv[1:]) or "\0", " "))

    def by_text(self) -> None:
        with contextlib.suppress(FileNotFoundError):
            jobs = run(["crontab", "-l"])
            if jobs.returncode and not re.search("no crontab|not allowed", jobs.stderr):
                raise Nothing(f"the crontab cannot be read: {jobs.stderr.strip()[:200]}")
            self.text(jobs.stdout)
        services = ("/etc/cron.d", "/etc/systemd/system", "~/.config/systemd/user", "/Library/LaunchDaemons", "~/Library/LaunchAgents")
        programs = ("~/.local/bin", "~/bin", "/usr/local/bin")  # a small script there may start one of an environment
        for folder in (*services, *programs):
            for file in Path(os.path.expanduser(folder)).glob("*" if folder in programs else "**/*"):
                if file.is_symlink():
                    self.add(os.path.realpath(file))
                else:
                    self.text(read(str(file), 8192).decode("utf-8", "replace"))
        self.text(read("/etc/crontab", 1 << 16).decode("utf-8", "replace"))

    def why(self, folder: str) -> str:
        """Why this folder counts as used, or ''."""
        if folder in self.paths:
            return "in use"
        for source, name in self.mounts.items():
            if inside(folder, source):
                return f"the container {name} mounts {source or '/'}"
        return ""


# --- build output -----------------------------------------------------------------------------------------------------

class Output:
    """One folder of build output: `parts` are the entries in it that the tool makes, `last` is its mark, deleted at the end."""

    def __init__(self, kind: str, path: str, parts: set[str], last: str = ""):
        self.kind, self.path, self.last = kind, path, last
        self.marks = {part for part in parts if part in (last, ".rustc_info.json") or part.endswith(".fingerprint")}
        self.parts = sorted(parts, key=lambda part: (part == last, part in self.marks, part))  # half deleted, it is still known
        self.found: list[tuple[str, list, list]] = []  # part, its files (path, inode, date), its folders
        self.stays: dict[str, str] = {}
        self.bytes = 0
        self.listed: set[str] | None = None

    def odd(self, path: str, folder: bool) -> bool:
        """Did somebody put this into a part of the output? As far as the names or the lists of the tool tell it."""
        if self.kind == "Rust target":
            place = re.fullmatch(r"(?:[^/]+/){1,2}?(\.fingerprint|build|deps|examples|incremental)/([^/]+)(/[^/]+)?", path)
            if not place or place[1] == "incremental" and place[3]:
                return False
            hashed = CARGO_HASH.fullmatch(place[2])
            if place[1] in ("deps", "examples"):
                return not (place[3] or hashed or folder and re.fullmatch(r".*\.dSYM|rmeta\w+|rustc\w+", place[2])
                            or not folder and rust_file(f"{self.path}/{path}"))
            if place[1] == "incremental":
                return not (folder and re.fullmatch(r".+-[0-9a-z]+", place[2]))
            return not hashed and not (folder and re.fullmatch(r"/[0-9a-f]{16}", place[3] or "/" + "0" * 16))  # newer: build/<package>/<hash>
        if self.kind == "Python environment" and not folder:
            if self.listed is None:
                self.listed = installed(self.path)
            return path not in self.listed and path not in VENV and not VENV_FILE.fullmatch(path)
        return False


def installed(folder: str) -> set[str]:
    """Every file that the packages of a Python environment brought: each has a list of its own."""
    found = set()
    for record in Path(folder).glob("lib/python3*/site-packages/*.dist-info/RECORD"):
        place = record.parents[1]
        with open(record, encoding="utf-8", errors="surrogateescape", newline="") as lines:
            found |= {os.path.relpath(os.path.join(place, row[0]), folder) for row in csv.reader(lines) if row}
    return found


def rust_file(path: str) -> bool:
    return os.path.isfile(path) and bool(RUST_FILE.fullmatch(os.path.basename(path)) or read(path, 4) in (
        b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"))


def rust_parts(folder: str, names: set[str]) -> set[str]:
    """The entries of a target folder that cargo makes: the known names, and in each profile the files of a build."""
    parts = names & RUST
    if "tmp" in names and not os.path.islink(f"{folder}/tmp") and not os.listdir(f"{folder}/tmp"):  # tests may write there
        parts.add("tmp")

    def profile(path: str) -> set[str] | None:
        inner = set(os.listdir(path))
        if ".fingerprint" not in inner:
            return None
        return {name for name in inner if name in PROFILE or rust_file(f"{path}/{name}")}

    for name in names - parts:
        path = f"{folder}/{name}"
        if CARGO_LOCK.fullmatch(name) and os.path.isfile(path):
            parts.add(name)
        elif os.path.isdir(path) and not os.path.islink(path):
            made = profile(path)
            if made is not None:
                parts |= {f"{name}/{part}" for part in made}
                continue
            for below in os.listdir(path):  # <target triple>/release
                if os.path.isdir(f"{path}/{below}") and not os.path.islink(f"{path}/{below}"):
                    parts |= {f"{name}/{below}/{part}" for part in profile(f"{path}/{below}") or ()}
    return parts


def node_parts(folder: str, names: set[str]) -> set[str]:
    listed = table(f"{folder}/.package-lock.json").get("packages")  # npm writes down what it put there

    def package(path: str) -> bool:
        if listed and f"node_modules{path[len(folder):]}" not in listed:
            return False
        return os.path.islink(path) or os.path.isfile(f"{path}/package.json")

    parts = names & NODE
    for name in names - NODE:
        path = f"{folder}/{name}"
        if name.startswith("@") and os.path.isdir(path) and not os.path.islink(path):
            parts |= {f"{name}/{below}" for below in os.listdir(path) if package(f"{path}/{below}")}
        elif package(path):
            parts.add(name)
    return parts


def marked_target(folder: str, names: set[str]) -> Output | None:
    """A Rust target that proves itself, with no worktree around it: what cargo knows of the compiler, and a second mark.
    cargo writes no tag where another tool made the folder first, such as maturin."""
    if ".rustc_info.json" not in names or "rustc_fingerprint" not in table(f"{folder}/.rustc_info.json"):
        return None
    tag, parts = read(f"{folder}/CACHEDIR.TAG") if "CACHEDIR.TAG" in names else b"", rust_parts(folder, names)
    tagged = tag.startswith(CACHE_TAG) and b"created by cargo" in tag
    if not tagged and not any(part.endswith("/.fingerprint") for part in parts):
        return None
    return Output("Rust target", folder, parts, "CACHEDIR.TAG" if tagged else ".rustc_info.json")


def recognise(folder: str, names: set[str], root: str) -> Output | None:
    """The build output that this folder is, or None. A name proves nothing: the tool's own files have to be there."""
    base, above = os.path.basename(folder), os.path.dirname(folder)
    tag = read(f"{folder}/CACHEDIR.TAG") if "CACHEDIR.TAG" in names else b""
    tag = tag if tag.startswith(CACHE_TAG) else b""

    def higher(patterns: tuple[str, ...]) -> bool:
        """Is one of these beside the folder, or further up in the worktree?"""
        place = above
        while inside(place, root):
            if any(True for pattern in patterns for _ in Path(place).glob(pattern)):
                return True
            place = os.path.dirname(place)
        return False

    if b"created by cargo" in tag or ".rustc_info.json" in names and "rustc_fingerprint" in table(f"{folder}/.rustc_info.json"):
        return Output("Rust target", folder, rust_parts(folder, names), "CACHEDIR.TAG" if tag else ".rustc_info.json")
    if base == "node_modules":
        if table(f"{above}/package.json") and higher(LOCKS):
            return Output("node_modules", folder, node_parts(folder, names))
    elif "pyvenv.cfg" in names:
        settings = read(f"{folder}/pyvenv.cfg")
        pinned = any(True for pattern in PYTHON_LOCKS for _ in Path(above).glob(pattern))
        if pinned and re.search(rb"^home *= */", settings, re.M) and re.search(rb"^version(_info)? *= *3", settings, re.M):
            library = os.path.isdir(f"{folder}/lib") and all(re.fullmatch(r"python3\.\d+t?", name) for name in os.listdir(f"{folder}/lib"))
            return Output("Python environment", folder, names & VENV | ({"lib"} if library else set()), "pyvenv.cfg")
    elif base == ".next":
        package = table(f"{above}/package.json")
        wanted = any("next" in (package.get(key) or {}) for key in ("dependencies", "devDependencies"))
        if wanted and names & {"build-manifest.json", "BUILD_ID", "dev"}:
            return Output("Next.js output", folder, {name for name in names if name in NEXT or NEXT_FILE.fullmatch(name)})
    elif base == "build" and (os.path.isfile(f"{above}/build.gradle") or os.path.isfile(f"{above}/build.gradle.kts")):
        if higher((".gradle/buildOutputCleanup/cache.properties",)):  # Gradle writes it in the folder it was started in
            return Output("Gradle output", folder, names & GRADLE)
    elif "_expo" in names and "expo" in (table(f"{above}/package.json").get("dependencies") or {}):
        return Output("Expo output", folder, names & EXPO, "_expo")
    elif base in CHECKERS and tag:
        known = re.compile(CHECKERS[base] + r"|\.gitignore|CACHEDIR\.TAG")
        return Output(f"cache of {base[1:].partition('_')[0]}", folder, {name for name in names if known.fullmatch(name)}, "CACHEDIR.TAG")
    return None


def is_object(path: str) -> bool:
    """Does the file start as the object file of a compiler does (ELF or Mach-O, not a finished program or library)?"""
    start = read(path, 20)
    if start[:4] == b"\x7fELF":
        return start[16:18] in (b"\1\0", b"\0\1")
    return start[:4] == b"\xcf\xfa\xed\xfe" and start[12:16] == b"\1\0\0\0"


def is_pytest(folder: str) -> bool:
    """`pytest-of-<user>` as pytest makes it: named after its owner, and open to nobody else."""
    if not os.path.basename(folder).startswith("pytest-of-"):
        return False
    try:
        status = os.lstat(folder)
        owner = pwd.getpwuid(status.st_uid).pw_name
    except (OSError, KeyError):
        return False
    return stat.S_ISDIR(status.st_mode) and stat.S_IMODE(status.st_mode) == 0o700 and os.path.basename(folder) == f"pytest-of-{owner}"


class Tree:
    """A git worktree or clone."""

    def __init__(self, path: str, limit: float):
        self.path, self.limit, self.why = path, limit, ""
        self.outputs: list[Output] = []
        self.objects: list[str] = []
        self.cmake: list[str] = []
        self.makes = False
        own = f"{path}/.git"
        pointer = re.match(r"gitdir: *(.+)", read(own).decode("utf-8", "surrogateescape"))
        self.submodule = bool(pointer and "/modules/" in pointer[1])
        store = os.path.join(path, pointer[1].strip()) if pointer else own  # it may be written relative to the worktree
        for name in ("HEAD", "index", "logs/HEAD"):
            with contextlib.suppress(OSError):
                self.see(os.lstat(f"{store}/{name}"), f"{store}/{name}", reading=False)

    def see(self, status: os.stat_result, path: str, reading: bool = True) -> None:
        """A file that was changed or read lately keeps the whole worktree. With several links, another folder may have done it."""
        alone = status.st_nlink == 1
        if max(status.st_mtime, status.st_ctime if alone else 0) > self.limit:
            self.why = self.why or f"changed in the last days: {os.path.relpath(path, self.path)}"
        elif reading and alone and status.st_atime > self.limit and not path.endswith("/.gitignore"):  # every `git status` reads those
            self.why = self.why or f"read in the last days: {os.path.relpath(path, self.path)}"


class Loose(Tree):
    """A Rust target outside every worktree. A change in it counts, and the reading of a program: somebody may only run it."""

    def __init__(self, path: str, limit: float):
        self.path, self.limit, self.why = path, limit, ""
        self.outputs, self.objects, self.cmake, self.makes = [], [], [], False

    def see(self, status: os.stat_result, path: str, reading: bool = True) -> None:
        super().see(status, path, reading=False)
        folder = os.path.dirname(path).removesuffix("/examples")
        if status.st_atime > self.limit and stat.S_ISREG(status.st_mode) and status.st_mode & 0o111 and any(
                f"{output.path}/{mark}" == f"{folder}/.fingerprint" for output in self.outputs for mark in output.marks):
            self.why = self.why or f"a program was run or read in the last days: {os.path.relpath(path, self.path)}"


class TestRun(Loose):
    """One `pytest-<number>`, or the whole `pytest-of-<user>` when something else is in it. Only a change in it counts."""

    def __init__(self, path: str, limit: float, around: Tree | None):
        super().__init__(path, limit)
        self.around = around  # the worktree that it lies in

    def see(self, status: os.stat_result, path: str, reading: bool = True) -> None:
        if status.st_mtime > self.limit or status.st_nlink == 1 and status.st_ctime > self.limit:
            self.why = self.why or f"a test run of the last days: {os.path.relpath(path, self.path)}"


def cache_folder() -> str:
    named = os.environ.get("XDG_CACHE_HOME", "")
    return os.path.realpath(named if named.startswith("/") else os.path.expanduser("~/.cache"))


class Builds:
    def __init__(self, loose: set[str], days: float, keep: list[str], uses: Uses):
        self.loose, self.limit, self.keep, self.uses = loose, now() - days * DAY, keep, uses
        self.linked: dict[str, str] = {}  # a path that a link from another place leads into -> that link
        self.targets: dict[str, str] = {}  # the path itself that such a link names -> that link
        self.inodes: dict[tuple[int, int], int] = {}  # links to a file that are not deleted yet

    def kept(self, path: str) -> bool:
        """On the keep list: the path or a folder around it, by its whole path or by a name in it."""
        return any(inside(path, name) or fnmatch.fnmatchcase(f"{path}/", f"{name if name[:1] == '/' else f'*/{name}'}/*") for name in self.keep)

    def walk(self, top: str, alone: bool = False, loose: bool = False) -> list[Tree]:
        """Every worktree below a folder, with the build output in it. `alone`: only the one that this folder is.
        `loose`: it may also be a Rust target outside every worktree, as in the folders of `self.loose`."""
        trees: list[Tree] = []
        home, cache, device = os.path.realpath(os.path.expanduser("~")), cache_folder(), os.lstat(top).st_dev

        def outside(folder: str) -> bool:
            return not any(os.path.lexists(f"{above}/{name}") for above in Path(folder).parents for name in HISTORY)

        todo: list[tuple[str, Tree | None, bool]] = [(top, None, loose and outside(top))]  # the last one: look for build output here?
        while todo:
            folder, tree, collect = todo.pop()
            try:
                with os.scandir(folder) as found:
                    entries = list(found)
            except OSError:
                if tree:
                    tree.why = tree.why or f"cannot be read: {folder}"
                continue
            names = {entry.name for entry in entries}
            if is_pytest(folder):  # copies and clones made by tests: nothing to look for in them
                if tree:
                    for path in [entry.path for entry in entries]:
                        with contextlib.suppress(OSError):
                            tree.see(os.lstat(path), path, reading=False)  # who runs tests in a worktree works in it
                if any(inside(folder, place) for place in self.loose) and (tree or outside(folder)):
                    trees += self.runs(folder, entries, tree)
                continue
            if ".git" in names:
                inner = Tree(folder, self.limit)
                if inner.submodule and tree:
                    collect = False  # it belongs to the worktree around it, which cannot be asked about its files
                elif alone and tree:
                    continue
                else:
                    tree, collect = inner, True
                    tree.why = tree.why or self.uses.why(folder)
                    trees.append(tree)
            if tree is None:
                collect = (collect or folder in self.loose and outside(folder)) and names.isdisjoint(HISTORY)
                target = None
                with contextlib.suppress(OSError):
                    target = marked_target(folder, names) if collect else None
                if target:
                    trees.append(Loose(folder, self.limit))
                    trees[-1].why = self.uses.why(folder)
                    trees[-1].outputs.append(target)
                    continue
                if folder != top and inside(folder, cache) and "CACHEDIR.TAG" in names:
                    continue  # the store or the environment of a tool
            live = tree is not None and not tree.why
            try:
                output = recognise(folder, names, tree.path) if live and collect and tree.path != folder else None
            except OSError as error:
                tree.why = f"cannot be read: {error.filename}"
                continue
            if output:
                tree.outputs.append(output)
                continue
            if live and "CMakeCache.txt" in names and b"CMAKE_HOME_DIRECTORY:INTERNAL=" in read(f"{folder}/CMakeCache.txt", 1 << 20):
                tree.cmake.append(folder)
            if live and names & MAKEFILES:
                tree.makes = True
            for entry in entries:
                try:
                    if entry.is_symlink():
                        self.link(entry.path, tree)
                    elif entry.is_dir():
                        hidden = folder == home and entry.name.startswith(".")  # programs of the user are installed there
                        spare = entry.name in OUTPUTS if tree and not live else not tree and (
                            entry.name == "node_modules" or entry.name in STORES and (folder == cache or os.path.basename(folder) == ".cache"))
                        if entry.name != ".git" and not hidden and not spare and entry.stat(follow_symlinks=False).st_dev == device:
                            todo.append((entry.path, tree, collect))
                    elif live:
                        tree.see(entry.stat(follow_symlinks=False), entry.path)
                        if collect and entry.name.endswith(".o"):
                            tree.objects.append(entry.path)
                except OSError:
                    if tree:
                        tree.why = tree.why or f"cannot be read: {entry.path}"
        return trees

    def runs(self, folder: str, entries: list[os.DirEntry], around: Tree | None) -> list[Tree]:
        """Each run in a `pytest-of-<user>`. pytest itself deletes all but the last three, so none is meant to stay."""
        found, other = [], []
        for entry in entries:
            if re.fullmatch(r"pytest-\d+", entry.name) and entry.is_dir(follow_symlinks=False):
                tree = TestRun(entry.path, self.limit, around)
                tree.why = self.uses.why(entry.path)
                tree.outputs.append(Output(RUNS, folder, {entry.name}))
                found.append(tree)
            elif entry.name != "pytest-current" or not entry.is_symlink():
                other.append(entry.name)
        if other:
            whole = TestRun(folder, self.limit, around)
            whole.why = f"{MIXED}: {', '.join(sorted(other)[:3])}"
            return [whole]
        return found

    def again(self, tree: Tree) -> Tree | None:
        """The same thing, looked at once more."""
        try:
            if isinstance(tree, TestRun):
                folder = os.path.dirname(tree.path)
                with os.scandir(folder) as entries:
                    found = self.runs(folder, list(entries), tree.around) if is_pytest(folder) else []
            else:
                found = self.walk(tree.path, alone=True, loose=isinstance(tree, Loose))
        except OSError:
            return None
        return next((one for one in found if one.path == tree.path), None)

    def link(self, link: str, tree: Tree | None) -> None:
        target = os.path.realpath(link)
        if not (tree and inside(target, tree.path)):
            self.targets[target] = link
            while target != "/" and target not in self.linked:
                self.linked[target] = link
                target = os.path.dirname(target)

    def judge(self, tree: Tree) -> None:
        """Leave in the worktree's outputs only what may go."""
        if tree.why or not (tree.outputs or tree.objects):
            return
        if self.kept(tree.path):
            tree.why = "on the keep list"
            return
        try:
            self.add_objects(tree)
            paths = [output.path for output in tree.outputs if output.kind != "object files"]
            asked = tree.around if isinstance(tree, TestRun) else None if isinstance(tree, Loose) else tree
            ignored = self.git(asked, "check-ignore", "-z", "--stdin", text="\0".join(paths)) if paths and asked else set(paths)
        except Keep as error:
            tree.why = str(error)
            return
        if isinstance(tree, TestRun) and not ignored:
            tree.why = "test runs in a worktree, and git does not ignore them"
        for output in tree.outputs if not tree.why else ():
            if output.kind != "object files":
                self.scan(tree, output, ignored)
            if tree.why:
                return
        tree.outputs = [output for output in tree.outputs if output.found or output.stays]

    def git(self, tree: Tree, *command: str, text: str = "") -> set[str]:
        """Ask git, with nothing of the repository's own settings that could start a program."""
        call = ["git", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", "-C", tree.path]
        try:
            top = run([*call, "rev-parse", "--show-toplevel"], GIT_OPTIONAL_LOCKS="0")
            answer = run([*call, *command], text=text, GIT_OPTIONAL_LOCKS="0")
        except (OSError, subprocess.SubprocessError) as error:
            raise Keep(f"git cannot be asked: {error}") from None
        if top.returncode or os.path.realpath(top.stdout.rstrip("\n")) != os.path.realpath(tree.path) or answer.returncode > 1 or answer.stderr:
            raise Keep(f"git cannot be asked: {(top.stderr or answer.stderr).strip()[:200]}")
        return set(filter(None, answer.stdout.split("\0")))

    def add_objects(self, tree: Tree) -> None:
        """Object files that git ignores: those of CMake, and of make where a source with the same name is in git."""
        mine = [path for path in tree.objects if any(inside(path, folder) and "/CMakeFiles/" in path[len(folder):] for folder in tree.cmake)]
        others = [path for path in tree.objects if path not in set(mine)] if tree.makes else []
        if others:
            sources = {os.path.splitext(os.path.basename(path))[0] for path in self.git(tree, "ls-files", "-z")
                       if path.endswith((".c", ".cc", ".cpp", ".cxx", ".s", ".S", ".m", ".mm", ".f", ".f90"))}
            mine += [path for path in others if os.path.splitext(os.path.basename(path))[0] in sources]
        mine = [path for path in mine if path not in self.linked and is_object(path)]
        if mine:
            output = Output("object files", tree.path, set())
            for path in sorted(self.git(tree, "check-ignore", "-z", "--stdin", text="\0".join(mine))):
                status = os.lstat(path)
                if status.st_uid == os.getuid() and not self.kept(path):
                    output.found.append((os.path.relpath(path, tree.path), [(path, status.st_ino, status.st_mtime_ns)], []))
                    self.count(output, status)
            tree.outputs.append(output)

    def count(self, output: Output, status: os.stat_result) -> None:
        """Space comes back only when the last link to a file goes."""
        key = (status.st_dev, status.st_ino)
        self.inodes[key] = self.inodes.get(key, status.st_nlink) - 1
        if self.inodes[key] == 0:
            output.bytes += status.st_blocks * 512

    def scan(self, tree: Tree, output: Output, ignored: set[str]) -> None:
        """Read every entry of the output: its dates count for the worktree, and a part with anything odd in it stays."""
        try:
            device = os.lstat(output.path).st_dev
            made = {"/".join(part.split("/")[:depth]) for part in output.parts for depth in range(1, 4)}
            rest = [os.path.join(place, name) for place in {os.path.dirname(part) for part in output.parts} | {""}
                    for name in os.listdir(os.path.join(output.path, place)) if os.path.join(place, name) not in made]
            rest = [] if output.kind == RUNS else rest  # the runs beside it, each looked at by itself
        except OSError as error:
            tree.why = f"cannot be read: {error.filename}"
            return
        whole = "" if output.path in ignored else "git does not ignore it, or has a file of it"
        for part in [*sorted(rest), *output.parts]:
            top, files, folders, why, odd = f"{output.path}/{part}", [], [], whole, ""
            if self.kept(top) or any(inside(name, top) for name in self.keep):
                why = "on the keep list"
            counted, todo = [], [top]
            while todo:
                path = todo.pop()
                try:
                    status = os.lstat(path)
                    if not odd and part not in rest and output.odd(path[len(output.path) + 1:], stat.S_ISDIR(status.st_mode)):
                        odd = f"the tool did not make {path[len(output.path) + 1:]}"
                    if stat.S_ISDIR(status.st_mode):
                        folders.append(path)
                        if status.st_dev != device:
                            why = why or "another disk is mounted in it"
                            continue
                        with os.scandir(path) as found:
                            inner = [entry.name for entry in found]
                        if output.kind == RUNS:
                            tree.see(status, path)  # a run may have made nothing but folders
                        elif {".hg", ".svn", ".jj"} & set(inner) or {"HEAD", "objects", "refs"} <= set(inner) or ".git" in inner:
                            why = why or "a repository is in it"
                        todo += [f"{path}/{name}" for name in inner]
                    else:
                        tree.see(status, path)
                        files.append((path, status.st_ino, status.st_mtime_ns))
                        counted.append(status)
                        plain = stat.S_ISREG(status.st_mode) or stat.S_ISLNK(status.st_mode)
                        if not plain and not (output.kind == RUNS and (stat.S_ISSOCK(status.st_mode) or stat.S_ISFIFO(status.st_mode))):
                            why = why or "it holds more than files"
                    if status.st_uid != os.getuid():
                        why = why or "another user owns a file in it"
                except OSError as error:
                    why = why or f"cannot be read: {error.strerror}"
                if tree.why:
                    return
            if part in rest:
                output.stays[part] = "the tool did not make it"
                continue
            why = why or odd
            around = [top[:end] for end in range(len(output.path), len(top)) if top[end] == "/"]  # the output, and what is between
            link = self.linked.get(top) or next((self.targets[path] for path in around if path in self.targets), "")
            if link:
                why = why or f"a link leads to it: {link}"
            if why:
                output.stays[part] = why
                continue
            output.found.append((part, files, folders))
            for status in counted:
                self.count(output, status)
        if whole:
            output.stays = {"": whole}
        if any(part in output.stays for part in output.parts):  # without its marks nobody would know the rest again
            output.found = [found for found in output.found if found[0] not in output.marks]


def remove(output: Output) -> None:
    """Delete exactly the files that were checked. A file that changed since then ends it."""
    def write(folder: str) -> None:
        if inside(folder, output.path):  # a tool may have left its folder read-only
            os.chmod(folder, os.stat(folder).st_mode | 0o700)

    for _, files, folders in output.found:
        for path, inode, changed in reversed(files):
            status = os.lstat(path)
            if (status.st_ino, status.st_mtime_ns) != (inode, changed):
                raise OSError(f"changed while it was deleted: {path}")
            try:
                os.unlink(path)
            except PermissionError:
                write(os.path.dirname(path))
                os.unlink(path)
        for folder in reversed(folders):
            try:
                os.rmdir(folder)
            except PermissionError:
                write(os.path.dirname(folder))
                os.rmdir(folder)
    if output.kind == RUNS:
        with contextlib.suppress(OSError):
            last = f"{output.path}/pytest-current"
            if os.listdir(output.path) == ["pytest-current"] and os.path.islink(last) and not os.path.exists(last):
                os.unlink(last)
    if output.kind != "object files":
        places = {os.path.dirname(f"{output.path}/{part}") for part, _, _ in output.found}
        for folder in sorted(places | {os.path.dirname(place) for place in places}, key=len, reverse=True):
            if inside(folder, output.path):
                with contextlib.suppress(OSError):  # something that stays is in it
                    os.rmdir(folder)


# --- docker -----------------------------------------------------------------------------------------------------------

class Docker:
    """The Docker of this computer, asked through its command. Any answer that cannot be read ends the run."""

    def __init__(self, record: dict[str, list[float]]):
        self.command, self.record = tool("docker"), record
        self.containers: list[dict] = []
        self.held: dict[str, float] = {}
        if not self.command:
            raise Nothing("there is a docker socket but no docker command (--no-docker leaves Docker out)")
        context = self.ask("context", "show").strip()
        host = self.ask("context", "inspect", "--format", "{{.Endpoints.docker.Host}}").strip()
        if not host.startswith("unix://"):
            raise Nothing(f"the docker command talks to {host}, not to this computer")
        self.builder = context
        state = json.loads(self.ask("info", "--format", "{{json .Swarm}}") or "{}").get("LocalNodeState")
        if state != "inactive":
            raise Nothing(SWARM if state else "docker does not say whether it is part of a swarm")
        self.look()

    def ask(self, *command: str) -> str:
        try:
            answer = run([self.command, *command], BUILDX_BUILDER=getattr(self, "builder", ""))
        except (OSError, subprocess.SubprocessError) as error:
            raise Nothing(f"docker does not answer: {error}") from None
        if answer.returncode:
            raise Nothing(f"docker does not answer: {answer.stderr.strip()[:300]} (--no-docker leaves Docker out)")
        return answer.stdout

    def all(self, kind: str, *listing: str) -> list[dict]:
        for attempt in range(3):  # one may end between the two calls
            try:
                names = sorted(set(self.ask(*listing).split()))
                return json.loads(self.ask(kind, "inspect", *names)) if names else []
            except (Nothing, ValueError) as error:
                if attempt == 2:
                    raise Nothing(str(error)) from None
        return []

    def look(self) -> None:
        self.containers = self.all("container", "ps", "-aq", "--no-trunc")

    def plan(self, days: float, built_days: float, keep: list[str]) -> tuple[list[dict], list[str], float]:
        """(what may go, what is only reported, the most that this frees)"""
        limit, moment, go, told = now() - days * DAY, now(), [], []

        def kept(*names: str) -> bool:
            return any(fnmatch.fnmatchcase(name, wanted) for name in names for wanted in keep)

        def seen(key: str, used: bool) -> list[float]:
            """[first seen, last seen in use] from the runs before this one."""
            entry = self.record.setdefault(key, [moment, 0])
            if used:
                entry[1] = moment
            fresh.add(key)
            return entry

        fresh: set[str] = set()
        sizes = json.loads(self.ask("system", "df", "-v", "--format", "{{json .}}"))
        totals = {row["Type"]: row for row in map(json.loads, self.ask("system", "df", "--format", "{{json .}}").splitlines())}

        self.held = {kind.lower(): to_bytes(row["Size"]) for kind, row in totals.items()}

        # containers: from the time they stopped; `until` of `docker container prune` counts from the time they were made
        layers = {row["ID"]: to_bytes(row["Size"]) for row in sizes["Containers"]}
        for one in self.containers:
            name, state = one["Name"].lstrip("/"), one["State"]
            ended = when(state["FinishedAt"]) or when(one["Created"])
            if state["Status"] in ("exited", "dead", "created") and ended < limit and not kept(name, one["Id"]):
                go.append({"kind": "container", "id": one["Id"], "name": name, "bytes": layers.get(one["Id"], 0), "why": f"stopped {day(ended)}"})

        # images: a record of the last use does not exist, so the newest of each repository always stays
        images = self.all("image", "image", "ls", "-q", "--no-trunc")
        own = {row["ID"]: to_bytes(row["UniqueSize"]) for row in sizes["Images"]}
        used = {one["Image"] for one in self.containers} | {one["Config"]["Image"] for one in self.containers}
        newest: dict[str, float] = {}
        for one in images:
            tags = one["tags"] = one.get("RepoTags") or []
            one["repositories"] = {tag.rpartition(":")[0] for tag in tags} | {name.partition("@")[0] for name in one.get("RepoDigests") or []}
            one["used"] = one["Id"] in used or bool(used & {*tags, *(one.get("RepoDigests") or [])})
            first, last = seen(f"image {one['Id']}", one["used"])
            tagged = when((one.get("Metadata") or {}).get("LastTagTime") or "0001-01-01T00:00:00Z")
            one["since"] = max(when(one.get("Created") or "0001-01-01T00:00:00Z"), tagged or first)  # Created is the day it was built, anywhere
            one["last"] = last
            for name in one["repositories"]:
                newest[name] = max(newest.get(name, 0), one["since"])
        nominal = 0.0
        for one in images:
            tags, pulled = one["tags"], (one.get("Identity") or {}).get("Pull") or "Descriptor" not in one and one.get("RepoDigests")
            wait = days if pulled or not tags else max(days, built_days)  # nobody can pull an image again that was built here
            if one["used"] or any(newest[name] == one["since"] for name in one["repositories"]):
                continue
            if kept(one["Id"], *tags, *one["repositories"]):
                continue
            if max(one["since"], one["last"]) < moment - wait * DAY:
                nominal += one["Size"]
                go.append({"kind": "image", "id": one["Id"], "name": ", ".join(tags) or f"{one['Id'][7:19]} (no name)",
                           "refs": tags, "bytes": own.get(one["Id"], one["Size"]),
                           "why": f"here since {day(one['since'])}, {'a newer one is here' if tags else 'without a name'}"})

        # volumes: older versions of `docker volume prune` take those with a name too
        mounted = {mount.get("Name") for one in self.containers for mount in one.get("Mounts") or []}
        space = {row["Name"]: to_bytes(row["Size"]) for row in sizes["Volumes"] if row["Size"] != "N/A"}
        for one in self.all("volume", "volume", "ls", "-q"):
            name = one["Name"]
            plain = one["Driver"] == "local" and not one.get("Options") and re.fullmatch("[0-9a-f]{64}", name)
            last = seen(f"volume {name}", name in mounted)[1]
            if name in mounted or kept(name):
                continue
            if not plain:
                told.append(f"volume {name}: {size(space.get(name, 0))}, no container has it, and it has a name")
            elif max(when(one["CreatedAt"]), last) < limit:
                go.append({"kind": "volume", "id": name, "name": f"{name[:12]} (no name)", "bytes": space.get(name, 0),
                           "why": f"no container has it, made {day(when(one['CreatedAt']))}"})

        # networks: Compose makes its own again; one that a person made is missed by whatever joins it later
        joined = {str((one.get("HostConfig") or {}).get("NetworkMode")) for one in self.containers}
        for one in self.containers:
            for name, network in ((one.get("NetworkSettings") or {}).get("Networks") or {}).items():
                joined |= {name, str((network or {}).get("NetworkID"))}
        for one in self.all("network", "network", "ls", "-q", "--no-trunc"):
            taken = bool({one["Name"], one["Id"]} & joined or one.get("Containers"))
            last = seen(f"network {one['Id']}", taken)[1]
            if taken or one["Name"] in ("bridge", "host", "none") or kept(one["Name"]):
                continue
            if "com.docker.compose.network" not in (one.get("Labels") or {}):
                told.append(f"network {one['Name']}: no container is in it, and Compose did not make it")
            elif max(when(one["Created"]), last) < limit:
                go.append({"kind": "network", "id": one["Id"], "name": one["Name"], "bytes": 0,
                           "why": f"no container is in it, made {day(when(one['Created']))}"})

        # build cache: here `until` does count from the last use
        old = [to_bytes(row["Size"]) for row in sizes["BuildCache"] if row["InUse"] == "false" and row["Shared"] == "false"
               and row["CacheType"] not in ("internal", "frontend") and when(row["LastUsedAt"] or row["CreatedAt"]) < limit]
        if old:
            go.append({"kind": "build cache", "id": f"{int(days * 24)}h", "name": f"{len(old)} records", "bytes": sum(old), "why": f"not used for {days:g} days"})
        for key in set(self.record) - fresh:
            del self.record[key]
        spare = totals["Images"]["Reclaimable"]  # less than the sum when images share layers; some versions print it below 0
        most = (nominal if spare.startswith("-") else min(nominal, to_bytes(spare))) + sum(item["bytes"] for item in go if item["kind"] != "image")
        return go, told, most

    def remove(self, item: dict) -> None:
        """Never with force: docker itself refuses what a container got hold of in the meantime."""
        command = {"container": ["container", "rm", item["id"]], "image": ["image", "rm", "--no-prune", *(item.get("refs") or [item["id"]])],
                   "volume": ["volume", "rm", item["id"]], "network": ["network", "rm", item["id"]],
                   "build cache": ["builder", "prune", "--force", "--filter", f"until={item['id']}"]}[item["kind"]]
        self.ask(*command)


def day(moment: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(moment))


def largest(tops: list[str], until: float) -> tuple[list[tuple[float, str, float]], bool]:
    """The folders that hold the most (bytes, path, last change), and whether all of them were read before `until`.
    A folder stands for itself when a tool made it, or when no folder in it holds a fifth of it; else the ones in it do."""
    seen: set[tuple[int, int]] = set()

    def enter(path: str, device: int) -> list:
        """[path, folders in it that are still to read, bytes, last change, the large folders in it, made by a tool?]"""
        folders, held, changed, made = [], 0, 0.0, os.path.basename(path) in OUTPUTS
        with contextlib.suppress(OSError), os.scandir(path) as entries:
            for entry in entries:
                with contextlib.suppress(OSError):
                    status = entry.stat(follow_symlinks=False)
                    made = made or entry.name == "CACHEDIR.TAG"
                    if stat.S_ISDIR(status.st_mode):
                        if status.st_dev == device:
                            folders.append(entry.path)
                        continue
                    if status.st_nlink > 1:
                        if (status.st_dev, status.st_ino) in seen:
                            continue
                        seen.add((status.st_dev, status.st_ino))
                    held, changed = held + status.st_blocks * 512, max(changed, status.st_mtime)
        return [path, folders, held, changed, [], made]

    done, whole = [], True
    for top in tops:
        device = os.lstat(top).st_dev
        open_folders = [enter(top, device)]
        while True:
            path, folders, held, changed, large, made = open_folders[-1]
            if folders and now() < until:
                open_folders.append(enter(folders.pop(), device))
                continue
            whole = whole and not folders
            open_folders.pop()
            result = (held, path, changed, [] if made else [one for one in large if one[0] >= held / 100])
            if not open_folders:
                done.append(result)
                break
            above = open_folders[-1]
            above[2], above[3] = above[2] + held, max(above[3], changed)
            above[4].append(result)
            if len(above[4]) > 50:  # the small ones are never told
                above[4] = sorted(above[4], reverse=True)[:20]
    found = []
    while done:
        held, path, changed, large = done.pop()
        if any(one[0] >= held / 5 for one in large):
            done += large
        else:
            found.append((held, path, changed))
    return found, whole


# --- the run ----------------------------------------------------------------------------------------------------------

class Run:
    def __init__(self, options: argparse.Namespace):
        self.options = options
        self.problems, self.freed, self.quiet, self.ended = 0, 0.0, False, False
        self.held: dict[str, float] = {}  # by Docker, for each kind of thing
        self.state = Path(options.state).expanduser()
        self.keep = [os.path.expanduser(name).rstrip("/").removeprefix("./") for name in options.keep]
        self.keep += [os.path.realpath(name) for name in self.keep if name.startswith("/")]
        self.home, cache = os.path.realpath(os.path.expanduser("~")), cache_folder()
        named = {os.path.realpath(os.path.expanduser(folder)) for folder in options.folders}
        self.folders: list[str] = []
        for folder in sorted(named or {self.home, *([cache] if os.path.isdir(cache) else [])}):
            if not any(inside(folder, other) and self.hidden(folder) <= self.hidden(other) for other in self.folders):
                self.folders.append(folder)
        self.loose = named or {cache}  # where a Rust target outside every worktree counts too
        self.record: dict[str, list[float]] = {}
        self.log = None

    def hidden(self, folder: str) -> bool:
        """Is it in a hidden folder of the home? A look at the home leaves those out."""
        return folder.startswith(f"{self.home}/.")

    def say(self, line: str = "") -> None:
        if self.log:  # at once: whoever ends the run early still finds what was deleted
            print(line, file=self.log, flush=True)
        if not self.quiet:
            try:
                print(line, flush=True)
            except (OSError, UnicodeError):  # whoever read it is gone; the log still gets it
                self.quiet = True

    def problem(self, line: str) -> None:
        self.problems += 1
        self.say(f"PROBLEM {line}")

    def places(self) -> dict[int, str]:
        """One folder for each file system that is cleaned."""
        found: dict[int, str] = {}
        for folder in (*self.folders, DOCKER):
            with contextlib.suppress(OSError):
                found.setdefault(os.stat(folder).st_dev, folder)
        return found

    def free(self) -> int:
        return sum(shutil.disk_usage(folder).free for folder in self.places().values())

    def main(self) -> int:
        began, apply = now(), self.options.apply
        self.say(f"disk clean-up on {os.uname().nodename}, {time.strftime('%Y-%m-%d %H:%M')}: "
                 + ("deletes" if apply else "a report, nothing is changed"))
        self.say(f"looks in {', '.join(self.folders)}; {self.options.days:g} days; at most {self.options.max_gb:g} GB")
        before = {folder: shutil.disk_usage(folder).free for folder in self.places().values()}
        try:
            self.work(apply)
        except Nothing as error:
            self.problem(f"{error}. {'Nothing more' if self.freed else 'Nothing'} is deleted.")
        except Halt as error:
            self.problem(f"stopped before the end: {error}")
            self.ended = True
        short = []
        for folder, free in before.items():
            usage = shutil.disk_usage(folder)
            after = f" before, {size(usage.free)} after" if apply else ""
            self.say(f"free on the disk of {folder}: {size(free)}{after}, of {size(usage.total)}")
            if usage.free < usage.total * self.options.min_free / 100:
                short.append(os.stat(folder).st_dev)
                if apply:
                    self.problem(f"less than {self.options.min_free:g} % of the disk of {folder} is free, also after this run")
        if short and not self.ended:
            try:
                self.largest(set(short), began + self.options.minutes * 60 - 5)
            except Halt as error:
                self.problem(f"stopped before the end: {error}")
        signal.setitimer(signal.ITIMER_REAL, 0)
        self.say(f"took {now() - began:.0f} seconds; {f'{self.problems} problem(s)' if self.problems else 'all is well'}")
        return 1 if self.problems else 0

    def largest(self, devices: set[int], until: float) -> None:
        """Where the space of a short disk is, in ten lines. Read only now: on a good night nobody needs it."""
        tops = [folder for folder in sorted({self.home, *self.folders}) if os.stat(folder).st_dev in devices]
        tops = [folder for folder in tops if not any(folder != other and inside(folder, other) for other in tops)]
        found, whole = largest(tops, until)
        if self.held and os.path.isdir(DOCKER) and os.stat(DOCKER).st_dev in devices:  # only root may read it
            found.append((sum(self.held.values()), "Docker: " + ", ".join(f"{kind} {size(held)}" for kind, held in self.held.items()), 0))
        self.say(f"\nThe largest folders{' that stay' if self.options.apply else ''}"
                 + ("" if whole else " (the time was over: not all of them were read)"))
        for held, path, changed in sorted(found, reverse=True)[:10]:
            self.say(f"  {size(held):>9}  {path}" + (f" (last change {day(changed)})" if changed else ""))

    def work(self, apply: bool) -> None:
        options = self.options
        docker = None
        if options.no_docker:
            self.refuse_swarm()
        elif tool("docker") or os.path.exists("/var/run/docker.sock"):
            docker = Docker(self.record)
        uses = Uses(docker)
        builds = Builds(self.loose, options.days, self.keep, uses)
        trees = [tree for folder in self.folders for tree in builds.walk(folder)]
        for tree in trees:
            builds.judge(tree)
        due = [tree for tree in trees if not tree.why and any(output.found for output in tree.outputs)]
        total = sum(output.bytes for tree in due for output in tree.outputs)
        runs = sum(isinstance(tree, TestRun) for tree in trees)
        loose = sum(isinstance(tree, Loose) for tree in trees) - runs
        self.say(f"\n{len(trees) - loose - runs} worktrees and clones, {loose} Rust targets outside them, {runs} test runs of pytest; "
                 f"{len(due)} with something that may go: {size(total)}")
        for tree in trees:
            if not tree.why and not (apply and tree in due):  # what goes is told when it went
                self.tell(tree, "would go")
        reasons: dict[str, int] = {}
        for tree in trees:
            if tree.why:
                reason = tree.why.partition(":")[0]
                reasons[reason] = reasons.get(reason, 0) + 1
                if "cannot" in reason or reason == MIXED:
                    self.say(f"  stays: {tree.path}: {tree.why}")
        for reason, count in sorted(reasons.items(), key=lambda pair: -pair[1]):
            self.say(f"  stay: {count}, {reason}")

        items, told, most = docker.plan(options.days, options.built_days, self.keep) if docker else ([], [], 0.0)
        if docker:
            self.held = docker.held
            self.say(f"\nDocker: {len(items)} may go, at most {size(most)}")
        for item in items if not apply else ():
            self.say(f"  would go: {size(item['bytes']):>9}  {item['kind']} {item['name']} ({item['why']})")
        for line in told:
            self.say(f"  only reported: {line}")

        if total + most > options.max_gb * GB:
            raise Nothing(f"{size(total + most)} are due, more than --max-gb {options.max_gb:g}. Look at the report; when a person agrees, "
                          f"run it once with --max-gb {int((total + most) / GB) + 10}")
        if apply:
            self.delete_builds(due, builds, docker)
            self.delete_docker(items, docker)
        self.caches(uses, apply)

    @staticmethod
    def refuse_swarm() -> None:
        """With --no-docker too: a server of a swarm is not for this script."""
        if command := tool("docker"):
            state = run([command, "info", "--format", "{{.Swarm.LocalNodeState}}"], timeout=60)
            if not state.returncode and state.stdout.strip() not in ("inactive", ""):
                raise Nothing(SWARM)

    def tell(self, tree: Tree, word: str) -> None:
        for output in tree.outputs:
            if output.found:
                kind = f"{len(output.found)} object files" if output.kind == "object files" else output.kind
                self.say(f"  {word}: {size(output.bytes):>9}  {tree.path if output.kind == RUNS else output.path} ({kind})")
            for part, why in output.stays.items():
                self.say(f"      stays: {os.path.join(output.path, part)}: {why}")

    def delete_builds(self, due: list[Tree], builds: Builds, docker: Docker | None) -> None:
        for tree in due:
            if now() - builds.uses.taken > 60:
                if docker:
                    docker.look()
                builds.uses = Uses(docker)
            builds.inodes = {}
            builds.uses.by_mounts()
            tree = builds.again(tree)  # everything once more, right before it goes
            if not tree:
                continue
            builds.judge(tree)
            if tree.why:
                self.say(f"  stays: {tree.path}: {tree.why}")
                continue
            if self.freed + sum(output.bytes for output in tree.outputs) > self.options.max_gb * GB:
                raise Nothing("the limit of this run is reached")
            for output in tree.outputs:
                try:
                    remove(output)
                    self.freed += output.bytes
                except OSError as error:
                    self.problem(f"only a part of {output.path} is deleted: {error}")
            self.tell(tree, "deleted")

    def delete_docker(self, items: list[dict], docker: Docker | None) -> None:
        for item in items:
            try:
                docker.remove(item)
            except Nothing as error:
                line = f"{item['kind']} {item['name']} stays: {error}"
                self.say(f"  {line}") if BUSY.search(str(error)) else self.problem(line)
                continue
            self.freed += item["bytes"]
            self.say(f"  deleted: {size(item['bytes']):>9}  {item['kind']} {item['name']} ({item['why']})")

    def caches(self, uses: Uses, apply: bool) -> None:
        self.say("\nPackage caches")
        for where, prune in ((["uv", "cache", "dir"], ["uv", "cache", "prune"]), (["pnpm", "store", "path"], ["pnpm", "store", "prune"])):
            command = tool(where[0])
            if not command:
                continue
            asked = run([command, *where[1:]], timeout=60)
            folder = asked.stdout.strip()
            if asked.returncode or not os.path.isdir(folder):
                self.say(f"  stays: the cache of {where[0]}: it does not say where it is")
            elif any(path.startswith((f"{folder}/", f"{os.path.realpath(folder)}/")) for path in uses.paths):
                self.say(f"  stays: {folder}: in use")
            elif not apply:
                self.say(f"  would run: {' '.join(prune)} ({folder}; how much it frees is known afterwards)")
            else:
                self.prune([command, *prune[1:]], " ".join(prune))

    def prune(self, command: list[str], shown: str) -> None:
        """Run the tool's own command, and end it when it frees more than this run may."""
        before, left = self.free(), self.options.max_gb * GB - self.freed
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                                   cwd="/", env={**os.environ, "UV_LOCK_TIMEOUT": "60", "CI": "1"})
        try:
            while True:
                try:
                    said = process.communicate(timeout=1)[0].strip().splitlines()
                    break
                except subprocess.TimeoutExpired:
                    if self.free() - before > left:
                        raise Nothing(f"the limit of this run is reached while `{shown}` ran") from None
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait()
        last = said[-1] if said else ""
        if process.returncode and "lock" in " ".join(said).lower():
            self.say(f"  stays: `{shown}`: another run of the tool holds the cache")
        elif process.returncode:
            self.problem(f"`{shown}` failed: {last}")
        else:
            self.freed += max(0, self.free() - before)
            self.say(f"  ran: {shown}: {last}")


def lowest_priority() -> None:
    os.nice(19)
    if ionice := tool("ionice"):
        subprocess.run([ionice, "-c", "3", "-p", str(os.getpid())], capture_output=True)


def at_least_a_day(text: str) -> float:
    value = float(text)
    if not value >= 1:
        raise argparse.ArgumentTypeError("at least 1")
    return value


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="clean.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folders", nargs="*", metavar="folder", help="where to look for worktrees (default: your home folder and ~/.cache)")
    parser.add_argument("--apply", action="store_true", help="delete; without it the script only reports")
    parser.add_argument("--days", type=at_least_a_day, default=7, help="how long nothing touched it (default 7)")
    parser.add_argument("--built-days", type=at_least_a_day, default=30, help="the same for a named image that was built here (default 30)")
    parser.add_argument("--keep", action="append", default=[], metavar="NAME",
                        help="a path or a folder's name, or an image, container, volume or network; * is allowed; again for more")
    parser.add_argument("--max-gb", type=float, default=100, help="when more is due, nothing is deleted (default 100)")
    parser.add_argument("--minutes", type=float, default=30, help="the longest a run may take (default 30)")
    parser.add_argument("--min-free", type=float, default=10, metavar="PERCENT",
                        help="exit 1 when less is free after a clean-up (default 10)")
    parser.add_argument("--no-docker", action="store_true", help="leave Docker out, also the list of what its containers use")
    parser.add_argument("--state", default=os.path.join(os.environ.get("XDG_STATE_HOME") or "~/.local/state", "disk-cleanup"),
                        metavar="FOLDER", help="where the log is")
    options = parser.parse_args(arguments)
    for folder in options.folders:
        if not os.path.isdir(os.path.expanduser(folder)):
            parser.error(f"no such folder: {folder}")
    if sys.platform not in ("linux", "darwin"):
        parser.error("only Linux and macOS")

    def halt(number: int, _frame: object) -> None:
        signal.setitimer(signal.ITIMER_REAL, 0)
        for other in signals:  # the end of the run is not interrupted
            signal.signal(other, signal.SIG_IGN)
        raise Halt(f"the {options.minutes:g} minutes are over" if number == signal.SIGALRM else signal.Signals(number).name)

    signals = (signal.SIGALRM, signal.SIGTERM, signal.SIGHUP, signal.SIGINT)
    for number in signals:
        signal.signal(number, halt)
    signal.setitimer(signal.ITIMER_REAL, options.minutes * 60)
    try:
        lowest_priority()
        return start(options)
    except Halt as error:  # before the first look or after the last
        print(f"PROBLEM stopped before the end: {error}", flush=True)
        return 1


def start(options: argparse.Namespace) -> int:
    import fcntl  # not on Windows

    clean = Run(options)
    if not options.apply:
        clean.record = load(clean.state)
        return clean.main()
    clean.state.mkdir(parents=True, exist_ok=True)
    with open(clean.state / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            clean.problem("another run is still at work")
            return 1
        clean.record = load(clean.state)
        log = clean.state / "clean.log"
        if log.exists() and log.stat().st_size > 5_000_000:
            log.replace(clean.state / "clean.log.1")
        with open(log, "a", encoding="utf-8", errors="backslashreplace") as clean.log:
            try:
                return clean.main()
            finally:
                clean.say()
                new = clean.state / "seen.json.new"
                new.write_text(json.dumps(clean.record), encoding="utf-8")
                new.replace(clean.state / "seen.json")


def load(state: Path) -> dict[str, list[float]]:
    found = table(str(state / "seen.json"))
    return {key: value for key, value in found.items() if isinstance(value, list) and [type(x) in (int, float) for x in value] == [True, True]}


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
