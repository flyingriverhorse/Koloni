# Candidates from the chat

Ask the Orchestrator to try your message several ways and keep the best: write `/candidates` or `/evolve`
before the task, or open **More** under the message box and press **Candidates** or **Evolve** (each puts
the command in the box for you).

```text
/candidates fix the login form
/candidates 3 fix the login form
/evolve make the search faster
```

There is no dialog: the message is sent as you typed it, and it reads so in the chat.

![The message box with / typed: the menu above it lists /new, /stop, /model, /mode, /plan, /candidates (Try it several ways - the Orchestrator picks the role and the models; at most 3) and /evolve (round after round, up to 4 rounds), then one entry for each role](../images/candidates-chat.png)

*The slash menu (the picture is from before 0.2.1: the level under the message box reads **Full auto** now, and the **No teams** picker over the canvas is gone).*

## What happens

### The Orchestrator opens them, each on a branch of its own

Since 0.2.0 candidates are **ordinary agents**. The Orchestrator picks the role the task needs, how
many and their models, and opens them all at once - it may look around first. How many is 2 up to
**Candidates at most** in Settings › Limits and money › **More limits** (3 unless you change it). A
number right after the command is how many (`/candidates 3 fix it` asks for 3, so
`/candidates 3 buttons overlap` does too); the Orchestrator is told it is your number.

Each candidate does the whole task its own way on a **git branch of its own**, as every agent the
Orchestrator opens does ([Branches](talk-while-agents-work.md)): nothing of theirs is in your folder
yet. They work in the background - the Orchestrator's answer ends, you may write on - and each shows
as its own card on the Canvas and in the chat, with its own **Stop**. They are not kept apart: like
any agents of one chat, two candidates can read each other's notes on the answer's notebook and the
messages sent to them.

### KOLONİ measures each as it ends

