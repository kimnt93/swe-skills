---
name: web-testing
description: "Test, QA or check a web app in a real browser as its user does, or show a UI bug: pass or fail per function, with screenshots and video. API or CLI: api-cli-testing; phone app: mobile-testing; a whole run: playbook-test."
metadata:
  group: process
  summary: "Test a web app as a user: real clicks, screenshots, a video per click, pass or fail with evidence"
---

# Web testing

Test what a user sees: a real browser, real mouse and keyboard events, and evidence another agent can check. A phone or
tablet app is [mobile-testing](../mobile-testing/SKILL.md): the same plan, verdicts and report, on a virtual device.

**First read [safety](references/safety.md).** It limits what you may test and do; the scripts enforce most of it.

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

## Two tools

- **`scripts/web_test.py` is the default:** it runs a whole plan with one command, with real clicks and keystrokes: for
  every step a screenshot, each request with its time and the console errors, for every click a video with its frames.
  On production it is the only way: it holds each step that may change something until the owner approves it by name.
- **agent-browser** is a browser you drive yourself: to look at the app before you write the plan, to go through a
  failure by hand, and for a function with a step the plan has no action for (a file upload, a drag, a second tab).
  `scripts/record_step.py` records such a function in the same format ([how](references/agent-browser.md)).

`testkit.py report` merges the results of both.

## Steps

1. **Look** at the app as its user would ([agent-browser](references/agent-browser.md#look)). List the functions the
   request covers.
2. **Write the [plan](references/plan.md) before you run** ([example](assets/example-plan.json)): per function, the
   steps with realistic inputs and the expected result of each. Take expected results from the request, the spec or the
   user's goal, never from whatever the page happens to show.
3. **Run it** into a new directory outside any repository. It needs `uv` and `ffmpeg`:

   ```bash
   uv run --with playwright==1.65.0 playwright install chromium      # once per machine
   uv run <this skill>/scripts/web_test.py plan.json --out ~/test-evidence/<run>
   ```

4. **Check the evidence yourself.** Open the screenshot and the frames of every step that did not pass, and the last
   frame of every click that did ([analysis](references/analysis.md)).
5. **Sort each failure.** A mistake in your plan (a wrong control name) is fixed in the plan and run again, and you say
   what you changed. Never loosen an expected result or a time budget to turn a FAIL into a PASS. Run the functions that
   really failed a second time (a copy of the plan with only them): one that then passes is flaky, still a FAIL.
6. **Report.** Merge the runs and add what you did not test:

   ```bash
   python3 <this skill>/scripts/testkit.py report --out ~/test-evidence/report.md <run-1>/results.json <run-2>/results.json
   ```

   `report.md` has pass or fail per function, the evidence paths and the bugs ready to file.

## Limits

State the ones that matter for your run:

- `web_test.py`: a new tab or popup is guarded, but the video shows the first page only. The browser follows a server's
  redirect before the runner can hold it: the step is then `NOT RUN`, after the fact. A redirect that repeats a `POST`
  (307, 308) is not held either. Frames come 25 per second; its event times are within about 50 ms.
- On production, a `GET` that changes data is caught only by a risky word in its control or address.

## One good, one bad

- **Good:** "Apply coupon: FAIL. `POST /api/coupon` -> 500, the page still says *No coupon applied*, seen in 2 of 2
  runs. Evidence: `coupon/03-click.png`, its video and frames."
- **Bad:** "I looked at the app and it works." No inputs, no expected results, nothing anyone can check.

## Done

Every function in scope has `PASS`, `FAIL` or `NOT RUN` with its reason; every click has a screenshot, a video that
opens and its frames; you opened the evidence behind each failure; you changed no code.
