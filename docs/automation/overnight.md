# Leaving work running

To leave work running while you do something else, say so in the chat, as you would to a colleague,
and go:

> Do the two search tasks on To-do, push each when its tests pass - I'm going.

That is an ordinary message; there is no mode to switch on. The Orchestrator reads [To-do](todo.md) if
you point at it, opens an agent for each piece of work and its answer ends. The agents
[work on in the background](../use/talk-while-agents-work.md), each on a git branch of its own (where
git holds no branch, in the project itself - and then the Orchestrator waits for it). When one
finishes, its report wakes a new answer of the Orchestrator's in the same chat: it reads the report,
takes the work in with `take_in` (one commit; say "take that back" and it
[reverts it](../use/chat-and-canvas.md#taking-work-back) with the git tool), runs the checks, marks the
task done, opens the next agent - and says what came back and what waits for you. Leave KOLONİ
running: closing it stops the agents.

## One rule set, you there or not

Nothing is looser or stricter because you left. The chat's
[permission level](../use/permissions.md), the command gate and Full auto's judge hold the
Orchestrator's answer, an agent that works on after it and an answer a report wakes alike.

- A card - a command KOLONİ or the judge holds - waits for you; it holds that agent alone - the other agents go
  on, and their reports still wake the Orchestrator.
- **At Full auto** (the one level since 0.2.1) a command the list does not stop goes to the judge, which sees your words; its
  "fine" runs it. A push and a request that sends something off the machine wait on their card, and
  so do a delete and an install in an agent's own worktree; the answer a report wakes works in the project
  itself, where a delete or an install goes to the judge like any other line. A judge that gives no
  verdict - no model, an error, a timeout - gives the card: the work waits for you. Where every judge's
  provider has **no room** (a quota or a rate limit), the line goes as with the
  judge switched off (below), and the chat says so once an answer.
- **With the judge switched off** (Settings › When you're asked) Full auto runs everything the list
  does not hold, you there or not: a hidden program (`bash -c`, `python -c`, `npx`), an install into
  the project, an edit of `AGENTS.md`. Leave it on when you leave work running
  ([Known limits](../reference/known-limits.md#work-while-youre-away)).
- A card holds only the agent that asked. In an answer a report wakes, a card of its own (a command,
  a push, a pull request, a file change, a web request) waits for you as in an answer you started, and
  the answer waits on it until you answer it; a report that comes meanwhile is read once it goes on.
- A **push or a pull request** goes only where your own message asked for it by name, through the
  same measured check as when you are there; otherwise it waits on its card
  ([Permissions](../use/permissions.md)).
- An agent's **question** goes to the Orchestrator, which answers it or asks you - never a card of
  its own; where nobody answers it (none can be woken for it, or it is left unanswered), the agent
  goes on without an answer and the chat says so ([Answering for you](answering-for-you.md)).
- The Orchestrator's own **question** to you goes on after Settings' minutes with no answer (a new
  KOLONİ: 5): it decides what can be undone itself and notes it, and leaves the rest for you - or, at
  **Its question waits for you**, it waits. Telling it "I'm going to bed" does the same at once
  ([When you are not at the screen](answering-for-you.md#when-you-are-not-at-the-screen)).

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
  long - and **A background agent runs at most (hours)** - it is stopped after those hours however it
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
not looking at finished. Work an agent finished and nobody took in waits on its branch's card,
**Merge koloni/coder-3f2a91 into main?**: **Merge** (tick **Keep this branch** to keep it after) or
**Discard**.
