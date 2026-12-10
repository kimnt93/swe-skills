# The mobile test plan

A JSON file you write **before** the run, in the shape of [web-testing's plan](../../web-testing/references/plan.md):
`environment`, `functions` with `id`, `name`, `steps`. A full one: [example plan](../assets/example-plan.json). An unknown
key is refused, so a typo cannot silently drop an expectation.

| Key | Meaning |
|---|---|
| `environment` | `local` or `staging`. `production` is refused |
| `app` | `{"android": "<package>", "ios": "<bundle id>"}`, at least one; there is no `target` |
| `devices` | `["phone", "tablet"]`: the sizes the plan is meant for; a run on another size is refused |
| `functions` | one thing a user wants done each; each starts with a `launch` and stops at its first step that does not pass |

## Steps

| `action` | Needs | What happens |
|---|---|---|
| `launch` | `expect` | the app is stopped, its data cleared (Android), started fresh; first step of a function |
| `tap` | `on`, `expect` | a real touch on the control |
| `fill` | `on`, one input | the field's text is replaced |
| `type` | `on`, one input | text is appended to the field |
| `key` | `key`, `expect` | `enter`, `back` or `dismiss-keyboard` (iOS: the return key, the runner cannot dismiss) |
| `scroll` | `direction`, `expect` | `up`, `down`, `left`, `right` |
| `expect` | `expect` | nothing is done; something must appear |

`launch`, `tap`, `key` and `scroll` each record a video. **One input:** `value`, `secret` (an environment variable's
name, for a password) or `env` (a variable's name, for an account name); secrets go in on stdin, never as an argument.

**`on`** names a control as agent-device finds it, with one or more of: `id` (the test id: the most stable),
`label` (its accessible name), `text`, `role` (`button`, `text-field`, ...). A button and its inner text can both match
a label: add `"role": "button"`. Two matches fail the step (`ambiguous:`), none is `control not found:`. The text of a
text field is its content: find a field by `id` or `placeholder`-like label, not by what it holds.

## Expected results

All that are given must hold within the time. `fill` and `type` take none (they expect the field to hold the input).

| `expect` key | Holds when |
|---|---|
| `text` | the screen shows a label, id or value with this text (anywhere) |
| `gone` | no node with this text is on the screen any more |
| `element` | a control described like `on` appears |

Prefer the exact result a user cares about (`Total: 29.97`) over a word that is always on screen. `expected` adds a
sentence for the report.

## Time

`max_ms`: from the action until the result is there; over it is a FAIL (`slow`). Default 2000, `launch` 8000: take it
from the requirement and say when you used the default. `timeout_ms`: when the runner gives up (default 10 s, a
`launch` 20 s, or twice the budget). `ignore_logs`: parts of a log line to leave out of the crash and error judgment;
name each one in your report with why.

## Sizes

Phone and tablet are two devices, two runs, one plan. A function that passes on the phone and fails on the tablet is a
bug of the tablet layout: the report keeps one row per function **and size**.
