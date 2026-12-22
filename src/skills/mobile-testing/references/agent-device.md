# Driving a phone with agent-device

**agent-device** taps, types and reads the screen of an Android emulator or an iOS simulator from the command line:
snapshot, act on a control, snapshot again. `mobile_test.py` drives it through a plan; this page is for looking at an
app first and for going through a failure by hand.

```bash
npm install -g agent-device@0.21.48                # where the Android device is; the runner refuses another version
python3 <this skill>/scripts/mobile_test.py tool-install    # for iOS: the same version in the Mac's build folder, no sudo
agent-device help workflow                         # its own guide; also: help selectors, help debugging
```

## By hand, on a device you own

```bash
export AGENT_DEVICE_NO_UPDATE_NOTIFIER=1           # its update check is the only thing it fetches by itself
ad() { agent-device --session mine --platform android --serial emulator-5554 "$@"; }   # iOS, on the Mac: --platform ios --udid <UDID>
ad open dev.example.quoteshop --foreground         # starts the app, prints the controls with refs
ad fill 'id="quantity"' "3"
ad press 'role=button label="Get quote"'
ad wait text "Total: 29.97" 5000                   # waits for the answer instead of polling
ad snapshot                                        # every node; add --json for the machine's view
ad screenshot ./after.png ; ad close
```

- **Always pass `--serial` or `--udid` and your own `--session`:** without them it picks "a booted device", which may be
  somebody else's. A session left open holds the device: `ad close` at the end.
- **Selectors:** `id="..."`, `label="..."`, `text="..."`, `role=button`. A button and its inner text both match a label, so
  add the role. A text field's name is its content.
- **Secrets:** `fill ... --text-stdin` reads the value from stdin, so it never shows in the process list.
- **Nothing leaves the machine:** never select one of its cloud providers; without one it contacts none.
- Its contact-sheet command is macOS-only; `mobile_test.py` cuts the key frames of a video with ffmpeg.

Do not switch to another tool for a run: the plan, the step times and the failure codes are built on this one.
