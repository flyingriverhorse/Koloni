# KOLONİ's tools

Tools are what agents can do: read files, run commands, search the web and more. Open **Tools** on the
left rail: "What agents can do. Which role has which is on that role's Tools tab; here, the tool
itself." The page has three tabs: **KOLONİ's tools**, **Servers** and **Skills**. The **Add** button
next to the heading adds a server or a skill.

## The cells

Each tool and each server has a honeycomb cell that says how it is let run. Its key is under the
heading, once for the three tabs:

| Cell | Meaning |
|---|---|
| Green, filled | **runs without asking** |
| Honey rim, lightly filled | **asks you first** - on a card: most as the permission level says; a server's tool, a new skill and a folder outside the project at every level |
| Empty | **off: given to no agent** |
| Red-orange, filled | **changed: trust taken back** - a server whose new reading found new or changed tools ([Trust](mcp.md#trust)) |

The colour is never all there is: a cell's meaning is its name for a screen reader and its tooltip, and
the words beside it say it too. The **Servers** tab says how many servers are watched ("2 watching"),
and **Skills** how many skills agents proposed.

## The KOLONİ's tools tab

![The KOLONİ's tools tab: the tools grouped as on a role's Tools tab, each with its cell; the switchable ones with their switches](../images/tools-koloni.png)

"KOLONİ's own tools, grouped as a role's Tools tab has them: one "by role" is given there; one with a
switch, switched off here, is given to no agent." Each tool has its cell: green where it runs without
asking, a honey rim where it waits for your yes on a card ("asks you first, on a card"; [the groups
below](#every-tool-by-group) mark those "asks"), empty where it is switched off here. Five of them can be
switched off for every agent at once:

| Tool | What it does |
|---|---|
| **Search the web** | "Looks things up on the web: a few results with their addresses" |
| **Web requests** | "Calls an address on the internet and reads its answer; off, no page is read for a question either" |
| **Read attached files** | "Reads the text of files you attach to a message: code, PDF, Word" |
| **Read earlier output again** | "Reads the whole output of an earlier command or tool in this chat that was cut short" |
| **Diagram pictures** | "Draws a draw.io diagram of the project as a PNG or SVG picture beside it" |

A tool switched off here is given to no agent, whatever its role says. Claude Code's and Codex's own
web tools switch off with **Search the web** and **Web requests**. GitHub Copilot CLI run **Native** has
no web tool of its own here: it is given KOLONİ's **Search the web**, **Web requests** and **Read pages**
where its role has them and they are on, and each asks you on the same card as for any agent. While either is off, a command that
reaches the internet (`curl`, `git clone`, an `https` address, bash's `/dev/tcp/`) asks you on a card at
every level, Full auto too.

## Every tool, by group

Which tools an agent has is set per role, on the role's **Tools** tab on the Agents page. There they
are grouped like this, and so they are on the **KOLONİ's tools** tab, marked "by role". **Read attached
files** (with Files) and **Read earlier output again** (with Commands) have no role tile: only their
switch here. "Asks" means it waits for your card, as the chat's permission level says (see
[Permission levels](../use/permissions.md)).

| Group | Tools |
|---|---|
| **Files** | List folders · Read files · Search · Look at images · Write files (asks) · Edit files (asks) · Show you a file · Diagram pictures · Ask for a folder (asks) |
| **Commands** | Run commands (asks) |
| **Web** | Search the web (asks) · Web requests (asks) · Read pages (asks) |
| **Browser** | Open a page (asks) · Screenshots · Click · Type · Press keys · Scroll · Read the page · Console |
| **Team** | Notify you · Open sub-agents · New roles (asks) · New skills (asks) · Ask questions (the Orchestrator's come to you, an agent's go to the Orchestrator) · Message agents · Discussions · Leave notes · Read notes |
| **To-do** | Read the To-do list · Add tasks · Change tasks |
| **Memory** | Remember · Recall |

A role needs at least one tool, and its tiles are all it can do: in a chat with teams, a role with
**Discussions** may invite the chat's other teams' agents, and one with **Leave notes** may write a
note for every team, not only its own (since 0.2.1; before, only the Orchestrator and the teams'
leads did).

Tools from MCP servers and skills are given to roles on the Tools page;
see [MCP servers](mcp.md) and [Skills](skills.md). The Orchestrator has tools of its own besides these,
given by no tile ([below](#the-orchestrators-own-tools)).

### Reading a page { #reading-a-page }

**Read pages** (`read_page`, 0.2.0) reads one web page for a question - the address and what you want from
it. It is a plain GET to KOLONİ's rules: refused for an address on this machine or your network, and counted
with the web requests. Then a CLI reads it: your Claude Code (with its `WebFetch` alone) or Codex (its web
search, read-only), and only after them your GitHub Copilot CLI (its `web_fetch` alone, allowed for that
address's site only) - each Copilot read is one premium request of your Copilot plan, counted whether or
not its read counts -, on the provider's first **Fast** model you left on, else its default, else the
first model of its list you left on; a provider with no model left on - or with no list and no default
model - reads and searches nothing (never on a model the CLI would pick itself). A search answered by a CLI names which one answered. Each
read is a model run on your plan - one more for each further reader tried where the first does not get
the page -, and these runs count toward no token limit or budget of KOLONİ's. A chat makes at most 30 page
reads and web requests together, and 10 searches, a minute. Where Copilot is the only CLI that can read,
every page read is one premium request of your Copilot plan - unasked at Full auto, up to 30 a minute in a
chat -, and a model with a multiplier costs more; to avoid that, take **Read pages** off a role or set up
Claude Code or Codex, which read first. Its answer counts only where the CLI's own stream shows it read that very address
and did nothing else; the moment it does something else it is stopped. Where no CLI can read it, or the
address holds what looks like a secret (a `key=` or `token=` field), KOLONİ fetches the page itself, as a
web request does, and says so. What comes back is what the CLI's model made of the page for the
question, not the page's text, and it is framed as web content: data, not instructions. The address and
the question go to the CLI's vendor (Anthropic, OpenAI, GitHub). Every role that has **Web requests** has it; it switches off with **Web requests**. agy does not read pages
here, and Copilot does not search: it has no search tool (measured 13 Dec 2026)
([Known limits](../reference/known-limits.md#outside-content)). A page read's or a search's card waits
for you as long as you take: where the agent's CLI gives up on the call meanwhile (Codex did, 300 s in -
its own limit, not KOLONİ's), the card stays, the agent is told to wait for it, and your answer reaches
the agent once you give it. A web request's card goes with the call then - a late yes must not send
anything for an answer that is over - and is marked interrupted, not rejected: nobody said no.

New skills and Ask for a folder always go to a card. Open a page asks for a site off the browser's list below
Full auto, and for a site marked **Ask first** at every level.

The To-do tools act at once, with no card: **Add tasks** (`add_task`) puts a task on the list,
**Change tasks** (`change_task`) changes its title, detail, what makes it done,
priority, kind or status (to do, doing, blocked or done; doing marks the task worked on in that chat,
done needs its evidence), and **Read the To-do list** (`read_backlog`) can list only the open tasks, one
status or one story. It cannot change the status of a task you marked done, and a task that waits for
one it marked done still waits until your **Done**. Each add and change is a row of
[Decided for you](../use/decisions.md). A task or a change whose words read like orders to an agent is
not made as asked: the task waits for you as a proposal, the change is refused, and the chat warns you
([Follow-up tasks](../automation/todo.md#follow-up-tasks)). None of them starts work: the Orchestrator
does the work it marks doing.

**Recall** is an agent's one tool to look things up: the project's memory and earlier messages, and,
for a role that uses knowledge, that knowledge's pages too
([How agents look things up](../knowledge.md#how-agents-look-things-up)).

A role with **Run commands** also gets two tools for a command that keeps running in the chat (a dev
server), in an answer to your own message: one reads what it printed since, the other stops it - only one the agent
started itself. See
[Preview](../use/chat-and-canvas.md#preview). Reading, it can first wait for a piece of text to be
printed - "listening on", "passed" - up to 2 minutes (30 seconds unless it says), instead of spending a
step on each look: it is told the line it was seen in, or that it was not seen in that time, or that
the command ended first. It is a piece of text as printed, not a pattern, and it is looked for only in
what the agent may read: a secret, hidden in the output, is never found.

### The Orchestrator's own tools { #the-orchestrators-own-tools }

The Orchestrator, at its own work in a project, also has **run_checks**: KOLONİ's checks of the work
as it stands in the project now - the tests and the type and style checks -, waited for. It only
measures: no Reviewer runs inside it - a review is an agent the Orchestrator opens where it judges one
worth it. Its answer starts with `CHECKS: green`, `CHECKS: red` or `CHECKS: not complete`; green means
the tests and the checks passed, nothing more. Say "if the tests pass, commit it" and the Orchestrator
commits only on green. A red answer says which tests failed, where and on what assertion (pytest,
Playwright), and when the failure looks like the environment rather than the code; in a chat it is a
fact for the Orchestrator to judge ("What failed (data):"), and nothing is sent back by itself. A test
file the work deleted, and a whole suite that ran fewer tests than at the last passing run, are said
as facts ("Test file removed: …", "196 → 184: 12 fewer tests ran than at the last passing run"):
the answer stays green. Nothing else checks the work at the end of an
answer, so **Checked** under the answer shows what `run_checks` found, and says
so where it did not run: "Not checked: no check ran after this answer's change (run_checks was not
called)", or "Tests not run on the last change: run_checks was not called after it". Its review line
reads "No review: run_checks runs none" - or, where an agent of a Check role the Orchestrator opened
(a Reviewer, a Tester...) has finished since the last change, "Looked at by Security reviewer, opened
by the Orchestrator - run_checks itself runs none". Say "run the tests" and it calls it. No answer runs a check of its own
at its end (since 0.2.0). See [Checked](../use/checked.md). Its `tests` argument tells KOLONİ which
commands run the project's tests, as the Orchestrator read them in the project - `[{"command":
"...", "folder": "."}]`, at most 5, `[]` for none -, kept with the project and run from then on
([Named by the Orchestrator](../use/checked.md#named-by-the-orchestrator)).

It also has **read_status**, which only reads: KOLONİ's records of this project, now - what waits for
you (cards - a kept card of yours too, with its agent, its files and its folder -, To-do proposals, tasks
at "done?"), work kept and
not taken in, the `koloni/` branches on record with their commits where KOLONİ counted them (a branch
`take_in`'s discard left in git too, with the folder it kept), this
month's spend against the budget - answers with no price said apart, never a made-up zero -, and the
newest 10 decisions taken for you. It never reads another project's, nor git or the network. Every
command, path, question, title and reason in it is an agent's or your words: masked, cut and quoted
as data, with KOLONİ's note where it reads like orders. Its answer is at most 3 KB; past that, whole
lines are left out and a last line says how many. A sub-agent is not given it, nor an Orchestrator
whose role has no To-do tools.

While its agents work, the Orchestrator also has **stop_agent**: it stops one agent it opened
with Open sub-agents - in this answer, or one of the chat still at work after an earlier answer -
alone. Its work so far stays on its branch and waits on its card, nothing of it in the project; one
that worked in the project itself leaves what it wrote there; one that changed nothing is said so
("Stopped Coder. It left no change: there is no work of it to take in."). Any other is refused ("… is not one you opened in this turn", "… is KOLONİ's - a step of a recipe or its own check", "… has finished"). In
a chat you write to from the page, every agent the Orchestrator opens works on **in the background**: its
answer need not wait for it, and the agent's report wakes its next answer
([Talk while agents work](../use/talk-while-agents-work.md#agents-in-the-background)). The Orchestrator of an
API model may still wait for one whose result it needs for this answer (Open sub-agents with `background`
false), and may run a command in the background (Run commands with `background`, where it has the two tools for a
command that keeps running): it goes on at once and is told when each ends. With `quiet_minutes` (1 to 1440,
0.1.11) it is also told, once for each silence, when such a command printed nothing for that many minutes and still
runs - to read it with `command_output`, stop it with `stop_command`, or let it run ([Talk while agents
work](../use/talk-while-agents-work.md#agents-in-the-background)). Beside them it has
**agents_at_work** (who of the chat is at work, since when, what each waits for and last said), **update_plan** (its
plan shown to you, an API model's), **ask_advisor** (a second model's advice - where it is paid per token, three times an
answer unless your setting says otherwise: your **Advisor model**, else another provider's), **note_decision** (a decision it took for you, a row of
**Decided for you**), **suggest_preference** (your own sentence of the message it answers, with its call: only for
this task - not kept -, for this project - a card: **This project** / **Every project** -, or for every
project - added to Your preferences with **Undo**, or on the card, as you set it), **take_in** (an agent's
waiting work into the project, [below](#take-in)) and, where the project is a git repository,
**git** (the repository, one action a call: status, stage, unstage, commit, revert, branch, fetch, pull, push,
pull_request, stash, and
pr_comments - one pull request's reviews, comments and failing checks, read only, where `gh` is
installed and the origin is on GitHub; see [Source Control](../use/source-control.md#the-orchestrators-git-tool)).
None is a sub-agent's. See
[Talking while agents work](../use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work).

The Orchestrator of an API model also has **try_changes_together**, only while the work of two or
more of its agents waits on their cards - a branch's **Merge** card or a kept card - and the project has
a test command of its own - the one you set on the project map, or one the Orchestrator named. Before you
take the work in, it answers "do these agents' changes also work together?": KOLONİ makes a
temporary copy of the project, as it makes a working copy, brings each named agent's work into it in
the order given - file by file, a file two of them changed merged line by line by git;
what Take in leaves out or refuses (a file holding a secret given in the work on this message - as UTF-8 or UTF-16,
whatever its size, or in its name -, a link out of the copy) is not brought, and named - and runs the project's
test commands there, as `run_checks` runs them. Its answer starts with `TOGETHER: green`, `TOGETHER: red` (with
the end of the failing output), `TOGETHER: conflict` (the file and the agents whose lines clash:
nothing is resolved, no test runs) or `TOGETHER: not complete` (an agent none of whose work could be
brought, a file that could not be read, a command not run, a command that is not
[your own](../use/checked.md#what-a-pass-counts) - the one you wrote on the project map - passing with no count of tests that ran that KOLONİ could read from its output, a test run
that timed out). It never writes
to your project or to an agent's copy, takes nothing in, and removes the temporary copy every time -
after an error, and after **Stop** too (**Stop this check** stops its run and starts no further test
command). Its runs are KOLONİ's runs aside: `run_checks` never takes one for a run of your
project's work, nor do the answer's records of its tests. An agent's branch is brought from its worktree, file by
file, as a kept card's files are. See
[Working copies and Take in](../use/workspace.md#trying-several-agents-work-together).

### Taking work in { #take-in }

In a chat you write to from the page - and in the answers its agents' reports wake - the Orchestrator
has **take_in**. An agent it opens works on a branch of its own, where KOLONİ commits what it changes,
and the work waits on its card, **Merge koloni/coder-3f2a91 into main?**, until it is decided. `take_in` does what the
card's buttons do, by its `way` (0.2.1):

- **merge** (the default) - what **Merge** does: the branch, as it is at that moment, goes into the branch the
  card names, as one commit by KOLONİ.
- **pull_request** - what **Open pull request** does: the branch is pushed to origin on GitHub as one commit and a
  pull request opened; nothing is merged here, and unlike the button the branch stays here with all its commits. First
  it looks at what needs no network - your project switched off the branch the card was made for, your commits or a
  stash origin lacks (as your repository last fetched it - the answer says to fetch only where you say they are on
  origin already, and ends on the way out: push them first, or press **Open pull request** on the card), a branch begun from your uncommitted work, a file named as a
  secret, git's settings changed - and answers `WAITS` before anyone is asked. Then the push and the `gh pr create`
  (its repository and title on the line; its title and description whole on gh's row, as they are sent) go on
  [one key](../use/permissions.md#two-keys-for-a-push), as the
  [git tool](../use/source-control.md#the-orchestrators-git-tool)'s push and pull request do (0.2.1, no card): one
  question, whether your own words in this chat ask for a pull request or a push of this work - of what is really
  sent, KOLONİ's one commit titled as sent, the files under `.github/` among it named (GitHub may run them by itself as
  workflows). Its yes runs both; its no answers `WAITS` with why, nothing sent; where the judge cannot look, both run
  on the Orchestrator's own reading, said on their rows. Where the push went but the pull request did not open, the
  answer says so, and the next call has only `gh pr create`.
- **discard** - unlike **Discard**, it deletes nothing that holds work: the branch stays in git with all its commits
  (delete it in Source Control when you want), only its worktree folder is removed, with what git ignores there. A
  worktree holding files git does not have or a commit on no branch, and a project with no git, keep their folder on
  disk; the answer names it. Told to go on, the agent works on that branch again.

Which way is the Orchestrator's judgement - ask it in your own words ("open a pull request for it", "drop that
branch"). It takes work in when it judges it ready, at every level, unless you said you want to look first or that it
should not go in yet ([Sub-agents](../use/permissions.md#sub-agents)); left alone, the work waits on its card for you.

**The words it goes in with** (0.2.1). `take_in`'s `message` is the Orchestrator's: for **merge** the merge commit's
message, for **pull_request** the pull request's title (its first line) and description - which starts with what only
KOLONİ knows (the agent, its branch, that it went as one commit, the files changed), the Orchestrator's words under it.
Ask for your own ("merge it with the message: Add slugify") and it passes your words, but for invisible signs (a control
or format character, a zero-width joiner too) and a secret KOLONİ masks; otherwise it writes one line of what the work
does. It is told to write no `@name` and no closing word ("closes #12", "fixes #12") unless you asked for it - GitHub
notifies and closes at once -; no code holds it to that: the text, as sent, is on record. Left out, KOLONİ titles it from the agent's task - "Merge koloni/coder-3f2a91: <the task's first line>", cut at a
word within 72 characters - and a pull request's description is the task, the facts and what the agent's report says it
did and met (its *Done* and *Known problems*). Every secret KOLONİ knows, and a token or password by its shape alone, is
masked in all a pull request says, before gh's row shows it - the row shows what is sent; at most 20,000 characters,
a pull request's title at most 200. A discard makes neither and does not read it. The title it went in with is on the
card (cut at 200 characters there) and in Decided for you, and since 0.2.1 a pull request's description too, as it was
sent; after a push whose pull request did not open, a new message titles only the pull request - the commit pushed keeps
its first title, and the answer and the card say so ("Its pushed commit keeps the title "…" of the first try").

The Orchestrator is told the facts of each piece of work with its agent's report ("WAITS: Coder's work is
not in the project - 2 files on koloni/coder-3f2a91; clashes: none. …"), and each later answer is told what
still waits. `take_in` names the agent ("Coder", or "Coder #3f2a91" where two pieces bear one name), and may
quote the words of yours it relies on (`said`). The first line of its answer says what happened:

| Answer | What it means |
|---|---|
| `MERGED 3f2a91c: koloni/coder-3f2a91 is merged into main. To take it out again, call the git tool with action revert and sha 3f2a91c.` | the branch is in, as that one commit |
| `MERGED: koloni/coder-3f2a91 brought nothing new - main holds all of its changes already, so no commit was made for it.` | your branch held all of it already: no commit, so none to revert |
| `PULL REQUEST https://github.com/…/pull/7: koloni/coder-3f2a91 was pushed to origin as one commit and a pull request opened into main; nothing was merged here. The branch stays here, with all its commits.` | sent as a pull request |
| `PUSHED 3f2a91c…: koloni/coder-3f2a91 was pushed to origin as one commit, but no pull request was opened (…).` | the push went, the pull request did not: the next call opens it, with no second push |
| `DISCARDED: Coder's work is not in the project. It is left on branch koloni/coder-3f2a91 at commit 3f2a91c…: git keeps it; only its worktree folder was removed, with what git ignores there. …` | left out of the project, kept on its branch (or in its folder, which the answer names) |
| `ALREADY IN: …` / `ALREADY DONE: …` / `DECIDED: …` | it went in already, or was sent or discarded, earlier in this work - or you decided it on its card meanwhile |
| `WAITS: …` | nothing was done with it, and why: it waits on its card - the Orchestrator says so in its answer. Where the name it gave matches no work that waits, it says why - an agent of that name is still at work, or its card was withdrawn when the agent went on with new work - and what does wait: "What waits now, each by the name take_in wants: Coder #3f2a91." |

A take-in shows on the card: **Taken in by the Orchestrator** (or **Sent as a pull request by the Orchestrator**, or
**Discarded by the Orchestrator · its work was left on branch koloni/…**) and either "on its own judgement" or "it quoted:" and
your words - which KOLONİ does not check - and it is a row of [Decided for you](../use/decisions.md).

**What it leaves to you.** Some cards are yours alone, and `take_in` answers `WAITS` on them whatever
the Orchestrator reads: a branch whose agent's own commits hold a file named as a secret (`.env`,
`id_rsa`, a `.pem`), a card that held a file back, one whose agent was given a secret while it worked,
a file that clashes with your own change, a link or a submodule, or a steering file (but an instruction file or one
under `.github/`, which `take_in` takes in as any file, its facts naming it). Its pull request waits on the first
three; a clash, a link or a steering file does not hold it - nothing enters your project by it, and the push question
is told of a file under `.github/` it sends. Its discard waits on the first three alone (their card is the only place that says a
secret is on the branch); any other card it may discard - it destroys nothing. A lockfile at the project root is no hold since 0.2.1: it goes in as any file, and the
`MERGED` line says that an install in the agent's working copy may have emptied your linked dependency folders
(`node_modules`, `.venv`). A project that had chosen pull requests before 0.2.0 is told nothing of it since 0.2.1 -
no screen showed that choice: say "open a pull request" in your message. Nothing is merged while the agent is at work again, while
uncommitted changes are in the way, or where the branch does not merge cleanly. Uncommitted changes are said by whose
they are: a file whose every uncommitted change is the Orchestrator's own writes of this chat is its own to commit (the
git tool) before it calls `take_in` again; any other is yours to commit first. Where the branch does not merge
cleanly, the answer says to tell the agent to bring its branch up to date first
([A finished branch waits on its card](../use/workspace.md#a-finished-branch-waits-on-its-card)).

**Tests** (0.2.0). KOLONİ runs no test before work goes in: the agent's own report, above its facts,
says which tests it ran and how they went, and `run_checks` runs your project's tests on the project as
it stands - on this work only once it is in. Red work is no harder to take in than green: it is the
Orchestrator's judgement, as in your own Claude Code session. Where you asked for it to go in only if
the tests pass, the Orchestrator leaves work whose report says they failed or did not run - it sends it
back to its agent or tells you; otherwise it takes it in, calls `run_checks`, and where that is red takes
it out again with the git tool's revert of the `MERGED` commit, and says so. Where you stopped the agent
or its team, its facts say "the user stopped it before it finished".

**Taking it back out.** Say "take that back": the Orchestrator calls the git tool's `revert` with the
commit a `MERGED` answer named - one new commit that takes the work out again, Full auto's judge's. Work that went in without a commit has its own
**Revert** on each of its changes under **Changes**. See
[Taking work back](../use/chat-and-canvas.md#taking-work-back).

### Waiting for GitHub's checks

The Orchestrator of an API model also has **wait_for_ci**, where `gh` (GitHub's CLI) is installed and
the project's origin is on github.com - not in an answer that
works in a copy, not to a sub-agent, and not to a CLI Orchestrator (how long a CLI lets one tool call
run is not measured yet). KOLONİ's own checks run your tests here; GitHub's checks run what it cannot:
end-to-end tests, other systems and Python versions, steps with secrets. After a push it waits for the
checks of a pull request - the number it gives, else the open one whose head is the branch the project
is on - with your own `gh`: KOLONİ asks GitHub itself every 30 seconds, the Orchestrator takes no step
meanwhile, and **Stop** ends the wait at once. It waits at most 30 minutes (`timeout_minutes`: 1 to 30)
and until:

- the pull request's head is the commit its branch has here - right after a push GitHub may still
  show the previous push's checks (if it is still another commit after two minutes, the answer says
  so plainly: the push was not taken yet, or not made);
- no check is pending;
- a green is not too early: at least a minute after the wait began (a quick check such as SonarCloud
  may be listed alone at first), and - where the project has GitHub Actions workflows that run on
  pull requests (`.github/workflows/*.yml`) - once one of their jobs is listed.

A message you send while it waits (**Send now**) ends the wait at once: the Orchestrator answers you,
and may call it again. Its answer starts with:

- `CI: green` - every check passed or was skipped;
- `CI: red` - one failed or was cancelled: for at most two failed GitHub Actions jobs, what KOLONİ read
  of their failing tests and the end of their failed steps' log (4,000 characters);
- `CI: still running` - the 30 minutes (or the time given) are over, you wrote, or the pull request's
  head is not the branch's commit: what has finished so far, and why on the next line;
- `CI: none` - GitHub reports no check for the pull request (said only after a minute: right after a
  push GitHub may not list its checks yet);

then a line a check (name · workflow · result · how long it ran), at most 30. Where `gh` is not logged
in, the origin is not the repository `gh` opens pull requests on, or the branch has no open pull
request, it says so. Everything GitHub says is data: masked as a command's output is (the checks'
names too), fenced, marked where it reads like orders - and the chat warns you then, as it does for a
pull request's comments. It only reads - no card, no judge. On red the Orchestrator may fix what
failed and push again: that push goes through the **git** tool and on [one key](../use/permissions.md#two-keys-for-a-push), as any push.

## Big files

- **Write files** and **Edit files** leave a file larger than 1 MiB alone, and do not make one larger
  than that. To replace such a file, the agent is told to run a command, which **Revert** cannot take
  back, or to write the new content to another file.
- **Search** does not read files over 256 KB. Its answer names them, up to five and then how many more,
  so the agent can read them in parts or search them with a command. Big binary files are left out
  without a word.
