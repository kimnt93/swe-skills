# mobile-build

You get your mobile app built and running on a virtual phone or tablet that only this run uses, with a screenshot.
Android runs on this machine, iOS on a Mac that is reached over SSH.

**Use it when:** you want to build, install, start or look at an Android or iOS app. To write the app use `mobile-code`, to test what it does use `mobile-testing`. Real phones, signing and app stores are not covered.

**Ask for it like this:** "Build the app and show me its first screen on an Android tablet" or "Start our iOS app in a simulator", or run `/swe:mobile-build`.

**In this folder:**
- `scripts/android.py`: builds an Android app, starts an emulator of its own for it and deletes that at the end.
- `scripts/ios.py`: does the same for iOS, with a simulator on the Mac.
- `scripts/mobile_common.py`: code that both share, such as the record of which device belongs to which run.
- `references/android.md` and `references/ios-mac.md`: the steps for each system.
