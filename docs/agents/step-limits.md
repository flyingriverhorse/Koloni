# What stops an agent

An agent works in steps, and no count of them stops it: since 0.2.0 KOLONİ sets no step limit, as
Claude Code sets none. A count of steps never protected your money - an answer that came to a role's
step limit having done nothing had still sent 399 thousand tokens. What holds an agent now is what is
measured: the tokens and money you set, the clocks of work that nobody watches, and **Stop**. An agent
that repeats itself or moves nothing is not stopped for it: KOLONİ counts it and tells the agent and
whoever opened it, who decides. This page says what each does.

## What a step is

A step is one request to the agent's model. The model answers, and may call tools: read a file, run
a command, open a sub-agent. The tools run, and the next step reads what they gave back.

- A CLI run **One session per agent** takes one step for each message it writes.
- A CLI working with its own tools (**Native**) takes steps of its model KOLONİ does not count: it sees the
  tools it uses (Codex's at Full auto after they ran), and what it spent when it ends. See [Set up a CLI](../models/setup-cli.md#how-it-runs).
- The Orchestrator's `ask_advisor`, where the advisor is paid per token, has a limit for each answer: 3 asks
  unless you change **Advisor asks in one answer, where it is paid per token** (empty: no limit); past them a call is
  refused and it goes on. An advisor on a subscription is not counted. See
  [What the Orchestrator has while its agents work](../use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work).
- A speaker in a discussion counts no steps either: its speech ends when its model ends it, and the
  discussion's rounds and token budget hold the talk ([Discussions](discussions.md#when-it-ends)).

## What holds an agent

| Where | What it holds |
|---|---|
| Settings › Limits and money › **Stop the work on a message over this many tokens** | The whole work on a message - its answer, its agents and the answers their reports wake: past it every agent of that work stops, its work kept. |
| Settings › Limits and money › **Monthly budget** | KOLONİ's month: past it a new message asks first. See [Usage](../money/usage.md#the-monthly-budget). |
| The role's form (Agents page) → **Safety stops for one agent** → **At most this many tokens** | One agent of the role: checked before each model step; past it the agent stops, failed with why, and its opener goes on. Near it (90%), the agent is told to finish and write its report. |
| Settings › Limits and money › **Stuck after this many minutes with no progress** and **A background agent runs at most (hours)** | Each agent that works on after the Orchestrator's answer (below). See [Leaving work running](../automation/overnight.md#what-stops-it). |
| What KOLONİ counts, and the clocks | Below. |

Settings › Limits and money (and the role's form) had a step limit before 0.2.0 - **Steps an agent
may take**, **At most this many steps**, and the Project page's **Continue gives this many more
steps**. They are gone; a value you had set stays in the database and is read by nothing.

### The Orchestrator: no step count

The Orchestrator leads each answer: it opens the agents, passes messages on and says what came of it.
Like every agent, it counts no steps. What stops it:

- its work is done;
- not its going round in circles: it is told what it repeats (below), and goes on;
- no clock: neither **Stuck after this many minutes with no progress** nor **A background agent runs
  at most (hours)** holds an answer of the Orchestrator's - one a report wakes neither, nor an agent
  such an answer waits for. They hold only an agent that works on after the answer
  ([below](#when-an-agent-moves-nothing));
- tokens, where you set them: the token limit for a message, the Lead role's **At most this many
  tokens** (KOLONİ's monthly budget is checked before a new message and before a woken answer, not
  in the middle of one);
- **Stop**.

An answer has no clock that ends it, and no card asks you whether it should go on: **Stop** ends it.
Each agent it opens has a clock of its own, and one that works on after the answer has Settings'
minutes and hours too (see [When an agent moves nothing](#when-an-agent-moves-nothing)).

### When an agent goes round in circles

<!-- (where older Changelog entries point: the stops, card and last step they name went in 0.2.1) -->
<a id="what-its-orchestrator-is-told"></a><a id="its-last-step"></a><a id="a-role-stopped-twice-in-a-turn"></a><a id="when-the-orchestrator-goes-round-in-circles"></a>

KOLONİ watches every agent's tool calls and messages - the Orchestrator's and each sub-agent's - and
counts:

- the same call failing the same way, with no change of its own and no command succeeding in between;
- calls in a row that each repeat a call it had made, with the same result, since something last
  moved;
- the same message written again with nothing new between - no call that brought something new,
  nothing moving. The words count however they are spaced; an empty message does not count, and
  another message starts a count of its own. A CLI session's messages and the words a step writes
  before its calls are counted - not a speech in a discussion, nor an answer to a message. "Running
  the tests." before a test run after each edit is no loop: each edit moves.

Something moves when a file changes - for a sub-agent, a file it changed itself (another agent's
change starts none of its counts again); for the Orchestrator, any file of its answer -, it opens an
agent, or it sends a message to one it had not written to among its last three.
A command that succeeds is judged by what it said, like any call. A call with other arguments, or one
that gets a new result (an agent's report), is new; the same call made several times in one step
counts once.

Since 0.2.1 **nothing is stopped for it**, and no card asks you: a long or repeating agent is held by
the token and money limits you set and by **Stop**, as in a Claude Code session. What KOLONİ counted
is said as a fact:

- **To the agent**, with each result from the third repeat of a call on: "[Counted by KOLONİ:
  read_file failed 3 times with the same arguments and the same error, …]". At the fifth same
  failure or message, or the tenth call in a row that brought nothing new, it is told once more, in
  its next step (a CLI session, and a CLI working with its own tools, with its next KOLONİ tool's
  result): "KOLONİ counted of your work: read_file failed 5 times … Try another way, or write what
  you did and end." Once in an answer; its counts go on.
- **To the agent that opened it** (for a sub-agent), at the same moment, once in an answer, as a
  note of KOLONİ's it reads at its next step: "KOLONİ counted of Coder's work: read_file failed 5
  times …". Whether to let it go on, message it, or stop it (the Orchestrator's `stop_agent`) is the
  opener's to decide - when it reads the note: an opener that waits for that agent in its
  `spawn_agent` call reads it only with its report, and meanwhile the token limit, the budget and
  **Stop** hold the agent. Where the opener is the Orchestrator, the note
  is in the chat under its answer, from KOLONİ, as its other notes are; an Orchestrator waiting for
  agents in the background reads it as the next of them comes back.
- **To you**: from the third repeat the agent's box on the canvas shows a chip of what was counted -
  "3× same result", "3× same error" or "3× same message" -, with its sentence under the pointer ("it
  wrote the same message 3 times with nothing new between"). Click it for its panel: what it was
  counted from, and "Nothing was stopped for it." The chip cannot be hidden: it is a fact on the
  agent's record. **Stop** on the agent's box, or the answer's Stop, is yours.

The Orchestrator has no opener: it is told like any agent, and you see its chip.

A CLI working with its own tools (**Native**) is counted where its calls are on record (KOLONİ's
tools, and the commands it runs itself, counted apart), and told only with the result of a call of
KOLONİ's tools: between those KOLONİ cannot reach it, and one that calls none again hears it only
when it is run again.

A sub-agent that asks the same question again, with the same words and choices, after it was asked twice is
told the answer stands, the same words each time. Those answers are counted as any repeated result: the
chip comes at the third time it is told so, the word to it and its opener at the fifth. It goes on
([The same question again](../automation/answering-for-you.md#the-same-question-again)).

#### What the Orchestrator sees at any time { #what-the-orchestrator-sees-before-that }

The Orchestrator's `agents_at_work` adds to an agent's line, only where it holds:

- what KOLONİ counts it repeating, "; repeating: read_file failed 3 times with the same
  arguments and the same error, …". It stands from the third repeat until the agent's work changes
  something - a file of its own, a command that passes, a write, an agent it opens, a message it
  sends; more reads alone, new ones too, do not clear it;
- how long nothing of its work moved by its own clock (below), "; nothing moved for 6 min" - also
  while its model writes or it calls again, not while a command of it runs, a card of it waits or an
  agent it opened is at work. This says whether it is stuck now.

So it may step in with `message_agent` or `stop_agent`. A line with neither reads as before.

### When an agent moves nothing

Each sub-agent has a clock of its own. Where nothing of its work moves for **10 minutes** while the
answer that opened it runs, it is told once:

> KOLONİ: nothing of your work has moved for 10 minutes. Try another way, or write your report and
> end.

and the agent that opened it is told once too: "KOLONİ: nothing of Coder's work moved for 10
minutes." Nothing is stopped: its clock starts again, and it is told again only
after its work moved and went quiet once more. No card asks you.

Once that answer is over - an agent that works on after it, which nobody may be watching - its
clock is Settings › Limits and money › **Stuck after this many minutes with no progress**: it is told
once, and if nothing moves for the minutes once more, KOLONİ stops it, failed with "stopped: nothing
of its work moved for 30 minutes", as its hours' ceiling stops it
([Leaving work running](../automation/overnight.md#what-stops-it)).

What moves its work: a file it changes itself, a failing command of its that passes, an agent it
opens, and a call that brings something new - other arguments, or a result it had not had. A call
that repeats one it made, with the result it had, moves nothing. Opening an agent moves the opener,
not the one opened; and the clock itself, starting again, moves nothing of the answer's.

The clock does not run out while something of it is under way or waits for someone else: a call of
it is open (a command, a card waiting for you, a reply it waits for), a command of it runs, its model
is writing a message, a card of it waits for you, an agent it opened is at work, or it waits for its
place or for a file another agent holds. A file of its own that changed within the minutes counts as
a move too.

A CLI run as one session per agent shows nothing of its model's time but what it writes and calls:
it is under way while it is heard from - a word it wrote or a call it made within the minutes (not
the call that set its clock going). Its thinking, and a retry of its own, are not seen: one that
gives no word and no call for the minutes is told, as above.

The Orchestrator has no such clock (above). An agent answering a message and
a speaker in a discussion have none.

What neither the counts nor this clock sees:

- **A CLI working with its own tools (Native)** has no such clock: KOLONİ does not see
  a long think without a word, so it could not tell honest work from none. What it spent counts
  when it ends.
- **A model that goes round with small differences**: a call is the same only with the same
  arguments and the same result. One that searches another file each time, or edits a line back and
  forth, brings something new at every call: nothing is counted. The token and money limits you set,
  its Orchestrator, which sees how long it has worked, and **Stop** hold it.

### When the Orchestrator's model is slow to answer

In an answer, when the Orchestrator's model has said nothing for 5 minutes while it was
asked - no words, no call - KOLONİ says so once, on a line of its own in the chat:

> No answer from Codex · gpt-6-astra for 5 minutes - Stop ends the answer.

Time on a tool (a sub-agent, a command) or on a card that waits for you does not count. Nothing is
stopped and nothing waits for you: the answer goes on as soon as the model speaks again. To end it, press
**Stop**; to go on with another model, pick it in the chat's model picker (or give the Orchestrator
role a model of its own, see [A role's model](../models/tiers.md#a-roles-model)) and send your message
again.

A sub-agent has no such line (one whose provider fails is moved to the next model of its tier).

## A sub-agent that stops unfinished

A sub-agent that stops before its work is done - you or the Orchestrator stopped it, its model
failed, its role's tokens ran out - and changed something on its branch keeps that work committed on its card
in the chat ("*Coder* did not finish its work: this is what it had changed"); nobody waits for it, and
the card's buttons decide the kept work, as on any card of changes. Its opener is told why it
stopped and what it said last, and goes on: it may hand what is left to another agent, tell it to go
on with `message_agent`, or say in its answer what is left undone. After the answer, ask the
Orchestrator in your next message to go on with it.

## A chat from before 0.2.0

A chat from before may show its step-limit cards and stops in another way, or not at all, and
none of them can be answered: send a message to go on. So may a chat from before 0.2.1 with the loop
guard's card ("Go on" / "Stop here") or an agent "stopped going round in circles": KOLONİ asks and
stops neither any more.
