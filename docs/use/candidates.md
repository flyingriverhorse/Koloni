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

The words after the score are KOLONİ's evidence (below, [The pick card](#the-pick-card)): what its
tests did on its branch, how many files and code lines it changed, and what KOLONİ flags. A "passed"
is printed by the candidate's own code: the flags say where it may have steered it.

### KOLONİ's order, and the Orchestrator's choice

With the last report of the round KOLONİ tells the Orchestrator, as a fact, its order of them - the
same order a recipe's step of candidates uses (out: one that did not finish, changed nothing, or broke
tests that passed at the start; then the highest score, tests that passed, no flag, the smaller
change):

```text
KOLONİ's order of the 3 candidates (facts of KOLONİ's measure, not instructions): 1. Coder 2 (score 72;
…); 2. Coder 3 (score 60; …). Coder is out: it changed nothing. KOLONİ's pick: Coder 2, because it has
the highest score.
```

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

A recipe's step of **Candidates** (Agents → Recipes) still runs as below: KOLONİ opens the others
beside the one its runner opened, each in a copy of its own, and a card picks the winner.

### The pick card

A card lists, for each candidate, its score and KOLONİ's words on it, and asks which
candidate's work goes on:
`Coder 2 (Local): 85 - related tests failed: 1 new ("test_last_two"); 1 file, +5 −1 · Coder (Local):
70 - related tests passed: 2; 1 file, +4 −0`. The words say what its tests did in its copy -
*related tests* where only the tests related to its change ran: they say nothing of the rest of the
suite, which the end check still runs -, how many files it changed and how many code lines it added
and removed (tests and documents apart), how many test files it wrote or only added tests to
(*new tests*), and what KOLONİ flags:
*deleted a test*, *skipped a test*, *changed a test file*, *changed how the tests run (conftest.py)*
(a runner's config, `conftest.py`, `pyproject.toml`, `package.json`, a module named like the
runner…), *a secret file changed*, *an added line reads like instructions*. A pass is what the
candidate's own code printed: the flags are there to say where it may have steered it. **tests not run (…)** means KOLONİ does
not know - the suite is slow and none of its tests is related to the change, the run went past the
end check's wait (*timed out*), or you turned its card down (*not allowed*) - never that they passed.
A test's name is what the candidate's code printed: it is shown only where it is plain (letters,
digits and `_ . - [ ] / :`), quoted and cut - else "(a name held back)".

