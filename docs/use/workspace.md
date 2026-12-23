# Branches and Take in

## The Workspace

The **Workspace** button, the first under the message box, opens "the project's files, what agents changed,
wrote or showed, and what waits for you". Its number is what waits for you in this chat, a copy kept for **Take in** too (in
**Changes** that copy is under **Kept**).

- **Files**: the project's files. Open files show as tabs.
- **Changes**: what changed, sorted by what you have to do: **Waits for you**, **At work**, **Kept**,
  **In the project**, **Not by an agent**, **Needs a look**, and **Closed** (shut at first).
  Inside a group, each change sits under its agent and your message. Each file says in words what
  happened ("changed", "new", "deleted", "you said no"). With git, the tab shows this chat's work and
  what git sees changed since the last commit. Without git (or when git does not answer in time), it shows
  this chat's record and says so. The tab's count is git's (as in the top bar), or without git what is not
  closed.
  **Show folders as a tree** puts the files in their folders. When changes wait for you, it says how many
  and offers **Next waiting ▸**. A file that waits opens on its diff with **Approve** and **Reject**; one
  in the project offers **Revert**. An agent's copy opens on what it holds, with **Take in…** (or
  **Look**) to its card.
- **Previews**: dev servers agents started.
- **Working copies**: each sub-agent's copy ("*name*'s copy").

Workspace and the canvas share this chat’s file list. While Workspace is open it checks for updates every
two seconds, so new outputs can appear on the canvas without reopening it.

Git's own lists - what is staged and what is not - with stage, commit and discard are in
[Source Control](source-control.md), the bar at the right. A file clicked there opens its diff here, wide, on a tab
of its own: "calc.py (Staged)" or "calc.py (Changes)".

