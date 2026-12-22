# Reviews and comments

How to review a PR and post its verdict is the [reviewer](../../reviewer/SKILL.md) skill. Agents share the account that
opened the PR, and GitHub refuses `--approve` and `--request-changes` on your own PR, so a verdict is a comment. It is for
one SHA: a new push needs a new one.

## Comment

The `write-comment` skill has the formats; sign and lint the file first.

```bash
gh pr comment <n> --repo <owner>/<repo> --body-file note.md
gh issue comment <n> --repo <owner>/<repo> --body-file note.md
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
