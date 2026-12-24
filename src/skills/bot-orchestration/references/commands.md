# Commands

`ORCA` is the executable: `$ORCA_CLI_COMMAND` when set, else `orca-ide` (`orca-dev` in an Orca development checkout), and
a bare `orca` **only inside an Orca terminal**: elsewhere on Linux that is the screen reader. Read Orca's own guide first:
`ORCA skills get orchestration`, and `ORCA skills get orca-cli` for worktrees, terminals and the browser. It matches the
installed version on every computer. That guide and `ORCA <command> --help` win over this page. Write each body to a file
outside the worktree: an untracked file blocks its removal.

## Your return address

```bash
ORCA bot chats                      # the '(this chat)' line: your chat's id
ORCA bot list                       # the bots you can reach, here and on paired computers
```

## bot → bot: delegate

```bash
# the first message from this chat to this bot, also a question: it opens the child chat
ORCA orchestration send --to "bot:<name>" --chat new --type handoff --subject "<job>" --body-file delegate.md
ORCA bot chats --bot "<name>"       # the new chat, '<your bot name>: <job>': record its id
ORCA chat rename --session <child chat id> --name "<job> · <your short name>"    # here the id goes in without 'chat:'

# every later message from this chat to this bot: the next job, then a follow-up
ORCA orchestration send --to "bot:<name>" --chat <child chat id> --type handoff --subject "<ID>: <outcome>" --body-file delegate.md
ORCA orchestration send --to "bot:<name>" --chat <child chat id> --type handoff --subject "<ID>: changes required" --body-file follow-up.md
```

A handoff returns nothing by itself: the receiving bot **must** send a status to the return address. Then end your turn.

## A bot on another computer

The same rules and the same child chat, with `--on`:

```bash
ORCA bot list                                            # a bot elsewhere has a line 'On: <computer>'
ORCA orchestration send --on <computer> --to "bot:<name>" --chat new --type handoff --subject "<job>" --body-file delegate.md
ORCA bot chats --environment <computer> --bot "<name>"   # the child chat's id, for every later --chat <id>
ORCA chat rename --environment <computer> --session <child chat id> --name "<job> · <your short name>"    # without 'chat:'
```

- The new chat there is titled `<your bot name> on <your computer>: <job>`: find its row by that. A chat you cannot
  list there you cannot rename either: it keeps Orca's title.
- `--on` sends mail. `--environment` reads and renames there: a send with it is refused.
- The answer arrives in your own chat. Reply with plain `ORCA orchestration reply --id <msg_id>`, without `--on`.
- From a server to a computer paired to it, use `--on-client <computer>` in place of `--on`; `ORCA bot list` shows the bots
  that computer lets you ask.

## The child chat

[The rule](../SKILL.md#one-child-chat-per-parent-chat-and-bot): one per parent chat and receiving bot.

- **A good name** says the job in plain words, with no issue ID (one chat takes many jobs), and the sender in one word;
  spaces count in the 25 letters. A name that is neither Orca's title nor one you gave is a person's: leave it.
  A child chat of yours that still has Orca's title: rename it with your next message to it.
- **Record** one line per parent chat and receiving bot, `<parent chat id> <bot> <child chat id>`, in your bot's memory
  or in a file outside every repository. A resumed run reads it before it sends anything.
- **Find the new id** with `ORCA bot chats --bot "<name>"`: each row starts with the id, the only thing `--chat` takes.
  If an older chat has the same title, list the chats before and after the send: the new row is yours.
- **A recorded id that is no longer listed is gone.** With no record, a matching title does not make a chat yours:
  open a new one.
- **Seen working:** `--chat new`, then the same id, kept the receiver's context, and replies came back to the sender's
  chat. `ORCA chat rename` on another bot's chat, here and on another computer: the new name showed at once and the id
  stayed the same. **Not tried:** sending while the child chat is busy, and chains of more than one child chat. If a
  message seems lost, look (`ORCA bot chats --bot "<name>"`, `ORCA orchestration inbox`) before you send it again.

## bot → agent: brief and steer

```bash
@PLUGIN@-work delegate --brief agent-brief.md --repo-selector <Orca repo> --worktree-name <id-lowercase>    # --dry-run first
ORCA orchestration send --to dispatch:<dispatch_id> --subject "<ID>: <what changes>" --body-file steer.md
ORCA orchestration reply --id <msg_id> --body-file answer.md          # answer its question
```

`delegate` runs `ORCA orchestration worker-start --spec-file agent-brief.md --agent <harness> --model <model> --effort <effort>`
with the three cells of the brief's row in the [agent table](routing.md), and leaves `--effort` out only when the cell says
`none`. `--dry-run` prints the full command.

- **You track the job as an item:** run the command `--dry-run` printed with `--item <n>` added, so Orca links the agent
  to it. Orca does not take it together with `--on`.
- **A harness that cannot take a model in a new worktree** (OpenCode needs an existing one;
  `ORCA orchestration worker-start --help` says which): create the worktree first and give it with
  `--worktree path:<path>`.
- **Orca cannot give the agent the row's model or effort:** report `BLOCKED`; never start it on something else.
- Start independent agents together, up to about 4.

## An agent on another computer

```bash
ORCA repo list --environment <computer>      # the id, name and path of each repository there
@PLUGIN@-work delegate --brief agent-brief.md --on <computer> --repo-selector id:<id> --worktree-name <id-lowercase>
```

You read, steer, answer and release it by its dispatch id with the same commands as here, without `--on`. The receipt's
`workspace` is `<repository id>::<path>`: the part after `::` is the worktree's path there. Run the evidence command in it:

```bash
ORCA terminal create --environment <computer> --worktree "id:<workspace>" --command '<evidence command>; exit'
ORCA terminal wait --environment <computer> --terminal <handle> --for exit --timeout-ms <ms>    # exitCode 0: it passed
ORCA terminal show --environment <computer> --terminal <handle>                                 # its last lines
```

`ORCA worktree ps` and `ORCA worktree rm` see that computer's worktrees with `--environment <computer>`.

## agent → bot: report

The agent uses the commands in its own launch text: `worker_done` once (with the [agent report](../assets/agent-report.template.md)
as its body), `ask` for a question, `escalation` when blocked. Nothing else.

## bot → bot: status

```bash
ORCA orchestration send --to "bot:<name>" --chat <return chat id> --type status \
    --subject "PR READY <ID>" --body-file report.md
```

Send it when the job is done **or** blocked, once for each head you want judged.

## After the job

```bash
ORCA orchestration worker-release --dispatch <dispatch_id>   # closes its terminal, not its worktree
ORCA orchestration worker-list                       # every agent settled; follow any `next`
ORCA worktree ps                                     # no finished worktree left
```

Remove a worktree only after the check in
[remove your worktree](../../reviewer/references/fix-loop.md#remove-your-worktree) allows it. Never force it.

## When you need to look

Orca wakes a bot when a report or a status arrives, so these are for a real doubt. Silence does not prove a worker stopped.
Before you replace a lost one, read `ORCA skills get orchestration --reference references/recovery-and-cleanup.md`.

| Command | For |
|---|---|
| `ORCA orchestration check` | your mail, when a wake note tells you to: it **takes** the messages it returns |
| `ORCA orchestration inbox --limit 50`, `ORCA bot chats --bot "<name>"` | earlier messages, after you lose context |
| `ORCA orchestration worker-show --dispatch <id>` | one worker, with a prompt it is waiting on |
| `ORCA orchestration worker-read --dispatch <id>` | its recent output |
| `ORCA orchestration worker-stop --dispatch <id>` | stop it, only when its job is cancelled or given to another |
