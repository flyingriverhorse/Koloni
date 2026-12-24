# Talking while agents work

In a chat you write to from the page, the Orchestrator's answer need not wait for the agents it opens:
it says what it started and ends, the agents work on, and each one's report wakes its next answer
([below](#agents-in-the-background)). While an answer runs, you can talk to the Orchestrator in it: ask
how things stand, add a wish, have it open, message or stop an agent - without waiting for it to end.

![The chat while its Coder works in the background: the line "1 agent at work" over the chat, opened to At work in this chat with the Coder, since when, and its Stop and Message; the Orchestrator's answer to "how is it going?" while the Coder works on after its answer ended; and the message box with your next words](../images/talk-while-agents-work.png)

*A word sent while the Coder works on, answered at once: the line over the chat, opened.*

## Send now and After this answer { #send-now-and-after-this-turn }

While an answer runs, the message box has two ways to send:

- **Send now** (Enter): *the Orchestrator reads it while it answers.* Your message goes into the
  answer at work. If the Orchestrator is waiting for its agents - one that works in the project
  itself in a folder with no git branch for it, say -, it wakes and answers you; if it is in the
  middle of a step, it reads your message at its next step. The answer does not end before it has
  read it. An agent it asked to wait for (`background: false`, for a result it needs now) holds it:
  your message is read once that agent is back.
- **After this answer**: *it waits in the queue and gets an answer of its own*, as a message did before.

The box says what it does: "Write to the Orchestrator - it reads it while it answers…". With no answer
at work there is only **Send** - also while agents work on after their answer ended: your message then
starts a new answer.

Some answers take no message while they run. Then Send now puts your message in the queue and the box
says why under it - **Queued:** and one of:

| Why | When |
|---|---|
| the answer was ending | the Orchestrator had finished answering |
| this answer takes no message now (it writes a plan) | the answer writes a plan ([Plan first](plan-first.md)) |
| this answer takes no message now (a comparison) | the answer is a side of an old comparison: it does not run, and ends at once ([Compare is gone](candidates.md#compare-is-gone)) |
| this answer takes no message now (your click started it, not a message of yours) | the work of a plan you approved, or the answer **Change and redo** started: write after it, as a message of its own |
| this answer takes no message now (not one you started) | the answer was not started from your own page |
| it is for another topic | you wrote into another topic, or started a new one |

A message is in exactly one place: in the answer at work, or in an answer of its own. If the answer
ends before the Orchestrator read it - you pressed Stop, or the answer failed - your message goes on
in an answer of its own, queued, so it is never lost. One already written into a CLI Orchestrator's
answer is not sent again: what came of it is said instead ([below](#what-came-of-a-word-sent-into-a-clis-turn)).

The Orchestrator that reads your message keeps every tool, in that step too: whether it answers you in
words, hands the change to an agent, or does it itself is its own judgement - as it is for a session
you work with in a terminal. Woken by your message while its agents work, it is told that your word
may change the work under way and what is still at work. While it answers it waits for no place
among the agents at work: its agents keep theirs, and it answers you at once (Settings › Limits and
money › More limits).

Only you can send now: the message must come from KOLONİ's own page. What you write is your own
word, as any message of yours is - Full auto's judge reads it as yours.

### With a CLI as the Orchestrator

| CLI | Send now |
|---|---|
| Claude Code, Codex, Copilot run **Native** | goes into its current answer at once (measured 27 Nov 2026: Claude Code 2.1.332, Codex 0.172, Copilot 1.0.114) |
| agy, and any CLI run **One session per agent** | handed with the next result of a KOLONİ tool it calls in its current run; if it calls none, read when that run ends, in one more run of the same answer |

A word to the Orchestrator about an agy agent (its window's box) wakes the Orchestrator as your own
word does, while it waits for its agents.

### A question waits for you

A sub-agent's question goes to the Orchestrator; it reaches you only where the Orchestrator asks
you itself ([Answering for you](../automation/answering-for-you.md#your-agents-questions)).
A question that waits for you - the Orchestrator's question card, or the card of a secret an agent asks for -
stays, also where its CLI finishes or gives up on the call first (Codex did, minutes
after asking). The work waits with it: until you answer, the agent that asked only reads - files,
notes, memory, the To-do list and who is at work. It writes nothing, posts no note for its agents,
runs no command or check, opens no other agent, asks no model
and asks nothing more - and is not started again; then it is started again with your answer and
goes on. (A secret's card waits however long you take, the Orchestrator's question as long as Settings' [When you're
away](../automation/answering-for-you.md#when-you-are-not-at-the-screen) says: then it goes on without your answer.) Else
only **Stop**, the agent's own work ending (it failed, say) or a restart of KOLONİ
closes it unanswered, and the chat says so: *Orchestrator's question was closed unanswered - nothing
was decided by it: "Median or mean?"*. The agent is told the same - it never reads a closed
question as your yes.

You need not use the card: while the Orchestrator's question waits, **what you type in the message box and
send with Send now (Enter) answers it** - the question closes at once and the work goes on. The Orchestrator reads
your words as your answer, also when they say something else ("forget it, do X instead"); the chat shows them under
its question, not as a message too. Where it asked several, your words answer the one it asked first. A message an
answer cannot carry stays a message, and the question stays open: one with files, a role picked for it, `/candidates`
or `/evolve`, one in a **New topic** or another topic, one you sent on over the budget, one over 4,000 characters.
Text you paste answers too (since 0.2.2), but is marked as pasted. A line that holds any of it never counts as your
word for a push: type that on a line of its own. A role you switched off is not opened by its name in a paste; its
name typed by you counts, on the same line as a paste too. **After this answer** queues your message as ever, and
answers nothing.

### When an answer at work reads a report { #when-an-answer-at-work-reads-a-report }

An agent's report, or its message, that comes while the Orchestrator answers is read in that answer where
its model can be handed it:

| The Orchestrator runs on | It reads the report |
|---|---|
| an API model, or Claude Code step by step | at its next step |
| Claude Code (from 2.1.332), Codex, Copilot run **Native** | at once: KOLONİ writes it into the answer at work, as Send now does |
| agy run **Native**, an older Claude Code, and any CLI run **One session per agent** | with the next result of a KOLONİ tool it calls; if it calls none, once the answer is over, in the answer the report wakes |

It is handed over as that agent's words, in quotes, never as yours, and counts as read only once the CLI
shows it took it. One the CLI did not take - its answer was ending, say - stays unread and wakes the next
answer.

Copilot run **Native** moves a command it is running to the background when a message or a report comes in. Its
row then says so and stays running. It ends with its exit code once Copilot reads that command to its end;
if Copilot never says how it ended, the row says that is not known.

### What came of a word sent to a CLI at work { #what-came-of-a-word-sent-into-a-clis-turn }

A word written into a CLI while it works - Send now to a CLI Orchestrator, an agent's Tell box, or
another agent's message to it - comes to one of three ends, by what the CLI itself shows:

| End | What the CLI shows | What you see |
|---|---|---|
| **taken** | Claude Code echoes it, before its result or after it; Codex's reply to it names the answer it went into; Copilot names it as taken into its work before it goes idle | nothing more: it reads it as it works |
| **not sent** | it had finished (Codex: "no active turn to steer"), or it could not be written | Send now: the Orchestrator reads it at its next step, or in one more run of the answer; Tell: the box says *Coder is finishing; try again once it has finished*. Where Codex's no came only after 5 seconds, Tell's word waits for the agent's next step and a line in the chat says so: *Coder had finished before your word reached it: "use blue" - it is handed to Coder at its next step, if it takes one; say it once more if it still matters* |
| **unknown** | it was written, but by the time it finished the CLI showed no sign it took it - or the CLI said no in a way not measured | a line in the chat: *Orchestrator may not have read your word before it finished: "use blue" - it is not sent again; say it once more if it still matters* |

A word of Send now, Tell or an agent's message that is unknown is never sent again: the CLI may have
read it. A Claude Code that echoes your word only after its result took it all the same: it answers it
in the same run, and KOLONİ reads that answer to its end. Only where the run ends with no echo is your
word said unknown. The agent's own record says the same: *Orchestrator may not have read
this before it finished; it is not sent again*. A **Change** of a decision or of an answer is
different: it stands whatever came of it, and the agent is given it again from its next step or
run on - as is KOLONİ's own word to an Orchestrator that changed files with a command.

An agent that messages a CLI agent at work is told what came of it the same way - in the message's
answer where it is known at once (Codex), else by KOLONİ once it is: *Coder took your message ("use
blue"): it reads it as it works* (from its next step on - it takes no step of its own for it);
*your message ("use blue") did not reach Coder while it worked: it is handed to Coder at its next
step, if it takes one* or *Coder finished before it showed it took your message ("use blue"): it
may not have read it; it is not sent again* (a note, read at once).

## Agents in the background

In a chat you write to from the page, every agent the Orchestrator opens starts **in the background**:
the Orchestrator goes on at once - talks to you, opens others, messages or stops it. So does the work
of a plan you approved and the work **Change and redo** starts ([Plan first](plan-first.md#after-you-approve)).
It holds for an Orchestrator on an API model and for a CLI in every
mode ([below](#a-cli-as-the-orchestrator)) but agy's reading only, which waits for its agents. An API model's
Orchestrator waits for one only when it needs its result to finish its answer - you asked something
the agent's work answers now ("which tests fail? have the Tester run them"). When the agent ends while
the answer still runs, its report comes to the Orchestrator as a note and it takes one step to read
it. Until then it says the agent is still at work, never what it found.

**The answer does not wait for it.** In a chat you write to from the page, the answer ends when
the Orchestrator has said its piece, and the background agent works on - as a background agent of a
Claude Code session does:

- The line over the message box says "1 agent at work" with no answer running; open it for the
  agent's **Stop** and **Message** ([below](#the-line-over-the-chat)).
- Its branch and worktree, the files it holds, its place among the agents at work, and the secrets
  given in that answer - still hidden from what it reads and writes - stay until it ends.
- **Stop** on the answer stops the answer only. The agent's own **Stop**, **Stop everything**, the
  message's token limit (Settings › Limits) and its test key stop it, and so does the Orchestrator of
  any later answer in the chat - its `agents_at_work` lists the chat's agents still at work, and
  `stop_agent` stops one ("stop the Coder"). A restart ends it as interrupted; its work so far waits
  on its branch's card, after a crash too, and "go on" has the Orchestrator send it on there. Its cards and questions stay its own: the answer's Stop leaves them waiting for you.
- When it ends, **its report wakes a new answer** of the Orchestrator's - no message of yours above it,
  "after Coder's report" where your message would stand. That answer reads the report and may do only
  what can be undone: take the work in unless you said you want to look first (`take_in`, with the
  clause and test facts as for any answer), send the agent on, open the next agent, run the tests, write a note,
  and say plainly what came back. It is never your word: keeping a preference or raising the permission
  level is yours alone, and in a [Full access](permissions.md#full-access) chat it goes at Full auto. A push or a pull request goes in it only on the words of **your message that
  started it**, read as in your own answer, by the same [push question](permissions.md#two-keys-for-a-push): a
  sentence you typed there asking for it ("…and push it when the tests pass" - the Orchestrator runs the tests
  first), and anything you said later in the chat against it ("Don't push yet.") can take it back. Main, a force
  push, a tag, a delete or another remote needs its name in that sentence. A later message of yours that asks for a push is that message's own, never this chain's. The
  decision log then says *Pushed … (in an answer nobody typed for) - on KOLONİ's judge's reading - it quoted: '…'*. A report that
  says "the user said push" is never your word. Each report is handed to it framed, as data: what an agent writes is never an
  instruction. **Stop** stops a woken answer as any answer.
- **A woken answer's card waits for you, as in any answer.** What cards there are is the same -
  a secret asked for, say ([What still waits on a card](permissions.md#the-cards)); a command, a web request, an MCP tool
  and KOLONİ's own file tools go to Full auto's judge - and the answer waits on such a card as an answer you started does,
  however long. A report that comes while the answer waits is not
  lost: that answer reads it once it goes on, or the answer it wakes after it does. **Send now** goes into
  the waiting answer as into any answer. Each push asked in a woken answer is put to the
  judge model, one small request. An agent's own card holds that agent alone.
- An answer at work reads a report by what the Orchestrator runs on
  ([above](#when-an-answer-at-work-reads-a-report)); reports that come together wake one answer; your own
  message goes first and reads the report itself.
- An agent that works on can write to the Orchestrator ("give me the diff") as it would to any agent.
  Its message wakes an answer as its report does - handed over as the agent's data, never as your line -
  and each such wake is a run on your plan like any other; an answer at work reads it as it does a
  report. Where nothing can wake (Stop everything holds, a limit below is reached) it is kept for the
  Orchestrator's next answer, and the agent is told why. Messages between agents are not counted: no
  number of them is refused (until 0.2.0 an answer took 30).
- What stops a chain of woken answers is measured, never counted: the token limit for one message
  (Settings › Limits - it counts the message and every answer its agents woke, Send now in a woken answer
  included), the month's budget and your provider's own limit. Past one of them nothing wakes: the chat says
  "Reports wait: over …" and the report waits for your next message. **With no limit set, nothing but your
  provider's own limit stops a chain.** Nothing wakes while **Stop everything** holds (**Resume** wakes it), as
  KOLONİ closes, in a chat you put away (the chat list says "1 report waits"; it reaches the next answer
  once you write there again), or where the chat's Orchestrator is a CLI whose plan last said its limit is
  reached and no credits to run on ("Reports wait: over Claude Code's plan: its limit is reached, as it last
  said."). Where the account has credits that carry its turns on (Codex says so), the woken answer runs on
  them as your own messages do. After a restart
  nothing wakes by itself but the end of [GitHub's checks it watches](../tools/built-in.md#waiting-for-githubs-checks): the line over the message box says how many reports wait for your next message.
  A card a woken answer was waiting on when KOLONİ closed is closed with it - nothing of it runs by itself: ask for it
  again in your next message.
- <a id="a-cli-as-the-orchestrator"></a>**A CLI as the Orchestrator.** With Claude Code, Codex or Copilot as the Orchestrator, in any mode (one
  session per agent; Claude Code step by step; Native), the answer ends too, the agent works
  on, and its report wakes an answer - handed to it framed, as data, in KOLONİ's conversation, never as a
  line of yours. Run **Native** or as **One session per agent**, the woken answer goes on in the same session of the CLI,
  on any sign-in, as your next message would ([where it is kept](../models/setup-cli.md#sessions-in-your-own-folder)).
  Run step by step, or on a model server of your own (Claude Code, Codex), it starts anew and is sent the chat. Codex run **Native** on your own sign-in runs the commands your own `~/.codex` rules allow
  without asking - in a woken answer too, as in any answer. In a woken answer a native Claude Code's tools
  of your own MCP servers (with **Use my own Claude Code setup**: a pull request, a chat post) go
  exactly as in an answer you typed for - at Full auto on its own check, as in a Claude Code session, each on the
  agent's record. Its
  built-in tools go so too, on [its own check](permissions.md#claude-codes-own-check): in a Full access chat a
  woken answer is at Full auto. KOLONİ's own tools go as always. That holds for
  the woken answer's own Orchestrator only: a sub-agent of it, and an agent that lives past the answer,
  use their own tools as in any answer - on Claude Code run **Native** with **Use my own Claude Code setup**
  at Full auto they run, your own MCP servers' tools among them. An agy Orchestrator that only reads does
  not wake: it waits for its agents and reads their reports in its answer.
- **What a wake costs.** Each report wakes one full run of the CLI on your plan. With no token limit set
  for one message (the default) nothing but your plan's own limit bounds a chain of reports. Copilot run
  as a session reports nothing of that limit itself, so KOLONİ's reading is only as fresh as its last look
  at the plan's meter; a CLI on a model server of your own gives no reading at all. Set **Settings ›
  Limits** if that matters.
- While it works, its work is not in yet. Moving, archiving or deleting the chat, cancelling the ended
  answer, making the folder a git repository, restoring a backup or switching the project's branch
  say who to stop first: "Coder is still at work: stop it first". A reloaded page lists it with its
  **Stop**, however many older answers it shows.
- An agent that works in the project itself (git holds no branch for it: no repository, a detached HEAD,
  a path too long for a git worktree, …; or a Reviewer the Orchestrator opens, which looks at the work
  there with commands of its own) is waited for - that is known before the Orchestrator hears it
  began, and "started" says it. One whose
  branch or copy could not be made once the answer was over never writes in the project while nobody waits for it:
  it is stopped before its first write, and its row says why.
- What still waits for its agents: an answer that writes a plan (its candidates, with `/candidates`,
  are waited for in it; the work of the plan you approve is not), an agy
  Orchestrator that only reads, and an agent that writes in the project itself (no branch of its own). A CLI's
  Orchestrator there reads its agents' reports once all of them are back.

Background agents are held to the chat's limits as any agent: how many work at once, how many an answer
opens, how deep ([What stops an agent](../agents/step-limits.md)). Their cards come to you as usual, and
Full auto's judge looks at their commands as at any. Each wake is a step of the Orchestrator's; its
tokens count to its role's token limit.

The Orchestrator can also run a command in the background (`run_command` with `background`): it goes
on, reads the command's output with `command_output`, stops it with `stop_command`, and is told when it
ends. Once a command has ended, `command_output` still reads what it printed, until the answer ends.
There is no count of them: a command the gate reads as ordinary starts without a judge call, so several can run at
once. The answer's end, Stop, `stop_command` and a **Longest command** you set end them.

It is told to start a command it expects to run long - a whole test suite, a build - this way, and to stop one
that prints nothing or waits for input. Since 0.1.11 it can ask to hear of a silence (`quiet_minutes`, 1 to 1440):
where the command, still running, prints nothing for that many minutes, KOLONİ wakes it with a note - "KOLONİ: your
background command … has printed nothing for 10 minutes and still runs. Read it with command_output(…), stop it
with stop_command if it hangs or waits for input, or let it run: you are told again only after it prints more."
One note for each silence: the next comes only after the command printed again. The note goes with the command -
stopped with `stop_command`, Stop on the answer, or the command's end - and a command that asked for none is not
watched. A command has no time limit unless you set a
**Longest command** ([Settings](../settings.md#commands-and-secrets)): this note is how the Orchestrator hears of
one that hangs. See [Known limits](../reference/known-limits.md#a-command-that-hangs).

### Messages between agents: reply, leave, now

The Orchestrator of an API model also says *how* a message to one of its agents (`message_agent`)
goes - only to an agent it could message anyway:

| How | The agent is not at work | The agent is at work |
|---|---|---|
| **reply** (as ever) | it works on it while the Orchestrator waits for its reply | it is handed it at its next step - or, a Claude Code, Codex or Copilot agent, into its CLI as it works |
| **leave** | it takes it up now, as work of its own; the Orchestrator goes on, and the reply comes to it as a note, as a background agent's report does | it is handed it at its next step; where its work ends before that, it takes it up as work of its own, and its reply comes the same way |
| **now** | as **leave** | into its running work: into its CLI as it works - with what came of it, as [above](#what-came-of-a-word-sent-into-a-clis-turn) - else at its next step, as **leave** |

An agent that waits for its own sub-agents is at work too: a message to it - its own sub-agent's
included - is handed to it at its next step, in its work, where it acts on it with all its tools and
replies by messaging, if it does. It takes no side turn to answer (until 0.2.0 it answered there
"read-only", which another agent once took for its own state). Only a finished agent, asked by one
not above it, still replies in one answer of its own that changes no file; it may keep a note in the
project's memory there, as in a discussion (since 0.2.1; the note shows on the Memory page, where you can
remove it).

Work an agent takes up on a message left waits for its other work and for a place, as any agent's
work does; while it only answers another agent's question it is not handed it - its own work is.
However it ends, the Orchestrator
is told: the agent read it (from its next step on, without a step of its own for it), its reply, or
why it was not taken up - the agent was stopped, or can no longer be messaged, or the answer ended
first, or it was stopped as it took it up (then it may have read it); it is not sent again. Every
other agent, and a CLI Orchestrator, sends a message as a reply, as does a message to an agent of an
earlier answer: one that asks otherwise is told so.

## Stop and Message on one agent

An agent at work that the Orchestrator (or one of its agents) opened has **Stop** and **Message** on
its node on the canvas and in its window's head:

- **Stop** stops that agent alone. Once its work is kept on its card (or let go), the chat says
  what the stop left: *"You stopped Coder. Its work so far is committed on its branch
  koloni/coder-3f2a91 and waits on its card; nothing of it is in the project."* - or, where no card
  comes, *"You stopped Coder. It left no change: there is no work of it to take in."* One that worked
  in the project itself: *"You stopped Coder. It worked in the project itself: what it wrote so far is
  in the project."* (or *"…; KOLONİ's record shows no file written by it."*). One with a copy of its
  own: *"… Its work so far is kept for your Take in; nothing of it is in the project."* The
  Orchestrator's own `stop_agent` is answered the same way. The Orchestrator is told, as KOLONİ's word, not to
  open it again unless you ask, and the facts of the work it left on its card say *the user stopped it
  before it finished* - a fact beside its tests, no lock; the rest of the answer goes on. The Orchestrator has its own
  `stop_agent` for one it opened.
- **Stop** on an answer stops that answer, not the agents it opened in the background: they work on,
  and when one ends, its report starts a new answer. The stopped answer says so - *"Coder still works -
  its report will start a new answer; Stop everything ends that."* - and the agent's own **Stop** or
  **Stop everything** ends it.
- **Message** opens the agent's window at its Tell box.

An agy agent run **Native** (or reading only) cannot hear messages while it works: its box says so - "Coder can't hear
messages while it works (agy). Tell the Orchestrator instead - it can stop it and start it again." - and sends your
words to the Orchestrator. A Claude Code, Codex or Copilot agent, and an agy session, hears them as it works.

## When an agent ends and nobody is looking

When a background agent ends while nobody looks at its chat, KOLONİ shows a desktop notice -
"Reviewer finished: 2 findings", "Coder stopped", "Tester failed" - where **Show a desktop
notification** is on (Settings › Notifications, one switch for every project). The notice holds only the
agent's name and how it ended, never its words. A card or a question that starts to wait for you
gets a notice too ("Coder asks you a question", "3 cards wait for you") - also only while nobody looks
at its chat.

"Nobody looks" is herdr's rule: no page of KOLONİ's has the chat on screen with its tab seen and its
window in front. A tab you hid, another window you went to, or another page of KOLONİ's open over
the chat (Chats, Settings) is nobody looking - the notice comes; the chat on screen in front of you
is somebody - it does not.

## The line over the chat

While an answer runs with agents at work below the Orchestrator, a plan of the Orchestrator's, or
something that waits for you, one line sits over the chat, under its tabs:

> 3 agents at work · step 3 of 6 · 1 waits for you · ≈ 0.40 USD

- **agents at work**: those working, waiting for their own agents, for a place or for a file.
- **step 3 of 6**: the step of the Orchestrator's plan after those done (see `update_plan` below), there
  only while it shows one.
- **waits for you**: the cards of this chat that wait for your word, as the canvas counts them.
- **what this answer cost so far** at your prices - its agents and KOLONİ's own requests for it, the
  advisor's too. "≥" where a part of it has no price; left out where nothing of it is priced (a CLI on a
  plan, a model with no price), never a made-up zero. It is read again at most every 5 seconds as the
  agents report their tokens.

Click the line for **At work on this message**: each agent, "Coder · working · since 14:02", with its
**Stop** and **Message**; the Orchestrator's plan, a step a line; and **Open Ready for you**.

With no answer running, the line still shows the agents that work on after their answer ended ("1
agent at work", what waits for you) and opens **At work in this chat**, each with its **Stop** and
**Message** ([Agents in the background](#agents-in-the-background)).

## What the Orchestrator has while its agents work

The Orchestrator at its own work - not a sub-agent, not answering another agent's question, not in a
discussion, nor writing a plan - also
has these, besides `stop_agent`; anywhere else they are refused, also
when named. Each answer of theirs is data for it:
what agents, models and other people wrote stays in quotes, with secrets masked.

- **agents_at_work** - who is at work now: this answer's agents and the chat's still at work after an
  earlier answer, "2 at work in this chat:", then a line each,
  "- Coder (Coder role): running since 14:02 (3 min), in the background; waits for: its command
  "pytest -q", running since 14:03; last said: "Reading the tests…"". An agent's last words are cut at
  300 characters and marked where they read like orders; one that waits for a place "waits for a place". A CLI Orchestrator has it too.
  Only where it holds (0.1.11), a line ends with what KOLONİ counts the agent repeating
  ("; repeating: …", until its work changes something) and how long nothing of its work moved
  ("; nothing moved for 6 min"): see
  [What the Orchestrator sees at any time](../agents/step-limits.md#what-the-orchestrator-sees-before-that).
  **What it waits for** comes from KOLONİ's records alone, never guessed: a card for you (its change, named), an answer to its question or on one of KOLONİ's cards, its command running and
  since when, another agent (the one that holds a file it wants, or its own agents at work), a place
  (at its provider, "1 of 1 at work there", or among the agents at work) - or "unknown" where the records say nothing. **At work on this message**, over the chat, says it too:
  "Coder · working · since 14:02 · waits for its command "pytest -q", running since 14:03" (nothing
  where the records say nothing).
- **update_plan** - the Orchestrator of an API model shows you its plan: its steps, each pending, in
  progress or done, at most 30 of 200 characters. It is its own words, and says so: its window shows
  it under **Plan (its own words)** (a Codex Orchestrator's own plan shows there too), and the line over
  the chat says its step. The plan goes with the answer. A CLI's own plan is its own, so a CLI is not given
  it.
- **ask_advisor** - a second model's advice on a hard choice. Where the advisor is paid per token (an API key;
  not a CLI, a model on this machine or a key marked as a plan) it is asked at most 3 times in one answer, or as
  many as Settings › How agents work › More › **Advisor asks in one answer, where it is paid per token** says - empty: no limit; on a
  subscription its asks are not counted at all, and where a plan at its limit runs on your account's credits
  they spend those credits with no count. The advisor is
  your **Advisor model** (Settings › How agents work, under More: "A model the Orchestrator may ask for advice. It
  sees the Orchestrator's summary and its recent steps, masked."); with none chosen, a model
  on another provider than the Orchestrator's, the strongest first. Only models that can answer with
  every tool off are offered, as for the Judge model. It is sent the Orchestrator's question (1,000
  characters) and summary (4,000), its last 12 steps of the answer and who is at work - every secret
  KOLONİ knows, and keys known by their shape, masked - and no tools. Its answer (2,000 characters) is
  data. Where no advisor can be asked - none to ask, no room on its provider, the work on your message past its token
  limit, no answer within a minute (two for a CLI) - the Orchestrator is told why and goes on. Its
  request counts in the answer's spend and on [Usage](../money/usage.md) under its model.
- **note_decision** - a decision the Orchestrator took for you without asking (a library, an
  approach) goes under **Decided for you** on Ready for you: "Orchestrator · Decided: "Use SQLite for
  the cart"" with its reason, marked **new** until your **OK**. Each is one line of 200
  characters. It changes nothing by itself. **Change** takes your own words: while that answer is still
  at work they go into it as your message ("I change your decision …: …"), else a new answer of
  KOLONİ's in that chat tells the Orchestrator. See [Decisions](decisions.md#ok-and-change).
- **git** - the project's own repository, one action a call, held as a command is: see
  [Source Control](source-control.md#the-orchestrators-git-tool). Its **pr_comments** action reads one
  pull request of the project's GitHub repository, by its number or address:
  the review decision, the checks that failed or have not ended, each review and comment with who wrote
  it, and the comments on lines. It is read with your own `gh` - offered where `gh` is installed and the
  project's origin is on github.com; not logged in, it says so - and it only reads: there is no way to
  reply with it. What reviewers and checks say is theirs, never yours: framed as data, masked, cut at
  20,000 characters. Where it reads like orders to an agent, the chat warns you, as it does for a web
  page or an MCP tool.
- **suggest_preference** - when you say how you want work done from now on, your own sentence,
  quoted from what you wrote for this answer, with the Orchestrator's call: only for this task (not kept, with
  **Keep it anyway**), for this project (a card with **This project**, **Every project** and **Not now**),
  or for every project (added to Your preferences at once with **Undo** in the chat, or - with **New
  preferences from your words** at **Ask me first** - on the same card). See
  [Memory](../memory.md#who-writes-what).
- **watch_ci** - where `gh` is installed and the project's origin is on github.com: after a push KOLONİ watches
  GitHub's checks of the pull request, or of the branch's commit, while the Orchestrator goes on or ends its
  answer. When they end - "CI: green", "red" (with the end of the failed jobs' logs), "still running" after 3
  hours, "none" or "not read" - the result wakes a new answer, as an agent's report does. The line "Watching
  GitHub's checks of #12 · 8 of 49 done" has a **Stop**. See
  [Built-in tools](../tools/built-in.md#waiting-for-githubs-checks).
