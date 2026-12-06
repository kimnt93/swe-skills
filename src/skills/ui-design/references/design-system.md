# Design system

One design system for every screen of the product, built before the screens. Three layers; each imports only the
layers below it.

| Layer | Where | Holds | In the real apps |
|---|---|---|---|
| tokens | `src/tokens/` | every colour, size, font, radius, duration and breakpoint | copied as they are |
| primitives | `src/primitives/` | the only HTML elements, `className`, CSS and DOM events | rewritten per platform, same props |
| screens | `src/screens/` | pure views of a state, and the reducers and hooks that drive them | copied as they are |

## Tokens

- **TypeScript objects, `as const`:** sizes as numbers of pixels (React Native takes numbers), colours as hex strings.
  Scales for space, radius, font size, weight, line height, duration, border width, target size, breakpoints and
  layout widths.
- **Colours by role:** a private palette, then roles (`bg.surface`, `text.muted`, `action.primary`, `status.danger`).
  Primitives use roles only. A theme is an object of the type `ColorTheme`, so a dark theme is one more object.
- **One way into CSS:** `src/tokens/css.ts` writes them as custom properties (`--color-text-muted`, `--space-4`), and
  CSS reads only `var(--...)`.
- **Tested:** `tokens.test.ts` checks the contrast of every text and background pair (4.5:1 for text, 3:1 for large text
  and controls) and that every `var()` in the CSS names a token that exists.
- **A new value is a new token first.** The handoff check fails a colour written anywhere else; write sizes as tokens
  too.

## Primitives

- **Props a React Native component can take unchanged:** `onPress`, never `onClick`; `label` as a string for a control;
  named options (`variant`, `tone`, `weight`) instead of styles; `lines` to clamp text; `announce` for a live change. No
  `className`, `style` or rest props, and no DOM types (events, elements, refs) in a prop.
- **Semantics inside:** `Screen` renders the one `main`, the one `h1` and the page title; `List` is a labelled list;
  a `ListRow` with `onPress` is a button; a danger `Notice` is an alert and any other a status; `Skeleton` is a busy
  status with a label; `Text announce` is a polite live region.
- **Layout and interaction inside:** a primitive decides how it looks at each width (container or media queries on the
  breakpoint tokens), and owns hover, active, visible focus, disabled and the larger touch size.
- **Keep the set small.** Add one when two screens need the same thing, or a screen would otherwise need an element.

## Screens

- `<Name>View.tsx` is a pure function of a state (`loading | error | ready`, each with its data) and callbacks: no
  loading, no timer, no element.
- `<Name>.tsx` holds the reducer, every transition as a pure function with its tests, and the hook that drives it from
  the API contract: load, retry, page, live events, and cancel on unmount with an `AbortSignal`.
- `format.ts` formats with `Intl` in one place: money from decimal strings, dates in a fixed zone, counts with plurals.
- **Copy is part of the design.** Write it as the product will say it: what happened and what the user can do next.

## The gallery

- `src/gallery/states.tsx` builds every state of `design.json` through the screen's own reducer from mock data, so
  every state shown is one the app can reach.
- `/gallery` shows them all at a chosen width; `/gallery/<screen>/<state>` shows one alone, the address the screenshots
  and the browser check open.
- `gallery.test.tsx` fails on a state of `design.json` the gallery lacks, a state it has that `design.json` does not
  name, and a state without exactly one `h1` and one `main`.

What moves to which app, and how, is in the [porting notes](../../design-handoff/references/porting.md).