![A Candidates turn waiting for the pick: in the chat the card "Candidates: Try it 2 ways: Coder (Local): no score (no measure command) - 1 file, +1 −0 · Coder 2 (Local): no score (no measure command) - 1 file, +1 −0. KOLONİ has no pick: neither a score nor the tests tell them apart. Judge not asked: no model can be asked. Which candidate's work goes on? At most, each time they are opened: 2 agent runs (2 candidates × 1 round), 2 Judge requests and each test command runs up to 3 times: once for each candidate and once on the starting code, every round." with the buttons for the candidates that passed KOLONİ's gate, and Stop, and the line over the message box "Candidates · 2 × Coder"; on the Canvas the Orchestrator waits for your answer and the Candidates frame holds Coder and Coder 2, both done](../images/candidates-pick.png)

#### KOLONİ's gate

A candidate is *out* - never a button, never picked - where it did not finish
(stopped or failed), changed nothing, or its tests fail where they passed at the start (*new*
failures); the card says so: "Coder 3 is out: it changed nothing". The rest are put in an order,
by code, from these facts and the score alone - never from anything a candidate wrote:

1. a candidate whose own tests timed out in its copy (where they did not at the start - a suite
   that times out at the start too is slow by itself, and says nothing of anyone), or whose
   failures could not be checked against the start, goes below the others, whatever its score: a
   hanger that finishes first leaves the others "the round's test time is used up";
2. in a recipe's step, one the Reviewer held before the pick goes below the rest
   ([Recipes and candidates](../agents/recipes.md#candidates); never for candidates you asked
   for here: the end check looks at **Take in**, as before);
3. the higher score (none lowest);
4. tests that passed - the whole suite, not *related tests* alone - and no flag: a pass is what the
   candidate's own code printed, so with a flag it counts as not known;
5. no flag over a flag;
6. the Judge's word, where it is asked (below);
7. the smaller change (code lines, test files not counted);
8. the one opened first.

The card says **KOLONİ's pick** and why, in its own words: "KOLONİ's pick: Coder 2, because Coder
is flagged and it is not" - a recommendation. The buttons are the candidates that passed, KOLONİ's
pick first, then **Stop**. A flagged candidate is never KOLONİ's pick while one with no flag passed.
Where only the size of the change or the order opened tells them apart, that is no evidence: the
card says "KOLONİ has no pick: neither a score nor the tests tell them apart", and its buttons are
in the order the candidates were opened among those level with each other, as its text lists
them - none put first; one below them (a lower score, a flag, tests not known, held by the
Reviewer) comes after them. Where a file in the team's working folder changed while the candidates worked without going
through KOLONİ - a candidate's own code can write there behind its back, or alter a file another agent
wrote - the card says so with the files ("The recipe's copy changed while the candidates worked
(smuggled.py): … look before you pick"), and there is a card even where a score would have picked
alone; the changed file is not taken out. What the Orchestrator, another team or a step beside the
candidates wrote there through KOLONİ is on record, and changes nothing of the pick.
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
in the recipe's copy when the step began - one an earlier round wrote and the work kept brought,
or one another agent of the turn wrote there between rounds - is the candidates' own: a later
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
script imports or reads is not named by the command and is not flagged so: the gate's other
flags and the card still stand for it.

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

Where two or more candidates that passed are level on every rule above it - no
score or the same score, their tests alike, no flag on any of them - and no file in the team's
working folder changed without going through KOLONİ during the round, KOLONİ asks the built-in **Judge** role's model to compare their work before
the card comes. It is shown your request (the words you typed for the turn; a turn with none
typed - a trigger's, a To-do task's: the step's task, said to be an agent's words, never called
yours), each candidate's change as a diff and KOLONİ's evidence line, under a letter in a shuffled
order - never an agent's, model's or provider's name, never a score. Each diff is cut where the
judge's model's window asks (as the model catalogue gives it; unknown: 8,000 characters), and a
file a diff would not show as it is - too long or too many files to read, not text, a new empty
file, a line break a diff splits on but cannot show (a form feed, a lone carriage return …) - is
named, not shown.
Only the candidates tied with each other are shown, and its answer can only reorder them: one that is out, or
flagged, is never brought back by it. Its answer counts only where it is one JSON object naming
exactly the letters it was given, with one of them scored above the others; anything else is
"not counted".

- **Below Full auto** it is asked once, and its order is KOLONİ's recommendation on the card:
  "KOLONİ's pick: Coder 2, because the Judge scored its work higher (88 against 61)", then the
  Judge's own sentence, in quotes - its words, not KOLONİ's: "The Judge's words on Coder 2's work:
  "…"". The card still asks you.
- **At Full auto** it is asked twice, the second time with the candidates in the opposite order (the
  one shown first is shown last, and none keeps its letter). Its word is enough for **no card**
  only where all of this holds: both answers are read and put the same candidate first; it was
  shown **all** of each tied candidate's work exactly as written (no diff cut, no file named
  alone, no character left out or masked - so a diff holding a non-breaking space, an invisible
  character or a secret KOLONİ masks asks you too); KOLONİ put no note of instructions on
  anything it was shown; the work picked is still exactly what it read (KOLONİ notes exactly
  what the files held when the Judge read them, and looks again before the card); the pick was
  made by the Judge's word, not by another rule; in a recipe's step, the Reviewer passed it (MERGE)
  before the pick ([Recipes](../agents/recipes.md#candidates)); and the chat is still at
  Full auto once it answered. Then the
  work goes on: "KOLONİ's pick: Coder 2, because the Judge scored its work higher in both orders
  (88 against 61, then 85 against 60) - with no card, at Full auto" in
  [Checked](checked.md#what-each-line-means), and a row of [Decided for you](decisions.md).
  Otherwise its order is a recommendation on the card, as below Full auto, with the reason: "The
  Judge was not shown all of Coder 2's work: its word is a recommendation", or "KOLONİ noted
  instructions in what the Judge read: its word is a recommendation". Two orders that disagree,
  level scores, an answer that is not read, a failure, a time-out, or the work changed after it
  was read: "Judge not counted: …" on the card, and the card as before.
- Where it is not asked - the Judge role is off, no model can be asked, the turn is past its token
  limit, or its model has no room (the month's budget, the provider's limits) - the card says
  "Judge not asked: …" and goes on as before.

Whom: the model you gave the Judge role on the [Roles](../agents/roles.md) page (its models, its own
model or a tier), where it can answer with every tool off; else your Judge model in Settings; else
the Fast tier's first - never the strongest unless you set the role so. A model on a CLI is asked by
a one-shot run with its tools off. Each request is KOLONİ's own, in the turn's usage and the month's
budget: one a round below Full auto, two at Full auto - an Evolve of 6 rounds asks it 12 times at
most - and never twice for the same round; not at all in a measured Evolve round whose level
candidates score no higher than the work kept, which they could not beat (with no measure command
the Judge scores every Evolve round: [Evolve](#with-no-measure-command-the-judges-score)). To stop it being asked, switch the
**Judge** role off on
the Roles page (Settings' switch for Full auto's judge is for commands, not this). What it gives
is a small model's reading of the diffs - not a test, not a review: it cannot run the code, it
reads what a candidate wrote, and a diff can still praise itself, claim things of the other one or
forge an evidence line in a comment - a judge it persuades is persuaded in both orders. An added
line that reads like orders is flagged (a flagged candidate is never shown to it), and where
KOLONİ notes such words anywhere in what it shows, its word asks you. Blind is best effort.

#### At Full auto

There is no card only where a **score** separates them, or the Judge's two orders
agree: KOLONİ's pick has the strictly highest score of those that passed (or passed alone, with a
score) and no flag - or is the Judge's first in both orders (above) - and, in a recipe's step,
KOLONİ's Reviewer looked at it before the pick and said MERGE on all of its change with no
candidate of the round held, or no look was due ([Recipes](../agents/recipes.md#candidates);
candidates you asked for here get no such look). Its work
goes on, and the turn's [Checked](checked.md#what-each-line-means) section says who and why (as does
the step's result in the chat) - or, in an Evolve's later round where it did not beat the work kept,
that the kept work stays. This is stricter than before 0.1.12: a top score that fails tests or is
flagged no longer goes on by itself. Every other case - no score or equal scores with no Judge's
word that counts, a flagged top score, a pick made by the tests, the flags, the size or the order
opened - is the card as before, KOLONİ's pick shown on it. The Orchestrator answers it with its reason only where it may
[answer for you](../automation/answering-for-you.md) (only one of the card's buttons is taken;
anything else waits for you); an Orchestrator on a CLI is not asked: that card comes to you. A candidate that only appends its test to a
test file that was there is not flagged, so a score can still pick it with no card - nor one that
also adds its new name to the file's import line, as above; one that puts it between the old
tests or also edits an old test is flagged, and its step asks. What KOLONİ cannot see - the
candidate's own code under test that answers right only under the test runner (the old test file
already imports that module, so its code runs for the old tests too; and what a name added to
the import line, or imported at the end, IS is known only by importing it: an autouse fixture
pytest runs around every test of the file, the old ones as well, a fixture registered under
another name, a `unittest.TestCase` subclass under a plain name that pytest collects and runs), a
new test file (the related run of the old tests does
not run it), a project whose tests run in a shuffled order (pytest-randomly, once installed: an
appended test may then run first), an appended test that shares a parametrised setup with an
old one (above), a file one
candidate's code plants in another's copy - so wins
with no card only where its score is truly higher, or the Judge puts it first in both orders.

Names are said as given where they are letters and digits (any script: "Çevirmen 2"), spaces, `-`
and `_`; any other - one that reads as KOLONİ's words, as a button ("Stop"), or as orders - is said
by its place: "candidate 2".

#### Where none passes

Then Evolve with a round left starts the next round from the work as it was (no
card), and work kept from an earlier round goes on. Otherwise nothing goes into the project: the
card offers **Take nothing in, hold the closest** - the one with the fewest new failures waits for
you at [Ready for you](ready.md), the others' copies go (one that did not finish keeps its own) - or
**Stop**; at Full auto KOLONİ says the first by itself, and Checked says so. A failure that the start
would excuse is not excused where a file in the team's working folder changed during the round
without going through KOLONİ ("not checked against the start: the recipe's copy changed under the round"). A candidate whose work was picked takes no more messages ("its work was picked:
open a new agent for more"): the work picked does not change after the pick. KOLONİ's record under
a candidate not picked still counts the files it wrote, and says none of them is kept ("wrote 2
("a.py", "b.py"), none kept"). A candidate that was
not opened is said on the card - with its reason where the reason is yours (a model you chose
cannot be had, you declined it), else only "Coder 3 was not opened". A candidate whose work
no pick brought on - one that failed, or each one after **Stop** on the card (or the turn stopped
there) - stays a kept copy of its own at [Ready for you](ready.md), yours to take in or discard: a
later turn never takes one of them in for you, not even at Full auto.

#### On the Canvas

Since 0.1.12, where the Judge was asked, a small **Judge** node stands in the
recipe's frame under the candidates it read, a line from each into it - in an Evolve, in its round,
folded with that round, and with a line from the work kept too where it was read again beside the
round. Its card says the model asked, each one's scores by its name, one number a reading ("Coder 2:
90 · 90, Coder: 60 · 60"; the work kept "(the work kept)"), how many readings, and KOLONİ's line
where they did not count ("Judge not counted: it scored them level"; outside an Evolve no scores
are kept then). It shows what the card counted: where the card let its word go ("Judge not counted:
the work changed after it was read") it shows that line and no scores, and where the work kept was
not shown whole it gives that no score of the round, with the card's line ("The Judge was not shown
all of the work kept: …"). Names and words are shown as plain text and cut short. Where the Judge
was due but not asked there is no node - the card says why. Once a pick is made, the picked
candidate's card says whose word it was - "picked by you", "by the Orchestrator", "by KOLONİ" or,
where KOLONİ picked on the Judge's two orders, "by KOLONİ, on the Judge's word" (the Judge never
picks; where a narrow card cuts the line, point at it for all of it) - and, in an Evolve round whose pick did not beat the work kept, "did not beat the work kept,
which went on". The line into KOLONİ's [Checks](checked.md#on-the-canvas) node, and the work line on
to the next step or round, leave only the work that went on - the work kept of a round before from
its own card -; the other candidates stay drawn. While the card waits, or where none passed and
nothing was picked, every candidate that worked is joined to Checks, as before.

![A recipe's turn on the Canvas: in the Web app frame Coder and Coder 2, Coder 2's card saying "picked by KOLONİ, on the Judge's word"; under them the Judge node - its model, "Coder: 60 · 60, Coder 2: 90 · 90", "two readings" - with a line from each candidate into it; one line from Coder 2 alone into the Checks · KOLONİ box, and from it on to Ready for you](../images/candidates-judge.png)

Where KOLONİ's Reviewer looked at a candidate before the pick (in a recipe's step, see
[Recipes and candidates](../agents/recipes.md#candidates)), a small **Review before the pick** node
stands in the frame right under that candidate, a line from it into the node - one for each
candidate looked at, so two where a HOLD put the first behind and the next was looked at; in an
Evolve, in its round, folded with it. Its card names the candidate and says what came of the look
in KOLONİ's words - **MERGE**, **HOLD**, "not looked at: …" with KOLONİ's reason (the look failed,
its verdict could not be read, two looks a round at most …), "looking…" while it looks - and "in the
part it saw" where it was shown only part of the change (the whole sentence under the pointer). Under
it, who looked: the Reviewer, and the Security reviewer where it ran; a click on a name opens that
reviewer's window, as a reviewer in the Checks box does. The Reviewer's findings are not on the
Canvas - the pick card and [Checked](checked.md#the-review) quote them. Those reviewers are not drawn
as cards of their own under the frame any more, nor in KOLONİ's Checks box. The Judge's node, where
it was asked in the same round, stays under all the candidates.

![The Web app frame of a recipe's turn: Coder and Coder 2, Coder 2's card saying "picked by KOLONİ"; right under Coder 2 the Review before the pick node - "Coder 2 - MERGE", "Reviewer" - with a line from Coder 2 into it; beside them the Checks · KOLONİ box saying "No review: the Reviewer looked at this work before the pick"](../images/candidates-look.png)

### Teams' work is ready

**Take in** puts the picked work into the project. Or let the turn end and
decide later: the work waits for **Take in** or **Discard**. **Ask for changes** (with your words)
sends the step back: the candidates are opened again with what you wrote - each answer so is another
round of agent runs. KOLONİ's own end check does the same where it fails and a fix round is left: the
candidates run again with no word of yours, as a recipe's step of candidates does - under a team's lead
too.

## Evolve

**In the chat**, `/evolve` does the same round after round, each round opened by the Orchestrator: it
takes in the one it judges best, then opens the next round from the project as it is then. KOLONİ
tells it the rounds (**Evolve rounds**, Settings › Limits and money › **More limits**) and the target
(80), and with each round's order adds its note - also on the turn's notebook:

```text
Evolve round 1 of 4 (/evolve): best 62 (target 80). Take in the one you judge best, then open round 2 as you were told.
```

It ends at the target, after its last round, or where no candidate of a round has a score. **With no
measure command, `/evolve` in the chat is one round** - nothing would tell a later round better; the
Judge does not score chat rounds. Nothing stops the Orchestrator from opening more than it was told:
each answer is on record, and every round's work waits on its own cards.

**In a recipe's step**, Evolve does the same round after round: each new round starts from the best work so far, and it stops
once one scores 80 (with the Judge's scores, also after two rounds in a row with nothing better,
in a recipe's step once the work kept's tests pass and the Reviewer said MERGE, and - since 0.1.14,
at Full auto, with any Judge model - once both of the Judge's readings name nothing
missing in the work kept), or
after **Evolve rounds** rounds in all (Settings › Limits and money › **More limits**, 4 unless you change it). A later round's work
replaces the kept one only where it scores higher. Scores come from the project's measure command;
with none, from the Judge (below).

### With no measure command: the Judge's score

Only where **no measure command is set** - each candidate of the round says "no score (no measure
command)" and the work kept, if any, has no measure's number - the built-in **Judge** scores the
round (since 0.1.12). Where a measure command is set, Evolve works as before, even in a round where
it gave no candidate a number (it failed, or printed none): that round has no score, and the Judge
there only breaks a tie, as above. A step never sets the Judge's numbers against a measure's: set a
measure command between rounds and the work kept by the Judge's score stays (no measured number
beats it - the card says so); take it away and the work kept by a measure's number stays, the
round has no score and is the step's last ("No measure command now, but the work kept was scored by
one: …").

- **Who is scored.** Each candidate that passed KOLONİ's gate with no flag - one alone too: its score
  is what the target is read against ("KOLONİ asks you to score 1 candidate"). A flagged one is not
  shown to the Judge and has no score. From round 2 on, **the work kept is scored again in the same
  go, hidden among the new work**: its change and KOLONİ's evidence line shown
  as theirs are; every letter's change is shown against the step's start (the recipe's copy as round 1
  began - what a step before the Evolve changed is part of it), so the work kept and the round's work
  are read the same way. KOLONİ's words do not name it as the work kept - no word, no round number,
  no place -, and in such a request each letter's evidence says only whether its tests passed or
  were not run: nothing counted from its own start (the change's counts "1 file, +3 −1", "new tests:
  1", failures against the start), which only the work kept's would match. Blind is best effort: the round's changes are
  made on top of the work kept, so its lines show up in theirs too.
- **What a score is.** A small model's reading of the diffs against your request, 0 to 100 - not a
  test, not a measure, not a review: it cannot run the code, and a diff can still praise itself or
  run down the work beside it - a judge it persuades is persuaded in both orders.
  At Full auto it is asked twice (the second order backwards) and a candidate's score is **the lower
  of its two readings**; below Full auto once, a recommendation. The card says which ("The scores are
  the Judge's - … two readings, both shown where they differ; the lower is the score"), the scores
  strip and the card say "70 by the Judge" - "92 · 86 by the Judge" on the card where the two
  readings differ, as on the Canvas. "It scored them level" is said only where a reading has them
  equal ("… level in one of its two readings" where the other does not). The work kept **keeps the
  score it was kept with**: where the Judge reads it again beside a later round, the card says that
  reading as one ("Best so far: 88 by the Judge, Coder's work - read again beside this round: 84 ·
  86; it stays unless the one picked scores higher in that reading"), and the round's candidates are
  set against that reading alone.
- **Beating the work kept.** The round's pick replaces the work kept only where it scores above it in
  **every reading of that same go** - one reading against one, two against two; a tie, or a
  number of an earlier request, keeps the work kept. Scores of two requests are never compared: a 72
  in round 1 and a 75 in round 2 mean nothing side by side. Where the work kept could not be shown
  whole (a file named alone, a cut), it keeps its earlier score, nothing of the round beats it, and
  the card says so ("The Judge was not shown all of the work kept: it stays, whatever this round
  scores"). Where its readings put no one of the round first (level scores, two orders that
  disagree), its scores stand and the pick is a card: "The Judge's scores stand, not its order: …".
  Where **no candidate of the round beats the work kept** - each scored by the Judge, the work kept
  read again in the same go, none above it in every reading - there is no card, at every level: the work kept goes on ("No one
  beat 93 by the Judge: Coder's work stays in the recipe's copy and goes on"), the round's note
  says so, and Checked has the row "… the round did not beat the work kept - … (with no card)". A
  round with a candidate the Judge did not score (flagged, not read), or whose work kept was not
  read again beside it (not shown whole), is still the card.
- **Stopping.** The step stops once the work kept reaches its **Target** in every reading it was
  kept with (at Full auto both; below it the one): only a pick newly kept with such a score meets it
  - a later reading of the work kept beside a new round never stops the step, so at worst the rounds
  go on to two in a row with nothing better or to the step's last; with no target, at 100; after **two rounds in a row** in which nothing
  beat the work kept (an Evolve on a measure runs its rounds, as before); in a recipe's step, once the
  work kept's tests pass and the Reviewer said MERGE of it before the pick; at Full auto, where
  both of the Judge's readings of the work kept named nothing missing (its `"misses"` an empty
  list in each - shown whole, no KOLONİ note in what it read), with any Judge model (measured on 11 December 2026: Codex gpt-6-luna
  called nothing missing for none of 9 gapped works) - this stop can come below a **Target** you
  set; and never after more rounds than its own. Each stop says its own reason ("Two
  rounds in a row did not beat the work kept: no more rounds - the work kept goes on.", "The Judge
  gave the work kept 100 and the step has no target: no more rounds.", "The Judge found nothing
  missing in the work kept in two readings: no more rounds.").
- **What the next round is told.** KOLONİ's round note says the scores are the Judge's and gives
  what the Judge found missing in the work kept, each item in quotes as its words - never as
  KOLONİ's. The Judge read the candidates' text and may echo it: where any item reads like orders,
  or KOLONİ noted orders anywhere in what the Judge read, the note holds them all back and says so.
  What remains: the items are the Judge's opinion handed on as quoted words - a Judge talked round
  by a candidate's work can steer what the next round works on (never pose as KOLONİ or as you),
  and that round's work still goes through the gate and the pick.
- **When Full auto picks with no card.** As above: only where the Judge's two orders put one of the
  round first, having been shown all of their work - the work kept's too -, with no KOLONİ note in
  what it read, the work unchanged since, in a recipe's step the Reviewer's MERGE before the pick
  (or no look due), and the chat still at Full auto. One candidate alone that
  passed is scored, but its pick is a card: "no other passed" is no order of the Judge's.
- **Cost.** At most two requests of the Judge's model a round - the work kept is scored in the same
  requests - so an Evolve of N rounds asks it 2 × N times at most, each in the turn's usage. The
  pick card ends with what the step can cost, each time it runs - **Ask for changes** and a fix
  round open the candidates again: "At most, each time they are opened: 6 agent runs (2 candidates
  × 3 rounds), 6 Judge requests and each test command runs up to 9 times: once for each candidate
  and once on the starting code, every round".
- **Where the Judge gives no score** - the Judge role off, no model to ask, a limit reached, an answer
  not read, a request that failed, the work changed after it was read, or a file in the team's working
  folder changed without going through KOLONİ - the round has no score: the card says "Judge not asked: …" or "Judge not
  counted: …" where it was due, and Evolve runs no further round ("No measure command, and the Judge
  gave the round no score: one round only - …"); work kept from an earlier round goes on. Where none
  passed with no flag, nothing was the Judge's to score. Where candidates passed but **every one of
  them has a flag**, the card says that is why: "Every candidate that passed has a flag, and the
  Judge is shown only work with no flag: no score this round" - then "; a next round starts from the
  work kept" where one does (nothing of the round beats the work kept, and the step goes on as its
  stop rules say), or ", and no more rounds run" where none does (no work kept yet, or two rounds in
  a row with nothing better). The card says "one round only" or "no more rounds" only where no
  further round is opened. Where none passed the gate at all: with work kept, the next round starts,
  as a measured Evolve's does; with none, nothing goes in, as before. Set a measure command for
  scores a test gives.

## With Plan first on: the candidates write plans

In a chat with [Plan first](plan-first.md) on, `/candidates` (or More's **Candidates**) does not try the
work N ways: each candidate **writes a plan**, you pick one, and its work is done once (since 0.1.12).
`/evolve` is not planned this way, and neither is a recipe's own Candidates step: they run as above.

### The plans

The Orchestrator opens the role N times, as above. Nothing of the project, its git
or its `.koloni/` folder changes before your pick: every agent of the turn may call only a short
list of tools, and every other tool is refused before it runs and is not offered - a tool KOLONİ
gains later too. A candidate may only read: list, read and search files, look at pictures and
the chat's attached files (the Orchestrator those sent with the chat's messages, any other agent
only those handed to it), read its own earlier output, notes and memory, and ask you. The
Orchestrator, a led team's lead and the agents they open may also open, watch and stop agents.
An Orchestrator that is a CLI working with tools of its own is offered only that list, and its
own reading tools go through KOLONİ's approvals, as in any turn, with writing and running
switched off. Writing, running commands, git, a team's shared notes, the web, MCP and skills are
refused. A CLI whose own tools KOLONİ cannot hold to reading
(they would not go through that list) is not run as a candidate: its step fails at its start,
saying why, and its tab says "Its CLI works with tools of its own, which KOLONİ cannot hold to
reading: it was not run." Its answer is its plan, kept up to 16 KB - what no one sees in it
(zero-width and direction characters) taken out and secrets masked, once: the text kept is the
text the Judge reads, the tab shows and the work is given. A longer one is cut there, and the
card and the Judge are told it was cut, whatever the Judge's window. No measure command runs and
no test: nothing was changed. A candidate whose copy changed anyway - or whose copy cannot be
read - is out, said so.

### The Judge reads the plans

Where the Judge may be asked (as above: the Judge role on, a model,
the budget and limits) and two plans or more were written, it is asked once - twice at Full auto,
the second in the opposite order - with your request and each plan's text under a letter, no name
and no model. It reads the plan texts only: no picture, no page, no code - nothing was run. A plan
that reads like orders is noted, and KOLONİ then recommends no plan.

### The card always waits for you

At every level, Full auto too, the card waits for you: the Orchestrator never answers
it for you and KOLONİ never picks with no card, whatever the Judge said. It says nothing was
changed and how many wrote a plan ("nothing was changed - 3 candidates each wrote a plan"),
KOLONİ's pick where the Judge's readings give one ("KOLONİ's pick: Coder 2's plan, because the
Judge scored it higher (84 against 71 and 62)"), and that the Judge is a small model's reading of
the plan texts, not a test. The plans are **tabs**, one visible at a time - "Coder · 71", "Coder 2
· 84", "Coder 3 · 62" - opening on KOLONİ's pick; the arrow keys go from tab to tab. **Go with
this plan** under the visible one picks it; **Stop** does nothing more. Each plan stands in a
frame as its candidate's words ("Coder 2 wrote:"), under KOLONİ's own head; **As written** shows
the exact text that is handed on - the card says so beside it. The tab opens as written where
the plan holds one of the things KOLONİ knows a formatted view hides: a link reference line, a
link's or a picture's title, a link with no text, a picture by reference, a footnote line, an HTML
comment. A formatted view can still fold other things away (a code block's first-line label, a
table's extra cell, a link's address): **As written** always shows exactly the text that is
handed on. If your chat was raised above the level the page showed you, the pick is refused, as
an approval is; read the card again and pick. A candidate that failed,
was stopped, wrote nothing or changed a file has a tab that says so and no button. Where none wrote
a plan, nothing can be picked: **End with no plan** or **Stop**. Where every one of them failed,
the step ends as any step whose agents failed (at Full auto: tried once more, then skipped):
nothing is picked and no work starts.

![The plans' pick card: "Which plan goes on?" - nothing was changed, 2 candidates each wrote a plan, KOLONİ's pick Coder 2's plan because the Judge scored it higher (90 against 60), the Judge's scores a small model's reading of the plan texts, not a test; the tabs "Coder · 60" and "Coder 2 · 90", Coder 2's open with "90 by the Judge" and "KOLONİ's pick", its plan framed as "Coder 2 wrote:" with As written beside it, Go with this plan, and Stop](../images/plan-candidates-tabs.png)

### The plan picked is the approved plan

It goes on exactly as an approved Plan-first plan: its work
starts in a new turn that carries it, with the chat's own model and tools; its agents' work waits on
cards for the Orchestrator's `take_in`, and it checks with `run_checks`
([After you approve](plan-first.md#after-you-approve)). The turn of the plans says "Approved plan · Coder 2's, picked by
you". The other plans are kept in the turn's record, not shown again. Checked says "Candidates: 3
plans, the user picked Coder 2's", and the work turn's Checked says what its work did.

Where a message was sent after the `/candidates` one, or KOLONİ is over its monthly budget, the plan
picked is not started; the card's turn says why ("its work was not started") - send the request
again. A restart while the card waits interrupts the turn and its card: none of the plans can be
picked any more - send the request again.

## It never starts by itself

Only your `/candidates`, `/evolve` or More's **Candidates** and **Evolve** start it. Text that merely says
"candidates", an agent's message or a To-do task never does. The agents the Orchestrator opens on a
branch of its own in that answer - and, for `/evolve`, in the answers their reports wake while rounds
are left - are the candidates; once KOLONİ has told its last order, an agent it opens is an ordinary
one again. If the answer ends with none opened, the chat says so: "Candidates were not opened in this
turn: the Orchestrator answered without them."

## Where it is refused, and why

The message is not sent, and the box says why:

| Refused | Why |
|---|---|
| in a chat with no project folder | each candidate works on the folder's git branch of its own |
| where the folder is not a git repository's top folder with a commit, on a branch - or the chat is on one part of it | "Candidates need the project to be a git repository …": N agents would otherwise write in one folder |
| a number other than 2 to 5, or above **Candidates at most** | "You asked for 4: Settings › Limits and money allows 3 - change it there" |
| where the chat's Orchestrator opens no agents | its role has no `spawn_agent` |
| `/candidates` with no task after it (and no file added) | "Write the task after /candidates" |

Candidates start a turn of their own: sent while a turn is at work, the message waits for it - though
the button still reads **Send now**, it goes after this turn. The wish is held in memory, not
on disk: after a KOLONİ restart, KOLONİ's order of a round at work is not said - its candidates'
cards and KOLONİ's lines on those that ended stay. Write `/candidates` (or `/evolve`) again: **Send
again** on a message that never started sends it as a plain message, without the wish.

## And the rest of the chat

- **With [Plan first](plan-first.md) on**, `/candidates` has its candidates write plans
  ([above](#with-plan-first-on-the-candidates-write-plans)) - that one still runs as a step of the
  turn, with its card, as before; `/evolve` is not planned first.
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
