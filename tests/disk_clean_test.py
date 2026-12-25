#!/usr/bin/env python3
"""The clean-up script of the disk-cleanup skill, on worktrees made here and a stand-in for docker, uv, pnpm and crontab.

    python3 tests/disk_clean_test.py [-v] [name of a test]

The script runs as its caller runs it, with a clock that is ten days ahead: so everything made here is old, and a file is
"new" when its date is set near that clock. The real Docker is used only on a machine of GitHub that is thrown away.
"""

from __future__ import annotations

import json
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src" / "skills" / "disk-cleanup" / "scripts" / "clean.py"
AHEAD, DAY = 10 * 86400, 86400
START = ("import sys, time; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv.pop(1)); import clean; real = time.time; "
         f"clean.now = lambda: real() + {AHEAD}; exec(sys.argv.pop(1)); sys.exit(clean.main(sys.argv[1:]))")
TAG = "Signature: 8a477f597d28d172789f06886806bc55\n"
HASH = "0123456789abcdef"
ELF = b"\x7fELF" + b"\2\1\1" + bytes(9) + b"\1\0" + bytes(200)  # an object file: type 1
HOSTED = os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and sys.platform == "linux"
sys.path.insert(0, str(SCRIPT.parent))
sys.dont_write_bytecode = True
import clean  # noqa: E402

FAKE = r'''#!/usr/bin/env python3
"""docker, uv, pnpm and crontab, as far as the script asks them. State and calls are files in $FAKE."""
import json, os, pathlib, sys, time
home, name, words = pathlib.Path(os.environ["FAKE"]), pathlib.Path(sys.argv[0]).name, sys.argv[1:]
state = json.loads((home / "state.json").read_text())
with open(home / "calls", "a") as calls:
    print(name, *words, f"[{os.environ.get('BUILDX_BUILDER', '')}]" if words[:1] == ["builder"] else "", file=calls)
said = " ".join([name, *words])
for start, (code, text) in state.get("fail", {}).items():
    if said.startswith(start):
        print(text, file=sys.stderr)
        sys.exit(code)
if name == "crontab":
    print(state.get("cron", ""))
elif name in ("uv", "pnpm"):
    if words[1:] in (["dir"], ["path"]):
        print(state[name])
    else:
        time.sleep(state.get("slow", 0))
        print("Removed 3 files")
else:
    kinds = {"container": "containers", "image": "images", "volume": "volumes", "network": "networks"}
    key = {"containers": "Id", "images": "Id", "volumes": "Name", "networks": "Id"}
    show = lambda value: print(json.dumps(value))
    if words[:2] == ["context", "show"]:
        print("here")
    elif words[:2] == ["context", "inspect"]:
        print(state.get("host", "unix:///var/run/docker.sock"))
    elif words[0] == "info":
        swarm = state.get("swarm", "inactive")
        print(swarm) if "LocalNodeState" in words[-1] else show({"LocalNodeState": swarm})
    elif words[0] == "ps":
        print(*[one["Id"] for one in state["containers"]], sep="\n")
    elif words[:2] == ["system", "df"] and "-v" in words:
        show({"Images": [{"ID": one["Id"], "UniqueSize": "1GB"} for one in state["images"]],
              "Containers": [{"ID": one["Id"], "Size": "1MB"} for one in state["containers"]],
              "Volumes": [{"Name": one["Name"], "Size": "2GB"} for one in state["volumes"]], "BuildCache": state["cache"]})
    elif words[:2] == ["system", "df"]:
        show({"Type": "Images", "Size": "70GB", "Reclaimable": state.get("spare", "50GB (90%)")})
    elif words[1] == "ls":
        print(*[one[key[kinds[words[0]]]] for one in state[kinds[words[0]]]], sep="\n")
    elif words[1] == "inspect":
        show([one for one in state[kinds[words[0]]] if one[key[kinds[words[0]]]] in words])
    elif words[1] == "rm":
        kind = kinds[words[0]]
        state[kind] = [one for one in state[kind] if one[key[kind]] not in words and not set(one.get("RepoTags") or []) & set(words)]
        (home / "state.json").write_text(json.dumps(state))
    elif words[:2] == ["builder", "prune"]:
        state["cache"] = []
        (home / "state.json").write_text(json.dumps(state))
    else:
        sys.exit(f"the stand-in does not know: {said}")
'''


def ago(days: float) -> str:
    """A time before the clock of the script, as docker writes it."""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() + AHEAD - days * DAY)) + ".123456789Z"


def container(name: str, status: str = "running", image: str = "sha256:none", ended: float = 0, made: float = 90, **more) -> dict:
    return {"Id": f"id-{name}", "Name": f"/{name}", "Created": ago(made), "Image": image, "Config": {"Image": more.pop("ref", image)},
            "State": {"Status": status, "FinishedAt": ago(ended) if ended else "0001-01-01T00:00:00Z"}, "Mounts": [],
            "HostConfig": {"NetworkMode": "bridge"}, "NetworkSettings": {"Networks": {}}, **more}


def image(key: str, *tags: str, days: float, made: float | None = None, pulled: bool = True, **more) -> dict:
    """`days`: since it is here under that name. `made`: since it was built, wherever that was."""
    return {"Id": f"sha256:{key:0<64}", "RepoTags": list(tags), "RepoDigests": sorted({f"{tag.rpartition(':')[0]}@sha256:{key}" for tag in tags}),
            "Created": ago(days if made is None else made), "Metadata": {"LastTagTime": ago(days)}, "Size": 5 * 10**9, "Descriptor": {},
            "Identity": {"Pull": [{}]} if pulled else {"Build": [{}]}, **more}


