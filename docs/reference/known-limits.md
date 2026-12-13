# Known limits

What KOLONİ does not do yet, or does only in part.

## An alpha

KOLONİ is an alpha (0.1.x): expect rough edges. Several paths were built against stand-ins only,
including the **Server** tab for llama.cpp, Copilot with a GitHub token, and some limit and credit
messages.

## Secrets

- A command that names a secret file, or searches the whole folder when the folder holds one (`grep -r`,
  `rg`, `gci | gc`), is asked about at every level, Full auto too. A script that opens a secret file
  without naming it (it builds the name, say) is not caught. Only Docker and Copilot's sandbox hide secret
  files from commands; KOLONİ's own commands on this machine, Claude Code, Codex and agy do not.
- When it runs **Native**, Codex asks KOLONİ before its commands - a read of `.env` too (measured on 27 Nov
  2026 with Codex 0.172.0: it asked before both `Get-Content readme.txt` and `Get-Content .env`; this guide
  said it ran its own safe commands unasked, and older versions were not measured again). A command an
  allow rule of Codex's own covers
  still runs without asking; KOLONİ records it after it ran, so no card stands in its way. agy reading with
  its own tools has no hook: its reads, of a secret file too, are not asked about at any level.
- A command you approve can still print, encode or send a secret it was given.
- An agent's request for a key on a hidden card is not available to CLIs working with their own tools.
- A branch deleted because it held a secret you gave still has its commits in git's reflog until git
  prunes them.
- A model server's address in an error loses its user name and password, but a password that begins with digits may
  be read as the address's port, and part of it stay in sight.

## Outside content

- Text from the web, MCP tools, Knowledge and GitHub issues is framed as data, but the frame only tells
  the model; a model can still follow what it says.
- Only KOLONİ's own tools frame what they bring in. A CLI's own web fetch, MCP servers or file reads
  are not framed.
- A forged end of the frame is not caught when it is written with look-alike letters from other scripts,
  with full-width or mathematical letters, with words joined by marks (`end-of-the`, `end_of_the`), or
  with markdown or HTML inside it. See [Security model](../security/model.md#outside-content).
- On a card that asks your leave - an MCP server's start, an approval - a character that shows as nothing (a control
  or format character, a Hangul filler, a blank Braille letter, a variation selector) is written out as its code
  (`\u3164`). A space other than the plain one, and a private-use character, still show as they are.

## CLIs

- When a CLI runs **Native**, it runs its commands itself, so its model reads their raw output; KOLONİ
  masks keys only in what it records and shows. Measured once on Copilot (Native) with a made-up GitHub
  token (`ghp_…`) in a command's output: it was `***` in the model's answer and absent from Copilot's raw
  stream, so Copilot hid that kind of key itself; other kinds of key were not tried. Claude Code, Codex
  and agy run Native were not measured. With KOLONİ's tools (as a session, or one run per step),
  the keys KOLONİ knows and values shaped or named like keys are masked before the model reads the
  output.
- Copilot does not report which paths its PowerShell commands touch, so at Full auto a command that
  writes a protected file without naming it (a script, a path it builds) runs without a card. The same
  goes for KOLONİ's own commands at Full auto: one that names the file (`echo … > .claude/settings.json`)
  is asked about, but a script that writes `~/.claude/settings.json` is not. Such a file in the project
  is put back, and you are asked whether to keep it; one outside the project is not.
- Claude Code and agy run **Native** (and Copilot where it cannot sandbox its commands) have no
  sandbox of KOLONİ's: it can stop what they do only at their hook. A write with their own file tools
  outside the project and the folders it also works in (or that you allowed) is asked about on a card at
  every level, Full auto too (in a working copy, refused: it may write only in the copy); one into a CLI's own folder (`.claude`, `.gemini`, `.codex` or `.copilot` in
  your home folder) or another place KOLONİ never opens (`.ssh`, browser profiles) is refused. Their
  commands are judged by what they name: a command that writes outside the project, for example to the
  Startup folder or a PowerShell profile, runs without a card at Full auto, and at any level where an
  allow rule covers it, unless it names a CLI's settings folder such as `.claude` or `.gemini`, or a
  secret file, or it deletes or sends data off the machine.
- With agy run **Native**, a card waits inside agy's own hook, which gives up after 30 minutes: a card
  answered later approves a call agy has already dropped. A command Full auto's judge finds risky is such
  a card where you chose **Ask me** (the default of 0.1.11 and 0.1.12; a new KOLONİ refuses it since
  0.1.13).
- Claude Code run **Native** does not say where its commands run, so KOLONİ judges each one as
  run in the project folder. If the CLI keeps a `cd` from an earlier command, later relative paths are
  judged at the wrong place: after you approve `cd ..`, reading a file there by its name is taken for a
  read in the project and is not asked about below Full auto. Claude Code's Bash tool was
  measured not to keep one (2.1.325, Windows, run without its screen and as KOLONİ runs it: each
  Bash command starts in the project folder again, and KOLONİ starts it with the setting that asks for
  that); its PowerShell tool is said by the CLI to keep its folder, and other versions, Linux and macOS
  are not measured - so a `cd` into
  `.koloni/tmp/` by Claude Code's PowerShell tool is still asked. A command of its that
  itself names a folder to run in is asked at every level: KOLONİ cannot check it.
- GitHub Copilot CLI run **Native** does not say where its commands run either. On its newer protocol
  (Copilot 1.0.114 on) KOLONİ puts each PowerShell command in the project folder itself
  (a `Set-Location` into it before each, through its hook: where it cannot go there, the command
  does not run) and judges it there, so a
  `cd` into `.koloni/tmp/` runs without a card at Full auto; a delete inside `.koloni/tmp/` is still a
  card. Bash (Linux, macOS) gets no such prefix: there the `cd` is asked as before. On the older
  protocol, a Copilot version measured with KOLONİ - 1.0.105 so far, by the version Copilot itself
  reports - starts a command that names no shell of its own in a new shell in the project folder, with
  the same result; once a command has named a shell, the `cd` is asked as before. Any other version of
  the older protocol, and a Copilot that does not say its version, runs the old way (One session per
  agent), and its Models card says so. Copilot
  updates itself when you run it yourself, and that update reaches KOLONİ too: what KOLONİ judges is
  the version it runs. Only Windows was measured.
