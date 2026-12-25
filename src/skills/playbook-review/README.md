# playbook-review

You get one comment on a pull request that says PASS or FAIL, with proof for each finding and a security check.
Nothing else is touched: no fix and no merge.

**Use it when:** you want a pull request judged and left as it is. To have it fixed and merged too use `playbook-ship`; for a security audit use `playbook-security`.

**Ask for it like this:** "Review pull request 57 and only comment" or "Tell me whether pull request 57 is good, but do not change or merge it", or run `/swe:playbook-review`.
