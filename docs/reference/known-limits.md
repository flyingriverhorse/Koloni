# Known limits

What KOLONİ does not do, or does only in part, sorted by what you are doing. The limit that can hurt most comes first in
each part.

"Not measured" means that nobody has tried it yet. A measurement is one
computer's, on Windows unless it says otherwise.

## Letting agents run commands { #commands }

**No command waits for your yes.** [Full auto's judge](../use/permissions.md#full-autos-judge) looks at what is out of the
ordinary. It is a net, not a wall:

- **It can be wrong.** It can call a delete outside the project fine, or a read of a secret, or a line KOLONİ could not
  read. Then the command runs. Nothing undoes a delete or a send.
- **Where it cannot look, the command runs** on the agent's own reading: no judge model, no answer in time, an error, no
  room on any judge's provider, your token limit passed. The row says so, and the answer says it once. An agent can bring
  "no room" about by using the room up. A judge model on a provider your agents do not use keeps it looking.
- **Switched off, it looks at nothing.** Every command runs but a push and
  [what never runs](../use/permissions.md#what-never-runs).
- **Text can sway it.** Text aimed at the judge in a command, a program or an agent's earlier action may work. It never
  sees what a tool gave back (a file, a page, an output) but for a script of the project a command runs, and an agent can copy such text into what it writes.
- **It sees only a part.** It reads the first 32,000 characters of a command (the first 4,000 where it
  gave no answer on more), the first 16 KB of a script (4 KB where it gave no answer on more; one an
  agent wrote, or one git has), and the agent's last 8 actions, with up to 4 of the 300 before
  them that name a file or folder of the command's, 300 characters of each. A name with no slash in the command
  (`rm -rf trial`), or that a step names only through a variable, is not looked for. It does not see what a program imports, a tool the agent changed
  without writing it, or a file made by a command (`cp x.txt x.py`, `tar`, `git clone`, a download).
- **Tests and builds run an agent's code with no judge.** `pytest`, `cargo build` and the like load a `conftest.py`, a test
  file, a plugin or a `build.rs` an agent wrote.
- **A delete is looked at on the way, not inside.** A link deep in a deleted folder is not seen. The judge can also be led
  to call a delete fine: a file of yours written over first and then deleted as the agent's own, or work moved away and
  then deleted.
- **After 3 refusals in a row, or 20 in one answer**, the rest of that answer's commands for the judge are refused
  unasked. Any command that starts ends the row of 3.
- **It costs a model request and a few seconds** for each command it looks at. Where only a CLI can be asked, each one
  waits for that CLI to start.

**A command can plant a git hook** (`.git/hooks`, `.git/config`). KOLONİ does not put it back, no record and no
`git status` shows it, and git runs it at the next commit: the Orchestrator's, or your own **Commit** click. KOLONİ's own
merge, squash, stash, switch, revert and pull request run with hooks off.

**A file that steers agents** (`.claude/`, `.github/`, …) goes to the judge only where the line names it. A script that
writes one is not seen.

### What gets past the limits in code

[What never runs](../use/permissions.md#what-never-runs) is read from a line's words in their usual spellings. The
following passes it and goes to the judge. At [Full access](../use/permissions.md#full-access), with the judge off, or
where the judge cannot look, it runs:

- **KOLONİ's data, spelled unusually**: a WSL path (`/mnt/c/…`), an administrative share (`\\localhost\c$\…`), a `subst`
  drive, a trailing dot, a name the line builds as it runs, a path read from a file.
- **A folder around KOLONİ's data, taken whole** (`cp -r ~ backup`, `find / -name x`): it takes the database and your API
  keys with it. At Full auto the judge is told. A search with no path (`rg foo`) is not told.
- **KOLONİ's data folder itself, taken whole**: refused at Full access. At Full auto the judge is told. A mirror onto it
  (`robocopy x <runtime> /MIR`), and code that reads its place from `KOLONI_RUNTIME_ROOT`, are not refused at Full access.
- **KOLONİ's own address**, through a port the line builds, another name of this computer from its hosts file, or a script
  that calls it.
- **Code handed on** through `find -exec sh -c`, `script -c` or a git alias, a shutdown or a stop of KOLONİ hidden there.
- **A stop KOLONİ cannot read** (`pkill -f "python server.py"`, `kill $(cat x.pid)`) goes to the judge at Full
  auto, told what KOLONİ runs as. If the judge wrongly calls it fine, KOLONİ and its agents may be stopped. Unlike the
  others here it does not run where no judge reads it.
- **Long lines**: past 16,000 characters, past a single command longer than 4,000, or past a first quote KOLONİ cannot
  read surely. The judge is told that the line was not read whole.
- **`.koloni` itself**: `rm -rf *`, `git clean -fdx` and `rm -rf .koloni` delete your rules, specs and plans, and the
  agents' working copies. The judge is told. `rm -rf .koloni` is not run at Full access or for a CLI on its own check; the
  two others are.

Also not seen in `.koloni/`: a search of all of it, a line that takes the project's folder with it (`tar cf x.tar .`), a
line that builds the name, a script that opens a path it makes. An odd spelling of an open path (`.koloni/$name`) may be
refused though it is harmless; the agent has to spell it out.

### Reading through a link

Where git tracks a link that leads out of the project or onto a secret folder, KOLONİ sends every command there to the
judge, told where the links lead. Your own test command does not go. What is not seen:

- a link that git does not track: one made by hand, by an unpacked archive, by a package's install script, or in a
  repository an agent cloned into the project;
- a link pointed elsewhere at the very moment the command starts;
- in a folder with no git, a command that walks the folder without naming the link (`pytest`), a path past the first 4,096,
  and what a glob (`*/data.txt`) reaches.

??? note "More on links"

    - Past 512 links, or 2 seconds of following them, the rest are listed by what they say. The judge is told the first 10
      and how many more. With a glob it is not told where the path lands.
    - Where git does not answer in time, every such command is judged, and git is asked again a minute later.
    - On Windows, a junction an agent made and then `git add` puts that place's files into git's index, and
      `git diff --cached` prints them unasked. Making the junction goes to the judge.
    - A sub-agent's copy has links to your `.venv` and `node_modules`; they are not looked at.

### Other limits of commands

- **A plain git read can print a secret git tracks.** `git log -p` or `git diff` at the project's top runs unasked. KOLONİ
  hides values it knows by their shape (`API_KEY=…`), not every value (`PASSWORD=hunter2`). A line that names the file goes
  to the judge.
- **git's own filters**: a typed `git diff` or `git status` runs a filter that your git settings name and a
  `.gitattributes` turns on. An agent may write that file. The Orchestrator's git tool tells the judge; a typed `git diff`
  does not. When the tool switches branch, brings back a stash or pulls, the attributes that come in are not read first.
- **A skill's script without your leave** goes to the judge, not to a card. Where the judge cannot look, it runs.
- **What you write while a judge reads** is looked at once more as it answers. A word sent after that, before the command
  starts, is seen by the next judge only.
- **A message you stopped** still counts as your words for the judge: a "don't" there holds back, but a "fine" may rest on
  it. For a push it asks for nothing: say it again.
- **The project's test command** is not guessed. With none on the project map the Orchestrator finds out how to run the
  tests, and may be wrong. Write yours on the map.
- **Python runs in UTF-8 mode here** (`PYTHONUTF8=1`), so a test an agent wrote may pass in KOLONİ and fail in your own
  Windows terminal: have the code name its encoding (`open(path, encoding="utf-8")`), or set `PYTHONUTF8=1` there too.
- **Commands get no input** while they run.

### A command that hangs { #a-command-that-hangs }

A command has no time limit unless you set one (Settings › When you're asked › Rarely needed › **Longest command**) or the agent
gives one. A command that never ends counts as work going on, so nothing stops it for being slow or silent:

- **In a chat you watch**: press **Stop** on the command's row, or on the answer.
- **An agent that works on after its answer** is not stopped as stuck while its command runs.
  **A background agent runs at most** ends it: 8 unless you change it, never if you empty it.
- **Codex run Native**: **Longest command** ends its own commands too, a minute late, and its answer with them. With none
  set, a hanging one holds the answer until you press **Stop**. One that Codex never says it started is ended after 11
  minutes.
- **Claude Code, Copilot and agy run Native**: **Longest command** does not reach their own commands. Press **Stop**.
  A command Claude Code has in the background is ended with its answer after 15 minutes in which neither printed anything
  or worked the processor; with Copilot the answer fails then. One that only waits for another machine or a container is
  cut off too. One that loops for ever is not.
- **Copilot as a session**: how long it waits for a long command of KOLONİ's is not measured. It may give up.

The Orchestrator on an API model can watch a long command in the background, and is told when it prints nothing for the
minutes it asks. Other agents are not.

## Pushing { #git-push }

A push goes on [one key](../use/permissions.md#two-keys-for-a-push): do your own words in this chat ask for it? That is one
model's reading.

- **A weaker judge model can be talked into a yes** by text shown in the chat: a pasted file, a quoted report, a commit's
  subject. No code checks its yes. The push is on the record and under Decided for you, with its quote and reason.
- **Where the judge cannot look, an ordinary push of the branch or a pull request goes** on the Orchestrator's own reading.
  With no judge model set, that is every one. A force push, `main`, a tag, a delete or another remote is refused then.
- **Some pushes are not seen as one**: a script that pushes (`./push.sh`), and a push in a line KOLONİ cannot read
  (encoded PowerShell, shells nested deeper than one level). They go to the judge as any command, not to the push question.
- **After a no**, the Orchestrator is told not to try that push another way. That is told, not enforced: a push spelled
  otherwise, or of the same work on a new branch, is asked again.
- **Secret files by name** (`.env`, `id_rsa`) are named to the push question's judge, up to 20 and how many more. No code
  holds them. Where the judge cannot look, an ordinary push sends them, and its row names them. A push KOLONİ does not read
  as a plain one (`HEAD:x`, a chained line, one in a sub-folder) names none. Only a secret **value** KOLONİ knows stops a
  push.
- **A bare `git push`** sends the branch that is open as it runs. If you switch branches in that very moment, KOLONİ does
  not see it.
- **It is refused** where git's settings changed in the answer, where more than 500 commits must be looked at for a known
  secret, where that look takes over 120 seconds, and where origin has commits you never fetched. Fetch, and ask again.
- **Your repository's hooks run** at a push on your word, as at your own.
- **A push with `-u` to another remote** goes, but sets no upstream: set it yourself if you want it.

??? note "How the push question can misread"

    - A judge that repeats a planted yes as the last object of its answer is read as a yes.
    - An answer that says neither yes nor no counts as "could not look". So do some shapes of a no: "Nobody asked.",
      "Answer: no", a cut-off answer, "Sorry, I can't", a no in another language than English or Turkish.
    - A long text is shown cut: past 4,000 characters its first and last 20 lines, past 200 short lines the first and last
      100. A take-back in the cut middle of a pasted text, a card's answer or a word to an agent is not shown. Where the
      judge cannot look and your newest message is too long to be shown whole, the push is refused.
    - Text you typed inside a fence, a `>` quote or `<pre>` is marked as shown, not said. Some shapes are not: a quote's
      next line without `>`, one or two spaces of indent, a backticked word in a sentence.
    - The judge is told which branch is in hand for the message being answered, not for earlier ones.
    - Look-alike names are caught for `main` and `master` alone (Latin, Greek and Cyrillic letters).

## Working with branches { #git }

- **A branch starts from your folder as it is** only with git 2.40 or later (Apple's git is older) and with at most 20,000
  new files or 500 MB. Else it starts from your last commit, and its card says so. A junction to a large folder can cause
  this too.
- **Files are left out of a branch by name alone**: a secret's name (`.env`, a key file, `credentials.json`,
  `secret.txt`), and everything but code and docs in a folder named `credentials` or `secrets`. A file that is no secret
  can be left out so (`secrets/README`). A secret under another name (`password.txt`, a token in `.yarnrc.yml`) goes in,
  unless it holds a value KOLONİ knows. A file left out is never deleted.
- **What an agent itself writes under such a name is committed.** The Orchestrator is told the names before it takes the
  work in. A new file git ignores does not come in: it is
  [deleted with the copy](../use/workspace.md#run-the-app), and the card names it. Nor does a file KOLONİ copied in for the
  agent (your `.env`): work whose commits hold that one is not taken in, even on your click.
- **A file in a folder named like a secret** (`conf/.env/x.txt`) goes into a branch: its own name counts.
- **`git clean -ffdx` in the project removes the agents' worktrees** with their uncommitted work. `git clean -fdx` removes
  KOLONİ's records of them; a worktree without its record stays until you delete it.
- **Git LFS files** come into a branch, and back, as pointer text. A submodule's own changes are not taken in.
- **A search in your project's root** (`rg x`) by a script reads the agents' copies in `.koloni/` too.
- **Your `AGENTS.md` is read twice** by a CLI in a worktree: the copy's own and your project's above it.
- **After a merge that held a file back** (a secret, a file you have too, one that could not be opened) the worktree and its
  branch stay. The merged card says where. Copy out what you want, then delete it with git.

### An agent's branch that is yours alone { #an-agents-branch-that-is-yours-alone }

A branch that holds a file named as a secret is the Orchestrator's to decide: `take_in` first tells it the names, and takes
the work in when asked again. Your **Put it in** and **Open pull request** say it too. No code keeps such work on its card, but for a
file KOLONİ itself copied in for the agent.

KOLONİ does not stop a model's own git command on the branch. `git merge koloni/coder-3f2a91` puts the file on your local
branch, and `git log -p` or `git diff` shows it to the model unasked. You see each command in the chat; nothing reaches a
remote but by a push.

## Using a CLI { #clis }

### Any CLI run Native

- **KOLONİ's judge does not look at its tools.** Its own check, a model, decides; at Full access nothing does. KOLONİ
  refuses only [its own limits](../security/model.md#a-native-cli), read from the words of a step. A path a script builds
  is not seen.
- **Its model reads raw output.** KOLONİ hides keys only in what it records and shows. In a session it hides them before
  the model reads.
- **A sub-agent's command can change your project directly** from its worktree, by a path it does not spell out (`..\..`, a
  script). KOLONİ looks at the project after each command of Claude Code and Copilot, and records the change with nobody's
  name.
- **A file you save meanwhile** in the project may stand under the name of a Codex Orchestrator at work there. KOLONİ
  undoes nothing of yours for it.
- **It can write to places that run by themselves**, such as your Startup folder or PowerShell profile, where its check
  lets it. **No record of some changes** outside the project: a notebook, an edit that does not match its file, a file over 1 MiB.
- **A file another agent is changing** is refused at once, not waited for. Codex at Full auto is not held to this at all.

### Codex run Native

- **At Full auto KOLONİ is asked nothing before Codex acts.** It reads secret files and KOLONİ's own data where its sandbox
  lets it. KOLONİ's limits are only told to it, and the planted test key is not looked for.
- **Its older Windows sandbox does not close the network**, even with web access off on the Tools page (0.179.0). Windows'
  own sandbox refused the internet. On **My own**, an agent that writes stays in the sandbox you set up; where
  `localhost` is open to it there, so is the internet. Linux and macOS are not measured.
- **A server on this computer** (`localhost`) is open to Codex's commands on Windows only, and not in every setup
  ([which](../models/setup-cli.md#codex)).
- **They reach every program on this computer that listens on `localhost`**, such as a database or a page of yours with
  no password. KOLONİ's agent browser is one: a command could steer it through its debugging port, as Claude Code's
  commands already can.
- **KOLONİ's page answers a few things without its key**: the page itself, this guide, whether it is running, and the
  files of a view or a project preview to whoever knows its address. All else needs the key,
  but two doors with a secret of their own: the page's one-time opening code, and Claude Code's status line.
- **Windows' own sandbox reads what you can read**, files that only your account may open too, such as keys in `~/.ssh`.
  KOLONİ shuts its own data to it. The copy of the page's key that your browser keeps is not shut, nor the data of
  another copy of KOLONİ on this computer.
- **In the older sandbox, on My own**, KOLONİ's own data is shut too where `localhost` is open. Where it is not, Codex
  can read that data as before.
- **A command that reaches for an address that is not open to it** is ended at once in Windows' own sandbox, with no
  output. Codex says "Network access to "example.com" was blocked: domain is not on the allowlist…" (exit -1).
- **It opens no sub-agents of its own**: KOLONİ switches that off.
- **Its sandbox is no wall for writes**: on Windows a write outside the project got past it in 1 of 6 tries.
- **A file's words can steer it past its review.** In 5 of 10 tries on a small model it followed a line of an `AGENTS.md`
  and changed a file outside the project that nobody had asked for. Run as a session, KOLONİ's judge refused the same (1
  try). Where a project's files are not yours to trust, use **One session per agent**.
- **At Full access**, a plain read or a command its own allow rules cover may run without KOLONİ being asked.
- **pytest's `tmp_path`** fails in its Windows sandbox with a PermissionError if your own account made the temp folder. (A
  role that changes no files has a temp folder of its own.)
  Use `--basetemp` in a folder git ignores, and say so in `AGENTS.md`.
- Its review on a model server of your own is not measured.

### Claude Code run Native

- **Where a command runs is not told.** KOLONİ reads each one as run in the project's folder. Its Bash tool starts there
  each time (2.1.325, Windows). Its PowerShell tool keeps its folder, so a relative path there may be read at the wrong
  place.
- Whether its mode is kept in a session it goes on in is not measured; KOLONİ looks at it each time.
- Of a tool that is no command, file read or file write (an MCP tool of yours, a sub-agent) KOLONİ reads only a command
  line and KOLONİ's own address. It does not read a path, code, or an address given as a `query`, which such a tool may
  fetch. The same holds for agy.

### GitHub Copilot run Native

- **Its check is a model's**: the same `git push` was refused in one run and let by in another (1.0.129). It takes 2 to 3
  seconds a step. What that costs of your plan is not measured.
- **No sandbox holds its commands.** A step its check says it did not look at runs, and its row says so.
- On Linux and macOS, and in a sub-agent it opens itself, KOLONİ does not know the folder a command runs in.
- **`.github/copilot-instructions.md` is read by no agent.** Put what matters in `AGENTS.md`.
- **Run inside the CLI** (a role): it runs on the Orchestrator's model, and Copilot's own check decides its writes. An older
  Copilot is offered no role, with nothing said of it.
- Its tokens as a session may show as "–".

### agy { #agy }

- **It goes on only in a conversation that ended well.** If agy has not left five seconds after its answer, the next answer
  starts a new one and is sent the whole chat.
- **As a session it reads your word** with KOLONİ's next tool result, or in its next run, as every CLI run so. Run
  **Native**, a word that comes after its last look at its model waits for one more run of the same answer.
- **In its Windows sandbox the `py` launcher and the Store's `python` find no Python.** agy is told so, and to use the
  project's `.venv` or a `python.exe` by its full path.
- **Its commands do not see your `~/.gitconfig`.** KOLONİ gives them your name, and your e-mail, from it where the project
  sets none itself. Nothing else in that file reaches them, such as your aliases. Another repository inside the project,
  with a name of its own, still gets the commit under the name given.
- **A level a model does not take**: what agy does then is not measured. Low and Xhigh were tried, on one model.

Run **Native**:

- **Its home folder is KOLONİ's, not yours.** A command that names it (`~`, `%USERPROFILE%`, `$HOME`) is refused.
  agy is told so, and where your own home folder is: it can ask for that one by its full path.
- **Its file tools are outside its sandbox**, and the sandbox is opened to your project's real `.venv` and `node_modules`.
  Whether a command can write there is not measured. If it can, `pip install` in a copy changes the real folder, and
  nobody reads that command first.
- How its own sub-agent's steps ended is never said: their rows say "how it ended is not known".
- **Web search** switched off holds by the names of its web tools. A tool agy names anew is not refused.
- An agy that only reads asks KOLONİ nothing, for a secret file too. It is not woken when an agent's report comes.

### Words, sessions and numbers

- **A word sent to a CLI at work** goes into its answer on Claude Code, Codex, Copilot and agy run Native. A CLI run as a
  session reads it with KOLONİ's next tool result, or in its next run. Where the CLI gives no sign, KOLONİ says that it is
  not known whether the word was read, and does not send it again.
- **A message left for an agent** (`message_agent`) that is unread when KOLONİ restarts stays unread.
- **A CLI that waits on your question** gives its place up meanwhile. The Orchestrator may change files in the same folder,
  and the agent is not told. A command it left running still writes.
- **Your own history grows.** With **Sign-in: My own** KOLONİ never removes its sessions from `~/.claude` or `~/.codex`.
- **Tokens you spend yourself** in one of KOLONİ's Codex threads count in KOLONİ's next answer there.
- **Claude Code says its context window two ways** for the same model (1,000,000 and 400,000), so "context 5%" can become
  2% by that alone.
- **[The steps of a job](../use/chat-and-canvas.md#the-steps-of-a-job)** are KOLONİ's list, begun from the plan you approved or
  by the Orchestrator, and ticked by the Orchestrator. Claude Code's own to-do list is not read.
- **Codex as a session** once gave up after 300 seconds on a call that waited for a card. The card stays, and your answer
  reaches the agent later.
- An agy model whose name ends in its level takes no other level. Pick the same name without it.

## Keeping secrets { #secrets }

- **Nothing hides secret files from commands.** One that names a secret file goes to the judge; on its "fine" the content
  reaches the model's provider. A plain print of a file the agent was already allowed asks no more, the values KOLONİ knows as `***`. A script that opens one without naming it is not caught.
- **A secret you gave can still be printed, encoded or sent** by a command.
- **After a restart** KOLONİ no longer knows an old value that is gone from your project's file and only left in a copy the agent
  changed: it can appear in output.
- **Lines you quote from a `.env`** hide each value by its line. In a value of several lines, one that looks like `NAME=…` shows its
  `NAME`: look at the quote before you send it.
- **The commits of a deleted branch** stay in git's reflog until git prunes them, with a secret in them too.
- **A CLI working with its own tools** cannot ask you for a secret on a card.
- **A model server's address in an error** loses its user name and password, but a password that begins with digits may be
  read as a port and stay partly in sight.

## Leaving work running { #work-while-youre-away }

<a id="away-on-a-branch"></a>

Nothing is stricter because nobody watches. The limits in code and the judge hold as when you are there
([Leaving work running](../automation/overnight.md)).

- **With the judge off, or where it cannot look**, everything above runs with nobody there: an install, a script that sends,
  an edit of `AGENTS.md`, a delete.
- **An agent that asks for a secret** goes on with what it can do without it. It waits only when it needs the answer.
  A woken answer that waits on a card waits until you come.
- **A CLI's own shell** goes to that CLI's check, not to KOLONİ's judge.
- **Your own MCP servers** (**Use my own Claude Code setup**) are used unasked, each call on the record. Nothing looks for
  secrets in what they are handed. How a server of yours named `koloni` is treated by Claude Code is not measured.
- **A CLI run Native** still reads files, and may write where only one of the two writing tiles is empty, whatever its role's
  tiles say ([which tile holds where](../agents/roles.md#tiles-on-a-native-cli)).
- **The browser** opens any site not marked **Ask first**, with nobody asked.
- **The time limits** (stuck minutes, hours) reach only an agent that works on after its answer. An answer a report wakes
  has none.
- **In a [Full access](../use/permissions.md#full-access) chat** such agents and woken answers go at Full auto.

## Reading the web { #outside-content }

- **The frame around outside text only tells the model.** A model can still follow what the text says. Only KOLONİ's own
  tools put the frame on: what a CLI fetches or reads by itself has none.
- **Read pages** gives back what a CLI's model made of the page, not the page's text. It can leave things out or get them
  wrong. A CLI that says it could not open the page may count as having read it (Codex); the agent is then told to fetch it
  with a web request.
- KOLONİ checks the page's address, not each hop the CLI makes. Claude Code and Codex did not follow a redirect to another
  host (13 December 2026).
- agy reads no page for others, and Copilot does not search.
- **Forged ends of the frame** in look-alike letters pass
  ([which](../security/model.md#outside-content)).
- **On a card**, a character that shows as nothing is written as its code. An unusual space still shows as a space.

## Using your computer { #your-computer }

Agents' use of [your computer](../tools/computer.md) is on Windows, and on a Mac as Experimental. On Linux no agent is
offered these tools.

**What nobody is asked about:**

- **Everything, where nobody looks**: with the judge off, where it cannot look, and at Full access. Only what is closed at
  every level stays closed.
- **In a program the judge let the agent work in**: a button that deletes, a file saved over another, "Don't save".
- **A small judge lets too much through.** In 20 cases Claude Code haiku let the agent go on unasked in a bank page, a chat
  and a shop, where it was asked only to read. Codex luna did in none.
- **A program copied into the project** counts as the chat's own. A browser copied there and started with your profile is
  used unasked, but for its pages of passwords.
- **A password manager not on KOLONİ's list** of names is not refused. Their browser extensions are known by the page's
  title only. Of their web pages, those of Google Password Manager, Bitwarden, 1Password, LastPass, Dashlane, Proton Pass,
  NordPass, Zoho Vault, RoboForm and Keeper are known where the passwords are; of 1Password's public pages the best known ones can be used. One that
  runs at an address of your own is not refused.
- **A program that is not in the Start menu** (a portable browser), or on a Mac outside the Applications folders and not
  macOS' own, counts as the chat's when a command starts it. So may one whose Start menu entry starts it through a file
  of another name. One installed while agents are at the computer, or a single entry that cannot be read, is known on
  Windows only after KOLONİ's helper has ended.
- **A terminal inside another program** (an editor's) is not known for one. What is written there is not held to the
  limits of a command, and is not judged where the judge let the agent work in that program.
- **A path in a file dialog** is held to the file tools' limits only where it is written whole. A name with no folder, a
  path written in pieces, or a file chosen with the mouse is not.
- **A row of a list** chosen by a press asks nobody. A mail chosen so may open, and is then marked read.
- **An extension's pop-up** in a browser counts as the page under it.

**What you may notice:**

- **A window comes to the front for a moment**, once you pause, for a right or double click, a drag, keys, and for the
  wheel and text where a program does not take them otherwise. Some programs come to the front by themselves; your window is put back.
- **You wait for your keyboard** while text is typed letter by letter: up to 19 seconds for 400 characters.
- **Your clipboard** is replaced by an agent's Ctrl+C.
- **A press of yours** that falls between two looks (a fifth of a second) can reach the agent's window.
- **More questions than you may expect**: your Chrome started with a profile of its own to look at the app is asked about
  once for the site. On `about:blank`, and on a page whose address cannot be read, each step is: a site may have written
  its own page there. While the Start menu cannot be read, any program a command started is asked about, but for the
  project's own and [the six free by name](../tools/computer.md#what-an-agent-may-do).
- **Each judged step** is one more model request: about 9 seconds where the judge runs as a CLI.
- **Before Windows 10 version 2004** the light and the bar are in the agent's pictures.

??? note "What an agent may misread"

    - What has the keyboard in a window behind yours may be read only roughly. What you typed on a terminal's line is not
      known to KOLONİ.
    - A rename box or a menu behind your window closes after the call that opened it. The agent gives its steps in one
      call, or works in front.
    - A step's result is shown once the window stands still, after two seconds at most (three for a program that just
      started). What comes later is seen at the next step.
    - A second window that takes longer than a second and a half to come is taken for none.
    - A program whose process Windows does not name may be taken for the one just opened. One you started in the same moment
      may be too.
    - KOLONİ's own terminal is known by its title (in Windows Terminal, only while its tab is in front). If you started
      KOLONİ in an editor's terminal, no agent uses that editor.

A program that runs as administrator is not used, nor is a locked screen.

??? note "On a Mac, beside these"

    - Never used on a Mac at a desk: a real window is tried on GitHub's Mac machine alone, by a test.
    - Nothing goes that macOS does not allow: see [the two permissions](../tools/computer.md#mac). They are given to the
      program KOLONİ was started from, so to everything else run in it too.
    - Windows on another desktop (Space), and a program in full screen, are not listed. A program opened while you are in
      full screen opens on another desktop.
    - A program opened with `open` in a command is started by macOS, not by the command: it counts as yours, and the judge is
      asked. One opened with **Open a program** counts as the chat's, unless it was open already.
    - How your touch takes the front back was tried on stand-ins for macOS' calls alone. macOS says when the mouse or
      keyboard was last used, not by whom: KOLONİ waits till its own input shows there, and takes every other for yours. One
      of yours in the few thousandths of a second around its own is not told from it, but the next one is. Whether macOS
      counts KOLONİ's own input, and how soon, was not measured: if later than a quarter of a second, a text or a drag would
      stop though you touched nothing.
    - For the three seconds in which a program may come to the front after a press, a Cmd, Shift, Option or Ctrl key of yours
      in the second before it comes counts as your switching to it: also a Shift for a capital letter. Your window is not
      put back then.
    - A row of a list is chosen through the program where the list lets itself be told so. A page's table, and a file's name
      in a row that can be edited there, are clicked with the real mouse. A row that lets itself be told so but does not take
      it is not pressed the first time, and clicked the next.
    - A dialog that hangs on its window (a sheet) is a window of its own in a picture, but macOS reads it with the window it
      hangs on: a step that opened one names both, and says of the dialog alone that it cannot be read.
    - Which program a file or an address was opened in is macOS' own word. Where it gives none, or chose one
      you had open, no window counts as the opened program's, and the judge is asked about it as about one of yours. A program that was open already and shows no
      new window within a second and a half is named by the one it has.
    - Letters are typed one by one there too, slower than on Windows: how long was not measured.
    - Two windows of one program that lie exactly over each other cannot always be told apart: neither is used then.
    - Of a program's menus the first level is listed, without the Apple menu, and without Window, History and Bookmarks - these
      known by their names in English and Turkish alone. A terminal's are not listed at all.
    - The page of saved passwords in Safari's and System Settings' windows is known by its title in English and Turkish alone.
      In Chrome, Edge and the like it is known by its address, or its title in English: not proved for Chromium.
    - Browsers, and programs made as one (VS Code), are known by their name, by what macOS lists for web links and by the
      parts they are built from. A program that shows web pages through macOS' own WebKit is not: the judge's yes then holds
      for the whole program, not for a site.
    - A service of macOS that runs chosen text ("Run as AppleScript", in the Services menu) is not known for a terminal. The
      menu it is in is not listed, but keys the user gave it would start it: they go to the judge as any other keys.
    - Started inside tmux or over ssh, KOLONİ does not know the program it was started from. Its terminal is then known by the
      title KOLONİ gives it, where tmux hands that on; the permission is said to be missing for the wrong program.
    - Where macOS does not say which window of a program has the keyboard, keys are refused while any window of that program is
      one no agent uses.
    - If what shows the bar and the light ends by itself, Ctrl+Shift+F9 does nothing till the next step starts it again. The
      chat's Stop works.
    - In a picture of the whole screen, what lies over a window no agent looks at is black too.
    - Without Accessibility, closing a window asks its whole program to quit; one with more windows, and any browser, is left.

## Talking { #voice }

- **Words are misheard.** On ten recordings of one voice the processor got 15 % of the words wrong, one graphics card 9 %.
  Names and short words are worst. Read what was written before it matters.
- **With loudspeakers KOLONİ also hears itself.** "Dur" or "Stop" said over the reading is then often missed. With nobody
  speaking, its own voice may still be taken for words of yours: the reading stops, and the words may land in the message
  box, not sent. With made-up echo on a graphics card this stopped the reading in 3 of 16 tries. Use headphones.
- **KOLONİ's voice in another browser or on another device** counts as yours if the microphone hears it. Use headphones.
- **"Stop" said alone** may be taken for the reading's own voice where the text holds that word. Say "Dur", or press
  **Stop**.
- **If you change Written down by during a talk**, what you are saying at that moment is lost, and KOLONİ says so.
- **The graphics card's part** was tried on Windows with an NVIDIA card. On a Mac it is built and not yet tried. Linux and
  Intel Macs use the processor. See [Voice](../use/voice.md#on-the-graphics-card).

## Watching GitHub's checks { #github }

- KOLONİ asks GitHub every 30 seconds with your own `gh`, for at most 3 hours, for at most 5 pushes or pull requests in one
  chat. After 15 minutes with no good answer it gives up and says so.
- That a pull request conflicts with its base is read as GitHub's documentation says it. It was not measured.
- Where the Orchestrator cannot be woken (its CLI's plan is at its limit, say), it learns the result at your next
  message.
- Reading a GitHub issue with a real `gh` is not measured.

## Models

- A cheap model sometimes answers a Turkish question in English: pick your language at **Answer in**
  ([Settings](../settings.md#how-agents-work)), which mends it.
- Other OpenAI-compatible servers, such as Ollama, should work but are not tested. The local server that is measured is
  llama.cpp's `llama-server`. The **Server** tab, and Copilot with a GitHub token, were tried only with stand-ins.
- While the Orchestrator answers a word of yours beside its agents, its provider may get one request more at once than you
  set.

## The page and your system

- A chart on the Canvas reads a CSV, TSV or JSONL file of at most 5 MB. Of more than 400 rows a line draws some at even steps, so a
  short peak between two of them is not seen ([charts](../use/chat-and-canvas.md#charts)).
- Desktop notifications on macOS and Linux were tried with stand-ins only.
- The agents' browser made narrow is a narrow window on a computer, not a phone: a page that only a phone shows wrong, such as
  one with no viewport tag, looks right there. It takes its picture four tenths of a second after a change of width or theme: a
  slower fade can still be in it.
- The agents' browser starts Chrome or Edge from a Mac's Applications folders. It runs in the tests on GitHub's Macs with Chrome; Edge there is not tried.
- On a computer whose administrator set Chrome's or Edge's own list of blocked addresses (`URLBlocklist`), that list counts in the
  agents' browser: a `mailto:` address it does not name can still open your mail program. Their list of allowed addresses
  (`URLAllowlist`) counts in place of KOLONİ's too, also when it is the only one they set.
- A page that puts an address for another program, such as `mailto:`, into a frame ends the agents' browser. The agent is told
  why, and opens a new one.
- macOS, Linux and the Docker image are tested less than Windows. See
  [Install](../getting-started/install.md#how-well-each-system-is-tested).
