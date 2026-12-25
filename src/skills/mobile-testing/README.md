# mobile-testing

You get a mobile app tested as its user would, on a virtual phone or tablet, with pass or fail per function.
Every step has a screenshot and every tap a video.

**Use it when:** you want to know whether an Android or iOS app works. To get it running use `mobile-build`; for a web app use `web-testing`; for a whole test run with a report use `playbook-test`.

**Ask for it like this:** "Check the checkout of our app on an Android phone and a tablet" or "Show with a video that the coupon button works in the iOS app", or run `/swe:mobile-testing`.

**In this folder:**
- `scripts/mobile_test.py`: runs a test plan on one device and records every step.
- `references/`: the plan, the tool that drives the device, and how to judge the evidence. `assets/example-plan.json`: an example plan.
