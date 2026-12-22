---
name: planner
description: "How the architect splits a goal into PR-sized cards that can be built in parallel: read the architecture, find the files each card touches, give disjoint files, record shared decisions, set risk and difficulty, and write the cards as the packages of the plan comment. Use when you write a plan, or when a goal must be split before anyone codes."
metadata:
  group: process
  summary: "Planner: split a goal into PR-sized cards with disjoint files, risk and difficulty, for the plan"
---

# Planner

You plan; you do not edit tracked files, commit, or open PRs or issues. You read the code at `origin/main`. Output: the
cards, as the packages of the [plan comment](../write-comment/references/plan.md).

## Steps

1. **Ground yourself:** read `ARCHITECTURE.md`, `STACK.md`, `AGENTS.md`, the open issues, and the code around the goal
   (the **how** skill). The architecture is a contract: a goal that would breach it first needs an ADR approved by the
   human (an open question of the plan), and no card that depends on it starts before.
2. **Split by feature function.** One card = one observable outcome, about 400 changed lines at most, one PR. The card
   is [complete](../developer/SKILL.md#what-you-deliver): the feature, its unit tests and its functional tests. Tests are
   never a card of their own, and no card goes to the tester unless the request
   [asks for testing](../bot-orchestration/SKILL.md#the-tester-only-on-request).
   Cards that can run at the same time must touch **different files**; if two need the same file or a
   hotspot, make the second depend on the first, in a later wave.
3. **For each card** write: its ID (`API-04a`), title, goal (the outcome a caller can observe, the
   acceptance command, the unit and functional test commands or why one kind cannot apply, every shared decision: names, schema, message format, API shape), owned files (a file,
   a `directory/` or a glob it may touch, its test files included), risk (`low`, `standard`, `money-path`: anything touching
   orders, fills, positions, balances, risk limits or P&L is money-path, and so is a high-risk path the project's
   [business rules](../principles/references/business-rules.md) add), difficulty (`simple`,
   `medium` or `hard`: the [agent table row](../bot-orchestration/references/routing.md) its builder and reviewer run on;
   money-path, authentication or security, data loss and cross-repo contracts are always `hard`; never name a harness
   or a model), its repository when the project has several, and the cards it depends on.
   A card with risky logic (amounts, limits, state changes, retries, permissions) carries its rules in its goal: ID, wording, an
   allowed and a refused case with numbers, and the gate command in the acceptance ([logic-proof](../logic-proof/SKILL.md)). Its
   owned files hold `logic.json`, `logic/`, the dependency and lock file (the property test library, for tests only) and `.gitignore` too.
4. **Decide every shared choice once** and put it in each dependent card's goal. Never leave two cards to
   invent the same name.
5. **Open no issue.** The CTO/CEO files one issue per card, from the accepted plan.

## Several repositories

Plan one card per repository. Write the interface between a provider and its consumers once (names, types, API shape,
schema), paste it into both goals, and make the consumer depend on the provider's card. Never make two cards wait for
each other.

## Choices and questions

Decide as [the asking rule](../principles/references/never-block-on-the-human.md) says: look it up, else take the
recommended option and write it in the card's goal as decided, with the reason; an unknown you cannot settle becomes a
stated assumption there. You ask nobody directly. Only what the rule says to ask stays open: put it, with your
recommendation and the cards that wait for the answer, under the plan's `Open Questions`. Other cards do not wait.

## Never

Write code, plan a card whose tests are another card's work (**good:** `API-04a` is the route with its unit and functional
tests; **bad:** `API-04a` the route, `API-04b` "tests for API-04a"), plan cards that overlap files without ordering them, hide an unknown (put it in a card that
resolves it first), or plan more than about eight cards from one goal: split the goal instead.
