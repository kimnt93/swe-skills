# Porting notes

The developers build the real UI from the merged design, at its commit. The design is built so most of it moves
unchanged; the port is right when every state at every width looks like its screenshot and its flows pass.

| Part | Web (Vite or Next.js) | Desktop (Tauri) | Phones (React Native) |
|---|---|---|---|
| tokens (`src/tokens/`) | as they are | as they are | as they are; line height becomes points (size x ratio) |
| primitives (`src/primitives/`) | as they are | as they are | rewritten with native components, same props |
| views (`*View.tsx`) | as they are | as they are | as they are, once the primitives exist |
| reducers and `format.ts` | as they are | as they are | as they are; check the engine's `Intl` |
| loading hooks | the app's server-state layer feeds the same view states | as for the web | as for the web |
| contract (`src/contract/`) | the API client implements it | the same client, or native calls behind it | the same client |
| mocks and gallery | test data at most | test data at most | test data at most |
| flows (`e2e/flow.spec.ts`) | the app's end-to-end tests | the same, against the bundle | the app's end-to-end tests, rewritten for the device |

## Web: Vite or Next.js

- **Tokens:** write them as custom properties once at the root, as `src/tokens/css.ts` does (Next.js: in the root
  layout).
- **Primitives** keep their CSS modules. In Next.js, a primitive that takes `onPress` is a client component; `Text`,
  `Stack` and `Card` can stay server components. The page title moves from `Screen` to the route's metadata.
- **State:** the views take a state union (`loading | error | ready`), so the port maps the data layer onto it: React
  Query's pending, error and data in a Vite app, server components and route handlers in Next.js (the `ts-code` skill).
  The design's reducer still says what each transition must do: slow after 3 seconds, a retry only when `retryable`,
  live messages applied once by `seq`.
- **Live:** a WebSocket or server-sent events with reconnect; a message updates the cached data once by its `seq`.

## Desktop: Tauri

- **The same web build runs in the system webview,** so the web port is the desktop port. Tauri serves a static
  bundle: a Vite app, or Next.js with a static export.
- **Webviews differ by system** (Chromium-based on Windows, WebKit on macOS and Linux): run the flows on each, and
  look at the desktop and tablet screenshots there.
- **Window:** the default size is the desktop width of `design.json`; set the minimum at or above the tablet width, or
  make sure the mobile layout is right in a narrow window.
- **Native calls** (files, notifications, the keychain) sit behind the contract interface as Tauri commands; a screen
  never calls them. The content security policy lists the API's host and nothing else.

## Phones: React Native

The app is written with the `mobile-code` skill (Expo, expo-router, its template's `Page`, `Button`, `Field` and `Notice`).

| Primitive | Native |
|---|---|
| `Screen` | a safe-area view with a scroll view; the title goes to the navigator and is a header for screen readers |
| `Stack`, `Card`, `Columns` | `View` with flex and `gap`; `Columns` switches on `useWindowDimensions()` and the breakpoint tokens |
| `Text`, `Heading` | `Text` with `numberOfLines` for `lines`; `Heading` has the header role |
| `Button`, `ListRow` with `onPress` | `Pressable` with the button role, `accessibilityLabel`, the disabled state and the touch target token as its height |
| `List` | `FlatList`, virtualised, with its label |
| `Notice`, `Badge`, `Skeleton` | `View` and `Text`; a danger notice has the alert role; a skeleton is busy with a label |
| `announce` | a polite live region on Android, and `AccessibilityInfo.announceForAccessibility` on iOS |

- **No CSS:** media and container queries become `useWindowDimensions()` (or `onLayout` for one component) with the
  same breakpoint tokens; hover styles have no counterpart, pressed styles do.
- **Text direction** follows each paragraph on its own; long unbroken names need the edge-case screenshots checked on a
  device.
- **Reduced motion** comes from `AccessibilityInfo.isReduceMotionEnabled()`.
- **The engine:** check that every `Intl` API `format.ts` uses exists in the app's JavaScript engine, and add a
  fallback where one does not.
- **Live:** WebSocket is built in; server-sent events need a library, or the API's WebSocket stream.
- **Navigation:** the views' callbacks (`onOpen`, `onBack`) go to the app's navigator; the design's router is not
  ported.
