# playbook-plan

You get a plan on an issue: an architect studies the code and writes down the parts to build and how each one is checked.
The plan is accepted or sent back, and then the run stops. Nothing is built.

**Use it when:** you want a plan before anyone builds. To plan and build use `playbook-build`; for a refactoring plan use `playbook-refactor-plan`.

**Ask for it like this:** "Plan partial refunds for me, but do not build anything yet" or "I only want a plan for fixing the slow search", or run `/swe:playbook-plan`.

**In this folder:**
- `references/example.md` shows a full run, `references/orchestration.md` who gets which message, and `assets/example` has the texts of that run.
