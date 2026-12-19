# Answering for you

Since 0.2.1 your agents' questions go to the Orchestrator, as a sub-agent's do in a Claude Code session: it answers
them from what it knows of your words, or asks you itself. An agent's question never makes a card for you: only the
Orchestrator's own questions reach you as cards. What it still answers for you, at once, is a recipe's "Ask me".

## Your agents' questions

When a sub-agent - a Coder, a team's lead, a helper a lead opened - asks with `ask_user`, the question goes into the
Orchestrator's own conversation, quoted as the agent's words, and the agent shows **waiting**. The chat shows it as a
row between the two, "Coder → Orchestrator: …", and `agents_at_work` says the agent waits for the Orchestrator's
answer. The Orchestrator answers with a message to it, "Orchestrator → Coder: …": the agent reads it as the
Orchestrator's own words, never as yours. It is no answer of yours on record - no card, no row under **Decided for
you**, and nothing KOLONİ reads as your words takes it so, the push judge included: not the answer, and not KOLONİ's
note of the question either. What the Orchestrator does not know, or what you said you want to be asked about, it asks
you with its own question, then passes your answer on. A question whose words read like orders is marked so for the
Orchestrator, and you are warned, as for any agent's message to it.

The Orchestrator hears the question where it is: at its next step, while it waits for its agents, or - its answer
over - in an answer woken for it as for an agent's report, also where the agent asks just as the answer ends. Where
it waits for that agent inside its own call - it opened it with `background: false` or in a plan turn, or, on an API
model, it waits for the reply of an agent of this answer to its message - the question ends that wait: the call tells
it who asks, and the agent's report or reply comes to it later as a message. In a plan turn it answers a candidate
with `message_agent` too; a message to an agent of an earlier message - one still at work, or one to go on with - is
not available in a turn that plans: an earlier agent's question waits for the plan turn's end, and an answer woken for
it answers it. An Orchestrator on a CLI hears it with its next tool result, or in one more run of its CLI: one
request of your plan.

A question never waits silently: the Orchestrator answers it, asks you, or the agent goes on without an answer. When
the Orchestrator read it and ended its steps without answering - "ask the user to specify" in its own answer is no
answer -, it is reminded once; left again, or where nobody can answer - no answer of the Orchestrator's could be woken
for it (agy, a plan at its limit, the token limit on the work on your message, the month's budget:
[Leaving work running](overnight.md)), or its answer ended with the question and none could be woken for it - the
agent is told nobody answered: it goes on with what it can decide safely and says in its report what it assumed, or
stops and says what it needs. The chat says so in a line of KOLONİ's that stays in sight when the turn's steps fold:
"Coder's question got no answer from the Orchestrator: "Strict or lenient?" - it went on without one." You can answer
it in a message; the Orchestrator's next answer reads that the question ended and the agent no longer waits for an
answer. Stopping the agent, or its team, ends its question. One case is slower, not silent: an Orchestrator busy in a
long call of its own - a long command, its own question to you - hears the question when that call ends; meanwhile
the agent shows **waiting** and the chat shows the question's row.

Where the Orchestrator waits in its own call for the agent's reply or report and that wait cannot end early, the agent
is told at once to ask in its reply - the Orchestrator reads it as soon as the agent ends: "If this must be decided
before you go on, stop here and ask it in your reply; otherwise go on with what you can decide safely and say what you
assumed." The chat says "Coder asked while the Orchestrator waited for its reply: "Strict or lenient?" - it was told to
ask in its reply.", also in sight. These waits are:

- an Orchestrator on a CLI waiting for an agent's reply to its message;
- any Orchestrator going on with an agent of an earlier message;
- an agent still at work answering the Orchestrator's message in a turn of its own;
- an agent opened inside an answer to another agent's question, or inside a discussion;
- an agent a CLI Orchestrator opens on a CLI working in the same place as it.

## A recipe's Ask me

