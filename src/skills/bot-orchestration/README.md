# bot-orchestration

You get the rules by which a team of bots shares work: who holds which role, who may write to whom, and how a result is reported.
It also says how to use the agent table, the only place that sets which coding tool and model an agent runs on.

**Use it when:** a bot hands a job to another bot, starts an agent or reports back. To give one coding task to one agent use `delegate`.

**Ask for it like this:** "Hand this issue over to the developer bot" or "Which row of the agent table should this job run on?", or run `/swe:bot-orchestration`.

**In this folder:**
- `scripts/agent_table.py`: reads and checks the team's agent table, and makes an empty one to fill in.
- `scripts/message_lint.py`: checks a message between bots and agents against its template.
- `references/`: the commands, the choice of a row, and a full run. `assets/`: the templates for the table and each message, with filled examples.
