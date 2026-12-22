---
name: how
description: "Answer a question about existing code: how does it work, why is it like this, who added this and what for, where does a value come from. Also before you change an unfamiliar part or remove a guard, retry or flag. Read-only."
metadata:
  group: process
  summary: "Explain how code works and why it is like this, with file:line and the history behind it"
---

# How and why

Read-only: change nothing. The reader wants to understand the part well enough to change it safely, so give a working
model with evidence, not a tour of every line.

## How it works

1. **Size it.** One module or function: one pass. A subsystem across files or services: take 2 to 4 angles, one after the
   other, then merge. A bot may give an angle to another agent.
2. **Follow the flow of this stack:**
   - Go/Fiber API: router file → handler → use case → port → adapter → SQL / Redis / Kafka.
   - Kafka consumer: topic → decode → handler → transaction → offset commit.
   - Python ML: data source → loading (polars) → features → model → evaluation → artefact → serving.
   - Rust: public API → core types → hot loop → I/O edge; the PyO3 boundary if there is one.
   - Next.js: route segment (`app/.../page.tsx`, `layout.tsx`) → server or client component → data fetching → API client.
     Vite + React: router → page → hooks → components → API client.
3. **Answer** the question first, in 3 to 5 sentences: what it does and for whom. Then what applies of: the types and terms
   a reader must know, the flow step by step, a short map of the files, and the surprises (hidden coupling, ordering rules,
   config that changes behaviour). Every step has its `file:line`.

## Why it is like this

1. **History of the lines:** `git blame -L <start>,<end> <file>`, `git log --follow -p -- <file>`,
   `git log -S '<symbol>'` for when it appeared, then the pull request and issue behind the commit:
   `gh pr view <n> --comments`, `gh issue view <n>`.
2. **Evidence outside Git.** A NULL check, a retry, a timeout or a flag usually has an incident behind it. Look for it:
   Sentry/GlitchTip for the exception it was added for, Grafana and Loki around the commit date for timeouts, limits and
   retries, the repository's `docs/` and ADRs.
3. **Answer** with what you found, each point with its source; what you infer from it, marked as inferred; other
   explanations that fit; what you do not know. Name every source you searched, the ones that returned nothing too.
4. When a change follows, end with four lines: **Preserve**, **Change**, **Avoid**, **Risk**.

Always say what you did not trace.
