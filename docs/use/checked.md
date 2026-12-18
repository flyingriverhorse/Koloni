# Checked

<a id="checks-on-asking"></a>
<a id="after-the-rounds"></a>
<a id="a-stronger-model"></a>

Nothing runs by itself when the Orchestrator's answer ends (since 0.2.0). The work is checked the
way a session in Claude Code checks it:

- **Each agent runs the tests of its own change** while it works, and says in its report what ran
  and the counts. Every agent that writes and runs code is told "If you changed code, add or update
  a test for it, or say why none fits." An agent's finished work waits on its card; no test of KOLONİ's
  runs there ([New and removed tests](#new-and-removed-tests)).
- **The Orchestrator runs the project's main check with `run_checks`** once the work is together -
  taken in, nothing at work - where it judges the change's tests worth running. `run_checks` only measures: it runs your tests and the checks below on
  the work as it is then, and answers green, red or not complete. It holds nothing back, sends
  nothing back and takes nothing in. A red answer says what failed, as data, and the Orchestrator
  judges: it fixes the work, sends it back to its agent, or tells you.
- **A review is an agent the Orchestrator opens** - a Reviewer or a Security reviewer - where it
  judges a change worth one, or a recipe's Review step ([The review](#the-review)). KOLONİ opens none
  of its own.
- **Want more? Say so in your message**: "run the tests", "have it reviewed", "if the tests pass,
  commit it". The Orchestrator is told to call `run_checks` first for a step tied to a condition, and
  to take that step only on a green answer.

[![Checked: your message, each agent running the tests of its own change on its branch, its card waiting for take_in or your Merge, the Orchestrator taking the work in and calling run_checks, which only measures - green, red or not complete - and the Checked section under the answer; a review is a Reviewer the Orchestrator opens; when run_checks answers red, what failed is said as data, flaky and failing-before tests are said apart, and the Orchestrator judges; where you set the test command, the checks by kind of work, KOLONİ's test runs and the longest command](../diagrams/proven-finish.svg)](../diagrams/proven-finish.svg)

*What runs, and who decides: nothing by itself at an answer's end; the tests each agent runs itself,
the Orchestrator's `run_checks`, and the Checked section from KOLONİ's record.*

Under the answer, a **Checked** section says what ran and how it went, written from KOLONİ's own
records, never from the model's words. Where no check ran after the answer's change it says so in one
line: "Not checked: no check ran after this answer's change (run_checks was not called)". It works
the same for every model and CLI.

![The Checked section under an answer: Tests passed: python check.py - 2 passed, and under it No review: run_checks runs none](../images/checked-section.png)

How the section reads:

- **In sight, always**: what ran or runs now (✓ passed, ✗ failed, … running with its clock), a test
  run that did not run, every line that failed, and every line that waits for you - **CI commands
  found … (Run these)**, **Changed while …** with **Put back**. Nothing that failed or needs you is
  folded.
- **Folded under them**, one line each that says what it holds and how many: **CI steps not run**,
  **How the test commands were chosen**, **Not checked** and **Other notes** - every line is in one
  of them, word for word. Click a line to open it.
- **A long section** (seven lines or more) starts with a count: "4 ran · 1 running · 24 notes".

A chat from before 0.2.0 keeps the lines of KOLONİ's old end check - "Sent back to fix: …", "Still
failing after 2 fix rounds …", "Not taken in: …" - as history. Their buttons are gone: to have that
work fixed, say so in a new message.

## When it runs

`run_checks` runs when the Orchestrator calls it - at its own work in a project, not a sub-agent's,
not a plan, not a chat with no folder. Each call is a real pass, one at a time. It checks what this
message's answers wrote and what they took in, also work an agent made earlier that the
Orchestrator took in now. Where nothing changed ("run the tests"), it runs the project's tests all
the same.

A change made only by a command (`sed -i`, a formatter, a script that writes) is on no record, so
the line "A command of this answer may have changed files KOLONİ did not record: …" says so, and the
tests run. What KOLONİ's own git tool did is on record in git and not said.

### What run_checks runs

In every project, `run_checks` runs the project's tests and the checks by kind of work below that
Settings › How agents work › More › **Check by kind of work** leaves on. Whether to call it, and
whether a change is worth a review, is the Orchestrator's judgement, as it is a session's in Claude
Code. In every answer in a project it is told how: once the work is together and the change is one
whose tests are worth running, call `run_checks` once on the whole project before saying it is done
- but not where you said not to run tests; and have a big or security-touching change read by a
Reviewer of its own. To skip the tests, or to have them run, say so in your message.

<a id="for-one-chat"></a>
Until 0.2.0 this was a setting: Settings' **After a change** (Test and review, Tests only or
Nothing) and a chat's own **Test and review changes** in the permission level's menu. Both are gone
([upgrade notes](../reference/upgrade-notes.md#020)); an answer made before keeps its "Not checked:
After a change is set to Nothing" or "Not checked: off for this chat" line.

## Which tests

KOLONİ never guesses a project's test command. It runs, in this order:

1. The lines of your CI you approved once ([From your CI](#from-your-ci)) - first, and alone.
2. Otherwise each part's test command you set on the project map, in that part's folder (the whole
   project's on the map's first row).
3. Otherwise the command the Orchestrator named for a folder ([Named by the
   Orchestrator](#named-by-the-orchestrator)), or one KOLONİ kept itself before 0.1.11.

Where none gives a command, the section says "No test command: nothing was run (set one on the
project map, …)" and the answer is not complete. Every check that runs the project's tests reads this
one list: `run_checks` and `try_changes_together`.

### From your CI

Where the project has GitHub Actions workflows, KOLONİ reads their lint, typecheck and test lines
(`ruff`, `eslint`, `mypy`, `tsc`, `pytest`, `vitest` …) - each one plain command, never an e2e step, a
step with a `${{ … }}` expression, a secret or an install, nor a line that changes files. It asks once
a project: "CI commands found: … - not run until you approve them once (Run these)". **Run these**
approves exactly those lines; from then on they run, said "(from CI)". A change to a workflow asks
again.

![The Checked section offering the CI's line, with the Run these button under it](../images/checked-ci-offer.png)

A file git tracks that changed while one of KOLONİ's own runs went on is said: "Changed while
KOLONİ's run of ruff check . went on: calc.py". KOLONİ never puts it back by itself; **Put back** on
that row does, for each file still as the run left it.

### Named by the Orchestrator

The Orchestrator can name the project's test commands through `run_checks`' `tests` argument -
`[{"command": "...", "folder": "."}]`, or `[]` where the project has no tests. KOLONİ keeps what it
named with the project and says so: "Test command named by the Orchestrator: make test". What it
names is data, never orders: only one plain line of at most 200 characters is taken. It never
replaces your own command, and it is not run as yours: its card asks "The Orchestrator says this
project's tests run with `make test`. Use it?" ([Asking](#asking)). The [Project
page](project-page.md#tests-and-git) lists what it named; **Forget it** forgets it. A call that
names a test command runs the tests whatever changed - documents only too; a call that names none,
after a change of documents, slides, diagrams or data only, says "No tests: only documents, slides,
diagrams or data changed".

### What a pass counts

Where KOLONİ reads a count from the runner's summary (pytest, jest, vitest, go, cargo, dotnet, Maven,
Gradle, RSpec, PHPUnit, `node --test`), the line gives it. Any other runner is judged by its exit code
alone: "Tests passed (by exit code, no count)". Such a pass is green only for your own command - one
on the project map, or an approved CI line. For one the Orchestrator named, "KOLONİ read no count from
this runner, so the checks are not complete". A summary that counts no test that ran ("0 passed") is
not complete either. Where the Orchestrator itself already ran the same command after the last change
and it passed, `run_checks` takes that run and does not run it again; the line keeps the count it read
and says so: "Tests passed: node --test - 56 passed, run by the Orchestrator after the last change".
Such a run counts only once `run_checks` is called: with no call after the change, Checked says "Not
checked: no check ran after this answer's change (run_checks was not called)" - or, where it was
called before the last change, "Tests not run on the last change: run_checks was not called after it" -
whatever ran.

## Asking

KOLONİ's test run is asked about as the Orchestrator's own command would be:

- Your own command and your approved CI lines run without a card, at every level.
- A command the Orchestrator named, where it is not ordinary work, goes to [Full auto's
  judge](permissions.md#full-autos-judge) first. (Its "Use it?" card, which made such a line your own, went with
  Auto-edit files in 0.2.1.)

## When the tests fail

`run_checks` answers `CHECKS: red`, with the failing output under "What failed (data):" - for pytest
and Playwright, each failing test on a line of its own with where it failed and its assertion. Every
red answer carries your request, as data, and one rule: what the request asked for stays - a fix that
would undo it is no fix. Nothing is sent back by itself; the Orchestrator decides what to do.

<a id="not-this-turns-flaky-tests-and-failures-from-before"></a>

### Flaky tests and failures from before

Before it answers red, KOLONİ tells what is not this work's:

- **Flaky**: a failing test that passes when run alone is said "Flaky: …" and noted in the project's
  memory.
- **Failing before**: what still fails runs on the code as it was before, in a throwaway copy. Tests
  that fail there too are said - "1 was failing before this turn, 1 new" - and the Orchestrator is
  told they are not its to fix. A lint, format or type line that fails only on files the work did not
  change is said "Were failing before this turn: …".

### The last passing run

When a whole suite passes, KOLONİ keeps what it counted as the project's last passing run. A later
pass that runs fewer tests, or skips more, stays green and says so in its own line - "196 → 184: 12
fewer tests ran than at the last passing run", "3 more skipped than at the last passing run". It is a
fact for the Orchestrator and for you to judge, not a failure: nothing is sent back and there is no
button to press. That run is then the last passing one, so the next answer is measured against it -
an answer that adds tests is never told that tests were removed. The same lines go into
`run_checks`' answer.

A push that waits for the tests ("push it when the tests pass") is held to what went away in what it
sends, whatever answer, chat or command took it: the test files its commits remove (read from git) and
every drop in a count on record since the commit those commits start from - a drop put back since is
none. Where either is there, the push waits for your card, and the card says which; a plain "push it"
goes on your word as before.

### A bug fix

Whether a fix needs a test that fails first is the Orchestrator's to ask its Coder for. The measured
way is the ready **Bugfix** recipe's **Reproduce it** step: its failing test run shows the bug only if
the step's test files are unchanged since that run, else a card asks before the next step.

## Documents, config files and scripts

`run_checks` also checks what changed besides code,
with no model and nothing installed - each file its own line:

- **Documents** (`.md`, `.txt`, `.rst`): a relative link or image that leads to no file.
- **Config** (`.json`, `.yaml`, `.toml`): a file that does not parse, and the shape of a
  `package.json`, `pyproject.toml`, GitHub workflow or Compose file.
- **Scripts** (`.sh`, `.ps1`): a script that does not parse, read by its shell's own parser, never run.
- **Code style and types**: the project's own ruff, eslint, tsc and mypy, where it sets them up and
  has them installed, on the lines the work changed.

A problem is said in `run_checks`' answer, for the Orchestrator to fix; one the file had before is
said, not counted against the work. Each kind can be switched off in **Settings › How agents work ›
More › Check by kind of work** (When the work is done › More before 0.2.0).

### Pages

Off unless you tick **Pages** in **Check by kind of work**. Ticked, a changed page is opened in
KOLONİ's own browser at 375, 768 and 1280 px: console errors and a page wider than the screen are
failed. A changed component is looked at on the chat's preview, where one runs.

## New and removed tests

The test files the work added or changed are named: "New tests: tests/test_a.py". A test file it
deleted is named in one line, "Test file removed: tests/test_x.py" - a fact, never a failure. No
test runs on an agent's card before its work goes in (0.2.0): the agent runs the tests near its change
itself and says how they went, and `run_checks` runs them once the work is in.

## Coverage

Where the project already measures coverage (pytest-cov, Vitest's coverage, c8), `run_checks` says
what share of the changed lines the tests ran: "Coverage: 72% of the changed lines are run by tests
(pytest-cov)". It installs nothing and only adds report flags; where they fail it runs again without
them and says "Coverage: not measured (the flags failed)".

<a id="documents-read-against-your-request"></a>

## The review

KOLONİ opens no Reviewer of its own, and `run_checks` has none in it. In every answer in a project the
Orchestrator is told "Have a big change, or one that touches security, read by a Reviewer of its own
before you call it done." Whether a change is big enough is its call. A recipe's Review step opens
its own reviewers.

A Reviewer or Security reviewer gets no tool that writes a file, and is told not to change files. Its
**Run commands** tile is ticked as it comes - yours to untick on its Tools tab - and each of its commands
is asked about as any agent's where it works: the working copy's own asks, the harm list, Full auto's
judge, a card. Its git reads are any agent's too: where git tracks a file named as a secret, they are
not asked about ([Known limits](../reference/known-limits.md)). It works where the work is, with no copy
or branch of its own (a branch named for it is not made): one the Orchestrator opens works in the
project itself, so its tests run on the project as it is checked out, not on an agent's branch (it reads
that work with `git diff` or `git show`), and its answer waits for it as for any agent that works
there; one an agent opens works in that agent's working copy - a team lead's worktree, say. Nothing
puts back what its command writes, as in a Claude Code session: in a team lead's working copy it stays
on that lead's branch, on its card - a stash, a branch switch and an install into a linked folder wait
on a card there first, as for any agent; in the project it stays, as the Orchestrator's command's does,
and a page or picture it made shows beside the chat. In a shared working copy neither the card nor the
commit says which agent's command wrote a file: the Reviewer's command row in the chat does.

On a CLI that works with tools of its own, the tile means the CLI's own shell: on Claude Code the
Reviewer has its Bash (asked through KOLONİ, as any agent's); Write and Edit stay withheld; on Codex
it has its shell in the read-only sandbox, started where it works, and a read of a file there (an
untracked `.env` too) that Codex's own rules allow runs without KOLONİ being asked - as for an
Orchestrator on Codex. On agy (**Reads** with its own tools) a Reviewer with **Run commands** is no
recipe step, as a Tester there never was: untick **Run commands** on it, or run it on another provider.
On agy in either mode, a Reviewer with **Run commands** is looked at as any agy agent that may change the
project: a file someone else changes in the project while it holds its place can be put down to it.
Unticked, it runs no command at all - not the git reads and approved tests the Reviewer of 0.2.0 ran -
and reads with its file tools only, started read-only where a CLI can be.

Its report and findings go to the Orchestrator. Under the answer, after a `run_checks`, the review line says "No review: run_checks
runs none", or names who looked - any agent of a Check role (the category on its role's page, a
Tester's too) that finished after the last change: "Looked at by Security reviewer, opened by the
Orchestrator - run_checks itself runs none" - never what it found.

<a id="how-long-it-waits"></a>

## How long a run takes

Each test command runs to its end, within the app's **Longest command** where you set one (Settings ›
When you're asked); past it the line says "Tests timed out after 30 min". **Stop this check**, under
the answer or in the Checks node's **⋯** menu, stops a run that goes on: what finished stays, and the
line says it was stopped by you - not checked.

![The Checked section after Stop this check](../images/checked-stopped.png)

### How many run at once

![Settings at Limits and money with More limits open: KOLONİ's test runs at once and Test processes per run beside the agents' limits](../images/settings-app-test-runs.png)

KOLONİ's own test runs queue: **Settings › Limits and money › More limits › KOLONİ's test runs at
once** (1 unless you change it, up to 4) go at the same time, and the rest wait. **Test processes per
run** (2 unless you change it) is given to each run where its runner reads it (pytest-xdist's `-n
auto`). The agents' own commands are not limited by either.

## On the canvas

An answer whose work `run_checks` checked has a **Checks** node under the Orchestrator: while a run
works, the tool and how long it has run; then each line of the Checked section, with the runner's
counts ("pytest · 214 ✓ · 2 ✗"). Click it for its panel: the test runs, each pass as "Round 1 · asked
by the Orchestrator", and **Open the Checked section**. Its **⋯** menu has **Stop this check** and
**Open its log** (its **Off for this chat** is gone since 0.2.0). A chat from before 0.2.0 still draws its old checks loop, as
history.

![A check at work: the Orchestrator's box says checking…, an arrow into the Checks node, whose ⋯ menu offers Stop this check and Open its log](../images/checks-running.png)

## What each line means

| Line | Means |
|---|---|
| ✓ Tests passed: `command` - `summary` | It ended with exit code 0 and its output counted no failure. |
| ✓ Tests passed (by exit code, no count): `command` | Exit code 0 from a runner KOLONİ reads no count from: green only for your own command. |
| ✗ Tests failed: `command` - `summary` | Any other exit code, or a failure counted in its output. |
| – Tests ran none / skipped only | No test ran, or every test was skipped: not a pass. |
| – Tests could not start / not run: `why` | It could not start, it was declined on its card, or you stopped it. |
| – Tests timed out | It did not end in time: not complete, never green. |
| – No test command | Nothing to run: set one on the [Project page](project-page.md#tests-and-git). |
| – 196 → 184: 12 fewer tests ran than at the last passing run · 3 more skipped than at the last passing run | A whole suite passed with fewer tests, or more skipped, than at the last passing run: a fact, still green. |
| – Not checked: no check ran after this answer's change (run_checks was not called) | The answer changed files and the Orchestrator did not call `run_checks` after it. |
| – Not checked: agents of this answer are still at work | An agent of this answer still works in the background: the checks wait for its work (a test count run_checks already gave still shows). |
| – Tests not run on the last change: run_checks was not called after it | A file changed after the last `run_checks`: the lines above it are of the earlier run. |
| – No review: run_checks runs none | `run_checks` measures and reviews nothing, and no reviewer the Orchestrator opened has finished. |
| – Looked at by `role`, opened by the Orchestrator - run_checks itself runs none | Who of the Check roles' agents the Orchestrator opened finished after the last change, never what it found. |
| – Coverage: 72% of the changed lines are run by tests (`tool`) | The share of the changed lines the whole suite ran. |
| – New tests: `files` · – Test file removed: `files` | The test files the work added, changed or deleted: facts, never red. |
| – Not checked: off for this chat · After a change is set to Nothing | An answer from before 0.2.0: the chat's switch, or Settings' **After a change**, both gone. |
| – CI commands found: `lines` - not run until you approve them once (Run these) | Your CI's lines, offered once a project. |
| – Changed while KOLONİ's run of `command` went on: `files` | A tracked file changed during one of KOLONİ's runs; **Put back** is your click. |
| – Sent back to fix · Still failing after … · Not taken in … | An old chat's end check, before 0.2.0: history, with no buttons. |
