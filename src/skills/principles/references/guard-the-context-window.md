<!-- applies: Apply when output is large: long logs, big files, many search results, profiles, fan-out planning. -->
# Guard the Context Window

Keep summaries in the conversation and bulk in files.

- Read logs and profiles and search widely through a filter (`grep`, `head`, a small script); keep the finding, the file:line and the command.
- A bot may give such reading to another agent: brief it with paths, not pasted content.
- Save large outputs to a file and quote only the lines that matter.