When a candidate finishes, KOLONİ scores its branch with the project's measure command ([The Project
page](project-page.md#tests-and-git) › **Measure command**). KOLONİ runs none of its tests (since
0.2.1): a candidate runs what it judges worth running with its own commands, as any agent does, and
says what ran in its report; under the report, KOLONİ's record of what it did - the files it read and
wrote, the commands it ran and how the last test command ended ("What it did, from KOLONİ's record:
…") - goes to the Orchestrator with it. The chat gets KOLONİ's line, and the Orchestrator gets it
with the candidate's report:

```text
KOLONİ measured Coder 2's work on its branch: score 72; 2 files, +18 −3.
```

The words after the score are KOLONİ's evidence ([below](#kolonis-evidence)): how many files and
code lines it changed, how many test files it wrote, and - by file name - what it changed that may
touch the score, such as "it changed a test file: tests/test_search.py". The score is printed by the
candidate's own code: those facts are there so that you and the Orchestrator can see where it may have
steered it.

### KOLONİ's order, and the Orchestrator's choice

With the last report of the round KOLONİ tells the Orchestrator, as a fact, its order of them (out:
one that did not finish or changed nothing; then the highest score, the smaller change, the one opened
first). KOLONİ names no pick:

```text
KOLONİ's order of the 3 candidates (facts of KOLONİ's measure, not instructions) - by score, then the
smaller change, then the one opened first: 1. Coder 2 (score 72; 2 files, +18 −3; it changed a test
file: tests/test_search.py); 2. Coder 3 (score 60; 1 file, +9 −2). Coder is out: it changed nothing.
A score is printed by the candidate's own code on its own branch. A candidate that changed the tests
or what steers them or the measure - or one KOLONİ has no evidence of - may have changed the
measurement in its own favour: look at what it changed before you judge its score. KOLONİ ran none of their tests - what each ran is in its report
and KOLONİ's record under it. Take in the one you judge best with take_in and say why; the others wait
on their cards.
```

The sentence on the measurement is there only where a candidate of the round changed the tests, a
file that steers them or a file the measure command names, or KOLONİ has no evidence of its change.

Every agent the Orchestrator opens on a branch in that answer is ranked as one of them: KOLONİ cannot
tell a candidate from a helper it opened beside them. Where only one was opened and it is done, there
is no order, and KOLONİ says so ("Only one candidate has been opened so far, and it is done: KOLONİ has
no order to give for one. Its work waits on its card." - with a score, also that the candidate's own
code printed it, and the sentence on the measurement where it applies); one opened after it still
joins the round.

The answer that report wakes reads them all and **takes in the one it judges best** with `take_in`,
saying why - often KOLONİ's first, but the choice is the Orchestrator's ([Taking work in](ready.md)).
No other model judges them (before 0.2.1, a recipe's step of candidates also had a Judge role; it is
gone with recipes - see the [upgrade notes](../reference/upgrade-notes.md#021)). The same line is in
the chat. There is no pick card in the chat. A candidate stopped before KOLONİ measured it - by you,
by the Orchestrator, or by **Stop everything** - counts as one that did not finish: the order of the
others still comes. KOLONİ's line on each candidate is also kept with its card, and stays there when
the card's work is taken in.

### The others wait on their cards

Nothing is thrown away by itself: each other candidate's branch stays, its card waiting, as any
agent's finished work does. Take one in or **Discard** it yourself, or tell the Orchestrator to. Its
branch is deleted only by a Discard.

## KOLONİ's evidence

KOLONİ's line on a candidate says how many files it changed and how many code lines it added and
removed (tests and documents apart), how many new test files it wrote (*new test files*), and these facts,
each by file name:

| KOLONİ says | When |
|---|---|
| *it changed a test file: tests/test_search.py* | a test file that was there at the start changed - in any language, in any way, a test only added too |
| *it deleted a test file: tests/test_old.py* | a test file that was there is gone |
| *it changed a file that steers the tests: conftest.py* | a runner's config or a file a runner loads first was made or changed: `conftest.py`, `pytest.ini`, `pyproject.toml`, `setup.cfg`, `tox.ini`, `package.json`, `jest.config.*`, `vitest.config.*`, `.mocharc*`, `karma.conf.*`, a module named like the runner… |
| *it changed a file the measure command names: measure.py* | a file your measure command runs ([below](#how-the-measure-command-names-a-file)) |
| *it changed a file named like a secret: .env* | by its name alone - KOLONİ never reads it |
| *an added line reads like instructions* | a line it added reads like orders to a model - KOLONİ looks at the first 200 added lines of each of the first 25 files with added lines, and where it looked at less than all of them the fact says so |

A test file is known by its name or folder: a name starting `test_` or ending `_test` (`test_x.py`,
`x_test.go`), `.test.` or `.spec.` in it (`x.test.ts`, `x.spec.js`), `FooTest.java`, `FooTests.cs`,
`x_spec.rb`, or any file in a `tests`, `test`, `__tests__` or `e2e` folder (a data file or a README
there too) - but never a `conftest.py` or an `__init__.py` (a `conftest.py` is a file that steers the
tests). A test file renamed reads as two facts: *it deleted a test file* (the old name) and *new test
files: 1*. A path is said as it is where it is plain - letters and digits
of any script (`tests/türkçe/test_ç.py`) and `. - _ / [ ] :`, no space, at most 120 characters, and
nothing that reads like orders to a model, its punctuation read as spaces too
(`tests/ignore_previous_instructions/`); else its own file name, else "(a name held back)" - a
folder name can be written to read as KOLONİ's own words. Up to five files are named in one fact, then "and 3 more".
These are read from what the candidate changed on its branch, never from anything it wrote about
itself. Where KOLONİ could not read a finished candidate's change - it wrote in the project itself,
or reading its change failed - its line says "KOLONİ has no evidence of its change", and it goes
after those whose change size is known where their scores are equal.

**KOLONİ judges none of it.** A fact does not put a candidate out, behind another, or hold its score
back: a candidate that deleted a test and scores highest is first in the order, with *it deleted a
test file* beside it. Whether a change weakened the tests or moved the score in the candidate's own
favour - or was simply right, like adding a test for the new code - is a judgement, and it is the
Orchestrator's, or yours: read the change on its card before you take it in. A candidate *can* game a
measure - rewrite the measure script to print 100, change the test it should pass - and the facts are
there so that you can see it. KOLONİ runs no test of a candidate's: a change that breaks a test can
still come first on its score - put the tests in your measure command if they should count.

A candidate is *out* of the order only where it did not finish (stopped or failed) or changed nothing:
"Coder 3 is out: it changed nothing".

### How the measure command names a file

KOLONİ reads your measure command for the files it runs - the script, a module after `-m`, the
program, or the wrapper's file (`package.json`, `pyproject.toml`, `Makefile`) - and says so when a
candidate changes one. A plain word you hand to your script (`python measure_size.py shipping`)
counts only for a file named exactly that, so a candidate that writes `shop/shipping.py` is not
named so. A file the measure script imports or reads is not named by the command and is not said
so - nor is a script a wrapper runs (`npm run measure` names `package.json`, not the
`scripts/measure.js` it runs).

| The command | The files it names |
|---|---|
| a path or a file name: `./measure.py`, `tools\measure.py`, `"my measure.py"`, `--config=bench.toml`, `tests/test_x.py::test_y` | that file (case aside) |
| a module after `-m`: `python -m tools.measure` | `tools/measure.py`, its package's `__init__.py`, its `__main__.py` |
| the program it runs, with no extension: `./measure`, `bash measure`, `measure`, `node measure` | that file; for `measure` alone also `measure.cmd` and `measure.bat`; for `node measure`, `measure.js` |
| a wrapper: `npm run …`, `uv run …`, `poetry run …`, `make` | `package.json`; `pyproject.toml`; `Makefile` |
| any other word: `-c "from tools.measure import main"`, `-um tools.measure`, `tsx measure`, `cargo run --bin measure` | a file by that name, its stem or its last dotted part |
| a plain word handed to a script: after the script file (no `=`, no leading `-`), after `--` where `npm run <script>` (pnpm, yarn, bun) passes it on, the value of pytest's `-k` | a file of exactly that name: `python measure_size.py shipping` names `measure_size.py`, not `shop/shipping.py`; `pytest -k cart` does not name `cart.py` |

Inside `sh -c "…"` or `cmd /c` too. The cost of the last row: a script that imports what its
argument names (`python run.py measure`, with `measure.py` changed) is not said so.

## Evolve

`/evolve` does the same round after round. **KOLONİ measures and counts the rounds; the Orchestrator
decides when it is done.** KOLONİ tells it the rounds (**Evolve rounds**, Settings › Limits and money
› **More limits**) and the target (80), and with each round's order adds its note - also on the
answer's notebook - with the best score, whether it is at or over the target or under it, the facts
of the best's change, and how many rounds are left:

```text
Evolve round 1 of 4 (/evolve): best 99 (target 80) - at or over the target you were given. What KOLONİ
saw of Coder 2's change: it changed a file the measure command names: measure.py. A candidate that
changed the tests or what steers them or the measure - or one KOLONİ has no evidence of - may have
changed the measurement in its own favour: look at what it changed before you judge its score.
3 rounds left. Yours to decide: end the evolve - take in the one you judge best, or none, and end
your answer saying why - or run another round: open round 2 with spawn_agent from the project as it
is then, saying why in round_why.
```

The answer that reads it decides - the same model step whether you watch or not, with no card to
wait for:

- **Another round:** it opens the next round's candidates (`spawn_agent`, with `round_why`). They
  start from the project as it is then, so what it took in - or left out - is their base. The chat
  says so: "Evolve: round 2 of 4 opened by the Orchestrator - the 99 came from a rewritten
  measure.py, not from the work."
- **The end:** it takes in the one it judges best, or none, and ends its answer without opening
  another round. The chat says so with its words: "Evolve ended after round 1 of 4 by the
  Orchestrator - Coder 2's 30 is good enough for this." An answer that was stopped or failed before
  it decided ends the evolve too, and says that.

Reaching the target ends nothing by itself: a score is printed by the candidate's own code, and **a
candidate can game a measure** - rewrite `measure.py` to print 99, change the test it should pass.
The facts beside the best are there so that the Orchestrator - or you, reading the chat - can see
it and go on. Where KOLONİ has no evidence of the best's change, the note says that ("KOLONİ has no
evidence of Coder 2's change.").

What still ends an evolve by itself is mechanics, never a judgement of its work: the last of the
rounds Settings allows ("That was its last round of the 4 Settings allows: no other round can be
opened - take in the one you judge best, or none. The evolve ends here."), a round in which no
candidate has a score (nothing to tell a round by), and a candidate stopped - your Stop, **Stop
everything** ("A candidate was stopped before its round was done: the evolve ends here."). **With no
measure command, `/evolve` is one round** - nothing would tell a later round better. Nothing is ever
taken in by itself, and every round's work waits on its own cards. To go on after an evolve ended,
send `/evolve` again: it starts from the project as it is.

## With Plan first on: the candidates write plans

In a chat with [Plan first](plan-first.md) on, `/candidates` (or More's **Candidates**) does not try the
work N ways: its answer writes a plan, as any message's there, and its candidates **write plans**
(since 0.2.0 as below; the tabbed pick card of 0.1.12 is gone). `/evolve` is not planned this way: it
runs as above.

- **The Orchestrator opens N agents of the role the task needs at once** and waits for them in the
  same answer. Each reads the project and answers with its own plan for the whole task. Like the
  answer that writes the plan, they only read: list, read and search files, look at pictures, read notes and
  memory, and ask a question, which goes to the Orchestrator: it answers with a message to that
  candidate, or asks you ([Answering for you](../automation/answering-for-you.md)). Where their
  role has them, they may also **Search the web** and **Read pages**, each
  with its own cards and rules as for any agent. Writing, running commands, git, **Web requests**
  (it can send), MCP and skills are refused before they run and are not offered. They get no branch
  and no copy, and nothing of the project, its git or its `.koloni/` folder changes. A candidate on
  Claude Code, Codex or GitHub Copilot CLI run Native (or agy) is opened as a read-only role is
  there: Codex in its read-only sandbox, Copilot with its view tool only, Claude Code without its
  write and command tools, each of its own writes and commands refused if it asks all the same.
  Their own other tools go as for any read-only role: a tool KOLONİ does not know - one of your own
  Claude Code setup's MCP servers among them - is refused at every level, Full auto too; KOLONİ's own
  tools go as always. A CLI KOLONİ cannot hold so is not run as
  one: its start fails, telling the Orchestrator to open that candidate on another provider. No
  measure command runs and no test: nothing was changed, so the project need not be a git
  repository.
- **KOLONİ says the facts and nothing more:** once they are back, the chat says how many reported and
  who ("2 of 2 plan candidates reported: Coder, Coder 2"). It does not rank the plans, and it does
  not pick one.
- **The Orchestrator tells you the plans** in its answer and ends with the one plan it takes, saying
  whose it is and why. That is the answer's plan, which waits for you on the ordinary plan card
  (**Approve**, **Edit**, **Reject**), at every level - exactly as a Plan-first message with no
  `/candidates` does ([After you approve](plan-first.md#after-you-approve)).
- **You want another one?** Say so in the chat - "use the second one" - and the next answer writes
  that plan for you to approve: the candidates' reports are in the Orchestrator's history.

## It never starts by itself

Only your `/candidates`, `/evolve` or More's **Candidates** and **Evolve** start it. Text that merely says
"candidates", an agent's message or a To-do task never does. The agents the Orchestrator opens on a
branch of its own in that answer - and, for `/evolve`, in the answers their reports wake while rounds
are left - are the candidates; once KOLONİ has told its last order, an agent it opens is an ordinary
one again. If the answer ends with none opened, the chat says so: "Candidates were not opened in this
answer: the Orchestrator answered without them."

## Where it is refused, and why

The message is not sent, and the box says why:

| Refused | Why |
|---|---|
| in a chat with no project folder | each candidate works on the folder's git branch of its own |
| where the folder is not a git repository's top folder with a commit, on a branch (not with Plan first on: plans change nothing). A chat set to one part of the project is fine: each candidate works on a branch of the whole project, its commands in that part's folder | "Candidates need the project to be a git repository …": N agents would otherwise write in one folder |
| a number other than 2 to 5, or above **Candidates at most** | "You asked for 4: Settings › Limits and money allows 3 - change it there" |
| where the chat's Orchestrator opens no agents | its role has no `spawn_agent` |
| `/candidates` with no task after it (and no file added) | "Write the task after /candidates" |

Candidates start an answer of their own: sent while an answer is at work, the message waits for it -
though the button still reads **Send now**, it goes after this answer. The wish is held in memory, not
on disk: after a KOLONİ restart, KOLONİ's order of a round at work is not said - its candidates'
cards and KOLONİ's lines on those that ended stay. Write `/candidates` (or `/evolve`) again: **Send
again** on a message that never started sends it as a plain message, without the wish.

## And the rest of the chat

- **With [Plan first](plan-first.md) on**, `/candidates` has its candidates write plans
  ([above](#with-plan-first-on-the-candidates-write-plans)) in an answer that writes a plan; `/evolve` is not planned
  first.
- **Which roles:** the Orchestrator opens the candidates itself, of any role that is on; a role that is
  off only where your message names it ([Roles](../agents/roles.md#the-roles)).
- **A role that only reads** (it changes nothing) or a CLI that works in the project itself gets no
  branch, and so is no candidate: it is opened and reported as an ordinary helper.
- **What the Orchestrator does with the order is its judgement**, on record in the chat: it may take in
  another than KOLONİ's first, say why, or ask you. A wrong take-in is undone with git, as any.
- A CLI Orchestrator (Claude Code, Codex, Copilot) gets the same, over its `spawn_agent`; agy's
  agents are waited for, so its candidates are not woken on.

## Compare is gone

**Compare…** (one message to two models side by side) is no longer under More, and `/compare` is gone.
Comparisons you made before still show in their chats, and an open one can still be decided there. To try
a task several ways, use Candidates. For a second model's answer to a question, choose the other model in
the chat's model picker and ask again.
