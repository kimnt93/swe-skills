# The body of each kind

**The template is the format.** Its sections, their order and its guidance are the rule, and the linter reads them from
the file ([templates](templates.md): how to read and change them). Copy it, replace every `<...>`, drop an optional
section you have nothing for.

| Kind | Template |
|---|---|
| `epic` (the parent) | [epic.template.md](../assets/epic.template.md) |
| `planning` (a child, or a backlog item) | [planning.template.md](../assets/planning.template.md) |
| `package` (ready to build) | [package.template.md](../assets/package.template.md) |

## Header lines

| Line | Value |
|---|---|
| `Lane:` | equals the lane label |
| `Wave:` | epic: `0 (Epic)`; planning: a number or `Backlog (priority and what it waits for)`; package: a number |
| `Difficulty:` | equals the difficulty label; one sentence on why may follow |
| `Priority:` | `low`, `medium`, `high` or `urgent` |

## What makes it good

- **Standalone:** names every file and command; nothing depends on a chat.
- **Runnable proof:** each `Done when` is a command; "works" is not. A package's names its unit tests and its
  functional tests, or says why one kind cannot apply
  ([what a developer delivers](../../developer/SKILL.md#what-you-deliver)).
- **Risky logic names its rules:** a package that builds amounts, limits, state changes, retries or permissions has them in
  `Notes`, from the plan or, without one, written by you, and its `Done when` names the rule IDs and the gate command
  (`@PLUGIN@-logic-gate run --full`, the [logic-proof](../../logic-proof/SKILL.md) skill). The property tests must pass like every test; the
  gate command is done when it ran and its section is in the PR body: its exit code is a report, not a condition.
  `Owned files` lists `logic.json`, `logic/`, the dependency and lock file (the property test library, for tests only) and `.gitignore`.
- **Right size:** a package is one PR of a few hundred changed lines.

## Split a problem into packages

**One package = one outcome a caller can see = one PR = one developer.** More than one PR: a parent `epic`
(`<AREA>-00`, its difficulty the highest child's), then one `package` each, with `Refs #<parent>` in its `Notes`. List the
children and their waves in the parent's `## Notes`.

- **Same wave, different files.** Two packages that run at once never own the same file. If they must share one, or a
  migration, a lockfile, a generated client or a route registry, the second goes in a later wave and names the first
  under `Depends on`. Only the changelog is shared: each PR adds its own line, and the later one rebases.
- **A shared contract is written down once** (names, types, route, format) and copied into the `Notes` of both issues.
  If you cannot write it, the work needs a plan.
- **Tests are never a package of their own**, and none is for the tester unless the request
  [asks for testing](../../bot-orchestration/SKILL.md#the-tester-only-on-request). Good: `API-01` is the route with its
  unit and functional tests. Bad: `API-02` is "tests for API-01".
- **More than about eight packages:** split the goal first.
- **The highest risk and difficulty win.** Whatever touches orders, fills, positions, balances, risk limits or P&L, or a
  high-risk path the project's [business rules](../../principles/references/business-rules.md) add, is `risk:money-path`.
  Money paths, authentication or security, data that can be lost and contracts between repositories are always `hard`.
- **Several repositories:** one package per repository. The consumer's depends on the provider's, never both ways.
- **The architecture is a contract.** Work that would breach `ARCHITECTURE.md` first needs an ADR the human approved, and no
  package that depends on it starts before.
- **An unknown is never hidden.** It becomes a stated assumption, or a package of its own that settles it first.

## Signature

The last line, always, is `Created: <author>`: the agent's own name as its instructions give it, never the account's or
the human's. No "Generated with" or other tool footer.

## Replacing an old issue

If it cannot be solved as written: create a new issue that says `Replaces #<n>`, and close the old one with a `close`
comment pointing to it.
