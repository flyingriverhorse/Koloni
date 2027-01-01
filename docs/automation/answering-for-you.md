# Answering for you

Agents ask questions while they work. This page says who answers them, and what happens when you are not at the screen.

- **An agent's question** goes to the Orchestrator, never to a card for you.
- **The Orchestrator's own question** is written in the chat while there is other work to go on with. Answer it in a message. Once
  nothing can go on without your answer, it is a card. The card waits for you, for the minutes you set.

## When you are not at the screen

Settings › When you're asked › **When you do not answer** holds for every project:

| Choice | What happens to the Orchestrator's question |
|---|---|
| **The Orchestrator decides** (at first, after 5 minutes) | It goes on without your answer. It decides what can be undone and notes each decision. What goes out or cannot be undone (a push, a send, a delete, spending) it is told to leave for you |
| **It waits** | It waits as long as it takes |

**With [Spec and plan](../use/plan-first.md) on**, no answer is no yes. The Orchestrator is told to take the answer it recommended,
put the design on its card and change nothing: the card waits for you.

The minutes (**It goes on after**) can be 0 to 1440. The question's card says how many are left: "It goes on by itself in 8 min". Where nothing is
said, it waits for you. When they are over, the card closes with "went on without your answer - the Orchestrator
decided: see its answer", and the chat says so too. An answer to a closed card is not taken: write a message instead. Words you
were typing on the card move into the message box.

You can also say it: **"I'm going to bed, don't ask me, just decide."** The Orchestrator then does the same at once. Say
that you are back to undo it.

!!! warning "What can be undone is the Orchestrator's own judgement"
    It is a model and can be wrong. The [limits of a command](../use/permissions.md#what-never-runs), Full auto's judge
    and the [push question](../use/permissions.md#two-keys-for-a-push) hold while you are away as well. Read **Decided for you** when you
    are back.

In a [Full access](../use/permissions.md#full-access) chat, the rest of such an answer goes at Full auto.

## What always waits for you

At either choice: a secret an agent asks for, the plan of **Plan first**, and your own **Put it in** and
**Throw it away** on a card. (The Orchestrator may take work in [by itself](../use/permissions.md#sub-agents).) **Stop** is always
yours. The full list is under [What still waits on a card](../use/permissions.md#the-cards).

A command, a file change, a web request, an MCP tool or a skill never waits on a card: Full auto's judge decides.

## Decided for you

What was decided without you is a row under **Decided for you** on [Work](../use/ready.md). The chat says "3
decided for you" beside its tabs; click it to go there.

- **OK** says you have seen it. **Change** takes your own words.
- If you say otherwise in the chat, the Orchestrator notes the new decision, and the old row reads "replaced by a later
  decision".
- Work the Orchestrator took into the project is a row too, with its commit. To take it out again, press **Undo** on its line
  in the chat or ask the Orchestrator ([Taking work back](../use/chat-and-canvas.md#taking-work-back)).

What was decided in the chats with no folder is listed on **Work** while one of them is open; such a chat does not say how
many. More: [Decisions](../use/decisions.md).

## Your agents' questions

When an agent asks, it shows **waiting**, and the chat shows a row: "Coder → Orchestrator: …". The Orchestrator answers
from what it knows of your words: "Orchestrator → Coder: …". What it does not know, or what you want to be asked about,
it asks you with a question of its own, and passes your answer on.

The agent reads that answer as the Orchestrator's words, never as yours. No judge takes it for your word either.

**If nobody answers**, the agent is told so. It goes on with what it can decide safely and says in its report what it
assumed, or stops and says what it needs. The chat says: "Coder's question got no answer from the Orchestrator: "Strict or
lenient?" - it went on without one." You can still answer in a message.

??? note "When the Orchestrator hears a question"
    - At work, it hears it with its next step. If its answer is over, a new answer is woken for it. On a CLI that is one more
      request of your plan.
    - In a long call of its own, such as a long command, it hears it when that call ends. The agent waits meanwhile.
    - If it ends its work without answering, it is reminded once.
    - Where it waits for that very agent's reply and cannot be interrupted, the agent is told at once to ask in its
      reply, and the chat says so.
    - No answer can be woken past a token limit or the month's budget, or for agy when it only reads. The agent then goes on without one.

## The same question again

An agent that asks the same question a third time, with the same words and choices, is told that the answer stands. It
goes on.