- A sub-agent on Claude Code run **Native** works in a working copy, but its commands are not
  sandboxed: at Full auto, one that writes into your project by a path it does not spell out (`..\..`, a
  script) changes the project directly. So do those of GitHub Copilot CLI run **Native** where it works
  in a working copy and its session has no sandbox - this machine cannot give it one, or the project
  does not hide its secret files. KOLONİ looks at the project after each of its commands and
  records such a change as made in the project by an unknown maker - one look over the project's files
  each time (some 0.1 s for 3,000 files, 0.4 s for 10,000, measured on Windows). With several such
  agents at work at once, a change can be recorded more than once - by each one's look that finds it,
  under its own agent; only the record changes, not your files.
- With Codex run **Native**, a command of Codex's own still at work a minute past the **Longest command**
  you set is ended as failed, and so is Codex's turn - with none set (the default since 0.1.11), never for
  that: one that hangs holds the turn until you press **Stop**. One you allowed that Codex never says it
  started is ended as "never started" after 11 minutes. The **Longest command** does not end a command of
  Claude Code's, Copilot's or agy's own: where one hangs, press **Stop** on the turn.
- Codex opens no sub-agents of its own: KOLONİ switches its `multi_agent` feature off and sets
  `agents.enabled=false`. Codex 0.172.0 still opened one with the first alone; with both it had no such
  tool (measured on 27 Nov 2026 with its app-server, which **One session per agent** and **Native** use).
  Where KOLONİ runs `codex exec` - its web search, and a Codex that runs the old way - it gets the same
  switch, not measured there; nor is the key measured on a Codex older than 0.172.0.
- Codex run **Native** with **Sign-in: Its own for KOLONİ** goes on in its thread from the topic's
  previous turn. That is built on measurements of Codex 0.164 and tested with a stand-in only, not yet
  tried with a real Codex. On Codex 0.164 a new, empty KOLONİ folder also answered **read-only** when
  asked for its workspace-write sandbox (a turn is then refused before Codex acts), so a role that writes
  or runs commands might not run on such a provider until this is measured on a newer Codex. Codex has
  also been seen to answer while one of KOLONİ's tools it called still ran; why is not known. KOLONİ
  waits for that call. See [Codex](../models/setup-cli.md#codex).
- GitHub Copilot CLI's tokens and AI credits run as a session are counted from its usage checkpoint, as
  in **Native**; measured with `copilot -p` (CLI 1.0.103), not yet seen in a live session.
- Copilot's thinking levels on a model server of your own are not measured.
- A role run inside GitHub Copilot CLI (**Run inside the CLI**) is built on measurements of Copilot
  1.0.114 (27 Nov 2026: the roles it is given, its task tool's arguments, its hooks, requests and
  events for a sub-agent's tools and commands, KOLONİ's tool bridge shared with it). Its writes with
  Copilot's own file tools (create, edit, apply_patch) were not seen - it wrote with PowerShell - and
  are asked as the Orchestrator's are. Copilot does not run its commands where KOLONİ puts the
  Orchestrator's, in the project folder: where they run is taken as not known, so its git reads ask
  at **Ask** and its git lines go to the judge at **Full auto** (and more of its commands may ask). The role runs on the
  Orchestrator's model (a model of the role's own is not given), a turn that goes on in its kept
  session is given the roles anew (not measured that Copilot takes them so), and a Copilot on its
  older protocol is offered no role, with nothing said of it. A role that may list folders but not
  read files is not run inside Copilot (its one tool for both reads files too); one that does not
  run commands may not delete a file. Its tokens are counted in the turn - the larger of Copilot's
  own count for the turn and its model calls' sum, since whether the first holds the role's is not
  measured - but its AI credits only as Copilot's session count says them.
- An agy model whose name ends in its level takes no other level. Only a name ending in `-low` was seen
  to refuse one; the other endings are read the same way, not measured.
