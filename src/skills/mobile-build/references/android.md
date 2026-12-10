# Android on this machine

Scripts: `<this skill>/scripts/android.py` (Python 3, standard library). Every command prints JSON or one line and
exits 0; `2` refused or failed, `3` no SDK or no KVM (stop, say so), `4` no claim for the device.

```bash
a="python3 <this skill>/scripts/android.py"
$a sdk                                   # where the SDK is, its tools, the system images, whether KVM works
```

`sdk` looks at `ANDROID_HOME`, `ANDROID_SDK_ROOT`, an `adb` on PATH, then `~/Android/Sdk`, `~/Library/Android/sdk`,
`/usr/lib/android-sdk`, `/opt/android-sdk` and a few more. Not found: stop; this skill installs no SDK. No `/dev/kvm`
for you: stop too, an x86_64 emulator without it is too slow to test with.

## Your own device

```bash
$a boot --kind phone                     # or --kind tablet; prints "serial": "emulator-5554" and the avd name
```

It makes a virtual device named `mobrun-<id>-<kind>` (a Pixel phone or tablet, `google_apis` image, 2 or 3 GB RAM), claims it,
starts it headless on a free console port (no window, no audio, no metrics), and returns when the system says boot is
complete, the boot animation stopped and the package manager answers (about 30 to 90 s with KVM). Two runs get two
devices; another agent's emulator on 5554 only moves yours to the next port. Keep the `serial`.

## Build

```bash
$a build <project dir>                   # prints {"apk": ..., "package": ...}
```

- Expo (no `android/` folder): installs dependencies if `node_modules` is missing (the lockfile decides npm, yarn or
  pnpm), runs `expo prebuild --platform android --no-install`, then Gradle. React Native with `android/`, and plain
  Gradle projects (`gradlew` and `app/`), go straight to Gradle.
- Expo and React Native build **`assembleRelease`** by default: a debug app loads its JavaScript from Metro and shows a
  blank screen without it. The release variant carries it and is signed with the debug key by the template. Plain Gradle
  projects build `assembleDebug`. `--task` overrides; `--abi x86_64` is the emulator's.
- Every heavy step runs through the build slot when `@PLUGIN@-build-slot` is installed; without it you get a note.
- A Gradle build of a React Native app takes 2 to 10 minutes and a lot of memory: run it in the background and read its
  log; the first build downloads Gradle and the dependencies.

## Run it and look

```bash
$a install --serial emulator-5554 <apk>
$a launch  --serial emulator-5554 <package>
$a shot    --serial emulator-5554 ~/evidence/first.png      # open the picture: is it the app, not a blank screen?
$a logs    --serial emulator-5554 --package <package> --lines 200   # the app's own errors; without --package every process
```

The `ReactHost` soft exceptions at start are noise of a debug build; a `FATAL EXCEPTION` or `ReactNativeJS` error is
not.

## Shut down

```bash
$a down --serial emulator-5554           # stops the emulator, deletes the virtual device and its claim
$a list                                   # what this skill made and whether it still runs
```

`down` refuses a serial without your claim and never deletes a device whose name is not `mobrun-<id>-<kind>`. A run
that died leaves a claim: `down` it too.
