Job: ORD-10: design the order list and the order page
Issue: https://github.com/<owner>/design/issues/12
Difficulty: medium
Playbook: playbook-design, step 2 (design in your own worktree of the design repository, open the design PR, report each version)
Done when: the design PR is open with every state of design.json screenshotted at every width in CI, and `make verify` passes on its head
Limits: only the card's owned files; mock data only, no real API or data; one design, no variants; never merge; keep the worktree until the design is merged
Use only your own agents, if you need any; report only what you verified
Delegating further: one child chat per receiving bot from this chat, opened with --chat new and the job as its subject, then renamed to the job and your short name, at most 25 letters; every later message to that bot uses --chat with the recorded id
Agents: start each one on a row of the team's agent table, with its harness, model and reasoning effort; a missing row means stop and ask
When done or blocked, send an orchestration status to the return address: a first line such as DONE, BLOCKED, PR READY or REVIEW PASSED with the job ID, then the lines Ask, Did, Result, Caveats, Needs and From (your bot name and chat id)
Return to: bot:CEO (example), chat 5d4c3b2a-1111-2222-3333-444455556666
