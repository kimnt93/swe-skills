Closes #<issue number, or "Refs #<n>" for partial work>

## Why
<the problem, in 1 to 3 sentences>

## What changed
- <the real symbols, endpoints, screens or files; a table when it compares several things>

## Review fix <!-- optional -->
<only after a FAIL or Changes required: what the earlier head got wrong and how this head fixes it>

## Scope
<what this covers; what it leaves out and why; any file added outside the owned list>

## Blast radius
<who or what it touches, and why that is safe>

## Verification <!-- needs code -->
- **Unit tests:** <the test files and their command with its result; or "none:" and why this kind cannot apply>
- **Functional tests:** <what they drive through the real entry point, with which local or disposable dependencies, and the result; or "none:" and why this kind cannot apply>
- `<command>`: <result, for example 124 tests passed>
- <a manual or live proof: what you ran and what you saw>

## Logic proof <!-- optional -->
- **Holds:** <only when the change holds risky logic or touches a file a logic.json covers: paste what @PLUGIN@-logic-gate printed, unchanged (the logic-proof skill)>
- **Broken:** <rule, input, expected, got; or: none>
- **Not proved:** <rule and why; or: none>
- **Assumed:** <assumption and its guard; or: none>
- **Planted faults:** <n of n noticed; or: not run (quick)>
- **Rules changed:** <what differs from the base; or: none>
- **Run:** `@PLUGIN@-logic-gate run --full` at <40-character sha>: <exit code, time, tool versions>

Created: <author>
