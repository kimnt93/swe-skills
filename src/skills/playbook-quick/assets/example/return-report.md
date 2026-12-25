PR READY: ORD-02, https://github.com/<owner>/<repo>/pull/54
Ask: build issue 52 and open its PR
Did: one agent on the simple row built it; I saw the checks green on its head, ran the end-to-end test again and read the diff against the owned files
Result: PR 54 at 4f2c9a1d8b7e6c5a4f3e2d1c0b9a8f7e6d5c4b3a; on it `cd web && npm run check` passed in CI and `cd web && npm run test:e2e -- orders` here
Caveats: none
Needs: check the merge conditions and merge that head; I have not merged it
From: bot:Developer (example), chat 8c1d0e22-aaaa-bbbb-cccc-ddddeeeeffff
