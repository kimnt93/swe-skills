# Workflow: brief, flow, screens, rounds

## The brief

Before any file, write the brief at the top of the design PR (and keep it current):

- **Who** uses it, on which device first, and how often.
- **The task** they finish, in their words: "find a late order and see why it is late", not "an orders page".
- **The data** they see and change, by name, and where it comes from: an existing API (read its OpenAPI file) or one
  that does not exist yet (the contract you write becomes its input).
- **Success:** what they can do afterwards that they could not, and how fast.
- **Out:** what this request does not cover.

What is missing and decides the design (who the user is, a rule of the business) goes to the owner in one message, with
your assumption; carry on with the assumption meanwhile. What you can settle by trying goes into the prototype instead
of a question.

## The flow

List the screens and every way between them: the entry, the way forward, the way back, and where an error or a missing
item leads. Then, per screen, its states. Write both into `design.json`:

```json
"order-detail": {
  "title": "Order",
  "states": {
    "ready": "one order: its lines, the customer, the address and a note, the live feed open",
    "missing": "the link names an order that does not exist: says so and leads back to the list",
    "empty": "none: an order always has at least one line; an order that does not exist is the missing state"
  }
}
```

The keys are the gallery's addresses and the screenshots' file names; the text is what the owner and the developers
read. A state that cannot happen says `none:` and why; the check accepts nothing else for a missing state.

## The screens

Design system first, then the contract and mock data, then the screens one at a time: the view of each state, then the
reducer and the hook that move between them, then the gallery entries. Run `npm run dev` and look after every screen.
The first version has every screen of the flow and every state, plainly styled; polish comes after the flow is right.

## One design per request

Make one design and stand behind it. No A and B, no "option 2" folder, no switch between looks: the owner judges a
design, not a menu. A real fork (a list or a board) you settle yourself by trying both in the prototype and keeping
one; name the one you dropped and why in the PR.

## Rounds with the owner

The owner (or the CEO for them) looks at the screenshots, the gallery and the prototype, and answers on the design card.
Each answer is a round:

1. Read all of it; restate each point as a change to a screen or state.
2. Change the design system first when the point is about colour, type or spacing everywhere.
3. Push the new version to the same PR, with `make verify` green, and write in the PR what changed per point and which
   states moved. The browser check against the last version's screenshots shows every pixel that moved
   ([browser check](browser-check.md#compare-with-the-last-version)).
4. Point the owner at the new screenshots. Repeat until they accept one version by its commit.

After the acceptance, the design is frozen at that commit: a later change is a new round and needs a new acceptance.
