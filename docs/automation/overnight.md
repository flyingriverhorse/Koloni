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
[reverts it](../use/chat-and-canvas.md#taking-work-back) with the git tool), runs the tests, marks the
task done, opens the next agent - and says what came back and what waits for you. Leave KOLONİ
running: closing it stops the agents.

## One rule set, you there or not

Nothing is looser or stricter because you left. The [code limits](../use/permissions.md#what-never-runs) and
Full auto's judge hold the
Orchestrator's answer, an agent that works on after it and an answer a report wakes alike.

- No command waits on a card (since 0.2.1), nor a web request, an MCP tool, a site's page or a skill an agent adds:
  each goes to Full auto's judge. A card that does wait - a secret an agent asks for - holds that agent alone; the
  other agents go on, and their reports still wake the Orchestrator.
- In a [Full access](../use/permissions.md#full-access) chat only the answer you start goes without the judge: once it is
  over, the agents that work on, and the answers their reports wake, go at Full auto, as below.
- **At Full auto** a command that is no read nor ordinary work goes to the judge, which sees your
  words and what KOLONİ found; its "fine" runs it, its "risky" refuses it - its row says why, and you ask
  again in your own words when you are back. Where it cannot look - no model, an error, a timeout, every judge's provider out of room - the command runs
  on its agent's own reading, and the chat says so once an answer.
- **With the judge switched off** (Settings › When you're asked) Full auto runs every command but a push and what
  never runs, you there or not: a hidden program (`bash -c`, `python -c`, `npx`), an install into
  the project, an edit of `AGENTS.md`. Leave it on when you leave work running
  ([Known limits](../reference/known-limits.md#work-while-youre-away)).
- A card holds only the agent that asked. In an answer a report wakes, a card of its own (a secret
  asked for) waits for you as in an answer you started, and
  the answer waits on it until you answer it; a report that comes meanwhile is read once it goes on.
- A **push or a pull request** goes only where your own message asked for it by name, through the
  same question as when you are there; otherwise it is refused and the agent told why
  ([Permissions](../use/permissions.md#two-keys-for-a-push)).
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
- **Stop everything** in the top bar, and each agent's own **Stop** - and that of
  [GitHub's checks KOLONİ watches](../tools/built-in.md#waiting-for-githubs-checks), whose end wakes an answer too.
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

What waits for you is a card in its chat, and on [Ready for you](../use/ready.md): the Orchestrator's own
question where **When you're away** says it waits ([When you are not at the screen](answering-for-you.md#when-you-are-not-at-the-screen)),
a secret an agent asks for, and finished work. Nothing an agent does with its tools waits on a card since 0.2.1. A
CLI run **Native** has its own check for its own tools; at the rest
Full auto's judge looks, and what is refused the answer says - ask for it again in your own words. A card holds only its own agent. Answer it when you are back; the
agent goes on from there.

## When you're back

Open the chat: the Orchestrator's last answer says what was done and what waits. **Ready for you**
lists every card that waits, and **Decided for you** what was decided while nobody watched - with
**OK** and **Change**. If notifications are on, a desktop notification says when an agent you were
not looking at finished. Work an agent finished and nobody took in waits on its branch's card,
**Merge koloni/coder-3f2a91 into main?**: **Merge** (tick **Keep this branch** to keep it after) or
**Discard**.
