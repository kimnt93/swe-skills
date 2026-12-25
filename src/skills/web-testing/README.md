# web-testing

You get a web app tested in a real browser as its user would, with pass or fail per function.
Every step has a screenshot and every click a video.

**Use it when:** you want to know whether a web app works, or want a bug shown. For an API or a command use `api-cli-testing`, for a phone app `mobile-testing`, for a whole test run with a report `playbook-test`.

**Ask for it like this:** "Check in the browser that a coupon works at checkout" or "Show me a video of the bug in the login form", or run `/swe:web-testing`.

**In this folder:**
- `scripts/web_test.py`: runs a test plan in a browser and records every step.
- `scripts/record_step.py`: records a step that was done by hand in the browser.
- `scripts/testkit.py`: holds the safety rules and merges several runs into one report.
- `references/`: safety, the plan, the browser by hand, and how to judge the evidence. `assets/example-plan.json`: an example plan.
