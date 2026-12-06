# Every width, accessible

## Widths

The widths live in `design.json` and every state is screenshotted at each:

| Name | Viewport | Stands for |
|---|---|---|
| `desktop` | 1440 x 900 | a laptop or desktop window, the Tauri app's default window |
| `tablet` | 768 x 1024 | a tablet upright, a narrow desktop window |
| `mobile` | 360 x 800 | a small Android phone, the narrowest common width |

Design mobile first: one column, then add a column where the content earns it. The breakpoint tokens (600 and 1024)
are where layouts change; write them as numbers in `@media` and `@container`, which cannot read custom properties.

- **Container queries for components** (a row lays out by the width it gets), media queries for the page frame.
- **No sideways scroll** at any width: the screenshots measure it and the check fails a state that overflows.
- **Long text wraps** (`overflow-wrap: anywhere` on names, addresses and notes) or is clamped with `lines` and shown in
  full one level deeper; numbers use tabular figures and never wrap.
- **Right-to-left and mixed text:** user text sits in its own element with `dir="auto"` (the `Text` and `ListRow`
  primitives do it), so a Hebrew name keeps its order in an English row.
- **Touch:** targets are at least 24 px, and 44 px under `(pointer: coarse)`; nothing depends on hover. The CI
  screenshots emulate touch at the tablet and mobile widths.

## Accessible: WCAG 2.2 AA

Most of it is built into the primitives, so a screen gets it by using them:

| Need | How |
|---|---|
| one `main`, one `h1`, a page title | `Screen` |
| headings in order | `Heading` level 2 and 3 under the screen title |
| a name for every control and list | `Button label`, `List label`; a row that opens something is one button |
| contrast 4.5:1 for text, 3:1 for large text and controls | colour roles, checked by `tokens.test.ts` and axe |
| a visible focus on everything that takes it | `:focus-visible` with the focus token, never `outline: none` alone |
| changes read out | `Text announce` and `Badge announce` (polite), a danger `Notice` (alert) |
| loading read out | `Skeleton` is a busy status with a label |
| colour never the only signal | a status is a word in a badge; a new row has a `New` badge, not just a tint |
| reduced motion | animations stop under `prefers-reduced-motion` |
| zoom to 200 % and text spacing | relative layout, no fixed heights on text |

Two checks gate it, and both must be clean in every state at every width:

- **Lint:** the jsx-a11y rules, all at `error`; the handoff check fails any of their errors, a rule set below `error`,
  and an `eslint-disable` comment.
- **axe** with the WCAG 2.0, 2.1 and 2.2 A and AA rules, in the screenshot run and in the browser check.

Tools catch about half of what fails people. Also walk each screen with the keyboard (Tab, Shift+Tab, Enter, Escape)
in the prototype and read the accessibility tree of each state ([browser check](browser-check.md)): the order, the
names and the roles must make sense without the picture.
