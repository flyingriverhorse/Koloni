# Leaving work running

To leave work running, say so in the chat, as you would to a colleague, and go:

> Do the two search tasks on To-do, push each when its tests pass - I'm going.

There is no mode to switch on.

## Before you go

1. **Set a token limit.** Settings › Limits and money › **Tokens one message's work may take**. It counts
   your message and every answer that follows from it. With none set, only the hours below, a monthly budget and your
   provider's own limit stop the work.
2. **Leave Full auto's judge on** (Settings › When you're asked). With it off, every command runs but a push and [what
   never runs](../use/permissions.md#what-never-runs).
3. **Name a push if you want one.** A push or a pull request goes only where your own words ask for it ([one key for a
   push](../use/permissions.md#two-keys-for-a-push)).
4. **Leave KOLONİ running**, the lid open and the computer plugged in. Closing KOLONİ stops the agents. While they work, KOLONİ
   keeps the computer from falling asleep by itself ([the switch](../settings.md#how-agents-work)).

## What happens while you are away

1. The Orchestrator opens an agent for each piece of work, and its answer ends. The agents [work on in the
   background](../use/talk-while-agents-work.md), each on a git branch of its own. Without git they work in the project
   itself, and the Orchestrator waits for them.
2. When an agent finishes, its report wakes a new answer in the same chat.
3. The Orchestrator reads the report, takes the work in, runs the tests, marks the task done and opens the next agent.

**Nothing is looser or stricter because you left.** The same limits and the same judge hold. Three things to know:

- What the judge refuses does not run. Its row says why. Ask again in your own words when you are back.
- Where the judge cannot look (no model, an error, no room left), the command runs on its agent's own reading, and the
  chat says so.
- In a [Full access](../use/permissions.md#full-access) chat only the answer you started goes without the judge. The
  agents that work on after it, and the answers they wake, go at Full auto.

More: [Known limits](../reference/known-limits.md#work-while-youre-away).

## Questions and approvals

- **An agent's question** goes to the Orchestrator ([Answering for you](answering-for-you.md)).
- **The Orchestrator's question** waits the minutes you set, 5 at first. Then it decides what can be undone, notes it, and
  leaves the rest for you ([When you are not at the screen](answering-for-you.md#when-you-are-not-at-the-screen)).
- **An answer a report wakes** is told to ask you nothing it can decide itself, and not to do in another way what was
  refused.
- **A secret** an agent asks for waits on a card. The agent goes on with what does not need it, and so do the others
  ([A secret](../use/ready.md#a-secret)).

## What stops it

| What | What it holds |
|---|---|
| **Tokens one message's work may take** | The whole work: the answer, its agents and the answers they wake |
| Your **Monthly budget**, and your provider's own limit | A new answer is not woken past it |
| **Stuck after** (30 at first) | An agent that works on after the answer. It is told once, then stopped |
| **A background agent runs at most** (8 at first; empty: no limit) | The same agents, however it goes |
| **Stop** in the top bar, which stops everything, and each agent's **Stop** | What you press it for |

!!! warning "For a CLI run Native, the hours are the only clock"
    KOLONİ does not see it think, so it cannot tell that it is stuck.

A card that holds an agent stops its clock. A secret it asked for while it works on does not. An answer a report wakes has
neither clock. When a limit stops an agent, its work is kept on a card, and no new answer is woken for it.
More: [What stops an agent](../agents/step-limits.md).

## When you're back

1. Read the Orchestrator's last answer: what was done, and what waits.
2. Open [Work](../use/ready.md): what waits for you is first, then **Decided for you** with **OK** and **Change**.
3. Work that nobody took in waits there on its card, **Put checkout.py into your folder?**: press **Put it in** or **Throw it away**.

With notifications on, your desktop tells you when an agent you were not looking at finished.
