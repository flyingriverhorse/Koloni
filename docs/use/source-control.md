# Source Control

**Source Control** is your project's own git repository in a bar at the right of the page: what changed, each file's diff,
stage, commit, push. Everything in the bar is your own click. For the same work in words, ask the Orchestrator: it has a
[git tool](#the-orchestrators-git-tool).

## Everyday use

1. **Open the bar.** Click **Changes** at the right end of the row over the canvas. Its number is how many files changed.
2. **Look at a file.** Click it: its diff opens wide in the [Workspace](workspace.md#the-workspace).
3. **Stage it.** Press **+** on the file, or on the **Changes** line for all of them. Secrets are left out.
4. **Commit.** Write a message and press **✓ Commit N staged**, or **Ctrl+Enter** (**⌘+Enter** on a Mac).
5. **Push.** With nothing staged, the same button becomes **Sync Changes ↑N** or **Publish branch**.
6. **Open a pull request.** Ask the Orchestrator: "open a pull request into main".

![The Source Control bar beside a staged file's diff, wide in the Workspace: the bar's head with Ask Orchestrator, ↻, ⋯ and ✕; the branch; the message and Commit 2 staged with ▾; Staged changes and Changes; Branches, Stashes and the Graph in lanes with main, origin/main, feat/search and the tag opening-day](../images/source-control.png)

*The Source Control bar.*

**Changes** is there where the project's folder is the top folder of a git repository. The bar is on the Canvas page: left open,
it is there again, with what you wrote in it, as you come back from another page. In a narrow window it lies over the page. Only **Sync Changes**, **Publish branch**, **Fetch**,
**Pull** and **Push** reach a remote, and only when you press them.

## A folder with no git { #a-folder-with-no-git }

When you open a folder that is in no git repository, KOLONİ makes it one and commits what it holds. The commit is local:
nothing is pushed. KOLONİ says what it did, or why not, as you open the folder and on the Project page's
[Tests and git](project-page.md#tests-and-git).

- **Left out of that commit**: secrets by their name; a file that holds a secret KOLONİ knows, or something shaped like a key
  or a token; links; a repository inside; `.koloni/`; files over 50 MB. Where the folder has no `.gitignore`, also
  `node_modules`, `.venv`, `dist`, `build` and the like. They are kept out by the repository's own `.git/info/exclude`, never by a change to your files.
- **Data goes in**, such as a `dump.sql`.
- **A project you opened before 0.2.0** gets nothing by itself. Its Project page offers **Make this a git repository**.
- **Never made one**: a folder inside a bigger repository, one KOLONİ never opens, one over 20,000 files or 500 MB, one owned by another
  user, and a repository with no commit yet (make its first commit yourself).

## What is in the bar

- **The head**: **Ask Orchestrator** ([below](#ask-the-orchestrator-from-the-bar)), **↻** (read git now), **⋯** (every git
  command of the bar) and **✕**.
- **The branch**: click it to [switch or make one](#branches). Beside it is how far it is from its upstream, as git knows
  here: `↑2 ↓0 · origin/main`. A branch with no upstream says "not on a remote yet", or "tracks no branch (origin/main is
  there)" where the remote has a branch of its name.
- **The message box** and the main button.
- **Staged changes**: what the next commit holds. **Changes**: what is not staged.
- **In conflict**: files a merge or rebase could not join. Resolve one in your editor, then press its **+** (**Mark … as
  resolved**).
- **Discarded**: what you threw away here and can still bring back.
- Folded under them: **Agents' copies**, **Branches**, **Said, not seen in git** ([where the work is](#where-the-work-is)) and
  **Stashes**. Last, the **Graph**.

A file's row ends in one letter: **M** modified, **A** added, **D** deleted, **R** renamed, **U** new and not in git yet,
**!** in conflict. A file staged and then changed again is in both lists. A chip such as "Coder · 22:16" names the last agent whose change of the file KOLONİ
has on record as taken into the project. You, or a command, may have changed it since.

The buttons **+**, **−** and **↶** show as you point at a row or reach it with Tab, and always on a touch screen. The bar reads
git again when you open it, after each click, when an answer ends and when you come back to the page.

??? note "More on the lists and the diff"

    - **What is listed.** Of `.koloni/`, only what is the project's: `rules.md`, `specs/` and `plans/`, say. KOLONİ's own folders in it are not. An
      agent's temporary files elsewhere in the project are listed as any new file: add a `.gitignore` line if you want
      them out.
    - **The diff** opens on one tab, "calc.py (Staged)" or "calc.py (Changes)", which the next file you click takes over. The
      chat stays in sight; in a window narrower than 1380 px the diff covers it. **Shrink workspace** puts the window back, and **Show
      files** brings back its file list.
    - It is read again after each click in the bar, when an answer ends, and when work is taken in. It closes when its file has nothing
      left on that side. **Esc** or its **✕** closes it.
    - Of a file too large to show whole (a diff over 256 KB), only the parts that changed are shown, with how many lines are left out
      between them. If those are over 256 KB too, or the file is not text, it says so instead. A secret's diff is never opened, and a file in
      conflict has none.

### Every command, in ⋯

- **Pull · Push**: **Pull**, **Push**, **Fetch**, **Pull (rebase)**.
- **Commit**: **Commit**, **Commit and push**, **Amend the last commit**, **Undo the last commit**.
- **Changes**: **Stage all** (secrets left out), **Unstage all**, **Discard all…** (asked first).
- **Branch**: **New branch…**, **Switch to…**, **Open the Workspace**.
- **Stash**: **Stash**, **Stash, with new files** and, while there are stashes, **Apply**, **Pop** and **Drop the newest
  stash…** (asked first).
- **Git identity…** and **Discarded files (bring back)…**.

A command that cannot run now stays in the list and says why under its name. The arrow keys, **Home** and **End** move through
a menu, **Enter** picks and **Esc** closes it.

## Stage and commit

- **+** stages a file and **−** takes it out again. **Stage all except secrets** and **Unstage all** do the whole list.
- The commit is yours: your name and e-mail, your repository's hooks. Where the button is off, it says why under it.
- **▾** beside the button has more ways to commit:
    - **Commit and push** commits, then pushes with **Push**'s questions. If you answer "Not now", the commit stays and nothing
      is pushed.
    - **Amend the last commit** changes the last commit instead. "Only while it is on no remote."
    - **Sign off (Signed-off-by)** and **Skip the repository's commit hooks** stay ticked while you stay in the project. The button then
      says so: **✓ Commit N staged · signed off · no hooks**.
- **Undo the last commit**, in ⋯, takes it back and keeps its changes staged. Not for a commit that is on a remote, a merge, or
  the repository's first, and not while a merge or a rebase is under way.
- Where git does not know who you are, the bar asks for a name and an e-mail, and saves them for this repository alone.
- Your message stays while you stay in the project, with the bar closed too. Another project drops it.

## Fetch, pull and push

With something staged, the main button commits. With nothing staged it is one of these:

| Button | When | What it does |
|---|---|---|
| **Sync Changes ↓M** | your branch is behind | pulls |
| **Sync Changes ↑N** | your branch is ahead | pushes |
| **Publish branch** | the branch is on no remote yet | pushes it for the first time; asked first |
| **Track origin/main** | the remote has a branch of its name, and yours follows none | follows it from then on; nothing is sent |
| **Commit 0 staged**, off | nothing to do, or both sides have new commits | says why under it: "Your commits and the remote's have parted: ⋯ › Pull (rebase), then push." |

The commands in ⋯ do what you would type in a terminal, with your remote, your credentials and your hooks:

- **Fetch** (`git fetch`) reads what the remote has. No file or branch of yours moves. **⇣** at the Graph's right does the same.
- **Pull** (`git pull --ff-only`) steps your branch forward, and only where that is a plain step. No merge is made unasked.
- **Pull (rebase)** (`git pull --rebase`) puts your commits onto the remote's, where the two have parted. If it meets a conflict, it is
  aborted and your branch is as it was: rebase with git itself.
- **Push** (`git push`) sends your branch to its upstream. Nothing is forced and no tag goes along.

Pull waits while an agent works in the project. No pull stashes anything: over files you have not committed, git refuses.

**Three pushes ask once more:**

- the first push of a branch: "feat/halve is not on origin yet. Publish it there? It leaves this machine.";
- a push to `main`, `master` or the remote's default branch: "Push straight to main on origin?";
- a push that goes elsewhere than a plain `git push` would: "Push feature to develop on origin? A plain git push would not
  send it there."

What git said is shown under the branch, with a name and password in an address taken out. A missing credential fails instead
of waiting for a prompt, after at most two minutes. A remote that would run a program (`ext::`) or use plain `http` is not reached. A
remote you added by hand may not have told git its default branch: then only `main` and `master` are asked about.

## Branches

Click the branch in the bar, **Branch** in [the project's panel](chat-and-canvas.md#the-folder-button), or ⋯'s **Switch to…**. In the picker:

- type to filter; the arrow keys and **Enter** pick a branch;
- **+ New branch…** makes one where the project stands, and switches to it.

The picker lists your local branches, of the 50 committed to most recently, local and remote together. A remote's branches are
under **Branches** in the bar, with **Look**. It says "Can't switch branches now" and why while an answer or an agent works in the
project, a Take in waits, or files are not committed. A branch that is "open in its own folder" (a worktree) can only be switched to
there.

### Where the work is

Three folded sections under the file lists say how each piece of work stands. They read git, and change nothing but the branch
you switch to.

- **Agents' copies** (of this chat): "working" (**See changes**), "finished, waits for you" (**Take in…**) or "kept"
  (**Look**).
- **Branches**: the others, each "not joined" or "joined ✓", with how far ahead and behind it is, **Look** and **Switch to**.
- **Said, not seen in git**: what an agent said it made, but git does not show.

**Show git**, on KOLONİ's line in the chat about what an answer did to git, opens the bar.

### The graph

**Graph** draws the branch's last 30 commits, newest first: a dot a commit, in lanes, with each one's subject, author, branches and tags.
Its short id and time are in the tooltip. At most three lanes are drawn; a commit past them is a hollow dot with no line.

Click a commit, or press **Enter** on it, to see what it changed. Its files open in the Workspace, where a file's diff does, the first
one's diff already in sight. A merge shows what it brought into the branch. Up to 200 files are listed. Secrets, links and submodules are
left out, and a large file shows only its changed parts. Nothing is checked out or changed.

## Discard, and bring back

**↶** on a file throws away what is not staged of it. A changed or deleted file goes back to what is staged, or to the last
commit. A new file is deleted. KOLONİ keeps what was thrown away under **Discarded**, and **Bring back** puts it back once. If the
file was written since, KOLONİ does not write over it and says so.

It keeps the newest 200 discards of a project, 64 MB together. It asks "Discard for good?" first for what it cannot keep:

- a file over 1 MB;
- a link, or a file with another name elsewhere on the disk (a hard link);
- a secret by its name, or a file that had one before it was renamed;
- in one click, what is past 200 files or 64 MB together.

**Discard all changes** always asks first. A discard does not run your repository's hooks. Its filters do run, so a file comes back as
a checkout would write it. If KOLONİ was stopped in the middle of a discard, **Bring back** still works.

## Stashes

**Stash**, in ⋯, sets aside what changed, so the folder is as the last commit has it. **Stash, with new files** takes the new
files too. A stash never leaves your machine. Under **Stashes**, each one has:

- **Apply**: brings it back and keeps it.
- **Pop**: brings it back and drops it once it went on cleanly. On a conflict the stash is kept, and the files show under **In
  conflict**.
- **Drop**: throws it away for good; asked first.

A file of yours that stands where a new file of the stash would come back stays as it is, and the stash is kept. Stashing and bringing back wait while an agent works in the project, or a finished
copy waits for your **Take in**.

**Nothing in `.koloni/` is stashed**, and the bar says what was left. While a change in `.koloni/` is staged, the stash
waits: unstage it first. A stash made outside KOLONİ that holds anything of `.koloni/` is yours to apply with git itself.

## Secrets

A file with a secret's name (`.env`, a key; [the security model](../security/model.md)) is listed with "secret · diff hidden".
Its diff is never shown and KOLONİ never keeps its bytes. **Stage all except secrets** leaves it out. Its own **+** asks first: "Once
committed, a secret stays in the repository's history." A hard link is asked about the same way, because its other name may be a
key. A file reached through a link out of the project is not staged at all.

## While agents work

An agent works on a branch of its own, so your lists do not move until its work is taken in
([Branches and Take in](workspace.md)). Where git can hold no branch, it works in the project itself.

- **Stage** and **unstage** always work.
- **Discard**, **Bring back** and **Undo the last commit** wait while an agent works in the project or a finished copy waits for
  your **Take in**. The bar says who: "Coder is at work".
- **Commit** asks first: "A commit now may take half-done files. Commit anyway?"

## Ask the Orchestrator, from the bar { #ask-the-orchestrator-from-the-bar }

**Ask Orchestrator** writes a request into the open chat's message box. Nothing is sent until you send it, and you can change the
words. What it offers depends on how the repository stands:

- **Write the commit message**, where something is staged (also **✎** in the message box);
- **Split into small commits**, where more than one file changed;
- **Review before I push**, where commits are ahead or the branch is on no remote yet;
- **Resolve the conflict**, where a merge or rebase is stuck.

## The Orchestrator's git tool

In a git repository the Orchestrator has one tool, **git**. Ask in your own words. Sub-agents do not have it, and work done in
a copy of the project cannot use it.

| You say | It uses |
|---|---|
| "What changed?" | `status`, `log` |
| "Commit your changes" | `stage`, `unstage`, `commit` |
| "Take that back" | `revert`: a new commit that takes a commit out again |
| "Make a branch for this" | `branch` |
| "Bring this branch up to date" | `fetch`, `pull`, `track` |
| "Push this branch and open a pull request into main" | `push`, then `pull_request` with your own `gh` |
| "Settle the conflict with main" | `pull` with `from` ([below](#a-pull-request-that-conflicts-with-main)) |
| "What do the reviewers say?" | `pr_comments`, read only |
| "Set this aside for now" | `stash` |

Each action shows in the chat as a command does, with what git said. The commit is yours all the same: your name and e-mail,
your hooks.

**What decides whether it runs:**

- **At Full auto** everyday local git, such as staging, a commit or a new branch, runs. Staging a file named like a secret, a
  `revert`, a `pull`, a merge given up or a dropped stash go to Full auto's judge, which runs or refuses them.
- **A push or a pull request** goes only where your own words in this chat ask for it. One sentence can ask for both. A push to `main`,
  the remote's default branch or another remote needs its name in that sentence ([one key](permissions.md#two-keys-for-a-push)). There is
  no card: a push that is refused tells the Orchestrator why.
- **At Full access** there is no judge and no push question. A push whose commits hold a secret KOLONİ knows is refused, as at Full auto ([Full access](permissions.md#full-access)).


**What this tool never does**: force a push, delete or rename a branch, stage a hard link, push to a branch of another name on the
remote, or push to a remote with more than one address.

??? note "Pushes and pull requests, in detail"

    - A branch that tracks none on a remote goes up only when the Orchestrator asks to publish it. KOLONİ then sets its upstream, as
      `git push -u` would.
    - A pull request is opened only of a branch that is on the remote as it stands here, so the push comes first. Its title and
      description, as sent, show under its row, with secrets masked. The Orchestrator is told to write no `@name` and no closing word unless
      you asked for it.
    - What the remote holds is asked of the remote itself. Where it holds commits not fetched here and the push holds a secret's
      name, the Orchestrator is told to fetch first.
    - Nothing is sent where the branch, its commits or its target changed meanwhile. After a push that sent files named like
      secrets, it is told to name them to you. A branch whose name could be taken for another, or a remote whose name is not plain ASCII, is yours to push.
    - A fetch, a pull and a push keep what they sign in with (an ssh agent's socket, an askpass program). A token in the
      environment is not theirs: where the sign-in fails for it, push yourself in the bar. `gh` gets your whole environment.
    - With a web tool switched off on the Tools page, `fetch`, `pull`, `push` and `pull_request` do not run.

??? note "Files named like a secret"

    The tool stages and commits a file such as `.env` or `credentials.py` as asked, and its answer names it, so that the Orchestrator adds it to
    `.gitignore` or commits it knowingly and names it to you. "Commit everything" is enough for it, because a commit stays on this machine. A push shows such files to the judge.

??? note "Hooks, filters and the environment"

    - A commit runs your hooks. A `revert` runs none of your hooks, no signing and no merge driver. A `stash` runs no hooks.
    - **Filters** (Git LFS, git-crypt, one a `.gitattributes` points at) are programs git runs on your files. Where an action would run one, it
      goes to Full auto's judge, told which: a `stage` of such a file; a `commit`, `revert`, `stash` or new `branch` where a file is
      named for one; and a switch, a stash brought back or a `pull` where a `.gitattributes` in the folder is changed or new. Attributes as
      committed, such as Git LFS's, ask nothing there. Otherwise `stage` and `unstage` run with every filter off.
    - What hooks, a pull or a push run gets none of the secret variables you did not pass to commands.

??? note "When a revert or a stash is refused"

    A `revert` is refused, saying why, for a merge commit or one that is not in the branch's history; while something is staged; while a merge, a rebase or a revert is
    under way; where you have uncommitted changes in a file the commit touches; and where something git does not track stands
    where the revert would write. A commit that does not revert cleanly is taken back at once: "does not revert cleanly: form.py".
    Should that fail, it says the revert is still under way, for you to end with `git revert --abort`.

    A `stash` waits while another agent works in the project or a finished copy waits for your **Take in**. A `drop` does not wait.

### After a push: GitHub's checks { #after-a-push }

You need GitHub's CLI, `gh`, signed in. Then say what you want to happen after the push:

- "Push it and tell me how the checks end": KOLONİ watches the checks, and you can go on meanwhile. A line in the chat says
  "Watching GitHub's checks of #12 · 8 of 49 done", with its own **Stop**. When they end, a new answer brings the result.

    ![The line in the chat: Watching GitHub's checks of #12, 8 of 49 done, with Stop at its right](../images/ci-line.png)

    *The line while GitHub's checks run.*

- "Fix it until GitHub is green and push each fix": the Orchestrator also mends a red check and pushes again. Without such words
  it tells you what is red, and the next push is yours to ask for.

A watch lasts at most 3 hours, and a chat has at most 5. It goes on after a restart of KOLONİ, but then a further push waits for
your word again. A pull request with no checks because it conflicts with its base is said as soon as GitHub knows it. Merging the
pull request stays yours to ask for.
More: [Waiting for GitHub's checks](../tools/built-in.md#waiting-for-githubs-checks).

### Your own unfinished work in a file { #your-own-unfinished-work }

The Orchestrator can commit its own changes in a file and leave yours uncommitted. Its `stage` with `own` stages only the lines
KOLONİ's record says it wrote in this chat. The file in your folder is not touched, and `git diff` shows what stays.

- **A line whose text only you wrote is never staged.**
- **Where lines repeat beside its edits**, which ones are its own is KOLONİ's reading, and its answer says so. It looks at the
  diff before it commits.
- **Where it cannot be done exactly**, nothing of that file is staged and it says why. The Orchestrator then stages the whole file if all of it
  is its own, stages a patch of its lines (the judge looks at that), or asks you.

A plain `stage` takes whole files. Where a file it stages holds changes KOLONİ has no record of the Orchestrator making, it is told so. If
such work of yours went into its commit, KOLONİ says it above the answer, with how to take the commit back:

> The commit 3f2a91c… (Add lastWord) also holds uncommitted changes that were in lib/text.js and that KOLONİ has no record of the
> Orchestrator making - if they were yours and not ready, git reset --soft 3f2a91c…~1 takes this commit and any after it back,
> with no change lost.

??? note "When its own lines cannot be told apart"

    Nothing of the file is staged where:

    - the file is staged already, or was saved while git staged it;
    - its change touches a line you changed too, stands inside your block, or was changed again by a save of yours;
    - the lines around its change repeat, so its place cannot be told;
    - which lines it took out, or moved past yours, cannot be told;
    - the file is not text, a link, in conflict, over 1 MiB or over 4000 lines, or a filter runs on it;
    - some 600 lines in one stretch differ or repeat, or the look takes over 15 seconds;
    - its line ends in the folder and in git differ where git keeps them as they are;
    - KOLONİ keeps only digests of a write there, the Orchestrator deleted the file, or git cannot give its copy (a partial clone);
    - KOLONİ only saw the file change while a CLI Orchestrator worked. That can be your own save. An edit Claude Code, Codex or
      Copilot reports with its text is its own as any other.

    A native Codex at Full auto is not told of the patch: its sandbox keeps `.git` closed to its own commands.

??? note "What KOLONİ's line about a commit does not cover"

    The line names at most the first 20 files of a commit, and none over 2 MiB. It is a record, not a verdict: it comes also where you
    asked to commit everything. A commit of only files the Orchestrator never wrote gets no line. Not looked at: a file committed only in
    part or changed again after a commit made by a command, a merge, a revert, a pull, and KOLONİ's own merge of an agent's branch. Your
    own commit made while the answer runs is looked at as one of the answer's.

??? note "Branches an answer switched or merged"

    A branch the tool switched the project to is said when the answer ends: "… switched the project to branch feat/halve during
    this answer (it was on main)." "Not reported." follows only a switch made by a command that no agent reported. A branch an agent
    reported and KOLONİ merged is "seen: merged".

### A pull request that conflicts with main { #a-pull-request-that-conflicts-with-main }

GitHub starts no checks of a pull request that conflicts with its base. Ask the Orchestrator to settle it. It works for every CLI
and API model.

1. Its `pull` with `from` merges `main` from the remote into the branch the project is on, as `git pull --no-rebase origin main` does.
2. **No conflict**: the merge is committed as you, with your hooks.
3. **A conflict**: it stays in the files with git's marks. The Orchestrator settles them, stages them and commits. That ends the
   merge.
4. Nothing is sent by it. The push after it goes on your words, as any push.

- **Uncommitted changes in the way**: git begins no merge and says which files. Nothing of yours is touched.
- **Giving it up**: the branch and its files are as before the merge, and what was settled so far is gone. That holds for a merge you began yourself in a
  terminal too. Full auto's judge looks at it first. Git refuses it where a file the merge brought was changed since and is not staged.
- **Which remote**: `origin`, or the first one where none is called so.

It is refused, saying why, while another merge or a rebase is under way, where the project is on no branch, where git does not
know who commits, and for a name that is no branch's.

## Where it stops

- The bar has no tags, no merges, no commit's own diff, no deleting or renaming of a branch, no local branch made from a remote's, and no
  force push. Do these with git itself.
- A whole folder is not staged or discarded in one click.
- Fetch, Pull and Push speak `https`, `ssh` and to a folder on this machine. A transport your git settings add
  (`persistent-https`, a `codecommit::` helper) is not used.
- A Stop while the Orchestrator's fetch, pull or push is under way does not cut git short.
- Only KOLONİ's own page can press the bar's buttons: a command an agent runs against the app's address, or another site in
  your browser, changes nothing.
