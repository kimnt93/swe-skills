# security-review

You get a change checked for security: secrets, weak access rules, risky dependencies, and data that leaves without being asked for.
A proven finding that the change brings in blocks the merge.

**Use it when:** a pull request, a diff or a repository has to be checked for leaks and weak spots. For an audit that ends in a full report use `playbook-security`.

**Ask for it like this:** "Check this diff for secrets and data leaks" or "Does this pull request send data to a new place?", or run `/swe:security-review`.

**In this folder:**
- `scripts/security_scan.py`: lists the places to look at first. It sends nothing, and an empty list is not yet a PASS.
- `references/`: what to look for by topic, data that leaves, and code for money and chains.
