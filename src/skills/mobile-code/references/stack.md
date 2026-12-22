# Stack

The exact versions are in the template's `package.json` and lockfile, and nowhere else.

| Concern | Choice | Notes |
|---|---|---|
| framework | Expo SDK (`expo`) | React Native and React are the SDK's own, not the newest on npm |
| routing | `expo-router` (file-based, `app/`) | built on React Navigation; deep links come from the file names |
| language | TypeScript | same line as [ts-code](../../ts-code/references/stack.md); `typescript-eslint` sets the newest one you can use |
| server state | `@tanstack/react-query` | wired to foreground and connectivity ([data](data.md)) |
| secure storage | `expo-secure-store` | iOS Keychain, Android Keystore-backed ([secrets](secrets.md)) |
| connectivity | `@react-native-community/netinfo` | feeds React Query's online state |
| safe areas, screens | `react-native-safe-area-context`, `react-native-screens` | the SDK's versions |
| unit and component tests | `jest-expo` + Jest + `@testing-library/react-native` | rendering is async: `await render(...)` |
| lint | ESLint 9 + `eslint-config-expo` + `typescript-eslint` strict | `no-console` and AsyncStorage are errors |
| device proof | `mobile-build` + `mobile-testing` | Android and iOS, phone and tablet |

## How versions are chosen

An Expo SDK ships with the React Native and the native modules it was tested with (its `bundledNativeModules.json`).
So **the SDK decides**, not `npm view`: a newer `react-native` or `react` on npm is not for this app until an SDK names it.
`npx expo install --check` says whether the tree agrees with the SDK.

- **Add a package:** `npx expo install <name>` (an Expo or native package gets the SDK's version; a plain JavaScript one
  gets the latest). A native package that is not in the SDK's list needs a development build and a note in the PR.
- **Pin exact versions** in `package.json` (no `~` or `^`), commit `package-lock.json`, use `npm ci`. `expo install`
  writes `~` ranges: change them to exact after it runs.
- **`react-dom` is a dependency** even in a phone-only app: `expo-router` lists it as a peer, and without it npm resolves
  the newest, which wants a React the SDK does not allow.
- **ESLint 9, not 10:** `eslint-config-expo` loads `eslint-plugin-react`, which does not run on ESLint 10 yet. Move to 10
  when it does (the web templates already use it). The import resolver plugin cannot load next to TypeScript 6, so its
  resolution rules are off: `tsc` already fails an import that does not resolve.
- **`overrides` in `package.json`** lifts `parse5`, which only the tests' `jsdom` uses, over a known denial of service: `jsdom`
  still asks for the line before the fix. Take it out when `npm audit` is clean without it.
- **Upgrade one SDK at a time,** one PR: `npx expo install expo@<next>`, then `npx expo install --fix`, `npx expo-doctor`,
  the template's checks, and a device run. Read the SDK's changelog for removed APIs first.

## New app

Copy `assets/expo-app` (two screens, one API call with loading, error, offline and ready states against a mock, a form, a
secure-store token, tests), change `name`, `slug`, `scheme` and the bundle id and package in `app.json`, and run
`npm ci && npm run typecheck && npm run lint && npm test && npm run export`. The mock serves the app while
`EXPO_PUBLIC_API_BASE_URL` is unset; scenarios `slow`, `error` and `flaky` (`EXPO_PUBLIC_MOCK_SCENARIO`) make each state
reachable on a device.

`tsconfig.json` extends `expo/tsconfig.base` and adds `strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`
and `verbatimModuleSyntax`: the same strictness as the web templates. No `any`, no `@ts-ignore`.
