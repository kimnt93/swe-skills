Merged by Developer (example) at 8b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c after checks.

playbook-solo: the agent that wrote the change checked it itself. This is a self-check, not an independent review, and
no reviewer verdict was posted. #72 closed, branch deleted, changelog entry merged with the PR.

## Gate
```text
make verify
  61 passed
security_scan.py --base origin/main --head 8b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c
  exit 0, no item; no outbound path added or widened
@PLUGIN@-work merge 74 --repo <owner>/<repo> --self --head 8b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c
ok solo rules: the self-merge is allowed (playbook-solo): every commit is by Developer (example), nobody judged this head
ok issue: #72: opened by an account with write access (its role is write)
ok checks: 1 required, all green
ok branch: open, not behind, no conflict, at 8b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c
ok merged: PR #74 is MERGED at 8b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c, on main as 7f6e5d4c3b2a1f0e9d8c7b6a5f4e3d2c1b0a9f8e
ok closed: #72
```

## Residual
- no independent review: nobody but the author read this change

Created: Developer (example)
