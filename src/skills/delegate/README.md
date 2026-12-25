# delegate

You get one coding task done by another agent in Orca.
The one who hands it over reads the diff and runs the check before anything lands.

**Use it when:** one task is clear enough to give to one agent. How a team of bots shares work is in `bot-orchestration`; for the whole way from an issue to the merge use `playbook-build`.

**Ask for it like this:** "Give this one task to another agent and check its result" or "Start a worker for this task on the row medium", or run `/swe:delegate`.

**In this folder:**
- `scripts/delegate.py`: starts the worker on a row of the team's agent table.
- `scripts/discover_agents.py`: lists the coding tools installed on this machine.
- `references/orca-session.md`: the commands by hand, steering and cleaning up. `examples/brief-templates.md`: briefs to copy.
