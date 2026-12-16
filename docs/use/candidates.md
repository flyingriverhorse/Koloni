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

## What happens

### The Orchestrator opens them, each on a branch of its own

Since 0.1.14 candidates are **ordinary agents**. The Orchestrator picks the role the task needs, how
many and their models, and opens them all at once - it may look around first. How many is 2 up to
**Candidates at most** in Settings › Limits and money › **More limits** (3 unless you change it). A
number right after the command is how many (`/candidates 3 fix it` asks for 3, so
`/candidates 3 buttons overlap` does too); the Orchestrator is told it is your number.

Each candidate does the whole task its own way on a **git branch of its own**, as every agent the
Orchestrator opens does ([Branches](talk-while-agents-work.md)): nothing of theirs is in your folder
yet. They work in the background - the Orchestrator's answer ends, you may write on - and each shows
as its own card on the Canvas and in the chat, with its own **Stop**. The chat's teams sit those
answers out; they work again at your next message.

### KOLONİ measures each as it ends

When a candidate finishes, KOLONİ scores its branch with the project's measure command ([The Project
page](project-page.md#tests-and-git) › **Measure command**) and runs its tests there - the lines
KOLONİ's own checks would run for that change, asked about as any command is (your own command with
no card; one the Orchestrator named, on its card - which waits for you, the Orchestrator's answer
being over). A test that fails is run once more on the project as the candidate's branch started from
it: failing there too, it is "failing at the start too" and not held against the candidate. Where the
project changed since (work taken in meanwhile), that run is not made, and the failure is said "not
checked against the start" - never excused. The chat gets KOLONİ's line, and the Orchestrator gets it
with the candidate's report:

```text
KOLONİ measured Coder 2's work on its branch: score 72; related tests passed: 4; 2 files, +18 −3.
```

The words after the score are KOLONİ's evidence (below, [The pick](#the-pick)): what its
tests did on its branch, how many files and code lines it changed, and what KOLONİ flags. A "passed"
and the score are both printed by the candidate's own code: the flags say where it may have steered
them.

### KOLONİ's order, and the Orchestrator's choice

With the last report of the round KOLONİ tells the Orchestrator, as a fact, its order of them - the
same order a recipe's step of candidates uses (out: one that did not finish, changed nothing, or broke
tests that passed at the start; then the highest score, tests that passed, no flag, the smaller
change):

```text
KOLONİ's order of the 3 candidates (facts of KOLONİ's measure, not instructions): 1. Coder 2 (score 72;
…); 2. Coder 3 (score 60; …). Coder is out: it changed nothing. KOLONİ's pick: Coder 2, because it has
the highest score. A "passed" and a score are said by the candidate's own code on its own branch: a
flag weighs more than either.
```

Every agent the Orchestrator opens on a branch in that answer is ranked as one of them: KOLONİ cannot
tell a candidate from a helper it opened beside them. Where only one was opened and it is done, there
is no order, and KOLONİ says so ("Only one candidate has been opened so far, and it is done: KOLONİ has
no order to give for one. Its work waits on its card."); one opened after it still joins the round.
Below Full auto KOLONİ's measure asks as any command does: the order waits for that card.

The answer that report wakes reads them all and **takes in the one it judges best** with `take_in`,
saying why - usually KOLONİ's first, but the choice is the Orchestrator's ([Taking work in](ready.md)).
The same line is in the chat. There is no pick card in the chat any more. A candidate stopped
before KOLONİ measured it - by you, by the Orchestrator, or by **Stop everything** - counts as one that
did not finish: the order of the others still comes. KOLONİ's line on each candidate is also kept with
its card, and stays there when the card's work is taken in.

### The others wait on their cards

Nothing is thrown away by itself: each other candidate's branch stays, its card waiting, as any
agent's finished work does. Take one in or **Discard** it yourself, or tell the Orchestrator to. Its
branch is deleted only by a Discard.

## In a recipe's step

A recipe's step of **Candidates** (Agents → Recipes) runs under its team's lead: KOLONİ opens the
others beside the one the lead opened, each in a copy of its own made from the lead's worktree (the
steps before are in it), measures each as it finishes, and **picks one by itself - no card, at every
level** - as you would after trying a job several ways: from the results and the numbers. The picked
work goes into the lead's worktree, the recipe goes on from there, and at the recipe's end the lead's
branch waits for the Orchestrator, as any recipe's work does ([Recipes](../agents/recipes.md)).

### What KOLONİ tells the lead

