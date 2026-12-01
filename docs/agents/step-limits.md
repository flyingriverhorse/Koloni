# Step limits

An agent works in steps. A sub-agent stops after a set number of them, so that no agent runs on
without end, or sooner where it goes round in circles. The Orchestrator counts no steps of its own:
it stops when its work is done, when it goes round in circles, or at a limit you set. This page says where the limits are set, what happens
when an agent reaches one, who may give it more, and what happens when nobody is there to ask.

## What a step is

A step is one request to the agent's model. The model answers, and may call tools: read a file, run
a command, open a sub-agent. The tools run, and the next step reads what they gave back.

- A CLI run **One session per agent** counts one step for each message it writes.
- A CLI working with its own tools (**Native**) takes no steps KOLONİ can count: no step limit holds
  it. See [Set up a CLI](../models/setup-cli.md#how-it-runs).
- The Orchestrator's step that reads a background agent's report, or answers a word you sent now,
  is a step like any other: it counts to its role's limit. At that limit it waits for the agents
  still at work and takes no step more. Agents opened in the background are held to the chat's
  limits as any agent - how many at once, how many a turn opens, how deep. See
  [Talking while agents work](../use/talk-while-agents-work.md#agents-in-the-background).
- The Orchestrator's own tools beside its agents have limits of a turn's: `ask_advisor` 3 asks,
  `note_decision` 10 notes; past them a call is refused and it goes on. See
  [What the Orchestrator has while its agents work](../use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work).

When an agent has two steps left, KOLONİ tells it to start nothing new, finish what it is on, and
write its report: what it did and what is left.

## Where the limits are set

| Where | What it sets |
|---|---|
| Settings › Limits and money › More limits › **Steps an agent may take** | The most steps one sub-agent takes on a job: its task, or one later message it works on. 25 unless you change it, a whole number from 5 to 200. It holds in every project. It does not hold the Orchestrator. |
| The role's form (Agents page) → **Safety stops for one agent** → **At most this many steps** | A limit of the role's own. Where it is lower than the app's, it holds. It counts the steps an agent of the role takes on its work in the turn, and in the earlier turns it goes on from. Empty: only the app's limit. On the **Lead** role it is the Orchestrator's step limit; empty, it has none. |
| The Project page › Limits › **Continue gives this many more steps** (each project's) | How many more steps **Continue** gives. 25 unless you change it, 1 to 200. |

### More steps for coordinators

A team's coordinator needs steps to open its recipe's agents, wait, and read what comes back. It gets
4 more for each step of its recipe. Each **Ask for changes** that sends the recipe back gives that
much again, for up to three rounds. With the app's 25, a coordinator whose recipe has six steps takes
up to 49 steps. A role's own lower limit still holds over these.

### The Orchestrator: no step count

The Orchestrator runs the whole turn: it opens the teams, passes messages on and
writes the answer. A fixed count of its steps ran out on honest work, after the work was already in
the project, so it has none. What stops it:

- its work is done;
- it goes round in circles (below);
- a limit you set: the **Lead** role's **At most this many steps**;
- in a To-do task's turn, and in a job while you're away: nothing has moved
  for Settings › Limits and money › More limits › **Stuck after this many minutes with no progress** (30 unless you change
  it) - no file of the turn changed, no agent finished its work, no failing command passed. Each of
  those starts the minutes again, so honest work runs as long as it needs. They do not run out while
  a card waits for you, a command or a model step of the turn is under way, or an agent below the
  Orchestrator is at work - a call of its that brings something new; one that repeats a call it
  made, with the result it had, is no work, so an agent going round in circles does not keep the
  turn alive;
- a last resort: a To-do task's turn and a job while you're away end after **An unattended turn runs
  at most (hours)** (8 unless you change it; empty: no limit), however they go. A night's stop time
  holds as before;
- either way the turn fails with the reason, its work kept - never cancelled: a To-do task gets its
  fix round, then is stuck, and its chat's queue goes on; a night tries the job once more, then goes on;
- money and tokens, where you set them: the token limit for a message, KOLONİ's monthly budget, a
  night's money;
- **Stop**.

A turn you started has no clock that ends it: you are there to press **Stop**, and the cards below
ask you. Each sub-agent in it has a clock of its own (see
[When an agent moves nothing](#when-an-agent-moves-nothing)).

### When an agent goes round in circles

KOLONİ watches every agent's tool calls and messages - the Orchestrator's and, since 0.1.11, each
sub-agent's. It stops an agent when:

- the same call fails the same way 5 times, with no change of its own and no command succeeding in
  between;
- 10 calls in a row each repeat a call it had made, with the same result, since something last
  moved;
- it writes the same message 5 times in a row with nothing new between - no call that brought
  something new, nothing moving. The words count however they are spaced; an empty message does
  not count, and another message starts a count of its own. A CLI session's messages and the words
  a step writes before its calls are counted - not a speech in a discussion, nor an answer to a
  message. "Running the tests." before a test run after each edit is no loop: each edit moves.

Something moves when a file changes - for a sub-agent, a file it changed itself (another agent's
change starts none of its counts again); for the Orchestrator, any file of its turn -, it opens an
agent, or it sends a message to one it had not written to among its last three.
A command that succeeds is judged by what it said, like any call. A call with other arguments, or one
that gets a new result (a team's report), is new; the same call made several times in one step
counts once. From the third repeat of a call on, the agent is told with its result what is
repeating; from the third same message, that is on the agent's record, where its opener reads it.

From the third repeat the agent's box on the canvas shows a chip of what was counted - "3× same result",
"3× same error" or "3× same message" -, with its sentence under the pointer ("it wrote the same message 3 times with
nothing new between"). Click it for its panel: what it was counted from, and either "Its work was stopped for it: it
went round in circles." or "Nothing was stopped for it." **Snooze 10 min** and **It's fine** hide the chip for 10
and 30 minutes, **Don't show for this agent** for good - in this browser only.

A CLI working with its own tools (**Native**) is counted where its calls are on record, but stopped
only where it calls one of KOLONİ's tools: between those KOLONİ cannot reach it.

#### When a sub-agent goes round in circles

The first time, it is told - in its next step, or for a CLI session with its next KOLONİ tool's
result - "KOLONİ: you keep repeating read_file and nothing has changed between the calls. Try another
way, or write your report and end." Its counts start again and it goes on. If it goes round in
circles again, KOLONİ stops it: it fails with the reason ("stopped going round in circles: read_file
failed 5 times …"), and its Orchestrator is told, as of any agent that failed, and goes on - it may
give the job another way, or do it itself. No card asks you, in a turn you watch or not, and the
chat gets no line of KOLONİ's. Its step limit still holds: whichever comes first stops it.

One that waits on its own work - a command of its that still runs, a service it started, an agent it
opened still at work - and asks after it again and again (the same output each time) is told, but
not stopped for that: its counts start again and it goes on. The same call failing the same way 5
times stops it all the same.

#### What its Orchestrator is told

Where KOLONİ stopped a sub-agent - going round in circles, or moving nothing (see
[When an agent moves nothing](#when-an-agent-moves-nothing)) - its Orchestrator reads what it reads of
any agent that failed: why it stopped, what it said last, KOLONİ's record of what it did, and a tier
up where one may be picked. Last comes the rule:

> Do not open the same job the same way again: give a narrower job, give it to another role or to a
> stronger model (tier), or do it yourself.

An agent that failed any other way - its provider, your **Stop** (also during its last step, below),
the Orchestrator's `stop_agent`, a Stop of its team, a step limit - is reported as before, with no
such line. Gone on with in a later turn, the Orchestrator
is told with its result: "Coder was stopped last time (…) - give it a narrower task, another role or
a stronger model rather than the same task again."

#### Its last step

Before it ends, a sub-agent the loop guard stopped takes one last step: its model is asked once more,
with no tools, "KOLONİ stopped you: stopped going round in circles: … In a few lines, write what you
did and what is left. Call no tools." What it writes is the last thing it said, which its
Orchestrator reads with the report. A CLI run as one session per agent is told so with the result of
the call that stopped it; a call it makes after that ends it, and is not run.

- The step has 60 seconds. One that fails, runs out of time or says nothing leaves the report as it
  was; a call it asks for is not run.
- It is not counted as a step, and neither the step limit nor its role's limits hold it: stopped at
  its last step, the agent still takes it, and no card offers it more steps. Its tokens count to its
  role's like any step's, and it is not taken where its role's token limit or the message's is
  already reached. The message's token limit, and a night's time and money, hold it as any step.
- Whatever happens to the agent in it - its word, its time running out, its provider failing - it
  ends failed, with the loop guard's reason: never finished, never at a step limit. A Stop of the
  turn, or the turn's own limit met in it, ends the turn as they always do.
- There is none after a **Stop** - of the agent (yours or the Orchestrator's `stop_agent`), of its
  team, or of the turn -, a token or money limit, its provider failing, the clock below (it ends the
  agent's work from outside), for a CLI working with its own tools (nothing reaches it between its
  steps), or for the Orchestrator itself (its end is the turn's). A Stop during its last step ends it
  as a Stop: its Orchestrator hears of your Stop, with no rule.

#### A role stopped twice in a turn

Where KOLONİ stopped two agents of one role in a turn - going round in circles or moving nothing -
the third time the Orchestrator opens that role (`spawn_agent`, or going on with one) the card that
opens an agent asks you, whatever Settings' **Opening a sub-agent** says, with the reason "Coder was
stopped twice this turn for going round in circles or moving nothing. Open it again?".

- **Open agent** opens it, and the count of that role starts again - only a yes on this card does.
- **Reject** turns it down, as any agent you turn down: the Orchestrator is told. Where the card also
  names a provider paid per token, this no is not taken as your no to that provider.
- The Orchestrator never answers this card for you - at **Full auto**, and while you're away from the
  chat, too.
- In a job while you're away it is not opened: the Orchestrator is told "Coder was stopped twice this
  turn; it is not opened a third time while nobody is here. Do the rest yourself, or end and say what
  is not done and why."

Each stop counts once. The steps of a team's recipe and KOLONİ's own looks (a review, a try) are not
counted, and the count ends with the turn.

#### What the Orchestrator sees before that

The Orchestrator's `agents_at_work` adds to an agent's line, only where it holds:

- what the loop guard counts it repeating, "; repeating: read_file failed 3 times with the same
  arguments and the same error, …". It stands from the third repeat until the agent's work changes
  something - a file of its own, a command that passes, a write, an agent it opens, a message it
  sends - or the guard's word starts its counts again; more reads alone, new ones too, do not clear
  it. Read it as "the guard is counting this";
- how long nothing of its work moved by its own clock (below), "; nothing moved for 6 min" - also
  while its model writes or it calls again, not while a command of it runs, a card of it waits or an
  agent it opened is at work. This says whether it is stuck now.

So it may step in with `message_agent` or `stop_agent` before KOLONİ stops it. A line with neither
reads as before.

#### When the Orchestrator goes round in circles

In a turn you started, the first time it is told, in its next step, to try a different approach or
to report what it did and end. Its counts start again and it goes on; you see nothing. If it goes
round in circles again, a card under the call asks you:

> The Orchestrator has no step limit, and it seems to go round in circles: its last 10 calls each
> repeated one it had made, with the same result, with no change of this turn on record and no
> command of its own succeeding in between. Go on lets it carry on; Stop here ends it, with what it
> did so far. With no answer in 10 minutes its turn ends, its work kept.

- **Go on**: it carries on, and the counts start again.
- **Stop here**: the turn ends with that reason.
- **No answer in 10 minutes**: the turn ends by itself. What is in the project stays, and work in
  agents' copies stays behind its cards, as at **Stop**. KOLONİ's line in the chat says how many
  agents it had opened, how many files it had changed in the project, and which call it repeated.
  A message you sent meanwhile, the chat's To-do queue or the night then goes on.

Either way the turn ends there: nothing more is waited for, and no other card comes. Where this
turn's work is already in the project, it ends **completed**, not red, with KOLONİ's line saying why
it ended; otherwise it fails with the reason.

The card waits for you at every level, **Full auto** too. As it goes up, KOLONİ tells you on the
desktop, where you switched that on (Settings › Notifications):
"The Orchestrator seems stuck: it repeated list_dir with the same result…".

In a job while you're away there is no card: the Orchestrator
fails with the reason on record, also where it had written something, and a night goes on with the
next job. A To-do task's turn is its chat's, so the card comes there too; where the turn fails, the
task gets its fix round, then is stuck with why, and the chat's queue goes on with the next task.

### When an agent moves nothing

Since 0.1.11 each sub-agent has a clock of its own. Where nothing of its work moves for **10
minutes** in a turn you can be asked in - one you started, or a To-do task's - or, in a job while
you're away, for Settings › Limits and money › More limits › **Stuck after this many minutes with no
progress** (30 unless you change it), it is told once:

> KOLONİ: nothing of your work has moved for 10 minutes. Try another way, or write your report and
> end.

Its clock starts again. If nothing moves for the minutes once more, KOLONİ stops it: it fails with
"stopped: nothing of its work moved for 10 minutes", and its Orchestrator is told, as of any agent
that failed - with the same advice as after a loop, a tier up where one may be picked - and goes on.
No card asks you, and the chat gets no line of KOLONİ's. Where it moves between the two, it is told
again at its next quiet spell, not stopped. This word is the clock's own: one the loop guard told is
still told here before it is stopped, and the other way round. Its Orchestrator is told the rule
after its report, and the stop counts to its role's two in the turn, as a loop guard's stop does
(see [What its Orchestrator is told](#what-its-orchestrator-is-told)); but it takes no last step:
the clock ends its work from outside, where nothing more reaches it.

What moves its work: a file it changes itself, a failing command of its that passes, an agent it
opens, and a call that brings something new - other arguments, or a result it had not had. A call
that repeats one it made, with the result it had, moves nothing. Opening an agent moves the opener,
not the one opened; and the clock itself, starting again, moves nothing of the turn's.

The clock does not run out while something of it is under way or waits for someone else: a call of
it is open (a command, a card waiting for you, a reply it waits for), a command of it runs, its model
is writing a message, a card of it waits for you, an agent it opened is at work, or it waits for its
place or for a file another agent holds. A file of its own that changed within the minutes counts as
a move too.

A CLI run as one session per agent shows nothing of its model's time but what it writes and calls:
it is under way while it is heard from - a word it wrote or a call it made within the minutes (not
the call that set its clock going). Its thinking, and a retry of its own, are not seen: one that
gives no word and no call for the minutes is told, then stopped, as above.

The Orchestrator has no such clock: in a turn you started you are there, and in a To-do task's turn
or a job while you're away the turn's own minutes hold it (above). An agent answering a message and
a speaker in a discussion have none; an agent at a step of a team's recipe is told, but not stopped
by it.

What neither the loop guard nor this clock sees:

- **A CLI working with its own tools (Native)** has no such clock: KOLONİ does not see its own reads,
  nor a long think without a word, so it could not tell honest work from none. The loop guard stops
  it only where it calls one of KOLONİ's tools; its step limit does not hold it either.
- **A model that goes round with small differences**: a call is the same only with the same
  arguments and the same result. One that searches another file each time, or edits a line back and
  forth, brings something new at every call: neither stops it. Its step limit, the token and money
  limits you set, and its Orchestrator, which sees how long it has worked, hold it.

### When the Orchestrator's model is slow to answer

In a turn you started, when the Orchestrator's model has said nothing for 5 minutes while it was
asked - no words, no call - a card under the turn asks you:

> Codex · gpt-6-astra has not answered for 5 min. Keep waiting, or stop this turn and pick another
> model?

Time on a tool (a sub-agent, a command) or on another card that waits for you does not count.

While it waits, the card counts as waiting for you outside its chat too: on Work's Ready for you, as a
mark on the chat in the Chats list, and in a note in the corner ("Orchestrator waits for you").

- **Keep waiting**: the turn waits on; the next card comes only after another 5 minutes with no word.
- **Stop and pick another model**: the turn ends as at **Stop**, what it did kept, and KOLONİ's line
  says to pick another model for the Orchestrator and send your message again: in the chat's model
  picker, or on the Agents page where the Orchestrator role has a model of its own (see
  [A role's model](../models/tiers.md#a-roles-model)).
- No answer: it keeps waiting. The card closes by itself once the model answers.

A sub-agent has no such card (one whose provider fails is moved to the next model of its tier), and
a turn nobody watches is as above.

## At the limit

What happens depends on who stopped, which limit it reached, and whether it changed files.

### The Orchestrator

The Orchestrator reaches a step limit only where you set one: its role's own. It gets
no Continue card there. If its teams are still at work it waits for them, then the turn ends. Send a
message to go on.

### A sub-agent with changed files

A sub-agent that works in its own copy and has changed something stops at once. Its work is kept on a
card in the chat ("*Coder* did not finish its work: this is what it had changed"), and nobody waits
for it. While the turn runs, that card has **Continue (+25 steps)**, with the project's Continue
amount:

- **Continue** gives it that many more steps, and it goes on in its kept copy. It gets the whole
  amount, also when it stopped at its role's own limit.
- The card's other buttons decide the kept work, as on any card of changes.

If it stops again with changes, its card comes back with Continue. After the turn the card has no
Continue: ask the Orchestrator in a new message to go on with it.

### A sub-agent with nothing kept

A sub-agent with no changes of its own, such as a team's coordinator or a reviewer, waits at the app's
limit on a card under the call that opened it:

> *Reviewer* came to its limit of 25 steps before its work was done. Continue gives it 25 more to go
> on where it is; Stop here ends it, with what it did so far.

- **Continue (+25 steps)**: it goes on where it is, with that many more steps. If its role has fewer
  steps left, the card offers only those.
- **Stop here**: it ends with what it did so far. Its opener is told that you chose Stop here, and does
  not tell it to go on.

The card comes once for a job. After Continue the agent stops at the end of the steps it was given,
with no new card.

There is no card when the agent stopped at its role's own limit, when its role has no steps left, or
in the cases under [When there is no card](#when-there-is-no-card).

### Who answers the card

| Level | Who answers |
|---|---|
| **Ask before changes**, **Auto-edit files** | You. The turn waits for your answer. **When you're away** does not answer this card. |
| **Full auto** | The Orchestrator, at once: Continue or Stop here, with why. You see it under **Decided for you**. It answers once for each agent in a turn. The next time that agent reaches its limit in the turn, it gets no card and ends. |

At Full auto the card still waits for you when:

- KOLONİ is over its monthly budget;
- the Orchestrator's provider is over its limit;
- the turn is over its token limit;
- the Orchestrator runs on a CLI and **When you're away** is **Everything waits for you**: each answer
  would use a request of your plan.

## Going on by message

The Orchestrator, or a team's coordinator, may tell an agent that stopped at a step limit to go on,
with a message. This works at every level, once for each agent in a turn. The agent gets a new app
step limit, not the Continue amount. Its role's own limit still holds: it stops there.

It is refused when:

- you chose **Stop here** on the agent's card;
- the agent already had more steps in this turn: Continue on its Continue / Stop here card, or an
  earlier go on;
- the agent has no steps left under its role's own limit. A role's limit is your safety stop: only
  you give more past it, at every level, **Full auto** and work while you're away too. Press Continue on its kept
  work's card, or raise the role's limit. The Orchestrator is told "*Coder* is at its role's limit of
  12 steps; more steps are the user's to give". While you're away nothing is given, and the job's report says
  the part is left undone.

## When there is no card

These get no Continue / Stop here card. The agent stops, and the agent that opened it is told what
is left:

- the Orchestrator itself, at a limit you set (its loop guard asks: see above);
- a job of [work while you're away](../automation/overnight.md#step-limits-while-away);
- an agent answering another agent's question, or working on another agent's message, a go on
  included: the sender waits for its reply;
- an agent whose work is kept on a card with Continue;
- an agent of a team you stopped.

## Afterwards

When a sub-agent stops at a step limit, its opener is told that its part is not done. It hands what is
left to another agent, tells it to go on where it may, or says in its answer what is left undone.

On the canvas the agent's box says "Stopped at its step limit". Where
it had more, it says "Stopped after the {n} steps it was given": {n} is the job's whole count, so after
a Continue of 25 at 25 steps it reads 50.

To give it more:

- while the turn runs, **Continue** on its kept work's card;
- after the turn, ask the Orchestrator in your next message to go on with it. That is a new turn, so
  the once-a-turn go on is there again for an agent that stopped at the app's limit or at the end of
  the steps it was given;
- an agent that stopped at its role's own limit counts the steps it took before, in later turns too:
  raise the role's **At most this many steps** first, then ask the Orchestrator to go on. A raised
  limit holds from its next job;
- for work that is always big, raise **Steps an agent may take** (Settings › Limits and money › More limits): it holds every
  sub-agent.

## One job, three ways

A Reviewer has to read a large change. It needs about 35 steps. The app's limit is 25, Continue gives
25, and the Reviewer role has no limit of its own.

**In the day, at Ask before changes.** At 23 steps the Reviewer is told it has two left. At 25 it
stops, and the card asks you. **Continue** gives it 25 more; it goes on where it is and ends at about
35. **Stop here** ends it with what it found so far, and the Orchestrator's answer says what was not
reviewed.

**In the day, at Full auto.** The same card comes, and the Orchestrator answers it at once, say with
Continue. Its answer and why show under **Decided for you**. The Reviewer ends at about 35. Had it
needed more than 50, it would stop at 50 with no new card, and the Orchestrator would say what is left;
more steps are then yours to give in your next message.

**While you're away.** In a To-do task's job no card comes: the Reviewer stops at 25, and the job's
Orchestrator is told its part is not done. (In the chat you went away from, the card comes and the
Orchestrator decides it at once, as at Full auto.) It may tell the Reviewer once to go on: the Reviewer gets 25 new steps and ends at about 35.
Had it needed more than 50, it would stop again, and the job's report would say what is left undone.
The job can still count as done when you're back: open its chat to read what was left.
