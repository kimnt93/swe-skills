# project

You get a repository set up on GitHub: labels, templates, a protected main branch and the documents that a project keeps.
It also keeps the backlog in order and reports what is open, merged and blocked.

**Use it when:** a repository is new or taken over, or you want its status. For a single issue use `write-issue`; for what came of your own requests use `ketchup`.

**Ask for it like this:** "Set up this new repository on GitHub" or "Give me a status report on this project", or run `/swe:project`.

**In this folder:**
- `scripts/setup_repo.sh`: sets the merge settings, the protection of main and the labels; it can first show what it would do.
- `references/`: documents, GitHub settings, backlog and status. `assets/`: an architecture page, a decision record, the GitHub templates and the labels.
