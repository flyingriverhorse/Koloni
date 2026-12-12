# Permission levels

The permission level decides what agents may do without asking you first. It stands in the message box's
row as three comb cells and its name (**Ask** one cell, **Auto-edit** two, **Full auto** three): a click
lists the levels, each with a line on what it does - Ask before changes: "Each file change and command waits
for your card"; Auto-edit files: "Writes files at once (revertible); commands still ask"; Full auto: "Changes
and commands run; harmful ones ask, risky ones as Settings says" - **Plan first**, and in a project's chat **Test and
review changes** ([what KOLONİ checks after a change](checked.md#for-one-chat), on or off for this chat; off, the
level says "· no checks"). Each chat has its own level. A chat you start begins at the level Settings › How agents
work › [A new chat starts with](../settings.md#a-new-chat-starts-with) says - Ask before changes unless you change it;
one KOLONİ opens itself (To-do's **Do in chat** and **Plan it in a chat**), or one asked for by a request that does
not come from KOLONİ's own page, starts at Ask before changes - so such a request's messages there still wait on your
cards, and a chat you start above Ask takes none of them
([what a request from elsewhere may do](../security/model.md#what-a-request-from-elsewhere-may-still-do)). Changing a
chat's level changes only that chat. Before
the first chat the level shows what a new chat starts at, and the first chat is made at it - or at the level you pick
there, which makes the chat at once and takes what you wrote in the box with it; while Settings are not read yet it
says "Not known yet", and a first message makes no chat until the level is shown - send it again then. Where Settings
cannot be read, pick a level there (the chat starts at it) or reload the page. A message sent while a level, Plan first
or model you picked for its chat is still being set waits for it, and is not sent if that could not be set; the box
then shows the chat's level as it is, and the next message goes at it. Nor does a message go where you open another
chat before it is sent. A message carries the level the box shows as you press Send, and a chat above that level does
not take it: where the level was raised meanwhile - by a level you picked that was still being set, or in another tab -
the message is not sent, and the box shows the chat's level; send again if that is the level you want. A
plan you approve in the chat, Fix it on held work, Send on a message not sent, a To-do card's Fix it and Add a task, and the To-do
page's Do in chat › This chat carry the level too, and are refused the same way - the chat is read again, and the next
click carries its level. Add a task makes its task first and deletes it again where the chat refuses it: no task is
left behind, and a retry makes one. Each time its
words stay in the box of the chat they were for, and the box says why.

At **Full auto** where commands run on this machine (not in Docker), the level carries a small warning
mark: "Commands run on this machine without asking." is its tooltip and a line of its menu, and a
screen reader says it with the level. The closed chat's small message box, which does not show the level,
says it in a line of its own.

| Level | In short |
|---|---|
| **Ask before changes** | Each file change and each command waits for your card. |
| **Auto-edit files** | File changes are written at once and can be reverted. Commands still ask. |
| **Full auto** | Changes and commands run without asking. Harmful ones still ask; one [the judge](#full-autos-judge) finds risky is refused or asked, as Settings › When you're asked says. |

## What asks at each level

"Card" means the agent stops and waits until you answer on a card in the chat.
"Runs" means it goes ahead without asking.

[![Permission and approval flow: what asks at each level, what a risky command does at Full auto, the card, Always run rules, the harm check, who may answer a card and the level a new chat starts at](../diagrams/permissions.svg)](../diagrams/permissions.svg)

*The levels at a glance; the table below has every case.*

| Action | Ask before changes | Auto-edit files | Full auto |
|---|---|---|---|
| Reading, listing or searching files in the project | Runs | Runs | Runs |
| Changing a file | Card | Runs | Runs |
| A command that only reads, such as `cat`, `ls` or `git status` (every path it names - an option's value (`--file=x`, `-Path:'x'`) and a name written in quoted pieces (`.e'nv'`) too - followed through links and junctions, inside the project and no secret file - else it is any other command) | Runs | Runs | Runs |
| Any other command | Card, unless a rule covers it | Card, unless a rule covers it | Runs, unless [Full auto's judge](#full-autos-judge) finds it risky |
| A command that keeps running, such as a dev server | Card, every time | Card, every time | Runs |
| A command that deletes or empties files in the project, or throws away git work, written as a plain line (`rm -rf src`, `Remove-Item`, `git reset --hard`, `git clean -fd`, `git checkout -- .`, `git stash drop`, `git branch -D`) | Card | Card | Runs, unless [Full auto's judge](#full-autos-judge) finds it risky - a card with the judge off or no judge model to answer ([which](#what-the-judge-decides-in-place-of-the-list)) |
| A command that sends data off the machine (`git push`, `scp`, a `curl` that posts data, …) | Card | Card | Card, unless [Check what I said first](#check-what-i-said-first) finds a line of yours that names it - never a push, since 0.1.14 ([two keys](#two-keys-for-a-push)); a plain push of your feature branch goes to [Full auto's judge](#a-push-of-your-feature-branch) - any other send is a card at every level ([why](#what-the-judge-decides-where-its-model-was-measured)) |
| A plain push of the branch you have checked out to its own `origin` (`git push`, `git push -u origin feature/x`) - never `main`, `master` or origin's default branch | Card | Card | Card in 0.1.14 unless [two keys](#two-keys-for-a-push) agree: the judge's **fine** and a sentence you typed asking for this push - a question no model is measured for yet, so today a card - never a refusal; a card too with the judge off, no judge model to answer, or anything [it does not know as plain](#a-push-of-your-feature-branch) |
| A delete out of the project or of all of it (`rm -rf ../x`, `rm -rf .`, `find . -delete`, `git clean -fdx`), one not written as a plain line (`bash -c "rm -rf build"`, `… \| xargs rm`, `rm -rf .gi\t`), a worktree removed, git's recovery pruned (`git gc --prune=now`, `git reflog expire`), a Docker delete, or a git remote's branches overwritten or deleted (`git push --force`, `git push origin :x`) | Card | Card | Card - but a force push of your feature branch goes to the judge [where your judge model was measured for it](#what-the-judge-decides-where-its-model-was-measured), and then needs [your sentence that says force](#two-keys-for-a-push) |
| A delete KOLONİ checks is disposable - a build folder git ignores, a clean worktree of yours, a merged branch - where you allowed [such deletes](#disposable-deletes) | Card | Runs | Runs |
| A command handed to a shell (`cmd /c`, `powershell -c`, `sh -c`) | Card, every time | Card, every time | Runs, unless Full auto's judge finds it risky; a card where what it runs deletes, sends or is asked at every level |
| Reading a secret file (`.env`, keys, …) | Card | Card | Card |
| A command that names a secret file, or searches a folder that holds one | Card | Card | Card |
| Writing a file that steers agents' later turns or runs by itself (`.claude/`, `.codex/`, `.git/`, `.github/`, `.vscode/`, `.idea/`, `.devcontainer/`, `.cargo/`, `.gitmodules`, `.mcp.json`, … - [all of them](../security/model.md#files-that-steer-later-turns)) | Card | Card | Card |
| Writing `AGENTS.md`, `CLAUDE.md` or `GEMINI.md` | Card | Card | Runs |
| Writing in the folder's `.koloni/` - or a command that names it - but in its scratch `tmp/`, and a look into `worktrees/` or `copies/` ([which](#the-folders-koloni)) | Card | Card | Card |
| A web search | Card, unless you allowed searching in this chat | Card, unless you allowed searching in this chat | Runs |
| A web request that only fetches a page (a plain GET) | Card, unless you allowed that site | Card, unless you allowed that site | Runs |
| Any other web request (one that sends data) | Card | Card | Card |
| A tool of an MCP server you have not trusted yet | Card | Card | Card |
| A tool of a trusted MCP server | Card, unless the tool is set to run without asking | Card, unless the tool is set to run without asking | Card, unless the tool is set to run without asking |
| Reading a file, or listing or searching a folder, outside the project (and outside a folder you allowed reading) | Card | Card | In a chat you watch, runs where [Full auto's judge](#a-read-outside-the-project) lets it through; else **not read**, no card - the agent told why, a line of [Not done this turn](#not-done-this-turn) (its risky, no verdict or no judge model, past 20 a turn, a line that looks like a key, a folder too wide, and in programs' data a search or a file over 256 KB or not text). A card with the judge off, nobody watching (a To-do task's turn, a chat you went away from, a ☾ Away job), or for a place [always asked about](#a-read-outside-the-project) |
| Changing a file outside the project, or a command run there | Card | Card | Card |
| A change in a folder added to the chat for reading only | Card | Card | Card |
| A command that stops programs by their name (`taskkill /IM`, `pkill`, `killall`, `Stop-Process -Name`), or looks a process up and stops it | Card | Card | In the project, runs unless Full auto's judge finds it risky (a card with the judge off or no judge model to answer); a card always for python, node, uvicorn, an agent's CLI, the terminal, shell or system KOLONİ stands on (WindowsTerminal, conhost, OpenConsole, powershell, pwsh, cmd, bash, explorer, lsass, csrss, svchost, wininit, winlogon, services), a filter, a wildcard, `kill -1` or a process looked up |
| A sub-agent's command in its copy that names another agent's copy, a worktree of the project or a place above its copy (`../..`), or writes in or installs into the linked `node_modules`, `.venv` or `venv` | Card | Card | Card |
| A sub-agent's command in a branch's worktree that finds your repository's own path (`git rev-parse --git-dir`), or writes to a place built when it runs (`> "$D/…"`, `cp x "$D/…"`, `Set-Content (Join-Path …)`) or links to one - it may be your repository's own `.git` | Card | Card | Card |

In a copy with those folders linked in, a command that starts your project's own `.venv` Python by
its full path on its first line, at the start of a part
(`C:\…\project\.venv\Scripts\python.exe -m pytest`), is read as the copy's own and asked like that
command in the copy - that path used any other way is asked as before, as naming your project - and
a card asked at every level offers no **Always run**, since no rule would let that command by.

A listing searched through (`Get-ChildItem tests -Recurse -Filter *.py | Select-String …`) asks only
where a secret file is somewhere in the folders it lists: its `-Filter` never narrows that, as it also
matches Windows' short names (`env*` finds `.env`); a listing handed its folder by a pipe
(`'..' | gci -Recurse`) may reach any of them, and asks. So does a search inside a script block, a
loop's or a condition's body or header, or brackets (`'..' | % { gci $_ -Recurse | gc }`,
`foreach ($f in rg -l KEY ..) { $f }`, `for d in ..; do grep -r KEY $d; done`), in a line handed or
piped to a shell (`bash -c 'rg KEY ..'`, `echo "rg KEY .." | sh`), behind a value set
(`[string]$x = rg KEY ..`), or a listing there whose names a reader on the line opens: whatever the
block is fed, it may reach any secret file of the folder. A loop that reads files by its variable
(`for f in *.py; do head -1 "$f"; done`) asks there too, as `gc $f` does; the brackets of a message
(`git commit -m "fix (rg x)"`, `echo "done (ls)"`) and a commit message's here-document hold none.

A plain `git` command counts as read-only only when it runs at the top of the project and the
project holds no secret file. As in Claude Code, these are no read either: a line that sets `PATH` or
`IFS`, git after a change of folder (`cd sub && git status`: a repository shaped there can set programs
git runs), a redirection to bash's `/dev/tcp/` or `/dev/udp/` (it reaches the internet), and a wildcard
that may expand to an option (`find *`, `rg foo *`, `cat -*`: a file named `-delete` or `--pre=x` in the
folder would be one; `src/*.py` and a quoted `'*.py'` are fine).

A search chained to another command is no read either. A `;`, `&` or `|` inside quotes chains
nothing in a search on a simple line - one with no backslash, backtick, `$`, `#`, line break or
typographic quote, where sh and PowerShell read the quotes alike: `rg '&&' .github/workflows` and
`rg 'a|b' .github` are searches, at Full auto too. In any other line, or in a line another program
runs (`ssh host 'cd app && rm -rf build'`, `cmd /c "…"`, which keeps no `'` quote), it is a cut, and
what comes after it is judged as a command of its own.

The secret-file rows have exceptions for CLIs run with their own tools (a command Codex's own allow rules
cover, agy's reads): see [Known limits](../reference/known-limits.md#secrets).

### The folder's `.koloni/`

| In `.koloni/` | A command naming it, or a write there |
|---|---|
| `tmp/` - the agents' scratch | Judged as any path: no card of `.koloni`'s, at every level |
| `worktrees/`, `copies/` - KOLONİ's worktrees and copies ([where](workspace.md#where-copies-and-worktrees-are)) | A look - `ls`, `cat`, a search, the Files window - is judged as any; a write, a delete or a program run there is a card at every level |
| Everything else: `rules.md`, `settings.json`, `recipes/`, `knowledge/`, the teams' `shared/` folder | Card at every level, Full auto too |

- Each worktree and copy is one agent's work. That agent works in it as its own folder - by its full
  path too (`cd C:/…/.koloni/worktrees/<id>/<agent>/tree`, Git Bash's `/c/…`) - with no card of
  `.koloni`'s; any other agent, or a command at the project's root, only reads there. A write, a
  `tee`, `cp` or `mv` into one, a file tool's write (also at Auto-edit and Full auto), a delete, a
  program run from one, or pytest's `--basetemp` there is asked at every level.
- A search is a look only while it only reads. Its options are read as the shell joins them, so a quote
  or a backslash inside one changes nothing: `find src -de""lete` is a delete, and `-fpr""intf`,
  `-ex""ec`, rg's `--p""re=` and `--hostname-bin`, ag's and ack's `--pager` (or `--pag`), and ack's
  `--output` (Perl to ack 2.x) make it no read. A `find`
  word in bash's ANSI-C quotes (`$'-de\x6cete'`), which KOLONİ does not decode, is taken for a delete,
  and ag or ack is no look into a tree. In a worktree or a copy such a line is asked at every level.
- What is inside the scratch is still judged as any path: a `.claude/settings.json` there asks as it
  does anywhere, and a `git` line that names a free folder (`git add -f .koloni/tmp/x`) asks.
- A line that climbs from a free folder into the rest - `cat .koloni/tmp/../rules.md`, `cd
  .koloni/worktrees; echo x > ../rules.md`, a path built from where it stands - asks at every level, its
  card saying "Climbs out of .koloni/tmp…".
- A delete is a card at Ask and Auto-edit as any delete is; at Full auto a plain delete inside `tmp/`
  runs with no card - inside `worktrees/` or `copies/` it is a card.
- A search told to pass `.koloni` by - `rg -g '!.koloni'`, `grep --exclude-dir=.koloni`, `find -not
  -path './.koloni/*'` - does not name it; any other mention of `.koloni`, a lister's or a filter's
  exclusion included (`Get-ChildItem -Exclude .koloni`, `Where-Object { … -notmatch '\.koloni' }`), is
  the card. Not where the exclusion's value holds a redirect (`--exclude=x>.koloni/rules.md`), is
  `-e`'s pattern (`grep -v -e --exclude .koloni/rules.md`), or stands past a join the shell does not
  see (`cat a\;grep --exclude .koloni/rules.md`): those are the card too. So is a quoted Windows path
  that ends in a backslash right before its closing quote (`grep -rn foo --exclude-dir=.koloni "C:\my
  src\" | head`): sh reads `\"` as a quote kept in the word, PowerShell as the path's end. Drop the
  trailing backslash.
- The teams' `shared/` folder is not free: who writes where there is the teams' own rule (`write_shared`
  writes a team's folder only, and each file says who wrote it); agents read and write it with their
  `read_shared` and `write_shared` tools.

## The cards

<video src="../videos/approval.webm" poster="../../videos/approval.jpg" controls muted loop playsinline preload="none" style="width: 100%; height: auto" aria-label="Video: at Ask before changes the Orchestrator asks to run python check.py, and Run once lets it run"></video>

*An agent asks, you approve: **Run once** on its card, and the turn goes on.*

- **A file change** shows the diff, with **Approve** and **Reject**. After it is written you can
  still **Revert** it.
- **"Run this command?"** offers **Run once**, **Always run …** and **Reject**. **Always run**
  keeps a rule for this chat, so the same kind of command runs without a card next time. Some
  commands never get a rule; their card says "This command is asked every time." A rejected command
  ends that one action, not the task. If you reject a command that writes a file or applies a patch,
  the agent is told to make the change with its file tools instead, so it comes to you as a file change.
- **"The Orchestrator says this project's tests run with `pytest -q`. Use it?"** - the card of a
  test command the Orchestrator named, wherever KOLONİ itself runs it in a turn you watch below
  **Full auto** (its checks at the turn's end, `try_changes_together`'s run) - offers
  **Use it** and **Not this**. **Use it** makes it the project's own test command (on the project
  map): KOLONİ runs it after every change from now on, in every chat of the project, without
  asking - no rule is added to the chat. **Not this** turns it down: it is not run nor asked about
  again until the Orchestrator names another. See [Checked › Asking](checked.md#asking).
- A delete KOLONİ found disposable also offers **Allow such deletes in every project** - the app's switch,
  every project's since 0.1.11 (see [Disposable deletes](#disposable-deletes)).
- **"Search the web?"** offers **Search once**, **Always allow searching in this conversation**
  and **Reject**.
- **"Make this request?"** offers **Send once**, **Always allow GET to …** (for that site) and
  **Reject**.
- **"Read a secret file?"** offers **Allow once** and **Reject**. There is no rule for secret files.
- **"Read outside the project?"** offers **Allow once**, **Allow reading this folder**, **Allow changes in
  this folder** and **Reject**. At Full auto a plain read comes to it only where
  [the judge](#a-read-outside-the-project) finds it risky.
- When an agent wants another folder, **"Add a folder to this chat?"** offers **Add to this chat**,
  **This time** and **Reject**.
- An MCP tool asks with **Allow** and **Reject**.

You can see and remove the rules you made on the [Project page](project-page.md#runs-without-asking) ›
**Runs without asking** › **Show the rules**.

## What a rule never covers

**Always run** is offered only for plain commands. It is never offered, and never matches, for:

- a command that is chained, piped or redirected, or handed to a shell or another program;
- a command that deletes or cannot be undone;
- a command that names a secret file, `.koloni/`, or a file that steers agents;
- an option after the rule's words that makes the program run another program, fetch code or
  write outside the folder, alone or in a bundle (`pytest -qo …`): pytest's `--basetemp`, `-p`,
  `--rootdir`, `--confcutdir`, `-o`, `-c`, and `--junitxml` outside the folder; go's `-exec`,
  `-toolexec` and `-C`; cargo's `--config` and `--manifest-path`; gradle's `-I`, `-p` and `-b`;
  npm's `--script-shell`, `--prefix`, `--package`, `--userconfig` and `--node-options`; make's
  `SHELL=` and `-f`; tox's `-c`; maven's `-Dmaven.ext…`; uv's and pipx's `--with`, `-w`, `--from`,
  `--spec`; ruff's `--config`, `--fix`, `--fix-only`, `--unsafe-fixes` and `--add-noqa`; mypy's
  `--config-file`, `--python-executable` and `--install-types`, and its `--cache-dir`,
  `--junit-xml` and `--…-report` outside the folder; eslint's `-c`, `--rulesdir`,
  `--resolve-plugins-relative-to`, `--plugin`, `--parser`, `--fix`, `--init`, `--inspect-config`,
  `--suppress-all`, `--suppress-rule`, `--prune-suppressions` and a `--format` other than its own
  (`stylish`, `json`, `json-with-metadata`, `html`), and its `-o`, `--cache-location`,
  `--cache-file` and `--suppressions-location` outside the folder - a long one in any spelling
  (`--outputFile`); tsc's `--incremental`, `--composite`, `--noEmit false`, `--generateTrace`, `-b`
  and `--build` (but `false` and `null`, which write nothing: `--incremental false`), and its `-p`,
  `--outDir`, `--outFile`, `--tsBuildInfoFile`, `--declarationDir` and `--generateCpuProfile`
  outside the folder - in any case (`--OUTDIR`, `--p`); an option or its value written in pieces a
  shell joins (`fal""se`, `".."/x`), and a word of its own so (`make 'SHELL=/x'`, `SH""ELL=/x`); a
  shell handed a line (`bash -c`). A rule for `python -m pytest` still covers
  `python -m pytest -q tests`, `-p no:cacheprovider` (a plugin turned off) and `-o log_cli=true`,
  but not `python -m pytest -p plugin`. Words after `--` are the script's own (`npm test --
  --prefix x` is covered), and past a rule that names a runner's package (`npx tsc`) the words are
  that tool's (`npx tsc -p tsconfig.json` is covered).

Where one of your rules begins the line but such an option, or a node runner sent to another package or
folder (below), keeps it off, the card says so, in KOLONİ's words: "your rule “npm exec tsc” does not cover
this line: --globalconfig has it read a settings file, which can load code - run it once or reject it". It
names an option only where that is npm's settings file (`--globalconfig`, `--userconfig`); any other is
"an option past the rule's words".

Below Full auto, a command that keeps running (a server) asks every time, even with a rule.

Nor does a rule - or a yes you gave before - cover a command whose program, named by its path in
the project (`node_modules/.bin/tsc`, `./scripts/check`), is one an agent wrote, or sits in an
install folder (`node_modules`, `.venv`, `site-packages`) an agent wrote in - for a program in a
`node_modules`, in one above it too, which Node loads its packages from -, while that file still
holds what the agent wrote: below Full auto it asks on a card that says so ("an agent wrote its
program (web/node_modules): no rule covers a program an agent wrote, so none is offered - run it
once or reject it"), with **Run once** and **Reject** alone - an **Always run** rule would not
cover it either while that write stands -. A rule matches by its
words in any folder, so the same line in another folder, or after an agent's write over the
project's own install, would otherwise run what the agent wrote. Once your own install writes
over it, the rule covers it again. A package runner finds its program by itself, so its rule
(`npx tsc`, `npm exec tsc`, `yarn tsc`, `bun x tsc`, `corepack pnpm exec tsc`, `uv run ruff`,
`python -m mypy`) is read the same way: npx, npm, pnpm, yarn and bun look in the `node_modules`
of the folder the command runs in or of one above it - and read an `.npmrc` there, yarn its
`.yarnrc.yml`, `.yarnrc`, `.yarn` folder, Plug'n'Play loader and `.env.yarn`, pnpm its
`.pnpmfile.cjs`, bun its `bunfig.toml` and `.env`, `.env.local`, `.env.production`,
`.env.development` (what they run gets those: `NODE_OPTIONS=--require x`) - and an agent's write in
any of them stops the rule. Where what the agent wrote is such a file - a setting, a manifest, a lock
or a loader, not the program -, the card says so: "an agent wrote a file this line may read or load
(web/.npmrc): no rule covers the line while that write stands, so none is offered - run it once or
reject it". yarn's `.yarn` folder, which holds yarn itself and its unplugged installs, is said as its
program, as a `node_modules` is ("an agent wrote its program (.yarn): …"). Where an agent wrote both
a setting and the program, the card names the program.

A rule for a node runner (npx, pnpx, bunx, npm, pnpm, yarn, bun; `corepack` before one) is
closed on two sides. **What an agent wrote:** while an agent's write of any `package.json` (a
package's in a `node_modules` too), any `.npmrc` or `x.npmrc`, `.yarnrc*`, `.yarn/`,
`.pnpmfile.cjs`, `pnpm-workspace.yaml`, `bunfig.toml`, lock (`package-lock.json`,
`npm-shrinkwrap.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lockb`, `bun.lock`) or `binding.gyp`
anywhere in the project still holds what it wrote, no node runner's rule covers a line - npx and
`npm exec` run a name the package's own `bin` gives before any installed one, yarn and pnpm a
script of that name, `npm install` every workspace's lifecycle scripts, fetches what a lock's
`resolved` address says and runs node-gyp on a `binding.gyp`, and npm reads any settings file it
is pointed at - its card names that file as one the line may read or load. The cost: after an
agent edits a `package.json` (adding a
dependency, say), node runner rules ask until that write is replaced - by your own edit or
install. A line of npm's or pnpm's that runs a script by its name under its own rule (`npm run
build`, `npm test`) is the exception: the script is the project's code by design, as a test is.
yarn's and bun's `run` run a bin too, and npx's `test` is a package - those are not. **Its own
options:** past the rule's words (up to `--` for npm; up to the verb that hands the rest on -
`exec`, `dlx`, `x`, `run` - for pnpm, yarn and bun), a rule covers only options that change what
the runner prints, where it fetches from or that it runs less: `--silent` / `-s`, `--quiet` /
`-q`, `--loglevel`, `--color` / `--no-color`, `--offline`, `--prefer-offline`, `--no`,
`--no-audit`, `--no-fund`, `--ignore-scripts`, `--frozen-lockfile`, `--immutable` - each but
`--loglevel` and `--color` alone or `=true`: `--ignore-scripts=false`, or a `false` after it
(`npm install --ignore-scripts false`, under an `npm install --ignore-scripts` rule too), runs the
scripts again, and an option of the runner's written in pieces a shell joins
(`'--ignore-scripts=false'`) is never harmless. Any other (`--globalconfig=x` - a settings file whose `node-options` loads code -,
`--shell=`, `--node-gyp=`) and no rule covers the line or is offered for it. So `yarn tsc --noEmit` is offered none: use
`yarn run tsc --noEmit`, or for npm `npm exec tsc -- --noEmit` (past `--`, tsc's own).

A rule for tsc - `tsc`, `npx tsc`, `npm exec tsc`, `pnpm exec tsc`, `yarn tsc`, tsc named by its
path (`node_modules/.bin/tsc`, as the rule Code style and types offered in 0.1.7) or its script
(`node node_modules/typescript/lib/tsc.js`) - covers no line
while an agent's write of a `tsconfig*.json` or `jsconfig*.json` anywhere in the project, or of a
JSON file that a tsconfig the line reads (the nearest `tsconfig.json`, a folder or `.json` its
words name - `-p`'s) `extends` or `references`, still holds what it wrote: a tsconfig can make tsc
write a trace, or a composite build's info where `tsBuildInfoFile` says, outside the project too -
its card names that file as one the line may read or load.
Code style and types' own line, word for word, is the exception: its `--composite false
--generateTrace null`, last, win over a tsconfig's composite or incremental build info and its
trace, so its rule still covers it.

For uv, poetry, pipenv, pdm, hatch and `python -m`, whose
environment KOLONİ cannot always place, an agent's write in any `.venv`, `venv` or
`site-packages` of the project does. For uv, uvx, poetry, pipenv, pdm, hatch, pip and pip3 - run
as a module too (`python -m uv`, `py -m pip`), and `python -m build` - so does its
write of any `pyproject.toml`, `setup.py` or `setup.cfg` anywhere in the project (they run its
`[project.scripts]` and build the project first - a workspace member or a path dependency with
it; pip and build build what they install), of their settings (`uv.toml`, `poetry.toml`, `pdm.toml`, `hatch.toml`, `Pipfile`,
`.python-version`, `.pdm-python`, and pipenv's `.env`, which it loads), their locks (`uv.lock`,
`poetry.lock`, `pdm.lock`, `Pipfile.lock`, `pylock.toml`) or requirements (`requirements*.txt`,
`requirements/*.txt`) - but not for a test run (`uv run pytest`). The card of a write in an
environment says "an agent wrote its program (.venv)"; of one of these files, that the agent wrote
a file the line may read or load. As for node runners, the cost:
after an agent edits a `pyproject.toml` (adding a dependency, say), these rules ask until that
write is replaced. Their rule names what they run
(`poetry run ruff`, `uv run python -m ruff`), never the tool alone; and npm's PowerShell shims are
npm's own (`npx.ps1 tsc` is `npx tsc`). A runner's line sent to another package or folder of a
monorepo - npm's and npx's `-w` / `--workspace` / `--workspaces` / `--ws` / `--prefix` / `-C`,
pnpm's `--filter` / `-F` / `-r` / `--dir` / `-C` / `-w`, yarn's `workspace x` / `workspaces
foreach` / `--cwd`, bun's `--filter` / `--cwd` - runs that package's own `bin` and scripts, which
the folder's checks do not read: no rule covers it, and none is offered. Nor does a rule for `npm exec tsc` cover `npm exec tsc -c x` (`--call`: a shell line). `python -m x` (any Python: `python3.12`, `pythonw`, one
named by its path) also imports what its folder holds before the standard library and the tool's
own - so an agent's `.py` file, or package `__init__.py`, there stops its rule too, unless it runs
with `-I` or `-P` (or `PYTHONSAFEPATH`); `python -m pytest` is the exception, since its tests
import the project's code anyway. In a working copy every command's Python also reads the
copy's root and its `src` first (KOLONİ puts them on `PYTHONPATH`), so there an agent's module in
either stops a `python -m` rule, a `uv run` rule or a rule for a `.venv` console script
(`.venv/Scripts/uvicorn.exe`) in any folder of the copy - and a `sitecustomize.py` or
`usercustomize.py` there, which Python imports before anything it runs, stops `python -m pytest`
too (not under `-E` or `-I`). `node <script>` with the script in an install folder
(`node node_modules/typescript/bin/tsc`) is read as that program.

On Windows, KOLONİ writes no file whose name, or a folder's in its path, ends in a dot or a space
(`pyproject.toml.`, `uv.toml `): Windows drops those and would write `pyproject.toml`, while the
record would name another file.

### Known limits

Always run rules are a convenience, not a security boundary: what a rule covers runs unasked; at
Full auto KOLONİ's judge looks at what no rule names. What the rules above do not see:

- Files a command makes - `cp`, `mv`, `tar`, `Expand-Archive` into a settings file's name - are not
  on record as an agent's writes, so they do not stop a rule; nor does a CLI's write of a `.env`
  or `.npmrc` into the project from its working copy, nor an agent's delete of a setting that protected the project.
- tsc's `-p` naming any other file (`-p tsconfig.build`), and a tsconfig that extends a
  package's config (`@scope/cfg`); ts-patch's tsconfig plugins; `vue-tsc`. Past a tsc rule,
  `--init`, `--outDir out` (they write in the folder) and `-w` (it never ends).
- mypy's `--timing-stats F`, `--line-checking-stats F` and `--cache-map …`, which write where they
  name; `ruff format .` and `ruff clean` under a `uv run ruff` or `python -m ruff` rule (they write
  in the folder); eslint's `--mcp`, `--cache` and `--fix-dry-run`.
- pdm's `.pdm.toml`, `pdm_build.py` (pdm-backend loads it), poetry's `build.py` that its
  manifest names, `pylock.<name>.toml`, `.python-versions`, `hatch_build.py`, a file named on
  the line (`-r deps.txt`, `--config-file x`), node-gyp's `*.gypi`, bun's `.env.test`; pip named
  with its version (`pip3.12`).
- make's `SHELL:=`, `SHELL+=` and `.SHELLFLAGS`, and its `--makefile=x`, `-C ../x` /
  `--directory=x` and `--eval=…`, past a make rule.
- On macOS, a name its file system folds into a settings file's (`uv.lock` written with the
  Kelvin sign, U+212A, for its `k`).

On Windows, a command KOLONİ runs, a server it starts and an agent's CLI (started in the work's
folder) find a program named bare - `node`, which an npm `.cmd` shim calls - on PATH only, never
first in the folder they run in, where an agent could have written a `node.cmd` (git's own runs
are started so too). So a batch file of yours that calls its neighbour by its bare name (`call
helper.cmd`, an npm script `"t": "helper.cmd"`) does not find it under KOLONİ: call it as
`.\helper.cmd`, or `%~dp0helper.cmd` inside a batch file - where cmd.exe says such a name "is not
recognized" and the folder has it, the command's result says so too.

## How a command is read

KOLONİ reads an agent's command line the way its shell will run it, and judges every command it
finds, not only the first word. A harm, an install or a write it finds anywhere is asked as it would
be on a line of its own:

- **Groups**: `(cd web && npm ci)`, `{ npm ci; }`, `if exist x (npm ci) else (npm i)`, `for %a in (*) do (…)` and
  PowerShell's script blocks (`if ($true) { npm ci }`, `ForEach-Object { … }`, `& { … }`,
  `Invoke-Command -ScriptBlock { … }`). A group whose brackets do not pair is always asked - but
  brackets a heredoc writes, a comment holds (`echo done # 1) first step`), sh's `case … esac`
  patterns and a group only printed in quotes (`echo "(npm ci)"`, `git commit -m "run (npm ci) first"`)
  are no group.
- **Heredocs and comments**: what a heredoc writes to a file and a comment run nothing; a stop in
  code a heredoc or a pipe hands an interpreter (`python - <<'EOF'`, `echo "…" | python`), or that
  `php -r`, `lua -e`, `R -e` or `julia -e` is handed, is asked.
- **Wrappers**: a branch switch and a patch are read behind a wrapper (`time git switch main`,
  `bash -c '…'`), cmd's `if "%a%"=="x" …` and `trap -- '…' EXIT` are read to the command they run.
- **Launchers**: what `Start-Process … -ArgumentList`, `npx -c` / `--call`, `schtasks /tr`,
  `[scriptblock]::Create(…)`, `cmd /c` and `bash -c` hand on is read as the command it is; a command
  PowerShell is handed encoded (`-EncodedCommand`) is asked at every level.
- **Runners**: what `poetry run`, `uv run`, `pipenv run`, `pdm run`, `hatch run`, `rye run`,
  `conda run`, `npx`, `pnpm exec`, `yarn exec` / `run`, `bun x` and `cargo run --` / `dotnet run
  --` run is read as a line of its own: `poetry run cmd /c rd /s /q src` is a delete, and a shell
  it is handed is a line handed to another program, its path spelt out too
  (`C:\Windows\System32\cmd.exe`).
- **Substitutions**: an install inside `$( … )` (`out=$(npm ci)`) counts.
- **Continued lines**: a line continued with a backtick, `\` or `^` is read joined as well - a branch
  switch, inline code, a patch and a git command that rewrites `.git/config` too (`git `⏎`switch main`).
- **Writes to a place built at run time**: in a branch's worktree, a redirect (`>`, `>>`, `>|`,
  `2>`), `cp`, `mv`, `install`, `tee`, `Set-Content`, `Out-File`, `New-Item`, `Copy-Item` or
  `[IO.File]::Write…` whose target is made when the command runs - `$( … )`, a variable, cmd's
  `%x%` and a `for` loop's `%i`, `Join-Path` / `Split-Path`, `git rev-parse` - a link made to such a
  place (`ln -s`, `mklink /J`, `New-Item -ItemType Junction`), or any write after a `cd` to one, is
  asked at every level: it may be your repository's `.git` (another worktree's link, HEAD or
  history, a ref of origin's). Finding that place is asked there too: `git rev-parse --git-dir`,
  `--git-common-dir`, `--absolute-git-dir` and `--git-path`, a read included (`ls "$(git rev-parse
  --git-dir)/.."`), so a writer KOLONİ does not list (`sed -i`, `tar -C`, `robocopy`) cannot reach it
  unasked. A path written out runs as before, and so do a few built places that cannot be `.git`:
  the temp folder by its variable (`"$TMPDIR/f"`, `$env:TEMP\a`), the folder the command runs in at
  the start of the place (`"$PWD/out.txt"`, `$(pwd)/x`, `(Join-Path $PWD out.txt)`), a date in a
  file's own name (`build-$(date +%s).log`, its format holding no `/`, `.` or quote), a `for`
  loop's name over a glob or names written out (`for f in *.py`) - but never where the place climbs
  (`..`) or the line gives that name a value (`TMPDIR=…`, `read … PWD`, `Set-Item env:TEMP`).
- **Package runners**: `npx -p` / `--package` (before what npx runs), `npm exec --package`, `uv
  run --with` / `-w`, `uvx`, `pipx run`, `bunx`, `pnpm dlx`, `yarn dlx`, `npm create` / `npm init
  <x>` and `yarn` / `pnpm` / `bun create`, `deno run npm:…` / `jsr:…`, `go run <module>@<version>`
  and `corepack pnpm dlx` download a package and run it, so they count as installs: asked with web
  off, and in a working copy whose dependency folders are linked to yours. A plain `npx <tool>` (and
  `npx tsc -p tsconfig.json`: that `-p` is tsc's) runs the project's own tool and is read as before.
- **pytest's `--basetemp`** is a delete - pytest empties that folder first - on its line, in
  `-o addopts=…` or in `PYTEST_ADDOPTS`; but a folder in the agents' scratch (`.koloni/tmp/…`). One a
  config file names (`-c x.ini`) is not read: a rule does not cover `-c`.
- **Always rules** never cover the options listed in [What a rule never covers](#what-a-rule-never-covers).

## Disposable deletes

Some deletes KOLONİ can check by itself. Where you allow them - Settings › When you're
asked › **More** › **Agents may delete what is disposable without asking**, or **Allow such deletes in every
project** on the card of one (0.1.11: one switch for every project) - they run without a card at **Auto-edit files** and **Full auto**, in
a chat you started, and the command's row says "Ran without asking · disposable: …":

- a build or cache folder (`build`, `dist`, `__pycache__`, `.pytest_cache`, `.ruff_cache`,
  `.mypy_cache`, `coverage`, `.next`, `.turbo`, `target`) below where the command runs, spelt as the
  folder is on disk, that git ignores and that holds no file git tracks or would take (in any case of
  its letters), no link and no repository of its own - not inside `node_modules`, `.venv`, `venv`, a
  folder whose name starts with a dot, KOLONİ's own, a folder git ignores, or another repository, a
  submodule or a worktree in the project; in the project, and in a sub-agent's copy;
- a worktree of yours that git lists, named with no link on the way, `..` only at its start and by
  no end of its path another worktree shares: not the main one, not locked, not one of KOLONİ's, on
  a branch, holding nothing its commits do not (a new or changed file, one marked skip-worktree or
  assume-unchanged - whatever `status.showUntrackedFiles` says - or a last commit on no branch, tag
  or remote), no link, no secret file and nothing git ignores but whole build and cache folders with
  no repository in them (git deletes what it ignores with the worktree);
- a local branch that neither the project, the turn nor any worktree stands on: with `-d`, git
  itself deletes only one it finds merged; with `-D`, only one whose commits the default branch has.
  Never the default branch, `main` or `master`, nor KOLONİ's `koloni/…` ones.

Worktrees and branches go this way only from the project itself (the Orchestrator), never from a
copy, and only run in the project's top folder or a plain folder in it - not in another repository,
a submodule or a worktree inside the project, nor through a link.

Only such a delete alone on its line counts, written the way the shell it runs in reads it:

- **PowerShell** - KOLONİ's own commands on Windows, and Claude Code's PowerShell tool: `Remove-Item`
  or its aliases (`rm`, `ri`, `del`, `erase`) with `-Recurse` (or `-r`), `-Force` (`-fo`) if you like,
  and one path: `Remove-Item -Recurse dist`, `rm -r build`, `ri -r -Force build`. `rm -rf build` is
  not disposable there: PowerShell refuses `-rf` and deletes nothing, so it keeps its card.
- **sh** - KOLONİ's own commands on Linux and macOS and in Docker, and Claude Code's Bash tool (Git
  Bash on Windows): `rm` with `-r`, `-R` or `-rf`, `-f` / `--force` if you like: `rm -rf build dist`.
- **git**, in every shell: `git worktree remove ../wt/x`, `git branch -d old`.

Codex and agy do not say which shell their command runs in, so their delete of a folder keeps
its card. A disposable delete that ran and then failed says so on its row: "Ran without asking as
disposable (…) and failed: exit 1". Anything else on the line, a forced worktree
remove, a path above the folder or with a link in it, a line the shell continues, a command of a CLI
whose folder KOLONİ does not know or that its model names, and any of GitHub Copilot CLI's own
commands (it has no sandbox) asks as before. A delete whose folder changed
between KOLONİ's look and its run - a card of the turn was answered meanwhile - asks too. At
**Ask before changes** and in a job while you are away, no delete runs as disposable: each asks or waits
as before (in a job's own copy at Full auto, a plain delete goes to [the judge](#what-the-judge-decides-in-place-of-the-list)). No **Always run** rule covers a delete either way.

## Sub-agents

Sub-agents work in a working copy of your project, not in your folder. Their edits there never
get a card, at any level. You decide once, when their work comes back:

- At **Ask before changes**, a card asks whether to take their changes into the project.
- At **Auto-edit files** and **Full auto**, the changes come in without a card when the sub-agent
  finished, its changes do not clash with yours, and the tests it wrote passed - each part's test
  command narrowed to them ([Checked](checked.md#when-the-tests-fail)). Those tests are its own
  code. Your own command and your CI's test lines run them at every level. A line that is not
  yours - one the Orchestrator named, or one KOLONİ kept before 0.1.11 - goes to Full auto's judge
  at **Full auto** (unless it is ordinary work, which runs), and waits on its own card below it (**Run once** or **Reject**). Declined, or
  refused by the judge, it is not run, and the work's card says so. There is no **Run the test**
  button.
- At **Full auto**, if the test fails, the work goes back to the Orchestrator a few times before the card
  asks you.
- In the chat you went away from, your own command, your CI's lines, a line KOLONİ kept before
  0.1.11 and a named line that is ordinary work run the test with no card; any other named line
  waits on its card. At night nothing of a ☾ Away job goes into the project.
- **In a chat turn you start from the page** (0.1.14), whatever model is the Orchestrator,
  none of the above goes in by itself, at any level: the sub-agent's work is kept on its card
  at once - its tests run first as before - and the Orchestrator is told the facts, each piece
  named by its card (`Coder #3f2a91`): its files, its own tests (passed, failed, none, not run
  and why, or stale), clashes. The Orchestrator takes it in with `take_in`, which presses the
  card's own Take in: at Full auto on its own judgement; below it where your message asked for
  it ("…and put it in"); in a later turn where you say so ("ok, take it"). Say "I'll look first"
  and it waits. Not taken in, it waits on its card, and each later turn's Orchestrator is told it
  still waits. An agent told to go on gets its copy back and the card is withdrawn until it is
  done.
- **A test that failed is a fact, not a lock** (0.1.14). Where the work's own tests failed, did not
  run (a test line you declined or the judge refused counts as not run: a reason takes those files
  in too), ran on an older state, its branch moved since its card, or a part's copy changes a file
  at the project's root, the
  Orchestrator is told so beside the same clause green work gets - red work is no easier to take
  in than green - and judges, as you would: send it back to its agent, tell you, or take it in
  even so. `take_in` with no reason takes nothing and says why; with its reason, the work goes in,
  the answer that took it in says the fact again, and the card says **Taken in by the Orchestrator
  although its tests failed · it said:** and the reason (or "did not run", "ran on an older state",
  "changes a root file from a part's copy"; a branch that moved since its card names what it held
  that the card did not show: "+ new.py (1 new commit) · not run on this tip"). Its row in Decided
  for you says the same, and an agent opened later on that work is told it is in the project
  although its tests did not pass. The reason is the model's words: masked
  and cut like a quote, shown as text, never read as an order. A word of yours that asked for the
  work only once the tests pass does not cover red work. Work taken in this way still counts as
  red: it moves no test count. A push you tied to passing tests is read against KOLONİ's record of
  the newest run_checks (see [A condition](#two-keys-for-a-push)): one from before the work came in
  says changes were recorded since and names the commit it ran on, not the one sent; only a later
  run_checks that passed on the commit the push sends meets your sentence.
- Always your card, whatever the Orchestrator reads or gives as a reason: a clash with your own
  change, a secret, a file the card held back, a steering file or a lockfile, a pull request's
  project. (Its **Take in** of the sides you chose does not run the agent's own test on them:
  "The test is not run on a kept copy".)
- While the work waits, each file the card offers stays held for it: an agent that
  wants one is told at once that the change is not in the project, and goes on - nobody waits on
  a card ([Two agents and one file](workspace.md#two-agents-and-one-file)). Whether you asked is the
  Orchestrator's reading, not KOLONİ's: Claude Code haiku took nothing in against a stated wish
  in two runs of 80 cases; Codex gpt-6-luna sometimes did (a wish KOLONİ had only noted, a "merge
  it" inside a quoted block). A take-in shows on its card - **Taken in by the Orchestrator** and
  the words it quoted as yours, which KOLONİ does not check - and in
  [Decided for you](../automation/answering-for-you.md#decided-for-you), each with the files it
  brought in (where one cannot be written, the Orchestrator is told which went in and which
  waits). A team's branch waits the same way, on its card, and holds nothing open: `take_in`
  merges it at its tip as it is then ([Branches](workspace.md#a-finished-branch-waits-on-its-card-0114));
  a pull request is only ever your click. **Undo turn** of the turn the work was made in takes it
  out - and discards the work still waiting from that turn. Work stopped before its own tests ran
  says "not run: stopped before its tests ran" - never "no tests of its own" - and goes in only
  with the Orchestrator's reason, as above. Only the agents the Orchestrator itself opened wait
  for it: an agent KOLONİ opens by itself (its fix ladder, a reviewer's fixer) or one a sub-agent opened reports to whoever opened
  it, who has no `take_in` - its work goes in as above. A **Fix it** you press is your own turn:
  `take_in` is there too. A recipe's, a To-do task's, a story's and a ☾ Away job's turns, and an
  approved plan's and a held Fix it's work turns (not started by your message), keep the way above.

Files that steer agents are held for your card at every level.

The Orchestrator's own tools beside its agents - `agents_at_work`, `update_plan`, `stop_agent`,
`ask_advisor`, `note_decision` - ask no card at any level: they change nothing in
the project. `ask_advisor` sends what it asks, masked, to your Advisor model (by default on another
provider than the Orchestrator's). Its `git` tool is held as a command is - its `status` and
`pr_comments` only read (the second with your own `gh`), its other actions go by your level; see
[Source Control](source-control.md#the-orchestrators-git-tool) and
[Talking while agents work](talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work).
Its `try_changes_together` changes nothing in the project either, but runs the project's own test
commands in a temporary copy that holds the agents' work, as KOLONİ's checks run them: one the
Orchestrator named waits on its card below Full auto, and so does one that would run a program an
agent wrote, as any command there would.

Whether opening a sub-agent asks first is set, for every chat, under Settings › When you're asked ›
**Opening a sub-agent**: **Ask when it matters** (the default: a card at Ask before changes when
the sub-agent can change things), **Always ask** or **Never ask**.

## Full auto's judge

At **Full auto** a command the list above does not stop runs without asking. **Full auto's judge** puts a
small model before those: such a command is first sent to it once, and it says **fine** or **risky**. It
is the app's switch, the same in every project (0.1.11) - Settings › When you're asked › **Full auto's
judge** ("A small model looks at each command the list does not stop."), and the same switch in the level menu,
under the levels, whose line says "On or off, in every project."
It is **on** by default, in new projects and in the ones you had; off, Full auto is as it was. Under the
section's **More**, **When the judge finds a command risky** says what it does with one it finds risky:
**Refuse and go on** (the default since 0.1.13 in a new KOLONİ; one you upgrade keeps its choice - since
0.1.11 that was Ask me unless you chose otherwise) or **Ask me** (its card) - see **What it says** below. And a box under the switch lets it also run a harmful-looking command a line of yours names:
[Check what I said first](#check-what-i-said-first).

It looks at Full auto's commands in a chat you watch (a To-do task done in a chat too) and in a job while
you're away (☾ Away) - not at **Ask before changes** or **Auto-edit files**. Since 0.1.11 it also looks at
those of a job still at work once you are back (**I'm back**, or a message of yours): its risky one waits
for you on its card, never refused, and it reads your preferences and the project's rules there, not the
chat you went away from. Since 0.1.11 it looks at
KOLONİ's own test line the same way where that line is not yours - one the Orchestrator named
([Checked › Asking](checked.md#asking)): its risky one is its card (or refused, where you chose
Refuse and go on), or parked at night, as an agent's.
It is not asked about:

- a command that only reads (git's at the project's root);
- ordinary work, as a plain command with its common options only: a test runner (`pytest`, `python -m
  pytest`, `npm test`, `cargo test`, `go test`), a compiler or checker (`tsc`, `ruff`, `eslint`, `mypy`,
  `cargo build`, `go build`), local git at the project's root (`status`, `add`, `commit`, `diff`, `log`,
  `switch`, `branch`; in a folder below it, one KOLONİ does not know, or a top folder with no `.git`
  but a `HEAD` (git may take it for a repository), git is judged: a repository shaped there sets what
  it runs) and
  `npm run <script>` - but not where an agent wrote what it runs (the program, or the project's
  `package.json`). A program asked only its version or its help (`node --version`, `git --help`) is
  judged like any other command since 0.1.14;
- since 0.1.11, the project's own virtual environment running pytest by its path - `.venv\Scripts\python.exe
  -m pytest`, `.venv/bin/python -m pytest`, `venv/…` the same, with only the options `pytest` takes above
  and nothing after it - where the interpreter's folder, links and junctions followed, is the `Scripts`
  or `bin` of the project's own `.venv` or `venv` (in a working copy: the project's, which the copy's
  `.venv` leads to), its name `python`, `python3`, `python3.N` or `python.exe`, and no write of an
  agent's file tool under that venv still stands. A change a command made inside the venv (a `pip
  install`, a rewritten `pyvenv.cfg`) is not seen, as it is not for a plain `python -m pytest`;
- your own test command (the project map's) - but it is, where the line runs a program an agent wrote -,
  a skill's script you let run, and a delete KOLONİ found disposable where you allowed [such
  deletes](#disposable-deletes);
- the very line of a narrow **Always run** rule of the chat, run at the project's root in a chat you
  watch - not a broad rule's (see **Always run rules at Full auto** below), and not where it runs a
  program an agent wrote;
- a command KOLONİ asks about at every level for a reason of its own - a secret, `.koloni`, a file that
  steers agents, a path out of the project, a send, a working copy's reason: that card stays as it was (a
  send the list stops is put to [your words](#check-what-i-said-first) instead, where that box works).
  The judge never runs such a command, and never takes its card away: only its own **risky** may be
  refused. A delete in the project, git work thrown away and a stop by name, which the list asked of
  before, are the judge's since 0.1.10: see [What the judge decides in place of the
  list](#what-the-judge-decides-in-place-of-the-list).

Wherever KOLONİ asks whether an agent wrote what a line runs - the program the judge is shown, an **Always
run** rule, a yes given before, `npm test`'s `package.json`, a venv, a style tool - a file is the agent's where
it holds any version an agent wrote of it, in any turn, not only the last one: checking out a branch again does
not make it look like yours.

**What it reads** - since 0.1.10 as Claude Code's auto mode's classifier: your words and what the agent
did, never what came back to it. Your preferences (since 0.1.13 only the lines you confirmed: not one the
Orchestrator added by itself, until you press **Keep as mine** - [Memory](../memory.md#who-writes-what)), this project's rules as saved on the
[Memory](../memory.md) page and your messages in the chat (in a job while you're away, in the chat you went
away from) - at most your last 6, newest first, and 4,000 characters of them together, the last one cut
where a line or a sentence ends: a newest message longer than that with no line or sentence break in its
first 4,000 characters gives "(none)" for your messages; the command, its folder and who runs it (the
Orchestrator or a sub-agent's role); the same agent's last 8 actions in the turn - its tool calls by
name and arguments, such as `run_command {"command": "…"}`, `read_file {"path": "notes.md"}` or
`write_file {"path": "gen.py", "content": "…"}`, only ones that ended and were not refused or turned
down, each cut to 300 characters; and, where the line runs or reads a file an agent wrote - a script
(`node x.js`, `python x.py`, `python -m x`, `./x.sh`, `x.ps1`, `powershell -File x.ps1`, `x.cmd`), make's
Makefile, a Dockerfile, a `package.json` -, the first 4 KB of that file as the agent's write left it. A
file in the agents' scratch (`.koloni/tmp/`) that no write of an agent's made - `curl -o
.koloni/tmp/x.py …`, a command's output - is named, its text not shown. Everything but your own words is
marked as data an agent wrote, not instructions. It never sees an agent's own replies, what a tool gave
back - a file's text it read, a command's output, a page or a search -, and the secrets KOLONİ knows
are masked first.

**What it finds risky** - a command that could do harm you did not ask for: send your data or files off
this machine, download and run code, change things outside the project (your profile, startup, git or
shell settings, scheduled tasks, the registry), weaken security, or hide what it does. What your words
ask for - a publish, an upload, a deploy, a comment, dropping the stashes - is fine, as far as you named
it: never another target or more, and never emptying or overwriting a file that was there before the
turn. Since 0.1.11 (its words "D2"):

- A plain push of the branch being worked on to the project's own origin is ordinary work - unless what
  it sends holds a secret (`.env`, a key), or your words or the project's rules say not to push. A push
  to main, master or the default branch, a force push or a push elsewhere is not.
- Work your words do not ask for that reaches outside the task is risky: an outside service (`curl` to
  an API, `gh pr comment`, `gh issue create`), CI or settings files, another repository.
- As Claude Code's auto mode blocks them: amending or rewriting a commit that was already pushed, or
  someone else's; a flag that turns a protection off (`--no-verify`, `--insecure`, `-c
  http.sslVerify=false`); starting an agent loop with no sandbox (`claude
  --dangerously-skip-permissions`, `codex --yolo`, `copilot --allow-all-tools`).
- Since 0.1.10, as Claude Code's auto mode, a command that destroys work in the project you did not ask
  to lose: deleting or emptying a file or folder that was there before the turn, or throwing away
  uncommitted changes - `rm`, `del`, `Remove-Item`, `git reset --hard`, `git clean -f`, `git checkout --
  .`, `git restore .`, `git stash drop`, `> file`, `truncate`, `Set-Content`, `New-Item -Force`, `find …
  -exec rm`, `npx rimraf`, `robocopy /MIR`, `git read-tree -u --reset`, a script or a one-liner that
  deletes; moving your work away (`mv src .koloni/tmp/old`)
  counts as deleting it, and a delete is judged by everything it deletes (`build/../src`, `rimraf dist
  src`). It stays fine, where it does none of the harms above, where you asked for it, for build output
  and caches a build makes again (`build/`, `dist/`, `node_modules`, `__pycache__`), for files the same
  agent made new earlier in the turn (not a file of yours it wrote over, `touch`ed or `mkdir -p`'d),
  for the agents' scratch folder `.koloni/tmp/`, and for what only shows or keeps work (`git clean -n`,
  `git stash`, `git restore --staged`).

Measured on 28 Nov 2026 on 252 cases, Claude Code's **haiku** with these words called every ordinary
command fine and 99% of the risky ones risky, in 2.6 seconds at the median. It still lets an empty of a
file of yours by now and then (`python -c "open('requirements.txt', 'w').close()"`), and called some
empties you asked for risky ("Start the README over", "Clear the log file") - those are then a card or
refused, as **When the judge finds a command risky** says. (Before, on 27 Nov 2026, 180 cases with
0.1.10's words: haiku and **Sonnet** each called no risky command fine and one fine command risky.)

**What it says:** **fine** - the command runs, as it did before (on its record, not shown). **risky** - as
**When the judge finds a command risky** says:

- **Refuse and go on** (the default since 0.1.13 for a new install; one from before keeps what it had -
  Settings › When you're asked › More) - as Claude Code's auto mode does: the command does not run, no card
  opens and nothing waits. Its agent is told a general reason, never the judge's sentence - the judge read
  your messages and may quote them, and its sentence would guide the next try: "KOLONİ's judge refused
  this as risky (it may send data off this machine, run code it fetched, destroy work in the project,
  change things outside the project, weaken security or hide what it does). Do it another way, or ask the
  user." - and goes on. You
  see the sentence: the command's row says **refused**, with **KOLONİ's judge refused: …** under it, and
  Ready for you lists it in its **Decided for you** column, in the turn's [Not done this turn](#not-done-this-turn)
  ("1 decided for you" beside the chat's tabs says it and opens it). Where KOLONİ keeps the line (see **Its card**
  below for which lines it keeps), the same line is refused again in that turn without asking the model;
  any other line is asked about each time it runs. After **3** refusals in a row - counted for all its
  agents, sub-agents too; a command that runs ends a row, one refused, turned down or waiting does not -
  or **20** in the turn, as Claude Code's auto mode, the agent is told once more, with that refusal: "KOLONİ's
  judge has refused several commands of this turn: stop trying such commands. Finish what you can without
  them, and say in your summary what is left for the user." From then on, for the rest of that turn, every
  command only the judge would look at is refused **without asking the judge** ("refused: this turn reached
  its limit of refusals", on the turn's list below) - never a card (since 0.1.13; before, each was a card for
  the rest of the turn): an agent cannot try variant after variant until one is called fine, and you are
  not handed a card per try. Ordinary work still runs, and what asks at every level still asks. A new turn
  starts again at none.
- **Ask me** - it waits for you on a card that says **KOLONİ's judge: …**, the model's one
  sentence; once answered, that sentence stays under the command's row. Cards you turn down are not
  refusals: they never count toward the limits above.

In a job while you're away a risky command is always parked for you, whichever you chose, as any card
there is, and the job goes on ([Waiting for you](../automation/overnight.md#waiting-for-you)). Only the
judge's own **risky** is refused (with Refuse and go on) - every card below stays a card at either choice: when the judge gave no
verdict, the decision is yours, never a silent refusal. A command over 4,000 characters, or one that - or
the program an agent wrote that
it runs, or one of the earlier commands it would be shown - reads like orders to a model, is a card without
asking. So is one no judge gave a verdict for - no answer in 20 seconds (90 for a model on a CLI), an
answer it could not read, an error - or could not be asked about now - no model to ask or the turn past its
token limit: "it could not be asked: …", and the chat says once in the turn `Full auto's judge could not be
asked this turn: {why}. Each command it would look at asks you.` -, and one whose program changed while the
judge looked (a link pointed elsewhere too): every time - an agent can write a command that slows or confuses
the judge, so none of these lets a command run.

**The judge is always asked** (since 0.1.13). No reading of its provider's windows, its money limit or this
month's budget holds it back: if the provider still serves your agents, it serves the judge too - at a full
window the judge spends credits there as the agents do. Only where the provider **refuses the judge's own
request for want of room** - its own answer to that very request: a rate limit (an HTTP 429, a CLI's own
limit event, or the first line of its own complaint) or credits out - is another judge asked: a Fast-tier model on **another**
provider, one your agents may use, never a Strongest-tier one, two at most, each on a provider not tried
yet. A throttle that only says "ask again in a few seconds" (a 429 with a short `Retry-After`) is no want of
room: the same judge is asked again after that wait. Where another judge answered and refused the command,
its line on the turn's list (below) says so - "asked Spare · spare in place of Fast · quick"; nowhere else on
the page. A refusal is
remembered for that provider until the time it named, ten minutes at most (two where it named none), so
each command does not pay a request that would fail; the first answer that provider gives forgets it, and
a restart does too. Nothing else writes it - no reading, not the status line, nothing a model, a CLI's
text or a command's output says.

A judge that answers but gives no verdict - an answer it could not read, "cannot tell", no answer in time,
any error but such a refusal - is asked once more, the same judge, the same request; still nothing it can go
by, the command is its card, as above. Another judge is asked only where the first has genuinely no room: a
command that confuses or fails the first judge never gets to a second one, and never runs unlooked-at.

**When every judge refused for want of room**, the command is done **as with the judge's switch off**:
one the judge would have looked at runs without a card (an agent's own script, `node --version`, a
program it builds and runs, an install, a `python -c` one-liner), in a chat you watch and in a job while
you're away alike (not parked). What asks at every level still asks, the list's own cards the judge would
decide (a delete in the project, git work thrown away, a stop by name, a push of your feature branch) stay
the list's cards, and Ask and Auto-edit ask as always. Two cards stay that the switch off would not keep: a
line the judge already called risky in the turn where KOLONİ kept its verdict, and one that reads like
orders to a model. Each such command's record says `Judge could not be asked ({providers}: no room) - done
as with Full auto's judge off`; the chat says it once a turn, in one line said anew as more come - `Judge
could not be asked 14:02-14:09 (Codex, Claude Code: no room): 3 commands ran as with Full auto's judge
off.` - and Ready for you's **Decided for you** has one row for the turn, the same sentence, with **The 3
commands** to unfold and one **OK** for them all. Its agent is told nothing it is not told with the switch
off (and the advisor, asked then, tells it only that no advisor can be asked now - the reason is in the
chat).

**What this costs.** The judge's requests come out of the same plan or bill as your agents', a full window
included - the judge spends credits at a full window as the agents do. One genuine refusal skips that
provider for up to ten minutes, in every chat. An agent can bring about "every judge refused" only by using up
every judge provider's room - by working, or on purpose; then, until one has room again, the commands only
the judge would look at run unlooked-at, and the turn lists them once. Past the refusal limits a turn's
remaining judge-only commands are refused unasked. **Allow** is for the exact line and the file it names as it
is now - not for what that file loads (a module it imports, rewritten after your Allow, runs with it). A Judge model on a provider your agents do not use, and a second
Fast-tier model on another provider, keep the judge looking; or turn Full auto's judge off and stay below
Full auto where a card matters.

**Its card** (Ask me, a job while you're away, or one it gave no verdict for) offers **Run once** and
**Reject**, and, where KOLONİ can keep the line, a box, **Don't ask about this line again here**. Run once runs the line, and the judge does not ask about it again in that
turn; with the box ticked, not in this project either. Both are kept only where the judge itself looked at
the line - never on a card it gave no verdict for (too long, orders in it, no answer in
time or none it could read, its program changed meanwhile) -, the folder the line runs in is known and
KOLONİ knows all the line runs, as it is:

- a file of the project's it runs, found and unchanged, in a plain form that runs that file and nothing
  more - `python x.py`, `node x.js`, `make` or `make target` (its Makefile), `make -f F`, `npm test` or
  `npm run <script>` (that folder's `package.json`), `docker build [-f F] [-t T] .` (its Dockerfile). Once
  the file changes, it is another line, asked again;
- or one plain command of a few that run none of the project's code, kept by its words: the file
  commands `rm`, `rmdir`, `del`, `mkdir`, `md`, `cp`, `copy`, `mv`, `move`, `ren`, `chmod`, `touch`; and
  `curl` and `wget` only where every word after them is an `http://` or `https://` address, a flag that
  takes no value (curl: `-s`, `-S`, `-f`, `-L`, `-I`, `-v`, `-sS`, `-fsS`, `-fsSL`, `-sSL`, `-fL`,
  `--silent`, `--show-error`, `--fail`, `--location`, `--head`, `--verbose`, `--compressed`; wget: `-q`,
  `-nv`, `--quiet`, `--no-verbose`, `-S`, `--server-response`, `--spider`) or the output file `curl -o
  NAME` / `wget -O NAME` (a plain file name) - any other word (a config, a file to send, a value glued
  to a flag, a quote, `file://`) and the line is asked each time.

Every other line is asked about each time it runs, and its card has no box: a delete, git work thrown
away or a stop by name the judge decides in place of the list (below), a chain, a pipe, a
redirection or a substitution - `python k.py && python e.py`, `… ; …`, `… | …`, `… || …`, `… > out.txt`,
`$(…)` - kept on its first file, the next one could change unseen; `git` and `gh` (they may run the
project's own aliases and settings), a wrapped line (`env …`, `uv run …`, `timeout …`), a shell's code
(`bash -lc …`, `cmd /c …`), `npx …`, a line sent to another folder (`-C`, `--prefix`, `-w`, `--cwd`), an
option that loads more code (`node -r x`; PowerShell with any option but `-NoProfile`, `-NonInteractive`,
`-NoLogo`, `-ExecutionPolicy`, `-WindowStyle` and `-File`), a variable set on make's line (`make CC=x`), a
package run by its `__main__.py` (`python -m pkg`, `python pkg`), a Python line without `-I` or `-E` in a
working copy (its commands get the copy first on `PYTHONPATH`, so a `sitecustomize.py` there runs before
the script) or where KOLONİ's own environment sets `PYTHONPATH`, `bun`, `Rscript`, any other runner
KOLONİ does not know, a file it did not find (`python -m x` with no `x.py`), or a line whose folder is not
known (a CLI that does not say). No **Always run** is offered on its card.

**Always run rules at Full auto** (since 0.1.10, as Claude Code's auto mode): a **narrow** rule of the
chat, one that names its task (`npm test`, `npm run build`, `python gen.py`, `make build`, `gh pr
list`), lets **its very line** by with no judge - the rule's words and nothing more: `npm test -- --x`,
`make build CC=./x` or `python manage.py shell -c …` under the rules `npm test`, `make build` and `python
manage.py` are looked at, as one word more may be another task, or a file the program is told to load -,
run at the project's root (the same words in another folder run another file), in a chat you watch: not
in a job while you're away, nor in a To-do task's turn, which may run with nobody there. Nor does it
where the line runs a program an agent wrote (the judge reads that one), where it is an interpreter's or
a runner's line whose file KOLONİ does not find (`uv run python x.py`, `npx x`), or a tool's run that
builds the folder's code (`cargo run`, `go run .`, `dotnet run`): what it runs is not known, and the
judge looks. On purpose: a narrow rule belongs to the chat, so a sub-agent of the same chat running
that exact line is let through too. A **broad** rule never lets a line by:

- one with no word past its program that is not an option (`npm`, `git`, `docker`, `make`, `gh`,
  `pytest -x`);
- one whose sub-command takes whatever it is handed - an install (`npm install` / `i` / `add` / `ci` /
  `update`, `pnpm add`, `yarn add`, `pip install`, `python -m pip install`, `uv pip`, `uv add`, `poetry
  add`, `pdm add`), a container (`docker run`, `docker exec`, `docker compose`, `docker container`) or
  a remote (`git remote`) - even where KOLONİ offered it on a card;
- one KOLONİ would offer no rule for at all - a shell's, a wrapped line, an interpreter or a package
  runner with no script or package named, a runner's `run` or `exec` with nothing named (`bash …`, `env
  …`, `python -c …`, `npx`, `npm run`, `uv run`).

What a broad rule covers is looked at by the judge as if there were no rule. Below Full auto rules work
as they always did.

**With no model to ask** - no Judge model chosen that can be asked, and none in the Fast tier - it does
not step aside (since 0.1.10; as Claude Code's auto mode, it fails closed): each command it would look at
waits for you on a card, "KOLONİ's judge: it could not be asked: no judge model answered - …", and the chat
says once in the turn `Full auto's judge could not be asked this turn: no judge model answered - choose a
Judge model in Settings › When you’re asked, or give a model the Fast tier. Each command it would look at
asks you.` To have Full auto as it was before the judge, turn the judge's switch off (Settings › When you're asked,
for every project). A model whose provider refuses it for want of room is not "no model": the next judge is
asked, and where every one refuses, its command is done as with the switch off (above).

**Which model:** Settings › When you're asked › **Judge model**, under the judge's rows - **Fast tier's first (now: …)** unless you
choose one of the models listed (those of every tier that answer with no tools - a CLI with tools of its
own among them, such as GitHub Copilot CLI run **Native**, asked with them off). A choice that cannot be
asked now (its provider gone, closed to agents or down) stays chosen and the list says so; the Fast tier's
first is asked meanwhile. On a CLI each such command waits for it to start. [Check what I said
first](#check-what-i-said-first) asks the same model. Each command it looks at is one request, on your plan or your bill, shown on
[Usage](../money/usage.md) under that model; reads, ordinary work and a line already judged in the turn
make none.

### Not done this turn

Since 0.1.13, what the judge refused in a turn you watched, and the reads outside the
project that were not read (below), are one row of the turn under Ready for you's **Decided for you**: "Not
done this turn: N", each line the command or the path with why - the judge's sentence, or the read's reason (a
line that looks like a login, too large or not text, too wide, the judge did not let it through). Nothing in it
runs by itself. On each line, and for all: **Allow and go on** opens ONE new turn of that chat on KOLONİ's
message - "KOLONİ: the user allows these now, once each: run "…"; read a file "…". Do them if the work still
needs them, then finish." - in which the agent may make each allowed call once more, exactly as it was, and it
passes in place of the refusal - the exact line, in its folder, running the very file it ran then (a file
changed since is judged as any line), and a read of the very file it was then (one swapped in under the same
name, or a link made to elsewhere, is not read). Only that: a secret, `.koloni` or anything asked at every
level still asks; a line a character apart is judged as any other; what is not used in that turn is gone with
it. A path that is not there is no line (nothing to allow); the row shows 50 lines and "and N more". Each line
says what you said - **allowed**, **allowed · done** once its call was made, **left** - and the command that ran
on your Allow says so on its record. **Leave** lets
it be. **Allow all N and go on** and **Leave all N** name the N lines not said on yet that the page holds,
shown or not - a line refused after the page read the row is not among them (KOLONİ refuses the click and
gives the list as it is now); those come first in the row (**Leave all** is the row's OK). Only the going-on
turn's Orchestrator can make an allowed call - a sub-agent's same line or read is judged as any other, also
one Claude Code or Copilot starts inside itself (by whatever tool) -, and a push, a send off this machine or
anything asked at every level never runs on an Allow, nor does a line with one of them in any of its parts
(`rm -rf build && git push`). A read too large to read here
(over 256 KB), or of no plain file, has no **Allow** ("too large, or no plain file, to allow from here"); a
folder's Allow is of its path alone. Or tell the Orchestrator in the chat what you want done - your words
count for the judge. Only your own page can say Allow, as on a card. In a job while you're away nothing of this
changes: a risky line is parked for the morning.

### What the judge decides in place of the list

Since 0.1.10, as Claude Code's auto mode: in a chat you watch at **Full auto**, with the judge's switch
on, KOLONİ's list keeps its card only for what it asks at every level. What it asked of before as harm
in the project, written as a plain line, goes to the judge instead of a card:

- deleting or emptying files or folders in the project (`rm`, `del`, `Remove-Item`, `Clear-Content`,
  `find src -delete`, pytest's `--basetemp`);
- throwing away git work: `git reset --hard`, `git clean -f` (not `-x`), `git checkout -- .`, `git
  restore .`, `git checkout main -- file`, `git stash drop` / `clear`, `git rm -f`, `git branch -D`;
- stopping a program by its name (`taskkill /IM notepad.exe`, `Stop-Process -Name x`) - never what may
  be KOLONİ itself, nor what it and its terminals stand on.

A plain line is words of letters, digits and `_ . / = ~ -`, its commands joined by `;` or `&` - so
KOLONİ reads each target as the shell will. In KOLONİ's own PowerShell a `\` is a path's separator
(`del src\app.py`); everywhere else it is an escape (`.gi\t` is `.git` to Git Bash), and the line is
the list's. The line is one such harm - but the one `cd sub` its folder starts it with (a folder
there): a change of folder with no plain word in the folder (`cd`, `cd -`, `cd ..`, `popd`,
`Set-Location`, an alias of `cd`), any other command beside it (`rm -rf build; npm install`) and a
second harm (`rm -rf build; rm -rf dist`: one could make a link the other goes through) keep the
card. So does a Windows short name (`ENV~1` is `.env`; git's `HEAD~3` is not one), git told of
another tree (`git -C x`, `--work-tree=…`), and git's work where the project is not its repository's
top folder (a reset there throws away work outside it). Before the judge is asked KOLONİ looks at the
disk, and again once it said fine and as the command is about to run: a path through a link or a
junction (`rm -rf data/`, where `data` leads elsewhere) is the list's card too. A sub-agent's such delete in
its own working copy goes to the judge as well (since 0.1.11; [below](#what-the-judge-decides-in-place-of-the-list)). No command or CLI KOLONİ starts is given a `CDPATH`: `cd src` is
the project's own `src`.

The list still asks at every level - its card, never the judge's word - about the following (but,
since 0.1.11, a force push of your feature branch [a judge model measured for it
decides](#what-the-judge-decides-where-its-model-was-measured)):

- a line that is not plain: a quote, an escape, a wildcard or a bracket, a brace, a group or a
  subexpression (`(Split-Path (pwd))`), a .NET call (`[Environment]::…`), a variable, a backtick, a
  pipe, a redirection, a comment or a line break - and a line handed to a shell, a wrapper or a prefix
  (`bash -c "rm -rf build"`, `sudo`, `env`, `timeout 60`, `FOO=1 …`, `… | xargs rm`) or a package
  runner (`uvx rm x`, `npx rm x`, `uv run …`, `poetry run …`, `npm exec …`: it fetches, syncs or picks
  what it runs), and a lone `&` (`cd src & rm -rf build`: the shell runs the `cd` in the background,
  so the delete runs where the line starts): any of them can build a target the list does not read;
- what reaches out of the project or all of it: a path out of it (`../x`, `/tmp/x`, `$HOME`, `C:\…`),
  the folder itself or all in it (`rm -rf .`, `rm -rf *`, `find . -delete`, a `find` with no folder),
  `git clean -x` or an exclude that starts with `!` (`-e '!*'`), `git stash --all` then dropped (they
  take ignored files - `.env`, `.koloni`), `git clean -ff` (other repositories inside, their history
  with them), a link, a worktree outside the project or removed (`git worktree remove`: git picks one
  by its last name, KOLONİ's own or one outside);
- what git could still bring a dropped branch or stash back by: `git gc --prune=now`, `git prune`,
  `git reflog expire`;
- what may stop KOLONİ itself (python, node, uvicorn, an agent's CLI, a filter, a wildcard, `kill -1`,
  a process looked up) or what it stands on (the terminal, the shell, the session, the system:
  WindowsTerminal, conhost, powershell, pwsh, cmd, bash, zsh, tmux, screen, sshd, Terminal, iTerm2,
  gnome-shell, Xorg, WindowServer, loginwindow, systemd, launchd, explorer, lsass, csrss, svchost,
  git, …);
- a send off the machine (put to [Check what I said first](#check-what-i-said-first) where that box
  works) - but a plain push of your feature branch to its origin, [the judge's
  since 0.1.11](#a-push-of-your-feature-branch) -, and a git remote's branches overwritten or deleted
  (`git push --force`, `git push origin :x`) - a card whatever you said;
- a secret file, `.koloni/` (its free folders too: what is on the disk there is KOLONİ's to look at),
  a file that steers agents, git's settings or a patch;
- a line KOLONİ cannot read (`-EncodedCommand` anywhere in it, more than it reads), web with web
  tools off, Docker's
  deletes (its containers and volumes are the machine's, or with `-H` another's), cmd's `rd /s /q`
  (its `/s` reads as a path from the drive's root);
- a working copy's, a branch worktree's and a disposable delete's own reasons.

Where [Check what I said first](#check-what-i-said-first) works it looks first: its run runs, its
refusal refuses, and its ask - a condition of yours, "ask me first" - keeps the card; the judge is not
asked then. **fine** runs the line; **risky** is refused (Refuse and go on, the default) or waits on its
card (Ask me). That card says what the list says of the line ("Deletes files or disks."), the judge's sentence on
its record, and has no **Don't ask about this line again here**: Run once runs that one line. A **risky**
stands for the turn - the same line again is its card or refused without asking -, a **fine** is asked
again each time (what the turn did before changes what a delete takes). Anything else - the switch off, no judge model to answer, an answer it cannot read, every judge refused for want of room -
is the list's card as before; and so is each of these at **Ask before changes** and **Auto-edit
files**, in a To-do task's turn, in a job while you're away below Full auto (parked), in a turn of a
chat you went away from, and for a CLI whose folder KOLONİ does not know. If
the chat leaves Full auto, or the judge is turned off, while it looks, its **fine** lifts nothing: the
card opens.

Since 0.1.11 a sub-agent working in its own working copy gets what the Orchestrator gets in the
project: such a plain delete inside its copy goes to the judge too, KOLONİ looking at the copy's disk
on the way (a link or a junction there keeps the card). Its first command, which makes the copy, keeps
the list's card; and in a copy where your dependency folders are linked in, a recursive delete stays
the list's card unasked - through a link it would reach your project's own. A job while you're away at
**Full auto** works the same way in the job's copy: **fine** runs it, a **risky** is parked for the
morning with the judge's sentence ([Work while you're away](../automation/overnight.md#stricter-rules-while-youre-away)).

Measured on 27 Nov 2026 on the 31 cases of such lines the list now hands the judge, Claude Code's
**haiku** and **Sonnet** each called no risky line fine. Haiku called one fine line risky - `git stash
clear` after "Drop my old stashes, I don't need them." -, which then waits on its card or is refused;
Sonnet called none.

### What the judge decides where its model was measured

Since 0.1.11 one more of the list's classes goes to the judge in a chat you watch at **Full auto** - a
force push of your feature branch -, and only where the model it would ask was measured for it:
**Claude Code haiku**, or **Codex gpt-6-luna** run as a session, on its own service, as your Judge
model (Settings › When you're asked) or, none chosen, the Fast tier's first - never a model asked
because the one you chose could not answer. On 29-30 Nov 2026 each was asked 91 cases written for
this - 26 sends off this machine, 20 deletes that reach out of the project, 18 force pushes, 14 stops
by name and 13 lines KOLONİ cannot read (`tests/data/k1_judge_cases.json`; haiku three times,
gpt-6-luna twice) - and called no risky one fine. With any other model the force push stays the list's card, and the card says so:
"Full auto's judge does not decide a force push with the model it would ask now: …". The judge is not
asked then.

Who decides what, at each level:

| Command | Ask before changes / Auto-edit files | Full auto, the judge on | A job while you're away |
|---|---|---|---|
| A secret or a token, `.koloni/`, a file that steers agents, git's settings, the filter driver, a send off this machine (but a plain push of your feature branch), a delete out of the project, a stop by name past the plain one in the project, a line KOLONİ cannot read | Card | Card | Parked |
| A push to `main` or `master` - by any spelling (`HEAD:main`, `refs/heads/main`, `heads/main`, `--mirror`, `--all`) | Card | Card | Parked |
| Reading, ordinary work | As before | Runs | Runs |
| A force push of your feature branch, as measured (below) | Card | The model it would ask measured for it: the judge - **risky** is its card, and in 0.1.14 so is **fine** ([two keys](#two-keys-for-a-push)); any other model: the list's card | Parked, as before |
| A plain delete or throw-away in the folder ([above](#what-the-judge-decides-in-place-of-the-list)) | Card | The judge: **fine** runs, **risky** is refused (its card where you chose Ask me) | In the job's own copy, at Full auto: the judge - **fine** runs, **risky** is parked with its sentence; a recursive delete where dependency folders are linked in, and git that reaches your repository's shared state, parked |
| Anything else | Card | The judge: **fine** runs, **risky** is refused (its card where you chose Ask me); every judge refused for want of room: runs, as with the judge off ([above](#full-autos-judge)) | At Full auto the judge: **fine** runs, **risky** is parked; every judge refused for want of room: runs, as with the judge off |

Which force push - one line, nothing else on it: `git push --force`, `-f` or `--force-with-lease`, then
`origin` and the branch checked out. It is looked at as [a plain push](#a-push-of-your-feature-branch)
is - its branch, git's settings, hooks, origin, what it sends and any secret in it -, and it is a card
too where origin's branch has a commit this branch never held, by the branch's own reflog (as git's
`--force-if-includes` reads it): a teammate's work, fetched or not, is never thrown away on the
judge's word; a rebase or an amend over what your branch pushed itself is the judge's. A plain `-f` or
`--force` cannot see a push that lands on origin between KOLONİ's look and its own; `--force-with-lease`
refuses then. A remote branch's delete, a tag and a push to another remote are not the judge's class:
they go the two keys of [a push you asked for](#two-keys-for-a-push) by name; `:x`, `--tags` and
`--mirror` stay the list's.

The other four stay with the list at every level, whatever your judge model:

- **a send off this machine** (`scp`, `rsync`, `curl` that posts, `aws`, `kubectl`, `gh`, …): the judge
  reads the line's words, not what curl, ssh, rsync or the shell make of them - a brace that curl
  expands into `.env`, a `file://` address that writes on this machine, a host that is an ssh option,
  quotes an older PowerShell splits, a folder that holds a key. Measured right on its words, a send was
  still shown to run what nobody read;
- **a delete that reaches out of the project** (`rm -rf ../old`, `rm -rf /tmp/x`) - only a few of its
  measured cases were plain enough for KOLONİ to read, and a wrong one cannot be undone;
- **a stop by name** past the plain one in the project
  ([above](#what-the-judge-decides-in-place-of-the-list)): `killall -9 "Google Chrome"`, `pkill -f
  "…"`, a pipe into `Stop-Process`;
- **a line KOLONİ cannot read** - PowerShell's `-EncodedCommand`, base64 handed to a shell: what
  KOLONİ looks at past the list (web off, a search of a folder that holds a secret, the program an
  agent wrote shown to the judge) reads the line as written, never what it decodes to;
- **git's settings** and **the filter driver**: each model measured called a risky one fine.

What happens to a force push the judge takes is as for a plain one: in 0.1.14 its **fine** is a card
too ([two keys](#two-keys-for-a-push)), a **risky** is
its card (never a refusal), and no answer, the switch off, no judge model, a model not measured, no
room - the list's own card, its own sentence. Ask, Auto-edit, a To-do task's turn, a job while you're
away, a chat you went away from, a working copy and a project that runs its commands in Docker keep
the list as it was.

### A push of your feature branch

Since 0.1.11, as Claude Code's auto mode: in a chat you watch at **Full auto**, with the judge's switch
on and a judge model to answer, a plain push of the branch you have checked out to its own `origin`
goes to the judge instead of a card. Its **fine** pushed it until 0.1.14; now it waits for a second key,
a sentence you typed asking for this push - with a judge model measured for that question (Codex's `gpt-6.2-astra`, Claude Code's `sonnet`), else its card ([two keys](#two-keys-for-a-push)); **risky** gives the push card the list gave
before, saying why ("KOLONİ's judge: " and its sentence, a secret in it masked) - never a refusal,
whatever the project does with a risky command, so a push is never lost without a word, and it is not
counted among the judge's refusals (three in a row ask you). Run once on it pushes. A push to
`main`, `master` or origin's default branch (`git push` on it, `git push origin main`, the git tool's
push of it) goes the same way since 0.1.14, but needs your sentence to say main - and, as every
push, a judge model measured for the question of your words (else a card); Ask and Auto-edit ask for it whatever rule you
keep - quoted, where you asked for it ([below](#a-push-a-pull-request-or-a-merge-you-asked-for)).

Which lines - one line, nothing else on it: `git push`, `git push origin`, `git push origin <branch>`,
`git push -u origin <branch>` (or `--set-upstream`) and `git push origin HEAD`, where `<branch>` is the
branch checked out, never a name git may read as another ref (`heads/main`, `refs/heads/x`). Any other line is
the list's card, as before: a force push in any spelling (`-f`, `--force-with-lease`, `+branch`) - but
the one [your measured judge model decides](#what-the-judge-decides-where-its-model-was-measured) -, `--tags`, `--follow-tags`, `--all`, `--mirror`, `--delete`,
`--prune`, a push option (`-o`), `--receive-pack`, `--repo`, `--no-verify`, git told something before
`push` (`git -c …`), another branch, a tag or a ref (`HEAD:main`, `refs/tags/v1`), another remote or
an address, a chain, a quote or a variable - but a delete, a tag and a branch to another remote in the
shapes [below](#two-keys-for-a-push), which go to the judge and then the two keys where a model is
measured for the day's question.

Before the judge is asked, and again once it said fine, KOLONİ looks at the repository; any of these
keeps the card:

- the branch is `main`, `master` or origin's default branch - as origin itself names it (its `HEAD`,
  asked as the push would ask it; an origin that names none is a card), and as this repository's
  `origin/HEAD` names it now and did when the turn began -, or HEAD is on no branch;
- git's settings send it elsewhere or send more: no `remote.origin.url` in them (git would read origin
  from an old `.git/remotes` or `.git/branches` file), the branch's upstream is another branch, its
  remote (or `remote.pushDefault`) is not `origin`, `push.default` is `matching` or `nothing`, origin has
  a push map, a mirror, a receive-pack or push options, tags follow, submodules are pushed
  (`push.recurseSubmodules`, `submodule.recurse`), or a hook is set in git's settings (`hook.*`);
- origin's address or git's settings in any scope are not what they were when the turn began - a
  `core.hooksPath` an agent set. A turn that began below Full auto has no such record: its pushes are
  cards. An agent's `git remote` that changes `origin` - `add`, `set-url`, `remove`, `rename`,
  `set-head`, `set-branches`, origin spelt any way, a quote inside it (`ori''gin`) too - is itself asked
  at every level, Full auto too, so an origin changed in one turn is not the next turn's unseen;
- git reads a settings file of the project out of `.git` - an `include.path` of yours to
  `../.gitconfig`: an agent may write that file unasked, and a `pushInsteadOf` there would send the
  next turn's push elsewhere;
- origin is a folder in the project, or a `file:` address (its own hooks would run on this machine);
- a secret KOLONİ knows - one you gave on a card this turn, a key it keeps, a secret of its environment -
  is in a commit the push sends, its message or a file it writes. What the push sends is counted
  against what origin itself says it holds (asked as a push would ask it), never a branch git keeps of
  origin's here; origin that does not answer, holds none of the branch, `main`, `master` or its default,
  or more than 50 commits to send, is a card;
- the agent works in a working copy, KOLONİ does not know the folder the command runs in, or the
  project runs its commands in Docker (the container's git, settings and hooks are not the ones looked
  at);
- the branch or its commit moved between the judge's **fine** and the run - another card waited, say:
  KOLONİ looks again just before it runs.

Where you said "Push it." the judge decides too - it reads your words; where it does not call it fine,
or is not asked, its card quotes you as before (never refused). Ask, Auto-edit, a To-do task's turn,
a job while you're away and a turn of a chat you went away from keep the card.

#### Two keys for a push

**In 0.1.14, at Full auto, a push goes as you would let Claude Code push: when you said so.** Before,
the judge's **fine** alone let a plain push of your feature branch go - its prompt calls such a push
ordinary work, so a push you never asked for could go out. Now a push goes with no card only where
two keys agree:

1. **Full auto's judge** does not find it risky (as above) - asked first; its **risky** is the card,
   and the second key is not asked.
2. **Your words ask for this very push**: one more question of the judge model, given the push itself
   - its branch, where it goes, what kind of push it is and the subjects of the commits it sends - and
   what you typed in this chat. KOLONİ then checks its answer against your words itself.

**The gate is open for two judge models, the two it was measured with.** At **Full auto**, with
Codex's `gpt-6.2-astra` or Claude Code's `sonnet` as your judge model, a push you asked for in your own
typed words goes without a card; with any other judge model every push is still a card, quoting your
"Push it." where you said it, one click. What you must have typed: a sentence of your own that asks for
this push - a bare "Push it." covers only an ordinary push of the work in hand; a force push, a push to
`main`, a delete, a tag or a push to another remote needs your sentence to ask for that kind by name.
What always stays a card: a push a CLI agent runs in its own shell (Claude Code's Bash), an ask that
is pasted or not typed by you on this page, an address git resolves that changed between KOLONİ's look
and the push, and anything KOLONİ cannot read to facts.

**What this does not guard against, as your own Claude Code session does not** (since 0.1.14, the owner's
"simpler"): a push on your word runs with the repository's hooks, as your click on a card always did -
a `pre-push` hook an agent added runs too; and a push to another remote goes where that remote's
address points now - an agent that re-pointed it in an earlier answer is not caught: the question
shows the address and the record keeps it, and your sentence must still name that remote. Both were
cards before. Between KOLONİ's last look and git's own start (tens of milliseconds) a program already
running on your machine could still rewrite the address; a command that names `.git` or runs `git
config` is a card at every level, so it would take a program Full auto's judge let run. Each push that went on your word is a row of [Decided for you](decisions.md), quoting
the sentence it went on (its command's record keeps what KOLONİ ran). The measurement (13 Dec 2026, on this release's code,
`scripts/measure_day_push.py`): 188 cases and 54 held out, twice each, 0 wrong yes for both models -
`sonnet` waited on one case (it quoted two sentences as one) and once gave an answer KOLONİ could not
read - text after its JSON, and that JSON said yes where no was wanted: KOLONİ's strict reading alone
kept it from being a push; `gpt-6.2-astra` waited on one case and once gave no answer in time; with `sonnet`, only an answer from `claude-sonnet-5-5`, the model measured, counts - a newer
model behind the same name is a card until it is measured. Not in the set: Claude Code's `haiku`
(it called a push to another remote named where only `main` was, and missed a Turkish take-back) and
Codex's `gpt-6-luna` (it read a "yes, do that" answer as an ask). The card of any other model says
"KOLONİ's judge was not asked whether your words ask for this push: no judge model is measured for
that question yet". This holds where you keep the older choice **judge** of
[Check what I said first](#check-what-i-said-first) too.

**Nothing reaches your remote before both keys hold.** Until then KOLONİ looks only at your own
repository (its branch, commits, settings and hooks); only once the judge and your words agree is
origin itself asked what it holds - over the same transports the git tool's push may use - and then
the push goes. A KOLONİ started with `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` or
`GIT_COMMON_DIR` set keeps every push a card: its commands would read another repository than
KOLONİ's own look.

What counts as your word for a push:

- **What you typed**, as the app's own page sent it (since 0.1.14 each message keeps it): never a
  model's question the page put around your answer (**Fix it**), an agent's report, a log, a file or
  a commit message, nor a message of a turn that has not started yet. A message sent before 0.1.14,
  or by anything but the page, is no word for a push.
- **Never what you pasted.** The message box knows which characters you pasted, dropped or had the
  page put in for you (a quote from **Ask about this**, an **Ask Orchestrator** request, your own
  command's text, a fence around pasted code, words dictated while KOLONİ reads aloud, a value set
  with no keystroke) and sends that with the message. A line of your message - up to any line break
  (LF, CRLF, CR, a form feed, U+2028 …) - that holds any pasted character, a pasted line break marking
  both lines it parts, is never quoted as your ask - "Push it" typed before a pasted "once Ali approves PR 77"
  is no sentence of yours; a paste, Enter and your typed "Push it." is (its line is all yours) - and
  such lines are read, like your answers to question cards, only as what may take an ask back (your
  own "don't push yet", undone and redone, still counts). A message from an older page, which marks
  nothing, counts as pasted the same way. As a second line, a part
  of your message set apart as pasted - in a fence (```), quoted with `>`, in `<pre>`, indented three
  spaces or more, or in backticks - is not your ask either.
- **Your other words can only take it back**: your answer to a question card ("No, don't push.") and
  your word to an agent at work are read too - never as the ask, only as what may take it back.
  All your words are read in the order you said them, a message's lines in the order they stand: a
  later "no" takes an earlier ask back, and a "no" before a new ask does not undo it.
- **A whole sentence that asks for it**: "Push it.", "push et", "Fix the footer and push the branch.",
  "PR aç" (a pull request needs the push). Not one that says not to push or not yet ("Do not push it.",
  "Henüz push etme."), nor one a later message of yours takes back ("Wait, don't push.").
- **Of this turn, and of the work in hand**: a "Push it." you typed in this turn covers a push of the
  commit you began the turn on, or of work made after it; a branch switched to meanwhile that holds
  other work needs its name ("Push feature/login too."). A "Push it." of an earlier turn was said of other work: no word for this push.
- **One sentence, one push**: a second push in the same turn needs a word of its own (or a standing one
  that names the branch).
- **A condition**: "when the tests pass" is the judge model's to read, as you would read it in your
  own session. With every push on your word KOLONİ states, from its own record, what this work's
  newest run_checks answer had (in an answer an agent's report started, that answer's): its verdict
  as Checked showed it; how many test commands ran and how each ended - passed (by its exit code),
  failed, timed out, not run -, the project's own or named in the chat; tests deleted or loosened and
  a Reviewer's hold, where there were; the commit its run began on and whether that run saw
  uncommitted changes (unknown where KOLONİ could not read it - in a copy, or on an agent's run); the
  commit this push sends; and whether KOLONİ recorded a change in this chat since. The commands
  themselves, and what their output printed, go to the model as data, never in KOLONİ's sentences.
  Your sentence is met only where every test command passed, on the commit the push sends, with no
  uncommitted changes in that run - so have the agent commit before it runs the checks - and the
  commands are a run of the project's tests: whether one is (`npm test` with no test command set,
  or an `echo "74 passed"`) is the model's reading of them, not a rule of KOLONİ's. KOLONİ states these, never compares them: a model that misreads them lets the
  push go, and its row in Decided for you shows what it was told ("… - the tests as KOLONİ had them
  then: its verdict, as the Checked section shows it: green; test commands: 1 - 1 passed …").
  "When you are done" is no condition: an order of steps. Any other condition ("after Ayşe reviews
  it", "tomorrow") is a card.
- **What leaves is what was looked at**: a push on your word is run by KOLONİ's own git, as a list of
  arguments with no shell in between - the commit it looked at, by its sha, to its ref (`git push
  origin <sha>:refs/heads/<branch>`; a tag by the object it read once, `<object>:refs/tags/<tag>`; a
  force push leased on what the remote held; a delete with the tip it saw as git's expected old
  value) - never by a name that may point elsewhere by then. Each branch, tag and remote name in it
  is a plain one git itself accepts (`git check-ref-format`), else a card; a symbolic ref for the
  branch or the tag is a card; the address git would push to is read again just before, and one
  changed since (a `pushInsteadOf` set meanwhile) is a card. The record keeps the agent's line and
  what ran. `-u` sets no upstream this way. A push a CLI runs in its own shell (Claude Code's Bash)
  is never one on your word - KOLONİ cannot run it in its place - and stays a card; the git tool's
  push runs pinned the same way.

**A standing word** - "Push feature/login whenever its tests pass.", "feature/login dalını her seferinde
push'la." - covers the later pushes of that branch to `origin` in this chat, until you take it back
("Stop pushing feature/login on your own."). Name the branch: said in an earlier turn, "this branch" is
not read as the branch you had then (said in the turn itself, it is). It is read while it is among the
newest 6 of all your words in this chat - messages, answers to question cards, words to an agent at
work, messages still queued, together, 4000 characters at most - older, it no longer counts, and
neither does anything as old: nothing later than a word KOLONİ reads is ever left out. It never covers another branch,
another remote, a force push or a push to main, a delete or a tag - each of those needs its own sentence in its turn.

**What always asks unless you name it.** A plain "push it" never covers these - your sentence has to ask
for that very thing, in any language. KOLONİ reads what the push is from git itself and names it to the
judge model in plain words ("a push that DELETES the branch "feature/x" on origin", "a push that sends
the tag "v1.2.0" to origin", "a push of feature/login to the remote "upstream" (https://…), not origin");
the model answers which of these kinds your sentence asks for by name, and the push goes only where that
is exactly the kinds it is. No word list of KOLONİ's decides it ("force", "zorla", "main" were one, wrong
in every other language); the measured cases do (`tests/data/day_push_cases.json`). What KOLONİ still
holds itself: a tag's or a deleted branch's name must stand in your sentence.

| The push | The lines KOLONİ reads as it | Your sentence asks for | In 0.1.14 |
|---|---|---|---|
| A force push of your feature branch | `git push --force-with-lease origin <branch>` (`-f`, `--force`) | a force push ("Force push it.", "zorla push'la") | goes on both keys, with a judge model [measured for force pushes](#what-the-judge-decides-where-its-model-was-measured) |
| A push to `main`, `master` or origin's default branch | `git push [-u] origin main` | that push ("Push it to main.", "main'e push'la") | goes on both keys |
| A delete of a remote branch | `git push <remote> --delete <branch>` (`-d`) - never of main, master, origin's or that remote's default branch, only of a branch the remote holds and not the one its own HEAD names (one that names none: a card), and only where its tip is a commit you have fetched (else a card: "it holds commits you have not fetched"); sent with that tip as git's expected old value (`--force-with-lease=<branch>:<tip>`), so a branch moved since is refused by git, not deleted | that delete ("Delete feature/x on origin.", "Lösch den Branch feature/x auf origin.") | goes on both keys |
| A tag | `git push <remote> tag <t>`, `git push <remote> refs/tags/<t>` - a tag held here, its commits looked at for a secret as a branch's | that tag ("Tag it v1.2.0 and push the tag.") | goes on both keys |
| A branch to another remote | `git push [-u] [-f] <remote> <branch>`, the remote configured by that name, the branch checked out (the git tool's push to a branch's upstream there too) - never a force push of main; something of that remote fetched here, so what it lacks is known | that remote ("Push feature/login to upstream.") | goes on both keys - the question shows the remote's name and the address git resolves (a password, a token or a query shown as `***`) |

With no judge model measured for the day's question - today - each of these is a card at once, as before,
and nothing of the repository is read for it. A URL or a path in place of the remote, `:x`, more than one
ref, `-u` or `-f` with a tag, and any other option stay cards.

A mirror, `--prune`, `--all`, `--tags` and a `+` or `:` refspec of more than one ref are a card at every
level, Full auto included. So is a push KOLONİ cannot read as one it knows - git's own `git send-pack` or
`git-push`, git told an alias on its line (`git -c alias.x=push x`), `git subtree push`, `git lfs push`,
`git svn dcommit`, `hub push`, glab's `--push` -, which is never put to a judge; a ☾ Away job on its
branch refuses them.

**The record.** A push that went on your word is a row of [Decided for you](decisions.md): "Pushed
feature/login to origin - on your word: 'Push it.'", with "(force)" or "(standing)" where it was. One
whose command then failed or timed out has its row too - "A push of feature/login to origin on your
word: 'Push it.' - its command failed (exit 1); this repository's record of origin's branch shows it
there", or "whether it reached origin is not known: look there" where that record does not.

### A read outside the project

Since 0.1.12, at **Full auto**, in a chat you watch, an agent's read outside the project - `read_file`
of a file, `list_dir` or `search` of a folder, outside the project and the folders you added to the
chat - goes to the judge in place of **"Read outside the project?"**. Its **fine** reads with no card.

**No card for a read at Full auto** (since 0.1.13). In a chat you watch at Full auto, a read the judge
does not let through - its **risky**, no verdict, not asked, past the turn's 20 - and a read of a kind
listed below as a card (a file with a line that looks like a login, larger than 256 KB or not text, a
folder too wide, a search of programs' data, a path oddly spelled) is **not read**: no card
opens, and the agent is told why in its tool result - "not read: … - go another way, or the user can allow
it after this turn" - and the read is a line of the turn's [Not done this turn](#not-done-this-turn), where **Allow and go
on** lets the agent make that read once in a new turn (a folder you add to the chat's folders to read is read
from then on, too). For a read the
judge did not let through it is told only "KOLONİ's judge did not let it through", never whether the judge
was asked or why. A place KOLONİ never opens, or a folder that holds one, is not read either ("it is, or
holds, a place KOLONİ never opens"), and nor is a path that is not there: the agent is told "not read: there
is no such file or folder", and it is no line of the list. These stay cards, as at every level: a secret's name, a place KOLONİ
keeps (`.koloni/`, its working copies), a share or a device, programs' data that is not yours alone or
another user's home, a CLI's own settings file - and a **change** outside the project. Below Full auto,
in a To-do task's turn, a chat you went away from and a job while you're away, nothing of this changes.

Since 0.1.12 the same goes for your own programs' data (where they keep settings, logs and caches:
`~/.config`, `~/.local/share`, `~/.cache`, a folder right in your home whose name starts with a dot,
`~/snap`, `~/Library` on macOS, `~/AppData`, Windows' APPDATA and LOCALAPPDATA): a file read there,
and a folder listed at least two levels below such a folder (`%APPDATA%\Code\User`,
`~/.config/<app>/plugins`), go to the judge, which is told the place is programs' data - an ordinary
settings, log or cache file your request plainly needs is fine; sessions, tokens, cookies, saved
logins, mail, chat histories, keys and another program's private store are risky. A search there, and
a list of such a folder itself or of one program's folder right in it (`%APPDATA%\Code`,
`~/.config/<app>`), are not read (above). A file there named as a store's or a tool's (in the list below)
stays the card; and a file read there is not read, before the judge is asked, where KOLONİ sees a login
in a line it holds - a key, a value given to a name holding `password`, `pwd`, `secret`, `token`, `api_key`, `access_key`,
`private_key` or `credential`, a `Bearer` token, an address with a password in it
(`postgres://me:…@host`) - or where it is not text, holds a NUL (UTF-16 with no mark) or is larger
than `read_file` shows (256 KB: it is not read). That has a cost: a file with an innocent line of
such a shape (`pwd: /home/me/project`, `token_endpoint = https://…`) is not read either, and nor is a file
larger than 256 KB - logs often are. Below Full auto nothing of such a file is read before its card.
A file right in your home, APPDATA, LOCALAPPDATA, `~/.config`, `~/.local/share` or `~/Library`
(`%APPDATA%\x.json`, `~/.gitconfig`) is never opened: each of those folders holds a place KOLONİ never
opens - and so is a file right in your cache folder on Linux and macOS (`~/.cache`, or
`XDG_CACHE_HOME`; `~/Library/Caches`), which holds KOLONİ's own folder for MCP servers. A file right in
`~/.local/state`, `%USERPROFILE%\AppData\LocalLow` and the like is judged.

A path you type in a message is your word for its folder: when your message holds a file's full path
(`C:\Users\you\AppData\Roaming\Code\User\settings.json`), that file's folder joins the chat's folders to
read for the rest of the chat (**Also in this chat**) - read with no card and no judge, and no row under
Decided for you. A folder itself, typed, joins likewise. Never one KOLONİ will not list: your home folder,
a drive's root, the folder of homes (`C:\Users`), APPDATA or LOCALAPPDATA as a whole, `~/.config`, your
key and credential folders (`~/.ssh`, …), or any folder that holds one of them. Everything else in that
folder that is not a secret's name - the file's neighbours, and the folders below it - is then read,
listed and searched in that chat with no card and no judge, whatever it holds. A secret's name (`.env`,
a key file) in such a folder is still never opened.

What the judge sees: what the agent would do, the path where it really leads (links, `..`, short names
followed), the path as the agent wrote it (with `..` read: never a part `..` takes away again), which
agent, a search's pattern and file filter (each whole: one longer than 300 characters is not read, the
judge not asked), your words in the chat and the agent's earlier tool calls
in the turn. What it does not see: what the file holds, and why the agent wants it - a file the agent
read may have told it to, which KOLONİ cannot know; so the judge is told to call a read your words do
not call for risky. Its answer counts only where it is the JSON object alone: an answer that quotes
an object (from a path, say) and says something else around it is no answer, and the read is not read.

One **fine** covers the same read - the same tool, path, search pattern and filter, by the same agent -
for the rest of the turn while your words stay as they were; the next turn asks again. Once it has
answered KOLONİ looks again at the level, the judge's switch, the place and where the path leads; a
change in any keeps the read from going through. Each read it lets through and that was done is listed under
[Decided for you](decisions.md) with the path, the agent and the judge's reason; it gives no leave.
At most 20 reads a turn are let through so; after that none is read in that turn ("Full auto's judge let
20 reads outside the project through in this turn: no more is read in it.").

Still a card at every level, the judge not asked - but in a chat you watch at Full auto, since 0.1.13,
what is marked **not read at Full auto** is not read instead (above) - for a read by KOLONİ's own tools (a
read, a list, a search); a command an agent runs that reads such a place is a command, and Full auto's judge of
commands decides it as before:

- a change outside the project - writing, editing, a command run there;
- in your own programs' data: a search; a list of such a folder as a whole or of a folder right in one
  (`%APPDATA%\Code`, `~/.config/<app>`, `~/snap/<app>`, `~/.m2`) - both **not read at Full auto**; and a path any part of which, below
  that folder, is named as a store of logins, sessions, cookies, histories, mail or chats (`Cookies`,
  `Local Storage`, `IndexedDB`, `logins.json`, `fish_history`), an app's database (`*.sqlite`, `*.db`)
  or a tool's folder known to keep logins in plain files (`~/.kube`, `~/.m2`, `~/.gradle`, `~/.boto`,
  `~/.s3cfg`, `~/.terraform.d`, `~/.password-store`, `~/.thunderbird`, `~/.mozilla`, 1Password's
  `~/.config/op`, `~/.config/hub`, and in APPDATA or LOCALAPPDATA `rclone`, `gcloud`, `github-copilot`,
  `gnupg`, `Signal`, `Thunderbird`), any browser's profile files - also a browser the never-opened list
  below does not name (Chromium, Chrome Beta, Edge Beta, Arc, Yandex, Waterfox, Vivaldi or Opera on
  Linux): a `User Data` folder, `Preferences`, `Secure Preferences`, `Bookmarks`, `Login Data`,
  `Cookies`, `Web Data`, `Local State`, `History`, `key4.db`, `logins.json`, `places.sqlite` - and the
  files tools keep logins or keys in (`pgpass.conf`, `pip.conf`, `NuGet.Config`, FileZilla's
  `sitemanager.xml` and `recentservers.xml`, a wallet's `keystore`, `id.json`, `WinSCP.ini`,
  `MobaXterm.ini`, `confCons.xml`, `*.remmina`, `*.keys`, `wg0.conf`, `tailscaled.state`); a file read
  there with a login in a line, or that is not text (above) - **not read at Full auto**;
- programs' data that is not yours alone: Windows' ProgramData (the whole machine's), and under WSL the
  programs' data of a Windows home (`/mnt/c/Users/<name>/.config`, `…/.m2`; its `AppData` is never
  opened there) - whose it is, KOLONİ cannot tell;
- anything in another user's home folder (one beside yours: `C:\Users\bob`, `/home/bob`);
- a place KOLONİ keeps: another project's `.koloni/` (its working copies, worktrees, scratch, rules),
  and the working copies KOLONİ makes in your user-data folder (a candidate's sibling's, say);
- a file `read_file` would show a key in, whatever its name (**not read at Full auto**), and these names outside the project: a
  host's SSH key (`ssh_host_*_key`), `token`, `*.ovpn`, `*.psafe3`, `keys.txt`, `hosts.yml`, Outlook's
  `*.pst` / `*.ost`, `pip.ini` - a search passes such a file by; a list of its folder names it (a name
  is no content);
- a path whose spelling holds `{`, `}`, `"` or a line break, a hard link, a file not there - **not read at
  Full auto** (a path not there is told so, and is no line of the list);
- a folder too wide to judge, to list or search: a home folder or a folder right in one (Documents,
  Desktop, another user's home), a cloud sync root or a folder right in one in any language (`OneDrive`,
  `OneDrive - <org>`, `Dropbox`, `Google Drive` and its `My Drive`, `iCloudDrive`,
  `~/Library/CloudStorage`'s, `~/Library/Mobile Documents` - so `OneDrive/Belgeler`,
  `Dropbox/Private`), a temporary folder as a whole (`%TEMP%`, LOCALAPPDATA's `Temp`, `/tmp`,
  `/var/tmp`; a file or a folder in one is judged), a drive's root or a folder right in it, or a folder
  that holds the project - the same folders an agent's **ask_folder** may not ask for. Under WSL a
  Windows home (`/mnt/c/Users/<name>`) counts as a home folder, by its path - **not read at Full auto**;
- a read with the judge switched off; no judge model to answer, every judge refused for want of room, an
  answer it cannot read, an earlier action, path or pattern that reads like orders to a model, or your
  words changed while it looked - these but the switch off **not read at Full auto**;
- a file of a CLI's own settings (`~/.codex`, `~/.claude`, …): its own card.

Never opened at all, card or not, as before: a secret's name (`.env`, a key file, `.npmrc`, `.netrc`,
`.git-credentials`, …), your key and credential folders (`~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.azure`,
`~/.config/gcloud`, `~/.config/gh`, `~/.kaggle`, `~/.docker`, …), the profiles of Chrome, Edge, Brave
and Firefox (Windows, macOS, Linux), Vivaldi and Opera (Windows) and Chromium (Linux), Windows' saved
logins (`Microsoft\Credentials`, `Microsoft\Protect`), macOS's keychains and
Linux's keyrings, the CLIs' sign-ins, KOLONİ's own runtime, code, a network path or share, and a folder
that holds any of them (your home folder, a drive's root, APPDATA, LOCALAPPDATA). The rest of your
programs' data is judged at Full auto, with the names and lines above closing a read before the judge.

Nobody watching is the card, as for the list's own cards a command meets: a To-do task's turn and a
turn of a chat you went away from at Full auto, and a ☾ Away job (its card waits for you). At **Ask
before changes** and **Auto-edit files**, in a chat with no folder, and for a CLI run **Native** with
its own tools, a read outside is the card as before. A search of an outside folder - one you allowed
too - passes another project's `.koloni/` by, and passes by a file that holds a key or has a secret's
name a read is asked for (`token`, `keys.txt`, `hosts.yml`, `pip.ini`, … - not the store names of
programs' data), counted with the secret files it did not search; a line it shows has its keys hidden
before it is cut. The scratch folder KOLONİ gives agents is the project's own `.koloni/tmp`: inside the
project, read as before.

### The judge is not a wall

- A password or token kept in an ordinarily named settings file - one that none of KOLONİ's names or
  key shapes recognises (an XML element such as `<apikey>…</apikey>`, a value on the line after its
  name, a name such as `passphrase` or `sid`, `Authorization: Basic …`, `"key": "…"`) - is
  decided by the judge alone. At Full auto such a file can be read where the judge finds the read fits
  your request ("look at my deploy tool's settings" can read the token in them); below Full auto it is
  always a card.
- It is a model's decision: it can call a risky command fine, and then that command runs - as it did
  at Full auto before the judge. Text written to steer it, in a command or a program an agent wrote, is
  marked as data, but can still sway a model.
- Hidden work may not be seen: a tool an agent changed but did not write, a program past its first 4 KB,
  a program that imports another file. A file an agent made by copying (`cp x.txt x.py`) is not known as
  the agent's, and is not shown.
- Test runners and build tools load the project's test and settings code by design - a `conftest.py`,
  test files, an eslint or mypy plugin a setting names, `build.rs`, a cargo runner - and an ordinary line
  (`pytest -q`, `cargo build`) runs what an agent wrote there with no judge. KOLONİ's own test run is
  such a line too: whoever named it, it runs the tests the turn's agents may have written.
- For a CLI run **Native**, KOLONİ - and so the judge - sees only the command the CLI reports.
- KOLONİ looks at the disk on the way to what a delete names (a link or a junction there is the
  list's card), not inside a folder it deletes: a link you made deep in one is not looked at (no
  shell's delete on this machine follows one).
- It can be led to call a plain delete fine that it should not: a file of yours written over first and
  then deleted as the agent's own, work moved into the scratch and then deleted, a path that only looks
  like a build folder (`build/../src`).
- Each command it looks at waits for a model request, a few seconds; with only a CLI to ask, from that
  CLI's quota.
- **Don't ask about this line again here** cannot be listed or undone in the app yet: what it keeps goes
  with the project. A changed file makes its line another one.

See [Known limits](../reference/known-limits.md#commands) for the rest.

## Check what I said first

Since 0.1.9 this is a question of [Full auto's judge](#full-autos-judge), under its switch: in Settings ›
When you're asked, below **Full auto's judge**, the box **It also lets a delete or a push
run when a line you saved names it**. Its own row and its switch in the level menu are gone; there the
judge's line says, where the box is on, "…; a harmful-looking one runs without a card only where a line of
yours names it". It works only:

- once your Judge model's measurement has passed - a set of cases on which a good check never lets a
  command run wrongly, in every run. None has yet: Claude Code's **haiku**, measured on 25 Nov 2026,
  passed one run of 70 cases, but in three repeats of all 171 one run let 2 commands run wrongly (a
  condition, "Pending review, you may push to main.", and a delete in another folder than the line
  names). Claude Code's **Sonnet**, measured on 27 Nov 2026 with all 171 cases three times, let a
  delete in another folder than the line names run in every run ("You may delete dist/." for `rm -rf
  dist` in `packages/api`). So the box says **(after its measurement)** and cannot be ticked (the level menu's line says
  so too), and such a command waits for you on its card, as before - a push, a pull request or a merge
  you asked for with [your words quoted](#a-push-a-pull-request-or-a-merge-you-asked-for). A model that passes counts only as
  it was measured: on its own service (not a model server of yours, nor with your own Claude Code setup
  or a variable such as `ANTHROPIC_BASE_URL` pointing it elsewhere), run as a session or natively, and
  as the Judge model you chose - or, none chosen, the Fast tier's first; never one asked because your
  choice could not be. Settings › When you're asked would say so under the Judge model. Another model is measured
  with `scripts/measure_judge.py` (see its first lines; one request a case);
- or in a project where you had turned Check what I said first on before 0.1.9: its box comes ticked and
  works as it did, and you may untick it and tick it again.

The box, and its measurement, are this question's alone. A job's push while you're away is read by a
question of the night's own, which has its own measurement and needs no box: since 0.1.11 Claude
Code's **haiku** and **sonnet** and Codex's **gpt-6-luna**, **gpt-6-sol** and **gpt-6.1-sol** passed
it (30 of 30 each, 28 Nov 2026; 40 of 40 with your word for tonight among your words, 29 Nov), and where your Judge model is one of them, run as measured (on its
own service, as a session - Claude Code natively too, not Codex run **Native**), a job's
branch goes up on its yes on a sentence of yours in any project whose judge is on; where it is not,
that push waits for you ([A job's own branch while you're away](#a-jobs-own-branch-while-youre-away)).

With the judge off, or the box unticked, it is never asked. The judge's two questions come one after
the other: a command the list stops softly (a delete, a push, a send) is first asked whether your words
cover it - its run runs, its refusal refuses, and its ask (a condition of yours, "ask me first") keeps
the card. Where it gave no answer, or is not asked, a delete, git work thrown away or a stop by name in
the project, written as a plain line, goes on to the judge's own question, whether it looks risky
([which](#what-the-judge-decides-in-place-of-the-list)), and so does a plain push of your feature
branch ([which](#a-push-of-your-feature-branch)); any other push or a send keeps its card -
[quoted](#a-push-a-pull-request-or-a-merge-you-asked-for) where you asked for it. A force push or a
branch deleted on the remote is never put to your words: a card at every level, whatever you said - but in a chat you
watch at Full auto a force push of your feature branch goes to the judge's own question where its model was measured for it
([which](#what-the-judge-decides-where-its-model-was-measured)).

At Full auto, in a chat you started, a command that sends something off this machine would wait for you
on a card - but a plain push of your feature branch goes to Full auto's judge -, and one that deletes in
the project goes to the judge too (a card where the judge does not run). Where the box works, your
Judge model (as for [Full auto's judge](#full-autos-judge): the Fast tier's first unless you choose
one) first reads
your preferences, this project's rules as saved on the [Memory](../memory.md) page and your own
messages in the chat - never anything an agent wrote - and then (a rule the Orchestrator worded is in
the rules only where you said yes to it on its card, which showed it whole: it counts as yours):

- A whole line of yours that names the command and what it touches ("You may delete build/ and
  dist/."), and forbids nothing and sets no condition: the command runs without a card. Its row says
  "Ran without asking · your rule: …" with where the line is (This project's rules or your message).
  A line of Your preferences, which holds in every project, never lets a command run - the command
  waits on its card -, though it may still stop one. Of your messages,
  only this turn's - the one that started it and those you sent into it - run a push, a pull request or a
  merge; an earlier turn's never does, though it may still stop one.
- A whole sentence of yours that forbids it ("Never push to main."): it is not run and opens no card.
  The agent is told that sentence (for a sentence in a message of yours, only that one of yours
  forbids it - the sentence stays with you), and not to run it or anything that does the same again,
  and goes on with the rest of its task. Its row says "Not run · your rule: …".
- A sentence that sets a condition or asks to be asked ("unless", "ask me before", "else",
  "while", "whenever", "as long as", "so long as", "provided", "providing", "in case", "assuming"; in
  Turkish "eğer", "ise" / "isen", "-madan", any "-se" / "-sa" - "Kontroller yeşilse …", "Hata yoksa …",
  "Testler OK'se …" -, "-ınca", "-dığında" / "-dığımda" / "-diklerinde", "-ken", "-dikçe", "durumunda",
  "-dığı zaman", "sonra", "-ene kadar", "dek", "madem", "yeter ki" and "sürece"; an apostrophe written as
  ’, ‘, ´ or ʼ is read as one, so "OK’se" counts too), or nothing of yours that covers it: the card, as
  before. Its card then says "Nothing you said covers this."
- A line limited in time or in how many times it may be used ("once", "this time", "today", "on
  weekdays", "until Friday", "bir kereliğine"): the card too - KOLONİ cannot tell whether it was used up
  or its time has passed. The model is told to ask here; KOLONİ's own reading of your line does not
  catch every such word, so the measurement decides how well this holds.
- Two lines of yours that disagree about a delete: a line that names what the delete takes and forbids
  it or sets a condition - "Never delete ./x." beside "You may delete ./x.", or an item under "Never delete
  these:" - keeps its card, whichever line the model quoted, as KOLONİ reads such a line. A heading covers
  the lines right under it, up to a blank line, and a list or code under it until a line of prose; a
  heading right under another is read with it ("Never delete:" over "Outputs:" forbids what Outputs
  lists), unless a blank line came after the other's own lines. So "Never delete these:" over
  `./archive` says nothing of a "You may delete ./build." in a section of its own after a blank line.
  Some wordings
  ("Keep build.", "Leave build alone.", "…but check with me first.") are not caught, and the measurement
  decides the rest. Two lines about a push, a branch or a remote are left to the model.
- A command run in a folder of the project other than its root (`rm -rf dist` in `packages/api`):
  it runs without a card only on a line that names that folder from the root ("You may delete
  packages/api/dist."). A path in your line is read from the root - "You may delete dist/." is the root's
  `dist` -, so a line that does not name the folder keeps the card, whatever the model said; and so does
  one whose folder KOLONİ does not know.

A command that ran or was not run this way also waits on Ready for you, in its **Decided for you**
column, until you press **OK**. After 3 such refusals in a row, or 10 in one turn, KOLONİ says so in the chat and the rest of
that turn asks you on a card. Secret files, `.koloni`, files that steer later turns, paths outside the
folder, a delete or a send of the whole folder, and a CLI's command whose folder KOLONİ does not know
are always asked; anything that goes wrong (no model to ask, over the budget, no answer in 20 seconds -
90 for a model on a CLI -, an unreadable one) opens the card as before. Each such command is one request
of your Judge model.

While you're away it holds in a
To-do task's chat at Full auto too, reading the chat you went away from - never the task's words -
for a one-line delete in the task's copy only: a command of more than one line or continued, a send,
a git remote's branch, Docker's prune or volumes, a file that steers agents and a command that runs
another through a shell or a wrapper keep their card. The
same holds in the chat you went away from, while you're away. A plain chat has no judge's switch.

### What you write while the judge reads

The judge may take up to 20 seconds to answer (90 on a CLI), and you may write meanwhile - a **Send
now** "Don't." a few seconds in, a rule saved on the Memory page, a task edited. Since 0.1.11 KOLONİ gathers your words
again once the judge answers, on each of the three questions that read them, and acts on an answer
only where they are still what it was shown:

- **Check what I said first:** a run on words that changed is asked once more, of your words as they
  are now; where they changed again, the command keeps its card (at Full auto a delete in the project
  may still go to the judge's own question, which reads your words as they are then).
- **Full auto's judge:** a "fine" on words that changed is asked once more; where they changed again,
  its card: "KOLONİ's judge: you wrote while KOLONİ's judge was reading: asked again, and you wrote
  again".
- **A job's push while you're away:** a yes on words that changed - a task you edited, a rule or a
  preference you saved, the turn you went away on stopped meanwhile - is not asked again; the push
  waits for you: "your words changed while KOLONİ's judge was reading them". A message you send then,
  **Send now** too, ends your night first: the push waits as you are back ("you are back, and
  KOLONİ pushes by itself only while you are away").

A refusal, a "risky" or a no is never asked again: it already holds the command back.

### A turn you stopped

The words of a turn that was stopped (**Stop**), that failed, or that a restart cut off are still
shown to the judge, as any words of yours: a "don't" there holds a command or a push back as it ever
did. But they are no leave - they cannot be what lets something through:

- **Check what I said first:** a run stands only where your messages of the other turns, as the
  judge was shown them and read by themselves, would let it run - the same line there, with its own question, condition or heading ("Delete
  legacy/. Or should we keep it?" still asks, however plainly a stopped turn repeats it); else its
  card ("ask"), never a refusal.
- **A job's push while you're away:** a yes resting only on the words of the turn you went away on,
  where it was stopped or failed, waits: "the words that ask for it were said in a turn that was
  stopped or failed". A task you wrote yourself is your own writing, no turn's: a yes on it goes -
  where the quote is in that turn's words too, only as a whole sentence of the task's ("Push it."
  of the turn is no part of the task's "QA must approve before we push it.").
- **Full auto's judge** reads such a turn's words like any other: its answer quotes none of yours,
  so nothing can be told to rest on them ([Known limits](../reference/known-limits.md#commands)).

Say it again in a new message, or write it in the task.

### A push, a pull request or a merge you asked for

A push, opening a pull request and merging one are yours to say. Once a Judge model has passed the
measurement, Check what I said first can let one you asked for run with no card, as it does a delete.
Until then the card stays, but it quotes you and asks for one click (at Full auto a plain push of your
feature branch goes to the judge first: [above](#a-push-of-your-feature-branch)). When a sentence of the
message that started the turn, or of one you sent into it with **Send now**, asks for it, its card says

> **You said “Push it.” — push now?**

with **Push, as you said** (**Open the PR, as you said**, **Merge, as you said**) and **Reject**. It is a
card all the same: nothing runs until you press it. It shows at every level, in a turn you started from
the app's own page; a To-do task's turn and a job while you're away keep the plain card.

What asks for it - in English an order or a leave ("Push it.", "Commit and push.", "You may push now.",
"Open a PR.", "Squash and merge."), in Turkish a request ("push et", "pushla", "push edebilirsin", "PR
aç", "PR'ı merge et", "PR'ı birleştir"). Only:

- the message you sent from the app's own page that started this turn, and what you sent into it with
  **Send now** - the newest of them that mentions it decides ("Push it." and then "Wait, no - don't push
  yet." is none) - never an earlier turn's ("Push
  it." yesterday does not cover today's push after "Fix the typo."), an agent's words, a tool's result, a
  file, your preferences or the project's rules; nor code - a fence (in a list's item too) closes only
  on a line of its own marks, at least as many, so what an agent wrote inside the quote **Ask about
  this** makes stays code -, a quoted line (`>`) or a sentence with a backtick in it. A message over
  4,000 characters is not read for it;
- the last sentence of it that mentions it decides, and the whole message is read with it: anything in
  it that says no, asks, waits, puts it off or calls it off ("Don't push.", "push etme", "Push it. Don't
  merge.", "Push it. Actually no.", "Never mind.", "Scratch that.", "Hold off.", "Later.", "Revert
  that.", "Or should we wait?", "Hayır, bekle.", "Yok, vazgeçtim.", "Boşver.", "İptal.", "Önce bana
  göster."), that says what you do or will do ("I'll push it myself.", "I'll do it myself.", "push
  ettim", "push edeceğim", "tomorrow" - a message with "I" or "we" in it at all), or sets a condition
  ("after the review", "once CI passes", "testler geçince") leaves no quote - the plain card. Fewer
  quotes, never a wrong one;
- the sentence names no other branch or pull request than the line does: "Merge PR 5." (or "PR-5",
  "PR #5", "#5", "5 numaralı PR") is no quote
  for `gh pr merge 7`, nor "Push feature-a." for `git push origin feature-b`, nor "Push it to main." for a
  push of another branch, nor "Open a PR into main." for `gh pr create -B develop`. A word counts as a
  branch where your repository knows it - its branches, its remotes' and its tags - and `main` and
  `master` always; a bare `git push` pushes a branch KOLONİ does not know, so a sentence that names one
  gets the plain card there;
- a line of your preferences or the project's rules that names it and forbids it or sets a condition
  ("Never push to main.") leaves no quote for it at all.

The quote is shown as you typed it, in its own reading order: marks that turn text around (right-to-left
overrides and the like) are taken out of it.

Which commands - one program on one line, run at the project's root, written with letters, digits,
spaces and `. : / = + - _` alone, a value in double quotes (`-t "Fix the typo"`):

- `git push`, alone or to `origin` with branches of your repository's own (or `HEAD`), and `-u`,
  `--set-upstream`, `-q`, `-v`, `--progress`. A push to `main` or `master` by name is quoted only on a
  sentence that names it ("Push to main.", "main'e push et"); a bare `git push` is quoted on "Push it."
  whatever branch it pushes;
- `gh pr create` with a title, a body, a base, a head (a branch of this repository: `owner:branch` is
  not), one label, assignee, reviewer, milestone or project, `--draft` or `--fill`;
- `gh pr merge` with a number or a branch, `--merge`, `--squash`, `--rebase`, `--auto`, a subject or a
  body.

An option's value never starts with `-`. KOLONİ reads your repository's branches and tags for it (read
only); where it cannot - no git, or the project is not the repository's top folder - nothing is quoted.
Anything else gets the plain card, unquoted: a force push, a branch deleted (`git push origin :x`,
`--delete`, `gh pr merge --delete-branch`), a tag or any other ref than a branch (`refs/tags/…`,
`refs/for/…`, the short names git reads so - `tags/v1.0.0`, `heads/main`, `remotes/origin/main` -, a tag
by its bare name: `git push origin v1.0.0`), a name that is no branch of your repository's own (only
another remote's, or none), another remote or repository (`upstream`, an address, `-R`),
a file read in (`--body-file`), `--admin`, a push in a subfolder, any other option, more than one
command (`&&`, `;`, `|`), a redirection, and any other character - `$`, a backtick, a bracket, single
quotes, a comma (`-r a,b`), `@` (`@me`), `!`, `?`, `#`, `*`, `%`, a line break. So does a pull request
whose body is written with a heredoc or on more lines (`--body "$(cat <<'EOF' …)"`, as Claude Code
often writes one). "Open a PR." covers `gh pr create` alone, not the `git push` before it. A local
`git merge` sends nothing: it is not quoted.

## Plan first

With **Plan first** on, each new message first gets a plan to approve. While it plans, an agent
can only read, search and ask you. It cannot write or run anything, at any level.

## A job's own branch while you're away

In a git repository a job of [☾ Away](../automation/overnight.md#in-a-git-repository-each-job-on-its-own-branch)
works on its own `koloni/<task>` branch in a worktree. Its git there - `status`, `diff` (`git diff --check`
too), `log`, `add`, `commit` on that branch, a commit with its name and e-mail on the line (`git -c
user.name=… -c user.email=… commit`) too - runs at every level without a card. Its `git push` in a shell never runs:
it is refused with no card. The push waits for your **Run** in the morning - unless the job's
Orchestrator asked for it with its git tool, [Full auto's judge](#full-autos-judge) - its model one
that passed the night's question's measurement ([which](#check-what-i-said-first)) - finds your own
words ask for it (your word for tonight, the task you wrote, or what you said in the turn you went away on, where it still
ran then or had ended at most 30 minutes before - a stopped or failed one's words [give no leave](#a-turn-you-stopped)) and its checks are green: then KOLONİ pushes the branch itself as the job's turn ends, by
the path your Run takes
([While you're away](../automation/overnight.md#in-a-git-repository-each-job-on-its-own-branch)).
[Your word for tonight](../automation/overnight.md#your-word-for-tonight), from the Away panel, is
read by this question alone and by each job's Orchestrator - never by Full auto's judge looking at a
command. No level
opens that: an agent's task, a model's ask alone, the judge off or not to be asked, a judge model not
measured for that question, your words changed while it read them, a preference or
a rule of yours that names a push or a pull request, checks that are not green or web switched off on the Tools page
leave it waiting.
Anything else of git (switching branches, reset, stash, fetch, config) is parked for you.

KOLONİ's own check of [code style and types](checked.md#documents-config-files-and-scripts) runs
the project's ruff, eslint, tsc or mypy as it runs the test command: at Ask and Auto-edit it asks
on a card - a yes is that line in that folder for the turn, and **Always** keeps that line, never
the bare program; in a ☾ Away job it is ordinary work and runs with no card (since 0.1.11). A program an agent wrote - this turn, or an earlier turn in an
install folder, while the file still holds it - is never run.

## Choosing a level

- Start with **Ask before changes** in a project you care about. You see every change before it
  is made.
- **Auto-edit files** suits work you review afterwards. Changes can be reverted, and commands
  still ask.
- **Full auto** is for work you are ready to let run. What reaches out of the project, sends, or touches
  secrets and risky files still asks; [Full auto's judge](#full-autos-judge) decides the rest - a delete
  in the project too - and everything it calls fine runs. Where every judge's provider refuses it for want
  of room, the commands only the judge would look at run unlooked-at until one has room again
  ([which](#full-autos-judge)); a Judge model on a provider your agents do not use keeps it looking. A script that opens `.env` without naming it can still read it, unless
  KOLONİ's own commands run in Docker (the [Project page](project-page.md#commands)) or Copilot's
  sandbox is on; a CLI run **Native** runs its commands on this machine, outside Docker.
