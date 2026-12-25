PR READY: RATE-00a, https://github.com/<owner>/<repo>/pull/64, handed over
Ask: build issue 61 and open its PR
Did: one agent on the medium row built it; I saw the checks green on its head, ran `make load-test` again, read the diff against the owned files, ran the handover check and removed the worktree
Result: branch rate-00a/limit-per-key at 3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f; on it `make verify` passed in CI and `make load-test` here
Caveats: none
Needs: send it to the reviewer; I have not merged it
From: bot:Developer (example), chat 8c1d0e22-aaaa-bbbb-cccc-ddddeeeeffff
