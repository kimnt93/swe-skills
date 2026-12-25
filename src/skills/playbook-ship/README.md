# playbook-ship

You get an open pull request finished: reviewed, fixed, merged, and its issue closed.
After at most three rounds of review it is merged or stopped. Nobody else checks the reviewer's fixes.

**Use it when:** a pull request exists and should reach main. For a review that only comments use `playbook-review`; when nothing is built yet use `playbook-build`.

**Ask for it like this:** "Ship pull request 57" or "Finish pull request 57: fix what is wrong with it and merge it", or run `/swe:playbook-ship`.

**In this folder:**
- `references/example.md` shows a full run, and `assets/example` has its texts.
