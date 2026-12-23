# Source Control

**Source Control** is your project's own git repository in a bar at the right of the page, as an editor has
it: what changed, each file's diff, stage, commit, discard, the branch's graph. A narrow strip stands at the
right edge of every page of the workspace - the chat, the Canvas, the others; not over Settings - with one
button, **Source Control**, and on it how many files changed. Click it to open the bar beside the strip; click
it again, or the bar's **✕**, to close it. It stays open as you move between pages, and is remembered on this
machine. The strip, and the bar with it, is only there where the project's folder is the top folder of a git
repository. Where git last read it as one, they stand there as the page opens, before git answers: the bar says
**Reading git…** and has nothing to press but its **✕** until its read is in. In a narrow window the bar lies over the page; the strip keeps its place. There what the bar
opens on the Canvas - a file's diff, ⋯'s **Open the Workspace**, **Take in…**, **Look** - closes the bar
first, so that what it opens is in sight. What these open is on the Canvas page: from another page they take
you there.

A folder you open that is in no git repository is made one, with a first commit by KOLONİ - no hook,
template or signing of yours - of what it holds: not a secret by its name, a file holding one KOLONİ knows
or shaped like a key or a token, a link, a repository inside, `.koloni/`, a file over 50 MB, nor, where the
folder has no `.gitignore`, its `node_modules`, `.venv`, `dist`, `build` and the like (kept out by the
repository's own `.git/info/exclude`, never your files); data such as a `dump.sql` goes in - the first
commit is local, nothing is pushed - and what was done, or why not, shows as you open the folder and on
the Project page's **Tests and git**. A project you opened before 0.2.0 gets nothing by itself: its
Project page offers **Make this a git repository**, which does the same; a folder inside a bigger
repository, one KOLONİ never opens, one too big (over 20,000 files or 500 MB), one owned by another user
than the one KOLONİ runs as, and a repository with no commit yet (yours to commit first) are never made one.

Everything in the bar is your own click on your own repository; nothing in it is an agent's doing.
Only **Sync Changes**, **Publish branch**, **Fetch**, **Pull** and **Push** reach a remote, and only when you
press them.

![The Source Control bar beside a staged file's diff, wide in the Workspace: the bar's head with Ask Orchestrator, ↻, ⋯ and ✕; the branch; the message and Commit 2 staged with ▾; Staged changes and Changes; Branches, Stashes and the Graph in lanes with main, origin/main, feat/halve and v0.1](../images/source-control.png)

*The Source Control bar.*

## The bar

- **Its head**: **SOURCE CONTROL**, then **Ask Orchestrator** ([below](#ask-the-orchestrator-from-the-bar)),
  **↻** (read git now), **⋯** (every git command of the bar, [below](#every-command-in)) and **✕**.
- **The branch** - click it to [switch to another or make one](#branches) - and how far it is from its
  upstream as git knows here: `↑2 ↓0 · origin/main`. Nothing is fetched to say it. A branch with no upstream
  says "not on a remote yet" - or, where the remote has a branch of its name (pushed once without `-u`, say),
  "tracks no branch (origin/main is there)" -, one with no commit yet "origin/main (no commit yet)"; a HEAD on no
  branch says "no branch (detached)".
- **The message box**, with **✎** at its right where something is staged, and under it the one main button
  ([Stage and commit](#stage-and-commit), [Fetch, pull and push](#fetch-pull-and-push)).
- **Staged changes**: what the next commit holds. **Changes**: what is not staged - changed, deleted and new
  files together. **In conflict**: files a merge or rebase could not join; resolve the file in your editor, then
  **Mark as resolved** (the `+` on its row) stages it. **▾** / **▸** at a list's head folds it or opens it
  again - kept while the page is open; its own buttons stay at its right.
- **Discarded**: what you threw away from the bar and can still bring back.
- Under them, each folded until you open it - folded, with its count and a line of what is in it:
  **Agents' copies**, **Branches** and **Said, not seen in git** ([Where the work is](#where-the-work-is)) and
  **Stashes** ([Stashes](#stashes)); last, **Graph**, open as the bar opens ([The graph](#the-graph)).

A file's row has its name, its folder after it where it is not at the top, and at the far right one letter:
**M** modified, **A** added, **D** deleted, **R** renamed (with the name it had), **U** new and not in git yet,
**!** in conflict. A file that is staged and then changed again is in both lists. KOLONİ's own files under
`.koloni/` are not listed (its `rules.md`, `specs/` and `plans/` are); an agent's temporary files elsewhere in the project are, as any new file (0.2.1: agents
have no scratch folder of KOLONİ's) - add a `.gitignore` line if you want them out.

Beside a file, the chip "Coder · 22:16" names the last agent whose change of it KOLONİ has on record as taken
into the project, and when. It is not a claim about what is in the file now: you, or a command, may have
changed it since. A file no agent's change reached has no chip.

Click a file - its name, or anywhere on its row but its buttons - to see its diff in the
[Workspace](workspace.md) on the Canvas, wide - over the canvas, as an editor opens a diff in its main area: from
the open chat's column to the bar, so that the chat and its message box stay in sight (**Shrink workspace** puts
the window back as it was; **Expand workspace**, your own, takes the whole stage) - from **Staged changes** what the
commit would change, from **Changes** what is not staged yet. In a window narrower than 1380 px, where that would
leave the diff too little room, it covers the chat too. The Workspace's files are folded at first, so that the code
has the window: **Show files** at its left edge brings them back. It opens on one tab of its own - "calc.py (Staged)",
"calc.py (Changes)" - which the next file you click takes over, titled with the file's path, the side, the branch
and, where the row says so, the last agent on record of it: "calc.py · Staged · feat/halve · Coder · 22:16". The
row is marked as the one open. The diff follows what moves your repository, the bar open or not: it is read again
after each click in the bar, when an answer ends, when a change is applied or undone or work is taken in, and when the
branch is switched - so what you stage and commit is what you saw - and closed once its file has nothing left on
that side (staged, unstaged, committed or discarded). Its **✕**, the tab's own, or closing the Workspace (**Esc**)
closes it; the keyboard's focus goes back to the file's row while the bar is open. A Workspace made anew without it
- another chat, a branch looked at - closes it too, and its row is no longer marked. A diff over 256 KB, or of a
file that is not text, says so instead. A secret's diff is never opened, and a file in conflict has none.

In **Staged changes** and **Changes** a row's buttons - **+**, **−**, **↶** - show while the pointer is over the
row or the row holds the keyboard's focus (Tab from the file's name reaches them), and always where a pointer
cannot hover or is coarse - a touch screen, a laptop with one too - so that a finger never taps one it cannot see;
the letter and the list's own buttons always show.

The bar reads git again when you open it, after each click, when an answer ends, and when you come back to
the page; **↻** reads it now.

### Every command, in ⋯

**⋯** in the bar's head opens one list of every git command the bar has, in groups under small headings - the
arrow keys move through it, **Home** and **End** go to its first and last, **Enter** picks, **Esc** closes, and so
does the focus leaving it (**Tab**): one of the bar's menus is open at a time:

- **Pull · Push**: **Pull**, **Push**, **Fetch**, **Pull (rebase)** ([Fetch, pull and push](#fetch-pull-and-push)).
- **Commit**: **Commit**, **Commit and push**, **Amend the last commit**, **Undo the last commit**.
- **Changes**: **Stage all** (secrets left out), **Unstage all**, **Discard all…** (asked first).
- **Branch**: **New branch…** and **Switch to…** (the branch picker), **Open the Workspace**.
- **Stash**: **Stash**, **Stash, with new files** and, while there are stashes, **Apply**, **Pop** and
  **Drop** the newest - drop asked first.
- **Git identity…** (where git does not know who commits: its form) and **Discarded files (bring back)…**
  (their list).

Each does what its button does, with the same questions. One that cannot be done now stays in the list, off,
and says why under its name - "The branch is on no remote yet.", "Nothing is staged.", and while something the
bar asked git for is still running, "Wait for what is running to end.". **Fetch** is there on a HEAD that is on no
branch too. **Commit**, **Commit and push** and **Amend the last commit** say under their names what is ticked
([Stage and commit](#stage-and-commit)): "signed off · no hooks".

## The graph

**Graph**, open as the bar opens (fold it if you like), draws the branch's last 30 commits, newest first by date -
each above its parents, whatever their dates say, so a branch merged in with old commits keeps none of the newest
out of the 30 - as an editor's graph does: a dot a commit, in lanes - a branch merged in runs in a lane of its own from where it left to where it joined. Three
lanes are drawn at most: a commit in a lane past them is a hollow dot beside them, joined by no line, so that no
line seems to join it to another. Beside each: its subject, who made it, and the branches and tags that point at
it, as chips - a branch here, a remote's branch (`origin/main`) and a tag each in its own colour, and named so
for a screen reader. Its short id and when are in its tooltip. Read only. A branch of your own named as a
remote's would be (`origin/main`) shows as git tells it apart: `heads/origin/main`. **⇣** at its right fetches.

## Branches

Click the branch in the bar, or the git button in the top bar (`⑂ main · 3 changed`), or ⋯'s **Switch to…**,
to open the branch picker, as an editor has it (⋯'s **New branch…** opens it on its name field):

- A field that filters the list as you type.
- **+ New branch…** asks for a name, makes the branch where the project stands and switches to it.
- The local branches: the one the project is on is marked with ✓; beside each, its last commit and, for
  another branch, how many commits it is ahead of yours. Click a branch to switch to it.

The arrow keys move through the rows, **Enter** picks one, **Esc** or a click elsewhere closes the picker.
What you type that fits no row says "No branch matches." KOLONİ reads the 50 branches committed to most
recently, local and remote together; in a repository with more, the picker says "Only the 50 most recent are
listed."
While an answer or an agent works in the project, a Take in waits, or files are not committed, the picker says "Can't
switch branches now" and why, and its rows are off. A branch that is open in a worktree of its own says
"open in its own folder": git switches to it only there. A remote's branches are not in the picker; they
are under **Branches** below, with **Look**.

## Where the work is

Under the file lists, three sections say in words how each piece of work stands. They are folded until
you open them; folded, each shows its count and a line of what is in it. They read git and change nothing
but the branch you switch to.

- **Agents' copies** (of this chat): "working" (**See changes**), "finished, waits for you" (**Take in…**),
  or "kept" (**Look**).
- **Branches**: the other branches - "not joined" or "joined ✓", how many commits ahead and behind, the last
  commit, with **Look** and **Switch to**. While you can't switch, it says why.
- **Said, not seen in git**, right after them: what an agent said it made, but git does not show.

**Show git**, on KOLONİ's line in the chat about what an answer did to git, opens the bar, the keyboard's focus on its
heading. More on copies and branches
in [the Workspace](workspace.md#branches).

## Fetch, pull and push

Under the message box is one main button. With something staged it is **✓ Commit N staged**
([Stage and commit](#stage-and-commit)). With nothing staged:

- **Sync Changes**, where the branch is behind its upstream or ahead of it - one of the two - does that one
  thing: **Sync Changes ↓M** pulls (⋯'s **Pull**, a plain step forward), **Sync Changes ↑N** pushes (⋯'s
  **Push**), with its own questions; what git said is shown under the branch.
- Where it is both - your commits and the remote's have parted - no pull can step forward and git would refuse
  it, so there is no Sync: **Commit 0 staged**, off, says under it "Your commits and the remote's have parted: ⋯ ›
  Pull (rebase), then push."
- **Publish branch**, where the branch is on no remote yet and the repository has a remote to publish it to: ⋯'s
  **Push**, which asks first. A repository with no remote at all is offered no Publish.
- **Track origin/main**, where the remote has a branch of its name and the branch tracks none: it follows that one from
  then on (`git branch --set-upstream-to`). Nothing is sent; the `↑ ↓` numbers, Pull, Push and Sync work after it.
- Otherwise **Commit 0 staged**, off, with why under it: "Stage what the commit is to hold first."

In **⋯**, under **Pull · Push**, four do what you would type in a terminal, with your remote, your
credentials and your hooks:

- **Fetch** (`git fetch`) reads what the remote has. No file of yours and no branch moves; the
  `↑ ↓` numbers are up to date afterwards. **⇣** at the Graph's right does the same.
- **Pull** (`git pull --ff-only`) steps your branch forward to what its upstream has, and only where
  that is a plain step forward: no merge is made unasked. Where your commits and the remote's have
  parted, **Pull (rebase)** does (`git pull --rebase`: your commits are put onto theirs); elsewhere it is
  off, and says so.
  A rebase that meets a conflict is aborted and your branch is as it was: the bar says so, and you
  rebase with git itself. Neither pull stashes anything: over files you have not committed git
  refuses, in its words. Pull waits while an agent works in the project.
- **Push** (`git push`) sends your branch to its upstream. Nothing is forced and no tag goes along:
  if the remote has moved on, git refuses and says so. Three pushes ask once more:
    - a branch that is on no remote yet - the main button reads **Publish branch**: "feat/halve is not on
      origin yet. Publish it there? It leaves this machine." Where it is there and only not tracked, nothing is
      pushed: "main tracks no branch, though origin/main is there. Track it first? Push then goes to it.";
    - a push that goes elsewhere than a plain `git push` would - an upstream of another name, or a
      remote your settings name for pushes (`remote.pushDefault`, `branch.<name>.pushRemote`): "Push
      feature to develop on origin? A plain git push would not send it there.";
    - a push to `main`, `master` or the remote's default branch: "Push straight to main on origin?".
      (A remote you added by hand may not have told git its default branch: then `main` and `master`
      are the ones asked about.)

What git said is shown under the branch; what it refused, as an error, in its words - a name and a
password in an address taken out. A remote that would run a program (`ext::`) or use plain `http` is
not reached, whatever the repository's settings allow; a missing credential fails instead of waiting
for a prompt in a terminal, after at most two minutes.

## Stage and commit

- **+** on a file stages it, **−** takes it out again. **Stage all except secrets** (the `+` on the
  **Changes** line, ⋯'s **Stage all**) and **Unstage all** do the whole list - past 5,000 files, in pieces one
  after another (as **Discard all changes** does), with one question for what they answered.
- Write a message - the box says `Message (Ctrl+Enter to commit on "main")` - and press **✓ Commit N
  staged**, or **Ctrl+Enter** (**⌘+Enter** on a Mac) in the box. The commit is yours: your name and e-mail,
  your repository's hooks. Where the button is off - nothing staged, no message, git does not know who
  you are - it says why under it, and the keys do nothing.
- **▾** beside the main button opens more ways to commit (the arrow keys move, **Enter** picks, **Esc**
  closes): **Commit and push** commits, then pushes as **Push** does - with its questions; a "Not now"
  leaves the commit made and nothing pushed; **Amend the last commit** changes the last commit instead
  (its message, and whatever is staged, if anything) - "Only while it is on no remote.", it says under
  its name, and it is off where the branch's upstream has the last commit already. One that cannot be
  made now is in the list, off, with why under its name.
- Under them, in the same menu, two choices that stay ticked while you stay in the project: **Sign off
  (Signed-off-by)** adds a `Signed-off-by` line to every commit you make while it is ticked - the main
  button, **Ctrl+Enter**, **Commit and push**, **Amend the last commit** and ⋯'s **Commit** alike; **Skip the
  repository's commit hooks** commits without them, the same way. Each ticked is said where you commit: the
  main button then reads **✓ Commit N staged · signed off · no hooks** (in its name too), and ⋯'s ways to commit
  say "signed off · no hooks" under their names - so no commit goes without its hooks unseen.
- What you write and tick stays while you stay in the project, with the bar closed too - in a narrow window a
  file's diff closes it, and opened again it shows it all. Going to another project drops it. A commit made
  empties the message - not one you wrote while it was on its way - and keeps the ticks.
- ⋯'s **Undo the last commit** takes the last commit back and keeps its changes staged - only a commit
  that is on no remote, is not a merge and is not the repository's first, and not while a merge, a rebase
  or the like is under way.
- Where git does not know who you are, the bar asks for a name and an e-mail and saves them for this
  repository alone (`git config --local`); until then nothing is committed. ⋯'s **Git identity…** takes
  you to that form.

## Discard, and bring back

**↶** on a file throws away what is not staged of it: a changed or deleted file goes back to what is
staged of it (or to the last commit), a new file is deleted. KOLONİ keeps what was thrown away - the row
moves to **Discarded**, and **Bring back** puts the file back as it was, once. It is brought back only
over what the discard left: if the file was written since, KOLONİ does not write over it and says so.

KOLONİ keeps the newest 200 discards of a project, 64 MB together; older ones go as new ones come.

Some things it does not keep, and asks before discarding - "KOLONİ cannot bring … back once discarded
(too big, a link, a secret, or more at once than it keeps). Discard for good?":

- a file over 1 MB,
- a link, and a file that has another name elsewhere on the disk (a hard link),
- a secret by its name, or one that had a secret's name before it was renamed,
- of one click, what is past 200 files or 64 MB together.

A discard does not run the repository's hooks (a `post-checkout` hook would run at each file); its filters
run, so a file comes back as a checkout would write it. If KOLONİ was stopped in the middle of a discard,
the row is still under **Discarded**: **Bring back** looks at the file first, brings it back where it was
thrown away, and just drops the row where it was not.

**Discard all changes** asks first; a list past 5,000 files goes in pieces, one after another, and what cannot be
kept in any of them is asked about once.

## Stashes

In **⋯**, under **Stash**, **Stash** sets aside what changed (`git stash`): the folder is then as the last
commit has it. **Stash, with new files** takes the new files too. Neither takes anything in
`.koloni/` - KOLONİ's own folder stays as it is, and the bar says what of it was left. While a change
in `.koloni/` is staged, the stash waits: git makes a stash of the whole index, so it would go in -
unstage it first. A stash never leaves your machine.

While there are stashes, the bar lists them under **Stashes** - folded, its count and the newest's words -
newest first, each with what git or you said of it (⋯'s **Apply**, **Pop** and **Drop** are the newest's):

- **Apply** brings it back and keeps it; **Pop** brings it back and drops it once it went on cleanly.
  Where it meets a conflict git says so, the stash is kept, and the files show under **In conflict**;
  a file of yours that stands where a new file of the stash would come back stays as it is, and the
  stash is kept. A pop that went on but could not drop the stash says so: "it is back in the folder,
  but the stash was not dropped".
- A stash that holds anything in `.koloni/` - one made with `git stash` outside KOLONİ - is not
  brought back, by **Apply** or **Pop**: KOLONİ does not write its own folder from a stash. That one
  is yours to apply with git yourself; nothing of it is applied.
- **Drop** asks first: what the stash holds is gone for good.

A stash is brought back or dropped as the commit it is, not by its place in the list - so a list that
moved since you looked cannot make it another one. Stashing and bringing back wait while an agent works
in the project or a finished copy waits for your **Take in**.

## Secrets

A file whose name is a secret's (`.env`, a key; [the security model](../security/model.md)) is listed with
"secret · diff hidden". Its diff is never shown, its bytes are never kept by KOLONİ, and it is not staged
without your word: **Stage all except secrets** leaves it out, and its own **+** asks first - "once
committed, a secret stays in the repository's history". A file that has another name elsewhere on the
disk (a hard link) is asked about the same way, whatever it is called: the other name may be a key. A file
reached through a link out of the project is not staged at all.

## While agents work

Every agent the Orchestrator opens in a chat you write to works on a `koloni/…` branch of its own, in a
worktree; its work waits on a card until it is merged ([Working copies](workspace.md#working-copies)).
To take back work that was merged, revert its commit: ask the Orchestrator, whose git tool's
`revert` does it, or run `git revert` yourself. Where git can hold no branch
(no repository, no commit yet, a detached HEAD, a subfolder, a merge under way) the agent works in the
project itself, and its changes are in your folder as it writes them.

- **Stage** and **unstage** always work: the index is yours.
- **Discard**, **Bring back** and **Undo the last commit** wait while an agent works in the project
  or a finished copy waits for your **Take in**: the bar says who ("Coder is at work"), and the buttons
  are shut.
- **Commit** asks first - "A commit now may take half-done files. Commit anyway?".

## The Orchestrator's git tool

In a project that is a git repository the Orchestrator has one tool, **git**, for the same repository -
one action a call: `status`, `log` (the branch's last commits), `stage`, `unstage`, `commit`, `revert`
(one new commit that takes a commit of the branch's history out again), `branch`
(switch to a branch, or make one
where the project stands - what is not committed comes along), `fetch`, `track` (the branch follows the remote's
branch of its name from then on, where it followed none; nothing is sent), `pull` (the branch's own upstream, or with `from`
[another branch of the remote](#a-pull-request-that-conflicts-with-main)), `push`, `pull_request`
(open one of the branch, once it is pushed, with your own `gh`), `stash` (save, list, apply, pop, drop) and `pr_comments` (one pull request's
reviews and checks, read only, with your own `gh`). Sub-agents do not have it.

It is held as a command is. For each action KOLONİ itself writes the command line it stands for -
`git add -- calc.py`, `git commit -m 'Add halve(x)'`, `git push origin feat/halve` - and that line
goes the way any command goes; once it may run, KOLONİ does it itself, the way the bar does. So:

| Level | What happens |
|---|---|
| **Full auto** | What KOLONİ has no reason to ask about is done; with Full auto's judge on, a `revert` and a stash dropped, unlike a `commit`, go to the judge, which lets them run or refuses them; a push goes on [one key](permissions.md#two-keys-for-a-push), your own words asking for it, as a `git push` command does. |

A filter driver in your git settings (Git LFS, git-crypt, one a `.gitattributes` points at) is a program git runs on your files. Where the attributes name one with a clean or process program for a file the tool stages, the `stage` goes to Full auto's judge, told which filter it would run (no card since 0.2.1); on its fine, it stages with that filter alone. A `commit`, a `revert`, a `stash` set aside and a new `branch` go to the judge, told so, where any file of the index (or a new file, for a stash with them) is named for a driver with a clean, process or smudge program - git may run it as it writes the index; a `revert` is judged so too where a file the commit touches is named for one, and wherever the commit touches a `.gitattributes` or one in the folder is changed, as long as your settings have any such driver. A switch to a branch that is there, a `stash` brought back and a `pull` are judged so where a `.gitattributes` in the folder is changed or new and names a driver for a file (attributes as committed, Git LFS's, ask nothing). Otherwise the tool's `stage` and `unstage` run with every filter off. A push is checked against what the remote itself says it holds (asked once the push may go), not the repository's own record of it: where the remote holds commits not fetched here and the push's commits hold a secret's name, the Orchestrator is told to fetch first; a remote with more than one push address (a push goes to each) is yours to push, in this bar.

**Only its own changes of a file.** Its `stage` with `own` stages only what the Orchestrator wrote in this chat
of each file and leaves the rest - your unfinished block, say - uncommitted in the file, as `git add -p` would if
you picked its lines yourself. KOLONİ builds that itself from its record of the chat's writes (it keeps the text
of the file before and after each): it starts from what is uncommitted now, the lines that differ between git's
copy and the file, tells from the record whose each one is - what changed between two of its writes is yours -,
puts only its own into git's copy and writes that to the index alone (no hook, no filter); the file in your folder
is not touched, and `git diff` shows what stays. What git holds already is no uncommitted line, so who committed
it, when and how does not matter: as many commits of its own in a row as it makes with your lines uncommitted in
the file all the while, a commit of yours in between, half of a change (`git add -p`), an amend, a rebase, a pull.
(Where such a half ends inside a function, among lines equal to others, the other half can read as yours: it is not
staged then, and is among the lines the answer says stay uncommitted.)
Its new function right above your unfinished block and its change to the `module.exports` line right below it are
staged, and your block is left, however many `}` and blank lines repeat around them (before, that was refused:
"lines you wrote there were changed again after you wrote them"). Its answer says what it did and that it is as
KOLONİ's record has the chat's writes: "Staged your own changes in lib/text.js (1 changed part) as KOLONİ's record
has them; the rest stays uncommitted in the file: lines 1-4 (git diff -- lib/text.js shows it). Look at git diff
--cached -- lib/text.js before you commit." - where lines repeat right beside your edits, which lines its change
took is not always certain, so it looks before it commits. Where one of its changes was put among lines equal to it
and more than one reading of it fits - its `}` right after the `}` that ends your block, say -, where it went among
them is KOLONİ's reading, not a fact, and the answer's last sentence says so: "One of your changes stands beside
lines equal to it, so where it was put among them is KOLONİ's reading: look at git diff --cached -- lib/text.js
before you commit." It says the same where only blank lines are in doubt - its function between git's last line and
your note, two blank lines above each -: it stages the function with the blank lines above it, your note stays. A
line whose text only you wrote is never staged. Its line is `git add --patch -- lib/text.js`, ordinary local git:
at Full auto it runs with no card. A file whose change is all its own is staged whole, as a plain
`stage`; a file it never wrote is not staged ("KOLONİ has no record of you changing it in this chat").

Where it cannot be done exactly, nothing of that file is staged and it says why in one sentence:

- the file is staged already (it unstages it first, then stages with `own` again);
- the file was saved while git staged it: what git holds of it is put back as it was ("it changed while it was
  staged: call stage again");
- a change of its own touches a line you changed too, or stands inside your block (its line in your unfinished
  function, under a `}` like the `}` above it);
- where a change of its own goes in git's copy cannot be told: the lines around it repeat beside your edits, so
  it could belong in more than one place (places that differ in blank lines alone are one,
  where the blank lines inside its own text stay as it wrote them);
- which lines a change of its own took out cannot be told: read one way, it takes out lines that are not as git
  holds them - yours, or a run across a line you took out (such a stage once took out git's own `}` too);
- what it would stage adds or takes out lines its writes did not (lines it moved past yours can read as your line
  moved);
- a line it wrote was changed again after, by a save of yours;
- lines it took out stand there again, in a save of yours after it took them out;
- where its lines stand in the file as it is now cannot be told: you saved the file right beside them between or
  after its writes, and the lines there repeat;
- too many of its lines differ from git's copy or repeat - some 600 of them in one stretch, with no line there that
  stands only once - to tell whose is whose;
- the file is not text, a link, in conflict, over 1 MiB or over 4000 lines, or a filter runs on it;
- placing its lines exactly would take too long in a file this repetitive - over 15 seconds, where nearly every
  line repeats (a look at such a file took one and a half minutes before);
- KOLONİ keeps only digests of a write there that git does not hold yet, or a write of its deleted it;
- git cannot give its copy of the file (a clone made without all its files, say);
- a write KOLONİ recorded by watching the folder while a CLI Orchestrator worked, where it is not exactly what the
  CLI said it wrote (a command of its changed the file, or you saved it at the same moment: what KOLONİ saw change
  then can hold your own save too, and such lines are never staged as its own). An edit Claude Code, Codex or
  Copilot reports with its text, and that alone makes the file what KOLONİ finds, is its own like any other;
- its line ends in the folder and in git differ where git keeps them as they are (with `core.autocrlf` on, git
  turns them as it stages: that is done the same way - but a file with a CR that has no LF after it git keeps as it
  is, and it is not staged so).

Then the answer says what is left to do: it looks at the file's diff (a new file it reads whole) and, where all of
it is its own, stages the whole file without `own`; where it is not, it stages a patch of its lines with a command
(`git apply --cached`, which Full auto's judge looks at), or asks you. A native Codex at Full auto is not told of
the patch: its sandbox keeps `.git` closed to its own commands. A file that is staged already, with nothing more to
stage, is said to be so, and the others of the call are staged. Where one call stages one file and refuses another, its answer says which stay
staged and that a patch must hold only the refused file - one that also covers a file staged there does not
apply. A commit of what it staged so is no "staged only in part" one, and KOLONİ's line below says nothing of it -
also where KOLONİ was started again between the two and it wrote nothing more there, or where a command of its
staged exactly what `own` would.

**Your uncommitted work in a file it commits.** The plain `stage` stages whole files. Where a file it stages, or
one in a commit it makes, holds uncommitted changes KOLONİ has no record of the Orchestrator making in this chat -
yours, or yours beside its own lines -, it still does what was asked, and its answer says so: look at the diff
before committing; and, for a file that holds its own lines too, that to commit only those it unstages the file
and stages it again with `own` (a file it never wrote has no lines of its own to stage: only the fact is said).
A file in a commit that is staged only in part - your own work staged before, its edit on
top, say - is said too: "…holds changes in lib/text.js that were staged only in part - KOLONİ cannot tell whose lines
went in". Where a file in a commit holds both the Orchestrator's own changes and changes KOLONİ has no record of
it making, where a commit holds a file the Orchestrator never wrote beside one it did (a `git commit -am` or `git
add -A` that swept your unfinished work in with its own), or where a file is staged only in part, KOLONİ writes it down in a line of its own above the answer, for each such commit
made in it - by the tool or by a `git commit` command -: "The commit 3f2a91c… (Add lastWord) also holds uncommitted changes that were in lib/text.js
and that KOLONİ has no record of the Orchestrator making - if they were yours and not ready, git reset --soft
3f2a91c…~1 takes this commit and any after it back, with no change lost." It stays in sight beside the
answer's folded steps. It names at most the first 20 files of a commit, and never a file over 2 MiB. A record, not a
verdict: it is written also where you asked to commit everything, and where the Orchestrator changed the file again
after the tool's commit. A commit of only files the Orchestrator never wrote - your own changes on a plain "commit my
changes" - gets no line of KOLONİ's, by the tool or by a command: the Orchestrator is told of it at the commit by the
git tool (a `git commit` command's commit has no such word), and the commit is in its answer. A file committed only in
part, or changed again after a commit made by a command, is not looked at; nor is a merge, a revert, a pull or KOLONİ's own merge of an agent's branch. Your own commit made while the answer
runs is looked at as one of the answer's.

`revert` (since 0.2.0, when the Undo buttons went) is `git revert --no-edit <commit>`: one new commit,
as you, that takes the commit's changes out - with none of your hooks, no signing and no merge driver.
It is refused, saying why, for a commit that is not in the branch's history (or a merge commit),
while something is staged, while a merge, a rebase or a revert is under way, where you have
uncommitted changes in a file the commit touches, and where something of yours that git does not track
stands where the revert would write - a file (new or ignored) at a path it brings back, or a file, a link
or a junction where it needs a folder. KOLONİ looks just before git runs. Where the
commit does not revert cleanly, KOLONİ takes its own revert back at once (`git revert --abort`) and the
Orchestrator is told "does not revert cleanly: form.py"; nothing is left half done (should the abort
itself fail, it says the revert is still under way, for you to end with `git revert --abort`).

### A pull request that conflicts with main { #a-pull-request-that-conflicts-with-main }

`pull` with `from` merges another branch of the remote into the branch the project is on, as
`git pull --no-rebase origin main` does: the way to settle a pull request that conflicts with its base. The remote is
`origin`, or the first one where none is called so. Nothing is sent: the push after it is asked about as any push.
It works for every CLI and API model - for a native Codex too, whose sandbox keeps `.git` closed to its own commands.

- **No conflict**: the merge is committed as you, with your hooks, as any `pull` runs them.
- **A conflict**: it stays in the files with git's marks. The Orchestrator is told which files, settles them, stages
  them and commits; that commit ends the merge. `status` says that a merge is under way until then.
- **Uncommitted changes in a file the merge would write**, or anything staged where a merge commit is needed: git
  begins no merge and says which files. Nothing of yours is touched or set aside.
- **Giving it up**: `pull` with `abort` is `git merge --abort`. The branch and its files are as before the merge; what
  was settled so far is gone - of a merge you began yourself in a terminal too. With Full auto's judge on, the judge
  looks at it first, as at every `pull`. Git refuses it where a file the merge brought was changed since and is not staged.

It is refused, saying why, while another merge, a rebase or the like is under way, where the project is on no branch,
where git does not know who commits, and for a name that is no branch's.

`status`, `log`, `stash list` and `pr_comments` only read and are never asked about (what a commit
says of itself is its author's words: the Orchestrator is told so where it reads like an instruction). Each action shows in the chat as a
command does, with what git said - each secret KOLONİ knows masked. A branch the tool switched the
project to is said when the answer ends - "… switched the project to branch feat/halve during this answer
(it was on main)." - and its call is the report: "Not reported." follows only a switch made past the
tool, by a command (`git switch` in a shell) that no agent reported. What KOLONİ did itself is on its
record and never "Not reported" nor "said, not seen in git": the worktree it opens for an agent's work is
not said, and a branch an agent reported that KOLONİ merged during the answer (`take_in`, or your
**Merge**) - so it is gone when the answer ends - is "Coder said branch koloni/coder-3f2a91: seen: merged
(1a2b3c4d5e6f).". What a commit's hooks, a pull or a
push run is given the environment a command gets: none of the secret variables you did not pass - but
a fetch, a pull and a push keep what they sign in with (an ssh agent's socket, an askpass program); a
token in the environment is not theirs, and where a sign-in fails for it the Orchestrator is told you
push yourself, here in the bar. A pull request is opened with your whole environment: `gh` runs no
program of the repository's. With a
web tool switched off on the Tools page, `fetch`, `pull`, `push` and `pull_request` are not run ("Not run: web access
is off on the Tools page …"), as a command that reaches the internet is not. What an action writes stays, a file that steers
agents too (a pull that brings a `.claude/settings.json`): `git status` and the commit show it.

Its `stash` runs none of your repository's hooks - `save`, `apply`, `pop` and `drop` alike (a drop
writes a ref: a `reference-transaction` hook would run) - and never sets aside or brings back anything
in `.koloni/`. Your repository's `filter` programs (clean and smudge) and merge drivers do run, as at
its `stage`. As the bar's, it does not set aside or bring back while another agent works in the
project, one of the Orchestrator's own too, or while a finished copy waits for your **Take in** - and it says so before the judge is asked. The
Orchestrator is told who is at work, that its work is in the project's folder, and to try the stash
once that agent has finished or to stop it first. A `drop` is done all the same: it takes no file out
of the folder.

The tool works on the project's own repository. In work done in a copy - a To-do
task on its branch, say - it is not available: that work reaches the
project by your **Take in**.

A file named like a secret (`.env`, `credentials.py`) is staged and committed by it as asked, as in a
Claude Code session: its answer names such files ("These are named like secrets: .env - add them to
.gitignore, or commit them knowingly and name them to the user in your answer."), and a commit that
holds one says so once. "Commit everything" is enough for it: the judge is told that a commit stays on
this machine; what leaves it is the push's question below, whose judge is shown each file named like a
secret the push sends.

What no level and no word of yours opens for the tool:

- A file that is a hard link is not staged by it (its other name may be a key anywhere): it is left out
  and the Orchestrator is told you stage that yourself, here in the bar.
- At Full auto its push and its pull request go on [one key](permissions.md#two-keys-for-a-push)
  (0.2.1, no card): a sentence of yours in this chat that asks for this very push, as the judge model
  reads your words - a push to `main`, `master` or the remote's default branch, or to another remote,
  only where your sentence names it. Its no refuses it and the Orchestrator is told why; where the judge
  cannot look, an ordinary push of the branch goes on the Orchestrator's own reading, said on its row -
  a push to main or another remote does not go then. A push to a branch of another
  name there (an upstream that is not the branch's own name) is refused: push it yourself. Dropping a
  stash goes to Full auto's judge, as a command that throws work away does.
- Nothing is forced, and a branch that tracks none on a remote goes up only when the Orchestrator asks to
  publish it (where the remote has a branch of its name already, the Orchestrator is told so). Published at Full auto, KOLONİ's own git sends the commit looked at, and git sets no
  upstream for a commit: KOLONİ sets it once the push went, as `git push -u` would, and tells the
  Orchestrator "KOLONİ set feature/x to track origin/feature/x, as -u asks." (before, none was set, and a model said it was). After a push that sent files
  named like secrets it is told their names, and to name them to you. A push sends nothing where the branch, its commits or its target changed meanwhile, and
  a branch whose name could be taken for another, or a remote whose name is not plain ASCII, is yours to push
  ([which names](permissions.md#two-keys-for-a-push)).
- In work done in a copy of the project (a To-do task's, say) the tool
  does nothing to your repository: "git is not available in a turn that works in a copy …".
- A pull request is opened only of a branch that is on the remote as it stands here: the push is its
  own action. Its line is `gh pr create --head … --base … --title=…` and, where there is a description,
  `--body=(N characters, not shown here)`; its title and description, as they are sent, are shown under
  its row and kept on record. Title and description go out with each secret KOLONİ knows masked; the
  Orchestrator is told to write no `@name` and no closing word unless you asked for it.

The commit is yours all the same - your name and e-mail, your hooks - as when you press **Commit**.

### Ask the Orchestrator, from the bar

**Ask Orchestrator**, in the bar's head, offers what fits how the repository stands (it is not there while
nothing does): **Write the commit message** (something is staged - also **✎** at the message box's right), **Split into small commits** (more than one file changed),
**Review before I push** (commits are ahead, or the branch is on no remote yet) and **Resolve the
conflict** (a merge or rebase is stuck). Each writes a sentence into the message box of the open chat,
after what you typed there. Nothing is sent until you send it - change the words first if you like -
and what the Orchestrator then does with its git tool goes by your level, as above.

## Where it stops

- No tags, merges, rebases of your own, a graph of the branches HEAD does not hold, or a commit's own
  diff in the bar or in the Orchestrator's tool
  yet, no deleting or renaming of a branch, no local branch made from a remote's, and no force push.
  The rest is done with git itself.
- Beside the open bar the [Workspace](workspace.md) is narrow - but for a file's diff the bar opens, which
  opens wide - and a narrow Workspace folds its file tree behind **Show files** - also the line that says
  which branch **Look** shows. Close the bar, or press **Show files**.
- A whole folder is not staged or discarded in one click: the bar works on the files git lists.
- Fetch, Pull and Push speak `https`, `ssh` and to a folder on this machine. A transport your own git
  settings add (`persistent-https`, a `codecommit::` helper and the like) is not used from here.
- A Stop while the Orchestrator's fetch, pull or push is under way does not cut git short: it runs to
  its end.
- A file in conflict has no diff.
- A request that does not come from KOLONİ's own page - a command an agent runs against the app's
  address, another site in your browser - stages, commits and discards nothing.
