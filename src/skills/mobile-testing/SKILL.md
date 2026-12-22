---
name: mobile-testing
description: "Test a phone or tablet app as a user does, on Android and iOS: drive a virtual device with agent-device (snapshot, act on a control, snapshot again), tap and type realistic inputs on phone and tablet sizes, and record for every step the input, the expected result and the observed result, with a screenshot, a video of each tap until the answer arrived with its key frames, the time, app crashes and error logs. Fails broken, slow, dead and crashing functions. Same plan, verdicts, results.json and report.md as web-testing, so one report merges web and mobile runs. Local and staging builds on a virtual device only. Use when asked to test, QA or check a mobile app, or to prove a change in one. To build and boot the device use mobile-build; for a web app use web-testing; for a whole test run use playbook-test."
metadata:
  group: process
  summary: "Test a phone or tablet app as a user: real taps, a video per tap, pass or fail with evidence"
---

# Mobile testing

The sibling of [web-testing](../web-testing/SKILL.md) for an app on a phone or a tablet: real touches on a real
(virtual) device, evidence another agent can check. It uses web-testing's plan, verdict words, `results.json` and
`report.md`, so `testkit.py report` merges web and mobile runs into one report.

**First read [safety](../web-testing/references/safety.md).** It binds every step. In addition for a phone: a run is
for **local and staging builds on a virtual device you made**; a mobile plan with `production` is refused, because
nothing can hold back a tap until the owner approves it.

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

| Need | Read |
|---|---|
| write the plan: controls, expected results, sizes | [plan](references/plan.md), [example plan](assets/example-plan.json) |
| the tool, its pin, how to drive it by hand, why it was chosen | [agent-device](references/agent-device.md) |
| how a step is judged and what the evidence is | [analysis](references/analysis.md) |

## Steps

1. **Get a device of your own** with [mobile-build](../mobile-build/SKILL.md): build the app, `boot --kind phone` and
   `--kind tablet` (Android) or `device --kind ...` (iOS). The runner refuses a device without your claim.
2. **Look** at the app first (`agent-device open <app>`, `snapshot`) to learn the control names and ids. List the
   functions the request covers.
3. **Write the plan before you run:** per function, the steps with realistic inputs and the expected result of each,
   from the request, never from what the app shows ([plan](references/plan.md)).
4. **Run it once per device size**, into a new directory outside any repository. The runs may go at the same time, on
   different devices:

   ```bash
   t="python3 <this skill>/scripts/mobile_test.py"
   $t plan.json --platform android --device emulator-5554 --kind phone  --out ~/test-evidence/shop/android-phone
   $t plan.json --platform android --device emulator-5556 --kind tablet --out ~/test-evidence/shop/android-tablet
   $t plan.json --platform ios --device <UDID> --kind phone --out ~/test-evidence/shop/ios-phone
   ```

   Needs `agent-device` at its pinned version, `ffmpeg`, and for iOS the Mac of mobile-build.
5. **Check the evidence yourself:** open the screenshot of every step that did not pass, its key frames, and the last
   frame of every tap that did ([analysis](references/analysis.md)).
6. **Sort each failure.** A mistake in your plan (a wrong control name) is fixed and run again, and you say what you
   changed. Never loosen an expected result or a time budget to turn a FAIL into a PASS. Run a real failure a second
   time; one that happens once is flaky, still a FAIL.
7. **Report:** `python3 <web-testing skill>/scripts/testkit.py report --out report.md <run>/results.json ...`: pass or fail per
   function and size, evidence paths, bugs ready to file; what you did not test. Then `down` your devices.

## Limits

State the ones that matter for your run:

- A cold start of a React Native app on an emulator without a GPU takes several seconds: the plan's `launch` budget
  says so (`max_ms`), as a requirement you chose, not a loosened one.
- Video: Android's recorder writes a frame only when the screen changes, so a tap's video can be short; the last frame
  and the screenshot show the answer. The times include agent-device's own overhead: they err slow, never fast.
- Each function starts with `pm clear` on Android. iOS has no clear: the app is relaunched and keeps its stored data.
- No network timing, no biometrics, no push, no camera. Only the app's own crashes and JavaScript errors are judged
  from the device log; other error lines are kept in `NN-<action>.log` and are not a verdict.
- iOS runs on the Mac: agent-device runs there (a pinned copy in the build folder, `mobile_test.py tool-install`) and each
  screenshot and video is copied back. Every call crosses the link, so an iOS answer time includes it: set `max_ms` from
  the requirement and say so.
- On iOS the keyboard can cover a control, and the Apple runner cannot dismiss it: a tap that finds its control covered
  presses the return key once (as a person does), then taps; the time counts from that tap.
- A run closes its agent-device session even when it breaks; a session left open would hold the device.

## One good, one bad

- **Good:** "Apply coupon: FAIL on phone and tablet. Tapping it shows *No coupon applied*; expected *Discounted: 8.99*,
  seen in 2 of 2 devices. Evidence: `coupon/03-tap.png`, its video and frames."
- **Bad:** "I tapped around on the emulator and it works." No inputs, no expected results, nothing to check.

## Done

Every function in scope has `PASS`, `FAIL` or `NOT RUN` with its reason, per device size; every tap has a screenshot, a
video that opens and its frames; you opened the evidence behind each failure; you changed no code; your devices are
deleted.
