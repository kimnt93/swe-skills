# The computers of `--there`

For whoever looks after the computers. An agent that only wants to build needs [the skill](../SKILL.md#another-computer).

## The list

One JSON file outside every repository, the same on every computer that sends builds. `"computers"` in `config.json`
(`$SWE_CONFIG`, else `~/.config/@PLUGIN@/config.json`) names it, beside the agent table; a relative path starts in the folder
of `config.json`. One computer for two teams, a Linux user for each:

```json
{
  "computers": [
    {
      "name": "big-a",
      "host": "big",
      "ssh": "build-a.big",
      "repositories": ["team-a/*"],
      "folder": "builds",
      "locks": "/var/lib/build-places",
      "places": 2,
      "limit": ["~/bin/build-limit"],
      "jobs": 4,
      "memory_gb": 6,
      "disk_gb": 30,
      "path": ["~/.cargo/bin"]
    },
    {
      "name": "big-b",
      "host": "big",
      "ssh": "build-b.big",
      "repositories": ["team-b/*", "team-a/shared-library"],
      "folder": "builds",
      "locks": "/var/lib/build-places",
      "places": 2,
      "limit": ["~/bin/build-limit"],
      "jobs": 4,
      "memory_gb": 6,
      "disk_gb": 30,
      "path": ["~/.cargo/bin"]
    }
  ]
}
```

| Field | What it means |
|---|---|
| `name` | what `--on` and the messages call this entry |
| `host` | what `hostname` prints on the computer. By this a computer finds its own entries: it never sends a job to itself |
| `ssh` | the login of the builds: a host alias, or `user@host`. The list is the same everywhere, so every computer that sends has the same alias in its `~/.ssh/config` |
| `repositories` | which ones it takes: `owner/name` of the remote `origin`, not the name of a folder; `owner/*` for all of an owner. What no entry names runs where it was started. One entry has to take all that go together (`--with`) |
| `folder` | a folder below the home folder of that user; the copies are in `<folder>/work` |
| `locks` | the folder with [the places](#the-places) of the computer, the same in all its entries |
| `places` | with `locks`: how many should be there, a check that may be left out. Without `locks`: how many slots of that user's own queue (`~/.cache/build-slot`) it uses, for a computer with one user |
| `limit` | the command in front of each job that [limits its memory](#what-a-computer-needs); without it nothing does |
| `jobs` | the job count that the build tools get |
| `memory_gb`, `disk_gb` | what must be free for one more job |
| `path`, `env` | folders in front of `PATH`, and variables, for each job. `~` at the start is the home folder there |
| `on` | `false`: no job goes there |
| `admin` | the login of whoever looks after the computer. No build ever uses it |

Without `on`, `admin`, `limit`, `path` and `env` an entry is complete. An entry with a mistake is not used, and one line names
the mistake. A field that the command does not know is no mistake, since another tool may use it: `--there --status` names it.

## The places

A place is a file, and a build locks it while it runs. All users of the computer share these files: the jobs that other
computers send, for whatever user, and the computer's own builds through `@PLUGIN@-build-slot`, when its `config.json` names
the list too. Two places are two builds, whoever they belong to. Root makes them once:

```bash
groupadd --force builders
usermod -aG builders <user>          # each one who builds there, also the user whose agents live on that computer
install -d -m 755 /var/lib/build-places
for n in 1 2; do install -m 660 -g builders /dev/null /var/lib/build-places/place-$n.lock; done
```

Who may read a file may lock it, and nothing creates one: more or fewer files are more or fewer places. A new group counts
from the next login on. Take it all back: `rm -r /var/lib/build-places`, and `locks` out of the list.

## What a computer needs

**One that takes builds** (Linux):

- Python 3.9 or newer, `rsync` 3.1.3 or newer, and the tools of the builds.
- For each team a user without rights: no password, no `sudo`, no key and no secret in its home folder (mode 0700). The code
  of the repositories runs as this user, so give it nothing that this code may not have.
- A limit command, if the memory shall be limited. It gets the job as arguments, keeps its environment and its folder, and
  ends with its exit code. For a limit of each job: `["systemd-run", "--user", "--scope", "--quiet", "--collect",
  "--property=MemoryMax=8G", "--property=MemorySwapMax=0", "--"]`. One limit for several users needs a slice of the system,
  so a small program that `sudo` allows for exactly this. A job that is ended for memory gives exit code 137.
- A clock that is less than a second off: a build tool compares the times of files.

**One that sends them** (Linux, macOS): `git`, `ssh`, `rsync` 3.1.3 or newer (the one of macOS is another program:
`brew install rsync`), the list, and for each entry an alias and a key of its own. `ssh -o BatchMode=yes <ssh> true` has to
work without a question. In `authorized_keys` over there `restrict` stands in front of the key: no terminal and no forwarding
are needed.

A computer may do both. A job that was sent never goes on to a third one, so no circle can form.

**A compile cache** over there is one more service, because a server that a job starts ends with the job. That server does the
compiling, so it belongs under the same memory limit: a service of the system for each build user (`User=`, `Slice=`), each on
a port or socket of its own, which `env` of the entry names. Never one for two teams: it hands out what the other one built.

## Take a computer out

`"on": false` in its entries, in the list on every computer that sends: from then on no job goes there, and what runs ends as
usual. Its own builds still count in its places. The copies go by themselves after a week without a build, but only while
builds come: else delete `<folder>/work` over there.

## What `--there --status` tells

It logs in to every computer of the list, tries the limit command, and runs no build.

| It says | Look at |
|---|---|
| `2 of 2 places free; ...` | nothing: jobs can go there. The shares of the last minute say what its work waited for |
| `not reachable: ...` | the text of `ssh` behind it; then `ssh -o BatchMode=yes <ssh> true` by hand |
| `no answer in 8 s` | the line or the computer is busy; try again |
| `all 2 places are busy` | nothing. Who has them: `lslocks` over there |
| `... GB of memory free, ... needed`, `... of disk free` | what else runs there; else `memory_gb` and `disk_gb` in the entry |
| `its work waited for memory ...` | too many jobs for its memory: fewer places, or less `jobs` |
| `the list says 2 places, but ... has 3` | `places`, or the files in the folder |
| `place-1.lock: Permission denied` | the group of the user (`id`), and that it logged in after it got the group |
| `its limit command fails ...` | run it by hand: `ssh <ssh> '<limit command> true'` |
| `its clock is ... s off` | the time service of both computers |
| `` `hostname` prints ... `` | `host` in the entry |
| `it has no rsync` | install it there |
| `off in the list`, `this computer` | nothing: `on` is `false`, or you are there |
| `fields it does not know: ...` | a mistake in the name of a field, or one that another tool uses |
