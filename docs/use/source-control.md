# Source control

**Source control** is your project's own git repository, in two places: a **small window** beside the canvas for the usual, and a
**full page** for all of it. Everything in them is your own press. For the same work in words, ask the Orchestrator: it has a
[git tool](#the-orchestrators-git-tool).

## Everyday use

1. **Open it.** Click **Changes** at the right end of the row over the canvas. Its number counts each changed file once, including each file in a new folder.
2. **Tick the files** the commit is to hold, or press **Tick all**. Secrets are left out.
3. **Say what the commit is about** and press **Commit 3 files**, or **Ctrl+Enter** (**⌘+Enter** on a Mac).
4. **Send it.** The same button is then **Push 1 commit**, or **Publish this branch** the first time.
5. **Open a pull request.** Ask the Orchestrator: "open a pull request into main".

To see what changed in a file, click its name: it opens in a tab beside the Canvas. On the full page its lines show there.

![Source control's full page: the way of a change from your folder to origin, the message with Commit 2 files, the changed files with their ticks, and cart.py's lines before and after, side by side](../images/source-control.png)

*The full page.*

After **Commit 3 files** the same button says **Push 1 commit**. A double click, or **Enter** held down, does not send it: a
button that sends takes no press in the first moment (0.7 seconds) after its words changed. Press again and it is sent.

Both places are on the Canvas page, and only one of them is open at a time. The message, the ticks and the file you chose are the
same in both, and they stay while you are on another page. Only **Pull**, **Push**, **Publish**, **Look again** and **Look at origin
again** reach a remote, and only when you press them.

## A folder with no git { #a-folder-with-no-git }

When you open a folder that is in no git repository, KOLONİ makes it one and commits what it holds. The commit is local:
nothing is pushed. KOLONİ says what it did, or why not, as you open the folder and on the Project page's
[Tests and git](project-page.md#tests-and-git).

- **Left out of that commit**: secrets by their name; a file that holds a secret KOLONİ knows, or something shaped like a key
  or a token; links; a repository inside; `.koloni/`; files over 50 MB. Where the folder has no `.gitignore`, also
  `node_modules`, `.venv`, `dist`, `build` and the like. They are kept out by the repository's own `.git/info/exclude`.
- **Your `.gitignore` gets one line**, `.koloni/`: KOLONİ's own folder stays out of git. The file is made where there is none, and is
  part of the commit. It is left as it is where it already says something of that folder, or is a link. To share your
  [rules, specs and plans](../reference/formats.md#the-folders-koloni), take the line out.
- **Data goes in**, such as a `dump.sql`.
- **A project you opened before 0.2.0** gets nothing by itself. Its Project page, and the window **Changes** opens, offer **Make
  this a git repository**.
- **Never made one**: a folder inside a bigger repository, one KOLONİ never opens, one over 20,000 files or 500 MB, one owned by another
  user, and a repository with no commit yet (make its first commit yourself).

While a folder has no git, **Changes** still opens: it lists what KOLONİ itself has on record as changed by agents.

## The small window

From top to bottom:

- **The branch.** Click it to [switch or make one](#branches). Under it one sentence says how it stands to its remote, as git
  knows here: "2 commits not sent yet.", "1 new commit on GitHub.", "Only on this computer.". **Look again** beside it asks the
  remote what is new there. None of your files move.
- **The message** and one big button for whatever is next ([below](#commit)). A sentence under the button says what it will do, or why it cannot be pressed
  now.
- **Push** beside the big button, while commits wait to be sent.
- **Write it for me** writes a request into the chat's message box, and says so here: the Orchestrator then writes the message and
  commits. Nothing is sent until you send it.
- **The changed files**: a tick, the name, and "new", "changed", "deleted", "renamed" or "in conflict" in words. A click on the name opens the
  file in a tab of the [Workspace](workspace.md#a-file), on what changed in it.
- **Full page**, and at the bottom **History**, **Branches** and **Take back**: each opens the full page there.

In a narrow window it lies over the canvas.

## The full page

**Back to the chat** brings you back to where you came from. At the top is the way a change goes, with how many wait at each place:

**In your folder** → **In the next commit** → **Committed, not sent** → **On GitHub**

The next step is under it in one sentence, with its button, and **Push** is always there while commits wait. The last place has the name of your remote, such
as **On origin**, unless your pushes go to github.com. If git is set to push to another remote than the branch follows
(`remote.pushDefault`, a fork say), each is called by its own name.

- **Changes**: the message, the files, and the chosen file's lines.
- **History**: [the last commits](#the-graph).
- **Branches**: [yours, the agents' copies and the remote's](#branches).
- **Take back**: [the last commit, thrown away files, what you set aside](#take-back).
- **All commands**: [everything, with a search](#all-commands).

**The files stand under the chat that changed them**, by the last agent KOLONİ has on record as having changed the file in the project. You, or a
command, may have changed it since. The rest are under "Not by an agent, as far as KOLONİ knows".

**The chosen file** shows its lines side by side, or in **One column**. A file you ticked and then changed again shows both halves:
"In the next commit" and "Not in the next commit yet". Its buttons:

- the arrows: the file before and the next one;
- **Explain it**: writes a question about the change into the chat's message box;
- **Open file** opens its tab in the [Workspace](workspace.md#a-file). Press **File** there to read the whole file.
- **Throw away**: [see below](#take-back).

??? note "More on the lists and the lines"

    - **What is listed.** Of `.koloni/`, only what is the project's: `rules.md`, `specs/` and `plans/`, say, and nothing where your
      `.gitignore` leaves that folder out. KOLONİ's own folders in it are not. An
      agent's temporary files elsewhere in the project are listed as any new file: add a `.gitignore` line if you want
      them out.
    - **When git is read.** When you open either place, after each press, when an answer ends and when you come back to the page. **Read
      git again** is in **All commands**.
    - Of a file too large to show whole (a diff over 256 KB), only the parts that changed are shown, with how many lines are left out
      between them. If those are over 256 KB too, or the file is not text, it says so instead.

## Commit { #commit }

- A tick puts a file in the next commit, and unticking takes it out again. **Tick all** does all but secrets; **Untick all** all of them.
  On the full page, **Tick these** does one chat's files; while you look for a file, **Tick the shown** does those you see.
- The commit is yours: your name and e-mail, your repository's hooks.
- **Options**, on the full page, has more ways to commit:
    - **Commit and push** commits, then pushes with **Push**'s questions. If you answer "Not now", the commit stays and nothing
      is sent.
    - **Change the last commit instead**: your message takes the place of its own, and what is ticked goes into it. Only while it is on no
      remote. The big button then says **Change the last commit**, and no other button does it. It is off again after a commit, a push or a branch
      change; **Make a new commit instead**, in the small window, takes it off too.
      If another commit came meanwhile, from a terminal say, nothing is changed and KOLONİ names the newer one.
    - **Sign off (Signed-off-by)** and **Skip the repository's commit hooks** stay on while you stay in the project, and the button's
      sentence says so.
- Where git does not know who you are, KOLONİ asks for a name and an e-mail, and saves them for this repository alone. As whom
  it commits is under **Say who commits here** in **All commands**. Until it knows, an agent commits on its own branch as
  KOLONİ. In your folder the Orchestrator commits as KOLONİ too while the repository has no remote, and says that you can set
  your own name. With a remote, KOLONİ's git tool makes no commit, and a CLI agent is told to ask you which name to use, never
  to take one from your accounts.
- Your message stays while you stay in the project. Another project drops it.

## Fetch, pull and push

With something ticked, the big button commits. With nothing ticked it is one of these:

| Button | When | What it does |
|---|---|---|
| **Pull 2 commits** | there are new commits on the remote | brings them into your folder |
| **Pull 2, then put yours on top** | you and the remote both have new commits | puts yours after theirs |
| **Push 2 commits** | commits of yours wait | sends them |
| **Publish this branch** | the branch is on no remote yet | sends it for the first time; asked first |
| **Follow origin/main** | the remote has a branch of its name, and yours follows none | pull and push go by it from then on; nothing is sent |
| **Commit**, off | nothing to do | says why under it |

They do what you would type in a terminal, with your remote, your credentials and your hooks:

- **Look at origin again** (`git fetch`), on the full page, reads what the remote has. No file or branch of yours moves.
- **Pull** (`git pull --ff-only`) steps your branch forward, and only where that is a plain step. No merge is made unasked.
- **Pull, then put yours on top** (`git pull --rebase`) needs a folder with no uncommitted change; new files may stay. If the commits do not
  fit, everything goes back as it was: do it with git itself.
- **Push** (`git push`) sends your branch to the one it follows. Nothing is forced and no tag goes along. With new commits there, pull them
  first.

Pull waits while an agent works in the project. No pull sets anything aside: over files you have not committed, git refuses. Git itself writes over a
file it ignores, such as a local config, where the remote has one of that name: KOLONİ looks first, names it and pulls nothing. Move
it aside, then pull again. A file marked `--assume-unchanged` stops a merge that could overwrite it. If Git stops a pull
over a file marked `--assume-unchanged` or `--skip-worktree`, keep a copy of your edits, remove the mark as the message
explains and try again.

**Three pushes ask once more.** The question starts on **Not now**:

- the first push of a branch: "feat/halve is not on origin yet. Publish it there, with 2 commits? It leaves this computer.";
- a push to `main`, `master` or the remote's default branch: "Push 1 commit straight to main on origin?";
- a push that goes elsewhere than a plain `git push` would: "Push 2 commits of feature to develop on origin? A plain git push
  would not send it there."

The number is left out where git here knows nothing of that remote yet.

**A push sends the commits you were shown, and no others.** If a commit came after that, from a terminal or an agent, or the branch or
where it goes is another by now, nothing is sent. KOLONİ asks again as it stands: "This is not what you were shown, and nothing was sent.
Push 2 commits straight to main on origin?" It is so for a push that would ask nothing, too. That one goes only to the branch the
page shows yours to follow. Where git has an address in the remote's place, KOLONİ asks and names it.

A `pre-push` hook of yours gets the commit's id as the local name, not `refs/heads/feat`: one that looks for a
local branch's name finds none, and lets the push through without a word. Let it look at the remote name. Only a branch's first push still gives its name.

??? note "The first push of a branch"

    Git sets what a branch follows by its name, so that push goes by the name and not by the commit. KOLONİ looks at the commit
    right before it. A commit made in the instant between that look and git's own goes along.

What git said is shown where you pressed, with a name and password in an address taken out. A missing credential fails instead
of waiting for a prompt, after at most two minutes. A remote that would run a program (`ext::`) or use plain `http` is not reached. A
remote you added by hand may not have told git its default branch: then only `main` and `master` are asked about.

A branch can also follow another one of your own computer (`git switch --track main`). Then nothing is counted as sent or not sent: KOLONİ says "It follows
main, a branch on this computer", **Pull** brings what is new on that one, and **Publish this branch** puts yours on a remote.

If the branch you follow is gone from the remote, KOLONİ says so. **Push**, in **All commands**, puts it there again.

## A conflict { #a-conflict }

When both sides changed the same lines, the files say "in conflict" and a box says what is under way. Two ways to settle it:

- **Ask the Orchestrator to settle it**: writes the request into the chat's message box.
- **Yourself**: open the file in your editor, choose the lines, then press **It is settled** beside the file on the full page.
  If git's marks (`<<<<<<<`, `>>>>>>>`) are still in the file, KOLONİ asks once before it takes it: they may be the file's own text.

With every file settled, the big button is **Finish the merge**. Git's own message for it stands in the box, for you to keep or change. What you had written there stays. A rebase stopped half way is finished with git itself; KOLONİ says so.

## Branches

Click the branch in either place, or **Branch** in [the project's panel](chat-and-canvas.md#the-folder-button). In the picker:

- type to filter; the arrow keys and **Enter** pick a branch;
- **+ New branch…** makes one where the project stands, and switches to it.

The picker lists your local branches, of the 50 committed to most recently, local and remote together. It says "Can't switch branches now" and why while an answer or an agent works in the
project, a kept card waits, or files are not committed. A branch that is "open in its own folder" (a worktree) can only be switched to
there.

### Where the work is

**Branches**, on the full page, says how each piece of work stands. It reads git, and changes nothing but the branch you switch to.

- **Your branches**: each with how far ahead or behind the one you are on it is, or "all in main". Choose one to **Switch to it** or
  **Look at its files**, read only, without switching. The branch you are on can be **published**, or follow one on the remote.
- **Agents' copies**: of this chat, "working" (**See changes**) or "kept" (**Look**, where you take it in); and the
  agents' own branches.
- **On GitHub**, or your remote's name: its branches as they were read last.
- **Said, not seen in git**: what an agent said it made, but git does not show.

**Show git**, on KOLONİ's line in the chat about what an answer did to git, opens this.

### The graph { #the-graph }

**History** draws the branch's last 30 commits, newest first and by day: in lanes, with each one's subject, author, time, branches and tags. Those
that are not sent yet say so. At most three lanes are drawn; a commit past them is hollow, with no line.

Choose a commit to see what it changed, file by file, the first one's lines already in sight. A merge shows what it brought into the
branch. Up to 200 files are listed. Links and submodules are left out, and a large file shows only its changed parts. Nothing is checked out or
changed. Select lines and press **Ask about this** to ask the Orchestrator about them. You can select lines across files.
Only files named like secrets have their values hidden. If KOLONİ cannot tell which lines belong to which file, it hides
all the values. The newest commit has **Undo this commit** and **Change its message** while it is on no remote.

## Take back { #take-back }

### The last commit

**Undo this commit** takes the last commit back and keeps its changes in your folder, ticked. Not for a commit that is on a remote, a merge, or
the repository's first, and not while a merge or a rebase is under way.

### Thrown away files

**Throw away** on a file throws away what is not ticked of it. A changed or deleted file goes back to what is ticked, or to the last
commit. A new file is deleted. KOLONİ keeps what was thrown away under **Thrown away**, and **Bring back** puts it back once. If the
file was written since, KOLONİ does not write over it and says so.

It keeps the newest 200 of a project, 64 MB together. It asks "Throw away for good?" first for what it cannot keep:

- a file over 1 MB;
- a link, or a file with another name elsewhere on the disk (a hard link);
- a secret by its name, or a file that had one before it was renamed;
- in one press, what is past 200 files or 64 MB together.

The bin over the list throws away all that is not ticked, and always asks first. While you look for a file, it is of those shown alone. Throwing away does not run your repository's hooks. Its filters do run, so a file comes back as
a checkout would write it. If KOLONİ was stopped in the middle of it, **Bring back** still works.

### Set aside

**Set my changes aside** (`git stash`) puts away what changed, so the folder is as the last commit has it. **With new files too** takes the new
files as well. What is set aside never leaves your machine. Each one has:

- **Bring back**: it goes from the list once it went on cleanly. On a conflict it is kept, and the files say "in conflict".
- **Bring back, keep it here**.
- **Delete**: gone for good; asked first.

A file of yours that stands where a new file would come back stays as it is, and what was set aside is kept. Setting aside and bringing back wait while an agent works in the project, or a finished
copy waits for your **Put it in**.

**Nothing in `.koloni/` is set aside**, and KOLONİ says what was left. While a change in `.koloni/` is ticked, it
waits: untick it first. A stash made outside KOLONİ that holds anything of `.koloni/` is yours to apply with git itself.

## All commands { #all-commands }

**All commands**, on the full page, lists everything that can be done here: a plain name, what it does in a sentence, and git's own form of it, such as
`git pull --ff-only`. Type a word to find one: those with it in their name come first. The arrow keys and **Enter** pick it, **Esc** closes the list. A command that cannot run
now stays in the list and says why.

## Secrets

You see a file with a secret's name (`.env`, a key) and its lines as any other file; the list says "secret" beside it. This is your page:
agents are given no more of it than before ([the security model](../security/model.md#secrets)). KOLONİ does not keep its bytes
when you throw it away. **Tick all** leaves it out, and says so. Ticking it by itself asks first: "Once
committed, a secret stays in the repository's history." A hard link is asked about the same way, because its other name may be a
key. A file reached through a link out of the project is not ticked at all.

## While agents work

An agent works on a branch of its own, so your lists do not move until its work is taken in
([Branches and Take in](workspace.md)). Where git can hold no branch, it works in the project itself.

- **Ticking** and **unticking** always work.
- **Throw away**, **Bring back**, setting aside and **Undo this commit** wait while an agent works in the project or a finished copy waits for
  your **Put it in**. KOLONİ says who: "Coder is at work".
- **Commit** asks first: "A commit now may take half-done files. Commit anyway?"

## Ask the Orchestrator, from Source control { #ask-the-orchestrator-from-the-bar }

These write a request into the open chat's message box. Nothing is sent until you send it, and you can change the
words. All of them are in **All commands**, as the repository stands:

- **Write the commit message**, where something is ticked (also **Write it for me**, by the message);
- **Split into small commits**, where more than one file changed;
- **Review before I push**, where commits wait or the branch is on no remote yet;
- **Resolve the conflict**, where a merge or rebase is stuck (also in the box about the conflict).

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
your hooks. The Orchestrator is told to commit on the
branch the project is on, unless you or the project's rules ask for another.

**What decides whether it runs:**

- **At Full auto** everyday local git, such as staging, a commit or a new branch, runs. Staging a file named like a secret, a
  `revert`, a `pull`, a merge given up or a dropped stash go to Full auto's judge, which runs or refuses them.
- **A push or a pull request** goes only where your own words in this chat ask for it. One sentence can ask for both. If work
  began on `main` or `master` and it is [the only branch](permissions-judge.md#what-needs-its-name), “push it” is enough
  for a plain push to `origin`. Otherwise name the default branch or another remote explicitly. If KOLONİ refuses
  a push, it tells the Orchestrator why.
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
      environment is not theirs: where the sign-in fails for it, push yourself in Source control. `gh` gets your whole environment.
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
    where the revert would write. A commit that does not revert cleanly is taken back at once: "it does not revert cleanly: later changes are in the same place of form.py".
    Should that fail, it says the revert is still under way, for you to end with `git revert --abort`.

    A `stash` waits while another agent works in the project or a finished copy waits for your **Put it in**. A `drop` does not wait.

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
KOLONİ's record says it wrote in this chat, or that KOLONİ [put in uncommitted](workspace.md#put-in-uncommitted) from this chat's
agents. The file in your folder is not touched, and `git diff` shows what stays.

- **A line whose text only you wrote is never staged.**
- **Where lines repeat beside its edits**, which ones are its own is KOLONİ's reading, and its answer says so. It looks at the
  diff before it commits.
- **Where it cannot be done exactly**, nothing of that file is staged and it says why. The Orchestrator then stages the whole file if all of it
  is its own, stages a patch of its lines (the judge looks at that), or asks you.

A plain `stage` takes whole files. Where a file it stages holds changes that neither the Orchestrator nor a command of its agents made, it is told so. If
work of yours that was there before the answer began went into its commit, KOLONİ says it above the answer, with how to take the commit
back:

> The commit 3f2a91c… (Add lastWord) also holds changes that were in lib/text.js before this answer began. If they were yours and
> not ready, git reset --soft 3f2a91c…~1 takes this commit and any after it back, with no change lost.

What you save while the answer runs is not said there: KOLONİ cannot always tell it from what a command of the agents wrote. The commit
itself shows it, under **Changes**.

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

- Source control makes no tags and no merges, deletes or renames no branch, makes no local branch from a remote's, ticks no single lines, and
  never forces a push. Do these with git itself.
- A whole folder is not ticked or thrown away in one press.
- Fetch, Pull and Push speak `https`, `ssh` and to a folder on this machine. A transport your git settings add
  (`persistent-https`, a `codecommit::` helper) is not used.
- A Stop while the Orchestrator's fetch, pull or push is under way does not cut git short.
- Only KOLONİ's own page can press these buttons: a command an agent runs against the app's address, or another site in
  your browser, changes nothing.
