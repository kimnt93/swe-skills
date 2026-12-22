# How a step is judged, and the evidence

The verdicts and the reasons are those of [web-testing](../../web-testing/references/analysis.md#verdicts):
`PASS`, `FAIL`, `NOT RUN`. What the phone adds:

| Reason starts with | What the runner saw |
|---|---|
| `expected result not seen:` | the wait ended without the text, and the screen did change |
| `no response:` | a tap, key or scroll changed none of the app's words: a dead control |
| `app crashed:` | `FATAL EXCEPTION` or an ANR in the log, or the app's process is gone after the step |
| `console error:` | the app's JavaScript logged an error |
| `slow:` | the result came after the budget |
| `control not found:`, `ambiguous:` | check your plan first, then the app |

`NOT RUN` also covers a step whose screenshot or video could not be made or decoded: that is not a pass.

## Evidence, per function

```text
<out>/report.md, <out>/results.json         the same as web-testing; kind "mobile", target "<app> (<platform> <size>)"
<out>/<function>/03-tap.png                 the screen after the step
<out>/<function>/03-tap.mp4                 from just before the tap until the answer arrived, plus half a second
<out>/<function>/03-tap-frames/             key frames named by their time in the video, frames.json
<out>/<function>/03-tap.analysis.md         the frames in a table, how long after the action each is
<out>/<function>/03-tap.log                 the device log of the step, warnings and up
<out>/<function>/03-tap.gesture-telemetry.json   where agent-device touched, and when
```

Open the last frame of every tap, then the screenshot, then the frame before the answer. The verdict comes from the
words on the screen and the log; the pictures show what those miss: a result off screen, a keyboard covering it, a
layout that broke on the tablet. Report that as a failure you saw, with the frame.

Several runs in one report (a failure in any run stays a failure; phone and tablet stay separate rows):

```bash
python3 <web-testing skill>/scripts/testkit.py report --out <dir>/report.md <run-1>/results.json <run-2>/results.json
```
