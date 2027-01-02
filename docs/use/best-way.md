# Best way

Ask for the best way to do a job: agents do it side by side, each its own way, and the best is kept. Each try is a **way**: an agent
that does the whole task on a git branch of its own. Your project as it is now is one of the things they are compared with.

```text
/best fix the login form
/best 3 fix the login form
/best make the search faster, until it takes under a second
```

Or say it in the chat: "try this three ways and take the best". See [Say it in words](#in-words).

**When it is worth it:** for a design, a text, or any job where several ways could each be good. It takes longer and uses several times
the quota. For a job with one right answer a plain message mostly gives the same result for less. In two trials of ours, one run each,
an Excel export took 4.5 minutes with a plain message and 13 with `/best`, and a search made faster 8 and 42. The Best way's code
was a good deal shorter in the second.

## Use it

1. **Write `/best`** and the task in the message box. A number after the command is how many ways.
2. **Read what the Orchestrator will look for**, a short list in the chat. To add or change one, write it in the chat
   ([below](#what-it-looks-for)).
3. **Go on with your work.** The ways are worked on in the background, each with its own card and its own **Stop**.
4. **Read the answer.** The Orchestrator takes in the one it judges best, or none, and says why. Once one is in, it throws the others away and
   says so. Git keeps their branches, so you can ask for one back ([below](#the-others)).
5. **Say whether to go on**, where it asks. It asks before [another round](#another-round), unless you said how far to go.

![One round in the chat: KOLONİ's lines on Coder 2's and Coder 3's work with the value measured, its facts on all three ways side by side with the value before, and the Orchestrator's answer: it took in Coder 2's and threw the other two away. Under it, that search.py went into the folder, with Open and Undo](../images/best-way-chat.png)

*One round in the chat: KOLONİ's facts on the three ways, then the Orchestrator's answer, which says which one was taken, why, and
that the others were thrown away. **Undo** under it takes the work back out.*

| Limit | Default | Where to change it |
|---|---|---|
| **Ways at most** | 3 (2 to 5) | Settings › Limits and money › **Rarely needed** |
| **Rounds at most** | 4 (1 to 6) | Settings › Limits and money › **Rarely needed** |

Without a number of yours, the Orchestrator chooses how many. It also chooses the role and the models. Both limits hold: beyond them, or
beyond your own number, the next agent is refused and the Orchestrator is told which limit it is. One that ended before its work was done
may be opened again, but not one you stopped. Other work of the same message waits until the round is over, or the Orchestrator does it
itself.

## Say it in words { #in-words }

You do not need the command. The Orchestrator reads what you ask for, in any language, and decides; KOLONİ looks for no fixed words.

| You write, for example | What happens |
|---|---|
| "Try this three ways and take the best" | Three ways are started |
| "Keep at it until it is fast enough" | The same, and it goes on to another round without asking |
| Nothing of the kind, but several ways would clearly help | It is told to ask you once, such as "Shall I try it two ways?", and to start only on your yes |
| "In this chat, try several ways without asking when it helps" | That is your yes for this chat: it starts them itself where the way is not clear. Another chat asks again |
| A small job, or one with a clear way | No question. It is just done |

It is the same as the command, held to the same numbers in Settings. The chat says "Best way started by the Orchestrator", and what it
looks for. One is open at a time. If the Orchestrator starts another while a round waits for its word, the first ends there. All that start in the work on one message
share its **Rounds at most**: a long list of jobs has no more rounds than one job. Your next message starts anew.

- **It costs about as many times the quota as there are ways**, and that does not come back. KOLONİ does not check that you
  asked: a model may misread you. **Stop** on a card ends that one.
- **Only the work on a message of yours starts it**, or the work of a plan you approved, also in the answers its agents' reports
  start: a later job of a long list can have its own ways while a round is left. A sub-agent and a To-do task's work do not.
- **With Plan first on**, words start nothing before you approve the plan. For several plans, write `/best`
  ([below](#with-plan-first-on-the-ways-are-plans)).
- **With [Spec and plan](plan-first.md#spec-and-plan) on**, the design comes first, with `/best` too: the ways are opened in the work you approved.

## What the ways are judged by { #what-it-looks-for }

The Orchestrator writes two to four things it will look for, from your message, and the chat says them before the work begins:

> Best way started by the Orchestrator. It looks for: 1. "tags can be added and removed"; 2. "the page loads as fast as before".
> Write here to add or change one.

- **Each agent is given the list.** Its report says for each what it did and how it checked it, or that it did not.
- **You can change it while they work.** Write "it must work on a phone too". The chat says "What it looks for now: …", and the
  agents still at work are told. One that is done is not told, but is judged by the new list too.
- **The answer ends with a small table:** a row for each thing, a column for the project before, and one for each way. Where nobody
  looked, it says so.
- **A number you want reached is one of them.** Say it in your message, such as "until it takes under a second". KOLONİ sets no
  target of its own.

Whether each holds is the Orchestrator's judgement, and it can be wrong.

### What KOLONİ measures { #what-is-measured }

Where a number tells which way is better for what you asked, such as a time or a size, the Orchestrator says what to measure and by
which command. The chat names it with the list: `KOLONİ measures the project as it was and each way: "Search time".` The command stands on the
record of each run.

- **KOLONİ runs the command, not the agents:** on your project as it was before the ways, then on each way's branch, one after the
  other, so that they do not slow each other. It begins once the first way has reported. Before each round the project is measured anew.
- **The value is the last line the command printed**, as it is and in quotes: "1.8 s". KOLONİ does not reckon with it and ranks
  nothing by it.
- **To measure something else**, say so in your message or while they work: "measure it with `npm run bench`".
- **Most jobs have nothing to measure**, such as a text or a page's looks. Then the list alone decides.
- **The command is the Orchestrator's**, so it is held to the chat's permission level as any command of an agent's is. It runs a way's
  own code on your computer, outside the CLI's sandbox in Native too, so [the judge](permissions.md#full-autos-judge), where it is on,
  looks at every run first. If the judge cannot look, the command does not run on a way whose agent is Native, and runs on any other.
- **A run may take an hour**, or as long as your own **Longest command** in Settings says.
- **"Not measured"** and why stands where it was refused, failed or took too long. A way that ended before you changed what is measured
  says that too.

## What happens

1. **The Orchestrator opens them all at once.** Nothing of theirs is in your folder yet. They are not kept apart: like any agents of a
   chat, one can read another's notes.
2. **KOLONİ looks at each one as it ends**, on its branch. The chat says:
   `KOLONİ looked at Coder 2's work on its branch: "Search time": "0.2 s"; 2 files, +18 −3.`
   The Orchestrator then decides [whether to wait for the rest](#not-waiting), and says which.
3. **KOLONİ puts them side by side** when none is at work any more:
   `Best way: round 1, two ways tried. "Search time": "1.8 s" before; Coder "0.9 s", Coder 2 "0.2 s".`
   Then it says what each one changed, as they were opened. It puts none before another. A way is out only where it did not
   finish. One that changed no file is said to have: what you asked for may be an answer, and the Orchestrator then says which is best.
4. **The Orchestrator chooses.** It takes in the one it judges best, or none, and says why.
   On the [Canvas](chat-and-canvas.md#the-map-of-the-steps) the ways of a round stand side by side in one frame: what was measured of
   each, how many of the things looked for hold, and why the one was taken. A wrong choice is taken back as [any work is](workspace.md#once-it-is-in).
   The Canvas stays on them when you write something else meanwhile. What you write while they work is [drawn with them](talk-while-agents-work.md#into-the-work);
   work of another topic is under **Recent**. Once the Best way is over, the Canvas goes to that
   where it is still at work or waits for you, and otherwise stays on the ways until your next message.
5. **It throws the others away** once one is in, also those of an earlier round, and says which
   ([what stays, and how to get one back](#the-others)).
6. **What came out stays in [Memory](../memory.md#who-writes-what).** The Orchestrator writes one sentence on what was tried and what came out, with
   what was measured, and the next chats are given it. The chat says
   **Learned: …**, with **Undo**. Where there is nothing worth keeping, it keeps nothing. The agents write nothing into Memory
   themselves, so the same thing is not kept twice: each ends its report with what it learned, and the Orchestrator keeps what the next
   agent needs.

![A round on the canvas: under the step it belongs to a dashed frame, Best way · round 1, with the search time before, 6.69 s; in it a box for each way with what way it is, its value and what it changed, 0.16 s and 0.06 s; the one with 0.16 s was taken, has a green edge and says why; the next step stands below](../images/best-way-canvas.png)

*Another round, on the canvas. The number alone does not decide: the slower one was taken here, as it is shorter and simpler, and the
other is ahead only where several searches run in one go.*

KOLONİ runs none of their tests. An agent runs what it judges worth running, and its report says what ran.

### When one is good enough already { #not-waiting }

Each time a way ends while others still work, the Orchestrator reads its report and what KOLONİ measured, and who is still at work and for how
long. Then it decides:

- **It stops the rest** where what you asked for can be checked and this way already meets it, such as "until it takes under a second".
  The chat says so for each: `The Orchestrator stopped Coder 2 (at work for 6 minutes): what it had done so far is kept.` Then
  the round goes on as any: the facts, and the Orchestrator's choice.
- **It waits** where it is a matter of taste, such as a poster or a letter, or where you want to see them all.

To have all of them, say so with the task: "wait for all three". You can also end it yourself: "Coder's is good enough, stop the others". A way
that was stopped keeps its branch, also where the Orchestrator throws it away with the others: ask for it back, or for its agent to go on.

KOLONİ has no rule for it and no setting: the Orchestrator judges, and it can be wrong. Each such decision is one short answer of its
model. None is needed for the last way: the choice comes then.

### The ways that were not taken { #the-others }

- **To get one back**, say so in the chat: "bring Coder 2's work back", and which round's where two had one. Git kept its branch,
  so its card waits for you again with the work as it was. If something in it should change, say that too: its agent goes on with
  it, and a card waits when it is done. A question about it changes nothing: the work stays thrown away.
- **To keep them all**, say it with the task: "I want to compare them myself". They wait on their cards, and you put one in or
  throw it away.
- **Some stay on their cards anyway:** all of them where none was taken, one that another round needs, one that you, a limit or
  an error stopped before its end, and one that changes files that steer agents or holds something only you decide. Once another way is in, the card of one that
  finished says so first, and that you can throw it away. The card of one that never finished does not.
- **Throw it away** on a card deletes the branch too. What the Orchestrator throws away keeps its branch.
  Either way, files git ignores in the way's copy go with it, such as a built output or a trained model.

The Orchestrator is told to throw them away; KOLONİ itself throws none away. The Canvas and the chat go on showing what was measured of
each, and the Canvas says of one not taken that it still waits on its card.

## Another round { #another-round }

After each round the Orchestrator looks at the best one as you would: what is weak in it, what the other way did better, what a Tester
or a Reviewer found. It opens another round only where that would make the work clearly better. A small thing it mends itself, or
tells you.

- **You said how far to go**, such as "until it is good enough" or "until it takes under a second": it goes on without asking, and stops there.
- **You did not:** it asks you briefly first. Without an answer it decides itself after 5 minutes, or waits, if you
  [set that](../automation/answering-for-you.md#when-you-are-not-at-the-screen).

The new round starts from your project as it is then, with the best way in it if it was taken. What it looks for and what is measured
stay the same, and "before" is your project measured again, with all that is in it by then. The chat says why: "Best way: round 2 of 4 opened by the
Orchestrator - Coder 2 is fast, but it lost the filter." Or it ends: "Best way ended after round 1 of 4." The answer above that
line says why.

No value ends it by itself. These end it without a decision: the last round Settings allows, a round in which none finished,
**Stop everything**, and an answer that was stopped or failed. To go on, send `/best` again. If the Orchestrator asks at the end of an answer
instead, that Best way is over: your yes starts a new one.

??? note "Helpers, one way alone and a stopped one"

    - Your project is measured as it was when the first way's branch began, on a branch of its own that goes afterwards. Your changes
      that were not committed then are in it.
    - Every agent the Orchestrator opens on a branch in that answer is one of the ways, also a helper. One that looks at the
      work is none, whenever it is opened: a Tester, a Reviewer, a Security reviewer, or a role of yours in the category **Check** that cannot write
      files. It opens no round and is not measured.
    - After a round, only an agent the Orchestrator opens for another round opens one. One it opens to mend what it took in is an ordinary
      agent: no round, and not measured. The round waits for such agents, and for a command the Orchestrator left running, such as
      your tests: it ends once they are done and no other round was opened.
    - Where only one was opened and is done, one opened later in that answer still joins the round. If none does, the round ends with that
      one, compared with your project alone.
    - One the Orchestrator sends on with a message is looked at again when it is done, and what was measured of it before no longer counts -
      unless it changed nothing, as when it was only asked something: then its card stays as it was, also where it clashes with what is in
      your project. Where its folder held changes not committed yet, such as a file you corrected there, a new card has them. While the
      round goes on, the round waits for it. After it, its card and the Canvas show the new value, and the round's line is not said again.
      If your message sent it on, another agent opened in the same answer is not one of the ways.
    - One stopped before its end counts as one that did not finish. The facts on the others still come, and another round may follow. After **Stop everything** it ends.
    - A role that only reads, or a CLI that works in the project itself, gets no branch and is not one of the ways.
    - After the last round, an agent the Orchestrator opens is an ordinary one again.
    - No sentence for Memory is asked for after **Stop everything**, or for plans.
    - KOLONİ's line on each way stays with its card.
    - One that changed no file is not measured. Where none did, KOLONİ's line says so: "Not measured: no way changed a file."
    - "Not measured" says why: the command printed nothing or something that reads like instructions, failed, did not end in
      time, could not be started, was stopped, needs the web while web access is off, was refused by KOLONİ's judge as risky, or could not be
      looked at by it.

## KOLONİ's evidence { #kolonis-evidence }

**A way can change what is measured.** The command runs on the way's own branch: an agent could rewrite `bench.py` to print less, or
change the test it should pass. So KOLONİ says beside the value what it changed:

| KOLONİ says | When |
|---|---|
| *2 files, +18 −3* | The files it changed, and the code lines added and removed, without tests and documents. Where it changed only those, the lines of all of them |
| *new test files: 1* | It wrote a test file |
| *it changed a test file: …* | A test file that was there changed in any way |
| *it deleted a test file: …* | A test file that was there is gone |
| *it changed a file that steers the tests: …* | A runner's settings, or a file a runner loads first, such as `conftest.py`, `pyproject.toml` or `package.json` |
| *it changed a file named like a secret: …* | By its name alone. KOLONİ never reads it |
| *an added line reads like instructions* | A line it added reads like orders to a model |
| *KOLONİ has no evidence of its change* | KOLONİ could not read what it changed |

**KOLONİ judges none of it.** A fact puts no way out or behind another. A changed test can be right, or can be a trick. Read the
change on its card, with **Look at it**, before you put it in.

??? note "What counts as a test file, and how names are said"

    - Files that steer the tests: `conftest.py`, `pytest.ini`, `pyproject.toml`, `setup.cfg`, `tox.ini`, `package.json`, `jest.config.*`,
      `vitest.config.*`, `.mocharc*`, `karma.conf.*`, a module named like the runner, and the like.
    - A test file is known by its name or folder: `test_x.py`, `x_test.go`, `x.test.ts`, `x.spec.js`, `FooTest.java`, `FooTests.cs`, `x_spec.rb`,
      or any file in a `tests`, `test`, `__tests__` or `e2e` folder. A `conftest.py` is a file that steers the tests, and an
      `__init__.py` is neither.
    - A renamed test file reads as two facts: one deleted, one new.
    - Up to five files are named in one fact, then "and 3 more". A path with unusual characters, over 120 characters or that reads like orders
      is cut to its file name, or said as "(a name held back)".
    - For lines that read like instructions, KOLONİ looks at the first 200 added lines of each of the first 25 files. Where that is
      not all, it says so.

## With Plan first on: the ways are plans { #with-plan-first-on-the-ways-are-plans }

In a chat with [Plan first](plan-first.md) on, the agents of `/best` write **plans** for the task, not the work.

1. The chat says [what the Orchestrator looks for](#what-it-looks-for). It opens them, and each reads the project and answers with
   its own plan, which says how each of these is met.
2. The chat says who reported: "2 of 2 plans reported: Coder, Coder 2". KOLONİ does not rank plans.
3. The Orchestrator tells you the plans and takes one, saying why. That one waits on the usual plan card: **Approve**, **Edit** or
   **Reject**, or [your yes in the chat](plan-first.md#approve-in-words).
4. To have another one, say so in the chat, such as "use the second one". The one you ask for is then on the card, where it waits.
   If it is the one on the card already, that is taken as your yes: the work starts, and the chat says so.

Nothing is changed or measured meanwhile, so the project need not be a git repository. There is one round of plans.

??? note "What an agent that writes a plan may do"

    - It may list, read and search files, look at pictures, read notes, memory and To-do, and ask a question, which goes to the Orchestrator. Where its
      role has them, it may also use **Search the web** and **Read pages**.
    - Writing, commands, git, **Web requests**, MCP and a skill's scripts are refused and not offered. A skill
      itself it may read.
    - On Claude Code, Codex or Copilot run Native, or on agy, it is opened as a read-only role is. A tool KOLONİ does not know, such as an MCP server
      of your own Claude Code setup, is refused at every level.
    - A CLI that KOLONİ cannot hold to reading is not started. The Orchestrator is told to use another provider.

## When it does not start

Your `/best` or [your own words](#in-words) start it. An agent's message or a To-do task never does. If the
Orchestrator opened none, the chat says "Best way did not begin", also where it opened only agents that look at the work.

A command's message is not sent, and the box says why, where the table says so. Asked for in words, the Orchestrator is told the
same and tells you.

| Where | Why |
|---|---|
| The chat has no project folder, or the folder is not a git repository's top folder with a commit, on a branch | Git keeps the ways apart, each on a branch of its own. Where the folder has no git at all, press **Make this a git repository** on [the Project page](project-page.md#tests-and-git). Plans (above) do not need git |
| git did not answer in time | Your computer is busy: send it again |
| You asked for fewer than 2, more than 5 or more than **Ways at most** | "You asked for 4: Settings › Limits and money allows 3 - change it there" |
| The chat's Orchestrator opens no agents | **Open sub-agents** is not ticked on its role, or is off on the [Tools page](../tools/built-in.md#the-switches) |
| The agents could change nothing | **Write files**, **Edit files** and **Run commands** are all off on the Tools page |
| No task and no file follows the command | "Write the task after /best" |

- **While an answer is at work**, the message waits for it, though the button says **Send now**.
- **After a restart of KOLONİ** what KOLONİ saw of a round at work is not said. The cards stay. Write the command again: **Send again** on a message that never
  started sends it as a plain message.
- **In a chat set to one part of the project**, each agent works on a branch of the whole project and runs its commands in that part.
- **A role that is switched off** is used only in a chat where you named it ([Roles](../agents/roles.md#the-roles)).
- **An Orchestrator on agy that only reads** waits for its agents in the same answer.

## Candidates and Evolve are Best way now { #candidates-and-evolve }

`/candidates` and `/evolve` are gone, with their buttons and the project's **Measure command**: use `/best`. For what `/evolve` did, say
how far to go in your message. There is no score from 0 to 100 any more: you see what was measured, as it was printed.

## Compare is gone { #compare-is-gone }

**Compare…** and `/compare` are gone. Comparisons you made before still show in their chats, as two ordinary answers. Work of a side
you had not decided waits on that side's own card: put it in or throw it away there. For a second model's answer to a question, choose that model in the chat's model picker and ask again.
