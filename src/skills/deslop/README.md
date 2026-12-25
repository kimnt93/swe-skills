# deslop

You get a diff without leftovers: debug output, dead code, comments that repeat the code, checks for cases that cannot happen.
Only what the diff touched is cleaned, and it behaves as before.

**Use it when:** the work is done and should be clean before a commit or a review. To look for faults in it use `interrogate`.

**Ask for it like this:** "Clean up this diff before I commit it" or "Tighten the text of this pull request", or run `/swe:deslop`.
