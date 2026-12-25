# interrogate

You get a serious try to break a change or a design before it ships.
Only findings that a command has proved are reported, and nothing is fixed.

**Use it when:** a change is risky or disputed and you want a second look. For a PASS or FAIL on a pull request use `reviewer`; for the effect on other services use `blast-radius`.

**Ask for it like this:** "Try to break this diff before I ship it" or "Challenge this design, what are our blind spots?", or run `/swe:interrogate`.
