# Reviews and comments

## Review a PR

1. Follow the [reviewer](../../reviewer/SKILL.md) skill: first check that the PR's code
   [is safe to run](../../reviewer/SKILL.md#before-you-run-anything-from-it), then work in a clean checkout of the head
   SHA. The depth follows the work; the
   [security and outbound-data check](../../reviewer/SKILL.md#security-and-outbound-data) is part of every review.
2. Check the submit rules (`pr_lint.py pr <n>`) and the architecture (`make verify` runs `archcheck` /
   `lint-imports`).
3. Verdict, in a body file in the format of the `write-comment` skill: the first line `Verdict: PASS at <sha>` or
   `Verdict: FAIL at <sha>`, the findings (command, output, expected) or what was verified, and the `## Security`
   section, without which no verdict passes the linter. The body ends with `Created: <agent name>`.

```bash
gh pr review <n> --comment --body-file review.md
```

Agents run as the same GitHub account that opened the PR, and GitHub refuses `--approve` and
`--request-changes` on your own PR, so the verdict is a comment review; the merger checks it
against the verified SHA. With a separate bot account, use `--approve` / `--request-changes` instead.
A verdict is for one SHA; a new push needs a new verdict.

## Comment

The `write-comment` skill has the formats; sign and lint the file first.

```bash
gh pr comment <n> --body-file note.md
gh issue comment <n> --body-file note.md
```

Inline comment on a line (from a JSON payload file, never interpolated text):

```bash
gh api repos/<owner>/<repo>/pulls/<n>/comments --method POST --input comment.json
# comment.json: {"body": "...", "commit_id": "<sha>", "path": "internal/orders/cancel.go", "line": 42, "side": "RIGHT"}
```

## Answer review threads

Verify each claim against the code. A real finding: fix it with a failing test first, push, then
reply with the commit. Noise: reply with the concrete reason it does not apply. Never change code
just to quiet a comment.

**Check after:** `gh pr view <n> --json reviewDecision,latestReviews` and `gh pr checks <n>`.
