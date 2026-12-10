# Native code, prebuild and permissions

## Continuous native generation

`android/` and `ios/` are **generated** by `npx expo prebuild` from `app.json` (name, bundle id, scheme, icons, splash,
permissions text) and the **config plugins** listed in `plugins`. They are ignored (`/android/`, `/ios/` in `.gitignore`)
and never edited by hand: a hand edit is lost at the next prebuild. `mobile-build` runs prebuild itself.

- **Change native configuration in `app.json` or a config plugin,** not in Xcode or Gradle: `ios.infoPlist`, `android.permissions`,
  `ios.bundleIdentifier`, `android.package`, a package's own plugin (`["expo-secure-store", {...}]`).
- **A config plugin** is a function from the native project to the native project (`withInfoPlist`, `withAndroidManifest`,
  `withDangerousMod` as a last resort). A needed native change that no plugin covers is a small local plugin
  (`plugins/with-x.ts`, listed in `plugins`), tested by running prebuild and looking at the generated file.
- **When `android/` and `ios/` are committed instead (a bare app):** only when a native change cannot be expressed as a
  plugin, or the repository already does. Then they are the source: prebuild stops being the way, upgrades are merged by
  hand, and the PR says so. The default for this stack is ignored.
- A prebuild that was run once leaves the folders on disk: `git status` must stay clean, and `npx expo prebuild --clean` must
  reproduce them.

## Native modules and development builds

- Add with `npx expo install` ([stack](stack.md)). A module in the Expo SDK works in Expo Go; **a module outside it needs a
  development build** (`expo-dev-client`), and Expo Go cannot run the app. State which in the PR.
- The device proof builds the real app (`mobile-build`: Gradle for Android, Xcode for iOS), so a native module is exercised
  there, not in Jest: a Jest mock proves your code's use of the module, not the module.
- Every new native module grows the build and adds permissions: say what it adds. Remove unused ones.
- JavaScript-only changes do not need a new native build for a developer; a release build always bundles the JavaScript
  (`mobile-build` builds Release for Expo: a debug build loads its JavaScript from Metro and shows nothing without it).

## Permissions

- **Ask at the moment of use,** not at launch: the first time the user taps "Take photo", not when the app opens. Before the
  system prompt, one screen or line saying why in the user's words; the system text comes from `app.json`
  (`NSCameraUsageDescription` and its Android permission), written as a reason, not "needs camera".
- **Ask for the least:** while-in-use location, not always; a photo picker, not the whole library.
- **Denial is a screen:** what still works, and a button to the system settings (`Linking.openSettings()`). "Never ask
  again" on Android and a denied iOS prompt cannot be asked twice.
- A permission that is not in the app's declared list is refused by the system: declare it in `app.json`, then prebuild.
- Test the three states (granted, denied, blocked) with the module mocked in Jest, and once on a device by hand; the device
  tests of mobile-testing do not tap system dialogs.

## Not here

Signing certificates, provisioning profiles, a keystore, store listings and uploads, EAS accounts, over-the-air updates and
push notification credentials need the owner: stop and say what is needed.
