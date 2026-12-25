# reviewer

You get a verdict on a pull request at one commit: PASS or FAIL, with proof for each finding and a security check.
It changes no code, except in the playbooks where the reviewer also fixes.

**Use it when:** somebody else's pull request has to be judged. To fix your own use `developer`; to look for weak spots without a verdict use `interrogate`.

**Ask for it like this:** "Judge pull request 57 at its newest commit, PASS or FAIL" or "Does pull request 57 do what its issue and its plan say?", or run `/swe:reviewer`.

**In this folder:**
- `references/fix-loop.md`: the rounds of review and fix in playbook-build and playbook-ship.