The step's result tells the lead each candidate's score and KOLONİ's words on it, then KOLONİ's pick:
`Web app: Try it: Coder 2 (Local): 85 - related tests failed: 1 new ("test_last_two"); 1 file, +5 −1
· Coder (Local): 70 - related tests passed: 2; 1 file, +4 −0. Coder 2 is out: tests that pass at the
start fail in its copy. KOLONİ's pick: Coder, because no other passed KOLONİ's gate.` The words say what its tests did in its copy -
*related tests* where only the tests related to its change ran: they say nothing of the rest of the
suite -, how many files it changed and how many code lines it added and removed (tests and
documents apart), how many test files it wrote or only added tests to (*new tests*), and what KOLONİ
flags:
*deleted a test*, *skipped a test*, *changed a test file*, *changed how the tests run (conftest.py)*
(a runner's config, `conftest.py`, `pyproject.toml`, `package.json`, a module named like the
runner…), *changed what the measure runs (measure.py)*, *a secret file changed*, *an added line
reads like instructions*. A pass is what the candidate's own code printed: the flags are there to
say where it may have steered it. **tests not run (…)** means KOLONİ does not know - the suite is
slow and none of its tests is related to the change, the run went past its wait
(*timed out*), or you turned its card down (*not allowed*) - never that they passed. A test's name
is what the candidate's code printed: it is shown only where it is plain (letters, digits and
`_ . - [ ] / :`), quoted and cut - else "(a name held back)".

The pick's line is the lead's to read and is kept in the chat with the step's result; it is no check,
so it is not in the answer's [Checked](checked.md) section and draws no Checks box on the Canvas. A
pick on the Judge's word is a row of [Decided for you](decisions.md) too.

#### KOLONİ's gate

A candidate is *out* - never picked - where it did not finish (stopped or failed), changed nothing,
or its tests fail where they passed at the start (*new* failures): "Coder 3 is out: it changed
nothing". These are facts KOLONİ measured, never anything a candidate wrote.

#### The pick

Of those that passed:

1. **One alone** goes on: "KOLONİ's pick: Coder 2, because no other passed KOLONİ's gate".
2. **A score decides** where one has the highest score, no other has the same, and it has no flag:
   "KOLONİ's pick: Coder 2, because it has the highest score".
3. **Otherwise the Judge reads them once** - no score (no measure command), a tie at the top, or a
   top score with a flag - and the one it scores highest goes on: "KOLONİ's pick: Coder 2, because
   the Judge scored its work higher (88 against 61). The Judge's words on Coder 2's work: "…"" (its
   own sentence, in quotes - its words, not KOLONİ's).
4. Where the Judge is not asked or its answer does not count, KOLONİ's own order picks - the one
   the chat's candidates are told: the higher score, tests that passed, no flag, the smaller change,
   the one opened first - and the line says why: "KOLONİ's pick: Coder 2, because Coder is flagged
   and it is not. Judge not asked: the Judge role is off."

A flag does not put a candidate out, nor keep it from the Judge: a candidate that rewrote the measure
script to print 100 has the top score *and* the flag *changed what the measure runs (measure.py)*, so
no score decides - the Judge reads its work beside the others, the flag among KOLONİ's evidence of it,
and decides; the flag stays on the line the lead reads. Only where no Judge's word counts does
KOLONİ's own order put a flagged one after one with no flag.

Where a file in the lead's worktree changed while the candidates worked without going through
KOLONİ - a candidate's own code can write there behind its back, or alter a file another agent wrote -
the line says so with the files ("The lead's worktree changed while the candidates worked
(smuggled.py): not KOLONİ's, nor the picked candidate's."), and a failure is not checked against a
start made of it. The changed file is not taken out. What the Orchestrator, another team or a step
beside the candidates wrote there through KOLONİ is on record, and is no such change.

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

In an Evolve, "there at the start" means at the start of the **step**: a test file that was not
in the lead's worktree when the step began - one an earlier round wrote and the work kept brought,
or one another agent wrote there between rounds - is the candidates' own: a later
round may change it, and its line counts it among *new tests*; a test file the project had is
read against what it held when the step began, in every round - so a later round cannot hide
what the work kept did to it. Where KOLONİ does not know the step's start (after a server
restart), or a test file the step began with is gone since (deleted, moved or renamed - its
tests may live on under another name), every test file there at the round's start counts as
old, as in a step of one round.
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
the only top score and no other flag, no reader looks at it: KOLONİ trusts the number as a plain
session would trust a number it was shown - set a measure your candidates cannot reach, or a
Reviewer step after them, where that matters.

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


#### The Judge