Settings › When you're asked › **When you're away** - the same in every project, and in a chat with
no folder (0.1.11):

- **A sub-agent to open waits for you**;
- **The Orchestrator answers what it safely can**: an Orchestrator on a CLI answers a recipe's "Ask me" too.

At either choice the Orchestrator answers a recipe's "Ask me" at once, in every chat; those answers are under
"Decided for you". With the first, an Orchestrator on a CLI answers nothing: the step waits for you. A sub-agent to
open waits for you at either choice - since 0.2.1 the minutes open nothing in your place, and neither choice lets the
Orchestrator answer the card. A new KOLONİ has the second, after 5 minutes; where any of your projects waited before
0.1.11, it has the first.

"An Orchestrator on a CLI uses one request of your plan for each answer." When it answers, it also
reads your preferences and this project's rules as saved on the [Memory](../memory.md) page - of your
preferences, since 0.1.13, only the lines you confirmed: not one it added by itself from your words, until you
press **Keep as mine** ([how](../memory.md#who-writes-what)). While you type an answer to the step's card, it waits
(2 minutes after your last key).

## What it may decide

Only a recipe's "Ask me". An agent's question is not decided for you: the Orchestrator answers it in its own words,
or asks you (above).

## What always waits for you

Opening a sub-agent where Settings ask for it, commands, file changes, the web, installing, secrets, folders, new
roles or skills, deleting, Take in
(the Orchestrator's own `take_in` is apart: [Sub-agents](../use/permissions.md#sub-agents)),
Discard, Commit, a different model that may cost money, and Stop. It also does not answer an Ask me when the work
on the message is over its token limit, KOLONİ is over its monthly budget, or the provider is over its limit - a
plan at its limit counts only where the account has no credits to run on.

The same rule holds while you're away. Your Orchestrator's own questions to you wait for you; an answer
a report wakes, with nobody there, is told to decide itself what can be taken back, note it, and ask you
nothing it can decide ([Leaving work running](overnight.md#questions-and-approvals)).

## Decided for you

What it answered shows under **Decided for you** on the [Ready for you](../use/ready.md) page, the
project's whole list: who decided, what the Orchestrator chose, and why. Press **OK** to keep it. An
Ask me it answered cannot be changed any more - the step after it ran - and the row says so; **Change
→** gives another answer only on a row an earlier version left, where the Orchestrator answered an
agent's question for you, while that agent still works. The chat says it beside its tabs, "3 decided for you" - a click
opens Ready for you with **Decided for you** in view. See
[Decisions](../use/decisions.md). A chat with no folder keeps its own **Decided for you**
box, with the same **OK** and **Change →**.

A decision the Orchestrator took without a card - a library, an approach - it can note for you with
`note_decision` (0.1.11): it is in the same list, "Orchestrator · Decided: …" with its reason, until
your **OK**; **Change** takes your own words. See
[Talking while agents work](../use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work).

An agent's work the Orchestrator took into the project with `take_in` (0.2.0) is a row too: "Took
Coder's work into the project (2 files) - on its own judgement", or "quoting words it gave as
yours" with those words; in the work of a plan you approved, "- on the plan you approved", with no quote
(KOLONİ knows that work by the answer your Approve started, never by its words). The row says nothing of
the work's tests: none runs before a take-in (0.2.0)
([Sub-agents](../use/permissions.md#sub-agents)). Ask the Orchestrator to take it back: its git tool reverts
the merge's commit, which the row names ("can't be undone: it is commit abc1234: ask the Orchestrator to
revert it"; work taken in but not committed: "each change's own Revert under Changes takes it back")
([Taking work back](../use/chat-and-canvas.md#taking-work-back)).

## The same question again

If the same agent asks the same question again while it works, with the same words and choices, after it was
asked twice - answered by the Orchestrator, or by nobody - it is told the answer stands (or that nobody answered it)
and is not asked again; the fifth time, KOLONİ stops it.
