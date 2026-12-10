---
name: web-testing
description: "Test a web app as a real user does: drive a real browser with agent-browser (snapshot, act on a ref, snapshot again), click and type with realistic inputs, and record for every step the input, the expected result and the observed output, with screenshots, a video of each click until the answer arrived with its frames, and the time, console errors and failed requests. Fails broken, slow and dead functions. Production and runs to repeat unchanged go through the scripted Playwright runner, which holds every risky step until the owner approves it. Use when asked to test, QA or check a web app or UI in a browser, or to get evidence of a UI bug. For an API or a command-line tool use api-cli-testing; for a phone or tablet app use mobile-testing; for a whole test run with a report use playbook-test."
metadata:
  group: process
  summary: "Test a web app as a user: real clicks, screenshots, a video per click, pass or fail with evidence"
---

# Web testing

Test what a user sees: a real browser, real mouse and keyboard events, and evidence another agent can check. A phone or
tablet app is [mobile-testing](../mobile-testing/SKILL.md): the same plan, verdicts and report, on a virtual device.

**First read [safety](references/safety.md).** It limits what you may test and do; the scripts enforce most of it.

| Need | Read |
|---|---|
| what you may touch, production, credentials, evidence | [safety](references/safety.md) |
| write the plan: actions, controls, expected results, budgets | [plan](references/plan.md), [example plan](assets/example-plan.json) |
| drive the browser yourself and record each step | [agent-browser](references/agent-browser.md) |
| how a step is judged, and how to read the videos without playing them | [analysis](references/analysis.md) |

## The browser

**agent-browser is the default:** you drive the browser yourself, step by step from the plan (snapshot, act on a
ref, snapshot again), with a video of each click and a screenshot of each step, and record each verdict with
`scripts/record_step.py`. Install it once with `npm install -g agent-browser && agent-browser install --with-deps`,
and read its own guide with `agent-browser skills get core`.

**`scripts/web_test.py`** drives Playwright (pinned in the script) through the same plan with no one at the keys. Use
it for:

- **production:** it checks every request and holds each step that may change something until the owner approves it
  by name; agent-browser cannot hold a step;
- **a run to repeat unchanged:** the second run of a failure, or a plan run in CI;
- **request timing:** each request's duration and the ones still unanswered.

Both read the same [plan](references/plan.md) and write the same `results.json` and `report.md`, so `testkit.py
report` merges any runs into one report.

## Steps

1. **Look** at the app as its user would (agent-browser's `open`, then `snapshot -i`). List the functions the request
   covers.
2. **Write the plan before you run**: per function, the steps with realistic inputs and the expected result of each.
   Take expected results from the request, the spec or the user's goal, never from whatever the page happens to show.
3. **Run it** into a new directory outside any repository.
   - With agent-browser, as [agent-browser](references/agent-browser.md) says: per step, act on the control's ref, wait
     for the expected result, keep the evidence and record the verdict.
   - With the script, on production or to repeat a run. Needs `uv` and `ffmpeg`; the browser installs once:

     ```bash
     uv run --with playwright==1.65.0 playwright install chromium
     uv run <this skill>/scripts/web_test.py plan.json --out ~/test-evidence/<run>
     ```

4. **Check the evidence yourself.** Open the screenshot and the frames of every step that did not pass, and the last
   frame of every click that did ([analysis](references/analysis.md)).
5. **Sort each failure.** A mistake in your plan (a wrong control name) is fixed in the plan and run again, and you say
   what you changed. Never loosen an expected result or a time budget to turn a FAIL into a PASS. Run a real failure a
   second time: report one that happens once as flaky, still a FAIL.
6. **Report** `report.md`: pass or fail per function, evidence paths, bugs ready to file. Add what you did not test.

## Limits

State the ones that matter for your run:

- agent-browser gives each request's status, not its duration or whether it is still open; its contact sheet can
  miss a small change, such as one new line of text; your answer times include its own overhead.
- `web_test.py`: a new tab or popup is guarded, but the video shows the first page only. There is no file upload or
  drag action. The browser follows a server's redirect before the runner can hold it: the step is then `NOT RUN`,
  after the fact. A redirect that repeats a `POST` (307, 308) is not held either. Frames come 25 per second; its
  event times are within about 50 ms.
- On production, a `GET` that changes data is caught only by a risky word in its control or address.

## One good, one bad

- **Good:** "Apply coupon: FAIL. `POST /api/coupon` -> 500, the page still says *No coupon applied*, seen in 2 of 2
  runs. Evidence: `coupon/03-click.png`, its video and contact sheet."
- **Bad:** "I looked at the app and it works." No inputs, no expected results, nothing anyone can check.

## Done

Every function in scope has `PASS`, `FAIL` or `NOT RUN` with its reason; every click has a screenshot, a video that
opens and its frames; you opened the evidence behind each failure; you changed no code.
