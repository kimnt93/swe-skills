---
name: disk-cleanup
description: "Free disk space on a build computer: 'the disk is full', prune Docker (images, containers, volumes, networks, build cache), old build output, package caches; once or every night. To clean up a diff use deslop."
metadata:
  group: process
  summary: "Free disk space: old build output, unused Docker things and package caches"
---

# Disk clean-up

`<this skill>/scripts/clean.py` deletes what a build or a download makes again, when nothing uses it and nobody touched it for
7 days. It knows each thing by a mark of the tool that made it. Everything else stays, whatever its name is.

## Steps

`<this skill>` is the folder of this `SKILL.md`. The script needs only Python 3.9, on Linux or macOS.

1. **Report.** It changes nothing. It looks in the home folder and in `~/.cache`. Name the folders with the worktrees when they
   lie elsewhere, or when the home is large: other hidden folders in it, such as `~/.tool`, are looked at only when you name them.

   ```bash
   python3 <this skill>/scripts/clean.py [folder ...]
   ```

2. **Show the person the sums and what is large, and wait for a yes.** On a computer that others use, the yes comes from
   whoever looks after it. Something in the list is still wanted: `--keep <path, folder name, image, container ...>`.
3. **Delete** with the same options and `--apply`. The log with every deletion is `~/.local/state/disk-cleanup/clean.log`.

Another computer needs nothing but Python: `ssh <login> python3 - --apply < <this skill>/scripts/clean.py`.

More than 100 GB due (`--max-gb`) deletes nothing. That is usual on the first run on a full disk: show the report, and after the
yes run it once with the number it prints. Leave the limit of the nightly run as it is.

`--help` has all options, and what counts as build output.

## It never deletes

- a file it does not know, also beside the build output in a `target`, `.venv` or `node_modules` (see the limit below); anything
  that git tracks or does not ignore, and any folder of pytest runs that holds something else;
- what a process, a container, a cron line, a service, a mount or a link from elsewhere uses;
- a Docker volume with a name (often a database: it is only reported), the newest image of each repository, a network that a
  person made. An image that was built here waits 30 days (`--built-days`), because nobody can pull it again;
- anything at all on a member of a Docker swarm, or when it cannot list what is in use.

Two things go only in `~/.cache` and in the folders that you name:

- a Rust target outside every worktree that cargo marked, when nothing in it was changed and none of its programs was read for 7
  days. A `node_modules` or a Python environment there stays: nothing proves that it is left over;
- each old run in a `pytest-of-<user>` folder, with all that the tests made in it, also repositories. In a worktree only where
  git ignores it.

**The limit:** it knows a file that somebody put into build output by its place, by its name, or because no Python package lists it.
In a package of `node_modules`, in what a Rust build script or `cargo doc` wrote, in a cache and deep in the output of Next.js,
Gradle or Expo nothing tells it apart: after 7 days without a change or a reading it goes with the rest. Keep nothing there.

Do not go around it with `docker system prune`, `docker volume prune -a`, `rm -rf` or `make clean`: they ask none of this.

## Every night, without tokens

The exit code is the contract: **0 all is well, anything else: somebody has to look.** So a plain timer can run it, and a bot's
schedule can run it as the check before it starts, so that the bot wakes only when it failed. In Orca the run goes on when that
check ends with 0, so turn it round, and give it more seconds than `--minutes` allows (30 by default):

```bash
ORCA automations create ... --precheck '! python3 <this skill>/scripts/clean.py --apply' --precheck-timeout 2100
```

## When it did not end with 0

Read the lines with `PROBLEM` in the log, then run the report.

| It says | Do |
|---|---|
| `are due, more than --max-gb` | nothing was deleted: find out what grew, then step 2 |
| `less than 10 % of the disk ... is free` | the rest is no old build output: show the person the ten largest folders, which stand below that line, and delete none of them yourself |
| `docker does not answer` | nothing was deleted: start Docker, or `--no-docker` where it is never used |
| `the ... minutes are over` | name fewer folders, or raise `--minutes` |
| `another run is still at work` | look at that process first |
