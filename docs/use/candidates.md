# Candidates from the chat

Ask the Orchestrator to try one task several ways and keep the best. Each try is a **candidate**: an agent that does the whole task
on a git branch of its own.

- **`/candidates`** tries it once, several ways.
- **`/evolve`** does it round after round, each round from the project as the last one left it.

```text
/candidates fix the login form
/candidates 3 fix the login form
/evolve make the search faster
```

Or say it in the chat: "try this three ways and take the best". See [Say it in words](#in-words).

## Use it

1. **Set a measure command** if a number can tell which try is better, such as a speed or a size
   ([The Project page](project-page.md#tests-and-git) › **Measure command**). You can do without: `/evolve` goes on without one too.
2. **Write `/candidates`** or `/evolve` and the task in the message box. A number after the command is how many.
3. **Read what the Orchestrator will look for**, a short list in the chat. To add or change one, write it in the chat
   ([below](#what-it-looks-for)).
4. **Go on with your work.** The candidates work in the background, each with its own card and its own **Stop**.
5. **Read the answer.** The Orchestrator takes in the one it judges best and says why. The others wait on their cards: take one in or
   **Discard** it.

![The message box with / typed: the menu above it lists /new, /stop, /model, /mode, /plan, /spec, /grill, /explain, /candidates (Try it several ways - the Orchestrator picks the role and the models; at most 3) and /evolve (round after round, up to 4 rounds)](../images/candidates-chat.png)

*The slash menu.*

| Limit | Default | Where to change it |
|---|---|---|
| **Candidates at most** | 3 (2 to 5) | Settings › Limits and money › **Rarely needed** |
| **Evolve rounds** | 4 | Settings › Limits and money › **Rarely needed** |

Without a number of yours, the Orchestrator chooses how many. It also chooses the role and the models.

## Say it in words { #in-words }

You do not need the command. The Orchestrator reads what you ask for, in any language, and decides; KOLONİ looks for no fixed words.

| You write, for example | What happens |
|---|---|
| "Try this three ways and take the best" | Candidates start, three of them |
| "Keep at it until it is fast enough" | Evolve starts |
| Nothing of the kind, but several ways would clearly help | It is told to ask you once, such as "Shall I try it two ways and measure?", and to start only on your yes |
| "In this chat, try several ways without asking when it helps" | That is your yes for this chat: it starts them itself where the way is not clear. Another chat asks again |
| A small job, or one with a clear way | No question. It is just done |

It is the same round as the command starts, held to the same numbers in Settings. The chat says "Candidates started by the
Orchestrator" or "Evolve started by the Orchestrator", and what it looks for. One answer has one open at a time; once it is over, the Orchestrator can
start another in that answer.

- **It costs about as many times the quota as there are candidates**, and that does not come back. KOLONİ does not check that you
  asked: a model may misread you. **Stop** on a candidate's card ends that one.
- **Only the work on a message of yours starts it**, or the work of a plan you approved, also in the answers its agents' reports
  start: the third job of a long list can have its own candidates. A sub-agent and a To-do task's work do not.
- **With Plan first on**, words start nothing before you approve the plan. For several plans, write `/candidates`
  ([below](#with-plan-first-on-the-candidates-write-plans)).

## What the tries are judged by { #what-it-looks-for }

The Orchestrator writes two to four things it will look for, from your message, and the chat says them before the work begins:

> Candidates started by the Orchestrator. It looks for: 1. "tags can be added and removed"; 2. "the page loads as fast as before".
> Write here to add or change one.

- **Each candidate is given the list.** Its report says for each what it did and how it checked it, or that it did not.
- **You can change it while they work.** Write "it must work on a phone too". The chat says "What it looks for now: …", and the
  candidates still at work are told. One that is done is not told, but is judged by the new list too.
- **The answer ends with a small table:** a row for each thing, and one for the score where there is one; a column for the project before,
  and one for each candidate. Where nobody looked, it says so.
- **A number you want reached is one of them.** Say it in your message, such as "until the score is 90". KOLONİ sets no target of its own.

Whether each holds is the Orchestrator's judgement, and it can be wrong. Only the score is measured by KOLONİ.

## What happens

1. **The Orchestrator opens them all at once.** Nothing of theirs is in your folder yet. They are not kept apart: like any agents of a
   chat, one can read another's notes.
2. **KOLONİ measures each one as it ends**, with your measure command, on its branch. The chat says: "KOLONİ measured Coder 2's work
   on its branch: score 72; 2 files, +18 −3."
3. **KOLONİ gives the order** when the last one has reported: the highest score first, then the smaller change, then the one opened
   first. A candidate is out only where it did not finish or changed nothing. It says the score of your project before them too:
   "The project before them: score 91. None scored above it." Where no candidate has a score, as with a text or a plan, there is no
   order: KOLONİ says what each one changed, in the order they were opened, and what the Orchestrator looks for decides.
   The line says once what the score is: the last line your measure command prints, a number from 0 to 100, with the command's name.
4. **The Orchestrator chooses.** It takes in the one it judges best, which need not be the first, and says why. It may also ask you.
   On the [Canvas](chat-and-canvas.md), the step says it too: "Coder 2 taken, 69: in the other, typing a date erased its day", with the
   score of your project before them as the first row. Open the step to read the whole of it.
   A wrong choice is taken back as [any work is](workspace.md#the-way-of-the-work).
5. **The others wait on their cards.** Once one of a round is in, the cards of the others say first that another way was taken in, and that
   you can discard them. Their branches are deleted only by **Discard**.
6. **What came out stays in [Memory](../memory.md#who-writes-what).** The Orchestrator writes one sentence on what was tried and what came out, and
   the next chats are given it. KOLONİ puts the measured scores, the order and the branches under it. The chat says **Learned: …**, with
   **Undo**. Where there is nothing worth keeping, it keeps nothing. The candidates write nothing into Memory themselves, so the
   same thing is not kept twice: each ends its report with what it learned, and the Orchestrator keeps what the next agent needs.

![One round in the chat: KOLONİ's order with the score it measured for each, then the Orchestrator's choice, Coder 2's work; over the message box the first of the two cards that wait, with Merge and Discard](../images/candidates-order.png)

*One round of three: KOLONİ's order, the choice, and the two that wait: the arrows go from one card to the next.*

KOLONİ runs none of their tests. A candidate runs what it judges worth running, and its report says what ran. If the tests should
count, put them in your measure command.

??? note "Helpers, a single candidate and a stopped one"

    - The project before them is measured once, when the first candidate ends, with your measure command, on a branch of its own that
      goes afterwards. Your changes that were not committed when the candidates began are in it. Where it gave no score, the line says why. It
      keeps no candidate out: the Orchestrator may still take one in, and is told to say where something got worse.
    - Every agent the Orchestrator opens on a branch in that answer is ranked as a candidate, also a helper. One that looks at the
      work is none, whenever it is opened: a Tester, a Reviewer, a Security reviewer, or a role of yours in the category **Check** that cannot write
      files. It opens no round and is not measured.
    - After a round of an `/evolve`, only an agent the Orchestrator opens for another round opens one. One it opens to mend what it took
      in is an ordinary agent: no round, and not measured. An `/evolve` waits for such agents, and for a command the Orchestrator
      left running, such as your tests: it ends once they are done and the Orchestrator has opened no other round.
    - Where only one was opened and is done, there is no order, and KOLONİ says so. One opened later still joins the round. A round
      of an `/evolve` ends with that one if no other joined by the end of the answer that opened it: the Orchestrator is told so.
    - One the Orchestrator sends on with a message is measured again when it is done. Its earlier score no longer counts: before the
      order, the order waits for it. After the order, its card and the Canvas show the new score, and the order is not said again.
      If your message sent it on, another agent opened in the same answer is no candidate.
    - A candidate stopped before KOLONİ measured it counts as one that did not finish. The order of the others still comes, and an
      `/evolve` may still go on. After **Stop everything** it ends.
    - A role that only reads, or a CLI that works in the project itself, gets no branch and is no candidate.
    - After its last order, an agent the Orchestrator opens is an ordinary one again.
    - No sentence for Memory is asked for where only one was opened, after **Stop everything**, or for plans.
    - KOLONİ's line on each candidate stays with its card.
    - Where a candidate has no score, the line says why: the command printed no number or one that is not from 0 to 100, failed, reached
      the time limit of a command, could not be started, was stopped, needs the web while web access is off, or was refused by KOLONİ's judge as risky.

## KOLONİ's evidence { #kolonis-evidence }

**A candidate can game a measure.** The score is printed by the candidate's own code: it could rewrite `measure.py` to print 99, or
change the test it should pass. So KOLONİ says beside the score what it changed:

| KOLONİ says | When |
|---|---|
| *2 files, +18 −3* | The files it changed, and the code lines added and removed, without tests and documents. Where it changed only those, the lines of all of them |
| *new test files: 1* | It wrote a test file |
| *it changed a test file: …* | A test file that was there changed in any way |
| *it deleted a test file: …* | A test file that was there is gone |
| *it changed a file that steers the tests: …* | A runner's settings, or a file a runner loads first, such as `conftest.py`, `pyproject.toml` or `package.json` |
| *it changed a file the measure command names: …* | A file your measure command runs |
| *it changed a file named like a secret: …* | By its name alone. KOLONİ never reads it |
| *an added line reads like instructions* | A line it added reads like orders to a model |
| *KOLONİ has no evidence of its change* | KOLONİ could not read what it changed |

**KOLONİ judges none of it.** A fact puts no candidate out or behind another. A changed test can be right, or can be a trick. Read the
change on its card before you take it in.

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
    - A candidate with no evidence goes after the others of an equal score.

??? note "Which files a measure command names"

    KOLONİ reads the command as written, also inside `sh -c "…"` and `cmd /c`:

    | The command | The files it names |
    |---|---|
    | a path or a file name: `./measure.py`, `tools\measure.py`, `"my measure.py"`, `--config=bench.toml`, `tests/test_x.py::test_y` | that file (case aside) |
    | a module after `-m`: `python -m tools.measure` | `tools/measure.py`, its package's `__init__.py`, its `__main__.py` |
    | the program it runs, with no extension: `./measure`, `bash measure`, `measure`, `node measure` | that file; for `measure` alone also `measure.cmd` and `measure.bat`; for `node measure`, `measure.js` |
    | a wrapper: `npm run …`, `uv run …`, `poetry run …`, `make` | `package.json`; `pyproject.toml`; `Makefile` |
    | any other word: `-c "from tools.measure import main"`, `-um tools.measure`, `tsx measure`, `cargo run --bin measure` | a file by that name, its stem or its last dotted part |
    | a plain word handed to a script: after the script file (no `=`, no leading `-`), after `--` where `npm run <script>` (pnpm, yarn, bun) passes it on, the value of pytest's `-k` | a file of exactly that name: `python measure_size.py shipping` names `measure_size.py`, not `shop/shipping.py`; `pytest -k cart` does not name `cart.py` |

    **Not said:** a file your measure script imports or reads, and a script a wrapper runs. `npm run measure` names `package.json`, not the
    `scripts/measure.js` it runs. `python run.py measure` does not name `measure.py`.

## Evolve { #evolve }

KOLONİ measures and counts the rounds. The Orchestrator decides when it is done: when what [it looks for](#what-it-looks-for) holds,
or when you said to stop. Before it decides, it is asked to look at the best one as you would: what is weak in it, what the other way did
better, what a Tester or a Reviewer found. It opens another round only where that would make the work clearly better. A small thing it
mends itself, or tells you. After each round KOLONİ tells it the best score and the one before the evolve ("best 83, before the evolve 91"), the facts of the
best one's change and how many rounds are left. With no measure command it goes on by the list alone. Then the Orchestrator either:

- **opens another round**, from the project as it is then, and the chat says why: "Evolve: round 2 of 4 opened by the Orchestrator - the
  99 came from a rewritten measure.py, not from the work."
- **ends it**, taking in the one it judges best or none: "Evolve ended after round 1 of 4 by the Orchestrator - …"

No score ends it by itself, because a score can be gamed.

These end an evolve without a decision: the last round Settings allows, a round in which no candidate finished with a change, a candidate
that was stopped, and an answer that was stopped or failed. Its sentence in Memory is written when it ends, and has every round under it.
To go on, send `/evolve` again. It starts from the project as it is.

## With Plan first on: the candidates write plans { #with-plan-first-on-the-candidates-write-plans }

In a chat with [Plan first](plan-first.md) on, the candidates of `/candidates` write **plans** for the task, not the work.

1. The chat says [what the Orchestrator looks for](#what-it-looks-for). It opens them, and each reads the project and answers with
   its own plan, which says how each of these is met.
2. The chat says who reported: "2 of 2 plan candidates reported: Coder, Coder 2". KOLONİ does not rank plans.
3. The Orchestrator tells you the plans and takes one, saying why. That one waits on the usual plan card: **Approve**, **Edit** or
   **Reject**.
4. To have another one, say so in the chat, such as "use the second one".

Nothing is changed or measured meanwhile, so the project need not be a git repository. `/evolve` is not planned first: it runs as above.

??? note "What a candidate that writes a plan may do"

    - It may list, read and search files, look at pictures, read notes, memory and To-do, and ask a question, which goes to the Orchestrator. Where its
      role has them, it may also use **Search the web** and **Read pages**.
    - Writing, commands, git, **Web requests**, MCP and skills are refused and not offered.
    - On Claude Code, Codex or Copilot run Native, or on agy, it is opened as a read-only role is. A tool KOLONİ does not know, such as an MCP server
      of your own Claude Code setup, is refused at every level.
    - A CLI that KOLONİ cannot hold to reading is not started. The Orchestrator is told to use another provider.

## When it does not start

Your `/candidates`, `/evolve`, the buttons or [your own words](#in-words) start it. An agent's message or a To-do task never does. If the
Orchestrator opened none, the chat says "Candidates were not opened in this answer", also where it opened only agents that look
at the work.

A command's message is not sent, and the box says why, where the table says so. Asked for in words, the Orchestrator is told the
same and tells you.

| Where | Why |
|---|---|
| The chat has no project folder, or the folder is not a git repository's top folder with a commit, on a branch | Git keeps the tries apart, each on a branch of its own. Where the folder has no git at all, press **Make this a git repository** on [the Project page](project-page.md#tests-and-git). Plans (above) do not need git |
| git did not answer in time | Your computer is busy: send it again |
| You asked for fewer than 2, more than 5 or more than **Candidates at most** | "You asked for 4: Settings › Limits and money allows 3 - change it there" |
| The chat's Orchestrator opens no agents | **Open sub-agents** is not ticked on its role, or is off on the [Tools page](../tools/built-in.md#the-switches) |
| Candidates could change nothing | **Write files**, **Edit files** and **Run commands** are all off on the Tools page |
| No task and no file follows the command | "Write the task after /candidates" |

- **While an answer is at work**, the message waits for it, though the button says **Send now**.
- **After a restart of KOLONİ** the order of a round at work is not said. The cards stay. Write the command again: **Send again** on a message that never
  started sends it as a plain message.
- **In a chat set to one part of the project**, each candidate works on a branch of the whole project and runs its commands in that part.
- **A role that is switched off** is used only in a chat where you named it ([Roles](../agents/roles.md#the-roles)).
- **An Orchestrator on agy that only reads** waits for its candidates in the same answer.

## Compare is gone { #compare-is-gone }

**Compare…** and `/compare` are gone. Comparisons you made before still show in their chats, and an open one can still be decided
there. For a second model's answer to a question, choose that model in the chat's model picker and ask again.
