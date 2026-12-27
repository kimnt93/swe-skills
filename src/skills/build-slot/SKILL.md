---
name: build-slot
description: "Before a heavy compile, image build, make target or test run in any language, when jobs fill a machine, or to register a computer for builds: `@PLUGIN@-build-slot <command>` waits for a slot, `--there` uses another computer."
metadata:
  group: process
  summary: "Limit heavy builds on a shared machine, or run them on another one: @PLUGIN@-build-slot <command>"
---

# Build slot

Two heavy builds run at once on this machine, and up to two more while it has room; the others wait in arrival order. They
count per user, or for all users together where [the team's list](references/another-computer.md#the-places) says so: then there
are never more. Builds and heavy tests share one [memory limit](#memory).

```bash
@PLUGIN@-build-slot --there <command> [args...]      # more than a minute or 2 GB: on another computer, else here
@PLUGIN@-build-slot <command> [args...]              # another heavy build: waits for a slot here
@PLUGIN@-build-slot --no-slot <command> [args...]    # other heavy tests: here at once, under the memory limit
@PLUGIN@-build-slot --memory 3G ...                      # with each of these: this one run gets no more than that
```

The command runs as given, with no shell (for `&&` or a pipe, make one call per command), and its exit code is returned.
`--status` prints the slots, whether there is room for one more build, how long work waited for a processor and the jobs for
the disk, who is in the queue, the memory in use and how much of it is files; `--help` prints the settings and the details.
Not found? Run the script by its full path,
`python3 "<skill-dir>/scripts/@PLUGIN@-build-slot.py"` (`python` or `py` on Windows, `<skill-dir>` is this file's directory), and
tell the user `make install` puts the command in `~/.local/bin`.

## Steps

0. **The full check of a repository (`make verify`, all its tests) runs once, in its CI, not here.** While you code, run the
   tests of what you changed. Then open the pull request and wait with `gh pr checks <pr> --watch`: that costs this machine
   nothing. What CI does not run (`.github/workflows/` shows what it does), and everything in a repository without CI, runs
   here, once, on the committed head.
1. Before you run a build, a `make` target or a build script, decide whether it is heavy: read what it runs (its
   prerequisites and the scripts it calls).
2. Heavy: take the first of these that fits.
   - **More than a minute or 2 GB, a build or tests:** `--there`. Another computer runs it when it has a place, unless that one is
     full of work while a slot is free here. Else it waits in the queue here. [Some commands](#another-computer) cannot go there.
   - **Any other compile:** in a slot here, without an option.
   - **Any other heavy tests:** `--no-slot` ([the table](#what-to-run-through-a-slot) tells the two apart).

   Here, at most two heavy jobs at once for you and the agents you started together; with less than 4 GB available in
   `--status`, wait before you start another.
3. Long, or it may wait for a slot: run it in the background (below). Waiting counts toward a command's timeout.
4. While it waits: do not bypass the queue or start a second copy. A cancelled and rerun command goes to the back of
   the queue. The one reason to cancel it is the line `a place is free on ...`, which comes after ten seconds when another
   computer could run it: then start it with `--there`, unless it cannot go there.
5. An agent does what its brief says, so copy this passage word for word into every brief for an agent that builds or tests:

   ```text
   Run the tests of what you changed; the full check runs in CI. Start every build or test run of more than a minute with
   `@PLUGIN@-build-slot --there <command>`: another computer runs it when it has a place, else this one does, in its queue.
   What is shorter, or needs the git history, a secret or a service of this computer, stays here: a compile with
   `@PLUGIN@-build-slot <command>`, heavy tests with `@PLUGIN@-build-slot --no-slot <command>`.
   A run that may take a lot of memory gets a limit of its own: `--memory 3G` before the command in any of these calls, no
   `systemd-run`. If the project has a `logic.json`: `@PLUGIN@-logic-gate run --full --there` takes the full logic check there by
   itself, and needs no git history there.
   ```

## Run in the background, check, cancel

- **Run:** start it with your harness's background run, or from a shell:
  `@PLUGIN@-build-slot <command> > build.log 2>&1 & echo $!` (the printed number is the wrapper's pid).
- **Check:** read `build.log` (the queue position comes first) and `@PLUGIN@-build-slot --status`, which lists each
  busy slot's program, wrapper pid and build pid, and the waiters.
- **Cancel:** stop the background task, or `kill <wrapper pid>` (SIGTERM). Waiting, it leaves the queue; building, it
  stops the build it started and frees the slot once the build is gone, then exits `143`. Stopping its whole process
  group, as `timeout <seconds> @PLUGIN@-build-slot ...` does, works too.
- **A foreground timeout may not cancel:** some harnesses move a timed-out command to the background instead. Check
  `--status` and cancel it as above.
- **Never `kill -9` the wrapper alone:** the build keeps running and holds its slot. If it happened, `--status` shows
  `wrapper gone` with the build pid: `kill <build pid>` (only a build you started) frees the slot.
- **Windows:** `Stop-Process -Id <wrapper pid>` or `taskkill /F /PID <wrapper pid>` ends the build and frees the slot.

## Another computer

`--there` copies this worktree to a computer of the team's list, runs the command in the same folder there, and returns its
output and its exit code. It takes a computer with a free place and enough free memory. Do not pick one yourself, and do not
ask a bot first; `--there --status` shows them (a high load average alone says nothing). Without a list, or when none takes
it, the command runs here, in the queue, and one line says why; `--only-there` exits `75` instead. The same happens when work
over there waited for a processor half of the last minute or more, while a slot is free here and nobody waits for it: here it is
done sooner. A computer that is busy with other work still takes builds when these get their share: `--there --status` says which
number counts. With `--on <name>` the command goes there all the same.

- **Worth the way:** a compile or a test run of more than a minute or 2 GB. Each call costs some seconds, the line may carry
  no more than 1 MB per second, and the first build of a repository there starts from nothing.
- **Stays here:** a command that needs a secret, the git history, an absolute path, a database or another service of this
  machine, or a fixed port such as 3000, which may belong to a service over there; one that fetches from a private repository
  with another tool than Cargo; and one with hundreds of MB to send.
- **Copied:** every file that git tracks and every new one that it does not ignore, as they are now; later only what differs.
  **Never copied:** `.git`, ignored files, and files with a secret's name (`.env`, `*.pem`), also tracked ones.
- **The copy there belongs to the repository,** and one worktree after the other takes it over. What your last command left
  there is gone when another worktree came since; only crates stay that Cargo had loaded. So what belongs together goes into
  one call: `@PLUGIN@-build-slot --there sh -c 'npm ci && npm run build'`.
- **Private repositories in `Cargo.lock`:** nobody has a login there, so Cargo gets the locked revision from its cache here,
  when the computer takes that repository too. If the last line says that `--there` is the cause, run the command here.
- **Other checkouts beside this one** go along by themselves, by the same rules, when a manifest of the worktree names them by
  path: `Cargo.toml`, `pyproject.toml` (`tool.uv.sources`), `package.json`, `go.mod` or `go.work`. So do those that they name.
  `--with ../data` is for one that no manifest names, as when a script reads it. When one is in no git worktree, or the computer
  does not take its repository, the command runs here, and the line names it.
- **Comes back** only what `-o <path>` names: a report or a log. Never bring back a program, `target`, `node_modules` or
  `.venv`, and never copy them there: the other system is not the same.
- **Cancel** it like any other command: it ends there too, also when the connection is closed, or silent for three minutes.
- **`69`:** the computer was lost while the command ran. Run it once more; the second time, report it.
- **The whole logic check** goes there with an option of its own, `@PLUGIN@-logic-gate run --full --there`. Put no
  `@PLUGIN@-build-slot` in front of `@PLUGIN@-logic-gate`: it takes a slot for each of its builds by itself. In front of it this command
  holds no slot, and with `--there` it refuses (`64`) and shows the right call.
- **A make target that calls `@PLUGIN@-build-slot`** needs the command there too. In a job that was sent it takes no second
  place and sends nothing on.

Only the computers of the list are contacted. **A new one needs the yes of the owner first**, also when somebody can log in to
it already: a server that must never run a build may be in reach, too. `@PLUGIN@-cli computers add` registers it, and
[this page](references/another-computer.md#register-a-computer) says how, what a computer needs, and what `--status` tells.

## Memory

On Linux, when the user's systemd has a slice `jobs.slice` with a `MemoryMax` (`SWE_JOBS_SLICE` names another one, empty turns
it off), every command runs in it. When the jobs together reach the limit, the kernel ends the largest one, and neither you
nor the others. It exits `137` and says `the command was ended for memory`. Then do not just start it again: look at
`--status`, wait for the others, or run it with fewer jobs or test workers. Without that slice nothing limits the memory:
`--status` says so.

**A run that may take too much,** such as a test that loads a whole data set, gets a limit of its own with `--memory 3G`, also
together with `--no-slot` or `--there`. When it reaches that, it alone ends, with `137` and a line that names its own limit. A
script may start several such runs, each with its limit. Over there the computer's limit for a job counts, and one that gives a
job less does not get it. Put no `systemd-run` in front of the call or inside it: use `--memory`, which leaves the run in the
limit that all share.

What a build writes to a folder in memory (a tmpfs, as `/tmp` is on many systems) counts there, too, and stays after the job
until somebody deletes it. So build in the worktree, or in a folder on the disk that you delete with the job. There `pytest` (7.3
and later) deletes the `tmp_path` of each test that passed; what a failed or an ended test leaves goes some runs later. To keep all
files: `PYTEST_ADDOPTS='-o tmp_path_retention_policy=all'`, with `--there` also `-e PYTEST_ADDOPTS`.

What Docker runs, and an emulator, is not in the slice.

## What to run through a slot

| Language / tool | Through a slot | Without: `--no-slot` when it is heavy |
|---|---|---|
| Rust | `cargo build`, `cargo check`, `cargo clippy`, `cargo test --workspace --no-run`, `maturin build --release`, `maturin develop` | then `cargo test --workspace` (may still compile a little, such as doctests); `cargo fmt` |
| Go, when measured heavy | `go build ./...`, `go test -c -o <dir>/ ./...` (compiles the tests) | then `go test ./...`; `gofmt` |
| C/C++ | `cmake --build build`, `make -j6 build`, `ninja -C build` | `ctest --test-dir build`; `clang-format` |
| TypeScript/JavaScript, when large | `npm run build` (`next build`, `vite build`, `tsc -b`) | `npm test`, `eslint`, a small `tsc --noEmit` |
| Python with native code | `pip install .` or `uv build` of a package that compiles, `python -m build` | pure-Python installs, `pytest`, `ruff` |
| Java/Kotlin | `./gradlew assemble testClasses --max-workers=6`, `mvn -T 6 test-compile` | then `./gradlew test`, `mvn surefire:test` |
| Containers | `docker build -t <image> .` | `docker run` |
| Mobile apps | `./gradlew assembleRelease` (Expo, React Native), `expo prebuild`, the first `npm install` of an app; `mobile-build` does it for you | `adb`, a virtual device, `mobile-testing` runs |

Any other heavy build works the same way. The wrapper limits the jobs of Cargo, CMake and Go unless you set them; give other
tools their own limit: `make -j6`, `ninja -j6`, `--max-workers=6`, `mvn -T 6`, `bazel build --jobs=6`. `docker build` runs in
the Docker daemon, which the slot does not limit.

## Builds started by make or a script

More than a minute: `--there` in front of the whole call, as for any other command. Here:

1. **It only builds** (heavy): wrap the whole call: `@PLUGIN@-build-slot make build`.
2. **It mixes a build with tests or lint** (such as `verify`) **and the Makefile has the `BUILD_SLOT` prefix
   variable:** pass the command, so all of it is under the memory limit and only the prefixed compile lines take a slot:
   `@PLUGIN@-build-slot --no-slot make verify BUILD_SLOT=@PLUGIN@-build-slot`.
3. **It mixes them without the variable:** wrap the whole `make` call and accept that the slot is held during the
   tests. Edit the project's Makefile only when your task includes it.

`make -n` shows a target's lines, but it still runs lines marked `+` or that call `$(MAKE)`. Never wrap `make` in a slot and
also pass `BUILD_SLOT`: the inner calls reuse the outer slot. The Makefile convention, empty by default so people and CI run
unchanged:

```make
BUILD_SLOT ?=

verify:
	$(BUILD_SLOT) cargo test --workspace --no-run
	cargo test --workspace
```

## Settings and exit codes

`@PLUGIN@-build-slot --help` lists them. The ones you meet: `SWE_BUILD_SLOT_TIMEOUT=<seconds>` gives up waiting and exits
`75` without running the command; `143` means it was cancelled; `137` that it was ended for memory or killed; every other
code but [`69`](#another-computer) is the command's own. Leave `SWE_BUILD_SLOT_MAX` alone: who sets it gets exactly that number
of builds at once, also when there is room for more.

## Caveats

- The queue keeps the program's name, never its arguments, readable by you only (Linux and macOS).
- **Linux and macOS:** a background daemon the build starts (a compiler cache server, a build daemon) holds the slot
  until it exits: start such a daemon before the build, with `--no-slot`.
- **In the slice** such a daemon outlives its job, and its memory counts until it exits: `--status` names it; stop one that
  you started. It ends with the job when that is ended for memory. The server of `sccache` is started beside the jobs for you.
- **That server works for all builds,** so it keeps the user's store, not one of the job that came first. Another folder
  stands in `~/.config/sccache/config` (`dir` under `[cache.disk]`): `SCCACHE_DIR` does not move it. A job that needs a cache
  of its own sets `SCCACHE_SERVER_PORT` to a free port.
  It never ends by itself. After a change of that file or an update of `sccache`: `sccache --stop-server`, while nobody builds.
  A server that already runs there is used, also one that you run as a service: put that service in the slice.
- **Windows:** the command is the `@PLUGIN@-build-slot.cmd` launcher. `.cmd` and `.bat` tools such as `npm` are run by
  `cmd.exe`, which reads `& | < > ^ %` in their arguments: pass plain arguments only.
