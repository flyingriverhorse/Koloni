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
| Honey rim, lightly filled | **judged first** - Full auto's judge looks at each call first: a tool of a server you have not trusted, or one you marked **Ask** (since 0.2.1 nothing here waits on a card: [how](../use/permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill)) |
| Empty | **off: given to no agent** |
| Red-orange, filled | **changed: trust taken back** - a server whose new reading found new or changed tools ([Trust](mcp.md#trust)) |

The colour is never all there is: a cell's meaning is its name for a screen reader and its tooltip, and
the words beside it say it too. The **Servers** tab says how many servers are watched ("2 watching").

## The KOLONİ's tools tab

![The KOLONİ's tools tab: the tools grouped as on a role's Tools tab, each with its cell; the switchable ones with their switches](../images/tools-koloni.png)

"KOLONİ's own tools, grouped as a role's Tools tab has them: one "by role" is given there; one with a
switch, switched off here, is given to no agent." Each tool has its cell: green where it runs without
asking, empty where it is switched off here. Since 0.2.1 none waits for your yes on a card: a file tool's step, a
command, a web request that sends data, a site marked Ask first, a form or a payment on a site's page and a new skill
go to Full auto's judge where they leave the ordinary ([file steps](../use/permissions.md#a-file-step-outside-the-ordinary),
[the rest](../use/permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill)). Five of them can be switched off for every agent at once, and on Windows two more:

| Tool | What it does |
|---|---|
| **Search the web** | "Looks things up on the web: a few results with their addresses" |
| **Web requests** | "Calls an address on the internet and reads its answer; off, no page is read for a question either" |
| **Read attached files** | "Reads the text of files you attach to a message: code, PDF, Word" |
| **Read earlier output again** | "Reads the whole output of an earlier command or tool in this chat that was cut short" |
| **Diagram pictures** | "Draws a draw.io diagram of the project as a PNG or SVG picture beside it" |
| **Use this computer** (Windows; a Mac: Experimental; 0.2.2) | "Every tool of this group: agents see and use the programs open here; off, none is given to any agent" ([Your computer](computer.md)) |
| **Where it works** (Windows, Mac, 0.2.2) | **Its choice**, **Behind you** or **In front** ([what each does](computer.md#behind-or-in-front)) |
| **Light at the screen's edges** (Windows, Mac, 0.2.2) | "Shows while an agent uses the computer; the bar at the top with Stop always does" |

A tool switched off here is given to no agent, whatever its role says. Claude Code's, Codex's and agy's own
web tools switch off with **Search the web** and **Web requests**. GitHub Copilot CLI run **Native** has
no web tool of its own here: it is given KOLONİ's **Search the web**, **Web requests** and **Read pages**
where its role has them and they are on, and each is judged as for any agent ([how](../use/permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill)). While either is off, a command that
reaches the internet (`curl`, `git clone`, an `https` address, bash's `/dev/tcp/`) is not run - its row says "Not
run: web access is off on the Tools page …" ([What never runs](../use/permissions.md#what-never-runs)). Not so for
Codex run **Native** at Full auto: it is only told, and on Windows its commands reach the internet with
its older sandbox, not in Windows' own ([its own check](../use/permissions.md#codexs-own-check)).

Every CLI run **Native** (Claude Code, Codex, Copilot, agy) is given KOLONİ's browser, its [computer tools](computer.md) on Windows and a Mac, **Diagram pictures** and `show`
beside its own tools, by the same rules as any agent: only where its role has them and they are on (`show`: every agent
of a chat with a folder). A screenshot comes back to it as a picture in the tool's answer. At Full auto a browser step
KOLONİ asks about (a site marked **Ask first**, a form, a sign-in) goes to KOLONİ's judge, not to the CLI's own check. A
site not marked **Ask first** opens with nobody looking, beside Codex's sandbox too, on every system.

## Every tool, by group

Which tools an agent has is set per role, on the role's **Tools** tab on the Agents page. There they
are grouped like this, and so they are on the **KOLONİ's tools** tab, marked "by role". **Read attached
files** (with Files) and **Read earlier output again** (with Commands) have no role tile: only their
switch here. No tile asks since 0.2.1: what leaves the ordinary goes to Full auto's judge (see
[Permission levels](../use/permissions.md)). A judge is a second model's reading, not a wall - and in
a [Full access](../use/permissions.md#full-access) chat none looks.

| Group | Tools |
|---|---|
| **Files** | List folders · Read files · Search · Look at images · Write files · Edit files (a file that steers agents, a secret file or a file outside: judged) · Show you a file · Diagram pictures |
| **Commands** | Run commands (no card since 0.2.1: Full auto's judge looks at the risky ones) |
| **Web** | Search the web · Web requests (judged: only one that sends data) · Read pages |
| **Browser** | Open a page (judged: a site marked Ask first; a form, sign-in or payment step too) · Screenshots (saved in the project too where the agent names a `.png` path) · Click · Type · Press keys · Scroll · Read the page · Console |
| **Computer** (Windows, and a Mac as Experimental, 0.2.2) | Open windows · Look at a window · Read a window · Press · Write · Press keys · Scroll · Move windows · Open a program (each in a program of yours judged as [Your computer](computer.md#what-an-agent-may-do) says) |
| **Team** | Notify you · Open sub-agents · New roles (made at once since 0.2.1) · New skills (judged; its scripts judged each run until you let them run unasked) · Ask questions (the Orchestrator's come to you, an agent's go to the Orchestrator) · Message agents · Discussions · Leave notes · Read notes |
| **To-do** | Read the To-do list · Add tasks · Change tasks |
| **Memory** | Remember · Recall |

A role needs at least one tool, and its tiles are all it can do. The group **Team** holds the tools an
agent works with others by - opening, asking, messaging, discussing and the answer's one shared
notebook (**Leave notes**, **Read notes**).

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
the page -, and these runs count toward no token limit or budget of KOLONİ's. Nothing of KOLONİ's own
bounds how many searches, page reads or web requests a chat makes (it counted them a minute until 0.2.1),
unless you set a token limit or a monthly budget for what is not run by a CLI. Where Copilot is the only CLI that can read,
every page read is one premium request of your Copilot plan - unasked at Full auto -, and a model with a multiplier costs more; to avoid that, take **Read pages** off a role or set up
Claude Code or Codex, which read first. Its answer counts only where the CLI's own stream shows it read that very address
and did nothing else; the moment it does something else it is stopped. Where no CLI can read it, or the
address holds what looks like a secret (a `key=` or `token=` field), KOLONİ fetches the page itself, as a
web request does, and says so. What comes back is what the CLI's model made of the page for the
question, not the page's text, and it is framed as web content: data, not instructions. The address and
the question go to the CLI's vendor (Anthropic, OpenAI, GitHub). Every role that has **Web requests** has it; it switches off with **Web requests**. agy does not read pages
here, and Copilot does not search: it has no search tool (measured 13 Dec 2026)
([Known limits](../reference/known-limits.md#outside-content)). A page read and a search wait on no card; a web
request that sends data goes to Full auto's judge (0.2.1).

New skills and a site marked **Ask first** go to Full auto's judge ([how](../use/permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill)); agents' **Ask for a folder** went in
0.2.1: each step outside is judged.

The To-do tools act at once, with no card: **Add tasks** (`add_task`) puts a task on the list,
**Change tasks** (`change_task`) changes its title, detail, what makes it done,
priority, kind or status (to do, doing, blocked or done; doing marks the task worked on in that chat,
done needs its evidence), and **Read the To-do list** (`read_backlog`) can list only the open tasks, one
status or one story. It can open again a task you marked done (since 0.2.1; the change is a row of
Decided for you and on the task's log, and you set it done again), and a task that waits for one it
marked done still waits until your **Done**. Each add and change is a row of
[Decided for you](../use/decisions.md). A task or a change whose words read like orders to an agent is
made all the same (since 0.2.1): its row on To-do says so, the chat warns you, and `read_backlog` hands
it on after KOLONİ's note to treat it as data ([Follow-up tasks](../automation/todo.md#follow-up-tasks)). None of them starts work: the Orchestrator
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

The Orchestrator runs the project's tests itself (since 0.2.1, KOLONİ runs, counts and reports no tests of its
own): with **Run commands**, when the work is together and it judges them worth running - your test command on the
[project map](../use/project-page.md#tests-and-git) where you set one, which it is told from the answer's first step,
else as the project's own files run them. It says in its answer what ran, how it ended and what was not run, and
each command shows on its own row with how it ended. Say "run the tests" and it runs them; say "if the tests pass,
commit it" and it commits only if every test command it ran passed. Until 0.2.1 it had **run_checks** for this and
an answer had a **Checked** section; an old chat's Checked rows stay on record, not shown.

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
("Stopped Coder. It left no change: there is no work of it to take in."). Any other is refused ("… is not one you opened in this turn", "… has finished"). In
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
**git** (the repository, one action a call: status, stage - with `own`, only what the Orchestrator wrote in this
chat of each file, the rest left uncommitted in it, or nothing of a file where that cannot be told exactly, with
why ([Only its own changes of a file](../use/source-control.md#the-orchestrators-git-tool)) -, unstage, commit, revert, branch, fetch, track, pull - with
`from`, another branch of the remote merged in, to settle a pull request that
[conflicts with main](../use/source-control.md#a-pull-request-that-conflicts-with-main) -, push,
pull_request, stash, and
pr_comments - one pull request's reviews, comments and failing checks, read only, where `gh` is
installed and the origin is on GitHub; see [Source Control](../use/source-control.md#the-orchestrators-git-tool)).
None is a sub-agent's. See
[Talking while agents work](../use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work).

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
  secret (said once: the next call goes on), git's settings changed - and answers `WAITS` before anyone is asked. Then the push and the `gh pr create`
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
| `ALREADY IN: …` / `ALREADY DONE: …` / `DECIDED: …` | it went in already, or was sent or discarded, earlier in this work, and its agent did nothing since - or you decided it on its card meanwhile |
| `WAITS: …` | nothing was done with it, and why: it waits on its card - the Orchestrator says so in its answer. Where the name it gave matches no work that waits, it says why - an agent of that name is still at work, its card was withdrawn when the agent went on with new work, or its newer work is on a card of yours because its worktree could not be read - and what does wait: "What waits now, each by the name take_in wants: Coder #3f2a91." |

A take-in shows on the card: **Taken in by the Orchestrator** (or **Sent as a pull request by the Orchestrator**, or
**Discarded by the Orchestrator · its work was left on branch koloni/…**) and either "on its own judgement" or "it quoted:" and
your words - which KOLONİ does not check - and it is a row of [Decided for you](../use/decisions.md).

**What it leaves to you.** Some cards are yours alone, and `take_in` answers `WAITS` on them whatever
the Orchestrator reads: a card that held a file back (one holding a secret KOLONİ knows), one whose agent was
given a secret while it worked, a file that clashes with your own change, a link or a submodule, or a steering file
(but an instruction file or one under `.github/`, which `take_in` takes in as any file, its facts naming it). Its
pull request waits on the first two; a clash, a link or a steering file does not hold it - nothing enters your
project by it, and the push question is told of a file under `.github/` it sends. Its discard waits on the first two
alone (their card is the only place that says a secret is on the branch); any other card it may discard - it
destroys nothing. A file named as a secret (`.env`, `id_rsa`, a `.pem`) is no hold: the agent's report names it
("It holds files named like secrets: …"), `take_in`'s first call tells the Orchestrator the names and takes nothing
in, and its next takes the work in as it is. A lockfile at the project root is no hold since 0.2.1: it goes in as any file, and the
`MERGED` line says that an install in the agent's working copy may have emptied your linked dependency folders
(`node_modules`, `.venv`). A project that had chosen pull requests before 0.2.0 is told nothing of it since 0.2.1 -
no screen showed that choice: say "open a pull request" in your message. Nothing is merged while the agent is at work again, while
uncommitted changes are in the way, or where the branch does not merge cleanly. Uncommitted changes are said by whose
they are: a file whose every uncommitted change is the Orchestrator's own writes of this chat is its own to commit (the
git tool) before it calls `take_in` again; a file holding both its own changes and others' is said so, with how to
commit only its own changes - the git tool's `stage` with `own`, which stages only what it wrote in this chat and
leaves yours uncommitted in the file (a patch by a command where that tool says it cannot) - or to ask you; one
where KOLONİ cannot tell whether any of what is uncommitted is its own - it only saw the file change while the
Orchestrator's CLI worked, which can be your own save - is said to be so, with the diff to look at; any other - your own lines left once its changes there are committed, too - is
yours to commit first. The last commit counts as git checks it
out or as stored, so line ends alone (`core.autocrlf` on Windows) never make the Orchestrator's own file yours. Where the branch does not merge
cleanly, the answer says to tell the agent to bring its branch up to date first
([A finished branch waits on its card](../use/workspace.md#a-finished-branch-waits-on-its-card)).

**Tests** (0.2.0). KOLONİ runs no test before work goes in: the agent's own report, above its facts,
says which tests it ran and how they went, and the Orchestrator runs your project's tests on the project as
it stands - on this work only once it is in. Red work is no harder to take in than green: it is the
Orchestrator's judgement, as in your own Claude Code session. Where you asked for it to go in only if
the tests pass, the Orchestrator leaves work whose report says they failed or did not run - it sends it
back to its agent or tells you; otherwise it takes it in, runs the project's tests, and where they fail takes
it out again with the git tool's revert of the `MERGED` commit, and says so. Where you stopped the agent,
its facts say "the user stopped it before it finished".

**Taking it back out.** Say "take that back": the Orchestrator calls the git tool's `revert` with the
commit a `MERGED` answer named - one new commit that takes the work out again, Full auto's judge's. Work that went in without a commit has its own
**Revert** on each of its changes under **Changes**. See
[Taking work back](../use/chat-and-canvas.md#taking-work-back).

### Waiting for GitHub's checks

The Orchestrator - on an API model or a CLI, in any mode - also has **watch_ci**, where `gh` (GitHub's CLI) is
installed and the project's origin is on github.com. It runs your tests here; GitHub's checks run what it cannot
here: end-to-end tests, other systems and Python versions, steps with secrets. After a push it asks KOLONİ to
watch them, and goes on or ends its answer: nobody waits. You can write on and give it other work.

- **What is watched**: the pull request it names by number, or a branch; with neither, the branch the project is
  on. For a branch that is its open pull request's checks - or, where it has none, the GitHub Actions runs of its
  commit.
- **How**: KOLONİ asks GitHub itself, with your own `gh`, every 30 seconds, for at most 3 hours; no model step is
  spent on it. A read that fails is tried again; 15 minutes without one good read end the watch, and the
  result says why.
- **On the page**: a line in the chat, also with no answer running - "Watching GitHub's checks of #12 · 8 of 49
  done" - with a **Stop** of its own. **Stop** on the answer leaves the watch; **Stop everything** ends it too. A
  watch you stop wakes nothing.
- **When they end** the result comes into the chat as KOLONİ's note. An answer at work reads it; else it wakes a new
  one ("after GitHub's checks of #12"), bounded as an answer
  [an agent's report wakes](../use/talk-while-agents-work.md#agents-in-the-background) is.
- **A later call** for the same pull request or branch after a new push takes the earlier one's place; for the same
  commit, for the same message of yours, the watch goes on with the time it has left. A chat has at most five at once.
- **A commit not pushed yet** has no checks: KOLONİ then watches the branch's last commit on origin - a watch
  already running on it goes on - and tells the Orchestrator which one that is. Where nothing of the branch is on
  origin it says so, and leaves the watches it has.
- **No round without a push**: asked again about a commit whose result it was already told, for the same message of
  yours, it gets that result at once: no new watch, no new answer. A new push can be watched, and so can the same
  commit once a check of it was run again on GitHub. What could not be read is told once too, till `gh` reads it again.
- **A later push** to a pull request it watches - yours, an agent's or anyone's - is watched in place of the one
  before, from its start; the result says which commit it is of. A branch with no pull request is watched by the
  commit it had, which the result names.
- **A pull request that conflicts with its base**: GitHub starts none of its pull request checks then, and KOLONİ says
  so: "This pull request conflicts with main, so GitHub started no checks of it." The Orchestrator is told at once
  where GitHub knows it as it asks, else the watch ends with it as soon as GitHub does (for some seconds after a push
  it does not know yet). Where checks of that commit ran all the same, those a push starts, say, their result comes as
  ever, with the conflict said beside it. KOLONİ merges nothing by itself; the Orchestrator is told that its git tool
  [can settle the conflict](../use/source-control.md#a-pull-request-that-conflicts-with-main), and the push that
  solves it is watched as any.
- **A secret you gave on a card** for the message goes on to the woken answer, hidden in the result as anywhere.
- **A restart** of KOLONİ goes on with them; such a secret is not kept over it, and is asked for again.
  Where you gave one for the message before the restart, a failed job's log is left out of the result, which gives
  its link instead: KOLONİ could no longer hide the value in it.

It is not offered to a sub-agent, nor in an answer whose end nothing can wake a new one after: one that works in a
copy, a To-do task's, or an Orchestrator on agy that only reads.

The result is not given too early. It comes once:

- the pull request's head is the commit its branch has here - right after a push GitHub may still
  show the previous push's checks (if it is still another commit after two minutes, the result says
  so plainly: the push was not taken yet, or not made - watching helps only after it). A pull request from a fork
  is compared with GitHub's head alone, and a branch's name never picks a fork's pull request;
- no check is pending;
- a green has stood long enough: at least a minute after KOLONİ first saw that commit's checks (a quick check such as SonarCloud
  may be listed alone at first), and - where the project has GitHub Actions workflows that run on
  pull requests (`.github/workflows/*.yml`) - one of their jobs is listed (after half an hour with none, the
  result says so).

It starts with:

- `CI: green` - every check passed or was skipped;
- `CI: red` - one failed or was cancelled: for at most two failed GitHub Actions jobs, what KOLONİ read
  of their failing tests and the end of the job's log, up to its last error (4,000 characters);
- `CI: still running` - the 3 hours are over, or it could not be settled: what has finished so far, and why;
- `CI: none` - GitHub reports no check for it (said only after a minute: right after a push GitHub may not list
  its checks yet);
- `CI: not read` - `gh` gave no good answer for 15 minutes;

then a line a check (name · workflow · result · how long it ran), at most 30. Where `gh` is not logged
in, the origin is not the repository `gh` opens pull requests on, or the branch is neither here nor on origin, the
Orchestrator is told so at once. Everything GitHub says is data, never your word: masked as a command's output is
(the checks' names too), fenced, marked where it reads like orders - and the chat warns you then, as it does for a
pull request's comments. It only reads - no card, no judge.

**Until it is green.** On red the woken answer finds out why. Where you asked for that, it fixes it, commits and
pushes again; where you only asked how the tests ended, it tells you what failed and why, and what it would do,
and changes nothing. The push goes through the
**git** tool and on [one key](../use/permissions.md#two-keys-for-a-push), as any push: your own words in the message
that began the work, read by the judge. "Fix it until GitHub is green and push each fix" or "if the tests fail,
fix it and push" asks for every round; where you asked for the fix but not to push it, the push waits for your
word. After a restart of KOLONİ it waits for it too. Merging the pull request stays yours to ask for.

## Big files

- **Write files** and **Edit files** leave a file larger than 1 MiB alone, and do not make one larger
  than that. To replace such a file, the agent is told to run a command, which **Revert** cannot take
  back, or to write the new content to another file.
- **Search** does not read files over 256 KB. Its answer names them, up to five and then how many more,
  so the agent can read them in parts or search them with a command. Big binary files are left out
  without a word.
