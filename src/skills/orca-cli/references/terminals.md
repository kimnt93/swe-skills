# Orca Terminal Management

Orca hosts interactive PTY terminals for each agent with granular control over input injection and state detection.

## Commands

### 1. Create a Terminal
Spawns a new terminal session in the targeted worktree:
```bash
ORCA terminal create --worktree active --command "<cmd>" --json
```

### 2. Send Input
Injects text into a shell, dev server or REPL. The handle comes from `terminal create` or `ORCA terminal list --json`. To
message an agent, use `ORCA orchestration send`:
```bash
ORCA terminal send --terminal <handle> --text "<text>" [--enter] [--interrupt] --json
```
- `--enter`: Submits the input with a carriage return.
- `--interrupt`: Sends it as an interrupt.

### 3. Wait for Idle (`--for tui-idle`)
Blocks until the terminal completes executing turns and returns to idle input:
```bash
ORCA terminal wait --terminal <handle> --for tui-idle --timeout-ms <milliseconds> --json
```
For a command that ends, use `--for exit`.

### 4. Read Terminal Scrollback
Fetches the last N lines of output from the terminal buffer:
```bash
ORCA terminal read --terminal <handle> --limit 200 --json
```
