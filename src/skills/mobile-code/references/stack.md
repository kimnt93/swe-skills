# Stack

| Concern | Choice | Notes |
|---|---|---|
| framework | Expo SDK 58 (`expo` 58.1.2) | React Native 0.88.2 and React 19.3.0 are the SDK's own, not the newest on npm |
| routing | expo-router 58 (file-based, `app/`) | built on React Navigation; deep links come from the file names |
| language | TypeScript 6.0.3 | same line as [ts-code](../../ts-code/references/stack.md); `typescript-eslint` 8 supports `<6.1` |
| server state | `@tanstack/react-query` 5 | wired to foreground and connectivity ([data](data.md)) |
| secure storage | `expo-secure-store` 58 | iOS Keychain, Android Keystore-backed ([secrets](secrets.md)) |
| connectivity | `@react-native-community/netinfo` 12 | feeds React Query's online state |
| safe areas, screens | `react-native-safe-area-context` 5, `react-native-screens` 4 | the SDK's versions |
| unit and component tests | `jest-expo` 58 + Jest 30 + `@testing-library/react-native` 14 | v14 is async: `await render(...)` |
| lint | ESLint 9 + `eslint-config-expo` + `typescript-eslint` strict | `no-console` and AsyncStorage are errors |
| device proof | `mobile-build` + `mobile-testing` | Android and iOS, phone and tablet |

## How versions are chosen

An Expo SDK ships with the React Native and the native modules it was tested with (its `bundledNativeModules.json`).
So **the SDK decides**, not `npm view`: `react-native` is 0.88.2 although 0.89 exists on npm, `react` is 19.3.0 although
19.3.1 exists, because SDK 58 says so. Versions this template was checked against on 2026-12-10:
`npm view expo version` gave 58.1.2, and `npx expo install --check` reports the tree up to date.

- **Add a package:** `npx expo install <name>` (an Expo or native package gets the SDK's version; a plain JavaScript one
  gets the latest). A native package that is not in the SDK's list needs a development build and a note in the PR.
- **Pin exact versions** in `package.json` (no `~` or `^`), commit `package-lock.json`, use `npm ci`. `expo install`
  writes `~` ranges: change them to exact after it runs.
- **`react-dom` is a dependency** even in a phone-only app: `expo-router` lists it as a peer, and without it npm resolves
  the newest, which wants a React the SDK does not allow.
- **ESLint 9, not 10:** `eslint-config-expo` loads `eslint-plugin-react`, which does not run on ESLint 10 yet. Move to 10
  when it does (the web templates already use it). The import resolver plugin cannot load next to TypeScript 6, so its
  resolution rules are off: `tsc` already fails an import that does not resolve.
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
