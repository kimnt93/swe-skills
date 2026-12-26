# Install these skills: instructions for the agent

A person gave you this file so that you install, update or remove the skills of this repository in **the harness you are
running in**. You are done when the harness has them (or no longer has them) and the person knows what changed and how to
undo it.

The install writes only here:

| Where | What |
|---|---|
| `~/.local/share/swe-skills` | the source. It stays: Claude Code loads the skills from it, and updates need it |
| your harness's own settings or skills folder | the plugin `swe` from the marketplace `swe-skills`, or one folder per skill (`swe`, `swe-<skill>`), each with a `.swe-install` marker |
| `~/.local/bin` | commands that some of the skills use, such as `swe-build-slot` |

Leave everything else as it is: other plugins, skills, settings and harnesses, and shell profiles, also when a script prints
a line to add to one. No `sudo`. If your harness holds back the network or writes outside the project, ask for that
permission; do not look for a way around it. Otherwise ask only when you cannot tell which harness you run in.

`<name>` below is your harness's name for the installer:

| Harness | `<name>` | What it has now, and from which folder |
|---|---|---|
| Claude Code | `claude` | `claude plugin list` |
| Codex | `codex` | `codex plugin list` |
| omp | `omp` | `omp plugin marketplace list` |
| any other | from `python3 dist/swe/scripts/install.py agents`, after the build | `cat <its skills folder>/swe/.swe-install` |

- **It has `swe@swe-skills` or the marker already:** go to "Update". When that came from another folder, use the part before
  `/dist/swe` wherever this file says `~/.local/share/swe-skills`.
- **The installer does not list it, but it reads a folder of skills:** write `--dir <that folder>` for `--agent <name>` and
  for `update <name>`.

## Install

Needs `git` and Python 3.11 or newer. When the source folder is there already, skip the clone.

```bash
git clone https://github.com/kimnt93/swe-skills.git ~/.local/share/swe-skills
cd ~/.local/share/swe-skills
python3 scripts/build.py
python3 dist/swe/scripts/install.py install --agent <name> --dry-run
```

Tell the person in a line or two what it will add. They asked for it, so go on without waiting for an answer:

```bash
cd ~/.local/share/swe-skills
python3 dist/swe/scripts/install.py install --agent <name>
python3 dist/swe/scripts/install.py status --agent <name>
```

It worked when both end without an error and the status says `plugin: installed`, or, without plugins, the number of skill
folders. `skip <folder>` means that the person has a skill of their own with that name: it stays.

Report in a few lines:

- the harness, the version (`git log -1 --format='%h %cs'`), the number of skills, where they are, and what was skipped;
- that they work in a new session, not in this one, and the call to start with, which the installer printed;
- that the playbooks for a team of bots (`playbook-*`) also need Orca, a logged-in `gh` and a filled agent table
  (`docs/runbooks.md`);
- that pasting the same line and saying "update" or "uninstall" brings you back to this file.

## Update

```bash
python3 ~/.local/share/swe-skills/cli/bin/main update <name>
```

It pulls, builds, refreshes this one harness, and ends with `swe is up to date` and the new commits. Report those, and that
a new session has them. When a step fails it stops and says which one; the build that worked stays, and it prints the way
back. When the pull is refused, somebody changed the source: show the person
`git -C ~/.local/share/swe-skills status --short` and ask.

## Uninstall

```bash
cd ~/.local/share/swe-skills
python3 dist/swe/scripts/install.py uninstall --agent <name>
python3 dist/swe/scripts/install.py status --agent <name>
```

It removes only what the installer wrote; the status then says `plugin: not installed`, or 0 folders. If the uninstall
says `kept: ... still has the skills`, another harness needs the commands and the source: leave both. Otherwise delete the
source, when `git -C ~/.local/share/swe-skills status --short` shows no work of the person:

```bash
rm -rf ~/.local/share/swe-skills
```

Report what was removed and what stayed. Claude Code keeps a harmless cached copy in `~/.claude/plugins/cache/swe-skills`.

## When something is different

| You see | Do |
|---|---|
| `BROKEN`, or `failed to load` in Claude Code | the source folder was moved or deleted: install again |
| `NOT installed: <file> exists and this installer did not write it` | leave the person's file and report it; the skills work without that command |
| `~/.local/bin is not on PATH` | report it with the line for the person's shell |
| `the copy ... is NOT renewed` | report it; Claude Code loads the skills from the source all the same |
| anything else | stop, change nothing more, and report the command and its last lines |
