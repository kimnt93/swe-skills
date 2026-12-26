# The computers of `--there`

For whoever looks after the computers. An agent that only wants to build needs [the skill](../SKILL.md#another-computer).

## Register a computer

`@PLUGIN@-cli computers` keeps one [list](#the-list) the same on all computers and opens the logins between them. Run it where
you can log in to all of them:

```bash
@PLUGIN@-cli computers add big --ssh big --takes 'some-org/*' --sends   # --ssh is your own login there, as you use it
@PLUGIN@-cli computers add desk --here --takes 'some-org/*' --address desk.example   # the one you are on takes builds, too
@PLUGIN@-cli computers          # shows the list
@PLUGIN@-cli computers check    # tries every way with a small job, and names what is missing; it changes nothing
@PLUGIN@-cli computers apply    # makes every computer as the list says
@PLUGIN@-cli computers remove big
```

**A new computer needs the yes of the owner, each time.** A login that works is no yes: the same user may reach a server that
must never run a build. So `add`, `apply` and `remove` first show each step on each computer, and wait for a yes at the
terminal. An agent has no terminal: run the command, show the owner what it printed, and only after the yes run it again with
`--yes`.

- **Which ways:** from each computer that sends builds (`--sends`: agents live there) to each other one that takes them
  (`--takes`), and no more. Three that do both have six ways. A computer that sends is also let in to its own build users, so
  that `@PLUGIN@-cli computers` can be run there; no build goes that way. No computer outside the list is contacted.
- **As whom:** as a user of its own, `build-<name>`, that the command makes: no password, no `sudo`, nothing in its home folder.
  A user who is there already and may do more is refused.
- **With which key:** each computer that sends makes one only for this, `~/.ssh/@PLUGIN@-builds`, and the private half never
  leaves it. The other computers let it in from its own address only, without a terminal and without forwarding (`from=` and
  `restrict` in `authorized_keys`). Their host keys came over your login and stand in the list; no other one is accepted.
- **What this does not stop:** a build may run any program, so whoever builds there can do all that the build user can: read
  what its other builds left, and let somebody else in as this user. So one user for each team (`add` once for each, with
  another name), and nothing in reach of this user that a build may not have.
- **Root, once** on each computer that takes builds, for what is missing there: the user, [the places](#the-places), and a
  limit for all that this user runs together (75% of the memory and no swap; change it in
  `/etc/systemd/system/user-<uid>.slice.d`, and it stays as you wrote it). Your login does it when `sudo` asks it for no
  password; else the command prints one line to run there, and then you repeat the command.

Every command can be repeated, also after a break: it does only what is missing. When a computer was off, or has a new address,
or you changed the list by hand, `apply` does the rest. An entry that was written by hand is used as it is; `add <name> --ssh
<login>` takes it over, with its user and its fields.

`remove` takes the entry out of every list and the keys out of every computer. The user over there with its files, the places
and the limit stay; the command prints the line that deletes the user.

## The list

One JSON file outside every repository, the same on every computer that sends builds. `"computers"` in `config.json`
(`$SWE_CONFIG`, else `~/.config/@PLUGIN@/config.json`) names it, beside the agent table; a relative path starts in the folder
of `config.json`. This is what `add` writes for a computer with 16 processors and 64 GB:

```json
{
  "computers": [
    {
      "name": "big",
      "host": "big",
      "admin": "big",
      "sends": true,
      "ssh": "build-big@192.0.2.7",
      "host_key": ["ssh-ed25519 AAAAC3Nz..."],
      "repositories": ["some-org/*"],
      "limit": ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--property=MemoryMax=18G",
                "--property=MemorySwapMax=0", "--"],
      "locks": "/var/lib/build-places",
      "places": 2,
      "folder": "builds",
      "jobs": 8,
      "memory_gb": 18,
      "disk_gb": 30,
      "path": ["~/.cargo/bin", "~/.local/bin"]
    }
  ]
}
```

| Field | What it means |
|---|---|
| `name` | what `--on` and the messages call this entry |
| `host` | what `hostname` prints on the computer. By this a computer finds its own entries: it never sends a job to itself |
| `sends` | `true`: builds are started there. An entry with only `name`, `host` and `sends` takes none |
| `admin` | your login there, as the computer knows it on which you ran `add`. No build ever uses it |
| `ssh`, `port` | the login of the builds: `user@host`, the same from everywhere. In an entry written by hand also an alias, which every computer that sends then needs in its `~/.ssh/config` |
| `host_key` | the lines of `/etc/ssh/ssh_host_*_key.pub` there. An entry that has them belongs to `@PLUGIN@-cli computers`: only these keys count, and `~/.ssh/@PLUGIN@-builds` logs in. Without them your own settings of `ssh` do |
| `repositories` | which ones it takes: `owner/name` of the remote `origin`, not the name of a folder; `owner/*` for all of an owner. What no entry names runs where it was started. One entry has to take all that go together: the worktree, and each other one that it reads. By the same rule Cargo gets what a `Cargo.lock` names: the build user has no login, so the locked revision comes from the cargo cache of the sender |
| `folder` | a folder below the home folder of that user; [the copies](#the-copies) are in `<folder>/work` |
| `locks` | the folder with [the places](#the-places) of the computer, the same in all its entries |
| `places` | with `locks`: how many should be there, a check that may be left out. Without `locks`: how many slots of that user's own queue (`~/.cache/build-slot`) it uses, for a computer with one user |
| `limit` | the command in front of each job that [limits its memory](#what-a-computer-needs); without it nothing does |
| `jobs` | the job count that the build tools get: half the processors, unless you change it |
| `memory_gb`, `disk_gb` | what must be free for one more job: 30% of the memory, unless you change it. A run that asks for more with `--memory` does not go there. When less than `disk_gb` for each place is free, [old copies go](#the-copies) |
| `path`, `env` | folders in front of `PATH`, and variables, for each job. `~` at the start is the home folder there |
| `on` | `false`: no job goes there |

An entry with a mistake is not used, and one line names the mistake. A field that the command does not know is no mistake,
since another tool may use it: `--there --status` names it.

## The places

A place is a file, and a build locks it while it runs. All users of the computer share these files: the jobs that other
computers send, for whatever user, and the computer's own builds through `@PLUGIN@-build-slot`, when its `config.json` names
the list too. Two places are two builds, whoever they belong to, and there are never more, as there are in the queue of
a single user while the computer has room. `add` makes two of them. Root gives a computer one more with

```bash
install -m 644 /dev/null /var/lib/build-places/place-3.lock
```

and takes one away by deleting it; `places` in the list says the same number. Who may read a file may lock it: to keep a place
for some users, give it to their group (`-m 640 -g <group>`).

## The copies

A repository has the folders `<owner>-<repository>-1`, `-2` and so on in `<folder>/work` over there, as many as commands of it
ran at once. A command takes the one that its own worktree had last, else the first that no other command has, whichever
worktree had that before.

- **Why not a folder for each worktree:** a compile cache knows many files only by their whole path: the crates of the
  repository, each crate that reads what its build script wrote, and much C code. In a folder with a new name it has none of
  them, however full it is. For the same reason the worktree lies there under the name of its repository. The copies `-1` and
  `-2` are two paths, so the first build in each is slow.
- **What the next worktree finds:** its own files, and in Cargo's `target` the crates that Cargo had loaded itself. Their
  sources are the same for all, and Cargo checks the rest. Everything else goes, so that no command passes because of what
  another worktree left. That counts for the crates of the repository, too: Cargo notices neither an old file of a build script
  nor a finished program from before. The cache gives these crates back. It is the same when a checkout beside the worktree
  that goes along is another one than the last time.
- **What nobody clears:** what a command writes outside its copy. To a tool that keeps things in the home folder by the path of
  the project, the next worktree is the same project. For uv and Go the command sees to it: when another worktree comes, every
  file gets a new time, so that uv builds a local package again, and Go drops the results of its tests (`go clean -testcache`),
  since it does not know all that a test reads. This stays open: a `target` that `env` or the project moves out of the copy
  (`CARGO_TARGET_DIR`, `build.build-dir`), and the environment that uv keeps for a script (`uv run x.py`), with packages that
  the script no longer names.
- **What a compile cache does not notice:** a Rust macro that reads a file and does not tell the compiler so, in C a new header
  that is found before the old one of that name, and in Go a C header outside the package. It may then hand out what another
  worktree built. Build such a project without it: for Cargo, set `RUSTC_WRAPPER` to nothing and add `-e RUSTC_WRAPPER`; for
  Go, `go build -a`.
- **They go by themselves** a week after they were made, also when they are used every day, since Cargo never deletes anything
  from `target`; but only while builds come.
- **They go earlier when the disk gets full:** while less than `disk_gb` for each place is free, the one goes that nobody used for
  the longest time, then the next. One that was used in the last hour stays, unless less than `disk_gb` is free, since then the
  computer takes no job at all. One under a command never goes. A user deletes only its own copies, one user at a time.

## What a computer needs

**One that takes builds** (Linux):

- Python 3.9 or newer, `rsync` 3.1 or newer, and the tools of the builds: for all users, or installed as the build user
  (`sudo -iu build-<name>`), whose home folder starts empty.
- An address that stays the same.
- For an entry written by hand: a user without rights for each team, whose home folder nobody else can read (mode 0700), and a
  `limit`. That command gets the job as arguments, keeps its environment and its folder, and ends with its exit code. The one in
  the example above limits each job. One limit for several users needs a slice of the system, so a small program that `sudo`
  allows for exactly this. A job that is ended for memory gives exit code 137.

**One that sends them** (Linux, macOS): `git`, `ssh`, the plugin, and `rsync` 3.1 or newer (the one of macOS is another
program: `brew install rsync`). For an entry written by hand also a key: `ssh -o BatchMode=yes <ssh> true` has to work without a
question.

A computer may do both. A job that was sent never goes on to a third one, so no circle can form.

**A compile cache** over there is one more service, because a server that a job starts ends with the job. That server does the
compiling, so it belongs under the same memory limit: a service of the system for each build user (`User=`, `Slice=`), each on
a port or socket of its own, which `env` of the entry names. Never one for two teams: it hands out what the other one built.

## Take a computer out for a while

`"on": false` in its entries, then `@PLUGIN@-cli computers apply`: from then on no job goes there, and what runs ends as usual.
Its own builds still count in its places. [The copies](#the-copies) stay there: delete `<folder>/work`.

## What `--there --status` tells

It logs in to every computer of the list, tries the limit command, and runs no build.

| It says | Look at |
|---|---|
| `2 of 2 places free; ...` | nothing: jobs can go there. The shares of the last minute say what its work waited for. From 50% for a processor on it counts as full: a call without `--on` then runs where it was started, while a slot is free there |
| `63% for a processor (the builds there 0%, and that counts)` | nothing: the computer is busy with other work, and a build gets its share all the same. [Which number counts](#when-a-computer-is-full) |
| `not reachable: ...` | the text of `ssh` behind it; then `@PLUGIN@-cli computers check`. `Connection reset by peer` or `the connection was closed at once`: after some failed logins `sshd` takes nobody from that address for 15 seconds and more |
| `no answer in 8 s` | the line or the computer is busy; try again |
| `all 2 places are busy` | nothing. Who has them: `lslocks` over there |
| `... GB of memory free, ... needed` | what else runs there; else `memory_gb` in the entry |
| `... GB of disk free, ... needed` | what else fills the disk. The copies are making room meanwhile: try again after some minutes; else `disk_gb` in the entry |
| `its work waited for memory ...` | too many jobs for its memory: fewer places, or less `jobs` |
| `the list says 2 places, but ... has 3` | `places`, or the files in the folder |
| `place-1.lock: Permission denied` | whether the user may read it (`ls -l`); a new group counts from its next login on |
| `its limit command fails ...` | run it by hand: `ssh <ssh> '<limit command> true'` |
| `` `hostname` prints ... `` | `host` in the entry |
| `it has no rsync` | install it there |
| `off in the list`, `this computer`, `takes no builds` | nothing: `on` is `false`, or you are there, or it only sends |
| `fields it does not know: ...` | a mistake in the name of a field, or one that another tool uses |

## When a computer is full

What a build would get there decides, not what the others wait for. Each job leaves a note, `<folder>/work/group`: the cgroup above
its own, in which `limit` puts the jobs. How long that group waited for a processor counts, when it and each one above it has a
`cpu.weight` of 100, the usual one, or more. With less the others go first, and the whole computer counts. It also does before the
first job, when the group is gone, and when `limit` gives a job no cgroup of its own.

- On a computer that is always busy, one call with `--on <name>` for each entry leaves the first note.
- To keep processors for the others, give the slice of the builds a `CPUQuota`, and no `CPUWeight` below 100.
