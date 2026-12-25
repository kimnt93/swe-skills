# verify-create

You get one command, `make verify`, that proves that a project works, and a skill that shows an agent how to use the app like a user.
It also says how to keep both true, and how to check main every night.

**Use it when:** a repository has no such command, or its checks no longer fit the features. For one test run with a report use `playbook-test`; to set up the repository on GitHub use `project`.

**Ask for it like this:** "Give this repository a make verify" or "Run the nightly check of main and file what broke", or run `/swe:verify-create`.

**In this folder:**
- `references/`: the map of features, keeping the checks true, and the check of main. `assets/verify.mk`: the make rules to copy.
