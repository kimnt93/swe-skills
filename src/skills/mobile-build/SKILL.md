---
name: mobile-build
description: "Build an Android or iOS app from a checkout and run it on a virtual device, headless, each run on a device of its own: Android on this machine (find the SDK, make and boot an emulator and wait for real boot, Gradle build including Expo and React Native, install, launch, screenshot, logs, stop and delete it), iOS on a Mac reached over SSH (the Mac is one SSH host alias set outside every repository; check it, send only what git tracks, install dependencies, build for a simulator with no account or certificate, install, launch, screenshot, logs, copy results back, delete the simulator). Scripts with self-tests do the fragile parts. Real devices, signing, store uploads and keychain unlocking are out of scope. Use when asked to build, run, install or look at a mobile app, or before testing one. For the tests themselves use mobile-testing."
metadata:
  group: process
  summary: "Build a mobile app and run it on your own Android emulator or iOS simulator (Mac over SSH)"
---

# Mobile build

From a checkout to the app running on a virtual device that **only this run uses**. Developer: to see a change work.
Tester: before [mobile-testing](../mobile-testing/SKILL.md). To write the app: [mobile-code](../mobile-code/SKILL.md).

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

| Need | Read |
|---|---|
| Android on this machine | [android](references/android.md) |
| iOS on the Mac | [ios-mac](references/ios-mac.md) |

Both machines are shared with other agents. Five rules, enforced by the scripts:

1. **One device per run, by its own id.** `boot` and `device` make a new virtual device and write a claim. Every command
   names it (`--serial`, `--udid`); never `adb` alone, never `booted`. A device without your claim is somebody else's:
   no command stops, deletes or even uses it.
2. **Stop and delete what you made, at the end,** also when the run failed: `android.py down`, `ios.py down`.
3. **Builds wait in [build-slot](../build-slot/SKILL.md).** The scripts use it when it is installed; the Mac has its own
   slot (1 build at a time by default).
4. **Only git's files travel to the Mac:** tracked or untracked-but-not-ignored. An ignored `.env` stays here.
5. **No generic remote shell.** The Mac part runs only the scripts in this skill, for mobile builds.

## The Mac setting

The Mac is an SSH host alias read from `$MOBILE_MAC_HOST`, else the `mobile_mac_host` key of the plugin's
`config.json` (outside every repository). Neither set: **stop and say so**; never guess a host, never ask ssh to
discover one. Needs key login (no prompt). `$MOBILE_MAC_PATH` adds folders to the Mac's PATH when a tool lives in an
unusual place. A Mac that does not answer is a stop, not something to fix.

## Steps

1. Choose the platform from the request. Android runs here; iOS needs the Mac.
2. Follow its reference. Keep logs and evidence outside every repository.
3. Look at what you built: the screenshot, opened. A blank screen is a failed build, even with exit code 0.
4. Shut down and delete your devices; for iOS also `ios.py clean` the folder of the worktree on the Mac.
5. **The Mac sleeps?** A run keeps it awake itself (`caffeinate`, time-limited), released by `down` and `cleanup`.
6. **Connection lost (exit 255)?** Stop and say so. Still owed on the Mac: your simulators and your folders; `ios.py list`
   names them from the claims, and when the Mac answers again `ios.py cleanup --yes` deletes them (without `--yes` it only lists).

## Out of scope

Real phones and tablets, code signing, provisioning, store uploads (App Store, Play Store), unlocking a keychain,
installing Xcode or the Android SDK. Needing one of them is a stop: say what is missing.

## One good, one bad

- **Good:** "Built `app-release.apk` from a clean checkout (2 min, through the slot), booted `emulator-5554` (80 s),
  installed and launched it, screenshot `first.png` shows the Quote shop screen, `down` removed the device."
- **Bad:** `adb install app.apk` with two emulators up: it lands on whichever answers first, or on someone else's.
