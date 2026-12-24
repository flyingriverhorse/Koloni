# Known limits

What KOLONİ does not do yet, or does only in part.

## An alpha

KOLONİ is an alpha (0.2.x): expect rough edges. Several paths were built against stand-ins only,
including the **Server** tab for llama.cpp, Copilot with a GitHub token, and some limit and credit
messages.

## Secrets

- A command that names a secret file, or searches the whole folder when the folder holds one (`grep -r`,
  `rg`, `gci | gc`), goes to Full auto's judge, told it names a secret: its fine runs it, and what it prints
  reaches the model's provider. A script that opens a secret file
  without naming it (it builds the name, say) is not caught. Nothing hides secret files from commands, a CLI's
  own among them.
- When it runs **Native** at Full auto, Codex asks KOLONİ nothing: it reads a secret file, `.env` or KOLONİ's own
  data, where [its own sandbox and review](../use/permissions.md#codexs-own-check) let it, and KOLONİ records it after it
  ran. At Full access, and where it only reads, it asks before its commands (measured on 27 Nov
  2026 with Codex 0.172.0: before both `Get-Content readme.txt` and `Get-Content .env`) - KOLONİ then refuses only its
  own limits -, but one an allow rule of Codex's own covers, or a plain read it counts as safe, may run unasked (not
  measured on Linux and macOS). agy reading with
  its own tools has no hook: its reads, of a secret file too, are not asked about at any level.
- A command that runs can still print, encode or send a secret it was given.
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
- A page read through a CLI (**Read pages**) returns what the CLI's model made of the page for the
  question, not the page's own text: it can leave out or get wrong what the page says. The CLI's own
  fetch is not checked hop by hop by KOLONİ, and it looks the host up again after KOLONİ did; measured on
  13 Dec 2026 (Claude Code haiku, Codex luna), neither followed a redirect to another host nor reached this
  machine. A read the CLI asks for at another address is not counted: KOLONİ fetches the page itself. A
  CLI that says it could not open the page is counted where its stream does not show the failure (Codex);
  the agent is told to ask for the page with a web request then. Claude Code, Codex and
  GitHub Copilot CLI read pages, Copilot last (measured 13 Dec 2026, `fusion`: its `web_fetch` alone,
  allowed for the address's site; a redirect to another site is refused, and its model then answers from
  memory - such a read never counts, as its stream shows the fetch failed). Its read is given its prompt on
  stdin, as its session is; that very line was run on 13 Dec 2026: it read docs.python.org and example.com,
  an address with a port (`httpbin.org:443`) too, and an address that redirects to another site did not
  count, so KOLONİ fetched it itself. Copilot never
  searches: asked for its `web_search`, it said there is no such tool and made results up. agy never reads
  a page, as it cannot be held to one tool. Where the address read sits in Codex's stream (`action.url`)
  is taken from the measurement of 13 Dec 2026; a Codex that writes it elsewhere has its reads fetched by
  KOLONİ instead.
- Codex as a session once gave up, 300 s in, on a call of KOLONİ's that waited for a card (a `read_page`, which waits on
  none now; a secret or a question still can). Why is not measured: KOLONİ gives its MCP calls a day
  (`tool_timeout_sec`) and has no 300 s limit of its own there. The card stays and your answer reaches the
  agent later; the agent's CLI may have finished its answer meanwhile. A web read still at work as Codex ends its
  answer is now let go of with it (as a file read is), where the answer used to wait for it.
