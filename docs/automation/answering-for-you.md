# Answering for you

The Orchestrator answers its agents' questions for you, at once. When you are away, a sub-agent to open can wait for
you, or the Orchestrator can open it in your place.

## Switching it on

Settings › When you're asked › **When you're away** - the same in every project, and in a chat with
no folder (0.1.11):

- **A sub-agent to open waits for you**;
- **The Orchestrator answers what it safely can**: once a sub-agent to open has waited a number of minutes (0 to 1440)
  it opens it in your place, and an Orchestrator on a CLI answers your agents' questions too.

At either choice the Orchestrator answers, at once and in every chat, an agent's question to you, a recipe's "Ask me"
and some of KOLONİ's own cards - a recipe's "Who checks?", an expert's "Add this to the guide?"; those answers are
under "Decided for you". Of questions, only the Orchestrator's own to you waits for you. The setting decides two things: whether a
sub-agent to open waits for you, or the Orchestrator opens it after the minutes; and whether an Orchestrator on a
CLI answers for you at all - with the first it answers nothing, and all of these wait for you. If you chose the first
and worked at Auto-edit files before 0.2.1, the agents' questions answered at once are new for you.

A new KOLONİ has the second, after 5 minutes; where any of your projects waited before 0.1.11, it has the first -
turn the second on here. A chat with no folder follows it too (since 0.1.11): there too the Orchestrator answers its
agents' questions, and after the same minutes may open a sub-agent on its role's own model in your place. With it,
once a sub-agent to open has waited that many minutes, "the Orchestrator picks,
says why, and you see it under "Decided for you"". The minutes are the same whether you are there or not
(since 0.2.0 nothing decides at once because you left - [Leaving work running](overnight.md)). While you
type an answer to a question, it waits (2 minutes after your last key).

"An Orchestrator on a CLI uses one request of your plan for each answer." When it answers, it also
reads your preferences and this project's rules as saved on the [Memory](../memory.md) page - of your
preferences, since 0.1.13, only the lines you confirmed: not one it added by itself from your words, until you
press **Keep as mine** ([how](../memory.md#who-writes-what)).

## What it may decide

Only:

- an agent's question to you;
- a recipe's "Ask me";
- opening a sub-agent on its role's own model, while that provider has room.

## What always waits for you

Commands, file changes, the web, installing, secrets, folders, new roles or skills, deleting, Take in
(the Orchestrator's own `take_in` is apart: [Sub-agents](../use/permissions.md#sub-agents)),
Discard, Commit, a different model that may cost money, and Stop. It also does not answer when the work on
the message is over its token limit, KOLONİ is over its monthly budget, or the provider is over its limit -
a plan at its limit counts only where the account has no credits to run on: where Codex says its credits
carry it, the Orchestrator opens the sub-agent, which runs on those credits as your own messages do.

The same rule holds while you're away. Your Orchestrator's own questions to you wait for you; an answer
a report wakes, with nobody there, is told to decide itself what can be taken back, note it, and ask you
nothing it can decide ([Leaving work running](overnight.md#questions-and-approvals)).

## Decided for you

What it answered shows under **Decided for you** on the [Ready for you](../use/ready.md) page, the
project's whole list: who decided, what the Orchestrator chose, and why. Press **OK** to keep it, or
**Change →** to give another answer while the agent that asked still works. If the answer cannot be
undone any more, the row says why. The chat says it beside its tabs, "3 decided for you" - a click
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

If the same agent asks the same question again while it works, with the same words and choices, it gets
the Orchestrator's earlier answer at once, with no new request. Its line under **Decided for you** says
it is "its answer when this was asked before". If you changed that answer, your answer is the one given.
