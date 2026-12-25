# design-handoff

You get a finished design handed over so that developers can build it without asking the designer.
The pull request has a screenshot of every state at three widths, and a check fails when one is missing.

**Use it when:** a design is finished and has to be shown, checked or built as the real app. To make or change a design use `ui-design`; for the whole way to an accepted design use `playbook-design`.

**Ask for it like this:** "Open the design pull request for these screens, with all screenshots" or "How do we port the accepted orders design to React Native?", or run `/swe:design-handoff`.

**In this folder:**
- `scripts/design_check.py`: fails a design with a missing state, an old screenshot, a colour outside the tokens or a network call.
- `scripts/browse_states.py`: opens every state in a browser, takes screenshots and reports accessibility and page errors.
- `references/`: each check and its fix, what the pull request holds, and notes for each platform.