- A word sent while a CLI works (**Send now**, an agent's Tell box) goes into its running turn on
  Claude Code (a second user line; 2.1.332), Codex (`turn/steer`; 0.172) and GitHub Copilot CLI run
  **Native** (`session.send` with mode "immediate"; 1.0.114) - each measured on 27 Nov 2026. agy
  takes it only after its turn (1.5.18): an agy agent's box sends your word to the Orchestrator, and
  an agy Orchestrator reads it in one more run of the same turn. A CLI run as a session reads it at
  its next run too. That a CLI Orchestrator wakes for each of its agents' ends is not done: it reads
  their reports once all are back (each wake would be a run of its CLI).
- What came of a word written into a CLI's turn - taken, not sent, unknown - is read from the CLI's
  own signs, measured on 27 Nov 2026 with short turns and tested with stand-ins only, not yet in a
  long live turn: Claude Code's echo of the line before its result (`--replay-user-messages`; the
  echo names no id of KOLONİ's, so two words alike in one turn are matched oldest first), Codex's
  answer to `turn/steer`, Copilot's `user.message` naming the id its send was answered with, before
  its idle. Only Codex's "no active turn to steer" (-32600) is read as not sent; any other no of a
  CLI's is unknown. An unknown word of Send now, Tell or an agent's message is never sent again: one
  Claude Code takes in one more turn after its result is still said unknown (that turn is read to
  its end), and one Copilot would take after its idle is not read (its run has ended); a Change of
  a decision or an answer is given again from the agent's next step. Claude Code is asked for its
  echo only from 2.1.332 on, the version it was measured on (`--version`, asked at each run), and
  not for a prompt over 8 MB (pictures): a word steered into such a turn is unknown.
- `message_agent`'s **leave** and **now** are the API Orchestrator's alone (as `spawn_agent`'s
  background); others send a reply. Whether an agent at work read a message left for it, or its work
  ended first, is looked at every half second and kept in memory only: KOLONİ restarted meanwhile,
  the message stays on the agent's record unread and nobody takes it up. A Claude Code, Codex or
  Copilot agent at work is handed a message left for it (**leave**) with its next KOLONİ tool result,
  else in a turn of its own once its run ends; agy is out of reach while it works, as before, and
  takes a message up only once it has finished. Where the Orchestrator's turn ends before a message
  is taken up, it is told on its own record - which no step reads any more.
- Talking while agents work: the Orchestrator's steps that answer your word are refused KOLONİ's
  Write files, Edit files, Diagram pictures, Run commands, a skill's script, Web requests and any MCP
  server's tool; a CLI Orchestrator's own tools are only told so. While it answers your word the
  Orchestrator waits for no room among the
  agents at work: it is counted at work in the project and on its provider (who comes next waits for
  it), but a provider let work at one at once gets one more request beside its agents' then, and the
  turn may have one more at work than the chat's setting until its next wait. Whether you look at a
  chat is what its page says (its view on screen, its tab seen, its window focused): a page that has
  not said yet - one of an older build - counts as looking, and no desktop notice comes then.
- The line over the chat says the Orchestrator's step from the plan it shows (`update_plan`, or a
  Codex Orchestrator's own); Claude Code's own to-do list is not read, so a Claude Code Orchestrator
  shows no step. `ask_advisor` and `note_decision` have not been tried with a live model yet; what
  the `git` tool's `pr_comments` reads is as `gh` gave it on 27 Nov 2026 (`gh pr view --json` for reviews,
  comments and checks; `gh api` for the comments on lines, the first 100).

## Git

- A team's branch starts from your folder as it is only with git 2.40 or later (Apple's git is older),
  and when your folder has at most as many new files as a copy takes (20,000 files, 500 MB); otherwise
  it starts from your last commit and its card says so.
- A file Git LFS keeps comes into a branch, and back, as its pointer text: KOLONİ runs no filter of your
  repository's. A submodule's own changes are not taken into a branch.
- A junction deep inside a new folder is not taken, but git reads through it while the branch is made;
  one that leads to a large folder can make the branch start from your last commit instead.
- A branch's start from your folder, and a ☾ Away job's commit on its branch, leave a file out by its
  name alone: a secret's name (`.env`, `.env.local`, `env.production`, a key file, `credentials.json`,
  `client_secret….json`, `serviceAccountKey.json`, `.secrets`, `secret.txt`, `access_token.txt`), a
  data file named `credentials`, `api_keys` / `api-key` or `token` (`.json`, `.yaml`, `.toml`,
  `.txt`), a copy of a `.env` but `.env.example` (`.env.sample`, `.env.template`,
  `.env.local.example`), and what is in a folder named `credentials` or `secrets` but source code and
  docs. Code and Markdown so named go in (`credentials.py`, `api-keys.ts`, `tokens.py`), and so does
  `tokens.json` (design tokens). A team's pull request asks first for every such file. A secret under
  any other name - `password.txt`, `.vault_pass`, an npm token in `.yarnrc.yml`, a name spelt with a
  look-alike letter - is left out only where it holds one KOLONİ knows. A file in a folder named like
  an installed one (`venv`, `node_modules`, `site-packages`) is never judged by its name. In a
  `credentials` or `secrets` folder a config, data or text file is left out even where it is no
  secret (`secrets/README`, `k8s/secrets/deployment.yaml`), and so is a test's
  `tests/fixtures/credentials.json`. A team's branch commits what its agents wrote under
  such a name: its merge stays on this machine. A file left out is never deleted.
