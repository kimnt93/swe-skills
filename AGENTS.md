# Working in swe-skills (for AI agents)

Read this file and `docs/development.md` before you change anything, and `docs/runbooks.md` before a release or another
operation. `README.md` and `STACK.md` are for who uses the skills, `INSTALL.md` is for the agent that installs them.

## What this repo is

The source of a software-engineering plugin. `scripts/build.py` renders it into `dist/swe/`: a complete plugin for
Claude Code, Codex and omp, and plain skills for every other harness. The stack runs in **Orca**: Orca bots hold the roles
and orchestrate, and Orca runs their agents in the harnesses, started with the `delegate` skill. Workflows are structured
**playbooks** (`playbook-*` skills). Which harness, model and reasoning effort an agent runs on comes only from the team's
**agent table** (`bot-orchestration`), kept outside this repository; `config.json` (`$SWE_CONFIG` or
`~/.config/@PLUGIN@/config.json`) may name where it is. `cli/` is the command `swe-cli`: `update`, `agents`, `delegate`,
`computers`, `playbooks`, `config`, `doctor`.

## Rules

1. **Edit `src/`, `cli/`, `scripts/`, `tests/`, `docs/`. Never edit `dist/`:** `make build` makes it again. `docs/skills.md`
   is generated too: run `make docs` after you change a skill's `metadata.summary` or an issue or PR template.
2. **Never hard-code the plugin's name or the org's values.** The build fills these placeholders:
   `@PLUGIN@` (plugin and router name, always `swe`), `@DOMAIN@` (hosts and URLs: `<service>.<env>.@DOMAIN@`),
   `@OWNER@`, `@HOMEPAGE@`. Private values (a real domain) go in the git-ignored
   `plugin.local.env`, never in a tracked file. `tests/build_test.sh` fails on an org name.
3. **Skills stay flat:** `src/skills/<name>/SKILL.md`, `name` equal to the directory, matching
   `^[a-z0-9]+(-[a-z0-9]+)*$`. A short `SKILL.md` router, one topic per `references/*.md` (each
   linked from `SKILL.md`), tested files in `assets/` and `scripts/`, and a short `README.md` for people, in the form that
   `scripts/check_readmes.py` shows. The router lives in
   `src/skills/router/` and is renamed to the plugin's name at build.
4. **Every skill has `metadata.group`:** `start`, `process`, `language`, `data`, `platform` or
   `observability`. The router index and the plugin README group by it.
5. **Harness-neutral text.** Say "start a subagent on a row of the agent table", never a harness's tool name or a
   model id. The how-to lives in `src/skills/router/references/harness.md`. No tracked file names a model: harness,
   model and effort live only in each team's own agent table.
6. **Skills describe this stack only:** no repository, project or tool-specific names (the validator
   flags them), a `metadata.summary` of one line (it becomes the skill's row in `docs/skills.md` and in the router), and
   no `**x** skill` or `**x** principle` reference without a file, broken link, missing group or
   leftover placeholder. `make validate` checks all of it.
7. **Anything a skill ships that runs is tested:** a `--self-test` (run by
   `tests/enforcement_test.sh`), a Go test, or a case in `tests/`.
8. **A repeated mistake becomes a check** in the validator or a test, not a sentence in this file.
9. **Say each thing once.** What a skill does stands in the skill; the README and `docs/` link to it and do not retell it.
   The one exception is a skill's own `README.md`, which says in at most 15 lines what the skill is for.
10. **A placeholder is replaced everywhere**, prose included. To talk *about* a placeholder in a
    skill, describe it ("the plugin-name placeholder from AGENTS.md"); don't write it.

## Commands

```bash
make validate                               # build + validate (after every change)
python3 tests/install_test.py               # while you work: the suite, self-test or case of what you changed
make test                                   # every test that needs no browser and no docker: CI runs it on the pull request
bash tests/frontend_test.sh --e2e --docker # also Playwright and the frontend images
bash tests/build_test.sh --claude           # also load the built plugin in Claude Code (uses a few tokens)
PLUGIN_DOMAIN=acme.test make validate       # any domain must build too
```

Done means: `make validate` and the tests of what you changed pass here on the committed head, and the checks of its pull
request are green. They run `make test`, all but the suites that `docs/development.md` names ("What runs on GitHub, and what
only here"): run such a suite here when you changed what it tests, and run the checks of the runbook you touched. A change
that a user notices has its line in `CHANGELOG.md`, under the current version.

## Commits and pull requests

As this repository's own skills say: `src/skills/github/SKILL.md` and `src/skills/work-package/SKILL.md`. In short: a branch
`<id>/<slug>` from `origin/main`; small Conventional Commits in order, `<type>(<id>): <summary>`, under the agent's own name
and with the last line `Created: <agent name>`; one pull request from `src/skills/work-package/assets/pr.template.md`.

```bash
python3 src/skills/github/scripts/agent_identity.py git --author "<agent name>" -- commit -m "docs(<id>): <summary>" -m "Created: <agent name>"
```

Don't commit `dist/` or `plugin.local.env`. Don't push unless the plan or the human says so. This repository is public: no
organization, product, bot, person or model name.
