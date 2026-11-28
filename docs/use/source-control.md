# Source Control

**Source Control** is your project's own git repository in a bar at the right of the page, as an editor has
it: what changed, each file's diff, stage, commit, discard. Open it with the button beside the branch in the
top bar (`⑂ main · 3 changed`); it stays open as you move between pages, and is remembered on this machine.
The button is only there where the project's folder is the top folder of a git repository.

Everything in the bar is your own click on your own repository. Nothing in it is an agent's doing, and
nothing leaves your machine: this version does not fetch, pull or push from the bar.

![The Source Control bar: the branch, the message box, the changed files with their letters and one file's diff](../images/source-control.png)

## What it shows

- **The branch**, and how far it is from its upstream as git knows here: `↑2 ↓0 · origin/main`. Nothing is
  fetched to say it. A branch with no upstream says "not on a remote yet"; a HEAD on no branch says
  "no branch (detached)".
- **Staged changes**: what the next commit holds.
- **Changes**: what is not staged - changed, deleted and new files together.
- **In conflict**: files a merge or rebase could not join. Resolve the file in your editor, then
  **Mark as resolved** (the `+` on its row) stages it.
- **Discarded**: what you threw away from the bar and can still bring back.

Each file has one letter: **M** modified, **A** added, **D** deleted, **R** renamed (with the name it had),
**U** new and not in git yet, **!** in conflict. A file that is staged and then changed again is in both
lists. Agents' scratch files and KOLONİ's own files under `.koloni/` are not listed.

Click a file's name to see its diff under it: in **Staged changes** what the commit would change, in
**Changes** what is not staged yet. A diff over 256 KB, or of a file that is not text, says so instead.

The bar reads git again when you open it, after each click, when a turn ends, and when you come back to
the page; **↻** reads it now.

## Stage and commit

- **+** on a file stages it, **−** takes it out again. **Stage all except secrets** (the `+` on the
  **Changes** line) and **Unstage all** do the whole list.
- Write a message and press **Commit N staged**. The commit is yours: your name and e-mail, your
  repository's hooks.
- Under **More**: **Sign off** adds a `Signed-off-by` line; **Amend the last commit** changes the last
  commit instead (its message, and whatever is staged) - only while that commit is on no remote;
  **Skip the repository's commit hooks** commits without them, this once; **Undo last commit** takes the
  last commit back and keeps its changes staged - only a commit that is on no remote, is not a merge and
  is not the repository's first, and not while a merge, a rebase or the like is under way.
- Where git does not know who you are, the bar asks for a name and an e-mail and saves them for this
  repository alone (`git config --local`); until then nothing is committed.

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

**Discard all changes** asks first.

## Secrets

A file whose name is a secret's (`.env`, a key; [the security model](../security/model.md)) is listed with
"secret · diff hidden". Its diff is never shown, its bytes are never kept by KOLONİ, and it is not staged
without your word: **Stage all except secrets** leaves it out, and its own **+** asks first - "once
committed, a secret stays in the repository's history". A file that has another name elsewhere on the
disk (a hard link) is asked about the same way, whatever it is called: the other name may be a key. A file
reached through a link out of the project is not staged at all.

## While agents work

- **Stage** and **unstage** always work: the index is yours.
- **Discard**, **Bring back** and **Undo last commit** wait while an agent works in a turn of the project
  or a finished copy waits for your **Take in**: the bar says who ("Coder is at work"), and the buttons
  are shut.
- **Commit** asks first - "A commit now may take half-done files. Commit anyway?".

## Where it stops

- No fetch, pull, push, branches, stashes, tags or history in the bar yet. The branch is switched from the
  top bar's git map ([Where the work is](workspace.md)); the rest is done with git itself.
- A whole folder is not staged or discarded in one click: the bar works on the files git lists.
- A file in conflict has no diff in the bar.
- A request that does not come from KOLONİ's own page - a command an agent runs against the app's
  address, another site in your browser - stages, commits and discards nothing.
