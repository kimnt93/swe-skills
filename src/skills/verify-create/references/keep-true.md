# Keep the verify skill true

A feature map goes stale when the app changes. This pass ends in one of three outcomes: **clean** (nothing to change),
**changed** (one pull request of proven corrections) or **blocked** (say exactly why).

**Edit only** the verify skill's folder (`SKILL.md`, `features/`, its helper scripts) and `verify.mk`. Never product code: a
feature the app no longer does is either a stale map (fix the map) or a regression (report it).

1. **Find it:** `.agents/skills/verify-*/` or `.claude/skills/verify-*/`. None: build it with the
   [steps of the skill](../SKILL.md).
2. **Index:** correct missing, extra or dead entries in `features/README.md`.
3. **Against the source,** one feature file after the other: routes in the Fiber router, the OpenAPI file, Next.js `app/` or
   React Router routes, topic names, model entry points. Note each difference with `file:line` and one way to drive it. A
   bot may give a feature file to another agent.
4. **Live:** drive every feature once yourself, one at a time, on one healthy instance. Run Doctor before the first and after
   any surprise. Keep the evidence. Stop what you started.
5. **Sort each failure:**
   - the description is wrong: drift, fix it;
   - the app works and the skill cannot drive it: a gap in the skill, fix it and drive again;
   - the app is broken: a product bug, report it and keep it out of the pull request.
6. One pull request for `changed`; a report for `clean` or `blocked`.
