# Checks

Both scripts use the Python standard library only, and both have a `--self-test`. Copy `scripts/` of this skill into
the design repository at `tools/skills/design-handoff/scripts/`, so CI runs the same check as every agent.

## The handoff check

```bash
python3 tools/skills/design-handoff/scripts/design_check.py .            # after the lint report and the screenshots
python3 tools/skills/design-handoff/scripts/design_check.py . --static   # all but the screenshots, while you work
```

`make verify` runs it last, after `npm run lint:report` (the lint results and the resolved rule set in `.design/`) and
the screenshots (`shots/<width>/<screen>/<state>.png`, with a record per state in `.design/shots/`). Exit 0 lets the
handoff go; 1 prints one finding per line, `<file>:<line>: <rule>: <what>`; 2 is a usage error.

| Rule | Fails on | Fix |
|---|---|---|
| `states` | `design.json` lacks ready, loading, empty, error, slow, large or realtime for a screen, or a width; a `none:` state with no reason | design the state, or say why it cannot happen |
| `shots` | a state without a screenshot at a width, one of the wrong size, or one older than the code | run the screenshots again; a missing one means the gallery lacks the state |
| `overflow` | a state that scrolls sideways at a width (by how many pixels) | wrap or clamp the text, let the row stack |
| `axe` | an accessibility violation the browser found in a state | the rule's help text names the element; fix the primitive when every screen has it |
| `console` | a state that logged an error or threw | the record names the message |
| `tokens` | a colour written outside `src/tokens/`: hex, `rgb()` and its kin, a named colour | use a colour role; add a token first when none fits |
| `a11y-lint` | an accessibility-lint error; an accessibility rule set below `error`; a comment that turns a rule off | fix the markup, never the rule |
| `portable` | a screen that uses an HTML element, `className`, `style`, a DOM event or a browser API, or imports mock data | move it into a primitive; take data through the contract |
| `mock-only` | `fetch`, a socket, an event source, `XMLHttpRequest`, a beacon, an `http` address or an environment read | use the mock API; no design needs another host |
| `versions` | the Playwright image in the `Makefile` and `@playwright/test` at different versions | move both together |

## The browse pass

```bash
python3 tools/skills/design-handoff/scripts/browse_states.py . --url http://127.0.0.1:3000 \
    [--out .design/browse] [--baseline <last version's screenshots>] [--only <screen>[/<state>]]
```

It drives agent-browser (`AGENT_BROWSER` names another binary). Install it once with
`npm install -g agent-browser && agent-browser install --with-deps`; its own guide is `agent-browser skills get core`.
Over every state at every width of `design.json` it sets the viewport, light colours and reduced motion, and records
a full-page screenshot, the axe audit with the WCAG 2.0, 2.1 and 2.2 A and AA rules, console and page errors, and CLS
and LCP; with `--baseline`, a pixel diff and a diff image per state. The browser may reach only the host of `--url`.

- **Exit 0** no problem, **1** an accessibility violation, a console or page error, or a layout shift over 0.1 in some
  state, **2** a usage error, or agent-browser failed (the message says which command).
- **A changed screenshot never fails it:** a new version moves pixels on purpose. List the intended changes in the PR,
  and fix the ones you did not intend.
- Its screenshots are a desktop browser at each width; the CI screenshots also emulate touch at tablet and mobile, so
  sizes that only touch gets show there.

How to run it while you design, and how to click through the prototype by hand: the
[browser check](../../ui-design/references/browser-check.md) of the `ui-design` skill.

## The screenshots in CI

The `verify` job runs `make verify`; its screenshots run in the pinned Playwright image (Docker), so a local run and CI
render the same pixels. The job uploads `shots/` and `.design/` as the `design-shots` artifact even when a check failed,
so the owner and the reviewer can see what failed. They are not committed: the artifact of the accepted head is the
record, kept for its retention period, and the merged commit rebuilds it.