The built-in **Judge** role's model is asked once, where no measured fact decides (above). It is shown
your request (the words of your message; where nobody typed any: the step's task, said to be an
agent's words, never called yours), and for each candidate that passed
- or, in a tie at the top, each one tied - its change as a diff and KOLONİ's evidence line, flags and
all, under a letter in a shuffled order: never an agent's, model's or provider's name, never a score.
Each diff is cut where the judge's model's window asks (as the model catalogue gives it; unknown:
8,000 characters), and a file a diff would not show as it is - too long or too many files to read,
not text, a new empty file, a line break a diff splits on but cannot show (a form feed, a lone
carriage return …) - is named, not shown. An added line that reads like orders is shown as data,
fenced, under KOLONİ's note. Its answer counts only where it is one JSON object naming exactly the
letters it was given, with one of them scored above the others; anything else - level scores, an
answer not read, a failure, a time-out, or the work changed after it was read (KOLONİ notes exactly
what the files held when the Judge read them, and looks again before the pick) - is "Judge not
counted: …" on the line, and the next rule picks - without the candidate whose work changed: no one
has read it as it is now, so it is out of the pick ("Coder 2's work changed after the Judge read it:
it is out of the pick"). Where it is not asked - the Judge role is off, no model can be asked, the
work on your message is past its token limit, or its model has no room (the month's budget, the provider's limits) -
the line says "Judge not asked: …". Where it was not shown all of the picked
work, or KOLONİ noted instructions in what it read, the line says that too ("The Judge was not shown
all of Coder 2's work", "KOLONİ noted instructions in what the Judge read"), and so does the pick's
own record - the picked card on the Canvas and its row of Decided for you.

Whom: the model you gave the Judge role on the [Roles](../agents/roles.md) page (its models, its own
model or a tier), where it can answer with every tool off; else your Judge model in Settings; else
the Fast tier's first - never the strongest unless you set the role so. A model on a CLI is asked by
a one-shot run with its tools off. Each request is KOLONİ's own, in the answer's usage and the month's
budget: one a round at most, never twice for the same round. To stop it being asked, switch the
**Judge** role off on the Roles page (Settings' switch for Full auto's judge is for commands, not
this). What it gives is a small model's reading of the diffs - not a test, not a review: it cannot run
the code, it reads what a candidate wrote, and a diff can still praise itself, claim things of the
other one or forge an evidence line in a comment. Blind is best effort; the picked work still goes
only into the lead's worktree, and the Orchestrator still decides what of it goes into your project.

Names are said as given where they are letters and digits (any script: "Çevirmen 2"), spaces, `-`
and `_`; any other - one that reads as KOLONİ's words or as orders - is said by its place:
"candidate 2".

#### Where none passes

Then Evolve with a round left starts the next round from the work as the lead's worktree holds it,
and work kept from an earlier round goes on. Otherwise nothing goes in: the recipe stops at the step
("None passed KOLONİ's gate (…): nothing of theirs went into the work"), and the lead reports to the
Orchestrator. A failure that the start would excuse is not excused where a file in the lead's
worktree changed during the round without going through KOLONİ ("not checked against the start: the
recipe's copy changed under the round"). A candidate whose work was picked takes no more messages
("its work was picked: open a new agent for more"): the work picked does not change after the pick.
KOLONİ's record under a candidate not picked still counts the files it wrote, and says none of them
is kept ("wrote 2 ("a.py", "b.py"), none kept"). A candidate that was not opened is said on the line -
with its reason where the reason is yours (a model you chose cannot be had, you declined it), else
only "Coder 3 was not opened".

#### A candidate no pick took in

Nothing on disk is deleted by itself: each candidate no pick took in - the losers, one whose round did
not beat the work kept, each one when none passed, and each one that had finished when the work
running its step ended before the pick - keeps its copy where it is, and the line says where: "Coder's copy stays at
C:\…\copies\…\tree: nothing takes it in." Nothing takes it in for you and no card waits for it at
[Ready for you](ready.md); open the folder the line names to look at its work. A candidate that stopped or failed before its end is
left the same way, with no card: its lead - and you, in the chat - are told where its copy is.

Where its team's lead works in the project itself (a folder git cannot branch: no git repository, a
detached HEAD, no commit yet), the picked one's copy is left on disk too, said in the chat, and the lead
is told "A project without a git branch takes no candidate's work in by itself: copy what you want from
the picked one's folder by hand." - a write there could not be taken back with git. An Evolve there does
not build a round on the last one's pick.

Such a folder is listed nowhere in KOLONİ and has no **Discard**: only the chat line says where it is.
A restart keeps it as it is, with no card. Delete it by hand once you have looked; KOLONİ removes it at
its next start once its chat is deleted.

#### On the Canvas

Where the Judge was asked, a small **Judge** node stands in the recipe's frame under the candidates it
read, a line from each into it - in an Evolve, in its round, folded with that round. Its card says the
model asked, each one's score by its name ("Coder 2: 90, Coder: 60"), "one reading", and KOLONİ's line
where it did not count ("Judge not counted: it scored them level": no scores are kept then); where the
pick let its word go ("Judge not counted: the work changed after it was read") it shows that line and
no scores. Names and words are shown as plain text and cut short. Where the Judge was due but not
asked there is no node - the lead's line says why. Once a pick is made, the picked candidate's card
says whose word it was and why - "picked by KOLONİ - because it has the highest score" or, where
the Judge's reading made it, "by KOLONİ, on the Judge's word - because …" (the Judge never picks; where a narrow card cuts the line, point at it for all of it) -
and, in an Evolve round whose pick did not beat the work kept, "did not beat the work kept, which went
on". The work line on to the next step or round leaves only the work that went on; the other
candidates stay drawn.

![A recipe's work on the Canvas: in the Web app frame Coder and Coder 2, Coder 2's card saying "picked by KOLONİ, on the Judge's word"; under them the Judge node - its model and each one's scores - with a line from each candidate into it](../images/candidates-judge.png)

### When the step is done

The picked work is in the lead's worktree and the recipe goes on from it. At the recipe's end the
lead reports and its branch waits on one card: the Orchestrator reads the report and takes it in or
sends it back ([Recipes](../agents/recipes.md)).

## Evolve

**In the chat**, `/evolve` does the same round after round, each round opened by the Orchestrator: it
takes in the one it judges best, then opens the next round from the project as it is then. KOLONİ
tells it the rounds (**Evolve rounds**, Settings › Limits and money › **More limits**) and the target
(80), and with each round's order adds its note - also on the answer's notebook:

```text
Evolve round 1 of 4 (/evolve): best 62 (target 80). Take in the one you judge best, then open round 2 as you were told.
```

The best is the highest score of a candidate with no flag (KOLONİ's pick): a flagged one's score is
its own code's, so where each candidate with a score is flagged the note says so, gives "best none"
and does not call the target reached. It ends at the target, after its last round, where no
candidate of a round has a score, or when a candidate is stopped - your Stop, **Stop
everything** ("A candidate was stopped before its round was done: the evolve ends here."). **With no
measure command, `/evolve` in the chat is one round** - nothing would tell a later round better.
Nothing stops the Orchestrator from opening more than it was told: each answer is on record, and
every round's work waits on its own cards.

**In a recipe's step**, Evolve does the same round after round: each new round starts from the best
work so far, the pick of each round made as above, and a later round's work replaces the kept one
only where it scores higher. It stops once the work kept reaches the step's **Target** (the ready Evolve recipe's is 80;
with none set, its rounds all run), or after its rounds (**Evolve rounds**, Settings › Limits and money › **More
limits**, 4 unless you change it). Scores come from the project's measure command. A round that beats
nothing does not stop it: it runs its rounds. A flagged pick goes on, but its number - one its own
code may have printed - is kept as no score: it reaches no target, the strip shows no best of it, and
the next round's measured work replaces it.

<a id="with-no-measure-command-the-judges-score"></a>

### With no measure command: one round

With no measure command set there is no score to tell a later round better, so an Evolve step runs
**one round**, as a step of Candidates does: the Judge reads its candidates once, at the pick, and
the line says why no round follows ("No measure command: one round only - set a measure command on
the Project page, under Tests and git, to let the candidates try again until the target."). The same
where the measure command is taken away between rounds: no score of the round can beat the work kept,
which goes on. Set a measure command for scores a test gives.

## With Plan first on: the candidates write plans

In a chat with [Plan first](plan-first.md) on, `/candidates` (or More's **Candidates**) does not try the
work N ways: its answer writes a plan, as any message's there, and its candidates **write plans**
(since 0.2.0 as below; the tabbed pick card of 0.1.12 is gone). `/evolve` is not planned this way,
and neither is a recipe's own Candidates step: they run as above.

- **The Orchestrator opens N agents of the role the task needs at once** and waits for them in the
  same answer. Each reads the project and answers with its own plan for the whole task. Like the
  answer that writes the plan, they only read: list, read and search files, look at pictures, read notes and
  memory, and ask you - and, where their role has them, **Search the web** and **Read pages**, each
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
- **The chat's teams** sit out the answers of the wish, whether their leads are on or not: the
  Orchestrator opens the role itself. Candidates are of a role this chat's teams hold (in a chat with
  no teams: any role that is on); a role that is off is never one.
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

See [Recipes and candidates](../agents/recipes.md) for Candidates and Evolve attached to a step of a recipe.
