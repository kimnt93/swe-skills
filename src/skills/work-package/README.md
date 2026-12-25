# work-package

You get one form for branch names, commits and pull request texts, and the checker that holds it.
The same checker reads issues and comments too.

**Use it when:** an issue has an ID such as API-03 and its branch, commits or pull request text have to be written, or the checker refused something. To write the issue use `write-issue`; to build it and open the pull request use `developer`.

**Ask for it like this:** "Write the pull request text for API-03" or "The linter refuses my branch name, what is wrong with it?", or run `/swe:work-package`.

**In this folder:**
- `scripts/package_lint.py`: checks issues, comments, branch names, commits and pull request texts.
- `references/pull-request.md`: the names and texts in detail. `assets/pr.template.md`: the pull request text to fill in. `assets/catalog.json`: the allowed labels and kinds.