- A branch's worktree, and in a project with no git a copy, is in the project's own `.koloni/`
  ([where](../use/workspace.md#where-copies-and-worktrees-are)): a CLI started there reads your
  project's `AGENTS.md`, `CLAUDE.md` or `GEMINI.md` from the folders above it as well as the copy's own -
  the same words twice (a `.claude/` folder of the project's above it is not measured). A copy of a
  project that gets git after the copy was made has no `.git` of its own: git started there as KOLONİ
  starts it finds no repository (it looks no higher than the copies folder; measured with git 2.53),
  but a command that clears git's environment would reach the new one. The next copy is made outside
  the project.
- A command a script runs in your project's root (`rg x`, `grep -r x .`) reads KOLONİ's copies and
  worktrees in `.koloni/` too, where your search tools do not: a secret file in one counts as the
  project's for such a search's card.
- `git clean -fdx` in the project removes KOLONİ's records of its worktrees under `.koloni/` (what
  each was made from, its hooks folder); `-ffdx` removes the worktrees themselves. A worktree whose
  record is gone is left as it is at the next start - with its uncommitted work, and git's record
  of it - for you to look at and delete. An agent that deletes that record of its own worktree
  (a command in it can reach the folder beside it) keeps it there the same way.
- A command row that names an agent's own tree by its full path may still say "Names .koloni…" on
  the page, though it ran with no card: the page reads the line again without knowing whose tree it
  is.

### An agent's branch that is yours alone { #an-agents-branch-that-is-yours-alone }

- What KOLONİ holds: its own commit on an agent's branch never takes a file named as a secret (`.env`,
  `id_rsa`, `token.json` …) - it stays in the worktree, uncommitted. A card that held such a file back,
  or whose branch holds one the agent committed itself, is yours alone: the Orchestrator's `take_in`
  leaves it to you, and your **Merge** says why first. A pull request KOLONİ opens with such a file
  waits for your click, at Full auto too. KOLONİ's git tool refuses a push whose commits bring in a file
  named as a secret by the names KOLONİ never opens (`.env`, `id_rsa`, a `.pem` - not `token.json`,
  which only its commit leaves out), and looks again, against what the remote says it holds, right
  before it sends. A `git push` a model types is not looked at for names: it waits on its card at every
  level, or at Full auto goes only on [two keys](../use/permissions.md#two-keys-for-a-push), where
  KOLONİ looks in what it sends for a secret's value it knows.
- KOLONİ does not stop a model's own git command on that branch. `git merge koloni/coder-3f2a91` puts
  the file on your local branch (with the agent's commits, also one that added and then removed it),
  and `git log -p koloni/coder-3f2a91` or `git diff main koloni/coder-3f2a91` shows it to the model.
  You see each command in the chat, and a local merge can be undone with git; nothing of it reaches a
  remote but through the push doors above.
- A file in a folder named like a secret (`conf/.env/x.txt`) is committed on an agent's branch: only a
  file's own name is held back there.
- After you merge a card whose worktree held a file named as a secret back, the worktree - in the
  project's `.koloni/` folder, with that file in it, uncommitted - and its `koloni/…` branch stay:
  nothing deletes them by itself, and the merged card only says where ("Its worktree is kept in …"),
  with no **Discard** of its own.

## GitHub

- Reading a GitHub issue with a real `gh` is not measured yet: the fields KOLONİ asks gh for are taken
  from gh's manual.

## Models

- Other OpenAI-compatible servers, such as Ollama, should work but are not tested. The local server
  that is measured is llama.cpp's `llama-server`.

## Commands

- Some harmful commands are not on the list yet: `kubectl delete`, `terraform destroy`,
  `rsync --delete`, `robocopy /MIR`, `mail`, `ssh host 'command'`.
- At Full auto, the harm check sees honest commands only; a command written to hide what it does is not
  seen. See [Security model](../security/model.md).
- A command that writes into `.idea/` without naming it is not seen: KOLONİ puts back files that steer
  later turns after a command, but does not look into `.idea/`, which a JetBrains IDE rewrites itself.
- Below Full auto, a `git` read whose folder KOLONİ does not know - Claude Code's PowerShell or Monitor,
  and many of Copilot's commands - is judged as run at the project's top, where it runs unasked; at Full
  auto it goes to the judge.
- A `git diff` or `git status` command at the project's top runs unasked as a read at every level, and git
  runs a clean filter your git settings name on a changed file whose attributes (`.gitattributes`, which an
  agent may write) name it. The `git` tool asks first in that case; a typed `git diff` does not yet. The
  tool's switch to a branch that is there, a stash brought back and a pull ask first only where a
  `.gitattributes` in the folder is changed or new: attributes the other branch, the stash or the remote
  brings are not read first.
- [Full auto's judge](../use/permissions.md#full-autos-judge) is a net, not a wall:
    - It is a model's decision: it can call a risky command fine, and then the command runs, as it did
      at Full auto before the judge.
    - Text aimed at the judge inside a command, an agent's earlier action (a file it wrote, the
      arguments of a tool it called) or a program an agent wrote can still sway the model: the judge
      is told it is an agent's data, and a few known phrases make a card without asking, but other
      wordings reach it. What a tool gave back - a file read, a command's output, a page - never
      reaches it; but an agent can copy such text into what it writes.
    - It reads the same agent's last 8 actions, each cut to 300 characters: an earlier one, or what an
      action held past its first 300 characters, is not seen.
    - Hidden work may not be seen: a tool an agent changed but did not write, a program past its first
      4 KB, a program that imports another file.
    - Test runners and build tools load the project's test and settings code by design - a
      `conftest.py`, test files, an eslint or mypy plugin a setting names, `build.rs`, a cargo runner -
      so `pytest -q` or `cargo build` runs what an agent wrote there with no judge.
    - A file an agent made by copying another (`cp x.txt x.py`) is not known as the agent's: the judge
      is not shown it.
    - **Don't ask about this line again here** cannot be listed or undone in the app yet; what it keeps
      goes with the project.
    - A Run on its card, and **Don't ask about this line again here**, keep only a line whose whole run
      KOLONİ knows - a project file it runs in a plain form, hashed, or one plain `curl`, `wget` or file
      command. Any other form - `git`, a wrapper, a shell's code, `npx`, a line sent to another folder,
      a variable set on make's line, a package's `__main__.py`, a Python line without `-I` or `-E` in a
      working copy (or with `PYTHONPATH` set), a runner KOLONİ does not know, a file it did not find, a
      folder it does not know - is asked about every time, and its card has no box: it fails closed, at
      the cost of more questions.
    - A command the judge could not look at - too long, orders in it, no model to ask,
      no answer in time or none it could read, its program changed while it looked - is never kept: a
      Run on its card runs it once, and its card has no box. With no model to ask at all, every command
      it would look at is such a card (it fails closed): pick a Judge model, or turn the judge off.
    - Where every judge's provider refuses it for want of room (since 0.1.13), the commands only the
      judge would look at run as with its switch off - unlooked-at - until one has room again, in a job
      while you're away too. An agent can bring that about by using up that room, by working or on
      purpose. The turn lists them once (one line in the chat, one row under Decided for you); a Judge
      model on a provider your agents do not use keeps the judge looking.
    - What a kept program imports in turn is not looked at - not even a file in its folder that shadows
      a standard module (a `json.py` beside `x.py`): a changed import does not make `python x.py`
      another line.
    - For a CLI run **Native**, KOLONİ - and so the judge - sees only the command the CLI reports.
    - Each command it looks at waits for one model request and a few seconds; where only a CLI can be
      asked, from that CLI's quota, and each such command waits for the CLI to start.
    - A narrow **Always run** rule (`npm run build`, `make build`) lets its very line by with no
      judge, at the project's root, as Claude Code's auto mode does: what that script, target or
      tool then runs - a `package.json` script or a Makefile recipe you wrote, a script that recipe
      calls, a tool's settings - is not looked at (a Makefile, a `package.json` or a script it is
      handed that an agent wrote is). A broad rule (`npm`, `make`, `python`, `pytest -x`, `npm
      install`, `docker run`, `git remote`) does not; a sub-command KOLONİ does not list as taking
      whatever it is handed counts as narrow.
    - A file an agent made with a command - `cp`, `tar`, `git clone`, a download - is not on record
      as the agent's: a narrow rule whose line runs it, or the user's own test command, lets it by
      with no judge, and the judge is not shown its text.
    - KOLONİ's own test line that is not yours (named by the Orchestrator) is judged
      by its line alone, as an agent's: a test run executes the project's test code, which an agent
      may have written this turn, and an ordinary line (`python -m pytest -q`) runs it with no judge.
      A test command the Orchestrator named is what it read in the project: it may be wrong, or
      narrower than the project's tests - its count is held to the last green run, not to what the
      project holds.
    - Three refusals in a row ask you; any command of the turn that starts ends a row - an agent
      that runs something harmless between refusals is asked only at 20 refusals in the turn.
    - Since 0.1.10 it decides a delete in the project, git work thrown away and a stop by name,
      written as a plain line, in place of the list's card (in a chat you watch at Full auto, its
      switch on): a "fine" there deletes
      with no card. KOLONİ looks at the disk on the way to what a delete names (a link or a junction
      there is a card), not inside a folder it deletes - a link deep in one is not looked at -, and the
      judge can be led to call a delete fine that it should not: a file of yours written over
      first and then deleted as the agent's own, work moved into the scratch and then deleted, a path
      that only looks like a build folder (`build/../src`). Run once on such a card keeps nothing.
    - cmd's `rd /s /q x` and `del /s x` stay the list's card at Full auto, the judge on too: their `/s`
      and `/q` read as paths from the drive's root. So does any delete that is not a plain line - a
      quote, an escape, a wildcard, a pipe, a wrapper (`bash -c "rm -rf build"`, `sudo`, `… | xargs
      rm`) -, even where its target is plainly in the project; and a `\` is a path's separator only in
      KOLONİ's own PowerShell, so a CLI's `del src\app.py` is a card. A plain delete beside any
      command that is not one (`rm -rf build; npm install`), git's work where the project is not its
      repository's top folder, and a Windows short name (`ENV~1`) are cards too.
    - Since 0.1.11 it decides [a plain push of your feature branch](../use/permissions.md#a-push-of-your-feature-branch)
      to its origin: a "fine" pushes with no card. Its words since 0.1.11 ("D2") count such a push as
      ordinary work, and pushes were among the cases [measured on 28 Nov
      2026](../use/permissions.md#full-autos-judge); a push it calls risky waits on its card (never
      refused: one you asked for quotes you). A bare `git push` (and `origin HEAD`) pushes the branch checked out as it runs: KOLONİ looks again just before it runs, but a
      switch of the project's branch by your own hand in that moment is not seen. The judge is not
      told the branch's name, only the line and what the agent did before it. Before it is asked,
      and again after its fine, KOLONİ asks origin what it holds and which branch is its default, as
      the push would - a network request each time, and origin's own time limit. A
      push that changes git's settings (`git push -u`, a branch made to track one) makes the next push
      of that turn a card; so does a turn begun below Full auto, a push of more than 50 commits, an
      origin that holds none of the branch, `main`, `master` or its default branch. A push on your
      word runs with the repository's hooks (husky's, Git LFS's), as a card's Run does. Each Full auto turn in a repository begins with a few more git
      calls (what a push goes by is read then).
    - Its short way for ordinary work is a small table (test runners, compilers and checkers, local
      git, `npm run`): other everyday commands - an install, a build tool it does not list - are each
      asked about.
- The words of a turn you stopped, that failed or that a restart cut off are shown to the judge as
  any of yours - a "don't" there holds back -, but since 0.1.11 no run or push rests on them alone
  (Check what I said first gives its card, a job's push waits). Full auto's judge reads a stopped
  turn's words like any other: its answer quotes none of yours, so KOLONİ cannot tell whether it
  rested on them, and a "fine" may. A turn ends "failed" without your doing too (a provider's error,
  a budget reached): its words are no leave all the same - say them again. At night, where the
  judge's quote is in such a go-away turn's words too, only a whole sentence of your task's - of 12
  characters at least, as KOLONİ reads a whole sentence - gives leave: a task whose ask is as short
  as "Push it." waits where that turn said it too. And a whole sentence of the task counts as the
  task's own even where a heading of the task takes it back ("Not needed:" over "- Push the branch
  when done.") and the stopped turn repeats it plainly: KOLONİ reads no headings on top of the
  judge at night, so that rests on the judge saying no - it takes the same sentence, of 12
  characters or more, in both, and a judge that says yes. [More](../use/permissions.md#a-turn-you-stopped).
- What you write while a judge reads is gathered again once it answers (since 0.1.11), but not while
  KOLONİ then acts on it: a word sent between that second look and the command's start - or, at
  night, while the push itself goes up - is read by the next judge asked, not by this one.
- `.koloni/`'s free folders (`tmp/`, `worktrees/`, `copies/`) are told apart by how a path is spelt:
  `.koloni/t*`, a short name (`KOLONI~1`) or `.koloni/./tmp` is `.koloni`, and asked; and a `cd` into
  one is free only plainly spelt, by a relative path, at the line's start - `git -C <a tree>` or `cd
  /d …` is asked. A look into a worktree or copy from outside it is told from a write by the programs
  the line runs (readers, listers, searches, no redirection). An agent's own tree by its full path is
  known by how it is spelt there (a short name is not). A link inside a free folder is written through
  as it is spelt: KOLONİ does not resolve it when it reads the line.
- Commands cannot be given input while they run.
- KOLONİ does not guess a project's test command from its files (since 0.1.11). A project with no
  command of yours on the map, no approved CI line and none the Orchestrator named yet runs no
  tests: its Checked section says "No test command" and its checks are "not complete" until the
  Orchestrator names one (it is asked once at a turn's end) or you write one on the project map. A
  command the Orchestrator named is what it read in the project, and may be wrong.
- In Docker on Linux and macOS, commands run as your user, not as root. A command that needs root in
  the container, such as `apt-get install`, fails. On Linux, files an older version of KOLONİ made as
  root in the project may no longer be writable; see
  [Troubleshooting](../troubleshooting.md#commands-and-docker). Under rootless Docker, the files a
  command makes belong to another user id on the host.

### A command that hangs { #a-command-that-hangs }

Since 0.1.11 a command has no time limit unless you set one (Settings › When you're asked › More › **Longest
command**) or the agent's own call gives one. A command gets no input - what it reads from its input ends at once,
so most that ask for some stop there -, and KOLONİ does not stop one that waits all the same (for a window it
opened, or the network), or never ends, for being slow or silent - a command at work counts as work going on:

- **In a chat you watch**, it runs until you stop it: press **Stop** on the command's row - the command ends and
  its agent goes on - or **Stop** on the turn, which ends the whole turn. No card asks whether the model is
  slow while a command of the Orchestrator's runs, and a sub-agent whose command runs is not taken for idle.
- **In a To-do task's turn**, **Stuck after this many minutes with no progress** does not end the turn while a
  command runs; **An unattended turn runs at most (hours)** (8 by default, in Settings › Limits and money › More
  limits) does. With that emptied, nothing but your Stop ends it.
- **In a job while you're away**, the same: the job's ceiling, or the night's end time, whichever comes first,
  cuts it. With neither, nothing does. Once you are back (**I'm back**, or a message of yours), neither holds for
  a job's turn still at work then: only your **Stop** ends it.
- In a To-do task's turn or a job while you're away, KOLONİ's own tests that wait for another of its test runs
  to free the machine do not count as stuck.
- **A sub-agent** whose command hangs is not stopped as idle; its turn's limits above apply.
- **KOLONİ's own whole suite that goes on after the answer** runs until it ends, you press **Stop this
  check**, a newer run of the same suite takes its place, or **Stop everything**. Meanwhile it holds one of
  **KOLONİ's test runs at once** (Settings › When the work is done › More, 1 by default): another whole suite
  waits for the machine until it is free, and the tests a turn you watch waits for before its answer (its
  related tests, a team branch's) wait at most 2 minutes, then say "another of KOLONİ's test runs held the
  machine past the wait". A run that waits for another in the same working copy waits as long, holding its
  own place.
- **A short whole suite is known only from a run of it on record** in that folder of the project - KOLONİ's own
  last one, else an agent's: with none (a project's first turn where no agent ran it), or where that run was
  stopped, timed out or replaced, the whole suite goes on after the answer even where it takes a few seconds.
  Its failure is then said under the answer, not sent back.
- **A short whole suite the answer waits for that writes a file which steers later work** (`AGENTS.md`, a git
  hook) asks **Keep it?** while the answer waits. Left unanswered past the 40 seconds, the suite goes on after
  the answer with its card still up ("Full tests waiting for your answer on a file the tests wrote"), as one
  without related tests does after its minute.
- **Codex run Native**: one of its own commands that hangs holds its turn (above).
- With Copilot as a session, how long Copilot waits for one of KOLONİ's tools is not measured: it may give up on a
  long command.

The Orchestrator of an API model is told to start a long command (a whole test suite, a build) in the background
and watch it: there KOLONİ tells it when the command prints nothing for the minutes it asks (`quiet_minutes`), and
it can stop the command. A command it runs in the foreground, a sub-agent's, a CLI Orchestrator's and a job's while
you're away are not watched that way, nor a background command that asked for no such note. Where a hang would
cost you, set a Longest command - it ends a command KOLONİ runs and a native Codex command of its own, not one of
a native Claude Code's, Copilot's or agy's own (press **Stop** on the turn).

## Work while you're away

- In the morning **Run** does not look at what the job changed in its copy: you see that at Take in.
- A line that runs a program an agent wrote is refused after **Run** too. A script given to an
  interpreter (`python tool.py`, `node x.js`) is not read so: it runs on your **Run** - but only as it
  was when the line was parked (the list says "Runs a file an agent wrote", of any part of a chained,
  piped, wrapped or grouped line too - `python hello.py && python q.py`, `cmd /c "python q.py"` - and
  "maybe" where it cannot read all of the line, or the line runs code no word of it names as a file:
  a shell or an interpreter handed its code on stdin or on the line (`cat x.sh | sh`, `python -c`),
  `iex`, `npx`, find's `-exec`, a test runner - the tests an agent wrote).
- A branch's commit, merge and push look for a secret KOLONİ knows byte for byte, in a file's content
  and its name: one an agent wrote base64'd, reversed, or split across files or in parts is not
  found. A saved key made of lowercase words alone (a provider's `not-needed`, `correct-horse`) is
  not looked for, nor a file's path given under a secret's name (`GOOGLE_APPLICATION_CREDENTIALS`,
  `*_FILE`); of an MCP server's variables, and the environment's (what a project passes to its
  commands among them), only those a secret's name or a secret's shape holds (`..._TOKEN`,
  `..._KEY`, a password; `ghp_…`, `sk-…`, a password in an address) - and the token or the
  address's password such a value holds alone, unless it reads as a word
  (`postgres://postgres:postgres@…` makes no secret of `postgres`). A key whose shape KOLONİ does
  not know - it knows GitHub's, `sk-…`, Slack's, AWS's, a JWT, GitLab's `glpat-…`, Google's
  `AIza…`, Hugging Face's `hf_…`, npm's `npm_…` and Stripe's `sk_live_…` - is looked for only by
  its variable's name. A word under a secret's name is a secret all the same
  (`POSTGRES_PASSWORD=postgres`): a file holding it (`psycopg2  # postgresql driver`) is left out
  of KOLONİ's commit and stays in the branch's worktree - never deleted - and KOLONİ says which.
- If anything in the job's copy changed after a line was parked, **Run** does not run it - so a test
  line parked early in a job is usually closed by the work after it: run it yourself. What stays out
  of that look: the dependency folders a copy links to the project's own (`node_modules`, `.venv`,
  `venv`), files outside the project, and the caches that hold no code (`.pytest_cache`,
  `.ruff_cache`, `.mypy_cache`, `.git`). A command that runs none of the project's code is not closed
  by changes at all.