class Case(unittest.TestCase):
    def setUp(self):
        base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"  # /tmp may be memory, where files have no date of reading
        Path(base).mkdir(parents=True, exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(prefix="disk-clean-test.", dir=base)).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home, self.bin = self.tmp / "home", self.tmp / "bin"
        self.code, self.log = self.home / "code", self.home / ".local/state/disk-cleanup/clean.log"
        self.code.mkdir(parents=True)
        self.bin.mkdir()
        (self.bin / "docker").write_text(FAKE)
        (self.bin / "docker").chmod(0o755)
        for name in ("crontab", "uv", "pnpm"):  # never the real ones: they would work on the caches of this computer
            (self.bin / name).symlink_to("docker")
        self.state: dict = {"containers": [], "images": [], "volumes": [], "networks": [], "cache": [], "uv": "", "pnpm": ""}
        mine = ("GIT_", "XDG_", "DOCKER_", "UV_", "PNPM_", "npm_")
        self.env = {name: value for name, value in os.environ.items() if not name.startswith(mine)}
        self.env.update(HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}", FAKE=str(self.tmp), GIT_CONFIG_NOSYSTEM="1")
        for role in ("AUTHOR", "COMMITTER"):
            self.env.update({f"GIT_{role}_NAME": "a", f"GIT_{role}_EMAIL": "a@example.com"})

    # what a test needs
    def file(self, path: Path | str, text: str | bytes = "x") -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        return path

    def git(self, folder: Path, *words: str) -> str:
        return subprocess.run(["git", "-C", str(folder), *words], env=self.env, check=True, capture_output=True, text=True).stdout

    def repo(self, name: str = "app", ignore: str = "target/\nnode_modules/\n.venv/\n") -> Path:
        path = self.code / name
        self.file(path / ".gitignore", ignore)
        self.file(path / "main.rs", "fn main() {}")
        self.git(self.code, "init", "-q", "-b", "main", str(path))
        self.git(path, "add", ".")
        self.git(path, "commit", "-qm", "one")
        return path

    def target(self, repo: Path, name: str = "target") -> Path:
        """A target folder as cargo leaves it."""
        path = repo / name
        self.file(path / "CACHEDIR.TAG", f"{TAG}# This file is a cache directory tag created by cargo.\n")
        self.file(path / ".rustc_info.json", '{"rustc_fingerprint": 1}')
        for profile in ("debug", "x86_64-unknown-linux-gnu/release"):
            for part in (f".fingerprint/a-{HASH}/b", "deps/liba.rlib", f"deps/a-{HASH}", f"build/a-{HASH}/out/x", f"build/b/{HASH}/out/x",
                         "incremental/a-1x2y/s-1/z", ".cargo-lock", "liba.d"):
                self.file(path / profile / part, "x" * 9000)
            self.file(path / profile / "app", ELF)
        return path

    def modules(self, repo: Path) -> Path:
        self.file(repo / "package.json", '{"dependencies": {"next": "16"}}')
        self.file(repo / "package-lock.json", "{}")
        for part in ("left/package.json", "left/index.js", "@org/right/package.json", ".package-lock.json", ".bin/x"):
            self.file(repo / "node_modules" / part)
        return repo / "node_modules"

    def venv(self, repo: Path) -> Path:
        self.file(repo / "uv.lock")
        self.file(repo / ".venv/pyvenv.cfg", "home = /usr/bin\nversion_info = 3.12.1\n")
        packages = repo / ".venv/lib/python3.12/site-packages"
        for part in ("a.py", "__pycache__/a.cpython-312.pyc", "_virtualenv.pth"):
            self.file(packages / part)
        self.file(repo / ".venv/share/man/a.1")
        self.file(packages / "a-1.dist-info/RECORD", 'a.py,sha256=x,1\n"../../../share/man/a.1",,\na-1.dist-info/RECORD,,\n')
        (repo / ".venv/bin").mkdir()
        (repo / ".venv/bin/python").symlink_to("/usr/bin/python3")
        return repo / ".venv"

    def new(self, path: Path, reading: bool = False) -> None:
        """Changed, or only read, an hour before the clock of the script."""
        moment = time.time() + AHEAD - 3600
        os.utime(path, (moment, path.stat().st_mtime if reading else moment))

    def clean(self, *words: str, code: int = 0, change: str = "pass", folder: Path | str | None = None) -> str:
        """Run the script on the home, or `folder`; with "" on what it takes by itself. `change`: Python that runs in it first."""
        self.file(self.tmp / "state.json", json.dumps(self.state))
        where = [] if folder == "" else [str(folder or self.home)]
        run = subprocess.run([sys.executable, "-c", START, str(SCRIPT.parent), change, "--min-free", "0", *words, *where],
                             env=self.env, cwd="/", capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        self.assertEqual(run.stderr, "")
        self.state = json.loads((self.tmp / "state.json").read_text())
        return run.stdout

    def calls(self) -> list[str]:
        return (self.tmp / "calls").read_text().splitlines()

    def here(self, *paths: Path) -> None:
        for path in paths:
            self.assertTrue(os.path.lexists(path), f"{path} is gone")

    def gone(self, *paths: Path) -> None:
        for path in paths:
            self.assertFalse(os.path.lexists(path), f"{path} is still there")


class BuildOutput(Case):
    def test_each_kind_goes_and_the_sources_stay(self):
        repo = self.repo(ignore="target/\nnode_modules/\n.venv/\n.next/\nbuild/\n.gradle/\ndist/\n.*_cache/\n*.o\nout/\n")
        made = [self.target(repo), self.modules(repo), self.venv(repo)]
        for part in ("BUILD_ID", "build-manifest.json", "server/app.js", "static/a.js", "cache/x", "trace"):
            self.file(repo / ".next" / part)
        self.file(repo / "android/build.gradle")
        self.file(repo / "android/.gradle/buildOutputCleanup/cache.properties")
        self.file(repo / "android/app/build.gradle.kts")
        self.file(repo / "android/app/build/intermediates/x")
        self.file(repo / "phone/package.json", '{"dependencies": {"expo": "57"}}')
        self.file(repo / "phone/dist/_expo/static/a.js")
        self.file(repo / "phone/dist/metadata.json", "{}")
        for name, part in ((".pytest_cache", "v/x"), (".mypy_cache", "3.12/x"), (".ruff_cache", "0.15.1/x")):
            self.file(repo / name / part)
            self.file(repo / name / "CACHEDIR.TAG", TAG)
        made += [repo / name for name in (".next", "android/app/build", "phone/dist", ".pytest_cache", ".mypy_cache", ".ruff_cache")]
        # make: the object file of a source in git; not one whose source nobody has. CMake: those of its own folder
        objects = [self.file(repo / "csrc/a.o", ELF), self.file(repo / "out/CMakeFiles/app.dir/b.c.o", ELF)]
        stays = [self.file(repo / "csrc/vendor.o", ELF), self.file(repo / "csrc/text.o", "not one"), self.file(repo / "csrc/a.c"),
                 self.file(repo / "out/CMakeCache.txt", "OPTION=mine\nCMAKE_HOME_DIRECTORY:INTERNAL=/x\n"), repo / "main.rs", repo / "uv.lock"]
        self.file(repo / "Makefile", "clean:\n\ttouch ran\n")
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "two")
        report = self.clean()
        for path in made:
            self.assertIn(f"{path} (", report)
        self.here(*made, *objects)
        self.gone(self.log.parent)  # a report writes nothing
        out = self.clean("--apply")
        self.gone(*made, *objects)
        self.here(*stays)
        self.assertIn("deleted:", self.log.read_text())
        self.assertIn(f"{made[0]} (Rust target)", self.log.read_text())
        self.assertRegex(out, r"free on the disk of .* before, .* after")
        self.assertNotIn("deleted:", self.clean("--apply"))

    def test_everything_of_the_review_stays(self):
        """Each of these was deleted by a script that took whole folders and left out what it knew: it knew too little."""
        names = ["dump.rdb", "appendonly.aof", "000001.sst", "pgdata/base/1/16384", "ohlcv.data", "ticks.json", "ticks.txt", "big.log",
                 "keys.json", "api_keys.txt", "apikey.txt", "client_secret_1.apps.example.com.json", "wallet.json", "mnemonic.txt",
                 "hosts.yml", "id.txt", ".env", "day.zarr/px/0.0", "day.zarr/px/.zarray"]
        repo = self.repo(ignore="target/\nnode_modules/\n.venv/\ndata/\n*.zarr/\nbuild/\ndist/\n")
        outputs = [self.target(repo), repo / "target/debug", self.modules(repo), self.venv(repo)]
        folders = [repo, repo / "data", *outputs]
        for name in ("target", "node_modules", "build", "dist", ".venv"):  # the name of an output, and nothing that says it is one
            folders.append(self.repo(f"other-{name}", ignore="*\n!.gitignore\n!main.rs\n") / name)
        files = [self.file(folder / name, "x") for folder in folders for name in names]
        files += [self.file(self.code / "loose" / name) for name in names]
        self.clean("--apply")
        self.here(*files)
        self.gone(repo / "target/debug/deps", repo / "node_modules/left", repo / ".venv/pyvenv.cfg")

    def test_a_file_that_somebody_put_deep_into_an_output_stays(self):
        """Its part stays with it, and the marks, so that the rest is still known. All of these went with an earlier script."""
        targets = ["debug/deps/notes.txt", "debug/deps/data/a.rlib", "debug/build/keys.txt", "debug/build/day/px.bin",
                   "debug/.fingerprint/id", "debug/incremental/run-1", "debug/examples/ticks.csv", "x86_64-unknown-linux-gnu/release/deps/a.csv"]
        places = [(self.target, name) for name in (*targets, ".cargo-token", "debug/export.d/a", "tmp/result.csv")]
        places += [(self.venv, name) for name in ("bin/.env", "bin/deploy.sh", "include/id_rsa", "share/ticks.csv", "lib/python3.12/ticks.csv",
                                                  "lib/python3.12/site-packages/a/model.bin")]
        files, marks = [], []
        for number, (make, name) in enumerate(places):
            output = make(self.repo(f"app{number}"))
            files.append(self.file(output / name))
            marks += [output / "CACHEDIR.TAG"] if name in targets else [output / "pyvenv.cfg"] if make == self.venv else []
        modules = self.modules(self.repo("node"))
        self.file(modules / ".package-lock.json", '{"packages": {"node_modules/left": {}, "node_modules/@org/right": {}}}')
        files += [self.file(modules / "mine/package.json"), self.file(modules / "@org/mine/package.json")]
        out = self.clean("--apply")
        self.here(*files, *marks)
        self.gone(modules / "left", modules / "@org/right")
        self.assertIn("debug/deps: the tool did not make debug/deps/notes.txt", out)

    def test_a_mount_inside_an_output(self):
        """Also one of the same disk, which has the same device number. The list of mounts writes a blank as \\040."""
        target = self.target(self.repo("my app"))
        place = str(target / "debug/deps").replace(" ", "\\040")
        mounts = self.file(self.tmp / "mounts", f"36 35 98:0 /data {place} rw,noatime master:1 - ext4 /dev/sda1 rw\n")
        self.assertIn("in use", self.clean("--apply", change=f"clean.MOUNTS = {str(mounts)!r}"))
        self.here(target / "debug/deps/liba.rlib", target / "debug/liba.d")
        # mounted between the first look and the moment it goes
        late = (f"old = clean.Run.delete_builds; clean.MOUNTS = '/dev/null'\n"
                f"def go(*words): clean.MOUNTS = {str(mounts)!r}; old(*words)\nclean.Run.delete_builds = go")
        self.assertIn("in use", self.clean("--apply", change=late))
        self.here(target / "debug/deps/liba.rlib", target / "debug/liba.d")

    @unittest.skipUnless(HOSTED, "needs root to mount: only on a machine of GitHub that is thrown away")
    def test_a_real_mount_inside_an_output(self):
        same, other = self.target(self.repo("same")), self.target(self.repo("other"))
        data = self.file(self.home / "data/ticks.rlib").parent
        memory = Path(tempfile.mkdtemp(dir="/dev/shm"))
        self.addCleanup(shutil.rmtree, memory)
        self.file(memory / "ticks.rlib")
        for source, target in ((data, same), (memory, other)):
            (target / f"debug/build/a-{HASH}/out/mount").mkdir()
            place = str(target / f"debug/build/a-{HASH}/out/mount")
            subprocess.run(["sudo", "-n", "mount", "--bind", str(source), place], check=True)
            self.addCleanup(subprocess.run, ["sudo", "-n", "umount", place], check=True)
        self.clean("--apply")
        self.here(data / "ticks.rlib", memory / "ticks.rlib", same / "debug/deps/liba.rlib", other / "debug/deps/liba.rlib")
        out = self.clean("--apply", "--keep", "same", change="clean.MOUNTS = '/dev/null'")  # the number of the device alone tells it too
        self.assertIn("another disk is mounted in it", out)
        self.here(memory / "ticks.rlib")

    def test_git_work_stays(self):
        repo = self.repo()
        name = "cấu_hình.py"
        self.file(repo / name, "one")
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "two")
        self.git(repo, "update-index", "--skip-worktree", name)
        self.file(repo / name, "a local edit")
        self.file(repo / "lost.py")
        self.git(repo, "add", "lost.py")
        self.git(repo, "commit", "-qm", "only in the reflog")
        lost = self.git(repo, "rev-parse", "HEAD").strip()
        self.git(repo, "reset", "-q", "--hard", "HEAD~1")
        other = self.code / "deep/other"
        self.git(repo, "worktree", "add", "-q", "--detach", str(other))
        store = Path((other / ".git").read_text().partition(": ")[2].strip())
        (other / ".git").write_text(f"gitdir: {os.path.relpath(store, other)}\n")  # as `git worktree add --relative-paths` writes it
        self.file(other / "staged.py", "only in the index")
        self.git(other, "add", ".")
        (other / "staged.py").unlink()
        targets = [self.target(repo), self.target(other)]
        self.clean("--apply")
        self.gone(*targets)
        self.assertEqual((repo / name).read_text(), "a local edit")
        self.git(repo, "cat-file", "-e", lost)
        self.assertIn("staged.py", self.git(other, "status", "--short"))
        self.assertEqual(self.git(other, "show", ":staged.py"), "only in the index")

    def test_what_is_used_or_new_or_unsure_stays(self):
        """Each worktree has one reason; the last has none and goes."""
        def one(name: str, **more) -> Path:
            return self.target(self.repo(name, **more))
        kept: dict[str, Path] = {}
        kept["changed in the last days: main.rs"] = one("changed")
        self.new(self.code / "changed/main.rs")
        kept["changed in the last days: target/debug/deps/liba.rlib"] = one("built")
        self.new(self.code / "built/target/debug/deps/liba.rlib")
        kept["read in the last days: main.rs"] = one("read")
        self.new(self.code / "read/main.rs", reading=True)
        kept["open/target/: git does not ignore it"] = one("open", ignore="nothing\n")
        kept["tracked/target/: git does not ignore it, or has a file of it"] = one("tracked")
        self.git(self.code / "tracked", "add", "-f", "target/debug/liba.d")
        kept["a repository is in it"] = one("inner")
        (self.code / "inner/target/debug/deps/clone/.git").mkdir(parents=True)
        kept["a link leads to it"] = one("linked")
        self.file(self.code / "tools/readme")
        (self.code / "tools/app").symlink_to(self.code / "linked/target/debug/app")
        kept["git cannot be asked"] = one("broken")
        self.file(self.code / "broken/.git/config", "not a config")
        one("named")
        one("group/kept")
        one("mounted")
        one("below")
        one("cron")
        self.state["cron"] = f"0 4 * * * {self.code}/cron/target/debug/app"
        self.state["containers"] = [container("web", Mounts=[{"Type": "bind", "Source": f"{self.code}/mounted/target", "RW": True}]),
                                    container("old", "exited", ended=1, Mounts=[{"Type": "bind", "Source": f"{self.code}/below", "RW": True}]),
                                    container("monitor", Mounts=[{"Type": "bind", "Source": "/", "RW": False}])]
        one("inside")
        one("opened")
        goes = one("goes")
        with open(self.code / "opened/target/debug/liba.d") as held, \
                subprocess.Popen(["sleep", "300"], cwd=self.code / "inside", stdin=held) as process:
            out = self.clean("--apply", "--keep", str(self.code / "named"), "--keep", "./group/")
            process.kill()
        for why, path in kept.items():
            self.assertIn(why.replace(": main.rs", "").replace(": target/debug/deps/liba.rlib", ""), out)
            self.here(path / ("debug/app" if path.parent.name == "linked" else "debug/deps/liba.rlib"), path / "CACHEDIR.TAG")
        for name in ("named", "group/kept", "mounted", "below", "cron", "inside", "opened"):
            self.here(self.code / name / "target/debug/deps/liba.rlib")
        self.gone(goes)
        # the mark stays with the part that stays, so that a later run knows it
        (self.code / "tools/app").unlink()
        self.clean("--apply")
        self.gone(kept["a link leads to it"])

    def test_a_download_needs_its_lock_file(self):
        repo = self.repo()
        folders = [self.modules(repo), self.venv(repo)]
        for name in ("package-lock.json", "uv.lock"):
            (repo / name).unlink()
        self.file(repo / "Cargo.lock")  # says nothing about Python
        self.assertIn("0 with something that may go", self.clean("--apply"))
        self.here(*folders)

    def test_a_file_of_another_user_keeps_its_part(self):
        target = self.target(self.repo())
        self.clean("--apply", change="clean.os.getuid = lambda: -1")
        self.here(target / "debug/deps/liba.rlib")

    def test_a_submodule_belongs_to_the_worktree_around_it(self):
        inner, outer = self.repo("lib"), self.repo("outer")
        self.git(outer, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(inner), "lib")
        targets = [self.target(outer / "lib"), self.target(outer)]
        self.clean("--apply")
        self.here(targets[0] / "debug/deps/liba.rlib")
        self.gone(targets[1])

    def test_nothing_of_the_repository_is_run(self):
        repo, ran = self.repo(), self.tmp / "ran"
        self.target(repo)
        self.file(repo / ".git/evil", f"#!/bin/sh\ntouch {ran}\n").chmod(0o755)
        for name in ("post-index-change", "post-checkout"):
            shutil.copy(repo / ".git/evil", repo / ".git/hooks" / name)
        for key in ("core.fsmonitor", "core.sshCommand", "core.pager", "alias.ls-files", "filter.x.clean"):
            self.git(repo, "config", key, str(repo / ".git/evil"))
        self.clean("--apply")
        self.gone(repo / "target", ran)

    def test_hidden_folders_of_the_home_are_programs(self):
        self.code = self.home / ".tool"
        self.code.mkdir()
        target = self.target(self.repo())
        self.clean("--apply")
        self.here(target)
        self.clean("--apply", folder=self.code)  # named, it is looked at
        self.gone(target)

    def test_the_cache_folder(self):
        """What agents leave there: worktrees, and Rust targets with no worktree around them."""
        cache = self.home / ".cache"
        self.code = cache / "job"
        self.code.mkdir(parents=True)
        inner = self.target(self.repo("tree"))
        goes = [inner, self.target(cache / "job/build"), self.target(cache / "gate/work/a-1/tree"), self.target(cache, "job2")]
        stays = [self.file(cache / "job/build/notes.txt"), self.modules(cache / "loose"), self.venv(cache / "loose")]
        self.new(goes[1] / "debug/liba.d", reading=True)  # outside a worktree only the reading of a program counts
        stays += [self.target(cache / name) / "debug/deps/liba.rlib" for name in ("uv", "x/.cache/pnpm", "tagged/store", "old.hg/a")]
        self.file(cache / "tagged/CACHEDIR.TAG", TAG)
        (cache / "old.hg/.hg").mkdir()
        goes.append(self.target(cache / "maturin"))  # it made the folder, so cargo wrote no tag
        (goes[-1] / "CACHEDIR.TAG").unlink()
        for name in ("no-info", "one-mark"):
            stays.append(self.target(cache / name) / "debug/deps/liba.rlib")
        (cache / "no-info/target/.rustc_info.json").unlink()
        for name in ("CACHEDIR.TAG", "debug/.fingerprint", "x86_64-unknown-linux-gnu/release/.fingerprint"):
            path = cache / "one-mark/target" / name
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        elsewhere = self.target(self.home / "loose")
        report = self.clean(folder="")
        self.assertIn(f"looks in {self.home}, {cache};", report)
        self.assertIn("1 worktrees and clones, 4 Rust targets outside them, 0 test runs of pytest; 5 with something that may go", report)
        self.assertIn("are due, more than", self.clean("--apply", "--max-gb", "0.0001", folder="", code=1))
        self.here(*goes)
        self.clean("--apply", folder="")
        self.gone(*goes)
        self.here(*stays, elsewhere, cache / "job/build")
        self.clean("--apply", folder=self.home / "loose")  # named, it counts there too
        self.gone(elsewhere)

    def test_the_cache_folder_is_where_the_environment_says(self):
        for place in (self.tmp / "other", self.home / "cache"):
            self.env["XDG_CACHE_HOME"] = str(place)
            target = self.target(place / "job")
            loose = self.target(self.home / "loose")
            self.clean("--apply", folder="")
            self.gone(target)
            self.here(loose)

    def test_a_target_outside_a_worktree_stays(self):
        cache = self.home / ".cache"
        kept = {name: self.target(cache / name) for name in ("changed", "used", "variable", "named", "linked", "odd", "run", "example")}
        for name, place in (("run", "debug/app"), ("example", "x86_64-unknown-linux-gnu/release/examples/show")):  # started, never built again
            program = self.file(kept[name] / place, ELF)
            program.chmod(0o755)
            os.link(program, kept[name] / f"debug/deps/{program.name}-{HASH}")  # as cargo does
            self.new(program, reading=True)
        self.new(kept["changed"] / "debug/liba.d")
        self.file(self.home / "tools/x")
        (self.home / "tools/release").symlink_to(kept["linked"])
        odd = self.file(kept["odd"] / "debug/deps/notes.txt")
        with subprocess.Popen(["sleep", "300"], cwd=kept["used"] / "debug") as one, \
                subprocess.Popen(["sleep", "300"], env={**self.env, "CARGO_TARGET_DIR": str(kept["variable"])}) as two:
            out = self.clean("--apply", "--keep", "named", folder="")
            one.kill()
            two.kill()
        # another user's environment, and that of a system program on a Mac, cannot be read: there only the date protects it
        checked = [name for name in kept if name not in ("odd", *(() if os.path.isdir("/proc/self/fd") else ("variable",)))]
        self.here(*(kept[name] / "debug/deps/liba.rlib" for name in checked), odd)
        self.assertIn("stay: 1, changed in the last days", out)
        self.assertIn("stay: 2, a program was run or read in the last days", out)
        self.assertIn(f"a link leads to it: {self.home}/tools/release", out)
        odd.unlink()  # its marks stayed, so the rest is still known
        self.clean("--apply", "--keep", "changed", folder="")
        self.gone(kept["odd"])

    def runs(self, place: Path, *numbers: int) -> Path:
        """What pytest leaves in its folder for temporary files."""
        folder = place / f"pytest-of-{pwd.getpwuid(os.getuid()).pw_name}"
        folder.mkdir(parents=True)
        folder.chmod(0o700)
        for number in numbers:
            self.file(folder / f"pytest-{number}/test_a0/data.csv")
            (folder / f"pytest-{number}/test_empty0").mkdir()
        (folder / "pytest-current").symlink_to(folder / f"pytest-{numbers[-1]}")
        return folder

    def test_old_test_runs_of_pytest(self):
        cache = self.home / ".cache"
        old = self.runs(cache / "job", 0, 1, 2)
        self.code = old / "pytest-1/test_git0"  # tests make repositories, sockets and folders that nobody may write to
        self.code.mkdir()
        self.target(self.repo())
        (old / "pytest-2/test_a0").chmod(0o500)
        os.mkfifo(old / "pytest-2/pipe")
        some = self.runs(cache / "some", 3, 4, 5, 6, 7)
        self.new(some / "pytest-4/test_a0/data.csv")
        self.new(some / "pytest-5/test_empty0")  # nothing but a new folder
        (self.home / "result").symlink_to(some / "pytest-6/test_a0")
        self.code = self.home / "code"
        report = self.clean("--keep", "pytest-7", folder="")
        self.assertIn("0 worktrees and clones, 0 Rust targets outside them, 8 test runs of pytest; 4 with something that may go", report)
        self.assertIn(f"{old}/pytest-1 (test run of pytest)", report)
        with subprocess.Popen(["sleep", "300"], cwd=some / "pytest-3") as process:
            out = self.clean("--apply", "--keep", "pytest-7", folder="")
            process.kill()
        self.gone(old)
        self.here(cache / "job", *(some / f"pytest-{number}/test_a0/data.csv" for number in (3, 4, 5, 6, 7)), some / "pytest-current")
        self.assertIn(f"{some}/pytest-6: a link leads to it: {self.home}/result", out)
        self.assertIn("a test run of the last days", out)
        self.clean("--apply", "--keep", "pytest-7", folder="")
        self.gone(some / "pytest-3")

    def test_only_what_has_the_shape_that_pytest_makes(self):
        cache = self.home / ".cache"
        folders = {name: self.runs(cache / name, 0) for name in ("mixed", "open", "renamed", "file")}
        self.file(folders["mixed"] / "notes.txt")
        folders["open"].chmod(0o755)
        folders["renamed"] = folders["renamed"].rename(folders["renamed"].with_name("pytest-of-somebody"))
        self.file(folders["file"] / "pytest-1")
        folders["home"] = self.runs(self.home / "job", 0)  # not named, and not in the cache folder
        out = self.clean("--apply", folder="")
        self.here(*(folder / "pytest-0/test_a0/data.csv" for folder in folders.values()))
        self.assertIn(f"stays: {folders['mixed']}: pytest did not make everything in it: notes.txt", out)
        self.assertIn(f"stays: {folders['file']}: pytest did not make everything in it: pytest-1", out)
        self.clean("--apply", folder=self.home / "job")
        self.gone(folders["home"])

    def test_test_runs_in_a_worktree(self):
        """Only where git ignores them. Whoever runs tests in a worktree works in it, so its own output stays then."""
        ignored, seen, busy = self.repo("ignored", "target/\ntmp/\n"), self.repo("seen"), self.repo("busy", "target/\ntmp/\n")
        folders = [self.runs(repo / "tmp", 0, 1) for repo in (ignored, seen, busy)]
        targets = [self.target(repo) for repo in (ignored, seen, busy)]
        self.new(folders[2] / "pytest-1/test_a0/data.csv")
        self.new(folders[2] / "pytest-1")
        out = self.clean("--apply")
        self.gone(folders[0], folders[2] / "pytest-0", targets[0], targets[1])
        self.here(folders[1] / "pytest-0", folders[1] / "pytest-1", folders[2] / "pytest-1/test_a0/data.csv", targets[2] / "debug/liba.d")
        self.assertIn("stay: 2, test runs in a worktree, and git does not ignore them", out)
        self.clean("--apply")
        self.here(targets[2] / "debug/liba.d")

    def test_a_folder_inside_a_worktree_is_no_place_of_its_own(self):
        repo = self.repo(ignore="nothing\n")
        target = self.target(repo / "part")
        for folder in (repo / "part", target):
            self.assertIn("0 worktrees and clones, 0 Rust targets", self.clean("--apply", folder=folder))
        self.here(target / "debug/deps/liba.rlib")

    def test_a_link_to_a_whole_output_keeps_it(self):
        """A second worktree often borrows the node_modules of the first."""
        one, two, three = self.repo("one"), self.repo("two"), self.repo("three")
        modules, target, goes = self.modules(one), self.target(two), self.target(three)
        (two / "node_modules").symlink_to(modules)
        self.file(self.home / "tools/x")
        (self.home / "tools/debug").symlink_to(target / "debug")
        out = self.clean("--apply")
        self.here(modules / "left/index.js", target / "debug/deps/liba.rlib", target / "CACHEDIR.TAG")
        self.gone(goes, target / "x86_64-unknown-linux-gnu/release/deps")
        self.assertIn(f"a link leads to it: {two}/node_modules", out)

    def test_a_file_with_a_link_elsewhere_frees_nothing(self):
        repo = self.repo()
        self.file(self.home / ".store/big", "x" * 50_000_000)
        modules = self.modules(repo)
        os.link(self.home / ".store/big", modules / "left/big")
        report = self.clean("--max-gb", "0.01")
        self.assertRegex(report, r"may go: 0\.0 MB")
        (self.home / ".store/big").unlink()
        self.assertIn("50.0 MB are due", self.clean("--max-gb", "0.01", code=1))

    def test_half_deleted_it_is_still_known(self):
        target = self.target(self.repo())
        names = sorted(str(path.relative_to(target)) for path in target.rglob("*"))
        output = clean.Output("Rust target", str(target), clean.rust_parts(str(target), set(os.listdir(target))), "CACHEDIR.TAG")
        marks = {".rustc_info.json", "debug/.fingerprint", "x86_64-unknown-linux-gnu/release/.fingerprint"}
        self.assertEqual((set(output.parts[-4:-1]), output.parts[-1]), (marks, "CACHEDIR.TAG"))
        tree = clean.Tree(str(target.parent), time.time() + DAY)
        builds = clean.Builds.__new__(clean.Builds)
        builds.keep, builds.linked, builds.targets, builds.inodes = [], {}, {}, {}
        builds.scan(tree, output, {str(target)})
        self.file(target / "debug/deps/liba.rlib", "somebody builds again")
        with self.assertRaises(OSError):
            clean.remove(output)
        self.here(target / "CACHEDIR.TAG", target / "debug/.fingerprint", target / "debug/deps/liba.rlib")
        self.assertIn("debug/deps", names)

    def test_a_read_only_folder_goes_too(self):
        modules = self.modules(self.repo())
        (modules / "left").chmod(0o555)
        self.clean("--apply")
        self.gone(modules)


