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
- an answer already running by it finishes by the recipe as it started;
- a chat that ran by it still shows what ran, its steps and agents, in its answers.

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
counted. The number is the recipe's alone: the Orchestrator and each team's lead come on top of it - a
one-step recipe says "1 agent", and a run of it opens at least two more.

## The parts of a recipe

The toolbar adds parts to the drawing: **+ Step**, **+ All at once**, **+ Candidates**, **+ Evolve**, **+ Loop back** and **+ End**. **+ Candidates** and **+ Evolve** attach to the chosen step ([Candidates](#candidates)). **Tidy up** lays the drawing out again.

**A step** says who does it:

- **The Orchestrator picks**;
- **The team's experts**;
- **A role**, with **At most** 1 to 5 agents;
- **A team's stages**.

A step of one role can have [Candidates or Evolve](#candidates) attached to it. Its **Who** then lists
the roles only, and another role keeps how many and their models.

A step can also have **Done when**, **Only if the step before found a problem**, **If it fails**
(ask me or stop), and **Ask the Orchestrator to approve its work before the next step** ("Ask me" before 0.2.1; a
saved recipe keeps its mark). That last one raises no card of KOLONİ's: when the step is done, its lead is told to ask
the Orchestrator with its own question whether the work is approved, and goes on - or has the step done again - as the
Orchestrator answers. The Orchestrator answers from your words and instructions - "don't ask me along the way" is
enough - or asks you with its own question where you want to see or decide it yourself (while you are away, that
question goes on after your minutes: [Answering for you](../automation/answering-for-you.md#a-recipes-ask-the-orchestrator)).
While the lead's question to the Orchestrator for the step is open, the strip shows the step "asking the
Orchestrator" - a last step marked so on a row already done; till the lead ends, that step's role may be opened again
("write it again"), in a team of the chat or not. A step the lead went past unasked says so in the row's why, but not
where you stopped the work. A failed step's card still asks.
Where the next step has the same role as the marked one (Build it, then Polish it, both a Coder), an agent of that role
opened after the question takes the next step's place whatever the Orchestrator answered: a "build it again" is drawn
as Polish it, and the real polish runs outside the steps - KOLONİ cannot tell the two apart by the role alone
([known limits](../reference/known-limits.md#recipes)).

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
as it should". It is told to write and run that test itself and to open no other agent, and to run
the test command plain - no pipe, no `; echo` after it - since KOLONİ reads its exit code. Where it leaves
no failing test run of its own on record, or its test files changed after that run, KOLONİ says so to
its lead under its report and to Fix it under its task - "KOLONİ's record: Reproduce did not show a
failing test: …" - and the recipe goes on: the lead decides. (Until 0.2.1 a card asked you first.)

A Tester at a review step that ran no command of its own that checks something is told to its lead as a
fact under its report - "KOLONİ's record: Tester has no test run of its own on record", with "(the user
declined …)" where you declined its command - and the recipe goes on: the lead reads the report and
decides. Where the project has a test command of yours (on the project map) and the recipe changed
code, only a test run that really ran tests counts - its runner counted some, or your own test command
ran. Elsewhere a mere read (`ls`, `cat`, `git status`) checks nothing, nor does `echo`, `true`, `cd .`,
`sleep`, `python -c "pass"`, a `--version` or `--help`, or a test run that ran none. (Where an agent's CLI
keeps its own commands off KOLONİ's record, nothing is said.) A review that found nothing may say what
it checked in a `Checked:` line; whether it did or not, KOLONİ adds its own line under every report -
"What it did, from KOLONİ's record: read …, wrote …, ran …" - and the lead reads the two side by side.
(Until 0.2.1 a review with no `Checked:` line, or a test step with no test run, counted as a blocking
finding and sent the work back along its loop.)

**All at once** runs steps side by side. It waits for **all branches** or for **the first one done**.

**Loop back** goes back to an earlier step, **at most** 1 to 5 rounds. Where a loop's rounds ran out
and its review still finds something, the recipe goes to no next step and ends: its lead reports what
was found, and the Orchestrator decides - it may send the work back to the lead, or ask you.

A **Room** step of a recipe drawn before 0.1.10 (rooms are gone) opens as an **All at once** group in
its place, with a step for each of its roles: they run side by side, as sub-agents, on the lead's
branch. Its arrows and loops are kept. Each of its steps is named "<the step's name> · <role>". A Room step that reviewed (**no finding is
left**) becomes a review by each of its roles but one that does the recipe's work at a step of its own:
that one works in the group (a role does not check its own work); where every role does, all keep
reviewing and the recipe says which would check its own work. A Room step that ran only if the step before found a
problem now always runs: a group runs on no condition.

**+ End** adds the recipe's end, **Tell me what was found**: its lead reports, and what comes of the work
is the Orchestrator's to decide, as for any work. Every recipe needs an end. (A recipe drawn before 0.2.1
to end **Ask me, then in** reads as this one end.)

## Where a recipe is kept

Choose **Kept in KOLONİ, for every folder**, or **Kept in this folder's .koloni/recipes (in git)**. A
recipe kept in the folder travels with the project, but only recipes kept in KOLONİ can be picked under
**Teams for this chat** or as a team's default.

## How a recipe runs and ends

**A chosen recipe starts when the Orchestrator gives the work to the team's lead** - one agent, "Web app
lead", with your whole message, what you said of its steps too ("no spec", "a Tester in place of the UI
review": the lead leaves a step out). Where the Orchestrator does the team's work with the team's roles
itself instead (a one-line change, a question), the recipe is not used: it is told to say so in its
answer, and KOLONİ says it under the answer - "Web app's Feature recipe was not used in this answer: the
Orchestrator opened Coder, Tester itself." - and the team's box on the Canvas reads "recipe chosen, not
used in this answer". An agent you declined is not counted, nor is an answer that a report of the
recipe's own run woke; with two teams, each team's recipe is said apart. To have it used, say "use the
recipe" or "give it to the team's lead"; for a chat where you want small changes done without it, pick
**No recipe** for the team: then nothing is said. Where a
recipe ended with a step left out, nothing shown (a Reproduce with no failing test) or findings left,
the Orchestrator is told KOLONİ's record of it and to say it in its answer.

A recipe always runs under its team's lead, one team in the chat too and with the lead switched off
on the Agents page: the Orchestrator opens the lead with your message, and the lead opens each step's
roles in the drawing's order. **The recipe is the lead's instructions: KOLONİ refuses no role and no
order of work for it.** (What still holds is mechanics, not judgement: a step opens at most the agents
it draws; a branch KOLONİ stopped in a "first one done" race is not opened again in that turn; and an
agent on a CLI that works with tools of its own in the project itself - agy, say, a Reviewer with **Run
commands** there too - is no recipe step, since its work could not stay on the lead's branch.) It
shows where the work is - the strip on the Canvas -, says what it measured (above), and keeps what was
decided otherwise on record:

- a role a step does not name, opened by the lead, works as the row's agent in no step - drawn under
  the lead, not in a step's column -, its task saying why (the lead is told to say what and why there
  and in its report); one the Orchestrator opens itself - a team's role, or one your message names in a
  team with a lead (until 0.2.1 handed to that lead) - is the Orchestrator's own agent, in no team's row;
- **the row follows the lead.** Where the lead opens a role of a later step - the Coder with no spec
  written -, the row moves on to that step: the agent is that step's ("Build it" reads done when the
  Coder is back), and the steps passed over are drawn skipped. A role two later steps name moves it to
  the nearer one; a role of an earlier step, opened after the row moved on, does not take it back (only
  a drawn loop does, on a review's findings) - it is the row's agent in no step, and the why says so
  beside the step of its role: "Write the spec (Spec writer worked outside it)". The row moves only
  from a step not worked yet since the row came to it - nobody opened for it -, not for a role its step names itself (its place full, or an expert opened to
  learn at a Learn step - or right after one passed with no guide to learn), and not for an agent you
  decline: the row is back where it was. A step's role outside the chat's teams that the row moved
  past still opens, as the row's agent in no step. Two steps' roles asked for in one reply open
  together: the first the row takes is its step's, the other is in no step - said so in the why, and
  where its step comes next the lead is told that agent already worked in its role;
- a step left out or done another way has no agent of its own: when the lead ends, the strip draws it
  skipped and the row's why says "<step> was not run as a step" ("was not finished as a step" for the
  step it was at, where an agent of it ran), which the Orchestrator is told beside the lead's report.
  **A lead that ends with a report has reached the row's end**: the row is done, Report done, its why
  "UI review was not run as a step", and the Orchestrator is told "it finished, with" that; the next
  turn's note says it too. A lead that ended with no report, that opened no step's agent at all ("I
  could not do it"), that failed, or ended while its step's agents were still at work, and a row sent back
  for findings it did not fix leave the row stopped or failed, "Web app lead ended before its end:
  ..."; your Stop says "Stopped by you". A message after a done row starts the recipe anew, its lead
  opened again ("now do the UI review too"). A step marked **Ask the Orchestrator**: the lead reads its recipe with each such step marked ("Ask the
  Orchestrator: it approves its work before the next step") and is told the Orchestrator's approval comes before
  the next step - where it leaves the order past one, it asks first; a step it moved past without asking is named
  in the why: "Write the spec (the Orchestrator was not asked)", and one that ran and that it went past without
  asking too: "Write the spec: the Orchestrator was not asked". A step the row moved on to by its role is run as
  its step, and its lead is told to ask;
- a check only the role that did the work could fill is filled by that role, opened anew: the strip
  says "checked by its own writer" and the lead is told so (until 0.2.1 a "Who checks?" card asked).

(A **/candidates** or **/evolve** message typed in the chat has no team: the
Orchestrator opens its candidates as ordinary agents, each on a branch of its own.)

**The recipe's work is its lead's branch.** The lead works on a git branch of its own
(`koloni/web-app-lead-3f2a91`, made at the first change), whatever tools its role has; every step's
agents write in that branch's worktree, so the Reviewer reads the Coder's work there before anything
is merged. Where git holds no branch (no repository, HEAD on no branch, no commit yet) the team works
in the project itself, as any agent does there.

**The recipe runs on behind the answer.** The lead is an agent the Orchestrator opens in the
background, as any other ([Talking while agents work](../use/talk-while-agents-work.md#agents-in-the-background)):
the Orchestrator's answer ends while the lead runs the steps, and the lead's report wakes a new answer,
which reads it with its card's facts. That answer is not your word: a new role, a preference or a
higher level wait for yours, and a push goes in it only on the words of the message that started it
([as for any woken answer](../use/talk-while-agents-work.md#agents-in-the-background)), never on the lead's
report. **Stop** on the answer leaves the recipe running. The team's **Stop**, the lead's own **Stop**
and **Stop everything** stop it as your Stop on one agent does - its row says "Stopped by you", what its
steps wrote waits on the lead's card, and no answer wakes for it; the Orchestrator's `stop_agent` on the
lead stops it too. A step's agent still at work past its answer has its own **Stop** as well. A lead's
question to the Orchestrator holds the lead alone. A message you send meanwhile is answered on its own, and while the
lead still runs, that answer does not open it again: it sends the lead the new work (`message_agent`)
or stops it first. When KOLONİ closes, the row is interrupted and the lead's branch is committed on its
card; after a crash, what the lead's worktree held is a kept card of that worktree for your **Take in**
or **Discard** - not one the Orchestrator takes in, and nothing wakes.

**At its end the branch waits on one card.** When the recipe reaches its end the lead reports what
each step found and which tests ran, and its work waits on **one** card - the lead's - with the
branch's files. The Orchestrator reads the report and decides: it takes the branch in with
`take_in` (one commit into your branch; git's revert takes it out), sends it back to the lead
(`message_agent`: the lead goes on on the same branch), or asks you - judging by the report, as for any
agent's work: no test runs on the card. A branch that holds a file named as a secret (`.env`) is named to the Orchestrator: `take_in`'s first call says the names and takes nothing in, its next takes the work in.
You can always merge or discard the card yourself on [Ready for you](../use/ready.md). Nothing is
pushed. Once the work is in, the Orchestrator runs the main check, `run_checks`, where it judges the
tests worth running ([Checked](../use/checked.md)).

A recipe's end leaves its work to the Orchestrator's judgement, as any: `take_in`, back to the lead, or
asking you - KOLONİ does not lock `take_in` for it, nor make it ask. Where a recipe ended with findings
left or with nothing checked, KOLONİ says that to the Orchestrator too, beside the lead's report. The
card waits where a step changed a file. (Until 0.2.1 an end could be drawn **Ask me, then in**; it did
nothing since Auto-edit files went, and is gone: one end.)

Two teams in one chat: each lead has its own branch and its own card. Where both changed the same
lines, the second `take_in` says the branch does not merge cleanly, and the Orchestrator tells that
lead to bring its branch up to date first.

There is no **Teams' work is ready** card, no **Fix the findings** or **Ask for changes**, and no fix
round of KOLONİ's at a recipe's end (all gone in 0.2.0). The Orchestrator may open any of the chat's
roles - a Reviewer of the lead's card, a Coder for a finding left -, while a recipe runs too: such an
agent is its own, not the row's, and works where any agent of the Orchestrator's does - not on the lead's
branch: a Reviewer there reads the lead's work with git and is told its commands run in the project as it is
checked out.

[![The recipe engine: steps, all at once, a review and a fixer, loop back for up to 5 rounds; blocking findings and suggestions; candidates and Evolve; Ask the Orchestrator (the lead asks it, no card); at the end the lead's branch waits on its card, and the Orchestrator takes it in with take_in](../diagrams/recipe-engine.svg)](../diagrams/recipe-engine.svg)

*How a recipe runs, loops and ends: the lead's branch, its card, `take_in`. [full size](../diagrams/recipe-engine.svg)*

## Candidates

**Candidates** give a step's job to 2 to 5 agents of its role, each in its own working copy; the best
one's work goes on. **Evolve** is Candidates round after round: each round's best is kept until a later
one beats it. Both are attached to a step - the step stays a plain step of its role.

Choose a step and press **+ Candidates** or **+ Evolve** in the toolbar. It is drawn left of its step as
a comb: one cell a candidate, one row a round, and a plate with its words ("Candidates · 3 candidates ·
best one goes on", "Evolve · 3 candidates a round · up to 4 rounds · target 80"). A new Candidates has 2
candidates; a new Evolve has 3, a target of 80 and the rounds of Settings' **Evolve rounds**
([Settings](../settings.md)).

![The ready Evolve in the editor: its step Try it three ways with Evolve attached, drawn left of it as a comb of 3 cells across and 4 rows with its plate "Evolve, 3 candidates a round, up to 4 rounds, target 80"; the comb chosen, and its panel on the right with How many, Models, Rounds (up to 4 rounds, as in Settings), Target 80 (a measure command's number - with none, one round only) and On step](../images/recipe-evolve-attached.png)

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
a command whose last line of output is a number from 0 to 100. KOLONİ runs none of a candidate's tests
(since 0.2.1): each runs what it judges worth running with its own commands and says so in its report,
and the lead reads that report with KOLONİ's record of what it did under it.

Then KOLONİ picks, **with no card at any level**, as a session that tried a job several ways reads the
results and the numbers and picks. **KOLONİ's gate** puts out of the pick a candidate that did not
finish or changed nothing. Of the rest, one alone goes on; else
the one whose score is the highest - its own, and with no flag - goes on; else (no score, a tie at the
top, or the top one flagged) the built-in **Judge** role's model reads them once, each one's flags and
KOLONİ's record of what it ran shown to it as facts, and the one it scores highest goes on; where the Judge is not asked or does not count,
KOLONİ's own order picks (the score, no flag, the smaller change, the first opened). A flag - *changed a test file*, *changed what the measure
runs (measure.py)* … - keeps no candidate from the Judge: it reads the flag as a fact. The step's result tells
the lead each candidate's score, KOLONİ's words on it and the pick: "Coder 2 (Local): 85 - 1 file, +5
−1 · Coder (Local): 70 - … KOLONİ's pick: Coder 2, because it has the highest score." (see [Candidates
from the chat](../use/candidates.md#in-a-recipes-step)). The picked work goes into the lead's worktree and the
recipe goes on from it. A pick's line is no check: it is not in the answer's Checked section. Where none
passes, Evolve's next round starts (or the work kept goes on); else nothing goes in and the recipe stops
at the step. A candidate whose work was picked takes no more messages. Nothing on disk is deleted by
itself: a candidate's copy no pick took in - or one that stopped before its end - stays where it is,
the line says where ("Coder's copy stays at …: nothing takes it in"), and nothing takes it in for you.
Where the team works in the project itself (no git branch), the picked one's copy is left on disk the
same way, for you to copy from by hand ([A candidate no pick took in](../use/candidates.md#a-candidate-no-pick-took-in)).

Candidates work apart: none is given another candidate's notes, messages, report or findings - nor what a
helper one of them opened wrote -, a message from one to another is refused, and none joins a discussion
with another. A candidate writes no shared file and keeps nothing in the project's memory (it says what it
learned in its report); its notes reach the agent that opened it and the steps after its own. They still get the notes of the steps before theirs; the Orchestrator, and a team's lead that opened them, read everything. A next round of
an Evolve is given KOLONİ's round note (whose work went on, each candidate's score and the first sentence
of its report) and starts from the work kept - never the earlier round's own notes.

An Evolve tries again while the best score is below its target, and a new result replaces the kept one
only if it scores higher; it runs its rounds - one that beats nothing does not stop it. Its note of each
round, which the next round's candidates read, carries the same words: the pick's after its score, each
other's after its own line. The ready recipe **Evolve** works this way: three Coders try the job, each
their own way, for up to 4 rounds. **With no measure command an Evolve runs one round**, as Candidates
does: nothing would tell a later round better, and the Judge reads its candidates once, at the pick
("No measure command: one round only - …"). See
[Candidates from the chat](../use/candidates.md#evolve).

The step's start says what it can cost at most, from the recipe's own numbers: "At most, each time the
recipe comes to it: 6 agent runs (2 candidates × 3 rounds) and 3 Judge requests." No Reviewer looks
before the pick (since 0.2.0): a recipe that wants a review draws a Reviewer step after the candidates,
and the Orchestrator decides what of the lead's branch it takes in.

A later review step whose findings send the work back to a step of candidates starts that step anew:
its work kept from before is let go, as **Ask for changes** does (before 0.1.12 the new candidates had
to beat it).

A recipe made before this opens the same way: a step of candidates shows its comb, and one that went
round itself shows an Evolve. Nothing in a recipe or its file changes: Evolve is still kept as a step of
candidates with a loop to itself ([Formats](../reference/formats.md)).
