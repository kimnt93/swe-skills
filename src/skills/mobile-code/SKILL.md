---
name: mobile-code
description: "Write, change or review a phone and tablet app with Expo (React Native) and TypeScript in this stack: the Expo SDK and how its versions are chosen (npx expo install), expo-router screens, navigation and deep links, phone and tablet layouts, safe areas, the keyboard covering a button, touch targets, accessibility roles and labels (what mobile-testing finds controls by), React Query on a phone (offline, reconnect, background and back, long lists), tokens only in the secure store, what the bundle makes public, config plugins and prebuild, permissions asked when used, jest-expo and Testing Library tests, and a tested template. Use for any Expo or React Native task: scaffold an app, add a screen, call the API, fix a layout or keyboard bug, store a token, add a native module, write tests, or build a merged design. Signing, store uploads, over-the-air updates and push accounts need the owner."
metadata:
  group: language
  summary: "Phone and tablet apps: Expo (React Native) + TypeScript, with a tested template"
---

# Phone and tablet apps (Expo)

The sibling of [ts-code](../ts-code/SKILL.md). Read this page, then the references that match the request. What is the
same as the web stays there: strict TypeScript, the API client and its envelope
([api-client](../ts-code/references/api-client.md)), money as strings, the readable-code rules
([readable-code](../ts-code/references/readable-code.md)), no secrets in the client. This skill is what differs on a phone.

## How to work

1. **Discover first:** `package.json` (the Expo SDK in `expo`), `app.json`, the lockfile, `app/` (expo-router), whether
   `android/` and `ios/` are committed ([native](references/native.md)).
2. **Start from the template** `assets/expo-app` for a new app, then read the topic below.
3. **Native modules by `npx expo install <name>`,** never `npm install`: the SDK picks the version that matches its React
   Native ([stack](references/stack.md)).
4. **Build inside out:** API types and the client call → a data hook → the screen's states (loading, error, offline,
   ready) → the route. Every control gets a role and a label ([screens](references/screens.md)).
5. **Verify:** `npm run typecheck && npm run lint && npm test && npm run export`, then prove it on a device:
   [mobile-build](../mobile-build/SKILL.md) builds and runs it, [mobile-testing](../mobile-testing/SKILL.md) tests it on
   Android and iOS, phone and tablet ([testing](references/testing.md)). Report what ran.

## Which reference to read

| The request mentions | Read |
|---|---|
| new app, scaffold, Expo SDK, versions, upgrade, pins, ESLint, TypeScript | [stack](references/stack.md) |
| screen, navigation, expo-router, deep link, tablet, safe area, keyboard, touch target, accessibility, a merged design | [screens](references/screens.md) |
| API call, React Query, offline, reconnect, background, long list, pagination, errors | [data](references/data.md) |
| token, login, secure store, AsyncStorage, secret, `EXPO_PUBLIC_`, environment, bundle | [secrets](references/secrets.md) |
| native module, config plugin, prebuild, `android/`, `ios/`, permission, camera, location, dev build | [native](references/native.md) |
| tests, jest-expo, Testing Library, a device run, a plan for mobile-testing | [testing](references/testing.md) |
| amounts, limits, rounding, state changes, retries, duplicates, permissions: rules and their proof | the [logic-proof](../logic-proof/SKILL.md) skill |
| logging, errors to Sentry, tracing | the `service-errors`, `service-logging`, `service-tracing` skills |

## Rules that always apply

- **Versions come from the SDK:** `npx expo install`, then `npx expo install --check` is clean. The lockfile is committed
  and CI uses `npm ci`.
- **Every control has a role and a name:** `accessibilityRole`, an accessible name equal to the visible label, a `testID`
  on inputs. That is what a screen reader reads and what mobile-testing finds it by.
- **A touch target is at least 48 dp** (44 pt on iOS). A button or a result never sits where the keyboard covers it.
- **Layout follows the window,** not the device model: `useWindowDimensions()`, safe areas, a readable width on a tablet.
- **Server state in React Query,** told about the phone: foreground, connectivity. Offline is a state the screen shows,
  not an error.
- **A token lives in the secure store only,** never in AsyncStorage, a log or a screen. Everything compiled into the bundle
  (`EXPO_PUBLIC_*`, constants) is public.
- **`android/` and `ios/` are generated** by prebuild from `app.json` and the config plugins: ignored, never edited.
- **A permission is asked at the moment of use,** with a reason the user can read, and denial has a screen.

## Out of scope

Code signing, store uploads (App Store, Play Store), over-the-air updates and push notification accounts need the owner's
accounts and keys: stop and say what is needed. Real devices are out of scope here too ([mobile-build](../mobile-build/SKILL.md)).

## One good, one bad

- **Good:** "Added the Prices screen: loading, retryable error, offline and ready states from React Query, each tested;
  `npx expo install --check` is clean; built and run on an Android and an iOS simulator, phone and tablet, with the
  mobile-testing plan: quote and coupon pass."
- **Bad:** "Added `npm install some-native-lib`, it compiles on my machine": a version the SDK never tested, no device run.
