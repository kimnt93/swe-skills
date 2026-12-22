# Orca Embedded Browser Controls

Orca contains an integrated Chromium browser for previewing local development servers, inspecting web UI changes, and taking screenshots.

## Commands

### 1. Open URL in Orca Tab
```bash
ORCA tab create --url http://localhost:3000 --json     # a new tab in the current worktree
ORCA goto --url http://localhost:3000 --json           # the active tab goes to another URL
```

### 2. Capture a Screenshot
```bash
ORCA screenshot --json
```
Saves the viewport of the active tab and prints the path of the image. It takes no URL and no path.
