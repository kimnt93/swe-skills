---
name: orca-cli
description: "Operate Orca-managed worktrees, terminals, automations, and embedded browser through the orca CLI. Use for managing isolated agent sessions, keystroke injection, idle-wait detection, and taking web preview screenshots."
metadata:
  group: platform
  summary: "Operate Orca worktrees, terminals, automations, and embedded browser via orca CLI"
---

# Orca CLI

This skill provides instructions for controlling the Orca Agent Development Environment through the `orca` CLI. The
installed Orca prints the full guide of its own version: `ORCA skills get orca-cli`. That guide and
`ORCA <command> --help` win over these pages.

## 1. Resolve the CLI Executable

Choose the executable once and reuse it for later commands:

- If `ORCA_CLI_COMMAND` environment variable is set, use its value.
- Otherwise, in a dev checkout whose session exposes `ORCA_DEV_REPO_ROOT`, use `orca-dev`.
- Otherwise, on Linux outside an Orca-managed terminal, use `orca-ide` (avoids resolving to the system screen reader).
- Otherwise, use `orca`.

*(Below, `ORCA` refers to the executable resolved above)*.

---

## 2. Core Capabilities

- **Worktree Management**: Create, switch, list, and delete isolated Git worktrees for concurrent agent turns. See the [Worktree Reference](references/worktrees.md).
- **Terminal Management**: Spawn interactive PTY terminals, send keystrokes, wait for idle with `--for tui-idle`, and read scrollbacks. See the [Terminal Reference](references/terminals.md).
- **Embedded Browser**: Open dev servers, render web applications, and capture screenshots. See the [Browser Reference](references/browser.md).

---

## 3. Quick Reference

```bash
# Check status
ORCA status --json

# Create isolated task worktree
ORCA worktree create --repo id:<repoId> --name feature-branch --json

# Run a command in a terminal: the answer carries its handle
ORCA terminal create --worktree active --command "npm test" --json

# Wait until it exits, then read its output
ORCA terminal wait --terminal <handle> --for exit --timeout-ms 300000 --json
ORCA terminal read --terminal <handle> --limit 200 --json
```

**An agent is not started or messaged through a terminal.** It starts with `ORCA orchestration worker-start` on its row of
the agent table (the [delegate](../delegate/SKILL.md) skill), and messages go through `ORCA orchestration send`
([bot-orchestration](../bot-orchestration/SKILL.md)).
