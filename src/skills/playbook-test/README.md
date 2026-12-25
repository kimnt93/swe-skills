# playbook-test

You get a short report on running software: pass or fail per function, with evidence and bugs ready to file.
Nothing is fixed.

**Use it when:** you ask for a test of a web app, a mobile app, an API or a command. This is the whole run; the methods are in `web-testing`, `mobile-testing` and `api-cli-testing`. To fix a bug that it finds use `playbook-build`.

**Ask for it like this:** "Test our web shop on staging like a customer and give me a report" or "Find the bugs in the sign-up of our app, but do not fix them", or run `/swe:playbook-test`.

**In this folder:**
- `references/example.md` shows a full run, and `assets/example` has its texts.