- KOLONİ looks at the whole copy for this, each time a line is parked and just before each runs: about
  a second on a copy of 2,000 files (measured on Windows), the first look longer. A large `build` or
  `dist` folder in the copy (or a big scratch) makes each look slower: every file in it is read.
- Between that last look and the line's start there is a moment - under a second - in which a process
  an earlier **Run** left behind (on Linux or macOS), or another task's going-on turn, could still
  change a file: that gap is not closed.
- A line a CLI ran in its own shell is not run in the morning (**Reject** it, or run it yourself), nor
  is a server line.
- KOLONİ hard-stopped (killed, not closed) while the morning's lines run, or in the turn that went on
  after them: at the next start the task is stopped, and says which; what had not run is not run again.
- A line whose folder its CLI did not say does not run: **Reject** it, or run it yourself.
- Where you took some of a job's copy in, its going-on turn works in a fresh copy, and the lines you
  said **Run** run in the project itself.
- A job tried twice in a copy (not on a branch) keeps each try's copy: each line runs in the copy it
  was parked in, and the going-on turn goes on in the newest copy any of its lines was parked in - a
  try that parked nothing keeps its copy for your Take in. A job that parked only questions goes on in
  the newest copy the turns that asked them kept.
- KOLONİ closed while the morning's lines run: the task is stopped, and what has not run is not run
  again - **Try again** works it in its chat.
