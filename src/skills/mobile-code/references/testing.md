# Tests

Two layers, as for the web: fast component tests, then the app on a device.

## Unit and component tests: jest-expo and Testing Library

`npm test` runs Jest with the `jest-expo` preset (`package.json` `"jest"`), `@testing-library/react-native` 14 and
`jest.setup.ts` for the native modules' test doubles.

- **v14 is async:** `await render(...)`, `await fireEvent.press(...)`, `await screen.findBy...`. A forgotten `await` is a test
  that passes before anything rendered.
- **Query by role and name:** `getByRole("button", { name: "Get quote" })`, `getByLabelText("Quantity")`, `getByText(...)`.
  Not by `testID` unless there is no role. A control a test cannot find by role is not accessible ([screens](screens.md)).
- **One fresh query client per test** (`renderWithQuery`): no cache shared between tests, retries without real delays, no
  garbage-collection timer that keeps Jest alive.
- **Mock at the edges:** the fetch (the mock server `createMockFetch`, or a `jest.fn`), `expo-secure-store` (in memory),
  `expo-router`'s `useRouter` when a screen navigates, NetInfo and safe-area (their official mocks in `jest.setup.ts`).
  A `jest.mock` factory may only use variables named `mock...`.
- **Test the states, not the pixels:** loading, ready, retryable error and its Try again, a non-retryable error, offline and
  back online, a validation error that sends nothing, a busy button that does not send twice.
- **A route test:** `renderRouter` from `expo-router/testing-library` with `initialUrl` opens a deep link (`app.test.tsx`).
- Test files sit beside the code (`*.test.ts(x)`). Money assertions compare strings. Code that must calculate amounts or limits has property
  tests (fast-check), one per rule: the [TypeScript example](../../logic-proof/assets/properties/typescript/tests/payout.rules.test.ts) of the [logic-proof](../../logic-proof/references/property-tests.md) skill.
- `npm run typecheck && npm run lint && npm test && npm run export` is the template's check: `export` bundles the app for
  Android and iOS with Metro, so a missing module or a bad import fails here.

## The functional proof: a device, phone and tablet, Android and iOS

Jest cannot show a keyboard covering a button, a native module's failure or a layout on a tablet. The proof is the real
app on a virtual device:

1. **Build and run** with [mobile-build](../../mobile-build/SKILL.md): `android.py build` and `boot --kind phone|tablet`;
   for iOS (a Mac over SSH) `ios.py sync`, `deps`, `device --kind phone|tablet`, `build`, `install`. Open a screenshot first:
   a blank screen is a failed build.
2. **Write a plan** ([mobile-testing](../../mobile-testing/SKILL.md), its [plan](../../mobile-testing/references/plan.md)):
   one function per thing a user does, with the exact result expected, written before the run. Controls are found by what
   this skill set: `{"role": "button", "label": "Get quote"}`, `{"id": "quantity"}`.
3. **Run it on every size and platform** the app ships on: Android phone, Android tablet, iOS phone, iOS tablet, from the
   same plan. A function that passes on the phone and fails on the tablet is a layout bug.
4. **Plant a bug in a copy once** when proving a new plan: the plan must fail on it with the reason you expect.

The template's plan is `assets/quoteshop-plan.json`: prices appear, a quote of three, the coupon, a quantity outside 1 to
99, sign in and out (the secure store), run on a phone and a tablet. Its taps have `max_ms: 5000`: on iOS every call crosses
the link to the Mac, and the plan says so as a requirement. For the iOS keyboard: a tap whose control is covered presses the
return key once and taps again, as a person would; a plan that depends on that has a layout problem to look at
([screens](screens.md)).

Never loosen an expected result or a time budget to turn a FAIL into a PASS: fix the app or say why the requirement
changes.