class TheRun(Case):
    def test_more_than_the_limit_deletes_nothing(self):
        target = self.target(self.repo())
        self.state["containers"] = [container("old", "exited", ended=60)]
        for words in ((), ("--apply",)):
            out = self.clean("--max-gb", "0.00005", *words, code=1)
            self.assertRegex(out, r"PROBLEM .* are due, more than --max-gb .*when a person agrees")
        self.here(target / "debug/deps/liba.rlib")
        self.assertEqual(len(self.state["containers"]), 1)
        self.clean("--max-gb", "1", "--apply")
        self.gone(target)

    def test_without_the_list_of_what_is_used_nothing_goes(self):
        target = self.target(self.repo())
        broken = {
            "docker does not answer": {"fail": {"docker ps": [1, "Cannot connect to the Docker daemon"]}},
            "docker talks to another computer": {"host": "ssh://server"},
            "the crontab cannot be read": {"fail": {"crontab": [1, "disk error"]}},
            "Docker is part of a swarm": {"swarm": "active"},
        }
        for said, change in broken.items():
            self.state.update(fail={}, host="unix:///x", swarm="inactive")
            self.state.update(change)
            said = said if "talks" not in said else "the docker command talks to ssh://server"
            self.assertIn(f"PROBLEM {said}", self.clean("--apply", code=1))
        self.assertIn("PROBLEM Docker is part of a swarm", self.clean("--apply", "--no-docker", code=1))
        self.state.update(fail={}, swarm="inactive")
        if os.path.isdir("/proc/self/fd"):
            said, change = "list of processes cannot be read", "clean.os.readlink = lambda path: open('/none')"
        else:  # a Mac
            said, change = "list of open files cannot be read", "old = clean.tool; clean.tool = lambda name: name != 'lsof' and old(name) or None"
        self.assertIn(said, self.clean("--apply", code=1, change=change))
        self.here(target / "debug/deps/liba.rlib")
        self.state["fail"] = {"docker ps": [1, "Cannot connect to the Docker daemon"]}
        self.clean("--apply", "--no-docker")
        self.gone(target)

    def test_one_run_at_a_time_and_not_for_ever(self):
        import fcntl
        target = self.target(self.repo())
        self.log.parent.mkdir(parents=True)
        with open(self.log.parent / "lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn("another run is still at work", self.clean("--apply", code=1))
        for minutes in ("0.0001", "0.0005", "0.002"):  # in the middle of whatever it does then
            self.assertIn(f"the {minutes} minutes are over", self.clean("--apply", "--minutes", minutes, code=1))
        self.here(target / "debug/deps/liba.rlib")

    def test_the_priority_is_the_lowest(self):
        disk = "clean.run(['ionice', '-p', str(clean.os.getpid())]).stdout" if shutil.which("ionice") else "'idle'"  # a Mac has none
        out = self.clean(change=f"clean.Run.main = lambda self: print(clean.os.nice(0), {disk}) or 0")
        self.assertEqual(out.split()[0], "19")
        self.assertIn("idle", out)

    def test_a_disk_that_stays_full_needs_somebody(self):
        self.assertIn("less than 100 % of the disk", self.clean("--apply", "--min-free", "100", code=1))

    def test_a_short_disk_shows_the_largest_folders_and_a_good_night_reads_nothing(self):
        target = self.target(self.repo())
        big = self.home / "data/market/days"  # all of it is in one folder far down: that one is named
        for number in range(12):
            self.file(big / f"{number}/a.bin", bytes(1_000_000))
        self.file(self.home / ".models/base/weights.bin", bytes(5_000_000))
        self.file(self.home / "web/node_modules/one/big.js", bytes(3_000_000))
        for number in range(12):
            self.file(self.home / f"notes{number}/a", bytes(500_000))
        out = self.clean("--apply", "--no-docker", "--min-free", "100", code=1)
        self.gone(target)
        lines = out.partition("The largest folders that stay\n")[2].split("free on the disk")[0].strip().splitlines()
        lines = lines[:next(number for number, line in enumerate(lines) if line.startswith("took"))]
        self.assertEqual(len(lines), 10)
        self.assertRegex(lines[0].strip(), rf"^12\.\d MB  {big} \(last change {time.strftime('%Y')[:2]}\d\d-\d\d-\d\d\)$")
        self.assertIn(f"{self.home}/.models/base (", lines[1])
        self.assertIn(f"{self.home}/web/node_modules (", lines[2])  # what a tool made is one thing
        self.assertIn("The largest folders\n", self.clean("--min-free", "100"))  # the report shows them too, and is no problem
        self.assertIn("(the time was over", self.clean("--min-free", "100", "--minutes", "0.08", change="clean.Run.work = lambda *words: None"))
        self.assertNotIn("largest", self.clean("--apply", change="clean.largest = None"))

    def test_docker_is_among_the_largest(self):
        change = f"clean.DOCKER = {str(self.home)!r}"
        self.assertRegex(self.clean("--min-free", "100", change=change), r"70\.0 GB  Docker: images 70\.0 GB\n")

    def test_through_ssh_and_as_a_check_before_a_schedule(self):
        """`ssh <login> python3 - < clean.py`, and `! python3 clean.py --apply`: 0 only when somebody has to look."""
        self.file(self.tmp / "state.json", json.dumps(self.state))
        with open(SCRIPT) as script:
            run = subprocess.run([sys.executable, "-", str(self.code)], stdin=script, env=self.env, capture_output=True, text=True)
        self.assertEqual((run.returncode, run.stderr), (0, ""), run.stdout)
        self.assertIn("all is well", run.stdout)
        check = f"! {sys.executable} {SCRIPT} --apply --min-free %s {self.code}"
        self.assertEqual(subprocess.run(["sh", "-c", check % 0], env=self.env, capture_output=True).returncode, 1)
        self.assertEqual(subprocess.run(["sh", "-c", check % 100], env=self.env, capture_output=True).returncode, 0)

    def test_wrong_use(self):
        for words in (["--days", "0"], ["--delete"], ["/no/such/folder"]):
            run = subprocess.run([sys.executable, str(SCRIPT), *words], env=self.env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 2, run.stdout)

    def test_lsof_where_there_is_no_proc(self):
        self.file(self.bin / "lsof", f"#!/bin/sh\necho p$PPID; echo n{self.code}/a/file; echo 'nTCP 1->2'; exit 1\n").chmod(0o755)
        target = self.target(self.repo("a"))
        gone = self.target(self.repo("b"))
        no_proc = "real_dir = clean.os.path.isdir; clean.os.path.isdir = lambda path: path != '/proc/self/fd' and real_dir(path)"
        self.clean("--apply", change=no_proc)
        self.here(target)
        self.gone(gone)
        self.file(self.bin / "lsof", "#!/bin/sh\nexit 1\n").chmod(0o755)
        self.assertIn("the list of open files cannot be read", self.clean("--apply", change=no_proc, code=1))


class DockerThings(Case):
    def left(self, kind: str) -> set[str]:
        return {one.get("Name", one["Id"] if "Id" in one else "").lstrip("/") for one in self.state[kind]}

    def tags(self) -> set[str]:
        return {tag for one in self.state["images"] for tag in one["RepoTags"] or [one["Id"][7:10]]}

    def test_a_container_counts_from_the_time_it_stopped(self):
        self.state["containers"] = [container("runs"), container("just-stopped", "exited", ended=0.01, made=30), container("old", "exited", ended=8),
                                    container("never-started", "created", made=20), container("new", "created", made=1), container("dead", "dead", ended=9),
                                    container("paused", "paused"), container("wanted", "exited", ended=80)]
        self.assertIn("container old (stopped", self.clean("--keep", "want*"))
        self.clean("--apply", "--keep", "want*")
        self.assertEqual(self.left("containers"), {"runs", "just-stopped", "new", "paused", "wanted"})
        self.assertNotIn("-f", " ".join(self.calls()).split())  # never with force

    def test_images(self):
        self.state["images"] = [
            image("a1", "app:1", days=60, pulled=False), image("a2", "app:2", days=20, pulled=False), image("a3", "app:3", days=9, pulled=False),
            image("b1", "python:3.11", days=8), image("b2", "python:3.13", days=2, made=70), image("b3", "python:3.12", days=3, made=90),
            image("c1", "only:one", days=300, pulled=False), image("d1", days=8, pulled=False), image("d2", days=2, pulled=False),
            image("e1", "tool:1", days=50), image("e2", "tool:2", days=40), image("f1", "db:16", days=50), image("f2", "db:17", days=9),
            image("91", "localhost:5000/x:1", "x:1", days=50), image("92", "localhost:5000/x:2", days=9)]
        self.state["containers"] = [container("t", image=self.state["images"][9]["Id"]), container("d", "exited", ended=1, ref="db:16")]
        out = self.clean()
        self.assertIn("at most 15.0 GB", out)
        self.state["spare"] = "7GB (9%)"  # the three share layers
        self.assertIn("at most 7.0 GB", self.clean())
        self.clean("--apply")
        # built here waits for 30 days; pulled for 7, from the day it came here; the newest of a repository and what a container has stay
        self.assertEqual(self.tags(), {"app:2", "app:3", "python:3.13", "python:3.12", "only:one", "d20", "tool:1", "tool:2", "db:16", "db:17",
                                       "localhost:5000/x:1", "x:1", "localhost:5000/x:2"})
        self.assertIn("docker image rm --no-prune app:1 ", self.calls())

    def test_an_image_seen_in_use_waits_again(self):
        """Docker does not say when an image was last used. The script remembers what it saw."""
        self.state["images"] = [image("a1", "loop:1", days=50), image("a2", "loop:2", days=9)]
        self.state["containers"] = [container("loop", image=self.state["images"][0]["Id"])]
        self.clean("--apply")
        self.state["containers"] = []
        self.clean("--apply")
        self.assertEqual(self.tags(), {"loop:1", "loop:2"})
        self.clean("--apply", change="clean.now = lambda: real() + 18 * 86400")
        self.assertEqual(self.tags(), {"loop:2"})

    def test_an_image_without_a_date_here_counts_from_the_first_look(self):
        """The older image store does not say when an image was pulled, only when somebody built it."""
        for key, tag, made in (("a1", "py:1", 300), ("a2", "py:2", 100)):
            one = image(key, tag, days=made, Metadata={"LastTagTime": "0001-01-01T00:00:00Z"})
            del one["Descriptor"], one["Identity"]
            self.state["images"].append(one)
        self.clean("--apply")
        self.assertEqual(self.tags(), {"py:1", "py:2"})
        self.state["images"].append(image("a3", "py:3", days=-1))  # it comes a day later
        self.clean("--apply", change="clean.now = lambda: real() + 18 * 86400")
        self.assertEqual(self.tags(), {"py:3"})

    def test_volumes(self):
        def volume(name: str, days: float, **more) -> dict:
            return {"Name": name, "CreatedAt": ago(days), "Driver": "local", "Options": None, "Labels": {"com.docker.volume.anonymous": ""}, **more}
        used, stopped, old, new, remote = (letter * 64 for letter in "abcde")
        self.state["volumes"] = [volume(used, 50), volume(stopped, 50), volume(old, 50), volume(new, 1), volume(remote, 50, Options={"type": "nfs"}),
                                 volume("pgdata", 400)]
        self.state["containers"] = [container("a", Mounts=[{"Type": "volume", "Name": used, "Source": "/v"}]),
                                    container("b", "exited", ended=1, Mounts=[{"Type": "volume", "Name": stopped, "Source": "/v"}])]
        self.assertIn("only reported: volume pgdata: 2.0 GB", self.clean("--apply"))
        self.assertEqual(self.left("volumes"), {used, stopped, new, remote, "pgdata"})
        self.state["containers"] = []
        self.clean("--apply")  # seen in use a moment ago
        self.assertEqual(self.left("volumes"), {used, stopped, new, remote, "pgdata"})

    def test_networks(self):
        def network(name: str, days: float = 50, compose: bool = True, **more) -> dict:
            labels = {"com.docker.compose.network": "default"} if compose else {}
            return {"Id": f"net-{name}", "Name": name, "Created": ago(days), "Labels": labels, "Containers": {}, **more}
        self.state["networks"] = [network("bridge", compose=False), network("host", compose=False), network("none", compose=False), network("old"),
                                  network("new", 1), network("proxy", compose=False), network("of-stopped"), network("by-id"), network("busy", Containers={"x": {}})]
        self.state["containers"] = [container("a", "exited", ended=1, HostConfig={"NetworkMode": "of-stopped"},
                                              NetworkSettings={"Networks": {"alias": {"NetworkID": "net-by-id"}}})]
        self.assertIn("only reported: network proxy", self.clean("--apply"))
        self.assertEqual(self.left("networks"), {"bridge", "host", "none", "new", "proxy", "of-stopped", "by-id", "busy"})

    def test_build_cache_counts_from_the_last_use(self):
        def record(last: float, **more) -> dict:
            return {"CacheType": "regular", "CreatedAt": ago(300), "LastUsedAt": ago(last), "InUse": "false", "Shared": "false", "Size": "3GB", **more}
        self.state["cache"] = [record(9), record(2), record(9, InUse="true"), record(9, Shared="true"), record(9, LastUsedAt="")]
        self.assertIn("6.0 GB  build cache 2 records", self.clean())
        self.assertNotIn("prune", " ".join(self.calls()))
        self.clean("--apply")
        self.assertIn("docker builder prune --force --filter until=168h [here]", self.calls())  # the builder of this Docker, whatever is chosen

    def test_a_refusal_of_docker_is_no_problem_and_a_failure_is_one(self):
        self.state["containers"] = [container("old", "exited", ended=9), container("older", "exited", ended=10)]
        self.state["fail"] = {"docker container rm id-old": [1, "cannot remove: container is running"]}
        self.assertIn("container old stays", self.clean("--apply"))
        self.state["containers"].append(container("older", "exited", ended=10))
        self.state["fail"] = {"docker container rm id-old": [1, "input/output error"]}
        self.assertIn("PROBLEM container old stays", self.clean("--apply", code=1))

    @unittest.skipUnless(HOSTED and shutil.which("docker"), "deletes on the real Docker: only on a machine of GitHub")
    def test_the_real_docker(self):
        def docker(*words: str, **more) -> str:
            return subprocess.run(["docker", *words], check=True, capture_output=True, text=True, **more).stdout.strip()
        (self.bin / "docker").rename(self.bin / "stand-in")
        (self.bin / "crontab").unlink()
        (self.bin / "crontab").symlink_to("stand-in")
        built = []
        for number in range(3):
            docker("build", "-q", "-t", f"clean-test:{number}", "-", input=f"FROM scratch\nLABEL n={number}\nCMD [\"/x\"]\n")
            built.append(docker("image", "inspect", "-f", "{{.Id}}", f"clean-test:{number}"))
            time.sleep(1.1)
        docker("create", "--name", "clean-test-new", "-v", "/data", "clean-test:0")
        docker("volume", "create", "clean-test-named")
        nameless = docker("volume", "create")
        docker("network", "create", "--label", "com.docker.compose.network=x", "clean-test-net")
        docker("network", "create", "clean-test-hand")
        words = ("--apply", "--built-days", "7")
        self.clean(*words, change="clean.now = real")  # all of it is new
        self.assertEqual(len(docker("image", "ls", "-q", "clean-test").split()), 3)
        out = self.clean(*words)
        self.assertEqual(set(docker("image", "ls", "--format", "{{.Tag}}", "clean-test").split()), {"0", "2"}, out)  # 0 had a container, 2 is the newest
        self.assertNotIn("clean-test-new", docker("ps", "-a", "--format", "{{.Names}}"))
        volumes = docker("volume", "ls", "-q").split()
        self.assertIn("clean-test-named", volumes)
        self.assertNotIn(nameless, volumes)
        networks = docker("network", "ls", "--format", "{{.Name}}").split()
        self.assertIn("clean-test-hand", networks)
        self.assertNotIn("clean-test-net", networks)


class PackageCaches(Case):
    def setUp(self):
        super().setUp()
        for name in ("uv", "pnpm"):
            self.state[name] = str(self.home / f".cache/{name}")
            self.file(self.home / f".cache/{name}/x")

    def test_the_tools_clean_their_own_cache(self):
        self.assertIn("would run: uv cache prune", self.clean())
        self.assertFalse([call for call in self.calls() if "prune" in call])
        self.clean("--apply")
        self.assertEqual([call.strip() for call in self.calls() if "prune" in call], ["uv cache prune", "pnpm store prune"])

    def test_not_one_that_is_in_use(self):
        with open(self.home / ".cache/uv/x"):
            self.assertIn(f"stays: {self.home}/.cache/uv: in use", self.clean("--apply"))
        self.assertEqual([call.strip() for call in self.calls() if "prune" in call], ["pnpm store prune"])

    def test_a_failure_needs_somebody_and_a_lock_does_not(self):
        self.state["fail"] = {"uv cache prune": [2, "error: timed out waiting for the lock of the cache"]}
        self.assertIn("another run of the tool holds the cache", self.clean("--apply"))
        self.state["fail"] = {"uv cache prune": [2, "error: disk"]}
        self.assertIn("PROBLEM `uv cache prune` failed: error: disk", self.clean("--apply", code=1))

    def test_the_limit_ends_the_command_of_a_tool(self):
        self.state["slow"] = 30
        grows = "count = iter(range(0, 10**15, 10**12)); clean.Run.free = lambda self: next(count)"
        began = time.time()
        self.assertIn("the limit of this run is reached while `uv cache prune` ran", self.clean("--apply", code=1, change=grows))
        self.assertLess(time.time() - began, 25)


if __name__ == "__main__":
    unittest.main()
