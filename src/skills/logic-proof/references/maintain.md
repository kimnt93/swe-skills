# Keep the checks true

The dangerous check is the one that still passes while it describes code that no longer exists. Do this when covered code changed
(`python3 $G changed`), and once in a while for the whole project.

Outcome per rule: **in sync**, **updated** (it describes the code again, and holds), **bug** (it describes the code, and the code breaks
the rule), or **blocked** (say why).

1. **Find the checks:** every `logic.json` in the repository. It names the rules, the covered files and the commands.
2. **Run them as they are:** `python3 $G run --full --there` (on another computer of the team, else here). Record the result. A pass here only says that the old description still holds.
3. **Read every change to covered code** since the checks were last touched: `git log -p <last commit of logic.json>..HEAD -- <files>`.
   Follow renames, and look for new code that does the same work outside `covered`. Put each change in one class: no effect; the
   model no longer describes the code; the promise changed on purpose (name the plan or issue); the promise may be broken.
4. **Update from the code, not from the result.** The model follows the code again, line by line; the recorder writes the new events; the
   generator reaches the new limits. Change a rule only for a promise that changed on purpose. Keep the size of the model's world
   unless the change makes it wrong. Then `python3 $G save`: the saved answers and runs follow the model, and the diff shows a reviewer
   which answers changed. A saved test that fails after a refactoring is a bug in the code, not a reason to save again.
5. **Rerun, and break it.** Holds: plant a fault in the **new** code that breaks the rule and see it noticed; keep it in `faults`.
   Fails: run the counterexample on the real code. A step that cannot happen there: fix the model. Every step can: it is a bug;
   name the commit that brought it in.
6. **Update the manifest:** `covered`, planted faults whose text moved (`check` finds them), assumptions whose guard is gone.

Report per rule: the outcome, the commits you read, what you changed and why, the result of the rerun, and each bug in plain words.

- **Good:** "`OUT-R4`: updated. Commit `1a2b3c4` moved the token check into the SQL. Model action `Finish` points there now; a fault that drops
  `AND token = ?` is noticed."
- **Bad:** "Gate failed after the refactoring, so I changed `OUT_R4` to match."
