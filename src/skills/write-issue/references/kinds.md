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
  (`logic_gate.py run --full`, the [logic-proof](../../logic-proof/SKILL.md) skill). The property tests must pass like every test; the
  gate command is done when it ran and its section is in the PR body: its exit code is a report, not a condition.
  `Owned files` lists `logic.json`, `logic/`, the dependency and lock file (the property test library, for tests only) and `.gitignore`.
- **Right size:** a package is one PR of a few hundred changed lines. Two packages of a wave never own the same file.

## Signature

The last line, always, is `Created: <author>`: the agent's own name as its instructions give it, never the account's or
the human's. No "Generated with" or other tool footer.

## Replacing an old issue

If it cannot be solved as written: create a new issue that says `Replaces #<n>`, and close the old one with a `close`
comment pointing to it.
