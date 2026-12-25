# disk-cleanup

Gives a build computer its disk space back: old build output and test runs, Docker things and package caches that nobody uses any more.
Your files, databases and unpushed work stay.

**Use it when:** a disk is full or fills up every week. To clean up a code change, use `deslop`.

**Ask for it like this:** "The disk is full, what can go?" or "Clean up Docker and old builds every night, and tell me only
when something is wrong.", or run `/swe:disk-cleanup`.

**In this folder:**
- `scripts/clean.py`: reports what can go and why, and deletes it when you add the option for that
