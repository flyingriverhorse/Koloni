# Answering for you

Your agents' questions go to the Orchestrator, as a sub-agent's do in a Claude Code session: it answers them from
what it knows of your words, or asks you itself. An agent's question never makes a card for you: only the
Orchestrator's own questions reach you as cards. When you are not at the screen, the Orchestrator's own question does
not hold the work up for ever: after the minutes you set it decides what can be undone itself, records it, and leaves
the rest for you (0.2.1). Since 0.2.1 no other model answers anything "for you".

## Your agents' questions

When a sub-agent - a Coder, a team's lead, a helper a lead opened - asks with `ask_user`, the question goes into the
Orchestrator's own conversation, quoted as the agent's words, and the agent shows **waiting**. The chat shows it as a
row between the two, "Coder → Orchestrator: …" with its options, in place of KOLONİ's note to the Orchestrator's
model, and `agents_at_work` says the agent waits for the Orchestrator's answer. In **Talk** the question's row
says **delivered** once the Orchestrator has read it, then how it ended: **answered**, **got no answer** or **told to
ask in its reply**. The answer's row says **delivered** once the agent has it. Both show the words exactly as written,
with no markdown. The Orchestrator answers with a message to it, "Orchestrator → Coder: …": the agent reads it as the
Orchestrator's own words, never as yours. It is no answer of yours on record - no card, no row under **Decided for
you**, and nothing KOLONİ reads as your words takes it so, the push judge included: not the answer, and not KOLONİ's
note of the question either. What the Orchestrator does not know, or what you said you want to be asked about, it asks
you with its own question, then passes your answer on. A question whose words read like orders is marked so for the
Orchestrator, and you are warned, as for any agent's message to it.

The Orchestrator hears the question where it is: at its next step, while it waits for its agents, or - its answer
over - in an answer woken for it as for an agent's report, also where the agent asks just as the answer ends. Where
it waits for that agent inside its own call - it opened it with `background: false` or in a plan turn; on a CLI that
works with its own tools (Claude Code, Codex), it opened an agent on such a CLI that works in its own place - a team's
lead that changes nothing itself, say: one such CLI works in a place at a time; or, on an API model, it waits for the
reply of an agent of this answer to its message - the question ends that wait: the call tells it who asks, and the
agent's report or reply comes to it later as a message. (On a CLI the agent, its answer read, goes on once the
Orchestrator next steps out of its place: its next call to KOLONİ, or its step's end.) In a plan turn it answers a candidate
with `message_agent` too; a message to an agent of an earlier message - one still at work, or one to go on with - is
not available in a turn that plans: an earlier agent's question waits for the plan turn's end, and an answer woken for
it answers it. An Orchestrator on a CLI hears it with its next tool result, or in one more run of its CLI: one
request of your plan.

A question never waits silently: the Orchestrator answers it, asks you, or the agent goes on without an answer. When
the Orchestrator read it and ended its steps without answering - "ask the user to specify" in its own answer is no
answer -, it is reminded once (not while a question of its own to you waits on its card: once you answer it, or it
goes on without you); left again, or where nobody can answer - no answer of the Orchestrator's could be woken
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
- another team's lead KOLONİ opens beside the one a CLI Orchestrator opened, on a CLI working in the same place as
  it.

## When you are not at the screen

The Orchestrator's own question - a card in the chat, under its call - waits for you. Settings › When you're asked ›
**When you're away** says how long - the same in every project, and in a chat with no folder:

- **The Orchestrator decides what can be undone**, after a number of minutes (0 to 1440; a new KOLONİ: after 5
  minutes): when you have not answered its question by then, its call comes back to it with no answer, and it is told
  that you may not be at the screen. It decides itself what can be undone and records each such decision with
  `note_decision` (in its answer where that tool is not offered - a plan turn - or in a chat with no folder, where
  **Decided for you** lists nothing); it leaves what goes out or cannot
  be undone - a push, a send, a delete, spending - for you; it goes on with the rest, and its answer says what it
  decided for you and what still waits for your word. As a Claude Code session does when you have stepped away.
