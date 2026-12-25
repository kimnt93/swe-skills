# playbook-build

You get something built from start to end: an issue, an architect's plan, a pull request for each part, a review and the merge.
The bot you ask leads the work and gives each job to the right agent; every part ends merged or stopped.

**Use it when:** something has to be built and you name no other playbook, because this is the default. For one pull request that already exists use `playbook-ship`; for a plan without code use `playbook-plan`.

**Ask for it like this:** "Build a CSV export for the orders page" or "Let customers cancel an open order: plan it, build it and merge it", or run `/swe:playbook-build`.

**In this folder:**
- `references/example.md` shows a full run, `references/orchestration.md` who gets which message, and `assets/example` has every text of that run.
