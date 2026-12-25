# playbook-refactor-plan

You get a refactoring written down as new issues, by an architect who has read the repositories and their open issues.
The issues are posted as written, and those they replace are closed. No code is changed.

**Use it when:** you ask for a refactoring plan. For a plan of a feature or a bug use `playbook-plan`; to build the new issues use `playbook-build`.

**Ask for it like this:** "Write a refactoring plan for our two backend repositories" or "Plan the refactoring of the billing code and replace the old issues", or run `/swe:playbook-refactor-plan`.

**In this folder:**
- `scripts/refactor_bundle.py`: checks the new issues, shows what would happen, then posts them and closes the replaced ones.
- `references/bundle.md`: the files that the architect writes. `references/example.md`: a full run, with its texts in `assets/example`.