A link to a file of the project in an answer - Created `[sales-review.pptx](reports/sales-review.pptx)` - opens
the Workspace on that file ([the chat](chat-and-canvas.md#what-the-chat-shows)).

### Show in folder and Open { #show-in-folder }

A file of the project has two small buttons: over it once it is open, at its row's end in **Files** and
**Changes** (as you point at the row, or on the row you are on), and - for a file that is not text, such as a
`.pptx` - under "Not text: there is no code to show.", with their words.

- **Show in folder** opens your file manager with the file selected (on Linux, its folder). KOLONİ runs nothing
  of the file; your file manager draws the folder as it always does - the icons and previews of the files around it
  are its own.
- **Open** opens it with your system's own program for that kind of file - the same as a double-click on it in
  your file manager. It is offered only for PDF, Word, Excel and PowerPoint files and pictures: `.pdf`, `.docx`,
  `.xlsx`, `.pptx`, `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp` and `.bmp`. Not for anything else - a program, a
  script, a web page, a drawing or an XML file (`.html`, `.svg`, `.xml`: a browser runs their script), an Office
  file with macros (`.pptm`, `.xlsm`, `.docm`) or an old one (`.xls`, `.doc`, `.ppt`), an OpenDocument file (it has
  no suffix without macros), a `.csv` (a spreadsheet works out its formulas as it opens it), a `.md`, `.json`,
  `.yaml` or `.toml` (whatever program you installed for it), a `.txt` or `.log` (the Workspace shows them), an
  archive or a file with no suffix: a file an agent wrote could be a program. Show it in its folder and open it
  yourself if you trust it. As with a double-click, Office opens a file made on this computer without Protected
  View, and may fetch what the document links to (a picture, a template) as it opens.

Both work on the project's own files only: not a branch you look at, nor a file still in an agent's working copy
or waiting at **Ready for you** (take it in first). KOLONİ refuses what it would not show you - a secret, a path
out of the project or through a link - and anything in its own folder `.koloni/` (the agents' working copies, its
browser's files and settings) or in git's `.git/`; a path on a network share; and a path with a character your system
could read as something else (a comma, a quote, `%`, `&`, a name that starts with `-`). The reason is said beside
the button - whole over or under the file opened; on a row, cut short, the whole of it in its tooltip.

### A page's scripts { #page-scripts }

A web page (`.html`) opened in the Workspace is drawn with its scripts off: "Its script runs only if you say: a
script could send what is on the page out of KOLONİ." Over its preview you choose:

- **Run once**: this page runs its script while this chat stays open - another chat, a branch looked at or a reload
  asks again.
- **Always run in this chat**: the pages this chat's agents show run their scripts without asking, in this chat only
  (a page none of this chat's agents showed still asks, however you open it). The line over a page then says "Scripts
  run in this chat without asking." with **Ask each time**, which turns it off again. Over a page that still asks, the
  line says "Always is on in this chat for the pages its agents show; this page is not one of them…", and **Turn off
  Always** stands in place of **Always run in this chat**.
- **Don’t run**: the page stays drawn without its script; "Script not run." with **Run once** stays over it.

Moving the chat to another folder turns **Always run in this chat** off.

## Working copies

**Each agent on a branch of its own (0.2.0).** Every agent the Orchestrator opens in a chat you write
to, and that may change files, works on a git branch of its own - `koloni/coder-3f2a91`, or the name
the Orchestrator gives it - in a worktree of its own ([below](#where-copies-and-worktrees-are)); its box
on the canvas says "works on branch koloni/coder-3f2a91". What it changes is committed on that branch
and waits on a card, **Merge koloni/coder-3f2a91 into main?**, until you or the Orchestrator take it in
([A finished branch waits on its card](#a-finished-branch-waits-on-its-card-0114)). Your folder does not
change until then. An agent you stop, an answer you stop while it works, an agent ended by an error and
one at work as KOLONİ closes leave the work committed on its branch and on that card too; a worktree
that still holds what is not committed (a secret's file KOLONİ held back) stays behind its card, never
removed unseen. Where KOLONİ did not close but stopped dead while an agent worked (a crash, the process
killed, the machine off), KOLONİ commits it the same way as it starts again (since 0.2.1), and the chat says
so. Either way the chat, the Orchestrator's list and `read_status` say "its agent was cut off as KOLONİ closed: the
work so far may be half done": tell the Orchestrator to go on, and it sends the agent on in the same worktree, or
takes the work in or discards it. No agent starts again by itself. An agent cut off, or stopped, before it wrote
anything leaves no card and no branch. What stays a [kept card](#taking-work-in) of yours - **Take in** or
**Discard**: work on no branch (a copy from before 0.2.0, or in a project with no git), a worktree KOLONİ
cannot read, one that holds only files git ignores (there is nothing to commit: they are in its folder, which the
card names, until you Discard it), and, after a crash, the work of an agent you gave a secret on a card: its value
went with the process, so KOLONİ cannot look for it. **Take in** clicked while KOLONİ is still putting such work on its
branch is not carried out - "the card changed, look at it again": the branch's card may name what the first did not.
A branch's card is merged whole: to take one file of it, ask the Orchestrator - it uses git. To take merged
work back out, ask it too: the git tool reverts its commit.
An agent on a CLI run **Native** with its own tools - Claude Code, Codex, agy, and since 0.2.0 GitHub
Copilot CLI - works on its branch the same way. Its own file tools neither read nor write the project itself, a folder
that holds it, another agent's worktree or a secret place: a secret file, a key folder (`~/.ssh`), a CLI's own home
folder, a browser's profile, KOLONİ's own places. Elsewhere outside, that CLI's own check decides at Full auto, as on a
shell command that reads or writes there, and a write is on record by its full path - but one KOLONİ cannot work out from
the request (a notebook, an edit that does not match its file, a file over 1 MiB). What Codex may write outside its
worktree there is its own sandbox's and review's to decide. The answer need not wait for it.

Where git can hold no branch - the folder is not a git repository, has no commit yet, is on no branch
(a detached HEAD), is a subfolder of a repository, has a merge or rebase under way, or is too big - the
agent works in the project itself, as a Claude Code session does in such a folder: its changes are in
your folder as it writes them, held as the Orchestrator's own are
([which are judged](permissions.md#a-file-step-outside-the-ordinary)), nothing waits on a card, the Orchestrator is told why, and the agent is waited for rather than left at work after the
answer; its box says "no git branch here — works in the project". A project path too long for a git
worktree (git for Windows, about 160 characters) is such a place too: "the path is too long for a git
worktree". Where an agent works is decided before the Orchestrator hears it began. An agent told to go
on whose branch cannot be opened again (deleted, or checked out elsewhere) goes on on a new branch of
its own from the project as it is; it and the Orchestrator are told, its **Changes** in the chat say so
("Coder could not go on on its branch …: it went on on a new branch of its own, …"), and its earlier
work is not on it. In a git repository each agent's work
is a branch you can look at, merge or throw away whole.

An agent that another agent opens works on the branch of the agent the Orchestrator opened above it,
and its work waits on that card. An agent that only reads and opens a writer - the built-in Architect
and its Coder - gets a branch of its own all the same, made at the first write or command of the agent
it opens (one that opens none costs no worktree): its Coder's work waits on the Architect's card, which
`take_in("Architect")` or your **Merge** takes in. An agent that works only in the project (agy
reading) has no branch to lend: the agent it opens gets one of its own, and a card of its own. A
branch the Orchestrator names (`on_branch`) that git refuses - its name taken by another branch, or
checked out elsewhere - is not made: the agent gets a new branch of its own, and it and the
Orchestrator are told; where git can make no branch at all, it works in the project itself. An agent opened on one part of the project (the Orchestrator names
its folder, or your chat is set to a part) works on a branch of the whole project like any other: its
commands run in its part's folder of that worktree, it is told its part's `AGENTS.md` and test
command, and a file it changes elsewhere in the project is on its branch's one card too; where git can
hold no branch it works in the project itself.

So nothing an agent writes goes into your project without `take_in` or your click - where git holds a
branch, and but for two exceptions: a command that reaches your project from the branch's worktree changes it
directly, where Full auto's judge, the own check of a CLI run **Native** or a Full access chat lets it;
and what a command writes in the linked `node_modules`, `.venv` or `venv` is your project's own and stays
([Known limits](../reference/known-limits.md#clis)). In a folder with no git (or none git can branch,
above), every agent writes in the project itself, held as the Orchestrator's own writes are.

Plain copies an older KOLONİ made for agents stay where they were on disk (the table below): they are
not deleted and get no card.

- `.git` and caches are not copied. `node_modules`, `.venv` and `venv` are linked, not copied.
- A project over 20,000 files or 500 MB gets no copy: the agent works in the project itself.
- On Linux and macOS a copy keeps whether each file is runnable, so a script such as `./gradlew` still
  runs, and Take in carries that back to your project. A new file written with **Write files** gets your
  usual mode (`0644` with the common umask).
- Work goes into your folder one way at a time: a Take in waits while a branch is merged, and the other
  way round.

Agents at work beside each other are told that each works in a folder of its own: change only what
their task needs, write nothing outside their folder, stop no program by its name, start a server on a
free port, and install nothing into the linked `node_modules`, `.venv` or `venv`. Where those folders
are linked in, an agent is told to run them from its own folder (`.venv/Scripts/python`), and your
project's own `.venv` Python by its full path counts as its folder's where it is started on the
command's first line, at the start of a part - or by a variable set to it that the line only starts,
`$py="…"; & $py -m pytest` -, so a test run that way is the copy's own. That path used any other
way - a value, a target, a path built on it, a line below the first - names your project, and so does any
other use of your project folder's path. A command an agent runs in its copy goes to [Full auto's
judge](permissions.md#what-the-judge-decides-in-place-of-the-list), told that it reaches outside the copy (no
card waits since 0.2.1), when it:

- names another agent's copy, a worktree of your project, or a place above its copy (`../..`) - also
  past a `cd` KOLONİ cannot follow, where any `..` counts;
- writes in the linked `node_modules`, `.venv` or `venv`, which are your project's own, or installs
  into them (in a chat you watch);
- stops programs by their name (`taskkill /IM`, `pkill`, `killall`, `Stop-Process -Name`), or looks a
  process up and stops it (`lsof -ti:8000 | xargs kill`, `fuser -k`). By its id (`taskkill /PID`,
  `kill 1234`, `Stop-Process -Id 1234`), or one the line itself started (`kill $!`), is fine. A stop
  that may stop KOLONİ itself (python, node, uvicorn, an agent's CLI by name) never runs, judge or not
  ([What never runs](permissions.md#what-never-runs)).

KOLONİ reads the command as written: a path built in a script is not seen.

### Where copies and worktrees are

| Your project | A sub-agent's copy | A branch's worktree (an agent's on a branch; a ☾ Away job's from before 0.2.0) |
|---|---|---|
| In git | Outside it: `runtime/copies/`, or your data folder (`%LOCALAPPDATA%\KOLONI\copies\` on Windows, `~/.local/share/KOLONI/copies/` elsewhere) where the runtime folder sits in a repository or beside an `AGENTS.md` / `CLAUDE.md` | In the project: `.koloni/worktrees/<id>/<agent>/tree` |
| Not in git | In the project: `.koloni/copies/<id>/<agent>/tree` | - (no git, no branch) |

- `<id>` is this KOLONİ's own folder there: two KOLONİs on one project (yours and a test copy) never
  clear away each other's.
- A copy inside a project in git would have no `.git` of its own, so `git` in it would answer with your
  repository: that is why such copies stay outside. A worktree has its own `.git`, so git in it answers
  with its branch. Whether your project is in git is looked at each time a copy is made: once you
  `git init`, the next copy is made outside.
- The first time a worktree is made, KOLONİ adds `/.koloni/worktrees/` and `/.koloni/copies/` to your
  repository's own `.git/info/exclude` (in a linked worktree of yours, the main repository's), so
  `git status` stays clean. Your `.gitignore` is not touched. In a project with no git,
  `.koloni/copies/` holds a `.gitignore` of its own that ignores all of it, so the copies stay out of
  the git it gets later; KOLONİ's `.koloni/.gitignore` lists `worktrees/` and `copies/` too once it
  writes one for its own `browser/` and `images/` (a line it lacks is added after yours).
- Each is one agent's work: that agent works in it as its own folder; any other agent, or a command
  at the project's root, may look in but not write, delete or run anything there
  ([permissions](permissions.md#the-folders-koloni)).
- Neither is copied into another copy, shown in the Files window, searched by an agent's search, nor
  listed as a change of your project. When you delete the project from KOLONİ, they go with it (your
  branches stay). A worktree whose records your `git clean -fdx` removed is left as it is, with its
  uncommitted work, for you to delete.
- A CLI started in a copy or worktree in `.koloni/` reads your project's `AGENTS.md` / `CLAUDE.md`
  from the folders above it, and the copy's own as well: the same words, read twice.
- Copies and worktrees made before 0.1.10 stay where they were made, and are found and decided there.

[![An agent's work, from its branch to your project: the Orchestrator opens an agent on a branch of its own, a locked worktree made from your folder as it is - an agent it opens works on that branch, one that only reads gets a branch at its helper's first change, a name git refuses gets a new branch, and with no git branch the agent works in the project itself; the agent works, stops with its work committed, or goes on on the same or a new branch; it finishes on its card, which take_in or Merge brings in as one commit (or Open pull request pushes), or Discard deletes; a merge waits while your changes are in the way or git does not put the two together; a secret is never merged or kept; a refused commit or a deleted worktree keeps the card; a failed pull request opens again without a second push; and, kept on disk, a kept card's Take in and Discard](../diagrams/working-copy.svg)](../diagrams/working-copy.svg)

*An agent's work, from its branch to your project; more in [Branches](#branches) below. ([full size](../diagrams/working-copy.svg))*

## Taking work in

An agent on a branch of its own finishes on its branch's card, **Merge koloni/coder-3f2a91 into main?**,
with **Merge** and **Discard** ([A finished branch waits on its card](#a-finished-branch-waits-on-its-card)).
It waits at every level, in every answer but a plan's, until the Orchestrator's `take_in` or your click:
KOLONİ takes nothing in by itself. See [Permission levels](permissions.md#sub-agents).

A **kept card** - "…'s changes did not reach the project - take in what it had changed?", with **Take in**
and **Discard** - holds work kept on disk instead: a card from before 0.2.0, or one kept now where a
branch's worktree could not be read, or on an error. Only your click takes it in; while it waits, the files it changed stay its own (see
[Two agents and one file](#two-agents-and-one-file)). Work KOLONİ's close or a crash cut off waits on its
branch's card instead, like any stopped agent's ([above](#working-copies)); where it could not be put there, the
chat says so once at the next start ("KOLONİ closed while Coder 2 was at work: its changes so far are
kept on a card (…): Take in or Discard it there."), and the Orchestrator is told the card too - its `take_in` of
that agent and its `read_status` say where the work is, how many files, and what only you can do with it.

- **Take in** takes every file the card shows as ready: one your project did not change since the card
  was made. It never writes over a change of yours: a file your project changed since (or, of a copy
  that does not say what it started from, or one with no diff to show, one that differs from yours)
  stands under **Copy by hand**, "Changed in your project since - Take in leaves these: copy what you
  want by hand from" the card's folder ("Differs from your project" where which side changed it cannot
  be told). There is no side to choose, and no file to pick one by one. What was taken says it is in the
  project; the card stays for the rest, with its folder, until you **Discard** it - copy what you want
  first. Where a file moved since you looked, the card is shown again as it is now and your next click
  decides. A file that cannot be written says why, and the rest go in. What Take in wrote is in your
  folder, not committed: commit it with git ([Committing](#committing)).
- **Test**: no test runs before the card (0.2.0) - the agent's own report says what it ran, and the
  Orchestrator runs your project's tests itself once the work is in. A card from 0.1.13 that
  stored the check KOLONİ ran then still shows it, as it was.
- **Discard** deletes the card's folder. What Take in took before stays in your project.
- **Held back for a secret**: a file of the copy that holds a secret you gave on a card in that work - in its
  content (UTF-8 or UTF-16 little-endian) or its name - or that could not be read to look for one, is not taken
  in, nor committed; on an agent's branch, KOLONİ's commit also leaves out a file with any other secret KOLONİ
  knows ([Branches](#branches)). The card says it "holds a secret KOLONİ knows, or could not be read to look for
  one: written in the copy only, not committed", and shows none of it. It stays in the copy, with no **Take in
  anyway**. See [A secret you give on a card](../security/model.md#a-secret-you-give-on-a-card).

A branch's work goes in whole: to take one file of it, ask the Orchestrator - it uses git.

### Two agents and one file

Two agents on branches of their own never wait for each other (0.2.0): each changes the file on its own
branch, and they meet at the merge - the second card's **Merge** merges cleanly where their changes do
not touch, and a branch that does not merge cleanly goes back to its agent, which brings it up to date.

Agents that share one place still take turns on a file: an agent and the agents it opens (one
worktree), and agents that work in the project itself. The first to change a file holds it until its
work is over; another that wants it waits ("waits for Coder · notes.txt" on its box), then reads it
again before its change. Once the answer and the agents it opened have all ended - by Stop too -,
every file is let go.

## Branches

Each agent the Orchestrator opens works on a branch of its own ([above](#working-copies)), and the
Orchestrator can name the branch. A finished branch's card offers **Merge** - and, where the project's
`origin` is on GitHub (as git's config says it), **Open pull request** beside it: each click is its own, nothing is
saved to the project (0.2.0: the Project page's **How a team's finished branch reaches yours** went). A pull
request lets KOLONİ push the branch; it never merges one. **Merge** is always on a branch's card, whatever its files
say - after a restart, or with your project changed since, too: git decides, and where it does not merge the card says
why (**Copy by hand** is a [kept card's](#taking-work-in) alone). **Keep this branch after merging** keeps the branch. No test of KOLONİ's runs
before the card asks (0.2.0): the agent's report says which tests it ran, and the Orchestrator runs your
project's tests itself once the work is in ([The Orchestrator's own tools](../tools/built-in.md#the-orchestrators-own-tools)).
In every answer but a plan's a finished branch always waits on its card and holds nothing open
([below](#a-finished-branch-waits-on-its-card-0114)) - also in one KOLONİ starts on your click (a noted
decision's Change applied later) and in an older version's To-do task's: KOLONİ merges no
finished branch by itself.

<a id="a-finished-branch-waits-on-its-card-0114"></a>

### A finished branch waits on its card (0.2.0) { #a-finished-branch-waits-on-its-card }

In every answer but a plan's, a finished branch is not merged by itself at any level - and it holds
nothing open: KOLONİ commits it and leaves it on its card. The card stays after
the answer, after a Stop and after KOLONİ restarts, and **Merge** works whenever you press it - an hour later too.
What is merged is the branch as it is at that moment, as one commit by KOLONİ, and only into the branch the card
names ("Merge koloni/login-form into main?"): where your project is on another branch now, nothing is merged
(the card says so); switch back, then **Merge**. A waiting branch does not keep you from switching the project's
branch on the git map (a copy's kept card still does). Nothing is merged while its agent is at work again, while
something clashes or your uncommitted changes are in the way, or while the branch still holds git's conflict
marks - the project is left as it was and the card says why. Where the branch moved since the card was shown,
nothing is merged on that click: the card shows it as it is now, and
the next click merges what it shows. Where git cannot look at all (your project on no branch, mid-rebase), nothing
is merged and the card stays as it was. A file the card held back when it was made (a secret you gave while that work ran,
your own file there) is never merged or sent from that card, even once it is on the branch - nor after the agent
went on. Such a card - and one whose agent was given a secret while it worked, though nothing was held back - is
yours alone: the Orchestrator cannot take it in, and your **Merge** (or **Open pull request**) first says so once -
once that work is over KOLONİ does not look for that secret elsewhere on the branch (a secret's value lives only
while the work it was given in goes on, as before 0.2.0). A file named as a secret (`.env`, `.env.test`,
`id_rsa`, a `.pem`, `token.json` - the names a branch's start leaves out) that the agent wrote goes on its branch as
any file does - KOLONİ's own commit takes it too since 0.2.1 (before, it held it back in the worktree and the card
became yours alone, so the Orchestrator was told "take_in cannot put it in this turn" even after you asked). The
card says so before your **Merge** ("This branch's commits hold .env, named as a secret: Merge brings them into
your branch's history") - first, whatever else it says -, the agent's report tells the Orchestrator the names
("It holds files named like secrets: lib/.env - take_in names them to you once before it takes the work in"), and
it is the Orchestrator's to decide (since 21 Dec 2026): `take_in`'s first call of such a card tells it the names
and how to leave such a file out (tell the agent, or add it to `.gitignore` and take it out of the commits) and
takes nothing in; its next call takes the work in as it is. "Not in the project yet" under the answer counts such a
file with the rest. Nothing rewrites the agent's commits by itself.
KOLONİ does not stop a model's own git command on such a branch: a `git merge koloni/…` puts the file on your
local branch, and a `git log -p` of it shows it to the model - you see the command in the chat
([what is held, and what is not](../reference/known-limits.md#an-agents-branch-that-is-yours-alone)). After a merge the
branch is deleted only at the commit that was merged, and the worktree stays where it holds anything the merge did
not take (the card says where). **Keep this branch after merging** keeps the branch; **Discard** deletes the
worktree and the branch - not where the branch moved since the card, or its worktree holds files the card does not
show: the card says so, and the next **Discard** deletes what it shows.

A branch whose commit KOLONİ's own commit could not make (a hook of yours said no, or its worktree no longer
leads to your repository) keeps its branch card, with why on it, and `take_in` leaves it to you: **Merge**
takes what is committed on the branch, and a file not committed stays in the worktree, which stays behind the
card. A worktree you deleted by hand while its card waited keeps that card, over a restart too, where git
still has the branch: **Merge** merges the branch as its card shows it. Where you deleted the branch too,
the card closes saying so the next time it is looked at - the next start, its **Merge**, or a `take_in` of
its agent's name. Nothing is deleted on either way. A pull request whose opening failed after KOLONİ pushed
the branch can be opened again from its card: the next click only opens it, with no second push.

The Orchestrator can merge it with `take_in` - the same one step as **Merge**
([Sub-agents](permissions.md#sub-agents)), and never where a steering file or anything else
waits for your click - but an instruction file (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) or a file under
`.github/`, which it takes in on its own judgement as any file, its facts naming it. A lockfile at the project root
goes in as any file (0.2.1): `take_in`'s answer says an install in the agent's working copy may have emptied your
linked `node_modules` or `.venv`. Ask it in words to open a pull request instead, or to drop the work: its
`pull_request` way does what **Open pull request** does, its push and pull request go on [one key](permissions.md#two-keys-for-a-push), as the git tool's do (no card); its `discard` way leaves the branch in git with all its commits and removes only the worktree
folder - a worktree holding files git does not have keeps its folder on disk, and the answer says where
([take_in](../tools/built-in.md#take-in)). The words it goes in with - the merge commit's message, the pull request's
title and description - are the Orchestrator's: ask for your own ("merge it with the message: …") and it uses them,
but for invisible signs and a secret KOLONİ masks; left to it, KOLONİ titles the merge "Merge koloni/…: " and the task's first line, cut at a word
([the words it goes in with](../tools/built-in.md#take-in)). Your own **Discard** is unchanged. No test runs before
it goes in: the Orchestrator judges by the agent's report and runs the project's tests itself once it is in. Where the branch does not merge cleanly, `take_in` says so and what to do: the
Orchestrator tells the agent to go on, KOLONİ merges your branch into the agent's branch first, the agent
puts the files that clash together, and its next card merges. Told to go on, an agent goes on in its own worktree,
nothing in it touched where its branch still merges cleanly - KOLONİ looks again then, so a clash that came with another agent's work is brought in too - and its card is withdrawn until it is done.

Where origin is on GitHub the branch waits on the same card, with **Open pull request** beside **Merge**.
A pull request leaves your machine: your click opens one - or the Orchestrator's `take_in`, where your own words ask for it ([one key](permissions.md#two-keys-for-a-push)) - with every question 0.1.13's card asks first
(your commits origin lacks, git's config changed while the agents worked) said on the card once, and opened on your next
click. `take_in` merges here by default - on a GitHub project too; it opens a pull request only by its
`pull_request` way, past the same questions, each said at every call (a model's next call is not your yes). A project that had chosen
pull requests before 0.2.0 is told nothing of it since 0.2.1: say "open a pull request" in your message.
KOLONİ's commit on an agent's branch is titled with the agent and the branch's name ("Coder: login form"
for `koloni/login-form`); the task its Orchestrator wrote is in the commit's body. Where the Orchestrator
sends the same agent on while its card waits, a second card comes for the same work; a word on either
closes the other. Where the agent then stops unfinished, or is stopped, its work stays committed on its
branch's card; either way the agent's opener is told what became of the work. **Merge**, **Open pull request** and **Discard** act only on what their card showed: where the
branch moved since - the agent went on, another agent committed there, a rebase - nothing is merged, pushed or
discarded on that click, the card is shown again as the branch is now,
saying so ("koloni/login-form moved since this card was shown (a1b2c3d → 9f8e7d6): nothing was merged or
discarded - look again at what it holds now"), and your next click decides.

Opening a pull request needs **gh** (GitHub's CLI) installed and signed in (`gh auth login`), and the
project's `origin` must be the GitHub repository gh sees. Until then the card says why it cannot open one.
A branch that holds commits of yours that origin does not have - your branch or another merged into it,
fast-forwarded to, rebased onto or cherry-picked - is not pushed until you push them, also after you
amended, rebased or dropped them; the card names them. What counts as the agent's own is what its branch's
history says was committed on it. A commit not on origin that this history does not show and no branch of
yours holds - an agent's cherry-pick of yours (a new commit), or the agent's own once that history is gone
(`git reflog expire`, or git's cleanup of an old branch) - is not pushed either: the card says KOLONİ cannot
attribute it, rather than calling it yours. Nor is a file that holds exactly what a commit of yours not
pushed yet put there (an agent's squash, pick or amend of it, or a copy of a stashed file, of a commit on a
detached HEAD - in this folder or in another worktree of yours -, or of a file you had not committed when
the branch began). What is on GitHub is what origin itself says its branches hold, asked right before the
push - never your remote-tracking branches (`origin/*`), which anything in your repository may write: a
commit only such a ref says is pushed is yours, and a stale one (a branch deleted on GitHub, a teammate's
push you have not fetched) changes nothing. Where GitHub's branch the pull request goes into has commits
you have not fetched, it asks you to fetch first; where git's config rewrites the address the push goes
to (an `insteadOf` or `pushInsteadOf` rule matching it), nothing is pushed. And while you have any commit or
stash not on GitHub - on a branch, in a stash, on a detached HEAD, in any worktree of yours - or the
branch began from your uncommitted work, a pull request waits for your click at every level, Full auto
too: the card says why ("you have 2 commits not on GitHub yet", "you have a stash not on GitHub yet";
"not on origin" where the push goes to a folder or another host), so you can check its files are the
agent's work. KOLONİ never pushes onto a branch of the same name origin has already, a fast-forward
too: "origin already has a branch named …: nothing was pushed". Nor does a secret KOLONİ knows - a
provider key you saved, an MCP server's variable a secret's name holds, the page's key, one given on a
card, one of the environment's or a value the project passes to its commands, or the token or password
such a value holds alone (a `DATABASE_URL`'s password in a settings.py) - go up or into your
branch, in a file or in its name: KOLONİ's own commit leaves such a file out and its card says so, and
a branch an agent committed one on itself is neither merged nor pushed ("take it off the branch
first"). The rest of the work goes on; an ordinary value (`production`, a path) stops nothing. A
file named as a secret (`.env.local`, `token.json`, a data file in a `secrets` folder -
[which names](../reference/known-limits.md#git)) - or code named like one, `credentials.py` - goes up
with a pull request on your Open pull request only on your second click: your first opens none, and its card
says "credentials.py: named as a secret - it goes to GitHub only on your click". The Orchestrator's `take_in`
is told the names once and decides; its pull request's push shows them to the push question's judge. A
task's name goes up in KOLONİ's commit on the branch (above) and as the pull request's title, mentioning nobody and closing
no issue, a token by its shape (`ghp_…`, a password in an address) masked: a zero-width joiner follows each `@` and comes before the number a closing keyword names
(`Fixes #12`, `Fixes GH-9`, an issue's link), and no control character is kept; the pull request's
body puts what an agent wrote - the task, the files' names, its notes - in code. A pull request the Orchestrator opens
with words of its own (`take_in`'s `message`) goes with those as its title and description, under KOLONİ's facts, every
secret KOLONİ knows and a token by its shape masked; gh's row in the chat shows the title and the whole description as they are sent.
Where git checks your files
out with CRLF (`core.autocrlf=true`, Windows' default) and they are LF, a file whose line ends alone
differ is no change of yours, and Take in keeps your file's own line ends. Where a commit of yours not pushed is in another worktree, the
card names that worktree's folder; if you deleted that folder by hand, git still keeps the worktree and
its commit, and `git worktree prune` lets git drop it. A worktree of yours where you look at the agent's
branch (`git worktree add --detach <folder> koloni/…`) does not make its commits yours, nor does a
worktree of another KOLONİ on its own `koloni/…` branch - but a commit you made there before it went
onto such a branch, or one a branch, tag or other remote of yours holds too, stays yours; a worktree
of yours whose branch you deleted still holds your commits.

The Inspector and [Source Control](source-control.md#where-the-work-is) label such an agent "works on branch koloni/*name*" (an agent in a
copy of its own: "works in its own copy").

The branch starts from your folder as it is, not only from your last commit: your edits, staged files
and new files that git does not ignore are in the agent's worktree. KOLONİ makes that one commit
("KOLONİ: your folder as koloni/*name* began") from an index of its own, so your files, your index,
your branch and HEAD are not touched; it is the branch's first commit and shows in `git log
koloni/*name*`. Left out, whether you staged them or not: what git ignores (`.env`, build output),
files named as secrets (`.env.local`, `.env.sample`, a key file, `credentials.json`, `token.json`, a
data file in a `credentials` or `secrets` folder - [which names](../reference/known-limits.md#git)),
`node_modules`,
`.venv` and `venv` (linked in instead), a git repository inside your folder, KOLONİ's own `.koloni`
folder, and every link or junction with what it leads to. Code named like a secret (`credentials.py`,
`.env.example`) is taken as any file. A new folder or file of yours that cannot be opened (since 0.2.1; a
CLI's sandbox can leave one, such as pytest's temp folder) is left out too, and the rest is taken; where git
tracks what cannot be opened, the branch starts from your last commit, and the card says why. The card says in
one line which of your files were left out as a secret, a link or not to be opened: "Not in its branch: 2 of
your files (.env, token.json) - a secret's name, a link, or unreadable".

A new folder or file in the agent's own worktree that cannot be opened holds back nothing else either (since
0.2.1): the rest of its work is committed and waits on its card, and the Orchestrator is told "Not looked at, it
cannot be opened: .pytest-tmp."

- **A file** (another program may hold it for a moment) stays on the card under "Not taken", and is looked at
  again when the card is taken in: if it opens by then, it goes in with the rest. After your own click the card
  first shows it, and the next click takes it in. Where the worktree holds files the card had not named, those are
  shown first too, and the Orchestrator is told which. If it is still shut, the other files go in without it, and
  the card and the Orchestrator's answer say which file stayed out and in which folder its worktree is kept. With
  nothing else on it, the card waits. It is not looked at again where the branch was pushed already (its pull
  request then failed), nor where you gave a secret on a card in that work: copy it by hand from that folder.
- **A folder** is passed by. Where the worktree then cannot be deleted because of it, the work is taken in all the
  same, and the card says where what is left of the worktree stays. Nothing is removed by force, but KOLONİ may
  delete it at a later start, with everything in it, once it can be opened: whoever wants something from it
  copies it out first.

The card, the merge and a pull request carry the agent's work alone, measured from that commit - never
your uncommitted files. A merge waits for your commit:

- If the agent changed a file you have uncommitted changes in, the card lists it under what is in the
  way; commit yours, then **Merge**.
- If it changed the very lines you had not committed when it began (or a new file of yours), the card
  says so - nothing is merged or sent as a pull request over them, and no agent puts them together.
  Commit yours, then **Merge**.
- If what is in the way is a kept card's work you took in and did not commit yet, the card names that
  agent's Take in: commit it with git, then **Merge**.

Where the agent's work changes a file you had not committed when it began, the card says so and waits
for your **Merge**, at Full auto too. Where those uncommitted changes were the Orchestrator's own edits of this chat
(by KOLONİ's record) - it edited the file, then opened the agent -, nobody's work is under them: `take_in` tells the
Orchestrator to look at their diff and commit its own edits, then takes the work in as any other, and KOLONİ says
above the answer which files it merged over ("Merged Coder's work over changes in lib/text.js that were not committed
when it began - by KOLONİ's record they were the Orchestrator's own of this chat. If one was yours, git revert … takes
the merge back."). With a CLI Orchestrator (Claude Code, Codex) KOLONİ's record of its edits is what it saw change while
the CLI worked, so a save of your own in that time counts as its. Where KOLONİ has no record of the Orchestrator
making them - yours, yours beside its own, or a command of its own such as a formatter -, `take_in` tells it the work
waits for your **Merge** and to say so in its answer.

If your folder had more new or changed files than a copy takes, your git is older than 2.40, or git
could not take your folder as it is (a file git tracks that another program holds open, a path too long for git, a
folder with files git tracks that it may not read, or longer than three minutes), the branch starts from your last commit as
before, and its card says so in one line under its heading: your uncommitted changes were not in it.

Its worktree, in your project's `.koloni/worktrees/` ([where](#where-copies-and-worktrees-are)), is locked while the agent works (`git worktree list -v` says
"KOLONİ: an agent works here; KOLONİ removes it"), so your own `git worktree prune`, `remove` or `move`
leaves it alone. KOLONİ unlocks it before it removes it. When KOLONİ starts, it removes git's records of
its own worktrees whose folder is gone (after a crash, say), and nothing else: never your worktrees,
never a branch. The Orchestrator is told that `koloni/…` branches and these worktrees are not its to
delete, rename or switch to.

In its worktree, git works for the agent on its own branch, and it is told so: status, diff, history and
its commits there, with a few plain options, run as its other commands do. Any other option, and git
that reaches your own repository - switching branches, stashing, reset, merge, config - goes to Full auto's
judge, told so (a push goes on its own question). That rule is for the agent in its worktree: a git command run
in your project itself, such as the Orchestrator's `git merge koloni/…`, is judged as any command there is
([what is held, and what is not](../reference/known-limits.md#an-agents-branch-that-is-yours-alone)).

Your repository's git hooks (pre-commit, commit-msg, post-commit, also those of a `core.hooksPath` such
as husky's) do not run for an agent's own git commands in its copy - a commit on its branch included -
nor for an MCP server's it starts there; nor does your `core.fsmonitor`, and its commits are not
signed. On a branch, a command that clears or sets git's own environment (`unset GIT_…`, `env -i`,
`$env:GIT_… =`) would bring them back: it goes to Full auto's judge, told so.

Those settings reach whatever the agent runs in its copy, your project's tests too: a test that needs
your git hooks or signed commits does not get them there.

A secret you gave on a card (see [Security model](../security/model.md#secrets)) never leaves on a
branch:

- If a file on a finished branch holds it, the card does not merge it or open a pull request, at any
  level, even on your click. Take the secret off the branch, or press **Discard**, which deletes the
  branch.
- A branch that would be left unmerged with it on (its agent stopped first, say) is deleted whole and
  the Orchestrator is told (on a **Stop**, the chat says so too). For a branch opened again, the work it
  held earlier goes with it.
- **Keep this branch after merging** is refused when one of its agents' commits holds a secret
  KOLONİ knows (one given in this work or any other it checks) or cannot be read to tell, and when what the
  branch was made from is not known. The card says which.

### When an agent stops

An agent on a branch that stops before it finishes leaves its work committed on the branch. That holds
also when you press **Stop** or **Stop everything** while it works; the chat says so. A **Stop** while
a finished branch is being merged waits for git to finish: the merge is on its card, and the branch's
worktree goes.

Told to go on (by the Orchestrator, in this answer or a later one), it goes on on the same
branch: its earlier commits are there, and new work goes on top. Its merge is still held to where the
branch was first made from: if the project is on another branch now, or that commit is gone from it, the
merge waits for you, at Full auto too. Its work is still measured from your folder as the branch began.

A branch's worktree kept on a kept card (KOLONİ or git could not read it) comes back as that card: its **Take in** takes the worktree's files your project did not change
since, and says which to copy by hand ([Taking work in](#taking-work-in)). **Discard** deletes its branch
and git's record of its worktree; so does a **Take in** that took all of it, unless the agent may still go
on on that branch.

Sometimes it cannot go on on its branch. Then it goes on on a new branch of its own, from the project as
it is ([above](#working-copies)); where git can make no branch, in the project itself. When:

- The branch was merged or sent as a pull request already: it and the Orchestrator are told why.
- Git refuses the branch (it was deleted, another branch has its name now, or it is checked out
  somewhere else): they are told why too.
- You pressed **Discard**, which deleted the branch: no message.
- The branch was made by an older KOLONİ that did not record where it started: no message.

Every copy kept on a card
for your word, in any chat, is listed in Settings › [Your data](../settings.md#your-data), with what it
takes and **Discard**; KOLONİ deletes none unasked.

The git button in the top bar ("⑂ main · 4 changed") opens the
[branch picker](source-control.md#branches): a field that filters, **+ New branch…**, and the local
branches - click one to switch to it. While an answer or an agent is at work, or files are not committed, it says why you
can't switch.

Where the work is - how each piece of work stands, in words - is in the
[Source Control](source-control.md#where-the-work-is) bar, opened from the strip at the page's right
edge, in three folded sections under its file lists. They read git and change nothing but the branch you
switch to:

- **Agents' copies** (of this chat): "working" (**See changes**), "finished, waits for you" (**Take in…**),
  or "kept" (**Look**).
- **Branches**: the other branches - "not joined" or "joined ✓", how many commits ahead and behind, with
  **Look** and **Switch to**.
- **Said, not seen in git**: what an agent said it made, but git does not show.

While a branch is open in the Workspace (**Look**), it shows read only, against your branch, with **Back
to the project**.

### Starting from a GitHub issue

On the [Chats](chats.md) page, **From a GitHub issue…** (beside **New chat**) starts a chat in the open
chat's folder from an issue. Paste the issue's address, or its `#number` in the project's repository, or
pick one of the repository's open issues from the list. KOLONİ opens a new chat, attaches the issue's
title, text and comments as a file (`github-issue-12.md`), and writes a short first message. Nothing
runs until you press **Send**. Long issues are cut at about 20,000 characters.

Anyone can write an issue, so KOLONİ marks its text as data for the agents, never as your instructions.
See [Outside content](../security/model.md#outside-content) for what that does and does not stop.

KOLONİ reads GitHub with your own **gh** (GitHub's CLI) and never stores or sees a token. Install gh
from <https://cli.github.com> and sign in once with `gh auth login`. Until you do, the dialog says why
no issues are listed. The project folder must be a git repository. Listing issues, or picking one by
`#number`, also needs its git remote to be on GitHub; an issue's address works without that.

## Committing

An agent works on a git branch of its own, and taking its work in is a commit: **Merge** (or `take_in`)
brings the branch in as one commit by KOLONİ, and the card then says which ("Committed 2 files of Coder's
as 0123456789: …"), or the pull request it went up as. There is no commit step after it, and none to make
yourself. A kept card's **Take in** writes its files into your folder, not committed: commit them with git,
[Source Control](source-control.md) or the Orchestrator. An older card whose commit was offered and never
made says, in one line, "The commit this card offered is gone in 0.2.0 - commit it with git." A branch held up by
such a Take in, still uncommitted in your folder, is told to commit it with git first, then Merge.
