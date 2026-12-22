---
name: ui-design
description: "Design product screens by writing them: a running React + TypeScript + CSS app (Vite) on mock data, with no design tool. Brief, then flow, then screens as components on one shared design system (tokens, and primitives with no DOM-only logic so React Native can port them); every state of every screen (loading, empty, error, slow, large, realtime) in a gallery and a clickable prototype, at desktop, tablet and mobile widths, accessible to WCAG 2.2 AA, looked at in a real browser with agent-browser. One design per request, iterated with the owner. Use when asked to design a screen, a flow, a feature's UI or a design system, or to change a design. The data behind it is mock-data, the PR and the screenshots design-handoff, the whole run playbook-design."
metadata:
  group: language
  summary: "Design by writing it: a Vite + React app on mock data, tokens first, every state at every width"
---

# UI design

You design by writing the screens: a web app that runs on mock data. It is the design the owner judges, and the
reference developers port to the real apps: Next.js or Vite on the web, Tauri on the desktop, React Native on phones.
No design tool, no real API, no second variant.

**Start from the template**, `assets/design-app`: tokens, primitives, two example screens with every state, mock data,
the gallery, the prototype, the screenshots and the handoff check, all passing `make verify`
([its README](assets/design-app/README.md)). A new design repository starts as a copy of it with the check scripts of
the `design-handoff` skill in `tools/skills/`; a repository that has a design extends it. The example screens (orders)
show the shape: replace them with yours and keep the structure.

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

## How to work

1. **Brief.** Restate the request in a few lines: who uses it, the task they finish, the data they see and change,
   what success looks like and what is out ([workflow](references/workflow.md)).
2. **Flow.** The screens, how a user moves between them and back, and what each does when data is slow, missing or
   wrong. Write every screen and state into `design.json`, one line each on what it shows.
3. **Design system first.** Tokens, then the primitives the screens need. A screen never writes a colour, a size or a
   DOM element ([design system](references/design-system.md)).
4. **Contract and mock data.** The types the screens need from the API, then seeded data, the mock API and the
   scenarios: the `mock-data` skill.
5. **Screens.** Each is a pure view of its state and a reducer hook that loads it; every state is in the gallery
   ([states](references/states.md)).
6. **Every width, accessible:** desktop, tablet and mobile, WCAG 2.2 AA ([responsive and accessible](references/responsive-a11y.md)).
7. **Look at it in a real browser** at every width with agent-browser, and fix what you see
   ([browser check](references/browser-check.md)).
8. **Hand it over:** `make verify` green, the design PR, the screenshots in CI (the `design-handoff` skill). Then
   iterate with the owner until they accept one version.

## Which reference to read

| Need | Read |
|---|---|
| the brief, the flow, one design per request, rounds with the owner | [workflow](references/workflow.md) |
| tokens, primitives, screens, the gallery; what ports to React Native | [design system](references/design-system.md) |
| loading, empty, error, slow, large, realtime and the rest: what each shows, how it is built | [states](references/states.md) |
| widths, breakpoints, overflow, touch, long and right-to-left text, accessibility | [responsive and accessible](references/responsive-a11y.md) |
| a real browser: every state at every width, clicking through the prototype, diffs | [browser check](references/browser-check.md) |

## Rules that always apply

- **One design per request.** No variants or alternatives to choose from. The owner iterates with you on the one
  design; each round is a new version on the same PR.
- **Mock data only.** Never call a real API, read a real database or copy real customer data. No `fetch`, socket,
  event source or environment variable in the app; the check fails them.
- **Tokens only, primitives own the DOM.** Colours, sizes, fonts and motion live in `src/tokens/`; HTML elements,
  `className` and CSS live in `src/primitives/`; screens use primitives and nothing else.
- **Every state of every screen,** or `none:` and the reason in `design.json`. A state the gallery does not show is not
  designed.
- **Same pixels every run:** seeded data, the clock fixed at `now` in `design.json`, reduced motion in screenshots.
- **Accessible:** zero accessibility-lint errors and zero axe violations (WCAG 2.2 AA) in every state at every width.
- **Never merge,** neither your design PR nor anything in a product repository.

## Done

`make verify` exits 0 on the committed head, the browser check reports no problem, every state of `design.json` has
a screenshot at every width, and the design PR is open with them ([design-handoff](../design-handoff/SKILL.md)).
