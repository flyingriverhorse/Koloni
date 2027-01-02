# Branches and Take in

In a git project, every agent the Orchestrator opens works on a git branch of its own. Your folder does not change
until that work is taken in: by the Orchestrator, or by your click.

This page has four parts: [the way of the work](#the-way-of-the-work), [working copies](#working-copies),
[the branch's card](#branches) and [the Workspace](#the-workspace), where you look at files.

## From an agent's branch to GitHub { #the-way-of-the-work }

1. **The agent works on its branch.** It gets a branch such as `koloni/coder-3f2a91` and a folder of its own, made from
   your folder as it is, your uncommitted work too. Its window says "It works on branch koloni/coder-3f2a91".
2. **Its work waits on a card.** KOLONİ commits what the agent changed on that branch. The card asks **Put
   README.md into your folder?**, and **Look at it** shows each file's diff.
3. **The work goes in.** The Orchestrator takes it in when it judges it ready, or you press **Put it in**. It arrives as one
   commit on the branch your project is on. The Orchestrator runs your project's
   tests after that, where it judges them worth running.
4. **It goes to GitHub when you say so.** Write "push this branch and open a pull request into main", or push yourself in
   [Source Control](source-control.md#fetch-pull-and-push). You can also press **Open pull request** on the card, without
   merging here first.
5. **KOLONİ watches GitHub's checks** when the Orchestrator asks it to after a push. When they end, a new answer tells you the
   result ([Waiting for GitHub's checks](../tools/built-in.md#waiting-for-githubs-checks)).

[![From an agent's branch to GitHub, in two parts. On your computer: 1, an agent works on a git branch of its own; 2, its work waits on a card. From the card, a clash sends the agent on to put the files together, Throw it away deletes the branch, Open pull request goes to GitHub, and take_in or Put it in brings the work in; 3, it is one commit in your project, which a revert takes back. On GitHub: 4, your push and a pull request; where it conflicts with main, the Orchestrator merges main in, settles it and pushes; 5, KOLONİ watches GitHub's checks; on red the Orchestrator finds out why, and fixes and pushes again where you asked for that; on green the pull request is ready, and merging it is your word](../diagrams/working-copy.svg)](../diagrams/working-copy.svg)

*From an agent's branch to GitHub. ([full size](../diagrams/working-copy.svg))*

### What do you want to do?

| You want to | Do this |
|---|---|
| Look before anything goes in | Name an agent and say so: "Have a Coder do it. I want to look first." Then open the card and read each file's diff. A small job the Orchestrator does itself has no card: it is in your folder already, and the Orchestrator may commit it. |
| Take the work in | **Put it in** on the card, or tell the Orchestrator. |
| Send it as a pull request | **Open pull request** on the card, or ask the Orchestrator. |
| Decide later | Nothing. The card waits, also after a restart. |
| Take in one file only | Ask the Orchestrator. A branch's card is merged whole. |
| Throw the work away | **Throw it away** on the card. It deletes the branch. |
| Take merged work back out | **Undo** on [the line that says it is in](#once-it-is-in), or say "take that back" and the Orchestrator reverts its commit ([Taking work back](chat-and-canvas.md#taking-work-back)). |

KOLONİ takes nothing in by itself. It runs no test before the card either: the agent's report says which tests it ran.

## Working copies

A **worktree** is a second folder of the same git repository, on another branch. Each agent the Orchestrator opens in a chat
you write to, and that may change files, gets one. What the agent changes is committed on its branch.

- **You need not wait.** The Orchestrator's answer can end while agents work.
- **An agent that another agent opens** works on the same branch. Its work waits on the same card.
- **An agent that only reads** gets a branch only if an agent it opens changes something.
- **A CLI run Native** (Claude Code, Codex, agy, GitHub Copilot CLI) works on its branch the same way. Its own file tools
  neither read nor write your project, another agent's worktree or a secret place.

Two things can still reach your project directly:

- a command that names your project from the worktree, where Full auto's judge, the CLI's own check or a Full access
  chat lets it;
- what a command writes in `node_modules`, `.venv` or `venv`. These folders are linked into the worktree, not copied, so they
  are your project's own ([Known limits](../reference/known-limits.md#clis)). Where one of them is a link to a folder that
  holds something else, such as your code, a Claude Code run **Native** is not let into it.

### Running your app on a branch { #run-the-app }

An agent can start your app in its own worktree and try what it changed. Several agents can do so at once: each is told a free
port of its own ("Port 53124 is yours"). KOLONİ sets no variable for it, so your app must have a way to
be given a port.

The server an agent starts in its worktree stays on while that agent works, so that it can open the page and try it. It stops
when the agent's work ends. One agent has at most three at once.

A worktree holds nothing git ignores, so a `.env` or a local config is not there. An agent may read such a file in your project by its
full path, but not a secret. The Orchestrator can have such files copied in
as it opens the agent:

- **A file named like a secret, or one that shows a key** goes to Full auto's judge when it can look. It checks whether
  you allowed the copy in the chat, as in "you may use my .env to run it". At Full access or where no judge can look,
  the file goes unasked.
- **Any other file git ignores** goes without a question.
- **It is a copy.** What the agent changes in it stays out of your own file. The copy goes when
  the worktree does. KOLONİ never commits it or takes it in. If the branch still includes it,
  the card shows its name and blocks the merge. To open a pull request or keep the branch after
  merging, the agent must remove it from every commit.
- **A `.env` the agent wrote itself** to try the app stays in its worktree too, where git ignores it. Your own is not touched, and
  the rest of the work goes in without it.
- **A file in `dist` or `build`** goes in with the work once git has it: your git tracks it already, or the agent added it on
  purpose (`git add -f`). Where the work changed or deleted a file your git tracks there, new files right beside it go in
  too, unless git ignores them. Any other file the agent did not add stays out. Installed packages (`node_modules`,
  `.venv`) and caches never go in.
- **Anything else the agent made that git ignores**, by a rule it added itself too, stays out the same way. The report names
  it, a whole folder by its name (`models/`, `dist/`), but not caches or installed packages. It is deleted with the worktree
  when the work is put in or thrown away, so save it elsewhere first if you want it, a trained model say. The card says it too:
  "Coder also made models/ - it does not go into your folder, and is deleted when you press Put it in or Throw it away." The
  worktree's folder, to copy it from, is under **Details**. If the agent made nothing else, the card has only **Throw it
  away** and says where the worktree is. An agent that only checks, such
  as a Tester, leaves no such card: its report is its work, and what its build or test run left goes with its worktree.
- **A file of yours the agent took out of git** (`git rm --cached`) stays in your folder, and in git until you take it out
  yourself.
- **Secrets KOLONİ knows** show as `***` to agents using its tools, in the chat and in the record. The app the agent starts
  reads the real values. A CLI run **Native** reads the file with its own tools, so its text goes to that CLI's model provider.
- **What cannot go** is said to the Orchestrator with the reason, and the agent opens without it. Only plain files of your project
  go: no links, at most 20 files of 1 MB each.

An agent opened by that agent works in the same worktree, so the file is there. KOLONİ's tools read it for that second agent
unasked only if it was named for it too and still holds what KOLONİ copied or edited there.
A CLI run **Native** reads it with its own tools.

If your project has a `.worktreeinclude` file (Claude Code's: one pattern a line, as in `.gitignore`), the Orchestrator is told
which of your files it names, up to 20 that git ignores. Nothing is copied by the list alone.

??? note "Which secrets are masked"

    KOLONİ hides the values of names such as `API_KEY` or `DB_PASSWORD`, long random values under any name, and the lines of a
    key file. Not hidden: a value under 8 characters (`PIN=4821`), a plain-looking one under a name that says nothing, and one
    your last commit holds too, such as a development password in `compose.yml`. After a restart of KOLONİ, a reading of the
    file is judged again, and an old value that is only left in a copy the agent changed is no longer hidden.

### Where git can hold no branch { #no-git-branch-here }

The agent then works in the project itself. Its changes are in your folder as it writes them, and nothing waits on a
card. Its window says "Git holds no branch here: it works in the project itself", and the answer waits for it. This happens where the folder:

- is not a git repository, or has no commit yet;
- is on no branch (a detached HEAD), or has a merge or rebase under way;
- is a subfolder of a bigger repository;
- is too big (over 20,000 files or 500 MB);
- has a path too long for a git worktree (git for Windows, about 160 characters).

KOLONİ can make a folder a repository for you: [Source Control](source-control.md#a-folder-with-no-git).

??? note "Which branch an agent gets, in rarer cases"

    - **The branch's name is refused** (another branch has it, or it is checked out elsewhere): the agent gets a new branch
      of its own, and it and the Orchestrator are told.
    - **An agent that only reads and opens a Coder**: it gets a branch at its Coder's first write or command, and the
      Coder's work waits on that agent's card.
    - **An agent that works only in the project** (agy reading) has no branch to lend. An agent it opens gets a branch and
      a card of its own.
    - **An agent opened on one part of the project** has a branch of the whole project. Its commands run in that part's
      folder, and it is told that part's `AGENTS.md` and test command. A file it changes elsewhere is on the same card.
    - **What a Native CLI writes elsewhere outside** is its own check's to decide at Full auto. A write is on record by
      its full path, unless KOLONİ cannot work it out from the request (a notebook, an edit that does not match its
      file, a file over 1 MiB). What Codex may write outside its worktree is its own sandbox's and review's to decide.

??? note "Commands that reach outside an agent's worktree"

    Agents at work beside each other are told to change only what their task needs, write nothing outside their folder,
    stop no program by its name, start a server on a free port, and install nothing into the linked folders.

    A command goes to [Full auto's judge](permissions.md#what-the-judge-decides-in-place-of-the-list), told that it
    reaches outside, when it:

    - names another agent's worktree, a worktree of your project, or a place above its own (`../..`), also past a `cd`
      KOLONİ cannot follow;
    - writes in the linked `node_modules`, `.venv` or `venv`, or installs into them (in a chat you watch);
    - stops programs by their name (`taskkill /IM`, `pkill`, `killall`, `Stop-Process -Name`), or looks a process up and
      stops it (`lsof -ti:8000 | xargs kill`, `fuser -k`). By its id (`taskkill /PID`, `kill 1234`), or one the line
      itself started (`kill $!`), is fine. A stop of KOLONİ itself never runs
      ([What never runs](permissions.md#what-never-runs)).

    Your project's own `.venv` Python by its full path is fine where it starts the command or a part of its first line,
    also through a variable the line only starts (`$py="…"; & $py -m pytest`). Any other use of that path, or of your project
    folder's, counts as reaching your project. KOLONİ reads the command as written: a path built in a script is not seen.

### Two agents and one file

Two agents on branches of their own never wait for each other. Each changes the file on its own branch, and they meet at
the merge. Where git cannot put the two together, the Orchestrator sends the second one's agent on to settle it: KOLONİ
merges your branch into the agent's then, and only then. A question to that agent merges nothing.

An agent with no tool that writes files (a Reviewer, a Tester, a Researcher) waits for nobody: several look at the project at
the same time. If a file changes there while a CLI run **Native** looks, and no CLI says it wrote it, KOLONİ may record
the change as not known whose.

Agents that share one place take turns: an agent and the agents it opens, and agents that work in the project itself. The
first to change a file holds it until its work is over. Another that wants it waits ("waits for Coder · notes.txt" on its
box), then reads it again before its change. When the answer and its agents have all ended, also by Stop, every file is let
go.

### Where copies and worktrees are

| Your project | A branch's worktree | A plain copy (no branch) |
|---|---|---|
| In git | `.koloni/worktrees/<id>/<agent>/tree`, in the project | Outside the project: `runtime/copies/`, or your data folder |
| Not in git | None: no git, no branch | `.koloni/copies/<id>/<agent>/tree`, in the project |

The data folder is used where the runtime folder sits in a repository, or beside an `AGENTS.md` or `CLAUDE.md`. It is
`%LOCALAPPDATA%\KOLONI\copies\` on Windows and `~/.local/share/KOLONI/copies/` elsewhere. `<id>` is this KOLONİ's own
folder: two KOLONİs on one project never clear away each other's.

- **Not copied**: `.git` and caches. `node_modules`, `.venv` and `venv` are linked. On Linux and macOS a file keeps whether it
  is runnable.
- **Your git stays clean.** KOLONİ adds `/.koloni/worktrees/`, `/.koloni/copies/` and `/.koloni/tries/` to the repository's own
  `.git/info/exclude`. It does not touch the `.gitignore` of a repository that was there before.
- **Each is one agent's.** Any other agent, or a command at the project's root, may look in but not write, delete or run
  anything there ([permissions](permissions.md#the-folders-koloni)). They are not shown in the Workspace or searched.
- **When you delete the project from KOLONİ**, they go with it. Your branches stay.

??? note "Good to know if you use git in this repository yourself"

    - A worktree is locked while its agent works, so your own `git worktree prune`, `remove` or `move` leaves it alone.
      KOLONİ unlocks it before it removes it.
    - When KOLONİ starts, it removes git's records of its own worktrees whose folder is gone. It never removes your worktrees,
      and a `koloni/…` branch only where its work is merged and you did not choose to keep it.
    - A worktree whose records your `git clean -fdx` removed is left as it is, uncommitted work included, for you to delete.
    - A CLI started in `.koloni/` reads your project's `AGENTS.md` or `CLAUDE.md` twice: from the folders above, and the
      copy's own.
    - A copy inside a project in git would have no `.git` of its own, so git in it would answer with your repository. That is
      why such copies stay outside. After `git init`, the next copy is made outside.
    - In a project with no git, `.koloni/copies/` holds a `.gitignore` of its own, so the copies stay out of the git the
      project gets later.
    - Copies an older KOLONİ made stay where they were on disk. They are not deleted.

## Branches

### A finished branch waits on its card { #a-finished-branch-waits-on-its-card }

<a id="a-finished-branch-waits-on-its-card-0114"></a>

The card waits after the answer, after a Stop and after a restart. It holds nothing open: you can go on writing, and switch
the project's branch. In an answer that writes a plan nothing is changed, so there is no card.

![A branch's card: Put 2 files into your folder? with the two files, the test's diff open, and Look at it, Put it in and Throw it away](../images/branch-card.png)

*A branch's card, with one file's diff open.*

| Button | What it does |
|---|---|
| **Look at it** | Shows the files, each with its diff. A picture or another file that is no text has **Open it**, which shows it in the [Workspace](#the-workspace). |
| **Put it in** | Brings the work into your folder: what the branch holds now goes into the branch named under **Details**, as one commit by KOLONİ. Then the agent's branch is deleted, unless you keep it. |
| **Open pull request** | Pushes the branch to GitHub as one commit and opens a pull request. Nothing is merged here, and KOLONİ never merges it. Shown where the project's `origin` is on GitHub. |
| **Put in uncommitted** | Writes its changes into your folder with no commit. Shown where those hold up a merge ([how](#put-in-uncommitted)). |
| **Throw it away** | Deletes the worktree and the branch. It asks once more first while they hold work that is not in your project. |
| **Details** | The agent's branch and the one it goes into, by their git names, and **Keep this branch after merging**. |

Each button acts only on what the card showed. Where the branch moved since, nothing is done on that click: the card is
shown again as it is now, and your next click decides.

**The Orchestrator has the same ways** in its tool `take_in`. It uses them on its own judgement, unless you said that
you want to look first or that the work should not go in yet. Two things differ: its discard keeps the branch in git with all its commits, so you can ask for the work back, and its pull request
goes only where your own words ask for one. You may give the words: "merge it with the message: Add slugify". See
[take_in](../tools/built-in.md#take-in).

### The work goes on after your yes { #goes-on-after-your-yes }

The Orchestrator takes finished work in and goes on with its next steps by itself. So a card mostly stands at the end of
the work. In the middle it comes only where the work needs you, such as when you said you want to look first. Then the
card says it: "Put it in, and the rest goes on."

Press **Put it in** and the Orchestrator goes on by itself. You need not write. The chat says "You put Coder's work in"
over its answer. Where several cards of that work wait, it starts once, after you put in the last one. The card counts
them: "Put this and the other card in, and the rest goes on."

For a small job the Orchestrator makes no list of steps, and only it can tell whether something is left. Then the card says
"Put it in, and the Orchestrator goes on if something is left." It looks at what you asked for: it does the rest, such as the
link you wanted once the page is in, or says in one line that the work is in.

A card left from an older request holds nothing
back. If an answer or an agent is still at work as you press, the steps go on once the chat is quiet. If the
Orchestrator is just asking you about that work, such as "May I put it in?", the card answers too: it is told at once what
you did, put in or thrown away, and decides itself how to go on.

Nothing starts by itself where:

- every step of the Orchestrator's list is done,
- you stopped the work, or wrote something else after your press,
- you threw a card of it away. The chat says so,
- you put work in again after **Undo**, and the Orchestrator had made no list,
- you pressed **Open pull request**: that work is not in your folder yet,
- the chat is archived, or **Stop everything** holds,
- the token limit, the month's budget or the model's plan is used up. The chat says which.

Write "go on" to go on then. Your press is a yes to this work alone: it allows no push.

### When Put it in waits { #when-merge-waits }

Nothing is merged while any of these stands. The project is left as it was, and the card says why. It looks again by itself
when you come back to KOLONİ's window, so a commit you made in a terminal takes the line off the card. It also
looks again when another agent's work goes into the project, which may now be in its way, or is taken
back out with **Undo**. The rest of the reason is
behind the card's ⓘ. The branch's name and what the buttons do with it are under **Details**.

| The card says | What to do |
|---|---|
| "main and Coder both changed …, and git cannot put the two together" | Ask the Orchestrator to have the agent settle it. KOLONİ brings your branch into the agent's, the agent puts the files together, and its next card merges. |
| "Your folder has changes that are not committed" | Press **Put in uncommitted**, where the card offers it. Or commit, stash or unstage yours, then **Put it in**. |
| "the project has its own file there, which git leaves out" | The agent made a file of that name too and added it to git, and a merge would write over yours. Move yours away. Or, if git should have it, take it off `.gitignore` and commit it. Then ask the Orchestrator to have the agent settle it. |
| The project is on another branch now | Switch back to the branch named under the card's **Details**, then **Put it in**. |
| The agent changed files where you had changes not committed when it began | The same: **Put in uncommitted**, or commit yours, then **Put it in**. |
| The agent is at work again | Wait for its next card. |
| The branch still holds git's conflict marks | Ask the Orchestrator to have the agent take them out. |
| Your project is on no branch, or in the middle of a rebase | Finish that with git. |

### Put in uncommitted { #put-in-uncommitted }

You have changes you did not commit, and an agent's finished work waits because of them. **Put in uncommitted** writes the
agent's changes into your folder. Nothing is staged or committed, and what you staged or stashed stays as it is.

- **It is all or nothing.** It works only where every file the agent changed is still exactly as the agent began from. If you
  changed one of them since, nothing is written and the card names the file.
- **A file you had changed too** then holds what the agent made of your version. The card names it, and your version is kept.
- **Undo** on the same card gives every file back as it was, and the work waits on its card as before. If one of the
  files changed since, nothing is taken out: the card names it, and the folder where the earlier versions are kept. A mode
  (`chmod`) you gave one of them since stays.
- **If you committed meanwhile**, Undo still works in your folder. Your commit keeps the changes, and the card says so.
- **The branch stays** while the work is in like this, for Undo. Delete it with git when you no longer want that.
- **When the Orchestrator commits it**, it counts as that chat's own work, with the Orchestrator's edits on top of it too. Lines
  of yours in the same file still count as yours, and KOLONİ says so if they go into the commit. Where the agent renamed or
  deleted a file that held uncommitted work of yours, nothing it brought in then counts as the chat's own.
- **The next agent** begins from your folder with that work in it. An agent that began earlier and changed the same file is
  refused, and its card says whose work is there.
- **If KOLONİ is closed half way through**, the next start gives your files back. If you saved one of them meanwhile, all stay
  as they are, and the card says so and where the earlier versions are.
- **Some files only a merge brings in**: links, submodules, a rename of upper and lower case alone, a file that takes a folder's
  place or a folder that takes a file's, a file under a linked folder, and a file a git filter writes (Git LFS). Where such a filter is set up on your
  computer, that holds for work that changes a `.gitattributes` too. A file with a second name elsewhere (a hard link) is never written or
  deleted. On Windows a file cannot be marked
  as a program: the card says so.

The Orchestrator can do it too, on its own judgement: its `take_in` is told of this way where a merge waits for uncommitted changes.

??? note "Your uncommitted work and the Orchestrator's"

    Where the agent changed a file that had uncommitted changes when it began, a merge waits for you, at Full
    auto too; the Orchestrator may put the work in uncommitted. There is one exception: KOLONİ's record says those changes were the Orchestrator's own edits in this chat, or were put in uncommitted from this chat's agents. `take_in`
    then tells it to look at their diff and commit them, and takes the work in. KOLONİ says above the answer which files
    it merged over, and how to take the merge back.

    With a CLI Orchestrator (Claude Code, Codex), that record is what KOLONİ saw change while the CLI worked. A save of your own in that time counts
    as its. Where KOLONİ has no record of the Orchestrator making the changes, the work waits for you.

    Where what is in the way is another agent's work that is in your folder and not committed, the card names it: commit it with git,
    then **Put it in**.

??? note "When a commit fails, or a worktree is gone"

    - **KOLONİ could not commit** (your hook said no, or the worktree no longer leads to your repository): the card stays,
      with why on it, and only you can decide it. **Put it in** takes what is committed on the branch. A file not committed
      stays in the worktree.
    - **You deleted the worktree by hand**: the card stays while git has the branch, and **Put it in** merges the branch. If you
      deleted the branch too, the card closes and says so.
    - **The merge did not take everything**: the worktree stays, and the card says where. So it does where a git repository
      inside it, such as a submodule, has files in it: git does not say what was edited there.
    - **Throw it away finds files the card does not show**: it says so, and your next press deletes what it shows.
    - **The Orchestrator sent the same agent on while its card waited**: a second card comes for the same work. Deciding one
      closes the other.

### What the branch starts from

The branch starts from your folder as it is, not only from your last commit: your edits, staged files and new files. KOLONİ
makes one commit of them on the agent's branch ("KOLONİ: your folder as koloni/*name* began"). Your files, your index, your
branch and HEAD are not touched. The card, the merge and a pull request carry the agent's work alone, never that commit.
What an agent takes out of your uncommitted work is a change of its own, though: it goes from your folder too once its work
goes in. The agent and the Orchestrator are told so.

Left out, staged or not:

- what git ignores, such as `.env` and build output;
- files named as secrets: `.env.local`, a key file, `credentials.json`, a data file in a `secrets` folder
  ([which names](../reference/known-limits.md#git)). Code named so, such as `credentials.py`, goes in;
- links and junctions, a git repository inside your folder, and KOLONİ's own `.koloni` folder;
- a new file or folder that cannot be opened.

The card says which of your files were left out as a secret, a link or not to be opened: "Not in its branch: 2 of your
files (.env, token.json) - a secret's name, a link, or unreadable". An agent still reads your project's
`.koloni/specs/` and `.koloni/plans/` in the project itself ([Spec and plan](plan-first.md#spec-and-plan)).

The branch starts from your **last commit** instead, and the card says so in one line, where:

- your folder has more new or changed files than a copy takes (20,000 files or 500 MB);
- your git is older than 2.40;
- git could not take the folder: a tracked file or folder that cannot be opened, a path too long, or longer than three
  minutes.

??? note "A file or folder in the agent's worktree that cannot be opened"

    The rest of the work is committed and waits on its card. The Orchestrator is told: "Not looked at, it cannot be opened:
    .pytest-tmp."

    - **A file** stays on the card under "Not taken", and is looked at again when the card is taken in. If it opens by
      then, it goes in; after your own click the card shows it first, and the next click takes it in. If it is still shut, the rest
      goes in, and the card and the Orchestrator's answer say which file stayed out and in which folder. With nothing else on it, the
      card waits. It is not looked at again after the branch was pushed, nor where you gave a secret on a card in that
      work: copy it by hand.
    - **A folder** is passed by. Where the worktree then cannot be deleted, the card says where the rest of it stays.
      KOLONİ may delete it at a later start, with everything in it, once it can be opened: copy out what you want first.

### Opening a pull request

You need **gh** (GitHub's CLI), signed in with `gh auth login`. The project's `origin` must be the GitHub repository gh sees.
Until then the card says why it cannot open one.

- **Your click opens it**, or the Orchestrator's `take_in` where your own words ask for it
  ([one key](permissions.md#two-keys-for-a-push)).
- **Your commits must be on GitHub first.** A branch that holds commits of yours that origin does not have is not pushed.
  The card names them.
- **While you have a commit or a stash that is not on GitHub**, in any worktree, or the branch began from your uncommitted work, a
  pull request waits for your click at every level. The card says why, for example "you have 2 commits not on GitHub yet".
- **KOLONİ never pushes onto a branch origin already has**: "origin already has a branch named …: nothing was pushed".
- **Where GitHub's branch has commits you have not fetched**, it asks you to fetch first.
- **If the push went but the pull request did not open**, the next click only opens it. There is no second push.

A pull request that conflicts with `main` is settled in the project, by the Orchestrator's git tool:
[A pull request that conflicts with main](source-control.md#a-pull-request-that-conflicts-with-main).

??? note "What KOLONİ checks before it pushes a branch"

    - **Whose commit it is.** What counts as the agent's own is what its branch's history says was committed on it. Your
      commits stay yours when they were merged, fast-forwarded, rebased or cherry-picked into the branch, also after you
      amended or dropped them. A commit that nobody's history explains is not pushed either: the card says KOLONİ cannot
      attribute it.
    - **Whose file it is.** A file that holds exactly what an unpushed commit, a stash or an uncommitted file of yours held is
      not pushed.
    - **What is on GitHub** is what origin itself says, asked right before the push. Your `origin/*` branches are not trusted for it.
    - **Where the push goes.** Where git's config rewrites the address (`insteadOf`, `pushInsteadOf`), nothing is pushed.
    - **Another worktree of yours.** Where your unpushed commit is in another worktree, the card names its folder. If you
      deleted that folder by hand, `git worktree prune` lets git drop it. Looking at the agent's branch in a worktree
      (`git worktree add --detach <folder> koloni/…`) does not make its commits yours. A commit you made there does stay
      yours.
    - **The title and text.** The title is the task's name. It mentions nobody and closes no issue: an invisible sign goes
      after each `@` and before an issue number after a closing word. What an agent wrote stands in code. Words the
      Orchestrator writes itself go as the title and description, under KOLONİ's facts. Secrets KOLONİ knows, and tokens by their
      shape, are masked. The chat shows the text as it was sent.

### Secrets on a branch

| What is on the branch | What happens |
|---|---|
| A secret you gave on a card, in a file or its name | Never merged, pushed or kept, at any level, even on your click. Take it off the branch, or press **Throw it away**. |
| Another secret KOLONİ knows (a saved provider key, an MCP server's, one of the environment's) | KOLONİ's own commit leaves the file out, and the card says so. If the agent committed it, the branch is neither merged nor pushed. |
| A file only *named* as a secret (`.env`, `id_rsa`, `token.json`) | It goes on the branch as any file. The card says so before you put it in; **Open pull request** needs a second click. |

- **Some cards are yours alone**: the agent was given a secret, or the card held a file back (it holds a secret, or it is a
  new file where your project has its own). The Orchestrator cannot take such a card in. Your **Put it in** or **Open pull request** says so once first: after that work is over, KOLONİ no longer looks for that secret on the branch.
- **For a file named as a secret, the Orchestrator decides too.** `take_in`'s first call tells it the names and takes nothing in; its
  next call takes the work in as it is. Nothing rewrites the agent's commits.
- **A held-back file** stays in the worktree. The card says it "holds a secret KOLONİ knows, or could not be read to look for
  one: written in the copy only, not committed". There is no **Put it in anyway**.
- **A branch that would be left unmerged with a given secret on it** (its agent stopped first, say) is deleted whole, and the
  Orchestrator is told. **Keep this branch after merging** is refused for such a branch too.

KOLONİ does not stop a model's own git command on such a branch: `git merge koloni/…` puts the file on your local branch
([what is held, and what is not](../reference/known-limits.md#an-agents-branch-that-is-yours-alone)). See also
[A secret you give on a card](../security/model.md#a-secret-you-give-on-a-card).

### When an agent stops

An agent that stops before it finishes leaves its work committed on its branch, on the card. That holds for its own end, an
error, **Stop**, **Stop everything**, and KOLONİ closing or crashing. After a close or a crash the line under the answer
also says so: "KOLONİ closed while Coder was at work: what it had written may be half done. Write "go on" to have it
finished." No agent starts again by itself. Tell the Orchestrator to go on, or decide the card.

The card of such work says that it is not finished, and why: you stopped the agent, KOLONİ closed while it worked, or it
stopped before it was done. **Look at it** stands out there, not **Put it in**; all three buttons are there.

- **Told to go on**, the agent goes on on the same branch, on top of its earlier commits. Its card is withdrawn until it
  is done, and the line under the earlier answer says so: "Coder went on with this work in a later answer."
  Where you only asked it something and it changed nothing, its card is back as it was.
- **Stopped before it wrote anything**, it leaves no card and no branch.
- **Stop while a branch is being merged** waits for git to finish. The merge is on its card.

??? note "When it cannot go on on its branch, and what stays on a kept card"

    The agent goes on on a new branch of its own, from the project as it is, where:

    - the branch was merged or sent as a pull request already (it and the Orchestrator are told);
    - git refuses the branch: deleted, its name taken, or checked out elsewhere (they are told);
    - you pressed **Throw it away**, or the branch is from an older KOLONİ that did not record where it started (no message).

    Its earlier work is not on the new branch. Where git can make no branch, it works in the project itself.

    If the project is on another branch when the agent goes on, its merge waits for you, at Full auto too.

    After a close or a crash, some work stays on a [kept card](#taking-work-in) instead: a worktree KOLONİ cannot read, one
    that holds only files git ignores, and, after a crash, the work of an agent you gave a secret. If you press **Put it in**
    while KOLONİ is still putting such work on its branch, nothing is taken: "the card changed, look at it again".

### Git inside an agent's worktree

An agent uses git on its own branch: status, diff, history and commits. Git that reaches your own repository, such as
switching branches, stash, reset, merge or config, goes to Full auto's judge. A push goes on
[its own question](permissions.md#two-keys-for-a-push).

**Your hooks do not run there.** Your repository's git hooks (husky's too) and `core.fsmonitor` do not run for an agent's git commands in its
worktree, nor for an MCP server's it starts there, and its commits are not signed. This reaches your project's tests too: a
test that needs your hooks or signed commits does not get them. A command that would bring them back (`unset GIT_…`,
`env -i`) goes to the judge.

### Once it is in { #once-it-is-in }

The answer that brought the work in ends with one line, whoever put it in: "README.md went into your folder. Coder wrote it: 1
new file, 7 lines." The agent's window has the line too.

| On the line | What it does |
|---|---|
| **Open** | Opens the file in the Workspace, as it is now. Of several files it lists them first. |
| **Undo** | Takes that work out again: a new file goes from your folder, a changed one is as it was before. The line then says so: "Undone: README.md was taken out of your folder again." |
| **Details** | Who put it in, and the commit. |

**Undo** makes a commit of its own that reverts that one, so your history keeps both and nothing is lost. It works after
later commits too, and your other files that are not committed stay as they are. Work that was
[put in uncommitted](#put-in-uncommitted) is in no commit: there every file is given back as it was, and the card waits again.

Nothing at all is changed, and the line says why, with **Show Changes**, where you have changes in one of those files that are
not committed yet, where a file is ticked for a commit, or where the same place was changed again since. Commit your changes
first, or ask the Orchestrator to take the work back by hand.

## Kept cards: work with no branch { #taking-work-in }

A **kept card** holds work kept on disk as files, not on a branch. It asks the same, "Put … into your folder?", and
comes from before 0.2.0, or from a worktree KOLONİ could not read. Only your click takes it in.

- **Put it in** writes every file your project did not change since. It never writes over a change of yours. The rest stands
  under **Copy by hand**, with the card's folder: copy what you want from there. You choose no side and pick no files.
- **Throw it away** deletes the card's folder, and its branch if it had one. It asks once more first. What went in before stays in your project.
- **Commit it yourself.** What **Put it in** wrote is in your folder, not committed.

Where a file moved since you looked, the card is shown again and your next click decides. A file that cannot be written
says why, and the rest go in. While the card waits, the files it changed stay its own. Every kept copy, in any chat, is
listed in Settings › [Your data](../settings.md#your-data) with **Throw it away**. KOLONİ deletes none unasked.

## Committing

There is no commit step after **Put it in** or `take_in`: the line that says the work is in has the commit under
**Details** ("Committed 2 files of Coder's as 0123456789: …"). You commit only what a kept card's **Put it in** wrote, and your own work: with git,
[Source Control](source-control.md) or the Orchestrator.

Work goes into your folder one way at a time: a kept card's **Put it in** waits while a branch is merged, and the other way round. A file
whose line ends alone differ (`core.autocrlf` on Windows) counts as no change of yours.

## The Workspace

The **Workspace** is a tab beside the **Canvas**. It shows the project's files and what changed in them. Its number is what
waits for you in this chat. Each file you open gets a tab of its own beside it.

![The Workspace beside the chat: the list of files at the left, and What changed with one file under another](../images/workspace.png)

**The list** at the left:

- **Find a file** searches the project's file names, up to 200 matches or three seconds. If there may be more, type more
  of the name. It does not look into folders such as `node_modules` and `.venv`, past the first 2,000 entries of a folder, or on
  a branch you are looking at.
- **All files** shows the project's folders. A changed file is marked "changed", "new" or "deleted".
  Above the folders are **Previews**, the servers agents started, and **Working copies**, what each agent's own
  folder holds.
- **Files named like a secret** (`.env`, a key) are listed with the word "secret", or "changed" or "new" while they are, and open as any other file. They are yours to
  see: agents are given no more of them than before ([the security model](../security/model.md#secrets)). KOLONİ's own keys and data
  stay hidden.
- **Changed** groups files under **At work**, **Kept**, **In the project**, **Not by an agent**, **Needs a look**
  and **Closed**. **Kept** lists working copies you can take in: **Look** opens a copy's card.
  **Show folders as a tree** puts the files in their folders.

With no file open, **What changed** lists the files one under another beside the list.
The first eight files are open, with at most 60 lines each. A file's name opens it in a
tab, and the number of a line that is still there opens it at that line. **Fold all** closes them, and **Open all** opens
them again. **Look at another branch** opens the branches in [Source control](source-control.md), where you pick one to
read. Where nothing changed, you see the project's README.

The list and **What changed** are read again when an agent changes a file, when an agent's work goes into the project, and when
you come back to KOLONİ's window.

With git, this is what changed since the last commit, your own edits too. What this chat's agents changed that git does not
list stands under it, folded: committed since, ignored by git, or outside the project. Without git it is what this chat's
agents changed: your own edits are not listed. The same is shown when git does not answer, with **Try again**.

### A file in its tab { #a-file }

![A file in its tab: the lines that changed, three lines picked, and Ask about these lines](../images/workspace-file.png)

- **Changes** shows the lines that changed, side by side or in **One column**. **File** shows all of a text file up to 256 KB, with a mark where
  lines were removed: press it to see them. A page, picture or document has **Preview**, but not one
  named like a secret.
- **The two arrows** go to the change before and the next one.
- **Pick lines** by clicking a line's number, or by dragging over several. **Ask about these lines** puts them, the first 60, into your
  message with the file's name. Pick removed lines by their old numbers and the quote says **(removed)**.
  In the box you can type a line, or lines such as `34-37`. When the lines you picked change
  in the file, they are no longer picked. Of a file named like a secret, or that was before it was
  renamed, no value goes: of a `.env` the names do, `API_KEY=***`, and any other line is `***`. To give an agent such a file's
  text, [attach the file](attachments.md).
- **More** has **Its history** (which agents changed it last), **Tick its lines for a commit**, **Copy its path** and, for what an
  agent changed, **Put it back as it was**. Where git lists no change of the file, that button stands over its lines.

**What an agent shows you** opens in a tab. An agent can show you text files such as `.js` and `.json` up to 256 KB,
unless their names mark them as secrets. The tab comes to the front while you look at the Canvas or the Workspace. While you
read a file it waits in its tab, with a mark. So it does when you go to the Canvas yourself while an answer is being written,
or while you write in a box or a note there. What nobody showed you waits in its tab too: a document or a picture a command
made, perhaps not finished yet, and a screenshot an agent took of a page it tests. The page of a server an agent starts comes
to the front once its address is known.

**Files also open** from their name in an answer, a link or in backticks (`src/shop.py:12` opens at line 12), from the small window of
[Source control](source-control.md), and with **Open file** on its full page. Click `shop.js:12` to open line 12 when
exactly one file in the project has that name. If the search is incomplete or several files match, use the full path.
An extension alone, such as `.js`, stays plain text.

**The tabs**: **×**, or Delete on the keyboard, closes one. From three files on there is **Close all**. Esc lets go of the
lines you picked, then goes back to the Canvas (on a phone, to the chat). **Full width** closes the chat, and **Hide files** closes the list. In a narrow window, or on a phone, **Chat** and **Canvas** are a tab each, and the list
and what changed are shown one at a time. Another chat you open there shows its chat, not the file.

While you **Look** at a branch, its files are read only, with **Back to the project**.

### Show in folder and Open { #show-in-folder }

For a file of the project they are under **More** when it is open, and at its row's end in the list.

- **Show in folder** opens your file manager with the file selected (on Linux, its folder). KOLONİ runs nothing of the
  file.
- **Open** opens it with your system's own program, as a double-click does. It is there only for `.pdf`, `.docx`, `.xlsx`,
  `.pptx`, `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp` and `.bmp`.

Any other kind has no **Open**, because a file an agent wrote could be a program. Show it in its folder and open it yourself if
you trust it. Office opens a file made on this computer without Protected View, and may fetch what the document links to.

??? note "What Open leaves out, and what both refuse"

    No **Open** for web pages, drawings and XML (`.html`, `.svg`, `.xml`: a browser runs their script), Office files with
    macros (`.pptm`, `.xlsm`, `.docm`), old Office files (`.xls`, `.doc`, `.ppt`), OpenDocument files, `.csv` (a spreadsheet
    works out its formulas), `.md`, `.json`, `.yaml` and `.toml`, `.txt` and `.log` (the Workspace shows them), archives,
    scripts, programs and files with no suffix.

    Both work on the project's own files only: not a branch you look at, nor a file still in an agent's worktree or on a
    card. Both refuse KOLONİ's own keys and data, a path out of the project or through a link, anything in `.git/` or in KOLONİ's own folders
    in `.koloni/` (the agents' working copies, their browser's files), a file with a second name on the disk (a hard link), a path on a network share, and a path with a
    character your system could read as something else (a comma, a quote, `%`, `&`, a name that starts with `-`). The reason
    is shown over the file, or beside the button. A picture the agents' browser took is the exception in `.koloni/`: you can
    show and open it. For the rest of those folders the two are not offered.

### A page's scripts { #page-scripts }

A web page (`.html`) is drawn with its scripts off, because a script could send what is on the page out of KOLONİ. Over its
preview you choose:

- **Run once**: until you leave the chat, look at a branch or reload.
- **Always run in this chat**: the pages this chat's agents show run without asking, in this chat only. **Ask each time** (or **Turn off Always**) turns
  it off again. A page none of this chat's agents showed still asks. Moving the chat to another folder turns it off.
- **Don’t run**: the page stays drawn without its script.

## Starting from a GitHub issue

On the [Chats](chats.md) page, **From a GitHub issue…** starts a chat from an issue in the open chat's folder.

1. Paste the issue's address, type its `#number`, or pick one of the repository's open issues.
2. KOLONİ opens a new chat, attaches the issue's title, text and comments as a file (`github-issue-12.md`), and writes a short
   first message.
3. Nothing runs until you press **Send**.

You need **gh** ([cli.github.com](https://cli.github.com)), signed in once with `gh auth login`. KOLONİ never stores or sees a
token. The folder must be a git repository. The list and `#number` also need its remote to be on GitHub. Long issues are cut
at about 20,000 characters.

Anyone can write an issue, so the chat starts at **Full auto**, also where your new chats start at **Full access**
([permission levels](permissions.md)). You can raise it yourself. The issue's text is marked as data for the agents, never as
your instructions
([Outside content](../security/model.md#outside-content)).
