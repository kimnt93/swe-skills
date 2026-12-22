# Sweep: the scheduled check of `main`

You find problems and file them. You fix nothing: work in a throwaway worktree of `origin/main` and change no tracked file
in it.

1. **Baseline:** `make verify` on the head of `main`. Red: file one issue (`bug`, `risk:standard`) with the failing output
   and stop. There is nothing to sweep on a broken base.
2. **Drive the app like a user,** by the project's verify skill and its feature map: every feature once, live. Record for each
   the command, its output, pass or fail.
3. **Regressions:** one issue per distinct failure (the **write-issue** skill), with the exact command, the output and, when
   you can find it, the first bad commit (`git bisect run <the failing command>`). Search the open issues first and add to an
   existing one instead of filing it twice.
4. **Read the code** for repeated mistakes that the **correct** skill would turn into a check, a feature map that no longer
   matches the source, dead code, and docs that contradict the code. List each in your report as
   `<path>:<line> <one-sentence finding> <evidence command>`.
5. **Report** (the path is in your brief): the regressions you filed with links, the findings worth an issue, and what you
   could not check and why. Then tell whoever started you, once, in the
   [agent report](../../bot-orchestration/assets/agent-report.template.md) format: how many regressions you filed, how many
   findings you listed, where the report is, or the one reason you are blocked.

Never edit a tracked file, open a pull request, merge, or change the feature map: that is a job of its own
([keep it true](keep-true.md)). Never report a number or a pass without the command that produced it. Never fix a regression
you found: file it, so that the CTO/CEO makes it a card.