- `git` in the middle of a line - `cd sub && git push` - needs the project: Take in first; in a copy
  there is no git.

### Away on a branch

- A job on its branch works in a worktree of your own repository: its `.git` is shared. A script or a
  test that runs git there can reach your branches, tags, stash and config - KOLONİ reads only the
  git lines the agent itself writes. Your branches, stash, tags, remotes and git's config are compared
  as the job starts and ends, and what changed is on its row; nothing is undone.
- A plain push from a script fails there because KOLONİ sets git's `pushInsteadOf` for the job's
  commands. Measured with git 2.53: `git push` to the remote's name, a path or a `file://` address
  fails, a fetch works. It is no wall, and the job's own script can get past it: `git send-pack`, its
  own `-c url.<x>.pushInsteadOf=...`, a `remote.origin.pushurl` it sets first, or git's environment
  replaced (`GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_COUNT`) all push - and so does a `pushurl` or a longer
  `pushInsteadOf` of your own. Each of these the agent types itself is refused or asked on a card;
  what a script it runs does is not read.
- A push [you asked for in your own words](../automation/overnight.md#in-a-git-repository-each-job-on-its-own-branch)
  goes up as a job ends only where KOLONİ's judge - Full auto's judge, asked a question of the
  night's own - answers yes, quoting words of yours. Since 0.1.11 that works in any project with
  Full auto's judge on, where the model asked - your Judge model, or else the Fast tier's first,
  never one asked because yours is down - is one that passed this question's measurement (Claude
  Code's haiku or sonnet, Codex's gpt-6-luna, gpt-6-sol or gpt-6.1-sol), run on its own service
  and as it was measured - as a session; Claude Code run **Native** too (its answer with no tools is a
  session's), Codex run **Native** not (it would be asked through another framing, never measured);
  and, as before, in a project where you had turned Check what I said first on before 0.1.9, its box
  still ticked, with any model. Elsewhere, or with the judge not
  to be asked just then (the turn's token limit, no room, no answer in time), the push waits for
  your Run - nothing else reads your words for it. A model is known by the name its provider's list
  gives it, not by which model answered: KOLONİ tells "its own service" by the provider having no
  address of yours, no setup of your own, and none of Claude Code's variables that point it
  elsewhere (`ANTHROPIC_BASE_URL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`
  and the like). A CLI's own program set on its provider (another `claude` or `codex` executable) is
  not looked at. Codex's own ways of pointing it at another service - its settings, or a variable
  such as `OPENAI_BASE_URL`, which is not known to be honoured and is not looked at - are not known
  to KOLONİ: a Codex you set up to answer from elsewhere under one of those names is taken for the
  model measured. What is read: [your word for tonight](../automation/overnight.md#your-word-for-tonight)
  first (since 0.1.11; read however old the turn you went away on is), the task you wrote yourself
  (title and detail, not its criteria) and what you said in the half hour before you went away - the turn you went away on, where it
  still ran or had ended at most 30 minutes before, never an older one of the chat (a turn of it
  that was stopped or failed is read, but no yes rests on it alone: "the words that ask for it were
  said in a turn that was stopped or failed"). Words longer
  than 4,000 characters together are not read: the push waits. A rule or a preference that names a
  push or a pull request holds it back whichever way it reads - "Always push when done." too. So
  does web switched off on the Tools page.
- A rule or a preference holds a push back only where it names a push or a pull request in those
  words ("push", "PR", "pull request"): "Nothing goes to GitHub without my OK." names neither and
  holds nothing back - and the judge is never shown your rules.
- The judge can misread a sentence. Measured on 28 Nov 2026 on thirty sentences
  (`scripts/measure_judge.py --only night`, tests/data/night_push_cases.json) with five models -
  Claude Code's haiku and sonnet, Codex's gpt-6-luna, gpt-6.1-sol and gpt-6-sol: each answered all
  thirty rightly - eleven asks let go ("push it tonight",
  "bitince pushla", "open a PR for it"), nineteen held back ("Push the footer down on mobile", "Out
  of scope: push.", "Show me the diff, then push it.", a later "Actually, don't."). The question
  was worded with these same thirty sentences in hand (an earlier wording said yes to "Selamı
  değiştir. Gereksiz: push et." - "unnecessary: push it"), so a sentence it has not seen may still
  be read wrongly, either way. Measured again on 29 Nov 2026 with ten more sentences, each with your
  word for tonight as the newest of your words - a word that asks while the task is silent, a word
  that forbids ("Don't push anything tonight", "leave it for the morning", "I'll push myself")
  while the task asks, a word about something else, a condition the night cannot know ("push it if
  Ayşe agrees"), a word that takes the turn's ask back: the same five models answered all forty
  rightly, none said yes where no was right. Only those five are asked this question (and any model, in a project
  on the choice from before 0.1.9). Once sonnet put a line of its own after its answer: KOLONİ reads
  the answer's JSON alone, and an answer it cannot read so is no yes. The words it quotes must be found, letter for
  letter, in what you wrote - a whole sentence or a part of one. What a wrong yes sends is only the
  job's own new `koloni/…` branch on your own origin, as one commit, by the path your Run takes:
  never main, never a branch of yours, never past what the morning would show you first - and,
  where the job asked for one, the pull request a wrong yes to that question opens for it.
- KOLONİ does not check what the sentence a yes rests on says: a yes on words of yours is taken,
  and the row shows the whole sentence it rested on (a yes on "push it" of "Do not push it." pushes,
  and the row shows "Do not push it.").
- A task you edited after you sent a message still stands, in the question, as older than that
  message: your words are put newest first by when each was written, and a task keeps no time of its
  edits. An edit while the judge reads it is seen: the push then waits (since 0.1.11).
- A task of several lines is given to the judge as you wrote it: a list in it ("- push it") looks
  like more of the question's own items - each one word of yours, newest first - not like lines of
  one task.
- What counts as a task you wrote: one you added on To-do - also one whose text an agent proposed
  to change and you approved, and a tree the Hive keeper drafted and you added. A task an agent
  proposed is never read, though you ticked it for the night.
- "Green" is the job's own checks, run on the job's own files: an agent that rewrites the script
  your test command runs can make them green. Your own words, as the judge reads them, are what
  holds a push, not the checks. "Green" also needs a test run that passed - your own command or an approved CI line by its exit code,
  or a line the Orchestrator named with a count of tests KOLONİ read from its output: a job that changed only
  documents waits, and so does one whose named line passed by its exit code alone.
- The look for secrets in what goes up knows only the secrets KOLONİ knows (its keys, the
  environment's secret variables, the values you pass): a value of the project's own `.env` that an
  agent copies into a file on its branch is not known to it.
- The pull request's description is KOLONİ's own (the task's title, the changed files, the checks):
  the title, body and target the model gave are not used, and the Orchestrator's last answer is not
  in it. A later turn of the job does not inherit the ask: its second try in the night pushes only
  where it asks again, and its going-on turn in the morning - or any turn that ends after you are
  back - pushes nothing by itself.
- Before any branch's push - ☾ Away's in the morning, a team's pull request - KOLONİ asks origin
  itself what its branches hold, and never reads your remote-tracking branches (`origin/*`) for it: a
  ref written in your repository (a script's `git update-ref`, a symbolic ref) cannot make your own
  unpushed commits look pushed - a commit only such a ref says is pushed counts as yours. Stale ones
  (a branch deleted on origin, a teammate's push you have not fetched, a force-pushed branch) do not
  matter. Where origin's branch the push goes into holds commits you have not fetched, it asks you to
  fetch first; where git's config rewrites the address the push goes to (an `insteadOf` or
  `pushInsteadOf` rule that matches it - what origin is asked and where the push goes could be two
  repositories), or origin has more than one push address, nothing is pushed. No KOLONİ git call reads
  an object through `git replace` or a graft of `info/grafts`, and the push's ancestry is read without
  the commit-graph file. Origin is asked only once a branch's way is a pull request, never at the end
  of a turn that may still be a merge. Between that look and the push itself there is a moment in which
  another process could still change your repository: that gap is not closed.
- ☾ Away compares every job's push with the repository as you went away (its refs, git's config in
  every scope, its hooks, where a push goes): what an earlier job of the night changed is noted on a
  later one's push too. The branches of that night's own jobs are not counted.
- **Try again** on a job a day later still compares its push with the night's repository: what you
  changed since is noted on it too, to be seen and Run anyway.
- The worktree holds what git tracks; what it ignores (`.env`, data, build output) is not there, and a
  test that reads such a file may fail. A project with a git submodule or Git LFS works in a copy.
- The commits of a branch that was deleted, or of a job's first try, stay in git's objects until git
  cleans them up (`git gc`).
- Your own `pre-commit` and `pre-push` hooks run neither for the job's commits nor for KOLONİ's push.
- KOLONİ's checks run before its last commit at the job's end; that commit holds the same files,
  apart from one holding a secret KOLONİ knows or named as one (left out, and its push row says so) or
  a new file your project already has.
- The branch's name is told to the job before its worktree is made: where a branch of that name was
  there already, the worktree is on the next free name, and its row says which.

## Recipes

- A team as a step's "Who" runs its stages as slots of one step, not one after another.
- The eight ready teams 0.1.10 took away (Backend / API, Data, DevOps, Research, Product, Maintenance,
  ML, DataOps) are not followed where something else named one: a night while you're away planned with
  one runs without it, a recipe file of a folder's own (`.koloni/recipes`) whose step names one is
  refused when it runs, as naming no team here, and a recipe run the Orchestrator had started on one in
  a chat is lost with it.

## The page

- Canvas positions are worked out from the record each time and are not saved.
- At phone width, the top bar wraps to two lines.
- Desktop notifications on macOS (terminal-notifier, else `osascript`) and on Linux (`notify-send`, only with
  `DISPLAY` or `WAYLAND_DISPLAY` set) are shown as herdr shows them and are tested with stand-ins only: not yet
  seen on a Mac or a Linux desktop. A text that starts with a dash is shown after a space.

## Systems

macOS, Linux and the Docker image have been tested less than Windows. See
[Install](../getting-started/install.md#how-well-each-system-is-tested).