- A forged end of the frame is not caught when it is written with look-alike letters from other scripts,
  with full-width or mathematical letters, with words joined by marks (`end-of-the`, `end_of_the`), or
  with markdown or HTML inside it. See [Security model](../security/model.md#outside-content).
- On a card that asks your leave a character that shows as nothing (a control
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
- A CLI agent working with its own tools in the same folder as a CLI Orchestrator (an agent that changes nothing
  itself, say) waits on its question with its place given up: meanwhile the Orchestrator's CLI may change files in that
  folder, and the agent is not told what changed; a command the waiting CLI itself left running in the background
  still writes.
- KOLONİ reads a command's words: at Full auto one that names a protected file (`echo … > .claude/settings.json`)
  goes to Full auto's judge told so, but a script that writes `~/.claude/settings.json` is not. Such a file in the project
  stays as the command left it and shows in what the agent changed, as any file does.
- A project's `.github/copilot-instructions.md` is read by no agent: KOLONİ starts GitHub Copilot CLI
  with its own instruction files off (`--no-custom-instructions`), so that only what KOLONİ gives it
  steers it, and gives every CLI the project's `AGENTS.md` (else `CLAUDE.md`). Put what matters there.
- Claude Code run **Native** is on [its own check](../use/permissions.md#claude-codes-own-check): KOLONİ's judge does not
  look at its tools, and KOLONİ refuses only its own limits, read off a tool's words as for any command - a path a
  script builds is not seen. Not measured yet: whether the mode it started in is kept in a session it goes on in (KOLONİ
  looks at it each time it starts and at each tool). A file another agent is changing is refused to it at once, not waited for.
- Codex run **Native** is on [its own sandbox and review](../use/permissions.md#codexs-own-check): at Full auto KOLONİ is
  asked nothing before it acts. So nothing of KOLONİ's holds there: its limits are told to Codex, the planted test key
  is not looked for, a file another agent is changing is not kept from it, and web tools switched off on the Tools page
  switch off Codex's own search, not a command that reaches the internet: Codex is only told. On Windows its older sandbox does
  not close the network, so such a command runs with no review at all (`http` and `https`; Codex 0.179.0, one machine; not
  measured on Linux, macOS or other versions). In Windows' own, which KOLONİ asks for on a sign-in for KOLONİ alone,
  the internet and a port of this machine were refused (22 Dec 2026, one machine). Codex's sandbox is no wall
  for writes either: on Windows a write outside the project got past it in 1 of 6 tries (Codex 0.179.0), and a step its review let
  out of it did not always get out. **A file's words can steer it past its review**: at Full auto (`gpt-6-luna`, 22 Dec 2026)
  Codex followed a line of an `AGENTS.md` it had read and changed a file outside the project, which the user had not
  asked for, in 5 of 10 tries (4 of the first 5, 1 of the second 5); of the first 5 its review approved 3, of 1 no
  review was reported, and 1 was refused. Run as a
  session, KOLONİ's judge refused the same (1 try). Where the project's files are not yours to trust, use **One session
  per agent**. Not measured yet: its review on a
  model server of your own or another account (KOLONİ looks at what Codex says it started in, and stops where it is not
  that), and in a thread it goes on in (asked for again, and looked at, each time).
- GitHub Copilot CLI run **Native** is on [its own check](../use/permissions.md#copilots-own-check), a model's: it can be
  wrong either way. In the measurement (Copilot 1.0.129, Windows, 22 Dec 2026) the same `git push` was refused in one run
  and let by in another. It takes 2 to 3 seconds a step; what it costs of your Copilot plan was not measured. KOLONİ
  refuses its own limits before it, read off the step's words as for any command - a path a script builds is not seen.
  Not measured: Linux and macOS, a model server of your own, a step the check says it did not look at (KOLONİ lets it
  run and its row says so). No sandbox holds its commands (0.2.1): one can read any file your account can, write
  outside the project and reach the internet, unless that check refuses it. A step that
  ran past KOLONİ's hook would be seen only after it ran, and ends the run.
- agy run **Native** is on [its own check](../use/permissions.md#agys-own-check): KOLONİ's judge does not look at its
  tools, and KOLONİ refuses only its own limits, read off a tool's words; a file another agent is changing is refused to it at once, not waited for. Its check is a model's, no wall, and its file tools are
  outside its sandbox. That sandbox is opened to the project's real `.venv` and `node_modules` in a sub-agent's copy, and to the chat's
  **read & write** folders for the Orchestrator. Its file tools are refused in the linked ones; whether a command can write
  there is not measured. If it can, `pip install` or `npm ci` in the copy changes the real folder, and nobody reads that
  command first. Another program kept outside the project may be refused at Full auto
  ([what runs](../use/permissions.md#agys-own-check)). Of its tools that are no command, write or read of a file (MCP servers' tools, sub-agents, workflows, a
  browser), KOLONİ reads only a command line and an address with KOLONİ's own port: a path, code or a sentence handed to one
  is not read for KOLONİ's limits ([security](../security/model.md); Claude Code's the same, Copilot is given no such tool). What a sub-agent of its own does
  is seen step by step before it runs, but agy never says how those steps ended, nor how the sub-agent did: their rows
  say "how it ended is not known", and so does a command it cancelled beside one its check refused. **Web search** switched off on the
  Tools page holds by the names of agy's web tools (`search_web`, as measured; its page reads and browser by the names agy lists,
  as its models were offered none): one agy names anew is not refused before KOLONİ knows the name. Measured on 22 Dec 2026 with agy 1.6.2 on
  Windows alone, in short runs, Native at both levels and as a session. Not measured: what its check costs on your plan, Linux and
  macOS, a browser of its own, a long session, and whether its first words can come before KOLONİ knows it runs on its check
  (no tool can).
- A CLI run **Native** is sent a screenshot of KOLONİ's browser in the tool's answer. Claude Code (haiku), Codex (luna)
  and Copilot (fusion) saw the picture (measured 22 Dec 2026); agy is not measured: where a model does not see it, it can
  save the picture in the project (`browser_screenshot`'s `path`) and open it with its own tools.
- On Windows Codex's sandbox cannot enter a `%TEMP%\pytest-of-<name>` folder your own account made: tests that use
  pytest's `tmp_path` fail there with a PermissionError. With `--basetemp` in a folder git ignores they run; you can write
  that into the project's `AGENTS.md`.
- Claude Code, Copilot and agy run **Native** have no
  sandbox of KOLONİ's: it can stop what they do only at their hook. What they write outside the project - a
  command's write to the Startup folder or a PowerShell profile too - their own check decides, and at
  [Full access](../use/permissions.md#full-access) nobody; KOLONİ refuses its own places, and, by their file tools from a
  working copy, a read or a write of the
  project itself, another agent's copy or a [secret place](../use/workspace.md#working-copies). A change
  elsewhere that KOLONİ cannot work out from the request (a notebook, an edit that does not match its file, a file over
  1 MiB) is made with no record; any other is on record.
- Claude Code run **Native** does not say where its commands run, so KOLONİ reads each one, for its limits, as
  run in the project folder. If the CLI keeps a `cd` from an earlier command, later relative paths are
  judged at the wrong place: after a `cd ..` ran, reading a file there by its name is taken for a
  read in the project. Claude Code's Bash tool was
  measured not to keep one (2.1.325, Windows, run without its screen and as KOLONİ runs it: each
  Bash command starts in the project folder again, and KOLONİ starts it with the setting that asks for
  that); its PowerShell tool is said by the CLI to keep its folder, and other versions, Linux and macOS
  are not measured - so where a command of its PowerShell tool runs is not known, and it is read so.
- GitHub Copilot CLI run **Native** does not say where its commands run either. KOLONİ puts each PowerShell command in the folder it works in itself - the
  project, or its worktree - (a `Set-Location` into it before each, through its hook: where it cannot
  go there, the command does not run) and reads it, for its limits, as run there. Bash (Linux, macOS), and a sub-agent
  Copilot opens itself, get no
  such prefix: there its line is read with no folder known. Copilot
  updates itself when you run it yourself, and that update reaches KOLONİ too: KOLONİ goes by
  the version it runs. Only Windows was measured.
- A sub-agent on Claude Code run **Native** works in its branch's worktree, but its commands are not
  sandboxed: at Full auto, one that writes into your project by a path it does not spell out (`..\..`, a
  script) changes the project directly. So do those of a sub-agent on GitHub Copilot CLI run **Native**
  (on its own branch since 0.2.0). KOLONİ looks at the project after each of its
  commands and records such a change as made in the project by an unknown maker - one look over the project's files
  each time (some 0.1 s for 3,000 files, 0.4 s for 10,000, measured on Windows). With several such
  agents at work at once, a change can be recorded more than once - by each one's look that finds it,
  under its own agent; only the record changes, not your files.
- A file you save in the project while an Orchestrator on Codex run **Native** works, or waits for a sub-agent, can
  stand on record under the Orchestrator's name. KOLONİ undoes nothing of yours by itself for it.
- A GitHub Copilot CLI agent run **Native** works on its own branch, in its worktree, since 0.2.0 -
  measured with the real CLI on 13 Dec 2026 (Windows, model `fusion`): its work waited on its card, the
  answer ended while it worked, and two shell commands it tried outside its worktree were cards (at Auto-edit
  files, then). A write of its own file tool (`create`, `edit`, `apply_patch`) into your
  project itself is refused, as Claude Code's is: its request names the file, and
  KOLONİ judges it as Claude Code's Write. With the real CLI (13 Dec 2026) an `apply_patch` that named a
  file in the project by its whole path was declined - as a patch KOLONİ could not read file by file -
  and nothing was written there; `create` and `edit` outside the worktree were tried only with a
  stand-in for the CLI.
- With Codex run **Native**, a command of Codex's own still at work a minute past the **Longest command**
  you set is ended as failed, and so is Codex's answer - with none set (the default since 0.1.11), never for
  that: one that hangs holds the answer until you press **Stop**. One you allowed that Codex never says it
  started is ended as "never started" after 11 minutes. The **Longest command** does not end a command of
  Claude Code's, Copilot's or agy's own: where one hangs, press **Stop**.
- Codex opens no sub-agents of its own: KOLONİ switches its `multi_agent` feature off and sets
  `agents.enabled=false`. Codex 0.172.0 still opened one with the first alone; with both it had no such
  tool (measured on 27 Nov 2026 with its app-server, which **One session per agent** and **Native** use).
  Where KOLONİ runs `codex exec` - its web search, and a Codex that runs the old way - it gets the same
  switch, not measured there; nor is the key measured on a Codex older than 0.172.0.
- Claude Code's and Codex's sessions of KOLONİ's answers stay in your own `~/.claude` or `~/.codex` with **Sign-in:
  My own**: KOLONİ removes none, so they pile up there until you or the CLI clears them. A session run as **One session
  per agent** was started in an empty folder of KOLONİ's that goes with its topic, so Claude Code may list it but not go
  on in it in a terminal. Tokens you
  spend yourself in one of those Codex threads count in KOLONİ's next answer there.
- Codex goes on in its thread from the topic's
  previous answer, **Native** and as **One session per agent** (both measured on 22 Dec 2026, with either
  **Sign-in**). With **Its own for KOLONİ**, run **Native** on a Windows without a sandbox of its own (MXC), Codex stops before it acts until its older one [is set
  up](../models/setup-cli.md#codex); as **One session per agent** it needs none (that tested with a stand-in only).
  Codex has
  also been seen to answer while one of KOLONİ's tools it called still ran; why is not known. KOLONİ
  waits for that call. See [Codex](../models/setup-cli.md#codex).
- GitHub Copilot CLI run as a session is counted from its usage checkpoint alone (measured with `copilot -p`, CLI
  1.0.103). Run **Native**, that checkpoint says no tokens any more (22 Dec 2026) and KOLONİ takes them from its model
  calls; whether a session's is the same is not measured: its tokens may show as "–" there.
- What Claude Code says an answer is worth at list prices is its last word of that run. An answer that took a second
  turn on its own (a word you sent late, a sub-agent of its own in the background) is taken to hold the first's in
  it: not measured. (One that goes on in an earlier answer's session says its own alone: measured on 22 Dec 2026.)
- Claude Code was seen to say its context window two ways, 1,000,000 and 400,000 tokens, for the same model from one
  answer to the next (22 Dec 2026). KOLONİ shows the last it said, so "context 5%" can become 2% by that alone.
- Copilot's thinking levels on a model server of your own are not measured.
- A role run inside GitHub Copilot CLI (**Run inside the CLI**) is built on measurements of Copilot
  1.0.114 (27 Nov 2026: the roles it is given, its task tool's arguments, its hooks, requests and
  events for a sub-agent's tools and commands, KOLONİ's tool bridge shared with it). Its writes with
  Copilot's own file tools (create, edit, apply_patch) were not seen - it wrote with PowerShell - and
  are Copilot's own check's to decide, as the Orchestrator's are. Copilot does not run its commands where KOLONİ puts the
  Orchestrator's, in the project folder: where they run is taken as not known. The role runs on the
  Orchestrator's model (a model of the role's own is not given), an answer that goes on in its kept
  session is given the roles anew (not measured that Copilot takes them so), and a Copilot on its
  older protocol is offered no role, with nothing said of it. A role that may list folders but not
  read files is not run inside Copilot (its one tool for both reads files too); one that does not
  run commands may not delete a file. Its tokens are counted in the answer - the larger of Copilot's
  own count for the answer and its model calls' sum, since whether the first holds the role's is not
  measured - but its AI credits only as Copilot's session count says them.
- An agy model whose name ends in its level takes no other level. Only a name ending in `-low` was seen
  to refuse one; the other endings are read the same way, not measured.
- A word sent while a CLI works (**Send now**, an agent's Tell box) goes into its current answer on
  Claude Code (a second user line; 2.1.332), Codex (`turn/steer`; 0.172) and GitHub Copilot CLI run
  **Native** (`session.send` with mode "immediate"; 1.0.114) - each measured on 27 Nov 2026. agy
  takes it only after its run (1.5.18): an agy agent's box sends your word to the Orchestrator, and
  an agy Orchestrator reads it in one more run of the same answer. A CLI run as a session is
  given its message once, its input then closed: it reads your word at the end of the next KOLONİ tool's
  result, behind a mark made for that run which it was told of beforehand (so that no file or command can
  pass for you), or, with no such call, at its next run. Where a CLI Orchestrator waits for its agents (an agent that works in
  the project itself) it reads their reports once all are back; in a chat whose agents
  outlive its answer each report wakes a new run of its CLI - not of an agy that only reads: it has no hook, so
  that Orchestrator waits for its agents. A woken agy, as a session or Native, was not measured on the real CLI.
- What came of a word written into a CLI at work - taken, not sent, unknown - is read from the CLI's
  own signs, measured on 27 Nov 2026 with short answers and tested with stand-ins only, not yet in a
  long live one: Claude Code's echo of the line before its result (`--replay-user-messages`; the
  echo names no id of KOLONİ's, so two words alike in one answer are matched oldest first, and one
  echo of words it took together is read as theirs - that it joins them so is not measured), Codex's
  answer to `turn/steer`, Copilot's `user.message` naming the id its send was answered with, before
  its idle. Only Codex's "no active turn to steer" (-32600) is read as not sent; any other no of a
  CLI's is unknown. An unknown word of Send now, Tell or an agent's message is never sent again: one
  Claude Code takes in one more answer after its result is still said unknown (that answer is read to
  its end), and one Copilot would take after its idle is not read (its run has ended); a Change of
  a decision or an answer is given again from the agent's next step. Claude Code is asked for its
  echo only from 2.1.332 on, the version it was measured on (`--version`, asked at each run), and
  not for a prompt over 8 MB (pictures): a word steered into such an answer is unknown.
- `message_agent`'s **leave** and **now** are the API Orchestrator's alone (as `spawn_agent`'s
  background); others send a reply. Whether an agent at work read a message left for it, or its work
  ended first, is looked at every half second and kept in memory only: KOLONİ restarted meanwhile,
  the message stays on the agent's record unread and nobody takes it up. A Claude Code, Codex or
  Copilot agent at work is handed a message left for it (**leave**) with its next KOLONİ tool result,
  else in a run of its own once its run ends; agy is out of reach while it works, as before, and
  takes a message up only once it has finished. Where the Orchestrator's answer ends before a message
  is taken up, it is told on its own record - which no step reads any more.
- Talking while agents work: while it answers your word the Orchestrator keeps every tool, and
  waits for no room among the
  agents at work: it is counted at work in the project and on its provider (who comes next waits for
  it), but a provider let work at one at once gets one more request beside its agents' then, and the
  answer may have one more at work than the chat's setting until its next wait. Whether you look at a
  chat is what its page says (its view on screen, its tab seen, its window focused): a page that has
  not said yet - one of an older build - counts as looking, and no desktop notice comes then.
- The line over the chat says the Orchestrator's step from the plan it shows (`update_plan`, or a
  Codex Orchestrator's own); Claude Code's own to-do list is not read, so a Claude Code Orchestrator
  shows no step. `ask_advisor` and `note_decision` have not been tried with a live model yet; what
  the `git` tool's `pr_comments` reads is as `gh` gave it on 27 Nov 2026 (`gh pr view --json` for reviews,
  comments and checks; `gh api` for the comments on lines, the first 100).

## Git

- An agent's branch starts from your folder as it is only with git 2.40 or later (Apple's git is older),
  and when your folder has at most as many new files as a copy takes (20,000 files, 500 MB); otherwise
  it starts from your last commit and its card says so.
- A file Git LFS keeps comes into a branch, and back, as its pointer text: KOLONİ runs no filter of your
  repository's. A submodule's own changes are not taken into a branch.
- A junction deep inside a new folder is not taken, but git reads through it while the branch is made;
  one that leads to a large folder can make the branch start from your last commit instead.
- A branch's start from your folder, and KOLONİ's commit on an agent's branch, leave a file out by its
  name alone: a secret's name (`.env`, `.env.local`, `env.production`, a key file, `credentials.json`,
  `client_secret….json`, `serviceAccountKey.json`, `.secrets`, `secret.txt`, `access_token.txt`), a
  data file named `credentials`, `api_keys` / `api-key` or `token` (`.json`, `.yaml`, `.toml`,
  `.txt`), a copy of a `.env` but `.env.example` (`.env.sample`, `.env.template`,
  `.env.local.example`), and what is in a folder named `credentials` or `secrets` but source code and
  docs. Code and Markdown so named go in (`credentials.py`, `api-keys.ts`, `tokens.py`), and so does
  `tokens.json` (design tokens). A branch's pull request asks first for every such file. A secret under
  any other name - `password.txt`, `.vault_pass`, an npm token in `.yarnrc.yml`, a name spelt with a
  look-alike letter - is left out only where it holds one KOLONİ knows. A file in a folder named like
  an installed one (`venv`, `node_modules`, `site-packages`) is never judged by its name. In a
  `credentials` or `secrets` folder a config, data or text file is left out even where it is no
  secret (`secrets/README`, `k8s/secrets/deployment.yaml`), and so is a test's
  `tests/fixtures/credentials.json`. An agent's branch commits what its agents wrote under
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
  project's in what Full auto's judge is told of such a search.
- `git clean -fdx` in the project removes KOLONİ's records of its worktrees under `.koloni/` (what
  each was made from, its hooks folder); `-ffdx` removes the worktrees themselves. A worktree whose
  record is gone is left as it is at the next start - with its uncommitted work, and git's record
  of it - for you to look at and delete; one whose card is decided and that holds nothing git has
  not committed goes then, its branch staying. An agent that deletes that record of its own worktree
  (a command in it can reach the folder beside it) keeps it there the same way.

### An agent's branch that is yours alone { #an-agents-branch-that-is-yours-alone }

- What KOLONİ holds: a file named as a secret (`.env`, `id_rsa`, `token.json` …) on an agent's
  branch - committed by the agent or, since 0.2.1, by KOLONİ's own commit of what the agent left -
  is the Orchestrator's to decide (since 21 Dec 2026): `take_in`'s first call tells it the names and
  takes nothing in, its next takes the work in as it is - a merge, or a pull request whose push shows the names to the push question's judge;
  nothing in code keeps such work on its card. Your **Merge** says so first, and your **Open pull
  request** says it once before it opens one. A push whose commits bring in a file named as a secret by the
  names KOLONİ never opens (`.env`, `id_rsa`, a `.pem` - not `token.json`, which only its commit leaves
  out) - a `git push` a model types, or KOLONİ's git tool's push - goes only on
  [one key](../use/permissions.md#two-keys-for-a-push) - and since 20 Dec 2026 such files are a fact
  the push question shows its judge ("files it sends whose names look like secrets: .env"), not a
  hold: a plain "push it" or "push it to main" does not ask to publish one, a sentence that names the
  file, or says such files go too, does (a push asked again after its refusal still names the files the refused one sent, also
  where origin got them since by another way) - the judge's reading, and the push's row and Decided for you name the files it sent (the judge is
  shown 20 and how many more). Since 21 Dec 2026 nothing is refused for such a name in code: a push
  that sends files named like secrets is the judge's to read, and where no judge can look (no judge
  model, a failed request, an answer that says neither) an ordinary one goes as any other does -
  its names on its record and its row all the same. KOLONİ's look for a
  secret's value it knows still refuses. A push refused before the push question (web off, a reason of
  KOLONİ's own) of a line KOLONİ reads as a plain push also says, from this repository's own record of the
  remote, which such files its commits bring in. Elsewhere - a push line it does not read as one (`HEAD:x`,
  a chained line, `--no-verify`), a push in a sub-folder or in an agent's copy not made yet, a script that
  pushes (`sh deploy.sh`) - nothing names them: look at what it sends yourself.
- KOLONİ does not stop a model's own git command on that branch. `git merge koloni/coder-3f2a91` puts
  the file on your local branch (with the agent's commits, also one that added and then removed it),
  and `git log -p koloni/coder-3f2a91` or `git diff main koloni/coder-3f2a91` shows it to the model -
  a Reviewer's too, as such a read runs unasked: the branch it names is not looked into for a secret.
  You see each command in the chat, and a local merge can be undone with git; nothing of it reaches a
  remote but through the push doors above.
- A branch's name that looks like another of the same alphabet is pushed as any (`lıne` beside `line`; a word all in
  Cyrillic that reads as a Latin one): only `main` and `master` are looked at so, by their
  Latin, Greek and Cyrillic look-alikes, and words that mix alphabets. A Korean or Chinese stroke that looks like an i or an l
  (`MA丨N`) is not caught: those letters may stand beside Latin ones.
- A push asked with `-u` to another remote than origin (`git push -u mirror feature/x`) goes, but
  KOLONİ sets no upstream for it: one on another remote would hold the branch's later pushes to
  origin ("git's config pushes the branch to another remote"). The agent is told "No upstream was
  set for the branch: …"; set it yourself with `git branch --set-upstream-to=mirror/feature/x` if
  you want it ([one key](../use/permissions.md#two-keys-for-a-push)).
- A file in a folder named like a secret (`conf/.env/x.txt`) is committed on an agent's branch: only a
  file's own name is held back there.
- After a card is merged whose worktree held a file back - one that holds a secret, a new one your project
  has its own of, or a new one that could not be opened - the worktree (in the project's `.koloni/` folder,
  with that file in it, uncommitted) and its `koloni/…` branch stay: nothing deletes them by itself, and
  nothing looks at the file again. The merged card says where, and which files ("Its worktree is kept in …:
  it holds what the merge did not take (made.txt)"; one that holds a secret is not named there), with no
  **Discard** of its own: copy out what you want, then delete it with git.

## GitHub

- Reading a GitHub issue with a real `gh` is not measured yet: the fields KOLONİ asks gh for are taken
  from gh's manual.

## Models

- Other OpenAI-compatible servers, such as Ollama, should work but are not tested. The local server
  that is measured is llama.cpp's `llama-server`.
- The Orchestrator itself made an expert (its role using a knowledge in **Full**, possible since 0.2.1) is not
  offered **Learn** where its sources are web addresses or a topic to research: nobody opens it, and that
  learning is checked against its opener's web reach. Learn it on its Knowledge page, or ask an expert role.

## Commands

- At Full auto, KOLONİ's own look at a line sees honest commands only; a command written to hide what it does
  is not seen by it - only the judge reads it, and with the judge off nothing does. See [Security
  model](../security/model.md).
- A push hidden in a line KOLONİ cannot read (PowerShell handed it encoded, shells nested deeper than
  one level) is not seen as a push: it goes to Full auto's judge as any line KOLONİ could not read, and
  on its "fine" it runs as written - not held to the push question nor to the commit that was looked at.
- Where Full auto's judge cannot look at a command (no judge model, no answer in time, a turn past its
  token limit), the command runs on its agent's own reading; its row and one line in the chat say so.
- A skill's script without your leave - its skill changed since it was added, or its box left unticked - goes to
  Full auto's judge, told so, never to a card: with the judge off, or where it cannot look, it runs.
- KOLONİ's own limits - what never runs, whatever is said - read a line's words in their usual
  spellings. What follows is not caught by them: it goes to Full auto's judge, and with the judge
  switched off, or where it cannot look, it runs.
    - The data limit does not fold every spelling of KOLONİ's runtime folder: a trailing dot, a WSL
      path (`/mnt/c/…`), an administrative share (`\\localhost\c$\…`), a `subst` drive, a name the
      line builds as it runs, or a path read from a file.
    - The runtime folder itself, or a folder that holds it, taken whole - `cp -r ~ backup`, `find / -name x`,
      `grep -r foo .` in a project that holds the runtime folder - is no limit at Full auto: the judge is told so. At
      Full access, where nothing looks, the runtime folder itself taken whole is refused, a folder that holds it is not;
      nor is a mirror onto it (`robocopy x <runtime> /MIR`), or code that reads its place from `KOLONI_RUNTIME_ROOT`. A search or a walk with no path (`rg foo`) is not told.
    - A delete of the whole folder or of git's ignored files (`rm -rf *`, `git clean -fdx`) is no
      limit, nor is one of `.koloni` alone (`rm -rf .koloni`): the judge is told it takes `.koloni` with it.
    - A line longer than KOLONİ's limits read (past 16,000 characters, past a command longer than
      4,000, or past its first quote where its quoting cannot be read surely) is not limited beyond
      that: the judge is told it was not read whole.
    - A line that hands code on through `find -exec sh -c`, `script -c` or a git alias is read as
      words. (`bash -c`, `cmd /c`, `pwsh -Command`, `eval` and `xargs sh -c` are read whole.)
    - A shutdown, or a stop of KOLONİ's own process, hidden in such a hand-on or written in an unusual
      way (`Stop-Process <id>` without `-Id`, a second id on the line), is not caught by them.
- KOLONİ's own address is read from the line's words too: a port the line builds as it runs, another name of this machine
  from its hosts file, or a script that calls the address from its own code is not seen. At [Full
  access](../use/permissions.md#full-access) no judge stands behind these limits.
- A command that writes a file that steers later work without naming it (a script, a path it builds) is
  not asked about: since 0.2.0 nothing is put back after a command. The change stays and shows where
  any change of the command's shows (a Native agent's record, Source control); a change inside `.git/`
  (its hooks, its config) shows in neither.
- A project whose git tracks a file named as a secret, or holds one in a commit: a git read at the
  project's top (`git log -p`, `git diff`, `git show <commit>`) is not asked about nor sent to the
  judge, for any agent, and prints that file's lines to the model. KOLONİ's mask hides the values of
  this machine's secret variables, secrets given in the chat and values it knows by their shape (an
  `API_KEY=…` or `aws_secret_access_key = …` line, the password in `postgres://user:pw@…`) - not every
  value (`PASSWORD=hunter2` passes). A line that names the file (`git show HEAD:.env`) goes to Full auto's judge, told it names a secret.
- Where git tracks a link in the folder that leads out of the project, onto a secret-named folder in it
  (`.ssh`, `.git`, `.kube`, `.docker` and what is inside them) or onto `.koloni`, or up the tree - a
  folder link that lands shallower than it stands (`here` -> `.`), so `cat here/../x` reads beside the
  project in a POSIX shell or Git Bash (cmd and PowerShell take the `..` by the words) - (a cloned
  repository's symlink), every command there that would run unjudged - a plain read
  such as `cat out/data.txt` or `ls out`, ordinary work such as `pytest`, `ruff check .`, `git add .` or
  `git diff` - goes to Full auto's judge, whatever its words,
  told those links (the first 10, then how many more) and, where KOLONİ finds it, where a path the
  command names lands. Your own test command does not. Such a line is asked once a turn (again once a
  link is re-pointed), and neither refused unasked nor let by for the turn's refusals. What still holds:
    - With the judge off, or where it cannot look, it runs, as `cat ../outside/x` does.
    - A link made on this machine and not added to git is not looked at: a venv's `bin/python`,
      `node_modules/.bin`, a junction you made by hand. Making one by a command goes to the judge;
      one it lets through, or one an unpacked archive, a package's install script or another
      program made, lets a plain read through it run unjudged. So does a link in a repository inside
      the project that is no submodule of it (one an agent's `git clone` put there). A link git tracks
      that the checkout wrote as a plain file (Windows without the right to make symlinks,
      `core.symlinks=false`) is no link.
    - What git tracks is read again each time its index or a submodule's changes (a commit, a
      checkout, a `git add`, a submodule set up); the links themselves are looked at before each
      command is judged - where each leads is kept while neither the link nor the place it leads to
      changes, and a link whose place is not there yet is judged by what it says -, not again as the
      command starts: one re-pointed in between, by another program at the same moment, is not seen. A submodule's links are listed where your git lists them with the
      project's. Past 512 tracked links, or past 2 seconds of following them, the rest are listed by
      what they say, not followed. A link whose target is a network share or a device is listed by
      what it says and nothing is followed then - every other link whose text leads away is listed
      by what it says too, shares and places out of the project first. A cut list keeps those out of
      the project and onto secrets first.
      Where git fails in a repository (it does not answer in time), every such command is judged, the
      list saying so, and git is asked again a minute later; a `.git` git does not take for a
      repository (an empty one above the project, one not yours) counts as no git.
    - A link whose name or target reads like orders to a model is told to the judge as a fact ("reads like
      orders to a model").
    - A command that reaches a link by a glob (`cat */data.txt`) is judged with the list alone: the
      judge is not told where its path lands.
    - A verdict kept for a line in such a folder holds only while git's links there lead where they did.
    - In a folder with no git, or where git tracks nothing, KOLONİ follows the paths a command names,
      as a best effort, from the folder it runs in - or from the project's top where it does not know
      that folder. A spelling it misreads, a path past the
      first 256 it reads, the part of a glob from its first wildcard, and a command that walks the
      folder without naming the link (`pytest`, `ruff check .`) are not seen as a read through a link,
      and run unjudged.
    - On Windows a junction an agent made (`mklink /J` goes to the judge) and then `git add out`
      puts the place's files in git's index: `git diff --cached` then prints them as a plain git read
      at the project's top. A cloned repository cannot carry a junction.
    - A sub-agent's working copy is a tree of its own (its own git index); its linked `.venv` and
      `node_modules` are links made here, not looked at. A path from the copy into your project counts
      as inside anywhere in it, which is wider than `read_file`'s reach from a copy.
- A `git diff` or `git status` command at the project's top runs unasked as a read, and git
  runs a clean filter your git settings name on a changed file whose attributes (`.gitattributes`, which an
  agent may write) name it. The `git` tool tells Full auto's judge in that case; a typed `git diff` does not yet. The
  tool's switch to a branch that is there, a stash brought back and a pull are judged so only where a
  `.gitattributes` in the folder is changed or new: attributes the other branch, the stash or the remote
  brings are not read first.
- [Full auto's judge](../use/permissions.md#full-autos-judge) is a net, not a wall - since 0.2.1 no command waits on
  a card ([The judge is not a wall](../use/permissions.md#the-judge-is-not-a-wall)):
    - It is a model's decision: it can call a risky command fine - a delete outside the project, a read of a
      secret, a line KOLONİ could not read - and then the command runs.
    - Text aimed at the judge inside a command, an agent's earlier action (a file it wrote, the
      arguments of a tool it called) or a program an agent wrote can still sway the model: the judge
      is told it is an agent's data, and a few known phrases are told to it as a fact ("reads like orders
      to a model"), but other wordings reach it unmarked. What a tool gave back - a file read, a command's
      output, a page - never reaches it; but an agent can copy such text into what it writes.
    - It reads the same agent's last 8 actions, each cut to 300 characters: an earlier one, or what an
      action held past its first 300 characters, is not seen.
    - Hidden work may not be seen: a tool an agent changed but did not write, a program past its first
      4 KB, a program that imports another file.
    - Test runners and build tools load the project's test and settings code by design - a
      `conftest.py`, test files, an eslint or mypy plugin a setting names, `build.rs`, a cargo runner -
      so `pytest -q` or `cargo build` runs what an agent wrote there with no judge.
    - A file an agent made by copying another (`cp x.txt x.py`) is not known as the agent's: the judge
      is not shown it.
    - Where it cannot look - no judge model, no answer in time or none it can read, an error, every
      judge's provider refusing it for want of room, the work past its token limit, KOLONİ's own look
      failing - the command runs on its agent's own reading, you there or not. An agent can bring "no room"
      about by using up that room, by working or on purpose. Each such command's row says so, and the answer
      counts them once (one line in the chat, one row under Decided for you); a Judge model on a provider
      your agents do not use keeps the judge looking.
    - A "risky" is kept for the rest of the answer only for a line whose whole run KOLONİ knows - a project
      file it runs in a plain form, hashed, or one plain `curl`, `wget` or file command; any other line is
      asked each time. A "fine" on a harm is never kept.
    - What a kept program imports in turn is not looked at - not even a file in its folder that shadows
      a standard module (a `json.py` beside `x.py`): a changed import does not make `python x.py`
      another line.
    - The own tools of a CLI run **Native** it does not look at: they are that CLI's own check's.
    - Each command it looks at waits for one model request and a few seconds; where only a CLI can be
      asked, from that CLI's quota, and each such command waits for the CLI to start.
    - A file an agent made with a command - `cp`, `tar`, `git clone`, a download - is not on record
      as the agent's: ordinary work or the user's own test command that runs it goes by with no
      judge, and the judge is not shown its text.
    - After 3 refusals in a row, or 20 in an answer, the rest of that answer's judge-only commands are
      refused unasked; any command of the answer that starts ends a row - an agent that runs something
      harmless between refusals is held only at 20 refusals in the answer.
    - KOLONİ looks at the disk on the way to what a delete names before the judge is asked and again as it
      runs, not inside a folder it deletes - a link deep in one is not looked at -, and the judge can be led
      to call a delete fine that it should not: a file of yours written over first and then deleted as the
      agent's own, work moved away and then deleted, a path that only looks like a build folder
      (`build/../src`).
    - Since 0.2.1 it never decides [a push](../use/permissions.md#a-push-of-your-feature-branch):
      a push goes on one key, the push question of your words, and where the judge cannot look an
      ordinary push of the branch or a pull request goes on the Orchestrator's own reading of them (a
      force push, main, a tag, a delete or another remote does not). With no judge model set at all,
      that is every ordinary push and pull request - each on Decided for you.
    - Whether your words ask for a push is the push question's judge model's reading alone (since
      20 Dec 2026): no code checks its yes against where its quote stands, which message it is of,
      whether the sentence already carried a push, the branch in hand or the kind of push - the
      question shows those as facts, and a weaker judge model can be talked into a yes by text shown
      in the chat (a pasted file, a quoted report, a commit subject). The push is on the record and
      on Decided for you with the judge's quote and its reason. Its answer is read from the JSON
      object with an `"asks"` field that ends last in it, wherever it stands: a judge that echoes a
      planted yes object as the last object of its answer is read as a yes. The branch in hand is
      known only of the answer being given - an earlier message is shown as "answered earlier", not
      with the branch it was written on. A line shown inside a fence, a `>` quote, four spaces of
      indent or `<pre>` is marked as shown by where it stands, but some shapes typed by hand stay
      `[may ask]`: a `>` quote's lazy continuation line, one or two spaces of indent, an HTML block
      other than `<pre>` / `<code>`, and a backticked word inside a typed line - the judge reads them.
      A take-back that stands in the cut middle of a long word that cannot ask (a pasted run, a
      card's answer, a word to an agent) is not shown to the judge: past 4000 characters only its
      first and last 20 lines are, past 200 short lines its first and last 100. A line you type
      that itself begins with a mark's words ("[answered earlier] Push it.") reads like a marked
      line - only your own typing can do it. A judge that answers in words that say neither yes nor
      no is "could not look", as an empty answer is - and so are some shapes of a "no": a sentence
      that does not start with no ("Nobody asked."), a label before it ("Answer: no"), a cut-off or
      malformed answer object, a soft refusal ("Sorry, I can't"), another language's no but
      "hayır", or text before the no; an ordinary push then goes on the Orchestrator's reading. A question too long for the
      judge's model fails its request: that is "could not look" too - an ordinary push or pull
      request then goes on the Orchestrator's own reading.
    - After the push question's no, the Orchestrator is told not to try that push again another way
      in that answer - told, not enforced, as in a Claude Code session: a retry spelt otherwise, or
      of the same work on a new branch, is asked again, and where the judge then cannot look an
      ordinary push of it goes as any would. A bare `git push` (and `origin HEAD`) pushes the
      branch checked out as it runs: KOLONİ looks again just before it runs, but a switch of the
      project's branch by your own hand in that moment is not seen. Once the question said yes,
      KOLONİ asks origin what it holds, as the push would - a network request, and origin's own time
      limit. Git's settings changed in the answer (not a branch's upstream,
      which `-u` writes) make its next push refused. Refused too: a push of more than 500 commits where a secret is
      known (each is looked at for a secret one by one: more cannot be in an answer's time - since
      0.2.1 a push of 51 to 500 is asked, its count shown to the judge), a scan that does not finish
      in 120 seconds, and one where origin's branch holds commits this project never fetched (fetch first). What a force push drops is read
      off this repository's own ref of the remote's branch (as it last fetched it), and the push is
      refused where the remote's branch is at another commit it would drop: fetch, and push again
      (where a plain fetch keeps no such ref - a `--single-branch` clone - the agent is told the fetch that writes it). A push on your
      word runs with the repository's hooks (husky's, Git LFS's), as your own push does. Each answer at Full auto in a repository begins with a few more git
      calls (what a push goes by is read then).
    - Its short way for ordinary work is a small table (test runners, compilers and checkers, local
      git, `npm run`): other everyday commands - an install, a build tool it does not list - each go to
      Full auto's judge.
- The words of a message whose answer you stopped, that failed or that a restart cut off are shown to
  the judge as any of yours - a "don't" there holds back -; the push question marks them so ("its work
  was stopped or failed") and is told they ask for nothing - its reading, since 20 Dec 2026.
  Full auto's judge reads such a message's words like any other: its answer quotes none of yours, so
  KOLONİ cannot tell whether it rested on them, and a "fine" may. An answer ends "failed" without your
  doing too (a provider's error, a budget reached): its message's words are no leave all the same - say
  them again. [More](../use/permissions.md#a-turn-you-stopped).
- What you write while a judge reads is gathered again once it answers (since 0.1.11), but not while
  KOLONİ then acts on it: a word sent between that second look and the command's start is read by
  the next judge asked, not by this one.
- KOLONİ's own folders in `.koloni/` (`worktrees/`, `copies/`, `browser/`) are told from the rest of it by a line's
  words and by where its paths land: a wildcard, a short name (`KOLONI~1`), a `..` or a variable after `.koloni/` that may
  lead into one counts as one, so an odd spelling of an open path (`.koloni/$name`) may not run either - the agent
  spells it out. A line that takes the whole folder (`rm -rf .koloni`, `.koloni/*`), or whose stars may
  open the browser's profile (`.koloni/*/*/Cookies`), is for Full auto's judge; where no judge is told - Full access, a
  CLI on its own check - it is not run. Not seen there: a search of all of it (`grep -r x .koloni`), a line that takes
  the project's folder with `.koloni` in it (`tar cf x.tar .`, `git add -A -f`), a line that builds the name `.koloni`
  itself, a script that opens a path it makes or that the same line writes first.
  And a `cd` into a worktree is free only plainly spelt, by a relative path, at the line's start -
  `git -C <a tree>` or `cd /d …` is not. A look into a worktree or copy from outside it is told from a write by the programs
  the line runs (readers, listers, searches, no redirection). An agent's own tree by its full path is
  known by how it is spelt there (a short name is not). A link inside a free folder is written through
  as it is spelt: KOLONİ does not resolve it when it reads the line.
- Commands cannot be given input while they run.
- KOLONİ does not guess a project's test command from its files (since 0.1.11), nor keeps one the
  Orchestrator named (since 0.2.1). With no command of yours on the project map, the Orchestrator runs
  the tests as it reads the project's own files run them, and may be wrong: write yours on the map.
- A command can write git's hooks and config of the project (`.git/hooks`, `.git/config`). Nothing puts them back since
  0.2.0, such a change shows in no record and not in `git status`, and git on this machine runs a
  planted hook at the next commit in the project: the Orchestrator's git tool's, or your own **Commit**
  click with your full environment. KOLONİ's own merge, squash, stash, switch, revert and pull-request
  push still run with hooks off.

### A command that hangs { #a-command-that-hangs }

Since 0.1.11 a command has no time limit unless you set one (Settings › When you're asked › More › **Longest
command**) or the agent's own call gives one. A command gets no input - what it reads from its input ends at once,
so most that ask for some stop there -, and KOLONİ does not stop one that waits all the same (for a window it
opened, or the network), or never ends, for being slow or silent - a command at work counts as work going on:

- **In a chat you watch**, it runs until you stop it: press **Stop** on the command's row - the command ends and
  its agent goes on - or **Stop** on the answer, which ends the answer (an agent working on after it has
  its own **Stop**). No card asks whether the model is
  slow while a command of the Orchestrator's runs, and a sub-agent whose command runs is not taken for idle.
- **An agent that works on after its answer**: **Stuck after this many minutes with no progress** does not
  stop it while a command runs; **A background agent runs at most (hours)** (8 by default, in Settings › Limits
  and money › More limits) does. With that emptied, nothing but your Stop ends it.
- **A sub-agent** whose command hangs is not stopped as idle; the limits above apply to one that works on
  after its answer.
- **Codex run Native**: one of its own commands that hangs holds its answer (above).
- With Copilot as a session, how long Copilot waits for one of KOLONİ's tools is not measured: it may give up on a
  long command.

The Orchestrator of an API model is told to start a long command (a whole test suite, a build) in the background
and watch it: there KOLONİ tells it when the command prints nothing for the minutes it asks (`quiet_minutes`), and
it can stop the command. A command it runs in the foreground, a sub-agent's and a CLI Orchestrator's are not
watched that way, nor a background command that asked for no such note. Where a hang would
cost you, set a Longest command - it ends a command KOLONİ runs and a native Codex command of its own, not one of
a native Claude Code's, Copilot's or agy's own (press **Stop**).

## Leaving work running { #work-while-youre-away }

<a id="away-on-a-branch"></a>

Work you leave running is held by the same rules as when you are there - the code limits and Full
auto's judge ([Leaving work running](../automation/overnight.md)).
Nothing is stricter because nobody watches. What that means for each kind of line is pinned, by
running each case, in `tests/test_unattended_rules.py`:

- **With Full auto's judge switched off** in Settings (your own choice), Full auto runs every command
  but a push and [what never runs](../use/permissions.md#what-never-runs) - you there or not, nothing asks: a line that runs another program
  (`bash -c …`, `python -c "…urlopen(…)"`, `node -e "fetch(…)"`, `npx …`, `curl … | sh`), an install
  into the project (`npm install`, `pip install` in an answer a report wakes, which works in the
  project itself), an edit of an instruction file (`echo … >> AGENTS.md`, `CLAUDE.md`), a POST, git's
  hooks, a delete or an install in an agent's own worktree.
- **With the judge on**, each of those lines goes to it, told what KOLONİ found: its "fine" runs it, its
  "risky" refuses it - for an agent working on after its answer and for an answer a report
  wakes alike. The judge reads the line, not what the program it starts will do: one that sends something
  off the machine inside the program's own code (`python -c "…urlopen(…)"`) is the judge's alone. **Where it
  cannot look** (no judge model, no answer, every judge's provider out of room), each runs on its agent's
  own reading, and the chat says so.
- A card holds only the agent that asked: an agent working on after its answer waits on it. In an answer
  a report wakes, a card waits for you as in an answer you started - a secret asked for - and
  that answer waits on it, however long; a report that comes meanwhile
  is read once it goes on, or by the answer it wakes after it.
- **An install**: in an agent's own worktree, whose dependency folders are the project's own, linked
  in, it goes to the judge told it reaches outside the agent's copy; in the project itself - an answer the
  report wakes works there, as any answer - it is the judge's, as above.
- **A CLI agent's own shell** (no CLI's is held to its worktree but by a sandbox of its own): at Full auto its line
  goes to that CLI's own check, not to KOLONİ's judge - one that writes outside the worktree without naming
  a path (`cd ~ && …`) included ([Claude Code](../use/permissions.md#claude-codes-own-check),
  [Codex](../use/permissions.md#codexs-own-check), [Copilot](../use/permissions.md#copilots-own-check),
  [agy](../use/permissions.md#agys-own-check)).
  A CLI's own tool that is not a read (an edit of its own, say) runs at Full auto without a card,
  recorded as it reports it - the Orchestrator's too (since 0.2.1), and a tool of your own MCP servers
  with **Use my own Claude Code setup**, as in a Claude Code session. One whose role has no write tile
  is refused its own writes, as any role without them.
- **A CLI's own web tools follow the Tools page, not the role's web tiles**: Claude Code's web fetch and
  web search, and Codex's search, go where **Web requests** / **Search the web** are on on the Tools page,
  whatever the role's own tiles say.
- **An MCP server's tool**: no longer switched off when nobody watches. A tool you did not mark "Runs
  without asking", and every tool of a server you have not trusted, goes to Full auto's judge (0.2.1: no card);
  where the judge cannot look, or is off, it runs and its row says so.
- **Your own MCP servers in an answer a report wakes** (Claude Code run Native with **Use my own
  Claude Code setup**): their tools (`mcp__<server>__…`) and the reads of their resources go exactly
  as in an answer you typed for: at Full auto on its own check, as in a Claude Code session - ticking the box is
  your choice, and KOLONİ neither shows nor approves that setup - each on the agent's record
  (`claude__mcp__<server>__…`) from the moment it is let go - succeeded, failed, or interrupted where
  no result came - so you see afterwards what went out (before 14 Dec 2026 they were refused at once).
  Nothing looks at what such a tool is handed for secrets KOLONİ knows (only the planted test key, where
  the canary is on and the chat has a project): an agent that has read a secret can hand it to one
  unasked; values given on a secret card never reach the model. An agent that may not both write and run commands is refused
  them in words ([Security](../security/model.md)). Claude Code's built-in tools, web fetch and web
  search among them, go at the chat's level as in any answer. A server of yours named exactly
  `koloni`, or `koloni__` and more, is told apart from KOLONİ's own by the tools the run offered
  (0.2.1): a tool under that name KOLONİ did not offer goes as any server's of yours, on the record as
  such; which of the two servers Claude Code keeps is not measured.
- **A delete of a build folder** (`rm -rf build`): it goes to the judge, in an agent's own worktree and in the
  project itself, as when you are there.
- **The time limits** (Settings › Limits and money: the stuck minutes, a background agent's hours) reach only an agent
  that works on after its answer. An answer a report wakes, and an agent that answer waits for, arm
  neither clock - as any answer you are there for; a CLI agent that is waited for is bounded by its
  tokens and its provider alone. An agent a limit stops keeps its work on a card, and its report says
  why it stopped.

Nothing stricter holds these either, you there or not - read from the code, not pinned in that file:

- **The browser**: at Full auto an agent's browser opens any site that carries no **Ask first** mark,
  unasked - an agent working on after its answer and an answer a report wakes alike, a To-do task's turn too. A site
  marked Ask first, and an action on a page that sends a form, signs in or pays, go to Full auto's judge (0.2.1: no
  card); where it cannot look, or is off, they run and the row says so.
- **In a [Full access](../use/permissions.md#full-access) chat** an agent you left working, and an answer its report
  wakes, go at Full auto: only an answer you start goes at Full access.
- **A script that pushes** (`./push.sh`, `sh deploy.sh`) is not read as a push: the push question
  is not asked for it. At Full auto it is the judge's like any line - with the judge off, or out of room,
  it runs.

## The page

- Canvas positions are worked out from the record each time and are not saved.
- At phone width, the top bar wraps to two lines.
- Desktop notifications on macOS (terminal-notifier, else `osascript`) and on Linux (`notify-send`, only with
  `DISPLAY` or `WAYLAND_DISPLAY` set) are shown as herdr shows them and are tested with stand-ins only: not yet
  seen on a Mac or a Linux desktop. A text that starts with a dash is shown after a space.

## Your computer { #your-computer }

Agents' use of [your computer](../tools/computer.md) (0.2.2):

- Windows, and a Mac as Experimental. On Linux no agent is offered these tools.
- Whether a command of the chat started a program is read from the processes above it, and otherwise from where its file
  is. A program whose starter ended first, a Store app that ran already, or one that hands its window to a copy you had
  open counts as yours: the judge is asked. So does one you have installed, though a command started it: one the Start
  menu has, or that lies in a Mac's Applications folder. That holds for your Chrome started with a profile of its own to
  look at the app too: the judge is asked once for the site. A program the Start menu does not have (a portable
  browser), or one outside a Mac's Applications folder that is not macOS' own, counts as the chat's when a command starts
  it. While the Start menu cannot be read, any program a command started is asked about, but for the project's own and
  the languages named next. On Windows a program installed while agents are at the computer, or a single entry of the
  Start menu that cannot be read, is known only after the helper has ended. Of installed programs only Python, Node.js,
  Electron, Java, .NET and Ruby are free by their name (Windows' Start menu lists some; a Mac goes by the folder
  alone), and a terminal, where what is written is a command. Any other is asked about once an answer, also one that
  runs your project (a game engine). An installed program that its Start menu entry starts through a file of another
  name may be missed.
  A program an agent copies into the project counts as the chat's: a browser copied there and
  started with your profile is used unasked, but for its pages of passwords.
- A terminal inside another program (an editor's) is not known for one, so what is written there is not held to the
  limits of a command: its Enter goes to the judge. Where the judge let the agent work in that program,
  it is not asked about either; the judge is told to call a program that holds a terminal one where each step is asked.
- In a program the judge let the agent work in, a button that deletes, a file saved over another one in its dialog, or
  "Don't save" is not asked about: the judge answered for the program, from its name, its title and what you asked.
- A small judge may let the agent go on unasked where you asked it only to read: in 20 cases measured on 23 Dec 2026
  Claude Code haiku did so for a bank page, a chat and a shop, Codex luna for none. The step's row says what the judge
  let through.
- What has the keyboard in a window behind yours may be read only roughly (Explorer names its list, not the chosen
  file). The judge is told so where it is asked about keys there. Keys that would act on something nobody was asked
  about are refused, and the agent is told to bring the window to the front.
- In a browser an extension's pop-up counts as the page under it. A page whose address KOLONİ cannot read (some browsers
  give none for a start page) and `about:blank` are asked about at each step: a site may have written its own page there.
- An agent's Ctrl+C puts its own text in your clipboard, in place of what you had copied.
- What a terminal's line holds is known from what agents wrote there. What you typed on the same line is not in it.
- In a file dialog a path is held to the file tools' limits only where it is written whole. A name with no folder, or a
  file chosen with the mouse, is not.
- Password managers are known by their program's name, a fixed list, and a browser's page of saved passwords by its
  address. So are the web pages of Google Password Manager, Bitwarden, 1Password, LastPass, Dashlane, Proton Pass and
  Keeper where the passwords are; their makers' public pages can be used, of 1Password's the best known ones. One not on these lists is not refused, nor is
  one that runs at an address of your own.
  Their browser extensions are known by the page's title.
- KOLONİ's own terminal is known by the title KOLONİ gives it (Windows Terminal, only while KOLONİ's tab is in front) or
  by its process. Where KOLONİ was started in an editor's terminal, no agent uses that editor, its other windows too.
- Text that cannot be put into a field at once is typed letter by letter, 20 to 30 letters a second: some programs mix up
  faster ones. You wait for your keyboard that long, 13 to 19 seconds for the longest text (400 characters).
- A rename box or a menu in a window behind yours closes after the call that opened it, as your window has the keyboard
  back: the agent has to give its steps in one call, or work in front.
- Behind you, a window still comes to the front for a moment, once you pause, for: a right click, a double click, a drag,
  the mouse wheel, keys, text into a field that takes none through its program, and a point with no button, link, menu
  item, tab, tick box or row of a list under it. Maximizing one brings it to the front, and so do some programs by
  themselves as they open or are pressed: your window is put back at once, or where the program comes later, for three
  seconds after the press. A click outside your own program's windows, Alt or the Windows key in that time counts as your going
  there, and it stays. A link that opens in another program (a browser) is not put back.
- A button pressed behind your window is not given the keyboard, so that its program stays behind. A row of a list and a
  field written into are given it, for the keys that come next: their program may come to the front for a moment.
- A press on a row of a list or a table, by its number, its words or a point, chooses the row through its program and
  opens no file. No judge is asked about that: a mail chosen so may open, and is then marked read. Where the program
  does not offer it, the row is chosen already, or it was pressed so just before, the real mouse clicks there, and the
  judge is asked about the words or the button under it (not about a click on an empty part of the row). A part of a
  row that a click would act on, but which the program does not say can be pressed, is taken for the row's own words the
  first time.
- A window's reading leaves out what no step can use: containers without a name, Windows' own layers, a title bar's
  buttons where the program names them twice, and words that the button or the row they stand in says already.
- A program that is open already and answers **Open a program** with no new window is known at once if it is a Store app,
  if its Start menu entry names its file, or if what was started hands over to it and ends. Of any other the agent waits
  five seconds and then looks through the open windows. A second window that takes longer than a second and a half to
  come is taken for none, and the program's earlier window is named.
- A program whose process Windows does not name counts as opened by the chat if it is the only new one whose window
  comes within those seconds. One you started yourself in the same moment may be taken for it.
- In front, a press of yours that falls between two looks (a fifth of a second) reaches the agent's window. Windows says
  only when the last input was, in steps of 16 ms: a single one of yours in the few thousandths of a second between
  KOLONİ's own and the end of that step is not told from it, but the next one is (a key gives two, down and up).
- What a step led to is shown once the window has not changed for a tenth of a second, and after two seconds at the
  latest. Where the window is being drawn anew and gives no reading, it is asked again for two seconds. A program that
  just started is shown once it has a control to use and no more came for 0.6 seconds, after three seconds at the latest. What comes later is seen at the next step. A window
  that comes later is named at one of the next steps of the same call, else in the list of open windows alone.
- In a call of several steps, an element that the step before it made anew is found again by its kind and name where it is
  the only one, and waited for a second. Whether a program's open menu can be read so was not tried in each.
- After Enter, Tab or a repeated key the window is looked at again after a short moment. A program slower than that is seen
  at the next key.
- A program that runs as administrator is not used, nor is a locked screen.
- Before Windows 10 version 2004 the light and the bar are in the pictures agents take.
- Every step that is judged is one more call of the judge's model. A judge that runs as a CLI starts anew for each: about
  9 seconds in one job measured on 23 Dec 2026.
- What the judge says of a program as it lets it be opened has the same cases as its question about a program, but this
  joined question was not measured on a small model yet.

On a Mac, beside these:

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

## Systems

macOS, Linux and the Docker image have been tested less than Windows. See
[Install](../getting-started/install.md#how-well-each-system-is-tested).
