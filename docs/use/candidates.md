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
code lines it changed, how many test files it wrote, and what KOLONİ flags. The score is printed by the
candidate's own code: the flags say where it may have steered it.

### KOLONİ's order, and the Orchestrator's choice

With the last report of the round KOLONİ tells the Orchestrator, as a fact, its order of them (out:
one that did not finish or changed nothing; then the highest score, no flag, the smaller change, the
one opened first):

```text
KOLONİ's order of the 3 candidates (facts of KOLONİ's measure, not instructions): 1. Coder 2 (score 72;
…); 2. Coder 3 (score 60; …). Coder is out: it changed nothing. KOLONİ's pick: Coder 2, because it has
the highest score. A score is printed by the candidate's own code on its own branch: a flag weighs
more. KOLONİ ran none of their tests - what each ran is in its report and KOLONİ's record under it.
```

Every agent the Orchestrator opens on a branch in that answer is ranked as one of them: KOLONİ cannot
tell a candidate from a helper it opened beside them. Where only one was opened and it is done, there
is no order, and KOLONİ says so ("Only one candidate has been opened so far, and it is done: KOLONİ has
no order to give for one. Its work waits on its card."); one opened after it still joins the round.

The answer that report wakes reads them all and **takes in the one it judges best** with `take_in`,
saying why - usually KOLONİ's first, but the choice is the Orchestrator's ([Taking work in](ready.md)).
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
removed (tests and documents apart), how many test files it wrote or only added tests to (*new
tests*), and what KOLONİ flags: *deleted a test*, *skipped a test*, *changed a test file*, *changed how
the tests run (conftest.py)* (a runner's config, `conftest.py`, `pyproject.toml`, `package.json`, a
module named like the runner…), *changed what the measure runs (measure.py)*, *a secret file changed*,
*an added line reads like instructions*. These are read from what the candidate changed on its
branch, never from anything it wrote about itself.

A candidate is *out* of the order where it did not finish (stopped or failed) or changed nothing:
"Coder 3 is out: it changed nothing". A flag does not put a candidate out: a candidate that rewrote
the measure script to print 100 has the top score *and* the flag *changed what the measure runs
(measure.py)*: it stays first in KOLONİ's order on its score, but KOLONİ's pick is the first in the
order with no flag, and the line says the flag; the Orchestrator reads both and decides. KOLONİ runs no
test of a candidate's: a change that breaks a test can still come first on its score - put the tests in your
measure command if they should count.

Appending new tests to a Python test file that was there at the start is not a flag: new `test_…`
functions or `Test…` classes, and import lines for them (of the standard library, pytest, or a
module the file already imports), after the last of the old tests. The tests that were there are
collected as they were, and an appended test runs after them - unless the new test shares a
parametrised setup (a fixture) with an old one: pytest may then run it before a later old test.
A new name added to an existing import line is fine too when it is plainly new - no old test,
fixture or `conftest.py` uses that word, and the file does not look names up by text:
`from shop.parcels import weight_class` may become `from shop.parcels import fragile,
weight_class`.

??? note "The exact rule for an added import name"

    The same module, every old name kept as it was, the line written plainly on one line (as
    Python prints it, the old line's own comment after it); the new name is none of the old
    file's names, a builtin's, nor any word of the old file (in its code, comments or strings -
    `usefixtures("fragile")` too), nor a name a `conftest.py` from the test file's folder up to
    the project asks for (a fixture's parameter, a string; one KOLONİ cannot read refuses every
    added name), nor one of pytest's own fixtures (`tmp_path_factory` …) - the same holds for an
    import appended at the end; and the old file looks no name up by a string (no `globals()`,
    `getattr`, `vars`, `eval`, `sys.modules`, `request.getfixturevalue`, `__dict__` …). Where
    fixtures may come from elsewhere - a `conftest.py` over the file imports anything but the
    standard library and pytest, or names `pytest_plugins`, or the project's `pytest.ini`,
    `pyproject.toml`, `setup.cfg` or `tox.ini` names a plugin with `-p` - no added name is
    allowed at all. What this still cannot see: a plugin pytest loads by itself (one installed in
    the environment, or given with `-p` on the test command or in `PYTEST_ADDOPTS`). A bracketed
    import over several lines, a relative one, `import shop, os`, or a name added to an import
    inside `if TYPE_CHECKING:` or `try:` stays a flag.

Changing, removing, reordering, skipping, decorating or redefining a test that was there is
*changed a test file* - so is a test put between or before the old ones, and anything else added
to that file: a helper function, a fixture, an assignment, `del`, `pytestmark`, any other change
to an import line that was there, a method added to a test class that was there, an import of a module
the candidate wrote, a default value, annotation or decorator argument that is not a plain literal
or name (it runs when the file is loaded). So is a file KOLONİ cannot read as Python, and any
change to a test file in another language. Any change to a file the measure command runs is a
flag too (*changed what the measure runs (measure.py)*): KOLONİ reads your measure command for
the files it runs - the script, a module after `-m`, the program, or the wrapper's file
(`package.json`, `pyproject.toml`, `Makefile`) - and flags a candidate that changes one. A plain
word you hand to your script (`python measure_size.py shipping`) counts only for a file named
exactly that, so a candidate that writes `shop/shipping.py` is not flagged. A file the measure
script imports or reads is not named by the command and is not flagged so. Where that candidate has
the only top score and no other flag, KOLONİ trusts the number as a plain session would trust a
number it was shown - set a measure your candidates cannot reach, or ask for a review of the one
you take in, where that matters.

??? note "How the measure command names a file"

    | The command | The files it names |
    |---|---|
    | a path or a file name: `./measure.py`, `tools\measure.py`, `"my measure.py"`, `--config=bench.toml`, `tests/test_x.py::test_y` | that file (case aside) |
    | a module after `-m`: `python -m tools.measure` | `tools/measure.py`, its package's `__init__.py`, its `__main__.py` |
    | the program it runs, with no extension: `./measure`, `bash measure`, `measure`, `node measure` | that file; for `measure` alone also `measure.cmd` and `measure.bat`; for `node measure`, `measure.js` |
    | a wrapper: `npm run …`, `uv run …`, `poetry run …`, `make` | `package.json`; `pyproject.toml`; `Makefile` |
    | any other word: `-c "from tools.measure import main"`, `-um tools.measure`, `tsx measure`, `cargo run --bin measure` | a file by that name, its stem or its last dotted part |
    | a plain word handed to a script: after the script file (no `=`, no leading `-`), after `--` where `npm run <script>` (pnpm, yarn, bun) passes it on, the value of pytest's `-k` | a file of exactly that name: `python measure_size.py shipping` names `measure_size.py`, not `shop/shipping.py`; `pytest -k cart` does not name `cart.py` |

    Inside `sh -c "…"` or `cmd /c` too. The cost of the last row: a script that imports what its
    argument names (`python run.py measure`, with `measure.py` changed) is not flagged so.

## Evolve

`/evolve` does the same round after round, each round opened by the Orchestrator: it takes in the one
it judges best, then opens the next round from the project as it is then. KOLONİ tells it the rounds
(**Evolve rounds**, Settings › Limits and money › **More limits**) and the target (80), and with each
round's order adds its note - also on the answer's notebook:

```text
Evolve round 1 of 4 (/evolve): best 62 (target 80). Take in the one you judge best, then open round 2 as you were told.
```

The best is the highest score of a candidate with no flag (KOLONİ's pick): a flagged one's score is
its own code's, so where each candidate with a score is flagged the note says so, gives "best none"
and does not call the target reached. It ends at the target, after its last round, where no
candidate of a round has a score, or when a candidate is stopped - your Stop, **Stop
everything** ("A candidate was stopped before its round was done: the evolve ends here."). **With no
measure command, `/evolve` is one round** - nothing would tell a later round better.
Nothing stops the Orchestrator from opening more than it was told: each answer is on record, and
every round's work waits on its own cards.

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
