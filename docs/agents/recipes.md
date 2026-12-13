# Recipes and candidates

A recipe is the drawn steps of a piece of work: who does each step, what runs at once, where it loops
back and how it ends. "A chat's team runs by the recipe picked for it, else by its team's default."
Recipes are on the Agents page, tab **Recipes**.

[![Teams, recipes and discussions: a team's stages, a lane between teams, and a recipe's steps, loops, candidates and Evolve](../diagrams/teams.svg)](../diagrams/teams.svg)

*Teams, recipes and discussions in one picture.*

## Making a recipe

- **+ Draw a new recipe** starts an empty one.
- Pick a ready recipe and press **Copy it**. Ready recipes cannot be changed: "A ready recipe: copy it
  to change it."
- **Or write it**: describe the recipe in a sentence and press **Make it a recipe**. The note
  under it says which model it asks first ("Asks Balanced: Local · qwen3"). It asks, each once
  and in turn: the balanced tier's models, then the fast and the strongest tier's, then the
  Orchestrator's model in the chat you are in (the one its model picker chose), then the model
  your newest chat ran on - passing over one whose server is not running, and never a CLI that
  keeps its tools. If one does not answer, the next is asked. Where none answers, it names every
  model it tried, each with why, and how to fix it ("No model answered: Local · qwen3 (not
  running). Start Local on the Models page, give a model a tier there, or pick a model in the
  chat."). The model draws the recipe in the editor; nothing is saved until you save it.
  The sentence may ask for [Candidates or Evolve](#candidates) on a step ("Coder, then Reviewer; let
  3 coders try it and keep the best", "evolve the code until it scores 90"): they are drawn only when
  asked, on the step that does the work, with the usual numbers where the sentence gives none.

The list starts with five ready recipes: Feature, Bugfix, Quality check, Docs and Evolve. Nine more
wait folded under the list, in **More ready recipes (9)**: Review only, Integration, Model change,
Pipeline change, Infra change, Research, Spec, Analysis and Upkeep. Open it: each shows its steps and
how many agents it opens, as the list does, with **Add** beside it; **Add all** at its foot adds every
one. "Added: Spec." says what came; an added recipe is a ready one like the five - copied, never
changed, deleted again if you like. The [Recipe cookbook](recipe-cookbook.md) describes all fourteen.
An install upgraded to 0.1.12 keeps any of the nine that a team, a chat, a project or an away night
names, or that is no longer as KOLONİ made it ([Upgrade notes](../reference/upgrade-notes.md)).

## Deleting a recipe, and bringing the ready ones back

Every saved recipe has **Delete** over the board - a ready one, one of yours, and a folder's. It asks
again first, naming what goes with it: "Delete Feature? Web app will have no default recipe. You can
add it again from More ready recipes." (a folder's: "Its file in .koloni/recipes goes too."). Press **Delete
recipe**, or **Cancel**. A recipe in use is deleted all the same:

- a team that ran by it by default has no default recipe - its lead splits the work itself until you
  give it another;
- a chat that picked it runs that team by the team's default recipe from then on;
- a project's new chats that named it run that team by its default recipe too;
- a turn already running by it finishes by the recipe as it started;
- a chat that ran by it still shows what ran, its steps and agents, on its turns.

A ready recipe still cannot be changed (copy it), but it can be deleted. A deleted one joins the
others in **More ready recipes** under the list - one you deleted and one you never had are the same
there. **Add** puts it back, drawn as today's KOLONİ draws it, and gives Web app, Quality and Docs their
own default again (Feature, Quality check, Docs) where they have none. It never changes a recipe that
is there: where one of your own recipes has a ready recipe's name, that ready one is not offered, and
**Add all** says so ("Evolve is not added: your own recipe “evolve” has that name.").

Each recipe in the list, and in the chat's recipe picker, says how many agents a run of it opens,
counted from its drawing: "Feature · 3–7 agents" - the fewest where no review finds a problem (a
step that runs only on a problem left out), the most where every loop goes back all its rounds. A
team's experts or stages count as one agent there, and the helpers a step's agents open are not
counted. The number is the recipe's alone: the Orchestrator, each team's lead and what KOLONİ's
own checks at the end of the turn open (a reviewer, the agent of a fix round) come on top of it - a
one-step recipe says "1 agent", and a turn of it may open several more.

## The parts of a recipe

The toolbar adds parts to the drawing: **+ Step**, **+ All at once**, **+ Candidates**, **+ Evolve**, **+ Loop back** and **+ Ask me**. **+ Candidates** and **+ Evolve** attach to the chosen step ([Candidates](#candidates)). **Tidy up** lays the drawing out again.

**A step** says who does it:

- **The Orchestrator picks**;
- **The team's experts**;
- **A role**, with **At most** 1 to 5 agents;
- **A team's stages**.

A step of one role can have [Candidates or Evolve](#candidates) attached to it. Its **Who** then lists
the roles only, and another role keeps how many and their models.

A step can also have **Done when**, **Only if the step before found a problem**, **If it fails**
(ask me or stop), and **Ask me to approve its work before it goes on**. That last one gives a card with
**Go on**, **Ask for changes** and **Stop**.

Before a step that runs only if a problem was found, a test run that failed is a problem, whatever
the agent's report says. At any other review step it is one too where the report says nothing is wrong,
unless its **Already failing before** lines name every test that run says failed - with its file or
suite where the run gives them (a bare name only where no other failing test has it), and never one
the run's reproduce step showed failing: that is the bug. A later pass clears a failed run only where it
is the same command in the same folder, or a run of the same test tool in that folder that picks none of
its tests (`pytest` and `python -m pytest` are one tool): a narrower pass - a test name, `-k`, `::`, `-t`,
`--grep`, `-run`, `--filter`, tests left out (`--ignore`, `--deselect`), options of its own (`-c`,
`-o`, `--rootdir`, `PYTEST_ADDOPTS`) - clears no wider failure. A pass of files or folders clears it only
where it counted tests and every test the failed run names as failing is in one of them. A run that
never started its tests (the tool not found), one that runs none (`-h`, `--help`, `--version`,
`--collect-only`, a list of the tests, no tests found, or a summary that counts 0 passed and 0 failed)
and one whose exit is hidden (`; true`, `|| true`, a pipe after it) gives no verdict either way. In a step
with the id `reproduce` (Bugfix's first) the failing test is the work: the agent's report says it "fails
as it should". It is told to write and run that test itself and to open no other agent. In a recipe with no loop,
**Ask for changes** - and a fix round of KOLONİ's checks - goes back to the step after such a step
once it is done: the failing test it showed stays, and the fix goes again. Any other recipe with no
loop goes back to its first step.

A Tester at a review step, or any agent of a step with the id `test` or `tests`, passes only on a command
it ran that checks something. Where the project has a test command of yours (on the project map) and
the recipe changed code, that is a test run that really ran tests - its runner counted
some, or your own test command ran. Elsewhere a mere read (`ls`, `cat`, `git status`) checks nothing, nor
does `echo`, `true`, `cd .`, `sleep`, `python -c "pass"`, a `--version` or `--help`, or a test run that
ran none. Its task says so, and one that ran none does not pass - "it is a check that ran no test on
record". Where you declined its command,
the recipe stops at **Teams' work is ready**, "Not checked: you declined …", rather than sending the work
back. A reviewer that only reads (a Data analyst, a Performance engineer) passes on its report. (Where an
agent's CLI keeps its own commands off KOLONİ's record, its report is taken as it is.)

**All at once** runs steps side by side. It waits for **all branches** or for **the first one done**.

**Loop back** goes back to an earlier step, **at most** 1 to 5 rounds. **Ask for changes** gives a
recipe's loops their rounds again: your word is a new start. A fix round of KOLONİ's checks goes back
the same way but does not: a review whose loop ran out runs once more, and what it finds then is yours
on the card - it names the findings and offers **Fix the findings** - not another round of the loop.
Where a recipe's fixer loops back to its tests (Quality check, Upkeep) and those rounds ran out, KOLONİ
sends no fix round on top: it would only run the tests again. In **Integration**, whose one loop goes
back to Plan, a fix round plans again, has the experts check the plan, and stops before Build if they
find something again.

A **Room** step of a recipe drawn before 0.1.10 (rooms are gone) opens as an **All at once** group in
its place, with a step for each of its roles: they run side by side, as sub-agents, in the recipe's
copy. Its arrows and loops are kept. Each of its steps is named "<the step's name> · <role>". A Room step that reviewed (**no finding is
left**) becomes a review by each of its roles but one that does the recipe's work at a step of its own:
that one works in the group (a role does not check its own work); where every role does, all keep
reviewing and the recipe says which would check its own work. A Room step that ran only if the step before found a
problem now always runs: a group runs on no condition.

**Ask me** is an end: **Ask me, then in**, or **Tell me what was found**. Every recipe needs an end.

### The Checks step

Every recipe ends in a **Checks** step 🔒: what KOLONİ checks before the recipe's work is done
([What KOLONİ checked](../use/checked.md)). It stands between the step(s) that lead to the end and
the end itself ("Ask me, then in", "Take in", "Tell me"): the arrows go last step → Checks → end,
one Checks step before all of the ends, and it moves with them when you add or move a step (an end
no arrow comes to yet is drawn under it too, where the recipe will end). It cannot be
removed or dragged. KOLONİ runs its checks first, on the work in the recipe's copy, and only then asks
**Ready for you**: a fix round sends the recipe back to work, and work whose tests still fail after
the rounds is never offered nor taken in.

![The ready Bugfix in the editor - Reproduce it with a failing test, then Fix it - its locked Checks step between its last step and the end, and its panel set for the recipe with Tests, Review and Config ticked of Tests, Review, Docs, Diagrams, Data, Slides, Pages and Config (Scripts and Code style and types are further down the panel)](../images/recipe-checks-step.png)

Click it to choose:

- **Follow Settings** (the default): Settings' **After a change** (When the work is done) - Test and review, Tests
  only or Nothing - with its **Check by kind of work** and **Fix rounds**.
- **Set for this recipe**: **Tests**, **Review**, **Docs**, **Pages** (a changed page in KOLONİ's own browser at phone, tablet and desktop widths),
  **Config** (JSON, YAML and TOML files parse), **Scripts** (shell and PowerShell scripts parse -
  read, never run) and **Code style and types** (the project's own ruff, eslint, tsc and mypy, asked
  before one runs unasked, as in [Checked](../use/checked.md#documents-config-files-and-scripts)),
  each on or off (Config, Scripts and Code style and types start on), and
  **Fix rounds** - Settings', until it passes, 1 to 10, or **0 - check only** (a problem is said,
  nothing goes back to be fixed). A recipe saved with **Diagrams**, **Data** or **Slides** ticked
  (gone in 0.1.14) reads as before, those boxes left out.

A recipe that makes no code - a report, the docs - turns **Tests** off and its kind of work on: its
turn runs no tests and checks the documents it wrote; a fixable problem (a broken link) goes back
as a fix round, as a failing test does. With every check off, the answer says "Not checked: this
recipe's Checks step checks nothing". The choice is kept with the recipe - in a folder's
`.koloni/recipes/*.json` too, as its graph's `checks`.

The ready recipes come set: **Bugfix**, **Feature**, **Model change** and **Pipeline change** check
their tests and a review, **Docs** its documents and a review, **Evolve** its tests; the others follow
Settings. A recipe set for itself
checks so even in a project at **Nothing** - set its Checks step to **Follow Settings** to leave it
to Settings (a ready recipe cannot be changed: copy it, and set the copy's Checks step). Only a recipe you picked (**Teams for this chat**: Manual) can check less than
Settings say; one the Orchestrator picked (Orchestrator decides) only adds to Settings' checks
and takes the larger Fix rounds - it never turns them off. A recipe's turn follows its Checks step,
never the chat's **Test and review changes** switch. Rounds never stack: where the recipe's own
loop of test and fix ran out, the Checks step sends nothing back on top.

## Where a recipe is kept

Choose **Kept in KOLONİ, for every folder**, or **Kept in this folder's .koloni/recipes (in git)**. A
recipe kept in the folder travels with the project, but only recipes kept in KOLONİ can be picked under
**Teams for this chat** or as a team's default.

## How a recipe runs and ends

A recipe always runs under its team's lead, one team in the chat too and with the lead switched off
on the Agents page: the Orchestrator opens the lead with your message, and the lead opens each step's
roles in the drawing's order - the Orchestrator opening a step's role itself is refused and told to
open the lead. (A **/candidates** or **/evolve** message typed in the chat has no team: the
Orchestrator opens its candidates as ordinary agents, each on a branch of its own.) The team works in one working copy, step by step. When the work reaches its
end, the **Teams' work is ready** card asks whether to take it into the project: **Take in**,
**Fix the findings** or **Ask for changes**. See [Ready and approval cards](../use/ready.md).
Below Full auto, where the work wrote tests of its own and the project's test command is one the
Orchestrator named, not yours, that command is not run after **Take in** - it runs only on a card of its
own, and none can be shown there (at Full auto too, where its judge would ask): the chat says so, and the
work waits on its own card ("not run: … - and no card can be shown here: make it your own test command on
the project map …"), where **Take in** takes it without that check. To have it run, write it as your own
test command on the project map (Project page › Tests and git).

At **Full auto**, the work is taken in without the card, unless a team failed or a check was skipped.

[![The recipe engine: steps, all at once, a review and a fixer, loop back for up to 5 rounds; blocking findings and suggestions; candidates and Evolve; Ask me cards; an end and the Ready for you card with Take in, Fix the findings and Ask for changes](../diagrams/recipe-engine.svg)](../diagrams/recipe-engine.svg)

*How a recipe runs, loops and ends. ([full size](../diagrams/recipe-engine.svg))*

## Candidates

**Candidates** give a step's job to 2 to 5 agents of its role, each in its own working copy; the best
one's work goes on. **Evolve** is Candidates round after round: each round's best is kept until a later
one beats it. Both are attached to a step - the step stays a plain step of its role.

Choose a step and press **+ Candidates** or **+ Evolve** in the toolbar. It is drawn left of its step as
a comb: one cell a candidate, one row a round, and a plate with its words ("Candidates · 3 candidates ·
best one goes on", "Evolve · 3 candidates a round · up to 4 rounds · target 80"). A new Candidates has 2
candidates; a new Evolve has 3, a target of 80 and the rounds of Settings' **Evolve rounds**
([Settings](../settings.md)).

![The ready Evolve in the editor: its step Try it three ways with Evolve attached, drawn left of it as a comb of 3 cells across and 4 rows with its plate "Evolve, 3 candidates a round, up to 4 rounds, target 80"; the comb chosen, and its panel on the right with How many, Models, Rounds (up to 4 rounds, as in Settings), Target 80 (a measure command's number - with none, the Judge's score) and On step](../images/recipe-evolve-attached.png)

Click the comb (or the step's **Attached** row) to open its panel:

- **How many**: 2 to 5 candidates;
- **Models**: **Auto, the Orchestrator picks**, **Same model** or **I pick each** (a provider and model for each);
- Evolve only: **Rounds**, up to 2 to 6 rounds in all, the first one too ("as in Settings" where it is
  Settings' number), and **Target** (0 to 100; empty: every round runs);
- **On step**: move it to another step;
- **Take it off**: the step is a plain step of its role again.

To move it, drag the knob at the end of its stem onto another step, or choose the step in **On step**.
To take it off, press **✕** on the chosen comb, **Delete** on it, or **Take it off** in its panel.

A step cannot take one, and the tool says why, where:

- it is not one role's (choose its role in **Who** first);
- it only checks (**Done when** no finding is left): attach it to the step that does the work;
- it has one already, or it loops back to itself;
- for Evolve, it is in an **All at once** group (its rounds go round on their own), or it loops back already;
- for Candidates in a group, the group has one already, or goes on once the first branch is done.

Each candidate's work is scored by the project's **Measure command** ([the Project page](../use/project-page.md#tests-and-git)):
a command whose last line of output is a number from 0 to 100 - in an Evolve with none, by the Judge
(below). In its own copy KOLONİ also runs the test
lines its end check would run for that change, asked about as the end check asks (your own test command
with no card; one the Orchestrator named, on its card once a turn), one run at a time; where that needs
no card, a failure is run again on the work the round started from, and one that fails there too is not
held against it. A card
then lists, for each candidate, its score and KOLONİ's words on it - "Coder (Local): 70 - related tests
passed: 2; 1 file, +4 −0" - and asks which candidate's work goes on. "tests not run (…)" is not known, never
passed; flags such as *deleted a test* or *changed a test file* are said beside it (see
[Candidates from the chat](../use/candidates.md#what-happens)). **KOLONİ's gate** puts out of the pick
a candidate that did not finish, changed nothing, or has new failures against the start; the rest are
ordered by code - an own time-out or failures not checked against the start last, then the score, a
whole pass with no flag, no flag, the [Judge's word](../use/candidates.md#what-happens), the smaller
change, the first opened - and the card says KOLONİ's pick and why ("KOLONİ's pick: Coder 2, because it
has the highest score"), a recommendation - none where only the size or the order opened tells them
apart; its buttons are those that passed, the pick first. The built-in **Judge** role's model is asked
where two or more with no flag are level on all the rest - no score or the same, tests alike: once below
Full auto (its order the card's recommendation), twice at Full auto, the second in the opposite order.
At Full auto KOLONİ's pick goes on with no card only where a score separates it - strictly the highest
of those that passed - or the Judge put it first in both orders, and it has no flag (a changed test
file or a changed measure script is one; new tests appended to a test file that was there are
not); every other case is the card, which the Orchestrator answers.
Each round of an Evolve asks the Judge on its own, at most twice - the work kept is read in the same
request where the Judge scores the round. Where
none passes, Evolve's next round starts (or the work kept goes on); else nothing goes in, and the one
with the fewest new failures can be held for you. A candidate whose work was picked takes no more
messages. A candidate's copy no pick
brought on - one that failed, or each one after **Stop** on that card - stays a kept copy of its own in
[Ready for you](../use/ready.md), yours to take in or discard: a later turn never takes one of them in for you.

Candidates work apart: none is given another candidate's notes, messages, report or findings - nor what a
helper one of them opened wrote -, a message from one to another is refused, and none joins a discussion
with another. A candidate writes no shared file and keeps nothing in the project's memory (it says what it
learned in its report); its notes reach the agent that opened it and the steps after its own. They still get the notes of the steps before theirs; the Orchestrator, and a team's lead that opened them, read everything. A next round of
an Evolve is given KOLONİ's round note (whose work went on, each candidate's score and the first sentence
of its report) and starts from the work kept - never the earlier round's own notes.

An Evolve tries again while the best score is below its target, and a new result replaces the kept one
only if it scores higher (on the Judge's scores it stops after two rounds in a row with nothing better
too). Its note of each
round, which the next round's candidates read, carries the same words: the pick's after its score, each
other's after its own line. The ready recipe **Evolve** works this way: three Coders try the job, each
their own way, for up to 4 rounds.

Only where no measure command is set (each candidate's line on the card says "no score (no measure
command)", and the work kept has no measure's number), the **Judge** scores Evolve's rounds (since 0.1.12) - with a measure command
set, Evolve works as before, a round the measure gave no number has none: each candidate that passed the gate with no flag - one alone too - gets a score from 0 to
100, a small model's reading of the diffs against the request, not a test ("70 by the Judge"). At Full
auto it is asked twice and a score is the lower of the two readings; below Full auto once, a
recommendation. From round 2 on the work kept is scored again in the same go, hidden among the new
work, every letter's change shown from the step's start, and the round's pick replaces it only where
it scores higher in each reading of that go - scores of two requests are never compared. The
target is reached only where every reading reaches it (with no target: 100); the rounds also stop
after two in a row with nothing better, in a recipe once the work kept's tests pass and the
Reviewer said MERGE of it before the pick (below), and - since 0.1.14, at Full auto where the Judge
is a model this was measured with (Codex gpt-6-luna) - once both readings name nothing missing in
the work kept, below a target too ("The Judge found nothing missing in the work kept in two
readings: no more rounds."); the round note gives the
Judge's words on what the work kept still misses, quoted, held back where they read like orders. At
most two Judge requests a round. Where the Judge gives no score (its role off, no model to ask, a limit,
an answer not read, the work changed after it was read, a file in the team's working folder changed
without going through KOLONİ) the round has none: no further round runs, and its card says why. Where every candidate that
passed has a flag, the round has no score, and a next round starts from the work kept where there is
one and the step's stop rules allow it. A step never sets
the Judge's numbers against a measure's. See
[Candidates from the chat](../use/candidates.md#with-no-measure-command-the-judges-score).

**The Reviewer before the pick** (since 0.1.12). In a recipe's Candidates or Evolve step - not one you
typed in the chat with `/candidates` or `/evolve` -, unless every way on from it to the end passes a
step of the recipe's own with the Reviewer role, and where the project's **After a change** is **Check it**, KOLONİ's read-only Reviewer looks at
the candidate the card would pick or recommend, after the gate, the order and the Judge, **in that
candidate's own copy**, before anything is picked. It is the end check's look, by the end check's rule:
a small change has none ("Coder: No review: a small change (3 lines, 1 files)"), a security touch gets
the Security reviewer too, and it reads and runs only what the end check's Reviewer may. A candidate
with a flag, or out of the gate, is never looked at.

- **MERGE**: the card says "Coder - the Reviewer: MERGE, before the pick.", and a pick that would go on
  with no card at Full auto still may - only where the Reviewer was shown all of the change as text
  and no candidate of the round was held. A look shown only part of it says so in the end check's
  words ("MERGE in the part it saw (0 of 21464 characters; not shown: a.py)") and is a card. A MERGE
  never makes a card into no card, and lifts no flag.
- **HOLD**: the candidate goes behind every other that passed ("KOLONİ's pick: Coder 2, because the
  Reviewer held Coder's work"), and the next is looked at once - **two looks a round at most**. A
  round with a HOLD is always a card: a HOLD demotes and asks, it never lets another go on unasked. The
  card says what the Reviewer found, in quotes as its words: "Coder - the Reviewer held it: "a.py:3
  divides by zero"." Both held at Full auto: the card, which the Orchestrator answers - or, with an
  Evolve round left, nothing of the round goes in and the next round starts, the findings in its note.
- **Not looked at** - the look failed or was stopped, its verdict could not be read, the
  Reviewer could not be opened (its provider works with tools of its own, a limit), two looks were had,
  or the work changed after the look: the card says so, and nothing goes on with no card.
- **No look at all**: "No review: the recipe has a review step after this one", "No review: After a
  change is Tests only" - said on the card.

Where the work picked was looked at and MERGE, shown whole, the recipe's copy held no change of its own
when that candidate's copy was made from it (so nothing a step before wrote, nor the work kept an
Evolve round started from), and what the recipe's copy holds after the pick is, byte for byte, what
was looked at and nothing else, the end check takes the look as the recipe's own review and does not
look again ("No review: the Reviewer looked at this work before the pick") - until anything there
changes, the Orchestrator going on after the recipe included. In an Evolve with no measure command the
rounds also stop once the work kept's tests passed in its copy and the Reviewer said MERGE of it ("The
work kept's tests pass and the Reviewer said MERGE before the pick: no more rounds." - only of work
unchanged since the look). What the Reviewer is: a model reading a candidate's work - what that
candidate's files say is data to it, yet a Reviewer can still be talked into MERGE by what it reads,
as at the end check; the look only ever demotes or asks, it never picks. And a
file a sibling's code planted in the copy reads as the candidate's own, and a candidate's code may
answer the Reviewer's test run otherwise than it answers the end check.

The card and the step's start say what the step can cost at most, from the recipe's own numbers: "At
most, each time the recipe comes to it: 6 agent runs (2 candidates × 3 rounds), 6 Judge requests, 6
Reviewer looks (2 a round, each one reviewer - two where the change touches security: 12 reviewer runs)
and each test command runs up to 9 times: once for each candidate and once on the starting code,
every round - besides the project's approved tests a reviewer may run itself." Where no look is due -
a review step of the recipe's own on every way after it, **After a change** is **Tests only**, the
recipe's Checks step has review off, or candidates you typed in the chat - the line counts none.
Candidates you typed in the chat say "each time they are opened" instead (**Ask for changes** and a
fix round open them again): "At most, each time they are opened: 2 agent runs (2 candidates × 1
round), 2 Judge requests and each test command runs up to 3 times: once for each candidate and once
on the starting code, every round."

A later review step whose findings send the work back to a step of candidates starts that step anew:
its work kept from before is let go, as **Ask for changes** does (before 0.1.12 the new candidates had
to beat it).

A recipe made before this opens the same way: a step of candidates shows its comb, and one that went
round itself shows an Evolve. Nothing in a recipe or its file changes: Evolve is still kept as a step of
candidates with a loop to itself ([Formats](../reference/formats.md)).
