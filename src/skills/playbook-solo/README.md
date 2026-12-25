# playbook-solo

You get your problems solved by one agent, which writes the issues, builds them, and checks and merges its own pull requests.
No one else reviews the code, and its report says so.

**Use it when:** you name it and ask one agent directly, and only then. Otherwise `playbook-build` does the work, with a review. A change to code that moves money is left open for a person to merge.

**Ask for it like this:** "Use playbook-solo for these four bugs" or "Do this solo: the export misses the last row and shows the wrong date", or run `/swe:playbook-solo`.

**In this folder:**
- `assets/example`: a pull request text, a merge comment and a final report.
