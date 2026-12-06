# States

A screen is designed when every state it can be in is designed. Each state of `design.json` exists twice: frozen in the
gallery (built by the screen's reducer from mock data) and live in the prototype (a scenario of the mock API,
`/?scenario=<name>`), so the owner sees both the picture and how the screen gets there and out again.

| State | What it shows | Prototype scenario |
|---|---|---|
| `ready` | a normal day: realistic data in every status, the live feed open | the mock API with the ready set |
| `loading` | the first load: placeholders shaped like the content, labelled for screen readers | an API that never answers |
| `empty` | nothing yet: what will appear here, and how it gets here; not a blank page | an empty set |
| `error` | what failed in the user's words; a retry when the API says it may help, none when not | the first answer fails (`503`, retryable) |
| `slow` | still loading after 3 seconds: say so, keep the placeholders | answers after 6 seconds |
| `large` | the most the API returns: thousands of rows, a page and a way to the next, every edge case at once | the large set with its edge cases |
| `realtime` | changes while the screen is open: new and changed items marked, counted once, announced politely, the marks gone after 10 seconds | the live feed sends, repeats a message |
| others the screen has | such as `reconnecting` (the feed dropped: keep the data, say so) or `missing` (the address names nothing: say so, lead back) | the feed drops and reopens; an unknown id |

## Rules

- **A state the screen cannot reach says why:** `"empty": "none: an order always has at least one line"`.
- **Large means the edge cases too:** long and unbroken names, right-to-left and CJK text, zero and huge amounts, many
  lines, long notes (the `mock-data` skill builds them), on the first page where the screenshot sees them.
- **Realtime is designed, not just wired:** where a new item appears, how it is marked and for how long, what a screen
  reader hears, what happens to the user's scroll position and to a duplicate message.
- **Errors use the contract's error:** `ApiError` with `status`, `code` and `retryable` decides the copy and whether
  there is a retry; never show a status code or a stack to the user.
- **Slow is a timer on the screen,** not a longer spinner: after 3 seconds the copy changes.
- **Nothing hides a state:** a toast that vanishes before the screenshot, or an animation in the middle, is not a
  state. Screenshots run with reduced motion and a fixed clock.

## Tests that prove them

- The reducer: every transition, with fake timers for slow, settle and the live feed (`OrderList.test.tsx`).
- The gallery: every state of `design.json` renders, with one `h1` and one `main` (`gallery.test.tsx`).
- The flows, end to end on the scenarios: open and back, retry after an error, slow after 3 seconds, live changes
  counted once, a missing item (`e2e/flow.spec.ts`).
- The screenshots and the axe audit of every state at every width (`e2e/shots.spec.ts`), then the handoff check.
