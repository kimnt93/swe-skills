<!-- applies: Apply when sequencing a feature, a refactor or a rewrite. -->
# Subtract Before You Add

First remove what the change makes dead, then build on the smaller base.

- Delete what this change makes unused, and nothing else: functions, feature flags, env variables (and their `.env.example` lines), readers of a dropped column, Kafka consumers. What was dead before the change is a request of its own.
- Remove guards and validators that duplicate one at the boundary.
- Land the deletion as its own commit, green, before the addition. A reviewer then sees two simple diffs instead of one tangled one.
