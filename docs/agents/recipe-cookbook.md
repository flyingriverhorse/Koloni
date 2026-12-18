# Recipe cookbook

The ready recipes KOLONİ comes with. Five are in the Recipes tab's list from the start: **Feature**,
**Bugfix**, **Quality check**, **Docs** and **Evolve**. The other nine wait under the list in **More
ready recipes**: add one there (**Add**) before you pick it ([Making a recipe](recipes.md#making-a-recipe)).
Ready recipes cannot be changed, but can be deleted and added again
([Deleting a recipe](recipes.md#deleting-a-recipe-and-bringing-the-ready-ones-back)); press **Copy it** on
the Recipes tab to make your own from one. "Review" means the step is done only when it has no findings. Every
recipe's work is its team lead's git branch: at the end it waits on the lead's card, and the lead
reports what was found - a recipe is the lead's instructions, and what comes of the work is the
Orchestrator's to decide (`take_in`, back to the lead, or asking you). Every recipe has one end since
0.2.1; **Ends** below says what each did before: **in** (**Ask me, then in**, gone) or **report**. **Agents** is how many agents a run opens, as the Recipes tab
counts them: the fewest where no review finds a problem, the most where every loop goes back all its
rounds. The Orchestrator and the team's lead come on top
([How a recipe runs and ends](recipes.md#how-a-recipe-runs-and-ends)).

| Recipe | Steps | Loops back | Ends | Agents |
|---|---|---|---|---|
| **Feature** | Write the spec (Spec writer, asks you to approve) → Build it (Coder) → UI review (UI designer, review) | UI review → Build it, 2 rounds | in | 3–7 |
| **Bugfix** | Reproduce it with a failing test (Debugger) → Fix it (Coder) | — | in | 2–2 |
| **Review only** | at once: Reviewer, Security reviewer, UI designer, all reviews | — | report | 3–3 |
| **Integration** | Learn (the team's experts) → Plan (Planner) → Experts check the plan (review) → Build (Coder) → Test (Tester, review) | check → Plan, 2 rounds | in | 5–9 |
| **Quality check** | Run the tests (Tester, review) → Find and fix the cause (Debugger, only if a problem was found) → at once: Code review (Reviewer), Security review (Security reviewer) | fix → tests, 2 rounds | report | 3–8 |
| **Model change** | Plan the experiment (Data scientist) → Experts review the plan (review) → Build it (ML engineer) → Compare the metrics (Model evaluator, review) | experts → plan, 1 round; metrics → build, 2 rounds | in | 4–10 |
| **Pipeline change** | Change the pipeline (Data engineer) → Check the data quality (Data analyst, review) | quality → change, 2 rounds | in | 2–6 |
| **Infra change** | Change the infrastructure (DevOps) → at once: Security review (Security reviewer), Performance review (Performance engineer) → Review it (Reviewer, review) | reviews → change, 2 rounds | in | 4–10 |
| **Docs** | Write the docs (Docs writer) → Review it (Reviewer, review) | review → write, 2 rounds | in | 2–6 |
| **Research** | Find it out (Researcher) → Sum it up (Summarizer) | — | report | 2–2 |
| **Spec** | Break it into tasks (Hive keeper) → Write the spec (Spec writer) | — | report | 2–2 |
| **Analysis** | Analyse the data (Data analyst) → Review the analysis (Reviewer, review) | — | report | 2–2 |
| **Upkeep** | Update the dependencies (Dependency keeper) → Run the tests (Tester, review) → Find and fix the cause (Debugger, only if a problem was found) | fix → tests, 2 rounds | in | 2–7 |
| **Evolve** | Try it three ways (Evolve attached: 3 Coders as candidates a round, target score 80) | its own rounds: up to 4 in all | in | 3–12 |

## Which team runs which

Each ready team has a ready recipe as its default: Web app runs **Feature**, Quality **Quality check**
and Docs **Docs**. The other ready recipes are no ready team's default since 0.1.10: pick one for a
team in **Teams for this chat** (**Manual**), or make it a team's **Default recipe** on the Agents
page - **Bugfix** for a team with a Debugger, a Coder and a Tester, **Spec** for one with the Hive
keeper and a Spec writer, and so on. All but Bugfix and Evolve are added from **More ready recipes**
first: until then no picker offers them.

In Bugfix the Debugger only shows the bug: it writes a test that fails because of it, runs it and
reports the failing output, and fixes nothing; the Coder's fix must make that test pass. Where it
fixed the bug anyway, Fix it still runs: the Coder is told the fix may be in, runs the test and
checks it. Its failing run counts only if the test files where it works - the team lead's worktree,
or the project itself where git cannot branch - are, at the step's end, exactly as they were when
that run ended - a test changed, restored or added after it shows no bug. Where no test of its failed on record, or
its test files changed since, KOLONİ tells the lead under its report and the Coder under Fix it's task -
"KOLONİ's record: Reproduce did not show a failing test: …" - and Fix it starts: the lead decides whether
to go on, have the bug shown again, or stop and report. (Until 0.2.1 a card asked you before Fix it.)
Bugfix has no review step of its own:
once the Orchestrator takes the lead's branch in, it runs the project's main check, `run_checks`, and it
may open a Reviewer of the lead's card first ([How a recipe runs and ends](recipes.md#how-a-recipe-runs-and-ends)).
Before 0.1.7 Bugfix had its own Test it and Review it steps; a copy of it you changed keeps its
steps - to have every change reviewed, copy Bugfix and add a Review it step.

Feature, Model change and Pipeline change have no closing review either (since 0.1.10). Feature's one
review is the UI designer's - a judgement of the screens; Model change keeps its experts' review of the
plan and the Model evaluator's metrics, Pipeline change the Data analyst's look at the data. Their
steps' agents run their tests, and the Orchestrator runs the main check once it takes the work in, as
for Bugfix. Before 0.1.10 Feature had a Code review, a Security review and a Test it beside its UI
review (6 to 16 agents), and Model change and Pipeline change a Tester and a closing Reviewer; a copy
you made keeps them.

If you renamed or removed a ready recipe or team, yours may differ.

See [Recipes and candidates](recipes.md).