- **Its question waits for you** - as long as it takes.

Its card then closes as not answered - "went on without your answer - the Orchestrator decided: see its answer" - and
one line of KOLONİ's in the chat says so, in sight when the answer's steps fold: "You did not answer the
Orchestrator's question in 5 minutes: "…" - it went on without your answer, deciding what can be undone itself; its
answer says what it decided and what waits for you." What it decided is under **Decided for you** (below) as its own
notes, with **OK** and **Change**. The card closes as the minutes end, also where the Orchestrator then waits for a
place among the agents at work; an answer you send to the closed card is not taken: tell the Orchestrator in a
message - words you were typing on it as it closed move into the message box, after what is there. The same question
asked again reads the same words at once, with no new card - until you write into that answer (a message sent into
it): then it is a card again. A sub-agent's question it passed on to you comes back the
same way: it then answers the agent itself.

The minutes count only the Orchestrator's own question. KOLONİ's cards - a command, a sub-agent to open, a push or a
pull request, a folder, a secret, a step's failure - wait for you at either choice. The same holds in an answer your
message did not start - a To-do task's, an answer a report woke: its question waits the minutes, then it goes on.

You can also just say it: "I'm going to bed", "don't ask me, just decide". The Orchestrator reads that itself - no
switch of KOLONİ's: it does not ask and wait, decides what can be undone and records it, leaves what goes out or cannot
be undone for you, and says so in its answer. Your later word that you are back undoes that.

## A recipe's Ask the Orchestrator

A recipe step marked **Ask the Orchestrator** (it was "Ask me" before 0.2.1; a saved recipe keeps its mark) asks for
approval of its work before the next step. KOLONİ raises no card at the step: the team's lead is told to ask the
Orchestrator with its own question, and goes on - or has the step done again - as the Orchestrator answers. The
Orchestrator approves it from your words and instructions ("don't ask me along the way" is enough), or asks you with
its own question where you wanted to see or decide it yourself; while you are away, that question goes on after your
minutes (above). While the lead's question to the Orchestrator for the step is open, the recipe's step strip shows the
step "asking the Orchestrator" - a last step marked so on a row already done; till the lead ends, that step's role
may be opened again. A step that ran and that the lead went past
without asking says so in the recipe's why - "Write the spec: the Orchestrator was not asked" -, and one it moved past
without running it "Write the spec (the Orchestrator was not asked) was not run as a step". See
[Recipes](../agents/recipes.md).

## What always waits for you

Opening a sub-agent where Settings ask for it, commands, file changes, the web, installing, secrets, folders, new
roles or skills, deleting, Take in
(the Orchestrator's own `take_in` is apart: [Sub-agents](../use/permissions.md#sub-agents)),
Discard, Commit, a different model that may cost money, and Stop - at either choice of **When you're away**.
An answer a report wakes, with nobody there, is told to decide itself what can be taken back, note it, and ask you
nothing it can decide ([Leaving work running](overnight.md#questions-and-approvals)).

## Decided for you

What the Orchestrator decided for you shows under **Decided for you** on the [Ready for you](../use/ready.md) page, the
project's whole list: its notes (`note_decision`), "Orchestrator · Decided: …" with its reason, until your **OK**;
**Change** takes your own words. Where you later say otherwise in the chat itself, the Orchestrator is shown the
decisions it noted there that still stand, and notes the new one in place of the old: the old row then reads
"replaced by a later decision", with no **OK** or **Change**. See
[Talking while agents work](../use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work) and
[Decisions](../use/decisions.md). The chat says it beside its tabs, "3 decided for you" - a click opens Ready for you
with **Decided for you** in view. A row an earlier version left - a card or a question the Orchestrator answered for
you - keeps its **OK**, and **Change and redo →** once the agent that asked has finished; its **Change →** into the
agent's work went in 0.2.1. A chat with no folder keeps its own **Decided for you** box, **OK** only.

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
