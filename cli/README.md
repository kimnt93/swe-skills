# swe-cli

The plugin's command. It updates the plugin, checks the machine and the team's agent table, and starts one Orca worker
for a brief. `make cli` links it into `~/.local/bin`, `make cli REMOVE=1` takes the link away; without it, run
`python3 cli/bin/main <command>` in the source folder.

## Commands

```bash
swe-cli update [harness...] [--dir <skills folder>] [--no-pull] [--dry-run]
                                      # pull, rebuild, refresh the harnesses that have the plugin
swe-cli playbooks                     # list the playbooks and their slash commands
swe-cli agents [check]                # the team's agent table is filled; names the rows the team added
swe-cli agents path                   # where the team's table is looked for
swe-cli agents row "<row>"            # what a row runs on: any row the table has
swe-cli agents init [file]            # copy the empty template; never overwrites
swe-cli delegate --brief <file> [--row <row>] [--on <computer>] [--repo <repo>] [--name <name>] [--worktree <where>] [--dry-run]
                                      # start one Orca worker for a brief, on a row of the agent table
swe-cli computers                     # the computers that build for each other (swe-build-slot --there)
swe-cli computers add <name> --ssh <login> [--takes 'owner/*'] [--sends]
                                      # register one: shows every step on every computer, then asks for a yes
swe-cli computers check | apply       # try every way with a small job | make every computer as the list says
swe-cli computers remove <name>       # take one out of all lists, and its keys out of all computers
swe-cli config [show|path|init]       # show config.json, print its path, or create it (never overwrites)
swe-cli doctor                        # check git, gh, python3, Orca, the harness CLIs and the agent table
swe-cli changelog show                # print CHANGELOG.md of the project you are in
swe-cli changelog check <pr>          # does that file name the pull request?
swe-cli name                          # print the plugin name
```

`update` stops at the first step that fails (pull, build, install), says which one, prints the way back when the code had
already moved, and exits 1. A build that fails leaves the working one in place. It touches no harness that does not have
the plugin, leaves one that is switched off or installed from another folder as it is, and never edits a skill of yours.

Claude Code loads the skills from the source, but agents also look for them in the copy that it keeps in `~/.claude/plugins/cache`.
So `update` renews that copy, too, also when the plugin is switched off.

## Configuration

Two files, both the user's own:

| File | What it holds |
|---|---|
| the **agent table** | harness, model and reasoning effort per row: the only place that sets them |
| `config.json` | where the agent table is, when it is not in the default place; optionally `computers`, where the list of the computers is that build for each other, and `mobile_mac_host`, the SSH host alias of the Mac that builds iOS apps (`$MOBILE_MAC_HOST` wins), and `mobile_mac_path`, extra folders for its PATH |

`config.json` is `$SWE_CONFIG`, else `~/.config/swe/config.json` (`$XDG_CONFIG_HOME` is honoured). Nothing is read from
the working directory.

```json
{
  "agent_table": ""
}
```

The agent table is, first match: `--table`, `$AGENT_TABLE`, the `agent_table` key of `config.json`, then
`agent-table.md` beside the default `config.json`. A named file that does not exist stops the search. There is no
default agent: a missing table, row or cell stops with a message to ask the owner. A fault in one row stops only that
row and `agents check`.

The `mobile-build` skill reads `mobile_mac_host` (an SSH host alias, never a user, address or option) when a task needs
an iOS build. With none set the skill stops and says so. `swe-build-slot --there` reads `computers`, the path of
[a list](../src/skills/build-slot/references/another-computer.md) that is the same on every computer; `swe-cli computers`
writes both. With none set the build runs here. Neither key is in `config.example.json`: they name machines, so they stay in
the user's own files, which an update leaves alone.

## Delegation

`swe-cli delegate` (the script of the [`delegate`](../src/skills/delegate/SKILL.md) skill) reads the row named by
`--row` or by the brief's `Row:` line and runs `orca orchestration worker-start` with that row's harness, model and
reasoning effort. It has no option that chooses any of them. A brief that is at fault, such as a rating for a coding
agent where the table has the row `coding`, is refused with the lines to write
([which row](../src/skills/bot-orchestration/references/routing.md#which-row)). Run it with `--dry-run` first: it prints
the command and starts nothing. It checks nothing for you afterwards: read the diff and run the check before anything lands.
