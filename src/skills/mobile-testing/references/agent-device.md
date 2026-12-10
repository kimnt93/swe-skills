# Driving a phone with agent-device

The tool is **agent-device**: a command-line tool that taps, types and reads the screen of an Android emulator or an
iOS simulator, in the same loop as agent-browser: snapshot, act on a control, snapshot again. `mobile_test.py` drives
it for you through a plan; this page is for looking at an app first and for a failure you want to look at by hand.

| | |
|---|---|
| Version | **0.21.48**, exactly: the runner refuses any other (`agent-device --version`) |
| Licence | MIT, no dependencies |
| Install | `npm install -g agent-device@0.21.48` on the machine with the Android device. For iOS, `mobile_test.py tool-install` puts the pinned copy **inside the Mac's build folder** (`~/mobile-builds/.tools/`): no global install, no sudo |
| Update check | the only thing it fetches by itself. The runner turns it off with `AGENT_DEVICE_NO_UPDATE_NOTIFIER=1`; do the same by hand |
| What it sends out | nothing found in its code beyond that: its cloud providers (Limrun, BrowserStack, AWS) are contacted only when you select one, and its "telemetry" file is a local log of your own touches |
| Headless | yes: Android through adb on a no-window emulator, iOS through the simulator and an XCTest runner on the Mac |

Its own guide beats any copy of this page: `agent-device help workflow`, `help selectors`, `help debugging`.

## By hand, on a device you own

```bash
export AGENT_DEVICE_NO_UPDATE_NOTIFIER=1
ad() { agent-device --session mine --platform android --serial emulator-5554 "$@"; }   # iOS: --platform ios --udid <UDID>
ad open dev.example.quoteshop --foreground      # starts the app, prints the controls with refs
ad fill 'id="quantity"' "3"
ad press 'role=button label="Get quote"'
ad wait text "Total: 29.97" 5000                # waits for the answer instead of polling
ad snapshot                                     # every node; add --json for the machine's view
ad screenshot ./after.png ; ad close
```

Always pass `--serial` or `--udid` and your own `--session`: without them it picks "a booted device", which may be
somebody else's. Selectors: `id="..."`, `label="..."`, `text="..."`, `role=button`; a button and its inner text both match
a label, so add the role. A text field's name is its content. Secrets: `fill ... --text-stdin` reads the value from stdin so it
never shows in the process list.

## Why agent-device, and why not Maestro

Both were run on an Android emulator here. `simctl` alone cannot tap, and `adb input` has no controls to find.

| | agent-device | Maestro 2.13 |
|---|---|---|
| Android and iOS, headless | yes, one tool | yes; iOS needs the Mac as well |
| Loop | snapshot, act on a control, snapshot again; every command answers in JSON | a static YAML flow, run as a whole by a JVM |
| Size and start | 1 small npm package, a step in 0.1 to 0.5 s | 350 MB archive plus a JVM; the one flow I ran took 46 s (68 s with start) |
| Licence | MIT | Apache-2.0 |
| What it sends out | an update check, off with one variable | PostHog analytics libraries are bundled, switched off by `MAESTRO_CLI_NO_ANALYTICS=1`; it prints advertising for its cloud on every run |
| Fit for our plan | each plan step is one command, each failure has a code (`AMBIGUOUS_MATCH`, wait timeout) | the flow format would be a second plan language, and a flow gives pass or fail per flow, not per step with time |

The Maestro flow I wrote failed its assertion; I did not chase it (the typed text was appended to the field's `1`), so
this table makes no claim about its correctness. It lost on weight, on bundled analytics, and on fit.
The video: Android records with `screenrecord` through agent-device; its contact-sheet command is macOS-only, so
`mobile_test.py` cuts the key frames with ffmpeg.
