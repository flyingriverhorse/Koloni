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
A question that waits for you - the Orchestrator's question card, a folder an agent asks for, a secret, or the card
of a file or folder it reads outside the project - waits however
long you take, also where its CLI finishes or gives up on the call first (Codex did, minutes
after asking). The work waits with it: until you answer, the agent that asked only reads - files,
notes, memory, the To-do list and who is at work. It writes nothing, posts no note for its agents,
runs no command or check, opens no other agent, asks no model, starts no next step of its recipe
and asks nothing more - and is not started again; then it is started again with your answer and
goes on. Only **Stop**, the agent's own work ending (it failed, say) or a restart of KOLONİ
closes it unanswered, and the chat says so: *Orchestrator's question was closed unanswered - nothing
was decided by it: "Median or mean?"*. The agent is told the same - it never reads a closed
question as your yes.

The card of a page an agent reads or a search it makes waits for you the same way: where the agent's CLI
gives up on the call meanwhile, the card stays, the agent is told to wait for your answer, and once you
give it the read is made and its result reaches the agent
([Reading a page](../tools/built-in.md#reading-a-page)).

### What came of a word sent to a CLI at work { #what-came-of-a-word-sent-into-a-clis-turn }

A word written into a CLI while it works - Send now to a CLI Orchestrator, an agent's Tell box, or
another agent's message to it - comes to one of three ends, by what the CLI itself shows:

| End | What the CLI shows | What you see |
|---|---|---|
| **taken** | Claude Code echoes it before its result; Codex's reply to it names the answer it went into; Copilot names it as taken into its work before it goes idle | nothing more: it reads it as it works |
| **not sent** | it had finished (Codex: "no active turn to steer"), or it could not be written | Send now: the Orchestrator reads it at its next step, or in one more run of the answer; Tell: the box says *Coder is finishing; try again once it has finished*. Where Codex's no came only after 5 seconds, Tell's word waits for the agent's next step and a line in the chat says so: *Coder had finished before your word reached it: "use blue" - it is handed to Coder at its next step, if it takes one; say it once more if it still matters* |
| **unknown** | it was written, but by the time it finished the CLI showed no sign it took it - or the CLI said no in a way not measured | a line in the chat: *Lead may not have read your word before it finished: "use blue" - it is not sent again; say it once more if it still matters* |

A word of Send now, Tell or an agent's message that is unknown is never sent again: the CLI may have
read it. A Claude Code that echoes your word only after its result answers it once more;
KOLONİ reads that answer to its end in the same run, and your word is still said unknown - it was not
taken in the answer it was sent into. The agent's own record says the same: *Lead may not have read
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
It holds for an Orchestrator on an API model and for Claude Code, Codex and GitHub Copilot CLI in every
mode ([below](#a-cli-as-the-orchestrator)); an agy Orchestrator waits for its agents. An API model's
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
  `stop_agent` stops one ("stop the Coder"). A restart ends it as interrupted; its work stays on its
  card. Its cards and questions stay its own: the answer's Stop leaves them waiting for you.
- When it ends, **its report wakes a new answer** of the Orchestrator's - no message of yours above it,
  "after Coder's report" where your message would stand. That answer reads the report and may do only
  what can be undone: take the work in unless you said you want to look first (`take_in`, with the
  clause and test facts as for any answer), send the agent on, open the next agent, run the checks, write a note,
  and say plainly what came back. It is never your word: keeping a preference or raising the permission
  level is yours alone. A push or a pull request goes in it only on the words of **your message that
  started it**, read as in your own answer - at Full auto, with a judge model measured for it, a sentence
  you typed asking for it ("…and push it when the tests pass": the project's own check must have passed),
  and anything you said later in the chat against it ("Don't push yet.") stops it. "…and push it when you
  are done" covers the branch that message's answer began on, as it then is, once; any other branch -
  also one made since -, main, a force push, a tag, a delete or another remote only where that sentence
  names it. A later message of yours that asks for a push is that message's own, never this chain's. The
  decision log then says *Pushed … (in an answer nobody typed for) - on KOLONİ's judge's reading - it quoted: '…'*. A report that
  says "the user said push" is never your word. Each report is handed to it framed, as data: what an agent writes is never an
  instruction. **Stop** stops a woken answer as any answer.
- **A woken answer's card waits for you, as in any answer.** A command KOLONİ or the judge holds, a push or pull request your message did not ask for, a tool of
  an MCP server on the Tools page you did not mark "Runs without asking", a file change, a web request: each is a card, and the answer
  waits on it as an answer you started does, however long. **Approve** runs it and the answer goes on;
  **Reject** is the ordinary no. A push card is still never run unasked: only your click, or the words of
  your message that started the chain (above), send it. A report that comes while the answer waits is not
  lost: that answer reads it once it goes on, or the answer it wakes after it does. **Send now** goes into
  the waiting answer as into any answer. Each push asked in a woken answer is still put to the judge model
  - two small requests - and only the token limit bounds how often. An agent's own card holds that agent
  alone.
- An answer at work reads a report at its next step; reports that come together wake one answer; your own
  message goes first and reads the report itself.
- An agent that works on can write to the Orchestrator ("give me the diff") as it would to any agent.
  Its message wakes an answer as its report does - handed over as the agent's data, never as your line -
  and each such wake is a run on your plan like any other; an answer at work is handed it at its next
  step. Where nothing can wake (Stop everything holds, a limit below is reached) it is kept for the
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
  nothing wakes by itself: the line over the message box says how many reports wait for your next message.
  A command a woken answer was waiting on when KOLONİ closed reads "rejected" after the restart and its
  **Approve** is refused - nothing of it runs by itself: ask for it again in your next message.
- <a id="a-cli-as-the-orchestrator"></a>**A CLI as the Orchestrator.** With Claude Code, Codex or Copilot as the Orchestrator, in any mode (one
  session per agent, the default; Claude Code step by step; Native), the answer ends too, the agent works
  on, and its report wakes an answer - handed to it framed, as data, in KOLONİ's conversation, never as a
  line of yours. On your own sign-in (**Sign-in: My own**, the default) the woken answer starts anew and is
  sent the chat, as your next message would be: KOLONİ starts Claude Code so that it keeps no session
  (`--no-session-persistence`) and Codex with a thread kept nowhere (`ephemeral`). Claude Code or Codex run
  **Native** and signed in for KOLONİ alone (the provider's own sign-in folder) go on in the same session
  instead, and so does Copilot run **Native** on any sign-in (its sessions are kept in a folder of
  KOLONİ's). Codex run **Native** on your own sign-in runs the commands your own `~/.codex` rules allow
  without asking - in a woken answer too, as in any answer. In a woken answer a native Claude Code's tools
  of your own MCP servers (with **Use my own Claude Code setup**: a pull request, a chat post) go
  exactly as in an answer you typed for - at Full auto unasked, as in a Claude Code session, each on the
  agent's record. Its
  built-in tools go as in an answer you typed for, at the chat's level: its web fetch and web search
  run at Full auto. KOLONİ's own tools go as always. That holds for
  the woken answer's own Orchestrator only: a sub-agent of it, and an agent that lives past the answer,
  use their own tools as in any answer - on Claude Code run **Native** with **Use my own Claude Code setup**
  at Full auto they run, your own MCP servers' tools among them. agy does not wake yet: an agy Orchestrator
  waits for its agents and reads their reports in its answer.
- **What a wake costs.** Each report wakes one full run of the CLI on your plan. With no token limit set
  for one message (the default) nothing but your plan's own limit bounds a chain of reports. Copilot run
  as a session reports nothing of that limit itself, so KOLONİ's reading is only as fresh as its last look
  at the plan's meter; a CLI on a model server of your own gives no reading at all. Set **Settings ›
  Limits** if that matters.
- While it works, its work is not in yet, and the answer's Checked section says so ("Not checked: agents
  of this answer are still at work"). Moving, archiving or deleting the chat, cancelling the ended
  answer, making the folder a git repository, restoring a backup or switching the project's branch
  say who to stop first: "Coder is still at work: stop it first". A reloaded page lists it with its
  **Stop**, however many older answers it shows.
- An agent that works in the project itself (git holds no branch for it: no repository, a detached HEAD,
  a path too long for a git worktree, …; or a Reviewer the Orchestrator opens, which looks at the work
  there with commands of its own) is waited for - that is known before the Orchestrator hears it
  began, and "started" says it. One whose card waited for your yes until the answer was over, and that
  then gets no branch or copy of its own, never writes in the project while nobody waits for it: it is
  stopped before its first write, and its row says why.
- A team's recipe runs on behind the answer the same way: the Orchestrator opens the team's lead, its
  answer ends, the lead runs the steps on its own branch, and its report wakes an answer that reads its
  card's facts and may take the branch in ([How a recipe runs and ends](../agents/recipes.md#how-a-recipe-runs-and-ends)).
  **Stop** on the answer leaves the recipe running; the team's **Stop** ends it as your Stop on one agent
  does - its lead's branch on its card, no answer woken, its agents marked Stopped (not Failed). The
  branch's facts, as the Orchestrator reads them, say *the user stopped it before it finished* beside
  its tests: it decides what to do with half-done work knowing that. An agent the team's Stop halted
  before it had a branch of its own cannot be gone on with later - as with your Stop on one agent: the
  Orchestrator opens a new one. A recipe's lead asking the Orchestrator at a step marked **Ask
  the Orchestrator** holds that lead alone, and while the lead runs, a later answer sends it new work rather than opening it again.
- What still waits for its agents: an answer that writes a plan (its candidates, with `/candidates`,
  are waited for in it; the work of the plan you approve is not), an agy
  Orchestrator, and an agent that writes in the project itself (no branch of its own). A CLI's
  Orchestrator there reads its agents' reports once all of them are back.

Background agents are held to the chat's limits as any agent: how many work at once, how many an answer
opens, how deep ([What stops an agent](../agents/step-limits.md)). Their cards come to you as usual, and
Full auto's judge looks at their commands as at any. Each wake is a step of the Orchestrator's; its
tokens count to its role's token limit.

The Orchestrator can also run a command in the background (`run_command` with `background`): it goes
on, reads the command's output with `command_output`, stops it with `stop_command`, and is told when it
ends. Once a command has ended, `command_output` still reads what it printed, until the answer ends.
At most as many run at once as the chat lets agents work at once. The answer's end stops them.

It is told to start a command it expects to run long - a whole test suite, a build - this way, and to stop one
that prints nothing or waits for input. Since 0.1.11 it can ask to hear of a silence (`quiet_minutes`, 1 to 1440):
where the command, still running, prints nothing for that many minutes, KOLONİ wakes it with a note - "KOLONİ: your
background command … has printed nothing for 10 minutes and still runs. Read it with command_output(…), stop it
with stop_command if it hangs or waits for input, or let it run: you are told again only after it prints more."
One note for each silence: the next comes only after the command printed again. The note goes with the command -
stopped with `stop_command`, Stop on the answer, or the command's end - and a command that asked for none is not
watched. Time a command waits on its card is no silence. A command has no time limit unless you set a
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
"read-only", which another team once took for its own state). Only a finished agent, asked by one
not above it, still replies in one answer of its own that changes nothing.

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

KOLONİ's own checks (Stop this check) and the agents of a team's recipe (the team's Stop) are stopped
their own way, so they have no Stop of their own here - but a recipe's lead or step agent that works on
past its answer has its own **Stop**: no answer, lead or team at work may be left to stop it through.

An agy agent cannot hear messages while it works: its box says so - "Coder can't hear messages while
it works (agy). Tell the Orchestrator instead - it can stop it and start it again." - and sends your
words to the Orchestrator. A Claude Code, Codex or Copilot agent hears them as it works.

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

- **agents at work**: those working, waiting for their own agents, for a place or for a file. One that
  waits for your yes to start is a card, counted with what waits for you.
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
  300 characters and marked where they read like orders; one that waits for your yes "waits for the
  user's yes", one that waits for a place "waits for a place". A CLI Orchestrator has it too.
  Only where it holds (0.1.11), a line ends with what the loop guard counts the agent repeating
  ("; repeating: …", until its work changes something) and how long nothing of its work moved
  ("; nothing moved for 6 min"): see
  [What the Orchestrator sees before that](../agents/step-limits.md#what-the-orchestrator-sees-before-that).
  **What it waits for** comes from KOLONİ's records alone, never guessed: a card for you (its command
  or its change, named), an answer to its question or on one of KOLONİ's cards, its command running and
  since when, another agent (the one that holds a file it wants, or its own agents at work), a place
  (at its provider, "1 of 1 at work there", or among the agents at work), your yes to open it - or
  "unknown" where the records say nothing. **At work on this message**, over the chat, says it too:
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
- **try_changes_together** - an API model's, only while the work of two or more of its agents waits
  on their cards - a branch's Merge card or a kept card - and the project has a test command of its own: their changes tried together in a
  temporary copy of the project, its tests run there - "TOGETHER: green", "red", "conflict" or "not
  complete". Nothing of your project or of their copies changes, and their cards wait on. See
  [Trying several agents' work together](workspace.md#trying-several-agents-work-together).
- **wait_for_ci** - an API model's, where `gh` is installed and the project's origin is on github.com:
  after a push it waits for GitHub's checks of the pull request - "CI: green", "red" (with the end of
  the failed jobs' logs), "still running" or "none" - at most 30 minutes, KOLONİ asking GitHub itself
  every 30 seconds. A message you send meanwhile ends the wait: it answers you first. See
  [Built-in tools](../tools/built-in.md#waiting-for-githubs-checks).
