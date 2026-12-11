# Checked

A turn that changed code does not end on the model's word. Before the Orchestrator's answer
ends the turn, KOLONİ runs the project's tests once on the work as it now stands. Under the
answer a **Checked** section says what ran, how it went, and what was not checked. KOLONİ
writes it from its own records, not from the model's words, and no model is asked for it.

It works the same for every model and CLI.

How the section reads:

- **In sight, always**, in the order KOLONİ wrote them: what ran or runs now (✓ passed, ✗ failed,
  … running with its clock), a test run that did not run ("Tests not run: …", "No test
  command"), a review's findings beside its line, every line that failed, and every line
  that waits for you - **CI commands found … (Run these)**, **Changed while …** with **Put back**,
  **Not in this run: … waits in Ready for you**. Nothing that failed or needs you is folded.
- **Folded under them**, one line each that says what it holds and how many - click it to open
  it, again to close it: **CI steps not run** (the CI steps left out and why; the "and 12 more"
  counted in), **How the test commands were chosen** ("Test command named by the
  Orchestrator", "… changed by …", "Not taken as a test command"), **Not checked** (coverage not
  measured, spelling, a style tool not run, "No review: …", a check that was not run) and
  **Other notes** - every line is in one of them, word for word. A group of one line is not
  folded: the line stands as it is. What you opened stays open while the page is open.
- Several documents whose links were **all found**, one after another, are one line, **✓ Links:
  3 files, all found**, that opens on the files. A link not found stays its own line - in sight
  where the turn made it, under **Other notes** where it says "so before this turn".
- **A long section** (seven lines or more) starts with a count, so whether it all ran is the
  first thing you read: "4 ran · 1 running · 1 waits for you · 24 notes" - **failed** in red
  where a line failed, **not run** where a test run did not.

![The Checked section under an answer: Tests passed: python check.py - 2 passed, and under it the folded line Not checked · 2 (it holds No review: a small change and Not checked: a test for the change switched off in Settings)](../images/checked-section.png)

[![Proven finish: the Orchestrator's answer, the related tests, the whole suite (waited for where its last run took at most 30 s, else after the answer, a failure there said in the chat), the documents, diagrams, data, slides, config files and scripts, the project's own code style and type checks and pages (console, width, accessibility), a Reviewer's look (long documents read against the request), the live try, a test for the change, then Checked; a failure goes back as a fix round, then to a stronger model that says what is wrong first, and failing work is not taken in; apart from them, a sub-agent's own tests before its work is taken in; and where Settings sets each part](../diagrams/proven-finish.svg)](../diagrams/proven-finish.svg)

*What KOLONİ checks at a turn's end, and where you set each part. ([full size](../diagrams/proven-finish.svg))*

In order, the first check that sends work back ends the pass, and the Orchestrator's next answer is
checked again:

1. **The tests** - the ones related to the change first, the whole suite after the answer
   (before it, where the suite is known to take 30 seconds or less) ([Which tests](#which-tests), [Asking](#asking), [How long it waits](#how-long-it-waits)). What
   is not this turn's - a flaky test, one failing before - is told apart
   ([Not this turn's](#not-this-turns-flaky-tests-and-failures-from-before)).
2. **What it wrote besides code** - documents, diagrams, data, slides, config files and scripts,
   and the changed code by the project's own ruff, eslint, tsc and mypy
   ([Documents, diagrams, data and slides](#documents-diagrams-data-and-slides)), and, where you
   ticked **Pages**, a changed page opened in KOLONİ's own browser at a phone's, a tablet's and a
   desktop's width - its console, its width and its accessibility ([Pages](#pages)).
3. **A Reviewer's look** at a big or security-touching change ([The review](#the-review)); long
   documents are read once against your request
   ([Documents read against your request](#documents-read-against-your-request)).
4. **The live try**, once a turn: a changed command-line tool is asked for its `--help`, and a big
   change of screens is tried by a Tester on the chat's preview ([The live try](#the-live-try)).
5. **A test for the change**, where you ticked it: asked once where code changed and no test
   did ([A test for the change](#a-test-for-the-change)).

A failure goes back to the Orchestrator until it passes - while each round makes progress - or
as many times as **Fix rounds** says ([When the tests fail](#when-the-tests-fail)); then a stronger
model tries, and failing work is
never taken in ([A stronger model](#a-stronger-model)). **Checked** under the answer says it all,
line by line ([What each line means](#what-each-line-means)), and the canvas's **Checks** node
shows it ([On the canvas](#on-the-canvas)). A recipe's turn follows the recipe's own **Checks**
step ([The Checks step](../agents/recipes.md#the-checks-step)).

## When it runs

- After a turn in a project folder that changed a file. A turn that changed nothing, a plain
  chat and a plan get no Checked section - except a turn that changed
  nothing right after one whose checks still failed: it says "Still failing as last checked - this
  turn changed nothing" with those failing lines, and **Fix it** stays under the newest turn (not
  once the turn they came from is undone - also after turns that said them again, and no Fix it
  is offered for it then -, nor once this chat's checks are off; the canvas draws no Checks node
  for it, as no check ran). A
  change made only by a
  command (`python -c "open(…).write(…)"`, `sed -i`, a heredoc to a file, a redirection into one
  - `cat a > b`, `git show HEAD:f > f`, not `2>&1` or `> /dev/null` -, a formatter,
  `black . && pytest -q`, a test run that writes - `jest -u`, `pytest --snapshot-update`,
  `--junitxml=a.py`, a coverage report that is a file, `--cov-report=html` -, a line handed to a shell that does) is on no record, so KOLONİ runs the tests all the same and says "A
  command of this turn may have changed files KOLONİ did not record: …", with "No review: changes
  made by a command are not recorded". In a git project such commands count only where git lists
  a file written since the first of them began, or one committed during the turn, and the line
  names them ("… did not record: gen.py - python gen_it.py"): a `python main.py` that only
  answered changes nothing. The command named is the first of the turn that may have written, with
  how many more there were ("calc.py - git switch feat/halve (+1 more command)"). Of what the
  Orchestrator's [git tool](source-control.md#the-orchestrators-git-tool) did, only what changes
  the project's files counts - a switch to a branch that was there, a pull, a stash -, not a new branch,
  staging, a commit, a fetch, a push or a pull request. A tracked test file such a command deleted
  is said "Test removed", as one deleted on record is. A turn whose commands only read or ran tests
  is still a turn that changed nothing.
- Where the work now is: in the project, or in the Orchestrator's own working copy (a team's
  branch, or a job while you're away). Work that waits in **Ready for you** is not part of it.
- Once, after the turn's work is in: the agents run only the tests near their change while
  they work, and KOLONİ runs the whole test command at the end, like a pull request's CI - in a
  turn you watch, the tests related to the change first and the whole suite after, in the
  background - or before the answer, where the suite is known to be short (see
  [How long it waits](#how-long-it-waits)).
- KOLONİ runs one such test run at a time across the app, unless Settings say more (see
  [How many run at once](#how-many-run-at-once)). A second turn that ends meanwhile waits for
  the first. A run whose card waits for your yes holds up no other: it takes its turn once you
  answer.

**Settings › When the work is done › After a change** turns it on or off for every project (one setting
since 0.1.11; a chat with no folder checks nothing unless its own switch is on):

- **Test and review** (the default) runs the tests, and has a big or security-touching change
  looked over by a read-only Reviewer (see [The review](#the-review)).
- **Tests only** runs the tests and nothing more.
- **Nothing** runs nothing and sends nothing back. The Checked section still says that nothing
  was checked, and names the last test run an agent made in the turn.

![Settings at When the work is done: its sentence, After a change on Test and review with the line of what it does here (it runs the test command the Orchestrator names), Fix rounds on Until it passes, Then a stronger model ticked, what runs When a sub-agent's work is added, and More closed, which holds Check by kind of work and the test runs](../images/settings-checks.png)

The line under the choice says what it does in this project now, from its real state - for
example "Runs python -m pytest -q in ./ (named by the Orchestrator), related tests first, the whole suite in
the background; a change over 80 lines or 3 files, or one touching sign-in, secrets or commands,
is read by a Reviewer (one more model request). Failing work goes back until it passes, while
each round makes progress." It names what the end check runs, as the server's one list has it
([Which tests](#which-tests)): the lines of your CI you approved ("ruff check . in ./ (from CI)"),
alone where they stand; else each test command you set for a part on the project map ("npm test in
web/"), then what the Orchestrator named for any other folder - and changes as you save one there.
Before a test command is known it says the Orchestrator names one; where the only one is a line
you turned down ([Asking](#asking)), "Runs no tests: you turned down the command the Orchestrator
named". Its ⓘ leads here.

### For one chat

![The permission level's menu: Ask before changes, Auto-edit files, Full auto, Full auto's judge (on), Plan first, and Test and review changes switched on with its line, "As Settings: runs the test command the Orchestrator names after each change, then a Reviewer reads big or security changes" - failing work goes back until it passes](../images/level-menu-checks.png)

**Test and review changes**, in the permission level's menu beside **Plan first**, turns it on
or off for this chat only. Its line says what this chat's changes get: "As Settings: runs
python -m pytest -q after each change, then a Reviewer reads big or security changes. Failing work
goes back to be fixed, up to 2 times.", "Off for this chat: nothing is tested or reviewed; each
answer says “Not checked”.", or "On for this chat · Settings say Nothing: runs …" (on where
Settings say Nothing is Test and review for this chat). Its ⓘ leads here. Off, the level's button
says "· no checks", no Checks node is drawn for its turns, the Checked section says "Not checked:
off for this chat" and the Orchestrator's box "not checked · off for this chat". Other chats go
on with Settings.

It is free at every level. At **Full auto** with it off, the menu says so under it: "Full auto
with no checks: nothing checks this chat's changes". A turn that runs a team's recipe follows
the recipe's **Checks** step, not this switch: Settings' **After a change**, unless the recipe sets its own
- a recipe you picked may check less, one the Orchestrator picked only adds checks
([The Checks step](../agents/recipes.md#the-checks-step)).

A project that had turned off the old **Finish only when the tests pass** switch is on
**Nothing**, and Settings says so under the setting.

## Which tests

KOLONİ never guesses a project's test command (since 0.1.11). It runs, in this order:

1. The lines of your CI you approved once ([From your CI](#from-your-ci)) - first, and alone.
2. Otherwise each part's test command you set on the project map, run in that part's folder - the
   whole project's too, set on the map's first row (**the whole project**) where no project file
   makes the root a part. It runs beside the other parts' commands, not instead of them: where it
   runs every test, a Python part's tests run twice - in its own command and in the whole
   project's. A part you set to no test has none of yours; the whole project set to no test runs
   none at the root, not even one the Orchestrator named. (0.1.7: **Test before adding** is gone, and the command you had in it was not
   kept: write it here.)
3. Otherwise the test command the Orchestrator named for each other folder ([Named by the
   Orchestrator](#named-by-the-orchestrator)) - or one KOLONİ kept itself before 0.1.11 (below).
   Where none is known, KOLONİ asks the Orchestrator
   once, at the end of the turn - a turn you watch or a job while you're away: "Not the end yet:
   KOLONİ knows no test command for this project. Read the project (README, CI file, scripts) and
   …" - and it answers through `run_checks`' `tests`, or, where it has no such tool, in one JSON
   object. The question spends no fix round, and comes once a turn. Only what it says after the
   question is read; an answer that names none - prose, tool calls alone, or the question's own
   `"..."` - says "No test command: nothing was run - the Orchestrator named none" and the turn
   ends "not complete".

Where none of these gives a command, the section says "No test command: nothing was run (set one on
the project map, …)" and the checks are "not complete". Where others run, a part of the map that
none of them is for - none of yours, none kept - is said as a note, and the checks are not held
back for it (a part may have no tests, or the whole project's command may run them): "No test
command for api/: none of its own is run - the Orchestrator can name one (run_checks), or write it
on the project map". Such parts are asked about once a turn, at the end, all in one question: "Not
the end yet: KOLONİ knows no test command for web/, api/. Read the project and … For a part with no
tests of its own - none at all, or another command already runs them - name it with an empty
command." A command it names runs in the same pass; an empty one keeps that part's "no tests of its
own" - no run, no note, no question after it, until **Forget it**. An answer that cannot be read
leaves the note, and the question comes again next turn. A part you set to no test is neither said
nor asked about, and nothing is asked where your CI's lines run. A project that, before 0.1.11, had only a
command KOLONİ guessed from its files (a `pyproject.toml`, a `package.json`, a `tests/` folder …)
has none now until the Orchestrator names one or you write one on the map. A command KOLONİ had
saved and you had said **Always** to on its own card, at the project's root, became your own command
on the map, the whole project's row - so an agent's run of that very line at the root runs with no
card too, in every chat. Every other command it saved (a part's folder's with Always too) is kept as
it was, said "kept by KOLONİ before 0.1.11": it runs as a named one does - on its card at **Ask
before changes** and **Auto-edit files**, its pass green only with a count, shown to Full auto's
judge at **Full auto** where it is no ordinary work - but while you're away it runs with no card
whatever it is, as it did; **Always** on its card makes it yours on the map.

Every check that runs the project's tests reads this one list: the check at the turn's end, the
check before a sub-agent's work is added (each line narrowed to that sub-agent's own tests - of your
CI's lines, its test line), `try_changes_together`, KOLONİ's Reviewer (only your own lines of it),
a recipe's check of what its checker ran, what the Lead and an agent in a part are told of each
part's test command, and Settings' **After a change** (of the open chat's project). So where your CI's lines run, they
are what KOLONİ runs - not the command on your map. Approving them takes nothing of yours away:
what is your own - the lines the Reviewer may run, those a recipe's checker on code passes with
on their exit code, what the Lead and an agent in a part are told is a part's - is your map's
commands and your CI's lines beside them (for a checker, a CI lint line is no test run). Your map's commands are read without the project map: a turn whose map could not be
made runs them too, and a part whose folder is gone runs none. And where the only line known is one
the Orchestrator named, a recipe's checker on code must run tests that counted ("12 passed"): that
line passing by its exit code, or a line that only checks something (`npm run build`), is not
enough.

### From your CI

Where the project has GitHub Actions workflows (`.github/workflows/*.yml`), KOLONİ reads their
lint, typecheck and test lines - `ruff`, `eslint`, `mypy`, `ty check`, `tsc`, `pytest`, `vitest` and
the like, each in its step's `working-directory` (or the job's or workflow's `defaults.run`). Each
line must be one plain command of at most 500 characters: a line that chains, pipes, redirects
or substitutes (`pytest; curl …`, `npm test && …`, `cd web && npm test`, `pytest $(…)`) is not
taken. It never takes an e2e step, nor a step with a `${{ … }}` expression, a secret or an install
in it, one whose `shell:` is another language, or one whose folder is outside the project. The
workflow files are read with limits - at most 50 files, 256 KB each and 1 MB in all, no links, no
YAML aliases; a file past them is not read. What was left out is said beside the lines it offers
or runs ("e2e not run: …", "CI step Tests: not run: not a plain command", "CI file not read: …"),
folded under **CI steps not run · N** where there are two or more; where no line is taken,
nothing of the CI is said.

It asks once a project: the section lists them - "CI commands found: ruff check app, python -m
pytest -q - not run until you approve them once (Run these)" - and **Run these** approves exactly
the lines that row shows.

![The Checked section offering the CI's line: CI commands found: python -m pytest -q - not run until you approve them once (Run these); a change to a workflow asks again; No test command: nothing was run - the Orchestrator named none (set one on the project map, on the Project page: the whole project's row or a part's); the folded line Not checked · 2; with the Run these button under it](../images/checked-ci-offer.png)
 If the workflow files changed since, or another turn offered other lines,
nothing is approved and they are offered again after the next change. From the next change on they are the turn's test run, one line each, said "(from
CI)". Until you approve them they are not run - at **Full auto** and while you're away too. A
change to a workflow file asks again; a workflow changed in the turn itself is not used ("CI
commands not used: a workflow changed in this turn"). Each still goes through KOLONİ's reading of commands: a harmful one is asked as your
level says. An approved line runs as your own command does: `make test`, `npm test` or `tox` run
the project's own Makefile, package scripts or tox file, whatever they hold.

A line is offered only in a form that checks. One that changes files (`ruff check --fix`, `ruff
format`, `eslint --fix`, `tsc --build`, a test run's `-u` or `--junitxml=…`), downloads or installs
(`npx`, `uv run --with`, `mypy --install-types`), sends (`--pastebin`), does not end by itself
(`ruff server`, `--watch`), runs code of its own beside the tool (`pylint --init-hook`, `pytest -p
x`, `go test -exec`) or runs a file in place of the tool by its name (`./pytest`, `lint.cmd`,
`python -m lint`) is not, and its step says why: "CI step Fix: not run: it changes files".

A file git tracks that changed while one of KOLONİ's own runs went on is said: "Changed while
KOLONİ's run of ruff check . went on: calc.py". The end check's runs - the related tests, then the
whole suite, in the turn or gone on after the answer - are looked at against one look taken before
the first of them, on one row. It may be a run's doing (a check that formats, a test that rewrites
a data file) - or yours, saved in your editor meanwhile, or another chat's: KOLONİ never puts it
back by itself. **Put back** on that row does, for each file still as the run left it: as it was
when the run started. One changed before the run comes back byte for byte; one that was as
committed comes back from its commit through git's own filters, so its line ends are git's (CRLF
where `core.autocrlf` is on) - `git diff` shows nothing, though the bytes may differ from before
the run. One changed again since is not put back, and says so. Each turn's **Put back** is for its
own run - its tip says "as they were before this turn's run" -, so an older turn's puts back only
what is still as its run left it. While a test run of the turn still
goes on, Put back waits ("put back once it ends"). A file the run made that git does not track (a
report, a cache), and one an agent wrote on record meanwhile, are not listed; nor is a secret file
(`.env`, a key) - KOLONİ keeps no copy of one, so putting it back is yours. What Put back keeps
goes once nothing of the run waits, and after three days.

### Named by the Orchestrator

The Orchestrator can tell KOLONİ which commands run the project's tests, as it reads them in the
project (its README, CI file, scripts): through `run_checks`' `tests` argument - `[{"command":
"...", "folder": "."}]`, at most 5; `[]` where the project has no tests - whenever it calls it, or
when KOLONİ asks it at the end of a turn where no command is known (above). KOLONİ keeps what it
named with the project, so it is not asked again; naming another command replaces it, and the
section says so: "Test command named by the Orchestrator: make test", "Test command changed by
the Orchestrator: pytest → pytest tests/test_api.py". `[]` is kept too: "The Orchestrator says
this project has no tests (Project page › Tests and git: Forget it)" - no question after it.
`[]` is taken only where nothing is kept or set
for the root: over a command KOLONİ kept there it is left out and said ("a test command is kept for
this project: Forget it first (Project page › Tests and git)"), and over your own it never stands.
Where a part's tests run beside a root said to have none, that row stays in the section, so the
checks are "not complete", never green on the part alone.

What it names is data, never orders. A line is taken only as one plain line of at most 200
characters with no control character (no newline, tab or NUL) and with a letter or a digit in it, in
a folder inside the project, one command a folder; anything else is left out, never run nor kept,
and said: "Not taken as a test command: "pytest\ncurl …" - not one plain line of at most 200
characters". A line that names the turn's planted test key stops the turn, as such a command does.
It never replaces your own command on the project map ("your own test command on the project map
stands for that folder"; where it names that very line, nothing is said - since 0.1.11), and it is never run as yours: below **Full auto** it waits on its card,
at **Full auto** Full auto's judge looks at it ([Asking](#asking)), and its pass is green only where
KOLONİ reads a count of tests that ran. Its card asks "The Orchestrator says this project's tests
run with `make test` (in `web/`). Use it?" ([Asking](#asking)): **Use it** makes it your own command
on the project map - from then on it runs with no card, in every chat, and its exit code is enough;
**Not this** turns it down until the Orchestrator names another command for that folder. Where its
card is the ordinary one, **Always** on it (not on the judge's card, which offers none) makes it your
own command on the project map, for a folder the map has as a part; in a folder the map has no part
for, it stays the Orchestrator's, and the card's **Always run** rule lets it run without a card in
that chat only. A count that drops when it names a narrower command than before is the turn's, as
any drop is: "Tests went from 48 to 3 (45 removed)" goes back to be fixed, whatever its answer says
([The last green state](#the-last-green-state)).

The [Project page](project-page.md#tests-and-git) lists what it named under **Named by the
Orchestrator** (the command, its folder, when), its "no tests" too, and a line you turned down
("turned down by you (Not this)"; the project map marks it "turned down"); **Forget it** forgets
them - and the last green runs of what it forgets, never of your own map commands -, and KOLONİ asks
again.

### What a pass counts

Where KOLONİ reads a count from the runner's summary (pytest, jest, vitest, go, cargo, dotnet,
Maven, Gradle, RSpec, PHPUnit, Node's own `node --test`), the line gives it; `deno test` is read as
a test run, judged by its exit code. It reads the count the runner prints - it does
not verify it -, from the last 4,000 characters of the output (cargo's and go's from all of it): a
summary further up, with a coverage table printed after it, reads as no count. Any other runner is
judged by its exit code alone, and the line says so: "Tests passed (by exit code, no count)".
Gradle, and Maven run with `-q`, print their count only when a test fails: a named command of
theirs passes with no count. Such a pass counts as green only for your own command - the one you
wrote on the project map, or an approved CI line - you said what passing means. For one the
Orchestrator named, the line goes on "KOLONİ read no count from this runner, so the checks are
not complete: make the command yours on the project map and its exit code is enough", and the
checks are "not complete" until you make it yours ([Checks on asking](#checks-on-asking)). A
summary that counts no test that ran ("OK (0 tests, 0 assertions)", "0 passed") is a count of none:
for such a command the line goes on "its runner counted no test that ran, so the checks are not
complete" - not complete either. Coloured output -
`--color=yes` in the project's pytest settings, or `FORCE_COLOR` where KOLONİ was started - is
read as plain: its counts still show, a run that only skipped tests is no pass, a failure it prints
is one even where its exit is hidden.

Where the Orchestrator (or a recipe's Tester) already ran the same command after the turn's last
change and it passed, KOLONİ
takes that run and does not run it again; since 0.1.14 its line keeps the count it read from that
run, beside who ran it ([What each line means](#what-each-line-means)).

![The Checked section: Tests passed: python check.py - 2 passed, run by the Orchestrator after the last change, and under it the folded line Not checked · 2](../images/checked-run-by.png)

A turn whose changes are all documents, slides, diagrams or data runs no tests and says so.
A change to a configuration file (`requirements.txt`, `package.json`, a CI workflow, a
`Makefile`) counts as code: the tests run.

## Asking

KOLONİ's test run is asked about as the Orchestrator's own command would be:

- Your own command (a part's test command you set on the project map) runs without a card.
- A command the Orchestrator named (see [Named by the Orchestrator](#named-by-the-orchestrator))
  at **Ask before changes** or **Auto-edit files** waits on one command card a turn. Your yes holds
  for the rest of the turn, for that command in that folder only: the same command in another part
  of the project is asked again. Wherever KOLONİ itself runs that line in a turn you watch - its
  checks at the turn's end (`run_checks`' too) and `try_changes_together`'s run - its card asks
  **"The Orchestrator says this project's tests run with `pytest -q` (in `web/`). Use it?"** (no
  "in" at the root), where the line is one an **Always run** rule could cover and the project map
  has a part for its folder (the root is one). (A run again on the old code, when tests fail, never
  asks a card; the check before a sub-agent's work is added keeps its own card.) Its two answers:
    - **Use it**: it becomes your own command on the project map - KOLONİ runs it after every change
      from now on, in every chat of the project, without asking, and the pass you said it in counts as
      yours already. No rule is added to the chat. You change it on the project map.
    - **Not this**: it is not run, and Checked says "Tests not run: you turned down pytest -q on its
      card - the Orchestrator may name another; or set your own on the project map, or Forget it
      (Project page › Tests and git)" - never green, never read as "no tests". No later turn runs it
      or asks about it (nor the check before a sub-agent's work is added, `try_changes_together`, the
      Reviewer or a job) until the Orchestrator names another command for that folder - then the card
      comes once more; naming the same line again leaves it turned down, and its `run_checks` answer
      says so - or you **Forget it** on the Project page.

    ![The Use it? card at a turn's end: The Orchestrator says this project's tests run with python check.py. Use it? - what Use it means in a line under it, and the two buttons Use it and Not this](../images/use-it-card.png)

    Elsewhere the card is the ordinary one (**Run once**, **Always run …**, **Reject**): a folder the
    map has no part for, a line no rule could cover (`pytest -q && echo done`), one KOLONİ kept before
    0.1.11, one run with KOLONİ's coverage flags, a job of **Away** (parked or not). **Always** on it
    makes it your own command on the project map (for a folder the map has as a part): from then on
    it runs without a card, in every chat. Only you answer either card, from KOLONİ's own page: a
    card closed any other way - the turn stopped, you went away - turns nothing down. An **Always
    run** rule you gave another command's card (`python -m pytest`) lets it run without a card in
    that chat only - it stays the Orchestrator's.
- At **Full auto**, a test line that is not your own - one the Orchestrator named - goes to [Full
  auto's judge](permissions.md#full-autos-judge) first, as an agent's own command does, unless it is
  ordinary work (`python -m pytest -q`, `npm test`, `cargo test` and the like, with nothing an agent
  wrote in what it runs): the same question, the same switch, the same answer kept for the turn. Fine,
  it runs; risky, it does what Settings says for a risky command - **Refuse and go on** (a new
  KOLONİ's default since 0.1.13): not run, and the section says the judge refused it, never the judge's
  own sentence; **Ask me**: its card, which shows the sentence. Where no judge model can answer, or its answer
  cannot be read, its card. Your own command and approved CI lines are not judged.
- While you're away - a job of **Away** while its night runs, or the chat you went away from -
  KOLONİ runs the project's tests itself, with no card of your level, as at **Full auto**: your own
  command, one KOLONİ kept itself before 0.1.11 whatever it is - and one the Orchestrator named
  only where it is ordinary work (`python -m pytest -q`, `npm test` and the like); any other named line is asked as the
  agent's own command would be: below **Full auto** it is parked in a job, and waits for you on its
  card in the chat you went away from. Nobody is there to answer a card, and a card would hold
  the job up. Once you are back (**I'm back**, the night's end) a job still at work, and the turn
  that goes on after your decisions in the morning, ask as a turn you watch.
  A named command's pass is green where KOLONİ reads a count of tests that ran from its output
  ([What a pass counts](#what-a-pass-counts)).
  What it still does not run unasked: a command that reaches the internet while web is off on the
  Tools page (the section says why); the lines of your CI until you approve them once (**Run
  these**); a line that asks at every level - it deletes, sends something off this machine, names a
  secret, `.koloni/` or a file that steers later turns, or searches a folder that holds a secret -
  and, in a job, also one that hands a command to a shell or another program (`cmd /c …`, `bash -c
  …`, a pipe into anything but a filter), one that installs packages or deletes where the job's copy
  links your project's dependency folders, one that names your project's own folder from the copy,
  and,
  on a job's branch, one that reaches your repository's shared git; and, below **Full auto** as for
  your own command, a line whose program an agent wrote (`./run.sh` it made that night). Those wait
  for you on a card, and the job with them - but in a job of **Away**, where the line is not your
  own (one the Orchestrator named), it is parked for the morning, as an agent's command is ([Run or Reject in the
  morning](../automation/overnight.md)), and the job goes on; in a job at **Full auto** the judge
  looks at it as in a turn you watch, and a risky one is parked too. A line that names a place you
  kept out is refused, not asked. (The check before a sub-agent's work is taken in keeps its own rule: [When the tests
  fail](#when-the-tests-fail).) A To-do task's turn in a chat asks as any turn of that chat does (a
  chat's To-do queue waits while you're away).

The run shows in the turn like any command, as KOLONİ's own. The Orchestrator does not see it
in its history: it is told the result when the tests fail.

## When the tests fail

The Orchestrator is told that the tests failed, with the end of their output, and goes on to fix
what fails, by itself or with an agent that writes code. It is told never to delete or skip a
test to make it pass. Then KOLONİ runs the tests again.

Before that end of the output it is told what KOLONİ read of the failures, where the tests are
pytest's or Playwright's: each failing test on a line of its own - its id, where it failed
(`tests/test_math.py:6`, `at tests/login.spec.ts:8:39`) and its failing assertion as the runner
printed it (`assert 2 == 3`, `Expected string: "Ada"` / `Received string: "Guest"`) - at most 10,
then "+N more failing tests, not shown". A test that failed and also broke at its teardown is
listed twice, its error as `ERROR …`. Where a failing test's own error looks like the environment
rather than the code - a port the tests need is taken (`[Errno 98] Address already in use`,
`EADDRINUSE`), Playwright's browsers are not installed - it says "Looks like the environment rather
than the code" and lists that test first. An assertion's words, what a test prints, and a module
of the project itself that is missing are the code, never the environment. What it read is fenced
as data apart from the end of the output, KOLONİ's own words outside both. Another runner's failing
tests are not read: the end of its output names them.

How often is **Settings › When the work is done › Fix rounds** - one count with the
Reviewer's findings and the other checks:

- **Until it passes** (the default): it goes back while each round makes progress. It stops - and
  says why - where a round changed nothing (the same tests failing, or the same blocking findings
  by who found them and the file each names, two rounds in a row), at the turn's token limit or
  KOLONİ's monthly budget, or after 20 rounds at most: "Sent back to fix: round 3 (until it
  passes, 3 failing → 1)", "Stopped after round 4: no progress in two rounds - you decide (Fix
  it)". An answer to a round that changes nothing is no progress either.
- **1 to 10**: at most that many rounds; after them the turn ends, and the section says "Still
  failing after 2 fix rounds: you decide (Fix it)".

A project still on the old default, 2, moved to Until it passes with 0.1.6; a number you had chosen
is kept. **Fix it**, on the newest turn, sends a new message that asks for the fix. Nothing starts
until you click it.

Rounds never stack: where a recipe of the turn has already run its own test-and-fix rounds to
the end (a recipe's **Test it** back to **Fix it**), KOLONİ does not send the Orchestrator round
again on top of them. A recipe's review loop that ran out leaves KOLONİ's own rounds. The section says "Still failing
after the recipe's fix rounds: you decide (Fix it)".

The check before a sub-agent's work is taken in is a separate check with its own two rounds: the
tests that sub-agent wrote or changed, only those (`test_x.py`, `x.test.ts`, `x_test.go`,
`FooTest.java`, `FooTests.cs`, Rust's `tests/*.rs`, `x_spec.rb` …) - each part's test command
narrowed to them (`python -m pytest -q tests/test_new.py`), in its working copy, before its card
asks. Those tests are the sub-agent's own code, and since 0.1.11 they run as every test line runs
([Which tests](#which-tests), [Asking](#asking)): your own command and your CI's test lines at every
level (where your CI's lines stand your own command is beside them; a CI lint line is never taken for
a test); a line not yours - one the Orchestrator named, or one KOLONİ kept before 0.1.11 - at **Full
auto** through [Full auto's judge](permissions.md#full-autos-judge), at **Ask before changes** and
**Auto-edit files** on its own card first ("a test command that is not yours: below Full auto it
runs on its card" - **Run once** or **Reject**; no rule is offered there). In the chat you went away
from, your own, your CI's, KOLONİ's old saves and a named line that is ordinary work run it with no
card - at **Auto-edit** the work goes in where it passes -, and any other named line waits on its
card. A ☾ Away job takes nothing into the project at night: its work is kept for your Take in in the
morning, and that Take in runs no check of its own - the job's end check ran in its copy. Declined on
its card, or refused by the judge, it is not run: the work's card says so ("not run: declined on its
card - …"), and nothing of it is taken unasked. There is no **Run the test** button (since 0.1.11):
where the result is of an earlier state - a file changed since it ran, or sides you chose where files
clashed (it does not run before you choose) - **Take in** runs it again first, by the same rule, and
where it does not pass the card shows what it said; Take in then takes it. A check you declined on
its card, or one that failed, is not run again on the same work: Take in then takes it as it is, and
the card says so. A sub-agent that wrote no test
is added with no test before (its card says "No tests of its own to run before it is added"). A part whose test command cannot run just those files is
not run, and the card and Checked say which and why ("web/: its test command (npm test) cannot
run just these files (its test script is not vitest or jest alone) - not run") - beside a pass
of the other parts, never hidden in it. Tests that ran none (pytest's "no tests collected",
vitest's "No test files found") are a note, not a pass. Where the sub-agent changed its part's
`package.json` test scripts or `.npmrc`, they are not run (they would run instead of yours). The check at
the turn's end runs every test. A turn can have both.

### Not this turn's: flaky tests and failures from before

Before a failure goes back, KOLONİ tells what is not this turn's:

- **Flaky.** The failing tests run once more, alone. One that passes then failed in the full run
  and passed alone: "Flaky: `test` failed in the full run and passed alone (noted in this
  project's memory)". It is not sent back. The project's memory gets a note on it, "Failed in a
  full run and passed alone (date); seen 2 times", counting each time. A run alone that ran no
  test (it only collected them, say) tells nothing: no test is called flaky by it.
- **Failing before.** What still fails runs on the code as it was before the turn: a throwaway
  copy of the work with each file the turn changed written back byte for byte as it was. Tests that fail there
  too were failing before: "1 was failing before this turn, 1 new". Only the new ones go back,
  and the Orchestrator is told the others are not its to fix. The copy is deleted after, its
  linked folders (`.venv`, `node_modules`) let go of first, never emptied. A run there is KOLONİ's
  run aside: the turn's end never takes it for a run of the work, nor
  does any later look at the turn's tests.
- **A lint, format or type check failing before.** A line such as `ruff format --check .`,
  `ruff check .`, `eslint .`, `mypy app` or `tsc --noEmit` - from your CI or your own - that fails
  only on files the turn did not change (by the file each finding names: `old.py:1:3`, "Would
  reformat: old.py") runs once on the old code too. Where each finding - every line that reads
  like a problem, an error or a code such as `TS5023`, as many times - is there as well: "Were
  failing before this turn: old.py (from CI: ruff format --check .)" - not sent back, and no
  stronger model is called for it. A file the turn changed named anywhere in the output, a
  finding the old code does not have (a type error the turn caused in a file it did not touch, a
  config option it broke), output that names no file, or a name that is no file of the project:
  the turn's, as before.
- Where a command of the turn may have changed the project (one that is not a test run and not a
  mere read), what it changed is not on record: "Not checked against the old code: a command
  changed the project this turn …", and every failure counts as new.
- A run that would ask its card again is not run again: "… not re-run alone or on the old code:
  it would ask again".
- A test's name comes from what the run printed, and KOLONİ runs these lines without asking - so
  only a plain name goes on one: letters, digits, `_ - . / \ :` and `[ ]`, inside the folder (no
  leading `-`, `/` or drive, no `..`). Any other is not run again, and it counts as new: "Not
  re-run alone or on the old code: an unusual test name (…)". The same holds for a bug fix's new
  test file.
- A command whose last run by KOLONİ, in an earlier turn, failed and passes now: "1 was failing
  at the last run (date), 0 now".

### The last green state

When a whole suite passes, KOLONİ keeps what it counted - the tests that ran and the skipped
ones - as the project's last green state. A later pass with fewer tests, or more skipped ones, is a
failure, whatever the Orchestrator's answer says of it: "Tests went from 214 to 210 (4 removed)",
"Skipped rose from 3 to 9" - sent back like a failing test. Since 0.1.14 no sentence of the agent's
lets a drop by ("I removed the obsolete test" was enough before): an agent is never the witness of
its own drop. The count moves on your word - or by itself only where KOLONİ measures the drop as
not this turn's doing (below). Work kept in a copy for its drop says "Not taken in: fewer of its
tests run, or more are skipped …" and asks "Should the tests that went be put back, or is it right
they went?": **Take in anyway** there - its title says "… and keeps 47 as the count of tests" -
takes the whole card in and makes the counts that run showed the green state from then on, your
word kept with it (who, which card, the count before); taking some files in, **Fix it** or a
discard leave the count. Work already in the project says the drop on its latest turn with **Keep
3 as the count** beside **Fix it** ("These tests were meant to go"): your click makes that run's
count the green state. Either way the row then says "Tests went from 4 to 3 (1 removed) - kept as
the count at your word".

![The Checked section of a turn whose suite passed with fewer tests: Tests passed: python count_tests.py - 2 passed; Tests went from 3 to 2 (1 removed), failed; Still fewer tests, or more skipped, after 1 fix rounds: you decide (Fix it); the folded Not checked · 2; Sent back to fix: 1 of 1 rounds (tests removed or skipped); and the buttons Fix it and Keep 2 as the count](../images/checked-keep-count.png)

Only a click on KOLONİ's own page does it - no agent, no answer for you,
no night - and only while the count is still the one the row was measured against: a count
written anew since (a later turn put the test back, or ran with other numbers) is refused, "the
count has changed since this row"; a later green run with the same numbers keeps its time, and the
row stays true. A Take in anyway then takes the work in and keeps no count, and the turn's Checked
says so ("Taken in - the count of tests was not kept: …"). ☾ Away's **Take in** and **Take in all**
say beside the button, before the click, the count they keep - only where the click will keep it;
the chat's Take in anyway says it with "unless the count changed since". **Undo these changes** on
the turn whose drop you kept (or a **Restore to before** that takes it back) puts the count back as it was before your click - only where it reverted every
file that keep took in, a test file among them, and no later run or click wrote the count anew;
its answer says so ("The count of tests is back to 48, as before your keep.") and the row ends "… -
then put back when the turn was undone". The Project page's **Forget it** (Tests and git › Named by the
Orchestrator) drops the count together with the test command KOLONİ kept. Until one of these, each later turn is held to
the old count. The agent is told to put back what was taken away, or to say in its answer that you
asked for them to go - that sentence moves nothing; you decide on the row. Fewer tests are
put down to something outside the
turn only where KOLONİ can show it, test by test: the green run listed each of its passes by name
and this run does too (pytest with `-v`; jest and vitest list files, not tests, so theirs never
add up), and every test missing now lives in a file the turn did not touch in any way - nor did
any of these happen:

- a command of the turn that may write files ran, in the project or in a recipe's copy (a script,
  `sed -i`, `git rm … && git commit`, `git mv` - a test run alone writes nothing);
- it changed what decides which tests run (a `conftest.py`, `pytest.ini`, `pyproject.toml`,
  `setup.cfg`, `tox.ini`, `package.json`, a Makefile, a Vitest, Jest or Cypress config or setup, a
  Python file in a tests folder not named as a test, the script the test command runs);
- it touched a test file at all - changed, made, deleted or renamed one, or anything in a tests
  folder (a new spec's `.only` switches the others off, wherever they are; a test added to a file
  is the turn's too, with tests deleted by hand elsewhere);
- a change on KOLONİ's record since that green run took lines out of a test file.

Then it is said and not sent back, "Tests went from 48 to 45 (3 removed) - not this turn's
change", and the new counts are the green state: tests deleted by hand, a pull, another branch
checked out. Anything less sure is the turn's, as a turn's own removal always is: a test file it
touched in any way, a runner that lists no names, names that do not add up to the drop; more
skipped tests are the turn's too (no runner here lists what it skipped by name). Not seen: a test
generated from data the turn changed elsewhere - a parametrize list built from the app's data, a
flag a `skipif` reads - lives in a file it did not touch, and its drop reads as outside. A whole
suite that goes on after the answer is held to the green run too: a drop of the turn's is said on
its Checked as failed, and the green state stays where it was. Where the rounds end with no test
failing but fewer run, or more skipped, the line says so: "Still fewer tests, or more skipped,
after 2 fix rounds: you decide (Fix it)"; work in a copy is then not taken in, "Not taken in:
fewer of its tests run, or more are skipped, after its fix rounds". Where the green run listed its
passes, KOLONİ keeps those names (at most 5 000): a test that passed then and fails now is named,
"Regression: `test` passed at the last green run and fails now" - never one added since. Where it
listed none, the counts are kept and a failing test in a file the turn did not add is named "…
(by file)".

### A bug fix

In a turn that fixes a bug (the request says fix, bug, broken, crash, error, hata, düzelt …) and
adds a test beside a change of the code, the new test runs alone on the old code (a throwaway copy
that keeps the new test). It must fail there: "The new test fails on the old code ✓"; one that
passes there too is said - "The new test passes on the old code too: it may not catch the bug".

In a recipe, a failing test run of the **Reproduce it** step shows the bug only if the copy's test
files are, at the step's end, exactly as they were when that run ended. "The copy's test files" are
the files the step's copy holds differently from the project - changed, new or deleted - that a
test runner would take for tests by name or place (`test_x.py`, `x_test.go`, `x.test.ts`, anything
under a `tests/` folder - `tests/data/expected.json` too - but `conftest.py`); whoever changed one, with a tool or
through the shell, it counts: a test rewritten after the failing run, one restored to an older
text, or a new test file added shows no bug, with or without a passing run after it, while a fix
in the code beside an untouched test does. No test name in the run's output is needed, so any
runner counts; a run its runner said ran no test (`no tests ran`) is none. What a test reads from
outside such files - any `conftest.py`, an expected-output file outside a test folder - is not
watched: the ready Bugfix's Checks review is what sees those. A step without such a run is held, and a card asks
before the next step: "Reproduce did not show a failing test: its test files changed after its
failing run (tests/test_login.py)" - the files that changed since that run, by name -, "… no test run of
its own on record failed", or, where KOLONİ kept no record of the test files at that run, "… KOLONİ kept
no record of its test files when its test run failed" - **Go on**, **Ask for changes**
or **Stop**. At Full auto, and while you are away (**When you're away**: the Orchestrator answers), the
Orchestrator answers it for you (Go on or Ask for changes, on record); Stop stays yours. After Go
on, Ready for you says it again ("Not checked: …"), and its Take in stays yours: Full auto does not
take the work in by itself. The rule holds for a step's agent on an API model, on a CLI run as a
session (KOLONİ's tools its only tools - the default for Claude Code, Codex and Copilot) and on
Claude Code working natively; one on Codex, Copilot or agy working natively with tools of its own
is not held to it - its step goes on to the next.

## A stronger model

When the **Fix rounds** are spent and a test still fails - until it passes: where a round made no
progress, or after 20 -, KOLONİ hands the fix to the next stronger tier on the Models page (fast,
then balanced, then strongest), the same role on that tier's model, for the same number of rounds
(until it passes: while each of its rounds makes progress - "big-model's rounds stopped: no
progress in two rounds" - and within the turn's 20 rounds in all, the first model's counted).
Rounds stopped by the turn's token limit or the budget are not handed on, and a stronger model's
stopped so tries no tier more. Each tier
tries at most once a turn, and its model's use is always said: "Handed to `model` (Strongest)
after 2 rounds by `model`". A tier whose provider is over its limit is skipped ("Strongest
skipped: over its limit"), and none is tried where KOLONİ's monthly budget or the turn's
token limit is spent. Switch it off in **Settings › When the work is done › Then a
stronger model**; then the work waits after the first model's rounds.

Before the stronger model's rounds, KOLONİ looks at what is not this turn's: a flaky test and one
that was failing before the turn are said, not handed on (see Not this turn's above). Then the
stronger model first says what is wrong, in one line of its own, before it changes anything:

- **fix-incomplete** - the fix is not finished: it goes on from the work as it is.
- **test-wrong** - the test asks for something the request does not: it may change the test, only
  where its answer quotes your request - three of its words or more, inside one sentence of what you
  typed, in quotation marks, in a `>` quote or after "Your request says:", on any line of the
  answer; never deleting or loosening one silently. The section says "Test changed: `why`", and the
  Reviewer reads that change too (its fresh MERGE is still needed). Words that are the tests' own or
  the code's (in the failing output or the work's diff) are no quote of yours, and neither is a
  sentence of yours that asks the tests be left alone: a prohibition is no leave.
- **approach-wrong** - the way the work went cannot pass: where the work is in its own working
  copy, what it changed there is dropped and the work starts again from the start state in a
  fresh copy, the stronger model told only what was tried and why it failed - "Started over in a
  fresh copy: `why`". Work already in the project (which KOLONİ never reverts), or on a branch of
  its own, goes on from the work as it is, and the section says so.

A line that only looks like a verdict - in the work itself, in a quote or a code block of its
answer - is not one; with none, or two different ones, it goes on as fix-incomplete. A test-wrong
that does not quote your request changes nothing: the model has said the code is right, so it is
never told to fix the code until the old tests pass - that is how a change you asked for could be
undone. The section says "`model` said test-wrong without the request's words: nothing more is
changed - you decide. Its question: “…”", and no stronger tier is tried after it. An approach-wrong
on work already in the project goes on from the work as it is - that model holds the tests right -
under the rule below.

**Your request, as the fix rounds read it.** What counts is what you typed for the turn: your own
message from KOLONİ's page, or - where KOLONİ wrote the message around your words - those words
alone: your answer on a "Not taken in" row's Fix it, the request of the turn whose plan you
approved. A Fix it button's own sentence, a trigger's, a To-do task's, a night's or an agent's words
are never taken for yours: such a turn has no request here - nothing is left alone, and a test-wrong
cannot quote it (you are asked instead).

**What guards the change you asked for.** Every prompt that sends a model at red tests carries
your request, as data, and one rule: what the request asked for stays - a fix that would undo it
is no fix, then change nothing and say why. That is the Orchestrator's own fix round, run_checks'
answer when it says to fix, and each stronger model's fix. And KOLONİ checks by code, after the
end check first failed: where a fix round put a file of the turn's change back exactly as it was
before your request - by a change on record or by a command - that pass is no pass, whatever its
tests say: "Not a pass: a fix round put `shop/pricing.py` back as it was before your request - you
decide" (with "(a command did it, with no record of the change)" where a command did it), the
same line after "After the answer above: " under the Orchestrator's answer, and no round or stronger tier after it. **KOLONİ takes
nothing back by itself**: the round's change stands where it is, and its own Undo, on its card, is
yours. Fix it on that line asks for your change again. Work in a copy of its own is not taken in.
This is a net, not a guarantee. It does not see a change undone only in part (the old value back
but a comment kept) or written another way, nor one the Orchestrator puts back right after a red
run_checks, before the end check first fails (only the line of where the turn's work is tells),
and it does not guard a recipe's own test loop, a Fix it turn after the card, a later turn, or
candidates' rounds. Nor does it know a limit you set on which files may change ("only these two
files"), or what you answered on a card during the turn - only what you typed to start it: a stronger
model that says test-wrong with your words may still change a test outside that limit, said under
Checked as not a pass. A round
that rightly restores a file your change broke by mistake is said the same way: you decide.

**You asked that the tests be left alone.** Where what you typed says so and the end check's tests
fail, no fix round, review or kind's round starts, and no stronger model is handed anything:
nothing is changed, the section shows the failing tests and says "You asked that the tests be left
alone: they still fail, and no fix round was started - you decide (Fix it)". KOLONİ does not know
whether the tests lag your change or are what the code must meet, so no line takes a side: Fix it
there asks the Orchestrator why each fails - the code, or a test that expects what you changed -
and what it would do, changing nothing yet. run_checks' answer, inside the Orchestrator's own work,
carries your request and says: do not change a test, and do not undo what the request asked for to
make one pass; a test that fails only because it expects what the request changed stays red - say
so. The words read, in English: "do not touch / change / edit / update the tests", "you
must not change the tests", "avoid changing the tests", "hands off the tests", "leave the tests
alone", "keep the tests unchanged", "without touching the tests", "the tests stay as they are", "the
tests are off limits", "no changes to the tests", "I will update the tests myself"; in Turkish:
"testlere / testlerime / test dosyalarına dokunma", "testleri değiştirme / elleme / düzeltme /
güncelleme", "testleri ben
güncellerim / düzeltirim / halledeceğim", "testler aynı kalsın / olduğu gibi kalacak", "testlere
dokunmadan". A way out beside them lets the rounds go on ("unless needed", "only if", "except";
"gerekmedikçe", "gerekirse", "sadece", "hariç", "dışında"), and so does "testlere dokunmadan önce
sor" (ask before touching them) and other words about tests ("do not skip the tests", "do not change
the test command"). A scoped one ("do not touch the tests in legacy/") holds for the whole turn: you
are asked.

Since 0.1.14, where the end check's tests fail, KOLONİ also asks your judge model - whichever it
is, measured for this question or not (a wrong reading is on the line and can be taken back) - whether your message asks that the tests be left
alone, once a turn, and its reading decides both ways: a yes only with a sentence of yours it quotes
word for word, which the line shows ("… - read by Claude Code · haiku: “Do not touch the tests.”"),
and a no even where the words above would read yes ("Your request does not ask that the tests be
left alone - read by …: fix rounds go on"; haiku's such nos on 11 December 2026 were each right -
a prohibition you only showed in a fence or a quote, or one you softened later in the message).
Where the two disagree the line names both. Where no model answers - no
room, an error, no answer in time, an answer it cannot read or a quote not yours - the words above
decide, as before, and a note says why the model's answer did not count. A turn whose end check
passes asks nothing.

Each of its rounds is judged on the whole test run's own verdict, run to its end there and then -
never one that goes on after the answer. A new test it adds is fine; a test it changed or deleted,
or a file that steers the tests (a `conftest.py` that leaves one out), without a test-wrong is no
pass: "Not a pass: `model` changed a test without leave (`file`)", and that test is not listed as
one of the turn's new tests. A round whose work fails the project's own check before Take in stays
in its copy: "Not taken in: `model`'s round - the project's check failed on it before Take in".
Work its rounds make pass gets the look the failing tests held back, once, by the same rule (a
big or security-touching change): its Review line takes the place of "No review: the tests still
fail"; a hold that stands keeps work in a copy out, as below.

Failing work is never taken in, at any level - Full auto and while you're away too. Where nothing
passes after the strongest tier (or none is set, or the switch is off), the work stays in its
copy and the section says "Not taken in: 2 tests still fail after rounds by `A` and `B`", with
what the stronger model found as one question to you, and two buttons on that line: **Take in
anyway** and **Fix it**: your answer to the question starts a turn that goes on in the kept
work's copy - what was done there holds - and it goes into the project at that turn's end when
its tests pass. Once the kept work is taken in, Take in anyway goes, the line says "Taken in
anyway." and **Fix it** asks for the fix as for work in the project; discarded, or gone on in a Fix
it turn, both buttons go (after a reload as well). Taken in, discarded or gone on in a Fix it turn,
the turn's line of where its work is ("Not in the project yet: …") is written anew.
An Away job ends
there, and its report lists it. Work that is already in the project (no copy) gets the stronger
model's rounds, then the failing line: "Still failing after rounds by `A` and `B`" - or, where its
tests pass but its round was no pass (a test changed without leave, your change undone), "Not a pass
after rounds by `A` and `B`": never "Still failing" beside tests that passed. A round's tests that
first ran only the related tests are passed by the whole suite - where that pass did not run the
related line itself. Where a stronger model changed the project after the Orchestrator's answer, a
line of KOLONİ's under that answer says so: "After the answer above, KOLONİ's fix ladder handed the
tests to `B`: it changed `file`". And the turn's line of where its work is counts each file from the
turn's first record to its last, and as it is on disk: one changed and changed back - by a change
or by a command - reads "Nothing of this turn is in the project now: `file` changed back." (or, where
a command did it, "No file change on record reached the project, but commands ran in it."). A recipe whose
own check ran nothing still waits on its Ready for you card, as before - never taken in unasked.
A Reviewer's hold at the end of the Fix rounds is not handed to a stronger model yet: the user
decides (Fix it). Work in a copy - a recipe's, before Ready for you - that a look still holds is
not taken in by itself either, at any level: no Ready for you card, not even at Auto-edit, and
not at Full auto; the section says "Not taken in: on hold - a look of KOLONİ's still holds it: its findings after its fix rounds, or no verdict line", with **Take in anyway** and **Fix it**. So is work in a copy whose check by kind
of work (a page, a document, a config file, a script) still fails after its fix rounds: "Not taken
in: KOLONİ's checks of what it wrote still fail after its fix rounds". A later pass of the
same turn never lets that one go - it may not check the kind again (not judged, not run, out of
time): **Take in anyway** or **Fix it**. Work held for its tests goes to Ready for you where the
Orchestrator changes it in the same turn and KOLONİ's next pass runs every test command to a pass
(one not run, timed out or still running keeps it out). Work stopped at the turn's token limit or
the month's budget with tests failing stays out too. **Fix it** goes on in the kept work's
copy, and that turn's end check covers the whole kept work as Take in would bring it - the held
change and the fix, by the same rule (a big or security-touching change gets the look), never
the fix alone: a MERGE takes it in (Full auto) or asks on its card, a hold keeps it held again.
That turn keeps the held turn's checks - never fewer than the tests and the review, whatever this
chat's switch or Settings' After a change say since; its old code, for "were failing before",
is the project's, so the held work's own failure is never excused. The Reviewer sees the kept work as Take in shows it: what
Take in leaves out is not in it, and a secret file, one holding a secret you gave on a card, or
one that is not text is named, never shown.
**Take in anyway** is your word: the work goes in as it is, with no look first.

The order is always the same: KOLONİ's checks first, on the work where it is (a recipe's copy), then
**Ready for you**. Its card, or Full auto's own Take in, comes only after the Checked section - never
for work the checks left failing. A fix round there sends the recipe back to work, as a wordless
Ask for changes would: its own roles fix it in its copy, and its end checks it again. Unlike your Ask
for changes, it gives the recipe's loops no rounds again: a review whose loop ran out runs once more,
and what it finds then is left for you: the card names it and offers **Fix the findings**.

## Documents, diagrams, data and slides

Under **Test and review**, a turn that wrote documents, diagrams, data, slides, config files or
shell scripts gets KOLONİ's checks of them, with no model and nothing installed: each file its own line under
the answer. Which kind a file is, its ending says.
They come after the tests and before the review. A turn that wrote only documents, slides,
diagrams or data runs no tests ("No tests: only documents, slides, diagrams or data changed") and
gets these checks; a config file or a script counts as code, and the tests run. Changed code also
goes to the project's own ruff, eslint, tsc and mypy, where it has them (**Code style and types**,
below). Under **Tests only**, **Nothing**, or where checks are off for the chat, they do not run.

| Kind | Checked | Said, not failed |
|---|---|---|
| Code style and types (`.py`, `.js`, `.ts`, `.tsx`, `.vue` …) | a problem the project's own ruff, eslint, tsc or mypy finds on a line the turn added or changed, in a file it changed ("app/x.py:12: ruff F401 - `os` imported but unused") - a file it cannot parse too ("ruff invalid-syntax - …") | the problems on lines the turn did not change, counted; eslint's and tsc's warnings on its lines, counted; a tool set up but not installed here; one the project's own check ran this turn (its CI lines, its test command - the tool as a command's program there, never `pip install ruff` or `pytest -k mypy`); a tsconfig that names no files - itself or by what it `extends` (a solution's `references`) - or that extends a file outside the project, not there or more than 8 deep: tsc is not run on it; a file too large to compare in time ("not judged"); the tool's settings the turn changed ("ruff's settings changed this turn (pyproject.toml)"); a run that found none of the turn's files to check (ruff's "No Python files found", eslint's ignored file) - never "no problems" |
| Documents (`.md`, `.docx`, `.txt`, `.rst`) | a relative link or image that leads to no file (a site's page name, `guide` for `guide.md`, counts as found; a link in code does not count); a Word file that does not open | an anchor not found, a heading that skips a level, two top headings, a link out of the project, the sections you listed in your message (`- results`, `1. costs`) that no heading names, "Spelling: not checked" |
| Diagrams (`.drawio`, `.svg`, `.mmd`, `.puml`) | a draw.io file (a compressed page too) or an SVG that does not parse; an edge that points at nothing; PlantUML without `@startuml` … `@enduml` (or `@startmindmap` … `@endmindmap` and the like) | labelled shapes on one box, shapes not connected where the page has edges, a Mermaid type KOLONİ does not know, "drawn: not checked" for Mermaid |
| Data (`.csv`, `.tsv`, `.ipynb`) | rows with another number of fields than the header; a notebook that does not parse, or a cell that ends in an error | cells not run 1, 2, 3 … in order; "not re-run: KOLONİ does not run notebooks"; Parquet and Excel are not read |
| Scripts (`.sh`, `.bash`, `.ps1`, `.psm1`) | a script that does not parse, with its shell's first complaint and line ("build.sh:4: does not parse - syntax error near unexpected token `fi'") - read by `bash -n` or PowerShell's own parser, never run | no bash or no PowerShell here; a secret file, one over 1 MB, more than 20 a turn: not read |
| Slides (`.pptx`) | a file that does not open; a slide with no text and no picture | the slides and how many have notes; "overflow and contrast: not checked"; `.odp` and `.key` are not read |
| Config (`.json`, `.yaml`, `.yml`, `.toml`) | a file that does not parse, with its parser's first complaint and line ("package.json:3: does not parse - Expecting property name enclosed in double quotes") - `NaN` or `Infinity` in a `.json` too, which npm's reader and `JSON.parse` break on; a `package.json` that is no object, or whose `name`, `version` or a script is no string; a `pyproject.toml` whose `[project]` has no name or whose `[tool.…]` is no table; a GitHub workflow (`.github/workflows/*.yml`) with no `on:` or no jobs, or a job with neither `runs-on` nor `uses`, or with no list of steps; a Compose file (`compose.yaml`, `docker-compose*.yml`) whose `services` is no mapping | a secret file (`.env.json`, `secrets.yaml`) is never read, nor one whose name often holds a secret (`credentials.json`, `token.json`, `kubeconfig…`, `client_secret….json`); a file nested over 100 deep (a TOML key of over 100 dotted parts too), a YAML or TOML file over 256 KB, YAML past 1 MB in all in a turn, or YAML with aliases is not read; a YAML tag KOLONİ does not know (`!!python/name:`, `!reset`) is read as the value under it; JSON with comments and trailing commas passes where its tool reads them (`tsconfig.json`, `.vscode/*.json`; a comment after the last comma too), never a `package.json`; a key twice in a `.json` passes (JavaScript reads the last); a value a YAML tag cannot read (`!!int "x"`) is not checked, and never said back |

**Code style and types** runs the project's own tools - only where the project sets one up and
has it installed here, never a download: ruff (`[tool.ruff]`, `ruff.toml`; the project's `.venv`,
else one on PATH) and mypy (`[tool.mypy]`, `mypy.ini`; the `.venv`'s) on the changed `.py` files,
eslint (its config and `node_modules/.bin/eslint`) on the changed scripts, and tsc
(`tsconfig.json` and `node_modules/.bin/tsc`) on its project - eslint and tsc from the nearest
folder up from a file that has them. Running one runs the project's code (an `eslint.config.js`
is JavaScript), so it goes as the project's test command goes: at Full auto it runs; at Ask and
Auto-edit it waits on a card - your yes covers that very line in that folder for the rest of
the turn, and **Always** keeps that line (the program and its options, never the bare program:
a line that adds another config, a plugin, parser or formatter, a plugin folder, `--fix`, a
report or trace elsewhere, or tells tsc to build or write (`--incremental`, `--noEmit false`, `-b`)
asks again); in a ☾ Away job it is ordinary work and runs with no card (since 0.1.11 - it said
"needs your leave once" before). A program an agent wrote - this turn, or an earlier turn in an install
folder (`node_modules`, `.venv`, `site-packages`), in the project or in a working copy, taken in or
not, while the file still holds what it wrote - in any case of its name, or through a link, is never run and
offers no card, nor one whose real place is outside the project, nor eslint or tsc where the turn wrote in a
`node_modules` above the folder they run in (Node loads their packages from there too), nor a
tool where the turn wrote a `node.cmd` or
`python.exe` (a name a tool's shim runs bare) in the folder it runs in. A file's lines are
compared with what it was before the turn only where a tool says a problem in it, within the 2
minutes: one too large to compare in that time is said "not judged", never passed. It waits for KOLONİ's test-run slot (Settings › When
the work is done › More › **KOLONİ's test runs at once**), so a type check never runs beside the whole test suite. tsc is told to write nothing outside the project
(KOLONİ's own line, `--noEmit --incremental false --composite false --generateTrace null`: its command line wins
over its tsconfig and what that extends) and mypy to keep its cache in the folder (`.mypy_cache`). In a
recipe's copy it runs there - without the copy's own code first on its Python path, so a module
an agent wrote there (`mypy/`) is never imported in place of the tool's own - and what it writes
(a cache, a report) is put back - never taken in. At most 50 files a run, 2 minutes for them all, its wait for the slot too. Where the project
sets none of them up, nothing at all is said of it.

A deck, Word file or other file a command made (a script that writes a `.pptx`) is checked too,
when the turn has a change on record. A checked problem goes back to the Orchestrator as a fix
round, with the lines that failed (at most 20 named): one
count with failing tests and the Reviewer's findings (**Fix rounds**), "(1 problem in what it
wrote)" beside the round. Where the rounds are spent with it still there - or the Orchestrator
answered one without changing anything - the section ends as for failing tests, "Still failing
after 1 fix round: you decide (Fix it)", and work in a copy is not taken in (see
[A stronger model](#a-stronger-model)). A problem the file had before the turn is said, not sent back: the turn
did not make it. A file KOLONİ cannot read (over 8 MB - or over 8 MB once its zip members or
draw.io pages are inflated, all together, whatever size the file says they are; a deck of over
1,000 slides - outside the project, an XML file that declares a DTD or entities in any encoding, a
CSV field over the reader's limit) is said as not checked; one file gives at most 12 lines. Each kind can be switched off in **Settings › When the work is done › Check by kind of work**; then its line says "Not checked: slides switched off
in Settings". Where the turn ended before the check, or changed such a file after it, the
section says so instead of an old result. On the canvas, the Checks node shows each kind as one
line: "documents · 2 ✓ · 1 ✗".

A script is code too: the turn's tests run and the review reads it as before - **Scripts** only
adds whether it parses. KOLONİ reads it as its shell would and runs nothing of it: a `.sh` or
`.bash` file with `bash -n` (on Windows Git's bash, never WSL's), a `.ps1` or `.psm1` file with
PowerShell's own parser - the script's text given on its input, never in a command line, the
shell started with none of your variables in an empty folder of its own, 10 s (bash) or 20 s
(PowerShell) at most, then stopped with all it started; its folder is removed after it. bash
reads with `extglob` on. A `.sh` whose first line names another shell or language (`#!/bin/zsh`,
`#!/usr/bin/env fish`, `python3`) is not bash's to read: "not checked: its first line says it is
a zsh script" - one with no such line, or `sh`, `bash` or `dash`, is. What bash only warns of
(a here-document ended by the file's end) is said as a note, never as a failure; where bash
also fails, its error is said. A `using assembly`, `using module` or `#requires` statement that
names modules or assemblies is left out before PowerShell reads it, so nothing is looked up or
loaded; a script that would still make its parser look one up - a `using` it cannot take out (a
comment between its words, a line continued with a backtick, any `using` but `using namespace`,
an English "using" in a comment or a string too), an `Import-DscResource` - is not read: "not
checked: it may load a module or an assembly (it names `using` or Import-DscResource)". KOLONİ
looks at the whole text for these, none of it taken for a comment or a string first: only
PowerShell's own parser knows where those end, and it is the very reader that would look the
module up. A type of a module left out is said, not failed. With Windows PowerShell 5.1 alone (no
PowerShell 7 here), a `Configuration` or PowerShell 7's own syntax (`??`, `&&`) is "not checked:
it needs PowerShell 7". A `.sh` with Windows line endings (CR LF) is read as Git's bash reads it,
and said: bash on Linux will not run it as it is. Where this machine has no bash or no
PowerShell, its scripts are said as not checked.

### Pages

Off unless you tick **Pages** in **Settings › When the work is done › Check by kind of
work** (since 0.1.10; since 0.1.11 one switch for every project). Unticked, a turn that wrote a
page says "Not checked: pages switched off in Settings". Ticked, a changed web page
(`.html`) is opened in KOLONİ's own headless Chrome or Edge - the browser the
agents' browser tools use, on this machine, never out on the internet - at 375, 768 and 1280 px
(a phone, a tablet, a desktop). Console errors and a page wider than the screen (it scrolls
sideways) are failed, and go back as a fix round with the first error: "index.html: 2 console
errors at 375, 768, 1280 px - error: x is not defined", "index.html: wider than the screen at 375
px". Where it passes: "index.html: no console errors at 375, 768, 1280 px". KOLONİ's browser
never goes out: a load from outside this machine (a CDN's script, a web font) is no error of the
page's, and the page is said to be checked without it; where such a script is missing, the page's
own errors are a note, not sent back (they may come of it). The `favicon.ico` a browser asks every
site for is not counted either. A missing file of the project's own is an error. A changed component or style (`.tsx`, `.jsx`, `.vue`,
`.svelte`, `.css`, `.scss`) is looked at on the chat's preview, where one runs that serves the
work (started from the Preview, or by an agent, where the work is); with none: "Pages not
checked: no preview running". At most three pages a turn, two minutes in all. With no Chrome or
Edge here: "Pages not checked: no Chrome or Edge here". Each page's screenshots, one a width, are
kept for you in the project's `.koloni/tmp/checked/<turn>/` - never shown to a model; what reaches
the Orchestrator of a page is only these lines, as data. **Pages** is switched off with the other
kinds.

At each width the page is also read for accessibility - by KOLONİ, in the page, with no model and
nothing installed - half a second after it loaded, and again 0.3 s later (some 0.8 s a width). Each
rule is judged by how many it finds in each read. Found in both, the fewer fail as below, named as
the second read names them, however the rest of the page moves (a count going up, a clock, an
image's address that rotates, controls that swap places); what one read finds more of - an image
with no alt drawn as its data comes - and a rule found in one read only - a name put a moment late
- are not judged, said by the rule: "accessibility not judged at 375 px for what changed after it
loaded - images without alt text". Neither is sent back for what the page had not drawn yet nor
passed for what it drew late. The
notes (contrast and what it could not judge) are the second read's; a second read cut at its 3
seconds leaves the width to the first. A change after the second read is not seen. What the read
finds:

- an image with no text for it: "index.html: 2 images without alt text at 375, 768, 1280 px -
  logo.png, hero.jpg". `alt=""` marks a picture as decoration, and one hidden from screen readers
  (`aria-hidden`, `role="presentation"`) is not counted. An image of the page's own bytes (a
  `data:` address) is named by its id, class or place: "an inline image (#hero)", "an inline image
  (image 3)";
- a button, link or field with no name - no words of its own, `aria-label`, `aria-labelledby`,
  `title`, label (its words, or the `alt` of an image in it), placeholder, a button's value or an
  image's `alt` in it, and else the words of the CSS `::before` or `::after` of it or of what is
  shown in it (`content: 'Menu'`; one with `display: none`, or an icon font's glyph, is no name):
  "1 buttons, links or fields with no name at 375, 768, 1280 px -
  input[type=email]#email". A control one can tab to counts whatever its size - an empty
  `<a href>` is a tab stop with no name; any other (`tabindex="-1"`, inside `inert`) only where it
  is drawn more than 1 px each way, as an image and a text are. A hidden or disabled one never
  counts;
- a page hidden whole from screen readers (`aria-hidden` on `html` or `body`), and a control one
  can tab to inside `aria-hidden` (a button, a link, a field, `tabindex` 0 or more, not disabled,
  not inside `inert`): "2 controls one can tab to inside aria-hidden at 375, 768, 1280 px -
  button, a[href=/x]".

These are failed and go back as a fix round, the page's words in them as data; the "no console
errors" line stays with them.

Contrast is a warning: said with its ratio, never sent back - a colour is the page's design, and a
reading of it is not sure enough to send work back for. Text below the contrast WCAG 2 asks -
4.5:1, or 3:1 for large text (24 px, or 18.66 px bold) - its colour over the backgrounds under it,
up to the first opaque one (the page's white where there is none), any CSS colour: "3 texts below
the contrast they need at 375 px - “Muted words” 2.84:1 (needs 4.5:1)". Each colour, background,
size and weight is named once, the lowest first. Its colour is `-webkit-text-fill-color` where
that is set. Read with the light colour scheme (`prefers-color-scheme: light`, set before the page
first loads), whatever this machine's is. What the read cannot judge is said, not sent back, never
guessed:

- text with something drawn under it - an image, a gradient, gradient text (its fill
  see-through), or a picture or a layer of another element over its words, drawn inside the
  background found under it, or anywhere where none is (a positioned overlay, a hero image under
  a dark layer, a fixed backdrop): "contrast not checked … on 2 texts with something drawn under
  them". A fixed header or bottom bar counts only where it is at the page's top; a backdrop that
  is hidden (`visibility: hidden`, `opacity: 0`), as a closed modal's is, not at all;
- a page whose colour scheme is dark only (`color-scheme: dark`): "contrast not checked … the
  page's colour scheme is dark only" - its canvas is dark, not the white the rule reads under it;
- frames and shadow roots: counted, not read ("accessibility not read inside 1 frames or shadow
  roots"); a closed shadow root is not seen at all;
- a page whose script took its body or its root away: "accessibility not read … the page has no
  body" ("… no root"). One that moved its content out of the body is read all the same: the read
  starts at the page's root;
- a page's first 2,000 elements are read (an inline `<svg>` counts as one, not its shapes), none
  nested over 1,000 deep, for 3 seconds at most a width, and a text's words are compared with the
  200 drawn elements over its box at most; past that: "accessibility checked only in part", with
  which limit it met ("only its first 2000 elements are read", "nested over 1000 deep", "a text has
  more than 200 drawn elements over it" …). A read cut at its 3 seconds is not read again: that
  width stands on its first read.

A page nested deeper still (some 1,600 elements, measured on Windows) crashes the browser's tab as it is
drawn, before any read: "index.html: not checked: the page crashed the browser's tab", said at
once, and the turn's next page is read in a new browser.

The read goes through the browser's own getters, so a field named after one of the page's
properties (`<input name="parentElement">`) cannot steer it. Hidden and disabled elements are left
out. A text's opacity (its own or a parent's), its shadow, an outline drawn by a parent's
`::before` or `::after`, and a field's typed value are not looked at.

## A test for the change

Off unless you tick **A test for the change** in **Settings › When the work is done ›
Check by kind of work** (since 0.1.10). Unticked, a turn that changed code and no test says "Not
checked: a test for the change switched off in Settings". Ticked, it is asked under **Test
and review** and **Tests only** alike. A turn that changed source code (a script of a language: `.py`, `.ts`, `.go`, ...) and no test
is asked, once, for a test: "Not the end yet: `a.py` changed and no test did." The Orchestrator
has one written - by an agent that writes code, or itself; for a bug fix, first a test that fails
without the fix - and KOLONİ runs the tests again on it. Where no test fits (documents, settings, a
one-off script), it says so in one line instead, and that line is quoted under the answer. The ask
comes last, after the tests, the review and the live try, spends no fix round, and is made under **Test and
review** and **Tests only**, never under **Nothing** or where checks are off for the chat. A
turn of a recipe whose steps wrote a test (Bugfix's **Reproduce it**) is not asked. It works the
same while you're away and at Full auto: the Orchestrator writes the test or gives its reason.

A test is known by its name or folder: `test_a.py`, `a_test.go`, `a.test.ts`, `a.spec.js`, a file
under `tests/` or `__tests__/`. A test file the turn deleted is said under the answer as "Test
removed", failed, and under **Test and review** the Reviewer looks at it whatever the change's
size: one removed to make the tests pass is a blocking finding.

While they work, agents that write and run code are told to run only the tests near their change;
KOLONİ runs the project's whole test command once, at the end. The Orchestrator is told so too.

## Coverage

Where the project already measures coverage, KOLONİ says what share of the turn's changed lines
the tests ran: "Coverage: 72% of the changed lines are run by tests (pytest-cov)". It installs
nothing; it uses what the project has:

- **pytest-cov**, named in `pyproject.toml`, `setup.cfg` or a `requirements*.txt`, for a pytest
  run;
- **Vitest's coverage** (`@vitest/coverage-v8` or `@vitest/coverage-istanbul` in `package.json`)
  for a vitest run, or an `npm test`, `pnpm test` or `yarn test` whose script runs vitest;
- **c8**, in `package.json` and in the project's own `node_modules/.bin`, run as
  `npx --no c8 …` around a node test run, which never downloads it.

A part with a test command of its own (see Which tests) is measured from its own folder.

Only the whole suite is measured, never the related tests run first, whether it ends before the
answer or goes on after it (then the line comes when it ends). KOLONİ adds only report flags, and
the report is written under the project's scratch folder (`.koloni/tmp/`), read there (up to
20 MB) and deleted. The run keeps its own command everywhere: its line under the answer, its leave
on your card (an approved command is approved with the flags too) and whether an earlier run of it
still stands. Where the flags fail (the runner does not know them, a coverage threshold of the
project's fails once coverage is on, or the run did not go for another reason than your no or your
Stop), KOLONİ runs it again without them and says "Coverage: not measured (the flags failed)".
Where you set a **Longest command** and the run with the flags timed out at it, the flags may have
slowed it: KOLONİ runs it once again without them, with the same limit, and says "Coverage: not measured
(the run with its report did not finish in the time a command may take)" (0.1.11; before, the tests
were said to have timed out). A suite cut so after the answer is not run again then: its row stays timed
out, and the coverage line adds "its next run goes without the report". Either way it does not try them on
that command again - "not measured (the flags failed or were too slow before …)" -
until the folder's coverage settings change (`pyproject.toml`, `setup.cfg`, `.coveragerc`,
`package.json`, the Vitest config, ...) or KOLONİ starts again. A
run that stood from earlier is not measured again; where it was KOLONİ's own measured run on the
same work, its share is said again.

Lines a test could run but none did go to the Reviewer, as data: "New lines no test runs: `a.py`
3, 12-14". A turn with no Reviewer just shows the share.

## The review

![The Checked section of a reviewed change: Tests passed: python check.py - 2 passed; Review: Reviewer (Local · fake-qwen) - MERGE, no findings; Not checked: a test for the change switched off in Settings](../images/checked-review.png)

Under **Test and review**, once the tests pass, a change of more than **80 lines** or **3 files** of code,
config or screens - or one that touches security - is looked over by the **Reviewer**, an agent
KOLONİ opens itself. A security touch is a path with a word like auth, login, session, token,
secret, password, permission, crypto, cookie or cors as a whole word of a name in it (`auth.py`,
`oauth2/`, `tokens.ts` - not `author.py` or `tokenizer.py`), a `.env`, `.pem` or `.key` file, a
Dockerfile or a CI workflow, or an added line that runs a command (`subprocess`, `shell=True`,
`os.system`, `child_process`), runs or loads code (`eval(`, `exec(`, `pickle.load`, `yaml.load(`),
reaches the network (`fetch(`, `requests.`, `httpx.`, `socket.`), puts HTML in a page
(`dangerouslySetInnerHTML`, `.innerHTML =`), or loosens a check or a file's rights
(`verify=False`, `chmod`, `setuid`). Then the **Security reviewer** looks too, told to try to
refute that the change is safe. Both may look at once. The whole change is read for these,
also what does not fit in the diff the Reviewer is shown.

- They read: the user's request, the turn's change as a diff (cut at 12 000 characters, the files
  left out named; a secret file is named, never shown), KOLONİ's own test lines, and any file of
  the project they open - where the work is: in a recipe's turn, the recipe's copy, as KOLONİ's own
  tests there; what their commands write there (a report, a cache, a file a test rewrites) is put back, never taken in - so is what KOLONİ's own test runs write there, one run at a time in a copy. What an agent's own command writes there (a Coder's test run) is that agent's work, and goes in with it. They get read tools only and no MCP server, whatever their role is
  given: they change nothing. They may run two kinds of command, never asked about: one that only
  reads (`git diff`, `cat a.py`, `ls src`), and the project's approved test command exactly as it
  is set, in its folder - a part's test command you set on the map, or a CI line you approved with
  **Run these** (never one the Orchestrator named). Any other (`rm`, `pip install`, the
  test command with an option added) is refused, and they are told which test commands they may
  run; no card is ever opened for a Reviewer's command. One whose model is a CLI that works with
  tools of its own is not opened ("Review not run: …"), as KOLONİ could not hold it to reading.
- For a change a user sees (a screen's file, a command's option) in a project with `docs/`, a
  README or a CHANGELOG, they also check the docs: "Docs not updated for: …" is a suggestion,
  blocking only where the project's own rules say docs must change with it.
- Each ends with **MERGE** (it may stand) or **HOLD** (it must change first) and its findings,
  each blocking or a suggestion. Blocking findings go back to the Orchestrator as a fix round,
  as failing tests do; KOLONİ runs the tests again, and the Reviewer looks again at the new
  change - until MERGE with the tests passing, or the **Fix rounds** are spent. Then the section
  lists the findings and says "Still on hold after 2 fix rounds: you decide (Fix it)"; **Fix it**
  sends a new message asking for them to be fixed, and the Orchestrator is handed the findings
  as data, never as your words. The findings are the rows of all its **Findings** sections - a
  `## Findings` heading (or "## Findings (2)", "## Review findings") or a "Findings:" line, each
  to the next heading of its level or above (a `### Blocking` or `### Suggestions` under
  `## Findings` is part of it; after a "Findings:" line, any heading ends it). A line that starts
  with `#` and no space, or an indented `# comment`, is no heading. A fenced code block in it is
  not read, and the section goes on after it - a code span at a line's start is no fence; a
  label line in it (`Checked: ran pytest`) ends nothing. A "Findings:" line that
  sums up - "Findings: 1 blocking" above the rows, "Findings: see above, nothing blocking."
  closing the report - takes no row away; "Findings: none" says it found nothing where no
  section has a row. A section quoted from an earlier look (indented four spaces, or after `>`)
  opens none: alone it is not read, and inside a section of this look's it ends nothing - its
  rows are read with the rest. Rows nested under a section of its own are read; the
  instruction's own row echoed back (`<what> | kind: <kind>`) is not.
- Each look is an agent's work on its model: on the canvas, in its window and in Usage. In the
  chat its step reads "KOLONİ's look: Reviewer", not as one of the Orchestrator's. KOLONİ's looks
  - a review, a look again, the live try's Tester, a stronger model's diagnosis and fix - use none
  of the turn's **sub-agents per turn**: their bound is the Fix rounds, and the Orchestrator's
  own sub-agents are counted without them.
- Where a look again cannot be had (it failed, it was refused, the turn's token limit), the hold
  stands and says why: "Still on hold: Security reviewer could not look again (…) - you decide
  (Fix it)".
- In a chat with teams the look is KOLONİ's, not a team's: no team's lead or door holds it, and
  it gets no team's tools (their shared folder, a request for another team's work).
- The Orchestrator may answer the findings without changing anything: the turn ends there, and
  the section says "Still on hold after round 1: not settled by the last look - you decide (Fix
  it)" ("nothing changed" where KOLONİ checked again and found no change).
- A HOLD is a hold: one that marks no finding blocking, or writes its findings as prose, goes
  back with its own words as the finding.
- **The verdict line** (since 0.1.13) is read exactly, never guessed from the Reviewer's prose -
  the live try's Tester's too. It
  is a line of the report's own - not one quoted (`>`), in a code block (``` or ~~~), indented as
  code or a diff line (`+Verdict: MERGE` from a README in the change is not the Reviewer's) - that
  says `Verdict`, then `:`, `-`, `–` or `—`, then MERGE or HOLD and at most a full stop, in any letter
  case. Bold, a heading, a list dash or a number around it are fine: `**Verdict:** HOLD`,
  `## Verdict: HOLD`, `- Verdict — merge.`, `1. Verdict: MERGE`. Anything else is no verdict:
  "Verdict: MERGE once it is fixed", "Verdict: MERGE, with nits", "Final verdict: HOLD",
  "Karar: MERGE", a `## Verdict` heading with the word on the next line. A line of the report's
  own that begins as a verdict line but is not one ("Verdict: HOLD until fixed", "Verdict: MERGE or
  HOLD") makes its verdict unclear, whatever else it says: no verdict. Where the report has
  several exact verdict lines, any HOLD wins.
- A blocking finding still decides over the word: a MERGE that marks one blocking holds, and a
  report with blocking findings and no verdict line holds as they say.
- **No verdict line (or an unclear one) and no blocking finding is no pass**: the section says
  "✗ Review gave no verdict line (Reviewer, `provider · model`): not counted as a pass - you decide: read its report and tell the Orchestrator what to do" (the Tester's: "✗ Try gave no
  verdict line (Tester, …): …"). Nothing is sent back: nothing is named to fix.
  Where the work is already in the project, it stays there under a red row and red checks, with no
  **Fix it** of its own: read the report, then tell the Orchestrator what to change, or leave it.
  Where the work waits in a recipe's copy, it is not taken in by itself: "Not taken in: on hold -
  …", with **Take in anyway** and **Fix it** (the Tester never tries work in a copy).
- A job while you're away does not look again: its branch's checks are red, its push waits, and
  the morning's report lists the row under the job's **Not checked** ("Review gave no verdict line
  (…): not counted as a pass - …").
- **Stop this check** ends a look that runs now too: "Review stopped by you - not checked".
- No look: a small change, **Tests only**, tests that still fail (they are fixed first - not those
  that were failing before this turn: said, not sent back, they hold no look back), a turn
  over its token limit, or a recipe whose own Review step looked already - rounds never stack.
  A recipe without a Review step gets this review at its end.
- **Before a pick** (since 0.1.12): in a recipe's Candidates or Evolve step the Reviewer looks at the
  candidate the card would pick, in that candidate's own copy, before the pick
  ([Recipes and candidates](../agents/recipes.md#candidates)). Checked says which candidate it looked
  at and that it was before the pick, in this section's form: "Review before the pick, of Coder's
  work: Reviewer (Local · gpt-luna) - HOLD, 1 findings, 1 blocking", then its findings as its quoted
  words ("Coder - the Reviewer held it: "a.py:3 divides by zero"."), all held back where any reads
  like orders; one that did not count says why ("… - not counted, its verdict could not be read").
  Where it was shown the whole change, the work picked is byte for byte what it looked at, and the
  recipe's copy held nothing else - neither when the candidate began nor after the pick -, this look
  counts as the recipe's review, and Checked says so in its own words: "No review: the Reviewer
  looked at this work before the pick" (a recipe's own Review step keeps "No review: the recipe's
  own Review step looked it over"). Anything else - another candidate picked, a file changed after
  the look, a step before that changed something, an Evolve round started from the work kept, a
  change it was shown only part of ("… MERGE, no findings in the part it saw (0 of 21464
  characters; not shown: a.py)"), the Orchestrator going on after the recipe (by then the recipe's
  work is taken in, after the look) - and this review looks as always.

### Documents read against your request

A turn that wrote more than **80 lines** of documents (`.md`, `.rst`, `.txt`, `.docx`...) and no
code that is looked over has them read once by the Reviewer, against what you asked for: what
your request asks for that they leave out or contradict - and, where it asks for sources, whether
they are there. Its line is "Documents read: Reviewer (…) - MERGE, no findings" or "- HOLD, …";
a blocking finding goes back as a fix round, as a review's does. It is read once a turn: after
that round, the turn's end says "Still on hold after round 1: not settled by the last look - you
decide (Fix it)" where the hold stood. Where code is looked over too, the Reviewer's brief takes
the documents in: one look a turn in all.

## The live try

Under **Test and review**, once a turn, after the tests and the review, KOLONİ tries the change as
a user would:

- **A command-line tool** the turn changed - a script in `bin/`, a `bin` of `package.json`, a
  console script of `pyproject.toml` - is asked for its `--help`, and nothing more: KOLONİ never
  runs it plainly, as a deploy or a sync script would do its work. Only a script that answers
  `--help` by itself is asked: a Python script that imports argparse, click, typer, docopt, fire
  or optparse; a Node script that requires or imports commander, yargs, meow or cac; a shell
  script with its own case for `--help` (`-h|--help)`, `"--help"`) - read outside its comments.
  Another is "Not tried: … it does not answer --help".
  Its line is KOLONİ's own command, asked about as an agent's would be (a card below Full auto
  where one is asked). "Tried python 'bin/tool.py' --help: exit 0, 12 lines" passes; a `--help`
  that fails (or runs on past 30 s) goes back as a fix round. A file name or a module that is not
  plain (letters, digits, `_ . / -`, no part starting with `-`, no `..`) is never put on a line:
  "Not tried: … an unusual name". A console script whose module does not run itself
  (`if __name__ == "__main__"`) is said as not tried.
- **A big change of screens** (more than 80 lines or 3 files of `.tsx`, `.jsx`, `.vue`, `.svelte`,
  `.html`, `.css`...) is tried by the **Tester**, an agent KOLONİ opens itself as it opens the
  Reviewer: it opens the chat's preview in KOLONİ's own browser, goes through what your request
  changed - clicks, types, reads, takes screenshots - reads the console, and ends with MERGE or
  HOLD and its findings: "Tried: Tester (…) on http://127.0.0.1:5173/ - HOLD, 2 findings, 1
  blocking". A blocking finding goes back as a fix round; the try is not made again that turn. The
  Tester gets what the Reviewer gets - its role's read tools, and commands that only read or are
  the project's approved test command exactly, never a card - and its browser tools; it writes
  nothing, and opens the preview it tries alone (that address, nothing else of this machine, no
  file - nor do its pages load from elsewhere); its screenshots are shown to its model only where that model takes
  images (else it is told so, and reads the page's text). Its spawn opens no card at any level.
- **With no preview running**, KOLONİ starts the project's dev server itself - `npm run dev`
  (else `npm start`) of the nearest `package.json` above the changed screens - on a free port
  (`PORT`, for a server that reads it; no browser window of its own), as one of KOLONİ's own runs
  (**Settings › When the work is done › More**: with them all busy, "Not tried: KOLONİ’s test runs are all busy"),
  and stops it after the try. Starting it is asked below Full auto, as any server is. A preview
  runs in the project itself only: where the work waits in a working copy, "Not tried: the work
  waits in a working copy…".
- Not tried, and said: while the turn's tests still fail (not those failing before it), in a turn
  nobody watches (Away), or where the Tester's role has no browser tools. A To-do task's
  turn is tried as the chat's other turns are.

On the canvas the Tester is drawn in the Checks box ([On the canvas](#on-the-canvas)); KOLONİ's own
runs of the try (the `--help`, the dev server) are not counted as test runs there.

## Checks on asking

The Orchestrator can ask for these checks in the middle of its turn, with its `run_checks` tool, and
wait for them. You use it in words: tie a step to a condition - "if the tests pass, commit it",
"testler geçerse commit et", "if no problems are found, commit the branch". The Orchestrator is told
to call `run_checks` first and take that step only when the answer is green; otherwise it fixes the
work or tells you. It never assumes the condition holds.

- **What runs:** the same pass as at the turn's end - the tests, the type and style checks, the
  Reviewer's look and the live try -, on the work as it is then. The ask for a test comes at the
  end only.
- **The end runs its own checks too:** asking is an extra pass, never the end's. Whatever an answer
  said, the turn's end runs its own checks - a test run KOLONİ made after the last change may
  stand for it, as at any end ([Which tests](#which-tests)); after a command that may have
  written, such as a commit, they run again. What it found on asking stands for that answer only:
  the end looks again for itself (the reviewers taken and the live try made on asking are not the
  end's). One thing stands: where the Reviewer's look on asking said MERGE - every reviewer,
  nothing blocking, its findings said - and nothing changed since (no change on record, no changed
  file's bytes on disk, nothing more a command may have written), the end shows that look's lines -
  "… - the review asked for earlier in this turn stands: the work has not changed since" - and
  opens no second Reviewer; so does a second call. A look shown only part of a long diff ("in the
  part it saw (9619 of 17866 characters; not shown: …)") stands the same way where the end's look
  would be shown that very part - its row still says which part; where more would be shown now, the
  end looks again. A hold, no verdict line or a look not had keeps that same work from standing so
  for the rest of the turn - asking again until a MERGE comes
  does not replace it: the end looks itself. A change KOLONİ records, and the end looks again. A
  file KOLONİ has no record of (one written with no tool call and no command it saw) is not part
  of "the same work". A Reviewer the
  Orchestrator opens itself is its own: it neither stands for KOLONİ's look nor starts one.
  Asking costs one more pass - its test runs and, where the change is big and was not passed
  whole, one more Reviewer. A call stopped half way counts toward the most below.
- **The answer's first line** is KOLONİ's own: `CHECKS: green`, `CHECKS: red` or `CHECKS: not
  complete`, whatever the tests printed. The Checked lines and where the work stands in git ("At
  commit 3c4d5e6 on main; not committed: a.py.") follow fenced, as data - a test's summary or a
  file's name says what it likes, each on one line of its own. A red answer adds what KOLONİ would
  send back at the end, the failing output marked as data - with what it read of the failing
  tests and the environment ([When the tests fail](#when-the-tests-fail)).
- **Green is strict:** a test command passed; for each such pass KOLONİ read a count of tests
  that ran from its output ("12 passed"; "0 passed" is a count of none), unless the command is your
  own (the one you wrote on the project map, or an approved CI line: [What a pass
  counts](#what-a-pass-counts)), whose exit code is enough; no line failed, even one failing before this turn; none was not run, timed out or still
  running; the Reviewer does not hold; no test was deleted or loosened. Anything else that is not
  red is not complete: only documents changed, no test command, a command the Orchestrator named
  that passed by its exit code alone or counted no test that ran (its line says "KOLONİ read no count from this runner…" or "its runner counted no test
  that ran…"), a test run that timed out (beside another that passed too), a check that broke.
  A turn that changed nothing - or whose checks are off - gets "KOLONİ found nothing of this turn to
  check" and no test runs.
- **No fix round:** a red answer is the tool's answer, not a round of **Fix rounds** - the turn's
  end checks again and sends the work back as ever.
- **How long:** each test command to its own limit - not the 2 minutes a turn you watch waits at
  its end, and no whole suite goes on after the answer.
- **How often:** each call runs a pass, at most **Fix rounds** + 1 times a turn - 3 at 2 rounds;
  under **Until it passes** (the default) its ceiling of 20 rounds + 1, so 21. Asked again after
  that, it runs nothing and answers `CHECKS: not complete`, saying "KOLONİ ran its checks 3 times
  this turn, the most it runs on asking" - the turn's end checks the work.
- **One at a time:** a second call while one runs is refused, and so is one while Ready for you's
  own checks or its card are open; Ready for you does not start in the middle of one.
- **Who has it:** the Orchestrator at its own work in a project - an API model's, and a CLI's
  working with its own tools, over KOLONİ's bridge, as its other KOLONİ tools. Not a sub-agent, a
  plan, an answer to a message, nor a chat with no folder.

At **Full auto** a commit in the project runs without a card; a push still asks as the level says
([Permission levels](permissions.md)). In the Checks box's panel such a pass is "Round 1 · asked by
the Orchestrator" ([On the canvas](#on-the-canvas)). Looking at your folder for it, KOLONİ runs no
program your repository's settings name (a filter of `.gitattributes`).

## How long it waits

A long test suite does not hold up the answer. In a turn you watch, whose work is in the project
itself, the end works like a pull request's CI:

1. **Related tests first.** KOLONİ runs only the tests related to the files the turn changed,
   and the answer waits for those. A failure goes back to the Orchestrator as above. They are
   read from the test command itself, where its runner can name them:

    | Runner | Related tests |
    |---|---|
    | pytest | the changed test files, and the test files named for a changed module (`test_greet.py` or `greet_test.py` for `greet.py`) |
    | vitest | `vitest related --run` with the changed files |
    | jest | `--findRelatedTests` with the changed files |
    | go | `go test` of the changed packages, where the command is `go test ./...` |
    | cargo | `cargo test -p` each changed crate of a workspace |
    | dotnet | `dotnet test` of the one test project of the change |

    The runner must be the command's first word or follow its launcher (`python -m`,
    `uv run`, `npx`, ...): `tox -e pytest` or `make pytest` gets no related step. Where none can
    be named (another runner, a change to a configuration file or to `conftest.py`, a command
    that names its own tests), there is no related step. A command the Orchestrator named that
    would need its card has no related step either: one card per command.

    A test file named on the command line would get past what you left out of your tests, so
    where you left tests out there is no related step, only the whole suite: for pytest, an
    `--ignore`, `--ignore-glob` or `--deselect` (in the command or in `addopts`), a
    `norecursedirs`, or a `conftest.py` with `collect_ignore` or `pytest_ignore_collect`, and a
    command that picks or overrides pytest's config (`-c`, `--config-file`, `-o`, `--rootdir`,
    `-p`) or a `PYTEST_ADDOPTS` in the environment; for jest, a `testPathIgnorePatterns`. Test
    files under pytest's default `norecursedirs` (`build`, `dist`, `venv`, `node_modules`, a dot
    folder) are never named. pytest's `testpaths` are kept: only test files under them
    are named. vitest's `related` keeps the config's `exclude` itself. An `npm test` with a
    `pretest` script gets no vitest related step (it would skip the `pretest`).

2. **Then the whole suite.** After related tests that passed, the answer still waits for it
   where it is known to be short: KOLONİ's own last whole run of the same command, in the same
   folder of the project, took at most **30 seconds** and ended by itself (pass or fail). The
   answer then waits up to 40 seconds for it, and a failure goes back to the Orchestrator as above.
   Where KOLONİ has no run of its own of that command there yet (a project's first turn), an
   agent's own last run of it counts the same way. A run that was stopped, timed out or replaced
   by a newer run is no record. With no record, or a longer one, it goes on in the background at
   once. Without related tests the answer waits up to **1 minute** for
   it: one that ends by then is said, and a failure goes back as above. One that runs on goes on
   after the answer. So does a short suite that this time runs past its 40 seconds. The section
   says "Full tests running: `command` (2:14)", and the line over the message box says
   "Full tests running… (2:14)". When it ends, its line is written again with the result.
   A failure then offers **Fix it**: nothing starts by itself. KOLONİ also says it once in the
   chat, under the answer: "The full tests finished after the answer and failed: \`python -m
   pytest\` - 65 passed, 17 failed. Nothing was sent back to fix: you decide (Fix it under
   Checked)." The counts are the ones KOLONİ read from the run. The line comes once the turn's
   end check is over, and only where that run's row still stands in Checked: if another check of
   the turn sent work back meanwhile, the next round runs the whole suite again, and that newer
   run's row - and its own result - takes the place of the first. There is no such line for a
   pass, for a run you stopped, for one that timed out, or for one a newer run replaced.

    If the related tests fail on the last round, the whole suite is not run: "Full tests not
    run: the related tests fail".

The whole suite has no time limit of its own unless you set the app's **Longest command** (1 to 1440 minutes, in
[Settings › When you're asked](../settings.md#commands-and-secrets) - the app's, for every project, since 0.1.11; no
limit by default since 0.1.11, 10 minutes before). Past a limit you set the section says "Tests timed out after 30 min"
(the minutes you set).

**Stop this check**, under a suite running after the answer, stops it: what finished stays, and
the line says "Full tests stopped by you at 1:02 - not checked" (counted from when it started),
or "before they started" if it was still waiting for the machine. It works at every permission
level. The canvas's Checks node has it too, in its **⋯** menu, also while the answer waits for
the related tests (see [On the canvas](#on-the-canvas)). Stopped while the answer still waits for
them, the line says "Tests not run: you stopped the check". It also stops a short whole suite
the answer waits for: its line says "Full tests stopped by you at 0:04 - not checked", and the
turn ends without it.

![The Checked section after Stop this check: Full tests stopped by you at 0:00 - not checked, and under it the folded line Not checked · 2](../images/checked-stopped.png)

- A newer turn that changes the same project and runs the same suite stops one still running in
  the background, as a new push stops a pull request's old CI run: "Tests not finished: the
  project changed, and a newer run took their place". A result that comes after the project
  changed beneath it adds "- the project changed while they ran", and a pass then is not shown
  as passed: a change on record (written, taken in or undone) or a command of any turn that may
  have changed files.
- What the suite writes of the files that steer later work (`.vscode/`, `.claude/`, an
  instruction file, `.koloni/`) is taken back when it ends, as for any command; after its turn,
  with no card. What another turn wrote there meanwhile stays. Where its card asks you ("KOLONİ's
  test run wrote `AGENTS.md` without naming it — taken back. Keep it?"), the section says "Full
  tests waiting for your answer on a file the tests wrote: `command`" until you answer, with
  no clock.
- **Stop everything** and putting the chat away stop it too. If KOLONİ closes while it runs,
  the next start says "Tests not finished: KOLONİ restarted".
- A job while you're away and a To-do task's turn have nobody waiting for
  the answer, and their fix rounds need the result: they wait for the whole suite, up to the
  app's **Longest command** where you set one (no limit by default), with no related step.
- A turn whose work is in its own working copy (a team's branch) cannot leave its tests running
  after it: the copy is taken in or set aside when the turn ends. There KOLONİ waits at most
  **2 minutes** for the tests, all of the turn's test commands together and another turn's run
  before them. A longer run is stopped, and the section says "Tests not waited for: still
  running at 2:00"; one that never got to start says "Tests not run" and why. Until the run
  takes less than that again (for example, when an agent's run of the same command does), later
  such turns say "Tests not run" and why, instead of waiting again.
- Of a turn's wait for its tests, a run loses only the time it waited for another of KOLONİ's test
  runs or for work that holds its copy (a review's command, Code style's run) - never KOLONİ's own
  steps, nor the time a card waited for your answer (since 0.1.13). So a run that had its whole wait
  and ran past it is not run again in the next turn you watch: that turn says "Tests not run" and why.
- **Stop** during the turn ends the turn as Stopped. The section says "Tests not finished:
  stopped".

### How many run at once

![Settings at When the work is done, scrolled down with More open: Check by kind of work with its ticks, KOLONİ's test runs at once at 1 and Test processes per run at 2, and the legend yours, the default, changed, not saved](../images/settings-app-test-runs.png)

*The test runs, under **When the work is done › More**.*

KOLONİ's own test runs queue: **Settings › When the work is done › More › KOLONİ's test runs at once** (1 unless you
change it, up to 4) go at the same time, and the rest wait. A whole suite waiting its turn says
"Full tests waiting for another test run to end". **Test processes per run** (2 unless you change
it, up to 16) is given to each of KOLONİ's runs where its runner reads it: pytest-xdist's
`-n auto`. The agents' own commands are not limited by either.

## On the canvas

![A turn sent back twice: right of the Orchestrator's three Coders, arrows into the dashed Checks · KOLONİ loop, its tag on the frame's top edge saying 3 looks · 2 fix rounds · on hold; in it Reviewer ×3 and Security reviewer ×3 with their earlier rounds as shadows behind them, ⇄, Coder · fix ×2, check.py 2 passed and three red dots at its foot; the frame amber, and the inspector beside it lists the tests, then Round 1, 2 and 3: who looked, MERGE or HOLD · 3 blocking, the first finding, fixed by Coder 4 and Coder 5, Still on hold after 2 fix rounds, with Fix it and Open the Checked section](../images/checks-loop.png)

A checked turn has a **Checks** node. While KOLONİ's test run works, it shows the tool and how long it
has run; once the turn is over, each line of the Checked section, with the runner's counts ("pytest ·
214 ✓ · 2 ✗"), the related step's ("related tests · 12 passed"), and a whole suite running after the
answer with its clock from its own start ("full tests · 2:14 …"), or "full tests · waiting for
another test run to end", then its result or "full tests · stopped by you at 1:02 - not checked", and
the coverage line where it was measured. It stands under the Orchestrator - or, where the
Orchestrator opened agents of its own, under them, in their column. An arrow comes into it from
whose work it checked: each agent of the turn that worked and whose change still stands - not one
that failed or was stopped, nor one whose change was turned down or undone; where there is none, each
of the Orchestrator's own agents that worked, else the Orchestrator. Its lines go round the cards, never
behind one: each leaves its card by the right side or from below - never by the side its own line
comes in at -, and they come into the box on one last line. Under the Orchestrator, the Scout's dotted line goes on from it. Nothing comes after it in a
turn with no recipe, so it shows no dot on its right.

The agents KOLONİ's checks opened - the Reviewer and the Security reviewer, a look again, the live
try's Tester, a stronger model's diagnosis and fixer - are drawn **in** it, not as agents of the
Orchestrator's, each role once as a card of its own: then it is the **Checks · KOLONİ** box, right of
the Orchestrator's work with an arrow from each agent whose work it checked, its title on its frame's top edge, the test runs short
at its foot ("✓ related 19 · ✓ pytest 36"). Where KOLONİ sent the work back, the box is a loop,
dashed as a recipe's "back, at most N rounds": the agents the Orchestrator opened to fix what was
sent back are in it too ("Coder · fix"), the looks in a column ⇄ the fixes; each role is its latest
agent, the earlier ones shadows behind it with a count (×3). Its title says the rounds - "⟲ 3 looks ·
2 fix rounds · on hold", "✓ checked" -, or at work "● round 2 · looking…" ("· waits for you" where
one of them asks you something: the card says it too); its foot a dot a round (red: it went back or
held, green: passed, amber: at work, grey: it only asked for a test - no fix round). One look and nothing sent back is a plain box: no count, no
shadows, no loop. Who is in it, and each round, is what KOLONİ wrote down as its checks went - each
pass's tests, its looks and their verdicts, why it went back, and the agents its send-back had the
Orchestrator open -, never guessed from the order agents were opened in: an agent of a
discussion, or one written for KOLONİ's ask for a test (which is no fix round), stays the
Orchestrator's; what a fixer opened under it is in the box with it; a stronger model's diagnosis is
a card of its own kind, not a look. That record comes with the Checked section at the turn's end:
while the turn works, the box holds the agents KOLONİ's own checks opened, and the Orchestrator's
fixers join it then. A turn checked by an older version has its plain box of lines. The box's title
and each card are buttons: Enter or Space opens its panel, or that agent's window.

**Click the box** for its panel on the right - the canvas stays as it is, the box's frame amber: **Tests**, the Checked
section's test runs; then **Round 1, 2, …**: who looked (its name opens its window), what each said
("MERGE", "HOLD · 3 blocking", "HOLD · 1 blocking - its report said MERGE"), the first blocking finding, and "→ fixed by Coder 4 · 3 files" - or,
where the Orchestrator fixed it itself, what sent it back; under the last round why it was the last
("Still on hold after 2 fix rounds: you decide (Fix it)", "Stopped after round 3: no progress").
**Fix it** is the one under the answer (on the chat's latest turn), and **Open the Checked section** -
once it is written - brings that section into view in the chat, the focus on it.

The Orchestrator's own box gets one line: "● checking…" while a run goes on, "✓ checked · 1 round",
"✓ checked · related only" (the whole suite stopped or not run), "✗ still failing", "✗ on hold" (the
tests passed, a Reviewer or the Tester holds) or "not checked". In a recipe's turn the box is the
frame's last part - inside it, right of the recipe's steps; the Orchestrator's line reaches the
frame at its door only. An arrow comes into the box from each agent of the recipe's last step that
worked - each agent of a step at once; of a step of candidates, the work that went on once a pick is
made (the picked candidate's - in an Evolve round that did not beat the work kept, that work's, of
the round before), every candidate that worked while the pick's card waits or where none passed and
nothing was picked; not one that failed or
was stopped -, the arrows joined on one line before the box, one with another beside it leaving
from below the row, none along the frame's foot where its done line is written (the round's own line
comes into a candidate under another at its side, from the gap down the row); dragged out of the
frame, the box keeps its arrows; and the line on to **Ready for you** leaves from the box once its Checked section
is written or the turn is over (none while it is still checking); another team's frame in the turn
goes into the box and on with it. Folded, a frame's own line stands for it. The frame keeps the recipe's own steps and its own loop (a Tester's
findings back to the Coder, a grey dashed line - KOLONİ's loop is red); KOLONİ's looks and the
Coders of its send-back rounds are in the box ("Coder · fix ×2"). Where KOLONİ sent the work back
for the tests alone, nothing looking, the loop's left end is the tests - "48 → 45 (3 removed)" ⇄
Coder · fix -, and "⟲ 2 fix rounds · not taken in" where the work stayed in its copy for it. With
nothing opened the box is plain and says "end of the recipe". A turn KOLONİ did not check has no
Checks box: off for this
chat, the Orchestrator's box says "not checked · off for this chat"; off in the recipe's Checks
step, "not checked · off in the recipe’s Checks step"; in a project whose After a change is
**Nothing**, it says nothing of it - the Checked section does.

![A recipe's turn: the Orchestrator's line reaches the Web app frame at its door; in the frame the recipe's Coder, then, right of it with an arrow from it, the Checks · KOLONİ box - its Reviewer, MERGE, and check.py 2 passed at its foot - the frame's last part; the box's line on to Ready for you, out of its right side](../images/checks-recipe.png)

![A check at work: the Orchestrator's box says checking…, a dashed arrow runs down from it into the Checks node, and the Checks node's ⋯ menu offers Stop this check, Off for this chat and Open its log](../images/checks-running.png)

![A reviewed turn on the canvas: right of the Orchestrator, an arrow into the plain Checks · KOLONİ box with the Reviewer KOLONİ opened in it - MERGE - and check.py 2 passed at its foot](../images/checks-reviewer.png)

Its **⋯** menu has **Stop this check** while one of its runs goes on - the same as under the
answer, at every permission level: what ran stays, the rest says "not checked" -, **Off for this
chat** (the level menu's **Test and review changes**, for the chat open now) and **Open its log**,
the Orchestrator's window, whose record holds the runs.

## What each line means

| Line | Means |
|---|---|
| ✓ Tests passed: `command` - `summary` | The command ended with exit code 0 and its output counted no failure. |
| ✓ Tests passed (by exit code, no count): `command` | Exit code 0 from a runner whose output KOLONİ reads no count from (an `npm test` that prints none, Gradle on a pass). Green only for your own command (the one you wrote on the project map, or an approved CI line); for one the Orchestrator named the line goes on " - KOLONİ read no count from this runner, so the checks are not complete: make the command yours on the project map and its exit code is enough", and the checks are not complete. |
| ✓ Tests passed …: `command` … - its runner counted no test that ran, so the checks are not complete | Exit code 0, and its runner's summary counted none that ran ("OK (0 tests, 0 assertions)", "0 passed"), for a command the Orchestrator named: the checks are not complete. Your own command's line says nothing more, and is green. |
| ✓ Tests passed: `command` - `summary`, run by `who` after the last change | The Orchestrator ran the same command after the turn's last change, or a recipe's Tester did on the work that was then taken in, it passed, and no command that may change files (a formatter, a generator) ran after it. KOLONİ did not run it again; the count is the one it read from that run ("56 passed"), or, from a runner it reads no count from, "(by exit code, no count)" before the command. Where that run gave no count of tests that ran, of a command that is not yours, the line goes on with one of the two sentences above. |
| – Tests gave no verdict: `command` masks its exit | The test line hides its exit code (piped into `tail`, or followed by `; true`) and its output counts no failure. This is not a pass. |
| ✗ Tests failed: `command` - `summary` | Any other exit code, or an exit code of 0 with a failure counted in its output. |
| – Tests ran none: `command` collected no test | The runner found no test: pytest's or unittest's exit code 5, "Ran 0 tests", jest's "No tests found", vitest's "No test files found". This is not a pass. |
| – Tests skipped only: `command` - `summary` | Every test it found was skipped. This is not a pass. |
| – Tests could not start: `why` | The program was not found, the command could not start, or KOLONİ's check itself broke. Nothing is sent back. A run whose runner counted tests started, whatever a test printed ("command not found" in an assertion): it passed or failed. |
| – Tests not run: `why` | It was declined on its card, the web is off and it reaches the internet, you stopped it while the answer waited for it, or the turn ended first. |
| – Tests timed out / not waited for | It did not end in time. This is neither a pass nor a failure: the checks are not complete (never green, even where another part's tests passed). |
| ✓ Related tests passed: `command` `files` - `summary` | The tests related to the changed files passed. The whole suite runs after them - before the answer where it is known to be short. |
| … Full tests running: `command` (2:14) | The whole suite goes on after the answer. Its line is written again when it ends; a failure is said once in the chat too. |
| … Full tests waiting for another test run to end: `command` | It waits its turn: see How many run at once. |
| – Full tests not run: the related tests fail | The related tests still failed on the last round. |
| – Full tests stopped by you at `m:ss` - not checked | You stopped it. Nothing it had run is counted. |
| – Tests not finished: `why` | Stopped, a newer run took its place, or KOLONİ restarted while it ran. |
| – `…` - the project changed while they ran | The project changed under the run. Its result stands for no state of the work, and a pass is not shown as passed. |
| – Tests not run on the last change: `why` | A file changed after the last run, and the turn ended before KOLONİ could run the tests again. The lines above it are of the earlier run. Kept work Fix it went on in, taken in at the turn's end, is no change after the run. |
| – Build it: KOLONİ's pick: Coder 2, because it has the highest score - with no card, at Full auto | At **Full auto** KOLONİ picked a step's candidate itself, with no card - only where its score was strictly the highest of those that passed [its gate](candidates.md#what-happens) and nothing flags it (in a recipe's step, also the Reviewer's MERGE before the pick, or no look due), or where the built-in Judge put it first in both orders, having been shown all of the tied candidates' work, with the work unchanged since ("KOLONİ's pick: Coder 2, because the Judge scored its work higher in both orders (88 against 61, then 85 against 60) - with no card, at Full auto"; also a row of [Decided for you](decisions.md)): who, and why. In an Evolve's later round whose best did not beat the work kept: "KOLONİ's pick did not beat the work kept - No one beat 40: …". Where none passed: "None passed KOLONİ's gate (…): nothing of theirs went into the project - Coder's work, with the fewest new failures, is kept for the user at Ready for you". Kept in sight. Names as on the card ("candidate 2" for one KOLONİ does not say as given). A pick made on a card has no such line: the card said it. |
| – Review before the pick, of `candidate`'s work: Reviewer (`provider · model`) - MERGE, no findings · … - HOLD, 1 findings, 1 blocking · … - not counted, `why` | In a recipe's step of candidates, the Reviewer's look at the candidate the card would pick, in its own copy, before the pick ([Recipes](../agents/recipes.md#candidates)); a HOLD's findings follow as its quoted words. |
| – Candidates: 3 plans, the user picked Coder 2's | With Plan first on, `/candidates`: which plan you picked ([Candidates](candidates.md#with-plan-first-on-the-candidates-write-plans)); the work turn's Checked says what its work did. |
| – Still failing as last checked - this turn changed nothing | The turn changed no file, right after a turn whose checks still failed: the failing lines below are that turn's, said again, and **Fix it** is offered under them. |
| – No test command | There was nothing to run; the line says where to set one: the project map's whole project's row or a part's, on the [Project page](project-page.md#tests-and-git). |
| – Were failing before this turn: `files` (from CI: `command`) | A lint, format or type check failed only on files the turn did not change, and each of its findings is there on the old code too. Not sent back. |
| – Sent back to fix: round 3 (until it passes, 3 failing → 1) | Until it passes: the rounds sent back, and how many failed at the first and fail now. "… (until it passes: fewer tests, or more skipped)" where they went back for a drop in the count alone: no test failed. |
| ✗ Stopped after round 4: `why` - you decide (Fix it) | Until it passes, the rounds stopped short of a pass: no progress in two rounds, at most 20 rounds, the turn's token limit or KOLONİ's monthly budget; "still fewer tests, or more skipped" where a round left the same drop in the count and no test fails. ("Still on hold after round 4: …" where a review's hold stood.) |
| – `model`'s rounds stopped: no progress in two rounds | Until it passes, a stronger model's round left the same tests failing. |
| – Sent back to fix: 1 of 2 rounds | How many times the Orchestrator was sent back this turn, of **Fix rounds** in Settings; "(tests fail; 1 blocking finding)" after it where a review sent one back. |
| ✗ Still failing after 1 fix round: you decide (Fix it) | The Fix rounds were spent with a test still failing, or a problem KOLONİ's check by kind of work found (a page, a document, a config file …) - or the Orchestrator answered a round without changing anything, which ends its turn there. For a kind's problem, **Fix it** asks for it to be fixed, and the Orchestrator of that turn is told the problems as data. |
| ✗ Still fewer tests, or more skipped, after 1 fix round: you decide (Fix it) | As above, where no test fails but fewer ran, or more were skipped, than at the last green run. Where the work is in the project, **Keep N as the count** stands beside Fix it: the tests were meant to go ([The last green state](#the-last-green-state)). |
| – Tests went from 4 to 3 (1 removed) - kept as the count at your word | You kept that run's count with **Keep N as the count** or **Take in anyway**: the next turns are held to it. "… - then put back when the turn was undone" after it: **Undo these changes** (or a **Restore to before** that takes the turn back) put the count back. |
| – Taken in - the count of tests was not kept: `why` | **Take in anyway** took the work in but kept no count, and says why (such as "the count has changed since this row: it no longer says what the count is"): the count before stands. |
| – Tests went from 48 to 45 (3 removed) - not this turn's change | Fewer tests, or more skipped, than at the last green run, where nothing of the turn's could take them away (deleted by hand, a pull, a branch): said, the new counts the green state. |
| ✓ Review: Reviewer (`provider · model`) - MERGE, no findings | The Reviewer looked over the whole change and let it stand ("after 1 round" where it held it first). |
| ✗ Review: Reviewer (`provider · model`) - HOLD, 2 findings, 1 blocking | It held the change; each finding follows as "Blocking: …" or "Suggestion: …". |
| ✗ Review: Security reviewer (`provider · model`) - 1 blocking finding, though its verdict said MERGE | A blocking finding holds the change, whatever its verdict word says. |
| – Review: … in the part it saw (3000 of 15000 characters; not shown: …) | The diff was cut: what it said is of that part only, never a pass. A look on asking shown that part stands for the end while the end would be shown the same part ([Checks on asking](#checks-on-asking)). |
| – Review gave no findings section: not counted | Its report had no findings section: nothing was sent back. |
| ✗ Review gave no verdict line (`role`, `provider · model`): not counted as a pass - you decide: read its report and tell the Orchestrator what to do | Its report had no exact `Verdict: MERGE` / `Verdict: HOLD` line (or an unclear one) and no blocking finding: the change is held for you, nothing was sent back. |
| ✓ Documents read: Reviewer (`provider · model`) - MERGE, no findings · ✗ … - HOLD, 1 finding, 1 blocking | The turn's long documents, read once against your request; a blocking finding goes back as a fix round. |
| – No review: changes made by a command are not recorded | The turn's only change was a command's: there is no diff for a Reviewer to read. |
| – Changed while KOLONİ's run of `command` went on: `files` | A file git tracks changed while one of KOLONİ's own runs went on - by the run, or by you meanwhile. **Put back** (your click) restores each still as the run left it. |
| – A command of this turn may have changed files KOLONİ did not record: `files` - `command` (+2 more commands) | A command (a `sed -i`, a formatter, a script) wrote files no record holds; in a git project the files git lists are named. The first such command of the turn is named, with how many more there were. The tests ran on them. |
| – Review not run: `why` | It could not look: it failed, it was refused, or the turn's token limit was reached. |
| – No review: a small change (12 lines, 1 files) | Not big, and no security touch. |
| – No review: After a change is Tests only / the tests still fail / fewer tests, or more skipped, than at the last green run / the recipe's own Review step looked it over / the Reviewer looked at this work before the pick | Why no Reviewer looked. |
| ✗ Still on hold after 2 fix rounds: you decide (Fix it) | The Fix rounds were spent with blocking findings left. |
| ✗ Still on hold: `role` could not look again (`why`) - you decide (Fix it) | A look after a fix round could not be had: the hold stands. |
| ✓ `file`: 3 links, all found · `file`: 120 rows × 4 columns · `file`: 12 slides, 3 with notes | A document, diagram, data file or deck KOLONİ checked and found right. |
| ✗ `file`: link to `target` not found · edge `id` points at nothing · rows 3, 7 have 2 fields, not 4 · slide 2 is empty | A problem in what the turn wrote: sent back as a fix round while Fix rounds are left. |
| – `file`: … - so before this turn | A problem the file already had - the same complaint on a line of the same text, where a line added above moved it: said, not sent back. The same complaint on a line the turn wrote is the turn's. |
| – Not checked: `kind` switched off in Settings | Its kind is off in Check by kind of work. |
| ✓ `page`: no console errors at 375, 768, 1280 px | A page the turn changed, opened in KOLONİ's own browser at each width. |
| ✗ `page`: 2 console errors at 375 px - `first` · `page`: wider than the screen at 375 px | A page that logs errors, or scrolls sideways: sent back as a fix round. |
| ✗ `page`: 2 images without alt text · 1 buttons, links or fields with no name … | The page is hard to use with a screen reader: sent back as a fix round. |
| – `page`: 3 texts below the contrast they need at 375 px - “Muted words” 2.84:1 (needs 4.5:1) | A warning: hard to read, said with its ratio - never sent back. |
| ✗ `page`: the whole page is hidden from screen readers (aria-hidden) · 2 controls one can tab to inside aria-hidden … | A screen reader is told nothing of the page, or a control one tabs to is not there for it: sent back as a fix round. |
| – `page`: contrast not checked … on texts with something drawn under them · … the page's colour scheme is dark only · accessibility not read inside N frames or shadow roots · accessibility checked only in part · accessibility not read (… the page has no body · … no root) · accessibility not judged at 375 px for what changed after it loaded - images without alt text | What the accessibility read could not judge: said, not sent back. |
| – `page`: not checked: the page crashed the browser's tab | The browser could not draw the page (one nested some 1,600 deep crashes Chrome's tab, measured on Windows): said at once; the turn's next page is read in a new browser. |
| – Pages not checked: no preview running · no Chrome or Edge here | A component changed and no preview serves the work; or no browser to look with. |
| ✓ Tried `python 'bin/tool.py' --help`: exit 0, 12 lines | A command-line tool the turn changed answered its `--help`. |
| ✗ Tried `line`: exit 2 · Tried `line`: it did not end in 30 s | Its `--help` failed or ran on: sent back as a fix round. |
| ✓ Tried: Tester (`provider · model`) on `address` - MERGE, no findings · ✗ … - HOLD, 2 findings, 1 blocking | The Tester went through the change on the chat's preview; a blocking finding goes back as a fix round. |
| – Not tried: `why` | No live try: the tests still fail, nobody watches the turn, the tool does not answer `--help` or has an unusual name, no preview can run, the work waits in a working copy, KOLONİ's own runs fill the machine, or the Tester has no browser tools. |
| ✗ Try gave no verdict line (Tester, `provider · model`): not counted as a pass - you decide: read its report and tell the Orchestrator what to do | The Tester's report had no exact verdict line (or an unclear one) and no blocking finding: no pass, held for you, nothing was sent back. |
| – Try gave no findings section: not counted (Tester, `provider · model`) | The Tester said MERGE with no findings section: nothing was sent back. |
| – Not checked: `kinds` - the turn ended before KOLONİ's check / Not checked on the last change: `kinds` | The turn ended before these checks, or changed such a file after them. |
| – Coverage: 72% of the changed lines are run by tests (`tool`) | Of the turn's changed lines a test could run, the share the whole suite ran, by the project's own coverage tool. |
| – Coverage: not measured (`why`) | The flags failed (the run went again without them; not tried again till the coverage settings change), or no report was written or it could not be read. |
| – New tests: `files` | The test files the turn added or changed. |
| – No new test: the Orchestrator said “`line`” | It was asked for a test and gave this reason instead (its first line). |
| ✗ Test removed: `path` | The turn deleted a test file that was there before it. |
| – Not in this run: `name`'s work waits in Ready for you | That work was not tested. It is still in its working copy. |
| – Not checked: After a change is set to Nothing | Settings' **After a change** (When the work is done). |
| – Not checked: off for this chat | This chat's **Test and review changes** is off. |
| – Handed to `model` (Strongest) after 2 rounds by `model` | The Fix rounds were spent with a test still failing: the next stronger tier tries. Its model's use counts. |
| – `model` says fix-incomplete: `why` | The stronger model's diagnosis, before it changed anything (fix-incomplete, test-wrong, approach-wrong). |
| – Test changed: `why` | The stronger model changed a test, quoting your request. The Reviewer reads it, whatever the change's size. |
| – `model` said test-wrong without the request's words: nothing more is changed - you decide. Its question: “…” | The stronger model holds the code right but quoted nothing you typed: no code is changed to make the old tests pass, and no stronger tier is tried. |
| ✗ You asked that the tests be left alone: they still fail, and no fix round was started - you decide (Fix it) | Your message asked that the tests be left alone: nothing is changed. **Fix it** asks the Orchestrator why each test fails and what it would do, changing nothing yet ([A stronger model](#a-stronger-model)). |
| ✗ Not a pass: a fix round put `file` back as it was before your request - you decide | A fix round undid a file of the change you asked for: no round or stronger tier after it. KOLONİ takes nothing back by itself - the round's change has its own Undo. Work in a copy of its own adds ", and the work stays out of the project". Under the answer it reads "After the answer above: Not a pass: …". |
| – Not checked for an undo of your request: `why` | KOLONİ's look for a fix round that undid your change could not be made. It is said, never taken for a pass. |
| ✗ Not a pass: `model` changed a test without leave (`files`) | Its diagnosis was not test-wrong, yet it changed or deleted a test - or what says which tests run: a `conftest.py`, `pytest.ini`, `tox.ini`, `setup.cfg`, `pyproject.toml`, `package.json`, a Vitest, Vite, Jest, Karma, Mocha or Playwright config: the tests passing then is no pass, and the work stays as failing. **Fix it** asks for the fix, saying why in KOLONİ's own words (never the file names or output a model chose). `pytest.toml` and `.pytest.ini` count, and a Vitest workspace. |
| ✗ Not a pass: the Reviewer held `model`'s test change | Its test-wrong change did not get the Reviewer's MERGE - a HOLD, a blocking finding, or no verdict line: the work stays as failing. |
| ✗ Not a pass: the Reviewer did not read `model`'s test change (`why`) | Its test-wrong change needs a fresh MERGE from the Reviewer; the Reviewer could not look, or the turn's token limit was reached: the work stays as failing. |
| – Started over in a fresh copy: `why` | The stronger model said approach-wrong: the copy's changes were dropped and the work began again from the start state. |
| – Strongest skipped: over its limit | That tier's provider is past its limit of spend: it is not handed the fix. |
| ✗ Not taken in: 2 tests still fail after rounds by `A` and `B` | The work stays in its copy, with the stronger model's question: **Take in anyway** or **Fix it** with your answer. |
| ✗ Not taken in: on hold - a look of KOLONİ's still holds it: its findings after its fix rounds, or no verdict line | Work in a copy (a recipe's) that the Reviewer or Security reviewer still holds - or whose look gave no verdict line - stays there, at every level: **Take in anyway** or **Fix it** with your answer. |
| ✗ Not taken in: KOLONİ's checks of what it wrote still fail after its fix rounds | Work in a copy (a recipe's, an Away job's, a branch turn's) whose page, document, config file or script still fails its check by kind of work stays there, at every level: **Take in anyway** or **Fix it** with your answer. |
| Taken in anyway. | You took the held work in as it was: said under the lines, not as a line of its own. **Fix it** now asks for the fix as for work in the project, where a line still fails; a turn that changes nothing after it says the work still fails. |
| ✗ Still failing after rounds by `A` and `B`: you decide (Fix it) | The work is in the project already; the stronger models' rounds did not make it pass. |
| ✗ Not a pass after rounds by `A` and `B`: you decide (Fix it) | The work is in the project already; its tests pass, but a round was no pass (a test changed without leave, your change undone). |
| – Not checked: this recipe's Checks step checks nothing | The recipe's Checks step is set for the recipe with every check off. |
| – Tests not checked: off in this recipe's Checks step · No review: off in this recipe's Checks step · Not checked: `kind` off in this recipe's Checks step | The recipe's Checks step leaves that check off. |
| ✗ Checked only: this recipe's Checks step sends nothing back to fix - you decide (Fix it) | The recipe's Fix rounds are 0: the tests failed and nothing went back. |
| – CI commands found: `lines` - not run until you approve them once (Run these) | The project's CI lint, typecheck and test lines, offered. **Run these** approves exactly these. |
| – CI step `name`: not run: `why` / e2e not run: `name` / CI file not read: `file` - `why` | What of the CI is left out beside the lines it offers or runs: an e2e step, a line not plain, an install, a secret, another shell, a folder outside, a file past the limits. |
| – CI commands not used: a workflow changed in this turn | A workflow file changed in the turn: its lines wait for the next one. |
