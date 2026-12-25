# Submit rules

1. **One behaviour per PR** that a caller can observe ("cancel an open order"), not a theme ("orders improvements").
2. **At most about 400 changed lines** (the lint in `submit` enforces it; the `size:large` label needs a reason in the PR).
   Generated code (OpenAPI types, mocks) goes in its own commit.
3. **Nothing the change does not need now:** no abstraction, option or layer for later.
4. **Follow the project's `ARCHITECTURE.md`.** Read it before you change structure. `make verify` runs its enforcers (Go
   `archcheck`, Python `lint-imports`, the TypeScript lint). A change that needs a new boundary is a design change: the
   `architect` skill, and `ARCHITECTURE.md` or an ADR in the same PR.
5. **Only the files the issue owns** (`submit` reads them from the issue). A bug found on the way gets its own issue.
6. **Its tests come with it, and it is proven** on the committed head: the tests of what you changed pass before the push,
   with the result under `## Verification`, and `make verify` runs [once, in CI](../../build-slot/SKILL.md#steps). Run `deslop`
   over the diff first.
