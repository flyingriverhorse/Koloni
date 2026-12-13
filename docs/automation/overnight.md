# Leaving work running

There is no away mode. To leave work running - for an hour, an afternoon or the night - say so in the
chat, as you would to a colleague, and go:

> Do the two search tasks on To-do, push each when its tests pass - I'm going.

That is an ordinary message. The Orchestrator reads [To-do](todo.md) if you point at it, opens an agent
for each piece of work and its answer ends. The agents [work on in the background](../use/talk-while-agents-work.md),
each in its own copy of the project (or on its own branch). When one finishes, its report wakes a new
answer of the Orchestrator's in the same chat: it reads the report, takes the work in with `take_in`
(one commit you can undo), runs the checks, marks the task done, opens the next agent - and says what
came back and what waits for you. Leave KOLONİ running: closing it stops the agents.

Before 0.1.14 this was **☾ Away**: a panel, a stop time, a spend limit, each task in a chat of its own
and a rule set of its own for the night. All of that is gone; see
[Upgrade notes](../reference/upgrade-notes.md#0114) for a night that was running when you upgraded.

## One rule set, you there or not

Nothing is looser or stricter because you left. The chat's
[permission level](../use/permissions.md), the command gate and Full auto's judge hold the
Orchestrator's answer, an agent that works on after it and an answer a report wakes alike.

- **Below Full auto** an agent stops at the first command its level asks about. Its card waits for
  you; it holds that agent alone - the other agents go on, and their reports still wake the
  Orchestrator. Work left at **Ask** or **Auto-edit** stops early: choose the level before you go.
- **At Full auto** a command the list does not stop goes to the judge, which sees your words; its
  "fine" runs it. A push and a request that sends something off the machine wait on their card, and
  so do a delete and an install in an agent's own copy; the answer a report wakes works in the project
  itself, where a delete or an install goes to the judge like any other line. A judge that gives no
  verdict - no model, an error, a timeout - gives the card: the work waits for you. Where every judge's
  provider has **no room** (a quota or a rate limit, likely late at night), the line goes as with the
  judge switched off (below), and the chat says so once a turn.
- **With the judge switched off** (Settings › When you're asked) Full auto runs everything the list
  does not hold, you there or not: a hidden program (`bash -c`, `python -c`, `npx`), an install into
  the project, an edit of `AGENTS.md`. Leave it on when you leave work running
  ([Known limits](../reference/known-limits.md#work-while-youre-away)).
- A card holds only the agent that asked. In an answer a report wakes nobody is there to say yes, so
  a card of a command it runs (a push, a pull request, a line its level or the judge asks about) is
  closed at once - not run - and the Orchestrator is told it waits for you; it goes on with the rest and
  says so. Ask for that line again in your next message. File changes, web requests, its own questions and a check's test line still wait for you, and the answer with them.
- A **push or a pull request** goes only where your own message asked for it by name, through the
  same measured check as when you are there; otherwise it waits on its card
  ([Permissions](../use/permissions.md)).
- An agent's **question** is answered by the Orchestrator once it has waited your minutes, if you
  let it ([Answering for you](answering-for-you.md)); what it decided is under **Decided for you**.

The answer a report wakes is told that nobody wrote to it: decide itself what can be taken back and
note each such decision (`note_decision`), ask you nothing it can decide, and not do another way what
was refused. What it notes is under [Decided for you](../use/decisions.md).

## What stops it

- **Tokens per message** (Settings › Limits and money): it counts your message and every answer its
  agents' reports wake - for work left running, this is its limit. With none set, only your
  provider's limit stops it.
- Your **monthly budget**, and your provider's own limit.
- **Stop everything** in the top bar, and each agent's own **Stop**.
- For each agent that works on after the answer, two settings under
  [Limits and money](../settings.md#limits-and-money): **Stuck after this many minutes with no
  progress** - it is told, then stopped, its work kept, once nothing of its work has moved for that
  long - and **An unattended turn runs at most (hours)** - it is stopped after those hours however it
  goes, its work kept. An agent on a CLI has no idle clock of its own: the hours are its only clock.
  Neither stops an agent while a card of it waits for you. Empty hours: no ceiling.
  Neither reaches an answer a report wakes nor an agent that answer waits for: those end as any
  answer you are there for, bounded by the tokens per message - and a CLI agent the answer waits
  for by its tokens and its provider alone.

When a limit stops an agent its work is kept on a card and its report says why; no new answer is
woken for it.

## Questions and approvals

What waits for you is a card in its chat, and on [Ready for you](../use/ready.md): a command, a
question only you can answer, a change to a file that steers agents, the web, a secret, a folder,
another model that may cost money. A card holds only its own agent. Answer it when you are back; the
agent goes on from there.

## When you're back

Open the chat: the Orchestrator's last answer says what was done and what waits. **Ready for you**
lists every card that waits, and **Decided for you** what was decided while nobody watched - with
**OK** and **Change**. If notifications are on, a desktop notification says when an agent you were
not looking at finished. Work an agent finished and nobody took in waits on its card: **Take in**,
**Keep this branch** or **Discard**.
