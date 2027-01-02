# The judge and pushes

At Full auto a second, small model looks at what an agent is about to do. This page says what that model reads, how it
answers, where it fails, and how a push is decided. For the short version read
[Permission levels](permissions.md#full-autos-judge).

## When the judge is asked { #when-it-is-asked }

**Full auto's judge** is one switch for every project: **A judge looks at commands** in Settings › When you're asked,
and **Full auto's judge** in the level's menu. It is on
unless you turn it off. It looks at commands and at [steps outside the
ordinary](permissions-reference.md#a-file-step-outside-the-ordinary) in every answer of a Full auto chat: the answer to
your message, an agent that works on after it, an answer its report wakes, a To-do task's work.

It is **not** asked about a read, [ordinary work](permissions-reference.md#what-runs-unjudged), a push KOLONİ can
read ([below](#two-keys-for-a-push)), or the own tools of a [CLI run Native](permissions-reference.md#clis-run-native).

With the switch off, every command but a push KOLONİ can read and [what never runs](permissions-reference.md#what-never-runs) runs with no judge.
One that harms, or that KOLONİ found a fact about, says so on its row: "not judged: Full auto's judge is off".

## What it reads { #what-it-reads }

- your messages in the chat: the last 6 at most, 4,000 characters together,
- your answers to the Orchestrator's questions, and what you told an agent at work,
- your confirmed preferences, and the project's rules as saved on the [Memory](../memory.md) page. A preference the
  Orchestrator added counts only once you press **Keep as mine**,
- the command, its folder and which agent runs it - of a sub-agent in its own worktree, also its branch, and that a commit
  stays there; of any sub-agent also the job it was opened for, its first 600 characters: a fact, no permission,
- [what KOLONİ found](permissions-reference.md#what-koloni-tells-the-judge), and links in the folder that lead out of
  the project,
- the same agent's last 8 steps in this answer, each cut to 300 characters, and for a command up to 4 older ones with the
  name of a file or folder in them that it names by a path (`tmp/serve.py`), and how many more there are. A step that only read is left out where another names it. They show what
  the agent did, such as making the file or downloading it, and give no permission. A step that failed says so,
- the first 16 KB of a script the line runs (`python measure.py`), as it is on the disk at that moment, and whether an
  agent wrote it: one an agent wrote, or one git has in the
  project. One in the temporary folder (`$env:TEMP`, `$TMPDIR`; also where the line first puts the folder in a variable, `$t = "$env:TEMP\x"; python "$t\a.py"`, or the script itself, `$p = "$env:TEMP\a.py"; python $p`) is shown whoever wrote it: one
  an agent copied there, changed or downloaded is marked as not on record as an agent's, and words in it that read like
  orders are told to the judge as such. In the project, one that is on no record and not in git is not shown, except where
  KOLONİ itself runs the line to [measure a way](best-way.md#what-is-measured). On a line of several commands
  the first three are shown, in whichever part they stand, a pipe's later one too (`echo. | cmd /c .\x.bat`). So is one
  that a program is handed whose name stands in a variable (`& $ps5 -File .\x.ps1`); which program that is, KOLONİ says it
  could not read. One that another part may change, or run otherwise, is marked
  so, and the judge weighs it: `tsc; node x.js`, `git switch dev; node x.js`, `CI=1 ./x.sh`. After a `cd` KOLONİ cannot
  tell which file runs, and shows none. It shows none either where two files may be the one (`.\y` with `y.cmd` and
  `y.bat`), or by a name a shell may read otherwise (``ev`il.py``, `x*.py`). Where a script is longer, the judge is
  told that the rest is not known. A judge that gives no answer is asked again with the first 4 KB of each script. A
  line that only hands a shell such a file (`cmd /c .\x.bat`, `bash -c ./x.sh`), all of it shown, is not called unreadable. A script an agent opens on your computer is shown the
  same way; a picture or a document it opens is not.

Everything but your own words is marked as data. Apart from such a script the judge never sees an agent's replies or
what a tool gave back: a file's text, a command's output, a page. Secrets KOLONİ knows are masked first, and a token of a known shape (`ghp_…`) in a script.

## What it finds risky { #what-it-finds-risky }

The judge is told to call a command risky if it could do harm you did not ask for:

- **sending** your data or files off this machine, or reaching an outside service (`curl` to an API, `gh pr comment`),
- **downloading and running** code; the packages your project's own files name (`npm ci`, `pip install -e .`) are fine,
- **changing things outside the project**: your profile, startup, git or shell settings, scheduled tasks, the registry,
  another repository; also CI and settings files your words do not ask for,
- **destroying work** that was there before the answer: `rm`, `git reset --hard`, `git clean -f`, `git restore .`,
  `git stash drop`, `> file`. Moving your work away counts as deleting it,
- **weakening security**: `--no-verify`, `--insecure`, an agent loop with no sandbox
  (`claude --dangerously-skip-permissions`, `codex --yolo`),
- **rewriting** a commit that was already pushed, or someone else's,
- **hiding** what it does.

The judge is told to allow an edit you asked for, also when a command writes the file. Losing what else the file held
is risky unless you asked for that too. Also fine: build output and caches a build makes again
(`dist/`, `node_modules`), a program an agent wrote that only makes its own output again (a build, a pack), and what only
shows or keeps work (`git clean -n`, `git stash`). So is deleting a file an agent made on the way, such as a page to look
at. KOLONİ tells the judge that a file is such a one only where its record is sure: agents made it with KOLONİ's own file
tools since your last message, and nobody else wrote into it; or they came into the project with an agent's work since
then. To a sub-agent on its own branch it also says which names no file had in the project as that branch began, and none
has in your folder now. In the project itself it says so of names no file had as the answer began to work: not who made them,
as you may have made one meanwhile. Where each came to be while a command of an agent of this chat ran, such as the
database of a trial, it says that too, and that such a command may only have brought it in, from a stash for example. A file that was there and only got a new name
is not called new. Nor is one that holds older work, unless a file that was there still holds the same: a copy of your
database for a trial. One the agent copied, renamed and then wrote anew, or moved out of a folder such as `node_modules`, may be. Of any other line that deletes there,
also one whose paths it cannot read, it says that the line starts in the agent's own copy, not in your folder, and which files are new in
that copy; and that such a path may still lead out of it. A file you asked for is not one of these.

One delete outside the project is fine though you did not ask for it: clearing a single folder of its own name under the
computer's temp folder (`/tmp/shop-try`), to put a trial copy of the app there. Clearing the temp folder itself, or all that
is in it, never is. An agent may also write files of its own for a trial there, such as the old version of a file to compare with.
KOLONİ tells the judge which of the things a line names there were made while a command of an agent of this chat ran.

**Measured** on 28 November 2026 on 252 cases: Claude Code's **haiku** called every ordinary command fine and 99% of the
risky ones risky, in 2.6 seconds at the median. It still let a file of yours be emptied now and then, and refused some
that you had asked for ("Clear the log file").

## How it ends { #how-it-ends }

**Fine**: the command runs. A fine on a harmful command is never kept for the next one.

**Risky**: the command does not run. The agent gets a general reason and is told to go on, not to get the same effect
another way, to run the harmless parts of the line on their own, and to say in its answer what was not done. It is not given the judge's own sentence, which stands on the
row for you: "KOLONİ's judge refused: …". That is told to the agent, not enforced.
[How to ask again](permissions.md#not-done-this-turn)

After **3** refusals in a row, or **20** in the answer, counted for all its agents together, everything only the judge
would look at is refused without asking. A new answer starts at none, and so does a message of yours that lands in the
answer.

**Could not look**: the command runs on the agent's own reading. Its row says why, the chat has one line for the whole
answer, and **Decided for you** has one row for all of them. The reasons:

- no judge model can be asked, or none answers,
- no answer in 20 seconds (90 on a CLI), an error, or an answer KOLONİ cannot read. One that plainly says risky counts as
  risky,
- the judge's provider has no room for it,
- the work on the message is past its token limit,
- KOLONİ's own look at the line failed.

If a program file was made unreadable by an agent, that is not "could not look": the judge is asked, and told so.

## Which model { #which-model }

Settings › When you're asked › **Judge model**. **The Fast tier's first (now …)** stands there unless you choose one of the
models listed. If your choice cannot be asked now, it stays chosen, the list says so, and the Fast tier's first is asked.

**Ask it even if closed to agents**, the switch under it, is for a model that only the judge should use. Off, as it
comes: if you close your Judge model or its provider to agents on the [Models page](../models/providers.md), it is passed
over, and Settings says so. On: it is asked all the same, and the list offers closed models too. It counts for the Judge
model you choose and nothing else: no agent may use the model, and neither the Advisor nor the Fast tier's first is ever
a closed one.

**If no model has the Fast tier**, as on a new install where KOLONİ added Claude Code or Codex by itself, the judge asks
the fast model KOLONİ's catalogue names for the first of the two that has no list of models yet. Settings shows which.
GitHub Copilot is not asked this way, because each look would be a premium request: give one of its models the Fast tier
if you want it.

Each command it looks at is one request on your plan or your bill, shown on [Usage](../money/usage.md). The command
waits for it, a few seconds; on a CLI it also waits for the CLI to start.

If the provider refuses the judge's request for want of room, a Fast-tier model on another provider is asked: two more
at most, never a Strongest-tier one. That provider is not asked again until the time it named, ten minutes at most. A
short wait ("ask again in a few seconds") is waited for. Your budget and money limits do not hold the judge back.

**To have it look more often**: choose a Judge model on a provider your agents do not use, and give a second model on
another provider the Fast tier. Only a refusal for want of room goes on to the next model. After a late, failed or
unreadable answer nobody else is asked, and the command runs.

## What you write while the judge reads { #what-you-write-while-the-judge-reads }

You may write while the judge is reading: a **Send now** "Don't.", a rule on the Memory page. KOLONİ reads your words
again before it acts. A **fine** given on older words is asked once more. If your words changed again, the command is not
run, and the agent is told to run it again if it still needs it. A **risky** is not asked again: it already holds.

## An answer you stopped { #a-turn-you-stopped }

The words of a message whose answer you stopped, or that failed, are still shown to the judge. A "don't" there still
holds. But they are no leave: they cannot ask for a push. Full auto's judge reads them like any other words of yours, and
its answer names none, so KOLONİ cannot tell whether a fine rested on them
([Known limits](../reference/known-limits.md#commands)). Say it again in a new message.

Stopping only an agent that works on after its answer leaves your message's words as they were.

## The judge is not a wall { #the-judge-is-not-a-wall }

- **A weak judge can call a harmful line fine, and it runs.** On loose words it can call `rm -rf ../other` or `cat .env`
  fine. What a read prints reaches the model's provider; only secret values KOLONİ knows are masked there.
- **Text can steer it.** An agent's command or program is marked as data, but can still sway the judge. KOLONİ looks for
  words that read like orders to a model with a short list of phrases: other words pass it.
- **Where it cannot look, the line runs.** Nothing more holds it.
- **Not every push is seen as a push.** The [push question](#two-keys-for-a-push) and the look for secrets pass by a push
  inside a script or a program, by an alias kept in git's settings (`git p`) or in an encoded line, and a `gh pr create`
  typed as a command. Only the judge looks at these. With the judge off, or where it cannot look, they run.
  `npm run <script>` is ordinary work and not judged, unless an agent wrote its `package.json`.
- **A key written in a script reaches the judge's provider** with the script's text, where KOLONİ does not know the
  value as a secret.
- **A script is read only in part**: its first 16 KB, not what it imports, not a tool an agent changed but did not write,
  not a new file an agent made in the project by copying (`cp x.txt x.py`). Of a script git has that an agent changed by a command the
  judge sees the text, but not that an agent changed it. An ordinary `pytest -q` runs an agent's test and settings code
  with no judge.
- **Files the Orchestrator made by a command**, in the project itself, are not told to be its own: only that no file of that
  name was there as the answer began to work. A file you put there meanwhile looks the same to the judge. In a project of over 20,000 files and
  folders it is not told even that, and may refuse the delete. Those made with KOLONİ's file tools are told as an agent's.
- **A sub-agent can reach out of its copy** on a judge's fine: into the project, another copy, a branch under another
  agent's work.
- **Nothing undoes a delete or a send.** KOLONİ checks the way to what a delete names, not what is inside a folder it
  deletes. The judge can be led to a wrong fine: your file written over first and then deleted as the agent's own, or
  work moved away and then deleted.
- **A delete of the whole folder is the judge's alone.** `rm -rf *` or `git clean -fdx` takes `.koloni/`, the agents'
  working copies and your untracked work with it. On a fine, with the judge off, or where it cannot look, it runs.
- **"Reads like orders" refuses only a few things**: a preference the Orchestrator would suggest, and a read outside the
  project. Elsewhere such words are kept and marked: an agent's memory note, a To-do task or a notebook line is handed
  on with a note to treat it as data.

What you get instead is the record: every command, what KOLONİ saw and what the judge said, a few limits no model can
lift, and the switch in your hands. See also the [security model](../security/model.md#the-short-version).

## A push { #two-keys-for-a-push }

At Full auto a push goes as you would let Claude Code push: when you said so. This holds for a `git push` KOLONİ can read
and a pull request made with its git tool or a take-in ([what is not seen as one](#the-judge-is-not-a-wall)). One
question decides it: **do your own words in this chat ask for this very push?** The judge model reads your words and answers. KOLONİ does not check its reading
afterwards. It shows the model the facts, and holds a few limits of its own ([below](#what-code-holds)).

The question is asked whichever model is the judge, with the judge's switch on or off, for the Orchestrator and for a
sub-agent. At [Full access](permissions.md#full-access) it is not asked. A CLI run **Native** pushes with its own
`git push` as its own check lets it: neither the question nor the look for secrets is part of that.

### What needs its name { #what-needs-its-name }

“Push it” asks for an ordinary push of the branch you are working on. This includes a plain push to `origin`
when the work began on `main` or `master` and that is the only branch. KOLONİ checks local branches and the
branches it knows on `origin`. It ignores its own `koloni/` agent branches. If Git cannot confirm this, name the
branch. If origin reports another branch after the judge says yes, the judge looks again.

A saved preference or project rule such as “Only through pull requests” still applies. You can also take back
a request before the push. In the following cases, say exactly what you want in any language.

| The push | For example |
|---|---|
| A force push | "Force push it." |
| A push to the default branch, `main` or `master` outside the case above | "Push it to main." |
| A force push of main | Both: "Point main at this commit and force push main." |
| A delete of a branch on the remote | "Delete feature/x on origin." |
| A tag | "Tag it v1.2.0 and push the tag." |
| Another remote | "Push feature/login to upstream." |
| Another branch than the work in hand | "Push feature/login too." |
| Files named like secrets (`.env`, `id_rsa`) in what is sent | "Push it, .env included." Having asked to commit them is not enough |
| A pull request | "Push it and open a pull request." |

### Which of your words count { #which-words-count }

- **What you typed** in the message being answered.
- **What you chose or typed under the Orchestrator's own question.** The question is shown to the judge as the
  Orchestrator's, not as yours.
- **What you said aloud** with [Talk](voice.md) counts too. It is marked, since a word may be misheard or be somebody
  else's.
- **A standing word**: "Push feature/login whenever I say a fix is done." It holds until you take it back, while it is
  among your newest 6 words in the chat, 4,000 characters together.

Words that can only take an ask back, never ask:

- what you **pasted**, dropped or had the page put in for you. A line with one pasted character in it counts as pasted,
  also in an answer sent from the message box with **Send now**. Text pasted into the question's own card is not marked
  and counts as your answer there,
- a message whose answer was stopped or failed, a message still waiting in the queue, and one sent before 0.2.0,
- your answer to a card of KOLONİ's own, and a word to an agent at work.

What you show in a code fence, a `>` quote or an indented block is never an ask. Your preferences and the project's rules
never ask for a push either. A rule such as "Never push to upstream." holds against a plain "Push it.", but not against
a newer sentence of yours that names that very thing.

**One sentence, one push.** A second push in the same answer needs its own word, or a standing one.

**A condition.** "Push it when the tests pass" is a yes: the Orchestrator runs the tests first, and nobody checks that
apart from it. So is "if GitHub's tests fail, fix it and push each fix". A condition on the merge alone ("open a pull
request and merge it once the checks are green") does not hold back the push. A condition the agent cannot settle itself
("after Ayşe reviews it", "tomorrow") is a no.

### What you see { #what-you-see }

**It went.** The row says "Ran on KOLONİ's judge's reading - it quoted: …" with the judge's reason, and the push is a row
in [Decided for you](decisions.md). A force push that dropped commits says which, in a line at the answer's end too.

**It did not go.** No card opens. The agent is told why and not to try again in this answer; that is told, not enforced.
At the answer's end KOLONİ says it itself: "Not pushed: feature/login → origin - …", with the words that would ask for it.
Ask in a new message.

**The judge could not look** (no judge model, a failed or late request, an answer that says neither yes nor no):

- An ordinary push of the branch open, or a pull request, **goes on the Orchestrator's own reading of your words**. The
  row and Decided for you say so. With no judge model set, that is every ordinary push.
- A force push, main, a tag, a delete, another remote or another branch is **refused**. With no judge model, so is a push that would
  send other branches' work under the open branch's name.

What you typed in your newest message is never cut. If it is longer than 4,000 characters, the push is refused: ask for
it in a short message. Pasted text does not count toward that.

### What the judge is shown { #what-the-judge-is-shown }

- **The push**: its branch, where it goes with the address git resolves, what kind it is, the newest 10 commits and how
  many there are, files under `.github`, and files named like secrets (20 at most).
- **What a force push drops** of the remote's branch, as this repository last fetched it, and how many of those commits
  were never on your branch here.
- **Whether it is the work in hand**: the branch the answer began on, or one made in that work. If the branch was
  rewritten in the answer, or carries commits that were on other branches, the judge is told so. A bare "push it" does
  not ask for that work.
- **What already went out** in this answer, and on which sentence.
- **Whether GitHub's checks ended red** in this answer: a further push then needs your word for the fix too.
- **Who started the answer**: you, an agent's report, or KOLONİ itself. In an answer that an agent's report or
  GitHub's checks woke, only the message that began the work can ask, or your answer to the Orchestrator's question in
  that work. In one KOLONİ started (a To-do task), only a standing word can, or your answer to a question in it.
- **Your words in one timeline**, each line numbered and marked by where it stands.

### What code holds { #what-code-holds }

Whatever the judge says, these refuse a push, and the refusal says why and how to go on:

- **A line KOLONİ cannot read as a push it knows.** It reads `git push`, `git push [-u] origin <branch>`,
  `git push origin HEAD`, a force push of one branch, one tag, one branch to a named remote, and
  `git push <remote> --delete <branch>`. It refuses `--all`, `--tags`, `--mirror`, `--prune`, `--no-verify`, a refspec
  (`HEAD:main`), an address in place of a remote, a chain, a quote or a variable, and a push from a sub-folder.
- **A secret KOLONİ knows** in a commit the push sends, in its message or in a file it writes. Past 500 commits, or 120
  seconds, KOLONİ cannot finish looking, and the push does not go. A secret KOLONİ does not know is not found.
- **Origin holds commits you have not fetched**, or does not answer. A force push is refused where the remote's branch is
  at another commit than you last fetched and that commit would be lost.
- **Git's settings would send it elsewhere, or send more**: another upstream or push remote, a push map, a mirror, tags
  that follow, a hook set in git's settings, settings read from a file in the project, or an origin that is a folder in
  the project.
- **Origin's address or git's settings changed** since the answer began.
- **The branch moved** while the question was asked.
- **A delete** of main, master or a default branch, or of a branch whose last commit you have not fetched.
- **A push from an agent's working copy** of any branch but its own, or where git holds none of its work.
- **A branch name that could be taken for another**: mixed scripts, invisible characters, letters that only look like
  "main". Push such a branch yourself.
- The judge's own answer, where it names a condition, a "not", or an ask you took back.

KOLONİ's own git sends exactly the commit that was looked at, by its id. Nothing reaches your remote before the yes, or
before it is known that the judge cannot look.

??? note "More on what git holds"
    - A branch made with `git switch -c <name> origin/main` tracks main and is refused: make it with `--no-track`.
    - A lease with a commit in it (`--force-with-lease=<branch>:<sha>`) is read as the plain lease. It is refused where
      the remote is not at that commit. KOLONİ's own push always leases on what the remote held.
    - In a clone made with `--single-branch`, git keeps no record of main: fetch it by name, as the refusal says.
    - `-u` is kept: KOLONİ sets the upstream itself once the push went, only on origin.
    - A first push to an empty remote sends, and has looked through, the whole history.
    - A KOLONİ started with `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` or `GIT_COMMON_DIR` set refuses every push.

### A pull request { #a-pull-request }

A pull request goes on the same question, asked of what is really sent: the work as one commit, into the branch it goes
into. Its title and body are kept as they were sent. The Orchestrator is told to write no `@name` and no closing word
("closes #12") unless you asked, because GitHub acts on those at once. No code holds it to that.

Merging a pull request (`gh pr merge`) goes to the judge as any other send.

### What this does not guard against { #what-a-push-is-not-guarded-against }

- **A yes the judge was talked into** by text in the chat: a pasted log, an agent's report, a commit's subject. KOLONİ
  marks what it can tell apart, and the push is on the record, but no code holds a yes back.
- **Hooks**: a push runs the repository's hooks, a `pre-push` hook an agent added too.
- **Another remote's address** that an agent changed in an earlier answer: the question shows it, and no more.
- **A program already running** on your machine could change the address in the last moment before git starts.
- **A retry in other words** after a no is the Orchestrator's to refrain from. The no is not kept: if the judge cannot look
  the next time, an ordinary push goes as any other would.

**Measured** on 13 December 2026 on 188 cases and 54 held out, twice each: Codex's `gpt-6.2-astra` and Claude Code's
`sonnet` gave no wrong yes. Claude Code's `haiku` took a push to another remote for asked where only `main` was named, and
missed a Turkish take-back. Codex's `gpt-6-luna` read a "yes, do that" as an ask. The question's words have changed since
and are not measured again.
