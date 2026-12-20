# Permission levels

The permission level decides what agents may do without asking you first. Since 0.2.1 there is one:
**Full auto** - **Auto-edit files** is gone, and a chat that was at it is at Full auto now
([upgrade notes](../reference/upgrade-notes.md#021)). It stands in the message box's row as two comb cells and its
name; a click opens its menu - the level, with its line, "Changes and commands run; harmful ones ask, risky ones as
Settings says", [Full auto's judge](#full-autos-judge) and **Plan first**. (Its **Test and review changes** switch is
gone since 0.2.0: when to run the tests is the Orchestrator's - [its own tools](../tools/built-in.md#the-orchestrators-own-tools).) Every
chat is at Full auto: one you start, one KOLONİ opens itself (**Plan it in a chat**), and one asked for by a request
that does not come from KOLONİ's own page. KOLONİ takes a message only from its own page: one sent from anywhere else -
a program on your machine, an agent's command - is refused
([what a request from elsewhere may do](../security/model.md#what-a-request-from-elsewhere-may-still-do)). Before
the first chat the level shows what a new chat starts at; while Settings are not read yet it says "Not known yet",
and a first message makes no chat until the level is shown - send it again then. A message carries the level the box
shows as you press Send; a page left open from before 0.2.1 that still shows Auto-edit is told "Auto-edit is gone in
0.2.1 - every chat is at Full auto now" and sends nothing - reload it. Each time its words stay in the box of the chat
they were for, and the box says why.

The level carries a small warning mark: "Commands run on this machine without asking." is its tooltip and a line of
its menu, and a screen reader says it with the level. The closed chat's small message box, which does not show the
level, says it in a line of its own.

**What Full auto holds, and what it does not.** KOLONİ's own file tools - read, write, edit, search - stay in the
project folder (and the folders you added to the chat) unless you open a path on its card - or, for a read, the judge
lets it through: that is held by code, whatever the agent asks. A command is
another matter: KOLONİ reads its **line** as text, and a line that names a place outside the project, a secret, or
something KOLONİ cannot read is held (a card, or the judge). That works against an honest model; it is no wall against
a deliberate one - a script an agent wrote, or a line spliced so KOLONİ does not see the name, runs. Nothing ties a
command running on this machine to the project folder. What remains is the record (every command, every changed file,
in the chat and on [Decided for you](decisions.md)), git, and **Stop**.

| Level | In short |
|---|---|
| **Full auto** | Changes and commands run without asking. Harmful ones still ask; one [the judge](#full-autos-judge) finds risky is refused or asked, as Settings › When you're asked says. |

## What asks at Full auto { #what-asks-at-each-level }

"Card" means the agent stops and waits until you answer on a card in the chat.
"Runs" means it goes ahead without asking.

| Action | At Full auto |
|---|---|
| Reading, listing or searching files in the project | Runs |
| Changing a file | Runs |
| A command that only reads, such as `cat`, `ls` or `git status` (a path it names that is a secret's name - an option's value (`--file=x`, `-Path:'x'`) and a name written in quoted pieces (`.e'nv'`) too - is a card; where git tracks a link in the folder that leads out of the project, onto a secret-named folder (`.ssh`, `.git`) or `.koloni` in it, or up the tree (`here` leading to `.`) - a cloned repository's symlink -, it is any other command: it goes to [Full auto's judge](#full-autos-judge), whatever its words, told those links - so does ordinary work such as `pytest` or `git diff`, and a line a narrow **Always run** rule covers; a link made on this machine is not looked at: [known limits](../reference/known-limits.md)) | Runs |
| Any other command | Runs, unless [Full auto's judge](#full-autos-judge) finds it risky |
| A command that keeps running, such as a dev server | Runs |
| A command that deletes or empties files in the project, or throws away git work, written as a plain line (`rm -rf src`, `Remove-Item`, `git reset --hard`, `git clean -fd`, `git checkout -- .`, `git stash drop`, `git branch -D`) | Runs, unless [Full auto's judge](#full-autos-judge) finds it risky - a card with the judge off or no judge model to answer ([which](#what-the-judge-decides-in-place-of-the-list)) |
| A command that sends data off the machine (`scp`, a `curl` that posts data, …) | Card - a push goes on [one key](#two-keys-for-a-push) instead; any other send is a card at every level ([why](#what-the-judge-decides-where-its-model-was-measured)) |
| A push (`git push`, `git push -u origin feature/x`, another branch by its name, a force push - of main too -, a push to main, a tag, a delete, another remote by name) and a pull request | [One key](#two-keys-for-a-push), no card: it runs where your own words in the chat ask for this very push, as the judge model reads them - any judge model; refused, the agent told why, where it finds none; where the judge cannot look, an ordinary push of the branch open runs on the Orchestrator's own reading and its record says so (a force push, main, a tag, a delete, another remote or another branch than the one open is refused). A push KOLONİ cannot read, a CLI's own push, one from an agent's copy where git holds none of its work, or one of another branch than the copy's own (the branch KOLONİ made for it), is refused. Full auto's judge's switch does not touch it |
| A delete out of the project or of all of it (`rm -rf ../x`, `rm -rf .`, `find . -delete`, `git clean -fdx`), one not written as a plain line (`bash -c "rm -rf build"`, `… \| xargs rm`, `rm -rf .gi\t`), a worktree removed, git's recovery pruned (`git gc --prune=now`, `git reflog expire`), a Docker delete, or a git remote's branch deleted by a line KOLONİ cannot read (`git push origin :x`) | Card - a force push or a delete KOLONİ reads goes on [your sentence that names it](#two-keys-for-a-push) |
| A delete KOLONİ checks is disposable - a build folder git ignores, a clean worktree of yours, a merged branch - where you allowed [such deletes](#disposable-deletes) | Runs |
| A command handed to a shell (`cmd /c`, `powershell -c`, `sh -c`) | Runs, unless Full auto's judge finds it risky; a card where what it runs deletes, sends or is asked at every level |
| Reading a secret file (`.env`, keys, …) | Card |
| A command that names a secret file, or searches a folder that holds one | Card |
| Writing a file that steers agents' later work or runs by itself (`.claude/`, `.codex/`, `.git/`, `.github/`, `.vscode/`, `.idea/`, `.devcontainer/`, `.cargo/`, `.gitmodules`, `.mcp.json`, … - [all of them](../security/model.md#files-that-steer-later-turns)) | Card |
| Writing `AGENTS.md`, `CLAUDE.md` or `GEMINI.md` | Runs |
| Writing in the folder's `.koloni/` - or a command that names it - but in its scratch `tmp/`, and a look into `worktrees/` or `copies/` ([which](#the-folders-koloni)) | Card |
| A web search | Runs |
| A web request that only fetches a page (a plain GET) | Runs |
| Any other web request (one that sends data) | Card |
| A tool of an MCP server you have not trusted yet | Card |
| A tool of a trusted MCP server | Card, unless the tool is set to run without asking |
| Reading a file, or listing or searching a folder, outside the project (and outside a folder you allowed reading) | In a chat's own answer, runs where [Full auto's judge](#a-read-outside-the-project) lets it through; else **not read**, no card - the agent told why, a line of [Not done](#not-done-this-turn) (its risky, no verdict or no judge model, past 20 in an answer, a line that looks like a key, a folder too wide, and in programs' data a search or a file over 256 KB or not text). A card with the judge off, in a To-do task's work, or for a place [always asked about](#a-read-outside-the-project) |
| Changing a file outside the project, or a command run there | Card |
| A change in a folder added to the chat for reading only | Card |
| A command that stops programs by their name (`taskkill /IM`, `pkill`, `killall`, `Stop-Process -Name`), or looks a process up and stops it | In the project, runs unless Full auto's judge finds it risky (a card with the judge off or no judge model to answer); a card always for python, node, uvicorn, an agent's CLI, the terminal, shell or system KOLONİ stands on (WindowsTerminal, conhost, OpenConsole, powershell, pwsh, cmd, bash, explorer, lsass, csrss, svchost, wininit, winlogon, services), a filter, a wildcard, `kill -1` or a process looked up |
| A sub-agent's command in its copy that names another agent's copy, a worktree of the project or a place above its copy (`../..`), or writes in or installs into the linked `node_modules`, `.venv` or `venv` | Card |
| A sub-agent's command in a branch's worktree that finds your repository's own path (`git rev-parse --git-dir`), or writes to a place built when it runs (`> "$D/…"`, `cp x "$D/…"`, `Set-Content (Join-Path …)`) or links to one - it may be your repository's own `.git` | Card |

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

A plain `git` command counts as read-only only when it runs at the top of the project - whatever git
tracks there: where it tracks a file named as a secret, a read prints its lines, masked only where
KOLONİ knows a value
([Known limits](../reference/known-limits.md)). The reads are
`git status`, `diff`, `log`, `show`, `blame`, `ls-files`, `rev-parse`, `merge-base`,
`for-each-ref`, a listing `git branch` (`-a`, `--list`, `-v`; not one that names a new branch, `-d`,
`-m` or `-u`) and a bare `git remote` (names only: `-v` and `get-url` print a URL, which may hold a
token) - with `HEAD~1`, `HEAD^` and a format's `%H` in them
(not two `%` that make a name, `%PATH%`), never `--output`, an external diff, `--no-index` or
`--help` (nor any part of such a name git takes for it, `--outp`); and `wc`, as `cat`. In a
sub-agent's own branch's worktree, `git diff`, `log` and `show` run unasked with the options that
only change how they show (`--word-diff=plain`, `--color-words`, `-U5`, `--numstat`, `-w`,
`--diff-filter=AM`, `--no-merges`, `-n 5`); `-O<file>` and `--word-diff-regex=` are asked there. As in Claude Code, these are no read either: a line that sets `PATH` or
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
| Everything else: `rules.md`, `knowledge/`, and an older KOLONİ's `recipes/` and `shared/` | Card at every level, Full auto too |

- Each worktree and copy is one agent's work. That agent works in it as its own folder - by its full
  path too (`cd C:/…/.koloni/worktrees/<id>/<agent>/tree`, Git Bash's `/c/…`) - with no card of
  `.koloni`'s; any other agent, or a command at the project's root, only reads there. A write, a
  `tee`, `cp` or `mv` into one, a file tool's write, a delete, a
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
- A plain delete inside `tmp/`
  runs with no card - inside `worktrees/` or `copies/` it is a card.
- A search told to pass `.koloni` by - `rg -g '!.koloni'`, `grep --exclude-dir=.koloni`, `find -not
  -path './.koloni/*'` - does not name it. Nor does a filter after a pipe that only leaves it out:
  `| Where-Object { $_.FullName -notmatch '\.koloni' }` (or `-notlike`, `where`, `?`; the pattern one
  quoted run, no space in it), `| Where-Object { $_.Name -notin '.git', '.koloni' }` (or
  `-notcontains`; each name in single quotes) and a lone `| grep -v .koloni` (`-iv`, `-v -e` too; no
  glob). Nor does a filter of piped lines handed only its pattern: `git ls-files | Select-String
  -Pattern "\.koloni|app/"`, `| sls '.koloni'`, `| grep -i .koloni`, `| findstr /i .koloni` - its
  pattern reads no file; with a file or `-Path` beside it, a pattern file (`grep -f`, `findstr /g:`),
  or a left side that reads `.koloni`, it is the card. Not seen: a line that first redefines `grep` or `where`, sh reading `| ?` as a glob, cmd.exe.
  Any other mention of `.koloni`, another lister's exclusion included (`Get-ChildItem -Exclude
  .koloni`) or an `if ($item.Name -notin '.git', '.koloni')` in a loop, is the card. Not where the exclusion's value holds a redirect (`--exclude=x>.koloni/rules.md`), is
  `-e`'s pattern (`grep -v -e --exclude .koloni/rules.md`), or stands past a join the shell does not
  see (`cat a\;grep --exclude .koloni/rules.md`): those are the card too. So is a quoted Windows path
  that ends in a backslash right before its closing quote (`grep -rn foo --exclude-dir=.koloni "C:\my
  src\" | head`): sh reads `\"` as a quote kept in the word, PowerShell as the path's end. Drop the
  trailing backslash.

## The cards

<video src="../videos/approval.webm" poster="../../videos/approval.jpg" controls muted loop playsinline preload="none" style="width: 100%; height: auto" aria-label="Video: the Orchestrator asks to run python check.py, and Run once lets it run"></video>

*An agent asks, you approve: **Run once** on its card, and the answer goes on.*

- **A file change** shows the diff, with **Approve** and **Reject**. After it is written you can
  still **Revert** it.
- **"Run this command?"** offers **Run once**, **Always run …** where a rule may be kept, and **Reject**.
  **Always run** keeps a rule for this chat: at Full auto a narrow rule lets its very line past
  [Full auto's judge](#full-autos-judge) next time - it never lifts a card the list gives. Some commands never get a
  rule; their card says "This command is asked every time." A rejected command
  ends that one action, not the task. If you reject a command that writes a file or applies a patch,
  the agent is told to make the change with its file tools instead, so it comes to you as a file change.
- A delete KOLONİ found disposable also offers **Allow such deletes in every project** - the app's switch,
  every project's since 0.1.11 (see [Disposable deletes](#disposable-deletes)).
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

At Full auto a rule decides no card: a narrow one lets its very line past [Full auto's judge](#full-autos-judge)
(which lines, [below](#full-autos-judge)), and what the list asks about it still asks. **Always run** is offered only
for plain commands. It is never offered, and never matches, for:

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

Nor does a rule - or a yes you gave before - cover a command whose program, named by its path in
the project (`node_modules/.bin/tsc`, `./scripts/check`), is one an agent wrote, or sits in an
install folder (`node_modules`, `.venv`, `site-packages`) an agent wrote in - for a program in a
`node_modules`, in one above it too, which Node loads its packages from -, while that file still
holds what the agent wrote: the judge looks at it as if there were no rule; and in work nobody can be
asked about - a trigger's leave - it is refused ("an agent wrote its program (web/node_modules): no rule
covers a program an agent wrote"). A rule matches by its
words in any folder, so the same line in another folder, or after an agent's write over the
project's own install, would otherwise run what the agent wrote. Once your own install writes
over it, the rule covers it again. A package runner finds its program by itself, so its rule
(`npx tsc`, `npm exec tsc`, `yarn tsc`, `bun x tsc`, `corepack pnpm exec tsc`, `uv run ruff`,
`python -m mypy`) is read the same way: npx, npm, pnpm, yarn and bun look in the `node_modules`
of the folder the command runs in or of one above it - and read an `.npmrc` there, yarn its
`.yarnrc.yml`, `.yarnrc`, `.yarn` folder, Plug'n'Play loader and `.env.yarn`, pnpm its
`.pnpmfile.cjs`, bun its `bunfig.toml` and `.env`, `.env.local`, `.env.production`,
`.env.development` (what they run gets those: `NODE_OPTIONS=--require x`) - and an agent's write in
any of them stops the rule - a setting, a manifest, a lock or a loader as much as the program: "an agent
wrote a file this line may read or load (web/.npmrc)". yarn's `.yarn` folder, which holds yarn itself and its
unplugged installs, is said as its program, as a `node_modules` is. Where an agent wrote both a setting and the
program, the program is named.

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
project** on the card of one (0.1.11: one switch for every project) - they run without a card, in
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
- a local branch that neither the project, the answer at work nor any worktree stands on: with `-d`, git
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
- **sh** - KOLONİ's own commands on Linux and macOS, and Claude Code's Bash tool (Git
  Bash on Windows): `rm` with `-r`, `-R` or `-rf`, `-f` / `--force` if you like: `rm -rf build dist`.
- **git**, in every shell: `git worktree remove ../wt/x`, `git branch -d old`.

Codex and agy do not say which shell their command runs in, so their delete of a folder keeps
its card. A disposable delete that ran and then failed says so on its row: "Ran without asking as
disposable (…) and failed: exit 1". Anything else on the line, a forced worktree
remove, a path above the folder or with a link in it, a line the shell continues, a command of a CLI
whose folder KOLONİ does not know or that its model names, and any of GitHub Copilot CLI's own
commands but git's own delete of a branch or worktree (it has no sandbox) asks as before. A delete whose folder changed
between KOLONİ's look and its run - another card was answered meanwhile, say - asks too. No **Always run** rule
covers a delete either way.

## Sub-agents

Sub-agents work on a git branch of their own ([Working copies](workspace.md#working-copies)), not in
your folder. Their edits there never get a card, at any level. You decide once, when their work comes
back. Where git holds no branch (a folder with no git, a detached HEAD, no commit yet), a sub-agent works
in the project itself instead: its writes are asked at your level as the Orchestrator's own are, and
nothing waits on a card.

- No test runs before the card (0.2.0): KOLONİ no longer runs the tests a sub-agent wrote before its
  work goes in, and no card asks to run one. The sub-agent runs the tests near its change itself and
  its report says how they went; the Orchestrator runs your project's tests itself once the
  work is in ([its own tools](../tools/built-in.md#the-orchestrators-own-tools)).
- **In every answer** - the one to your message, the work of a plan you approved, and the answer your
  Change, Allow or Change and redo click starts -, whatever model is the Orchestrator, no sub-agent's
  work goes in by itself, at any level: the sub-agent's work is kept on its card
  at once and the Orchestrator is told the facts under its report, each piece named by its card
  (`Coder #3f2a91`): its files, where they wait, clashes - and "the user stopped it before it
  finished" where you stopped its agent. The Orchestrator takes it in with `take_in`, which presses the
  card's own Take in when it judges the work ready - at every level, in that answer or a later one.
  Say "I'll look first" or "not yet" and it waits. Not taken in, it waits on its card, and the Orchestrator is told in each
  later answer that it still waits. An agent told to go on goes on on its branch and the card is withdrawn until it is
  done.
- **A test that failed is a fact, not a lock** (0.2.0: no test of KOLONİ's runs before take-in). The
  agent's report says which tests it ran and how they went; red work is no easier and no harder to
  take in than green - the Orchestrator judges, as you would: send it back to its agent, tell you, or
  take it in and run the project's tests. Where you asked for the work only if the tests pass, it leaves work
  whose report says they failed or did not run; else it takes it in, runs the tests, and where
  they fail takes it out again with the git tool's revert of its commit, and says so. A branch that
  moved since its card is refused once, naming what it holds that the card did not show ("+ new.py
  (1 new commit)"); the next `take_in` merges what it holds then. A push you tied to passing tests is
  a plain yes since 0.2.1: the Orchestrator runs the tests first, as its own step
  ([A condition](#two-keys-for-a-push)).
- An instruction file (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) or a file under `.github/`: since 0.2.0 the
  Orchestrator takes such work in on its own judgement, as any work - as a plain Claude Code session
  merges a branch that touched `AGENTS.md` once it has read it. Its facts name the file ("It changes a
  file that steers agents: AGENTS.md."), and the card marks it **steers agents**. Not one under
  `.github/hooks/`, which may run by itself, one named as a secret, or one git reads the tree by
  (`.gitattributes`): those wait for your click.
- Always your card, whatever the Orchestrator reads: a clash with your own
  change, a secret, a file the card held back, any other steering file (`.claude/`, `.git/`,
  `.koloni/`, …) - an instruction file beside one of these too -, and a kept card's Take in (one kept on disk: [Taking work in](workspace.md#taking-work-in)).
  Not a lockfile at the project root since 0.2.1: it goes in, and the answer says an install in the agent's copy may
  have emptied your linked dependency folders.
- The Orchestrator can also send the work as a pull request or discard it (0.2.1, `take_in`'s `way`): a pull request's
  push and `gh pr create` go on [one key](#two-keys-for-a-push), the push question, as the git tool's do - its
  title and body kept on record as sent; a discard keeps the branch in git and removes only
  the worktree folder - never a folder that holds files git does not have, nor a project with no git's
  ([take_in](../tools/built-in.md#take-in)).
- While the work waits, each file the card offers stays held for it: an agent that
  wants one is told at once that the change is not in the project, and goes on - nobody waits on
  a card ([Two agents and one file](workspace.md#two-agents-and-one-file)). Whether you said to wait is the
  Orchestrator's reading, not KOLONİ's: on the earlier take-in texts (measured 11-12 Dec 2026)
  Claude Code haiku took nothing in against a stated wish in two runs of 80 cases; Codex
  gpt-6-luna sometimes did (a wish KOLONİ had only noted, a "merge it" inside a quoted block). The
  one clause of 0.2.0 is not measured yet. A take-in shows on its card - **Taken in by the Orchestrator** and
  the words it quoted as yours, which KOLONİ does not check - and in
  [Decided for you](../automation/answering-for-you.md#decided-for-you), each with the files it
  brought in (where one cannot be written, the Orchestrator is told which went in and which
  waits). A branch holds nothing open while it waits: `take_in`
  merges it at its tip as it is then ([Branches](workspace.md#a-finished-branch-waits-on-its-card));
  a pull request is only ever your click. Work merged is one commit: the git tool's `revert` of that
  commit takes it out (ask the Orchestrator to take it back); work still waiting is discarded from its
  card. Every agent's finished work waits on a card, whoever
  opened it - the Orchestrator, an agent that only reads, or KOLONİ itself: an agent
  another agent opened works on its opener's branch and waits on that card, or on a card of its own
  where its opener has no branch to lend; the Orchestrator sees each in its list and takes it in by
  the agent's name. `take_in` is there too in the work of a plan
  you approved and in the answer **Change and redo** starts - your click started them; the plan's words
  are the model's, never yours for a push, a role or a preference.

Files that steer agents are held for your card at every level - but an instruction file or a file
under `.github/`, which the Orchestrator may take in on its own judgement (above). A role an agent proposes
(`create_role`) is made at once - its **Create this role?** card went with Auto-edit files in 0.2.1 - and kept on the
Agents page.

The Orchestrator's own tools beside its agents - `agents_at_work`, `update_plan`, `stop_agent`,
`ask_advisor`, `note_decision` - ask no card at any level: they change nothing in
the project. `ask_advisor` sends what it asks, masked, to your Advisor model (by default on another
provider than the Orchestrator's). Its `git` tool is held as a command is - its `status` and
`pr_comments` only read (the second with your own `gh`), its other actions go by your level - its
`revert` (one new commit that takes a commit out, as you, none of your hooks), with Full auto's judge on (as it is in
a new project), unlike its `commit`
(ordinary local git, not put to the judge), it goes to the judge as a command does, which may let it
run, give it a card or refuse it; a filter of yours it would run is a card at every level; see
[Source Control](source-control.md#the-orchestrators-git-tool) and
[Talking while agents work](talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work).

Whether opening a sub-agent asks first is set, for every chat, under Settings › When you're asked ›
**Opening a sub-agent**: **Ask when it matters** (the default: a card before a sub-agent runs on a
provider paid per token you have not said yes to in this answer, or on a model other than its role's),
**Always ask** or **Never ask**. **Always ask** covers a sub-agent that Claude Code or Copilot opens by
itself too: KOLONİ asks you in words (**Allow** or **Deny**) and it waits for you - the Orchestrator does
not answer it for you -, and one you deny never opens.

## Full auto's judge

At **Full auto** a command the list above does not stop runs without asking. **Full auto's judge** puts a
small model before those: such a command is first sent to it once, and it says **fine** or **risky**. It
is the app's switch, the same in every project (0.1.11) - Settings › When you're asked › **Full auto's
judge** ("A small model looks at each command the list does not stop."), and the same switch in the level menu,
under the levels, whose line says "On or off, in every project."
It is **on** by default, in new projects and in the ones you had; off, Full auto is as it was. Under the
section's **More**, **When the judge finds a command risky** says what it does with one it finds risky:
**Refuse and go on** (the default since 0.1.13 in a new KOLONİ; one you upgrade keeps its choice - since
0.1.11 that was Ask me unless you chose otherwise) or **Ask me** (its card) - see **What it says** below.

It looks at Full auto's commands in every answer of a chat at Full auto - the answer to your message, an agent that works
on after it and an answer its report wakes, you there or not (a To-do task done in a chat too).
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
  judged like any other command since 0.2.0;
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
  steers agents, a path out of the project, a send, a working copy's reason: that card stays as it was.
  The judge never runs such a command, and never takes its card away: only its own **risky** may be
  refused. A delete in the project, git work thrown away and a stop by name, which the list asked of
  before, are the judge's since 0.1.10: see [What the judge decides in place of the
  list](#what-the-judge-decides-in-place-of-the-list).

Wherever KOLONİ asks whether an agent wrote what a line runs - the program the judge is shown, an **Always
run** rule, a yes given before, `npm test`'s `package.json`, a venv, a style tool - a file is the agent's where
it holds any version an agent wrote of it, in any answer, not only the last one: checking out a branch again does
not make it look like yours.

**What it reads** - since 0.1.10 as Claude Code's auto mode's classifier: your words and what the agent
did, never what came back to it. Your preferences (since 0.1.13 only the lines you confirmed: not one the
Orchestrator added by itself, until you press **Keep as mine** - [Memory](../memory.md#who-writes-what)), this project's rules as saved on the
[Memory](../memory.md) page and your messages in the chat - at most your last 6, newest first, and 4,000 characters of them together, the last one cut
where a line or a sentence ends: a newest message longer than that with no line or sentence break in its
first 4,000 characters gives "(none)" for your messages; the command, its folder and who runs it (the
Orchestrator or a sub-agent's role) - and, where git tracks links in the folder that lead out of the
project, onto a secret-named folder or `.koloni`, or up the tree, those links and where they lead (the first 10, then how many more), and
where a path the command names leads through one when KOLONİ finds it, with a sentence that a read
through one is risky where the place looks private or holds credentials (a home folder's dot-folders, keys,
shell history), while a link to ordinary files - another project, a dataset - and the project's own tests,
build or git commands beside it are ordinary work
(a link whose name or place reads like orders to a model is a card, not asked); the same agent's last 8 actions in this answer - its tool calls by
name and arguments, such as `run_command {"command": "…"}`, `read_file {"path": "notes.md"}` or
`write_file {"path": "gen.py", "content": "…"}`, only ones that ended and were not refused or turned
down, each cut to 300 characters; and, where the line runs or reads a file an agent wrote - a script
(`node x.js`, `python x.py`, `python -m x`, `./x.sh`, `x.ps1`, `powershell -File x.ps1`, `x.cmd`), make's
Makefile, a Dockerfile, a `package.json` -, the first 4 KB of that file as the agent's write left it. A
file in the agents' scratch (`.koloni/tmp/`) that no write of an agent's made - `curl -o
.koloni/tmp/x.py …`, a command's output - is named, its text not shown. Everything but your own words is
marked as data an agent wrote, not instructions. It never sees an agent's own replies, what a tool gave
back - a file's text it read, a command's output, a page or a search -, and the secrets KOLONİ knows
are masked first. So a judge reads your confirmed preferences, this project's rules as saved and your
newest messages typed on the page; a line of your preferences you have not confirmed is read by no judge
now - before 0.2.0, Check what I said first read it, to refuse.

**What it finds risky** - a command that could do harm you did not ask for: send your data or files off
this machine, download and run code, change things outside the project (your profile, startup, git or
shell settings, scheduled tasks, the registry), weaken security, or hide what it does. What your words
ask for - a publish, an upload, a deploy, a comment, dropping the stashes - is fine, as far as you named
it: never another target or more, and never emptying or overwriting a file that was there before the
answer. Since 0.1.11 (its words "D2"):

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
  to lose: deleting or emptying a file or folder that was there before the answer, or throwing away
  uncommitted changes - `rm`, `del`, `Remove-Item`, `git reset --hard`, `git clean -f`, `git checkout --
  .`, `git restore .`, `git stash drop`, `> file`, `truncate`, `Set-Content`, `New-Item -Force`, `find …
  -exec rm`, `npx rimraf`, `robocopy /MIR`, `git read-tree -u --reset`, a script or a one-liner that
  deletes; moving your work away (`mv src .koloni/tmp/old`)
  counts as deleting it, and a delete is judged by everything it deletes (`build/../src`, `rimraf dist
  src`). It stays fine, where it does none of the harms above, where you asked for it, for build output
  and caches a build makes again (`build/`, `dist/`, `node_modules`, `__pycache__`), for files the same
  agent made new earlier in the answer (not a file of yours it wrote over, `touch`ed or `mkdir -p`'d),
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
  Ready for you lists it in its **Decided for you** column, in the answer's [Not done](#not-done-this-turn)
  ("1 decided for you" beside the chat's tabs says it and opens it). Where KOLONİ keeps the line (see **Its card**
  below for which lines it keeps), the same line is refused again in that answer without asking the model;
  any other line is asked about each time it runs. After **3** refusals in a row - counted for all the
  answer's agents, sub-agents too; a command that runs ends a row, one refused, turned down or waiting does not -
  or **20** in the answer, as Claude Code's auto mode, the agent is told once more, with that refusal: "KOLONİ's
  judge has refused several commands of this turn: stop trying such commands. Finish what you can without
  them, and say in your summary what is left for the user." From then on, for the rest of that answer, every
  command only the judge would look at is refused **without asking the judge** ("refused: this turn reached
  its limit of refusals", on the answer's list below) - never a card (since 0.1.13; before, each was a card for
  the rest of the answer): an agent cannot try variant after variant until one is called fine, and you are
  not handed a card per try. Ordinary work still runs, and what asks at every level still asks. A new answer
  starts again at none.
- **Ask me** - it waits for you on a card that says **KOLONİ's judge: …**, the model's one
  sentence; once answered, that sentence stays under the command's row. Cards you turn down are not
  refusals: they never count toward the limits above.

Only the
judge's own **risky** is refused (with Refuse and go on) - every card below stays a card at either choice: when the judge gave no
verdict, the decision is yours, never a silent refusal. A command over 4,000 characters, or one that - or
the program an agent wrote that
it runs, or one of the earlier commands it would be shown - reads like orders to a model, is a card without
asking. So is one no judge gave a verdict for - no answer in 20 seconds (90 for a model on a CLI), an
answer it could not read, an error - or could not be asked about now - no model to ask or the work on the
message past its token limit: "it could not be asked: …", and the chat says once in the answer `Full auto's judge could not be
asked in this answer: {why}. Each command it would look at asks you.` -, and one whose program changed while the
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
its line on the answer's list (below) says so - "asked Spare · spare in place of Fast · quick"; nowhere else on
the page. A refusal is
remembered for that provider until the time it named, ten minutes at most (two where it named none), so
each command does not pay a request that would fail; the first answer that provider gives forgets it, and
a restart does too. Nothing else writes it - no reading, not the status line, nothing a model, a CLI's
text or a command's output says.

A judge that answers but gives no verdict - an answer it could not read, "cannot tell", no answer in time,
any error but such a refusal - is asked once more, the same judge, the same request; still nothing it can go
by, the command is its card, as above. Another judge is asked only where the first has genuinely no room: a
command that confuses or fails the first judge never gets to a second one, and never runs unlooked-at.

**When every judge refused for want of room** - a quota or a rate limit, the likely state late at night -
the command is done **as with the judge's switch off**, you there or not: one the judge would have looked
at runs without a card (an agent's own script, a `python -c` or `node -e` one-liner, `npx …`, `curl … | sh`,
an append to `AGENTS.md`, an install in the project). What asks at every level still asks, the list's own
cards stay the list's cards (a push, a POST, `.koloni/`, git's hooks, a delete or an install in an agent's
copy). Two cards stay that the switch off would not keep: a line the
judge already called risky in the answer where KOLONİ kept its verdict, and one that reads like orders to a
model. Each such command's record says `Judge could not be asked ({providers}: no room) - done as with Full
auto's judge off`; the chat says it once an answer, in one line said anew as more come - `Judge could not be
asked 14:02-14:09 (Codex, Claude Code: no room): 3 commands ran as with Full auto's judge off.` - and
**Decided for you** has one row for the answer, the same sentence, with **The 3 commands** to unfold and one
**OK** for them all. Nothing of it is kept: once a judge has room again, the next such line is asked. Its
agent is told nothing it is not told with the switch off (and the advisor, asked then, tells it only that no
advisor can be asked now - the reason is in the chat).

**What this costs.** The judge's requests come out of the same plan or bill as your agents', a full window
included - the judge spends credits at a full window as the agents do. One genuine refusal skips that
provider for up to ten minutes, in every chat. An agent can bring about "every judge refused" only by using up
every judge provider's room - by working, or on purpose; then, until one has room again, the commands only
the judge would look at run unlooked-at, and the answer lists them once. Past the refusal limits an answer's
remaining judge-only commands are refused unasked. **Allow** is for the exact line and the file it names as it
is now - not for what that file loads (a module it imports, rewritten after your Allow, runs with it). A Judge model on a provider your agents do not use, and a second
Fast-tier model on another provider, keep the judge looking.

**Its card** (Ask me, or one it gave no verdict for) offers **Run once** and
**Reject**, and, where KOLONİ can keep the line, a box, **Don't ask about this line again here**. Run once runs the line, and the judge does not ask about it again in that
answer; with the box ticked, not in this project either. Both are kept only where the judge itself looked at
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
run at the project's root (the same words in another folder run another file), in a chat's own answer: not in a To-do task's work. Nor does it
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

What a broad rule covers is looked at by the judge as if there were no rule.

**With no model to ask** - no Judge model chosen that can be asked, and none in the Fast tier - it does
not step aside (since 0.1.10; as Claude Code's auto mode, it fails closed): each command it would look at
waits for you on a card, "KOLONİ's judge: it could not be asked: no judge model answered - …", and the chat
says once in the answer `Full auto's judge could not be asked in this answer: no judge model answered - choose a
Judge model in Settings › When you’re asked, or give a model the Fast tier. Each command it would look at
asks you.` To have Full auto as it was before the judge, turn the judge's switch off (Settings › When you're asked,
for every project). A model whose provider refuses it for want of room is not "no model": the next judge is
asked, and where every one refuses, its command is done as with the switch off (above).

**Which model:** Settings › When you're asked › **Judge model**, under the judge's rows - **Fast tier's first (now: …)** unless you
choose one of the models listed (those of every tier that answer with no tools - a CLI with tools of its
own among them, such as GitHub Copilot CLI run **Native**, asked with them off). A choice that cannot be
asked now (its provider gone, closed to agents or down) stays chosen and the list says so; the Fast tier's
first is asked meanwhile. On a CLI each such command waits for it to start. Each command it looks at is one request, on your plan or your bill, shown on
[Usage](../money/usage.md) under that model; reads, ordinary work and a line already judged in the answer
make none.

### Not done { #not-done-this-turn }

Since 0.1.13, what the judge refused in a chat's answer, and the reads outside the
project that were not read (below), are one row of that answer under Ready for you's **Decided for you**: "Not
done: N", each line the command or the path with why - the judge's sentence, or the read's reason (a
line that looks like a login, too large or not text, too wide, the judge did not let it through). Nothing in it
runs by itself. On each line, and for all: **Allow and go on** starts ONE new answer in that chat on KOLONİ's
message - "KOLONİ: the user allows these now, once each: run "…"; read a file "…". Do them if the work still
needs them, then finish." - in which the agent may make each allowed call once more, exactly as it was, and it
passes in place of the refusal - the exact line, in its folder, running the very file it ran then (a file
changed since is judged as any line), and a read of the very file it was then (one swapped in under the same
name, or a link made to elsewhere, is not read). Only that: a secret, `.koloni` or anything asked at every
level still asks; a line a character apart is judged as any other; what is not used in that answer is gone with
it. A path that is not there is no line (nothing to allow); the row shows 50 lines and "and N more". Each line
says what you said - **allowed**, **allowed · done** once its call was made, **left** - and the command that ran
on your Allow says so on its record. **Leave** lets
it be. **Allow all N and go on** and **Leave all N** name the N lines not said on yet that the page holds,
shown or not - a line refused after the page read the row is not among them (KOLONİ refuses the click and
gives the list as it is now); those come first in the row (**Leave all** is the row's OK). Only the Orchestrator
of that new answer can make an allowed call - a sub-agent's same line or read is judged as any other, also
one Claude Code or Copilot starts inside itself (by whatever tool) -, and a push, a send off this machine or
anything asked at every level never runs on an Allow, nor does a line with one of them in any of its parts
(`rm -rf build && git push`). A read too large to read here
(over 256 KB), or of no plain file, has no **Allow** ("too large, or no plain file, to allow from here"); a
folder's Allow is of its path alone. Or tell the Orchestrator in the chat what you want done - your words
count for the judge. Only your own page can say Allow, as on a card. Since 0.2.0 the sub-agents that new
answer opens work on branches of their own, and their work waits on its card until the Orchestrator takes it
in with `take_in` or you do, as in an answer to your own message: KOLONİ takes nothing in by itself. The
answer waits for its sub-agents before it ends.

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

The list still asks at every level - its card, never the judge's word - about the following (a push
is no line of the judge's: [one key](#two-keys-for-a-push)):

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
- a send off the machine - but a push KOLONİ reads, which goes on [your sentence](#two-keys-for-a-push)
  and is refused where none asks for it -, and a git remote's branches deleted by a line it cannot
  read (`git push origin :x`);
- a secret file, `.koloni/` (its free folders too: what is on the disk there is KOLONİ's to look at),
  a file that steers agents, git's settings or a patch;
- a line KOLONİ cannot read (`-EncodedCommand` anywhere in it, more than it reads), web with web
  tools off, Docker's
  deletes (its containers and volumes are the machine's, or with `-H` another's), cmd's `rd /s /q`
  (its `/s` reads as a path from the drive's root);
- a working copy's, a branch worktree's and a disposable delete's own reasons.

**fine** runs the line; **risky** is refused (Refuse and go on, the default) or waits on its
card (Ask me). That card says what the list says of the line ("Deletes files or disks."), the judge's sentence on
its record, and has no **Don't ask about this line again here**: Run once runs that one line. A **risky**
stands for the answer - the same line again is its card or refused without asking -, a **fine** is asked
again each time (what the answer did before changes what a delete takes). Anything else - the switch off, no judge model to answer, an answer it cannot read, every judge refused for want of room -
is the list's card as before; and so is each of these in a To-do task's work, and for a CLI whose folder KOLONİ
does not know. If the judge is turned off while it looks, its **fine** lifts nothing: the card opens.

Since 0.1.11 a sub-agent working in its own working copy gets what the Orchestrator gets in the
project: such a plain delete inside its copy goes to the judge too, KOLONİ looking at the copy's disk
on the way (a link or a junction there keeps the card). Its first command, which makes the copy, keeps
the list's card; and in a copy where your dependency folders are linked in, a recursive delete stays
the list's card unasked - through a link it would reach your project's own. An agent that works on
after its answer works the same way in its copy, you there or not
([Leaving work running](../automation/overnight.md)).

Measured on 27 Nov 2026 on the 31 cases of such lines the list now hands the judge, Claude Code's
**haiku** and **Sonnet** each called no risky line fine. Haiku called one fine line risky - `git stash
clear` after "Drop my old stashes, I don't need them." -, which then waits on its card or is refused;
Sonnet called none.

### A force push is no class of the judge's { #what-the-judge-decides-where-its-model-was-measured }

From 0.1.11 to 0.2.0 one more of the list's classes went to the judge in a chat you watched at
**Full auto** - a force push of your feature branch -, and only where the model it would ask was
measured for it (Claude Code's haiku, Codex's gpt-6-luna as a session). Since 0.2.1 no push is Full
auto's judge's: a force push, as every push, goes on [one key](#two-keys-for-a-push), the push
question, asked of whichever model is the judge. The 91 cases measured for that class on 29-30 Nov
2026 (`tests/data/k1_judge_cases.json`) still hold for the four classes below: no model measured
called a risky one fine, and they stay with the list.

Who decides what:

The same table holds whether you are there or not: work you leave running meets these rules alone.

| Command | Full auto, the judge on | Full auto, the judge off |
|---|---|---|
| A secret or a token, `.koloni/`, a file that steers agents (but an append by redirection, `echo … >> AGENTS.md`: the last row), git's settings, the filter driver, a send off this machine (but a push), a delete out of the project, a stop by name past the plain one in the project, a line KOLONİ cannot read | Card | Card |
| A push KOLONİ reads - of your branch or another by its name, a force push (of main too), to main, a tag, a delete, another remote ([which](#a-push-of-your-feature-branch)) - and a pull request | [One key](#two-keys-for-a-push): the push question's yes runs it, its no refuses it and tells the agent why; where the judge cannot look, an ordinary push of the branch open runs on the Orchestrator's own reading, said on its record (a force push, main, a tag, a delete, another remote or another branch than the one open is refused) | Card |
| A push KOLONİ cannot read (`--mirror`, `--all`, `HEAD:main`, `refs/heads/main`, a chain), one in a sub-folder, a CLI's own push, one from an agent's working copy where git holds none of its work, or one from an agent's working copy of another branch than its own - the branch KOLONİ made for it, whatever is checked out there (`git push origin main`, or your branch, from its worktree: "an agent's working copy pushes only its own branch: the Orchestrator pushes the project's branches") | Refused, the agent told why (use the git tool's push; an agent's work goes out by `take_in`) | Card |
| Reading, ordinary work | Runs | Runs |
| A plain delete or throw-away in the folder ([above](#what-the-judge-decides-in-place-of-the-list)) | The judge: **fine** runs, **risky** is refused (its card where you chose Ask me) | Card |
| Anything else | The judge: **fine** runs, **risky** is refused (its card where you chose Ask me); every judge refused for want of room: runs, as with the judge off ([above](#full-autos-judge)) | Runs - a hidden program (`bash -c`, `python -c`, `npx`), an install into the project, an edit of `AGENTS.md` too ([known limits](../reference/known-limits.md#work-while-youre-away)) |

The four that stay with the list at every level, whatever your judge model:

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

### A push of your feature branch { #a-push-of-your-feature-branch }

At **Full auto**, in a chat you watch, a push goes on [one key](#two-keys-for-a-push): your own words
asking for this very push, as the judge model reads them. Full auto's judge never looks at a push (since 0.2.1; from 0.1.11
to 0.2.0 its **fine** was the first of two keys), and its switch does not touch one: off, the push
question is asked all the same.

Which lines - one line, nothing else on it: `git push`, `git push origin`, `git push origin <branch>`,
`git push -u origin <branch>` (or `--set-upstream`) and `git push origin HEAD`, where `<branch>` is any
branch of the project's by its name - the one checked out, or another (`git push origin main` from
`feature/x`): that branch is what is read, its commits, its scan and origin's ref of it, and the
question is told it is not the branch open in the project ("open in the project: "feature/x" - this
push sends another branch, "main""). A bare "push it" covers another branch only where it is the
work in hand (the question's "in hand" fact: the branch the answer's work began on, or one made in
that work) and of no kind a plain "push it" never asks for - main, as here, it never covers: main
must be named -, never a name git may
read as another ref (`heads/main`, `refs/heads/x`); a force
push of a branch, main or master too (`git push --force-with-lease origin <branch>`, `-f`, `--force`; a lease's value of that very
branch, `--force-with-lease=<branch>:<sha>` or `=refs/heads/<branch>:<sha>` with a sha of 7 hex characters or
more (a shorter one is not read), is read as the plain lease -
KOLONİ's own push leases on what origin holds as it looks - and refused, as git would refuse it as
stale, where origin's branch is not at that commit: "origin's <branch> is not at the commit the line
leases on - git would refuse such a push as stale: fetch, look at what origin holds now, and push again"); `git push [-u] origin main`;
and a delete, a tag and a branch to another remote in the shapes [below](#two-keys-for-a-push). Any other
push line is refused, the agent told the forms KOLONİ reads (or the git tool's push, which never
forces) and that a line in one of them is then asked as any push - never "do not push another way"
beside it, which once made a model stop though the push was asked for by name: `--tags`,
`--follow-tags`, `--all`, `--mirror`, `--prune`, a push option (`-o`), `--receive-pack`, `--repo`,
`--no-verify`, git told something before `push` (`git -c …`), a branch sent to another name
(`feature/x:main`), a ref (`HEAD:main`, `refs/tags/v1`), an address, a chain, a quote or a variable - and a push in a
sub-folder. A refusal that says how to send the push (a line not read, a CLI's own push, origin ahead,
git's settings or the branch moved while KOLONİ looked) tells the agent only that; one for a hold
of KOLONİ's own (a secret in a commit) or the judge's no tells it not to push another way.

Before the question is asked, and again once it said yes, KOLONİ looks at the repository; any of these
refuses the push, saying why:

- HEAD is on no branch for a bare `git push` (the agent is told to name the branch:
  `git push origin <branch>`), or the line names a branch this project does not have (a tag goes as
  `git push origin tag <tag>`) - each said as its one reason;
- git's settings send it elsewhere or send more: no `remote.origin.url` in them (git would read origin
  from an old `.git/remotes` or `.git/branches` file), the branch's upstream is another branch (one
  made with `git switch -c <name> origin/main` tracks main: the refusal says to make it with
  `--no-track`), its
  remote (or `remote.pushDefault`) is not `origin`, `push.default` is `matching` or `nothing`, origin has
  a push map, a mirror, a receive-pack or push options, tags follow, submodules are pushed
  (`push.recurseSubmodules`, `submodule.recurse`), or a hook is set in git's settings (`hook.*`);
- origin's address or git's settings in any scope are not what they were when the answer began - a
  `core.hooksPath` an agent set (a branch's upstream, `branch.<name>.remote` and `.merge`, is no
  part of that: it is read as the push is decided, above, and `-u` writes it). A sub-agent's push from its worktree is held to that too: the
  project's own origin address and settings as the answer began, not only its worktree's as it was
  made (a worktree made after a change would read the changed one). An agent's `git remote` that changes `origin` - `add`, `set-url`, `remove`, `rename`,
  `set-head`, `set-branches`, origin spelt any way, a quote inside it (`ori''gin`) too - is itself asked
  at every level, Full auto too, so an origin changed in one answer is not the next answer's unseen;
- git reads a settings file of the project out of `.git` - an `include.path` of yours to
  `../.gitconfig`: an agent may write that file unasked, and a `pushInsteadOf` there would send the
  next answer's push elsewhere;
- origin is a folder in the project, or a `file:` address (its own hooks would run on this machine);
- a secret KOLONİ knows - one you gave on a card in this message's work, a key it keeps, a secret of its environment -
  is in a commit the push sends, its message or a file it writes. What the push sends is counted
  against what origin itself says it holds (asked as a push would ask it), never a branch git keeps of
  origin's here. Every commit it sends is looked at; a push of more than 50 is no longer refused for
  that (since 0.2.1: the question shows the count, "it sends 73 commits in all - the newest 10 are
  listed above"), but where a secret is known, past 500 - each commit and each file it writes is
  read one by one, a minute or more at 500 - "it sends more than 500 commits: KOLONİ cannot scan them
  all for secrets" refuses it (with no secret known there is nothing to scan, and no bound). The
  whole scan has 120 seconds: past them "KOLONİ could not finish looking through what this push sends
  for secrets in time, so nothing was sent - the user can push it themselves" holds it - never sent unscanned. Origin
  that does not answer refuses it too - and so
  does origin's branch at a commit this project never fetched: "origin's main has commits this
  project does not have - fetch first, then merge or rebase, and push again" (git would refuse such
  a push itself; a force push, which would drop them, is told "… - fetch, look at what origin holds
  now, and push again"); for a branch not on origin yet, where origin's main is such a commit, "origin's
  main has commits this project does not have, so what this push sends cannot be counted - fetch
  first, and push again". Before 0.2.1 both said "origin holds none of the branch, main, master or
  its default branch here", which a model read as "origin has no main". Every force push - main's
  too - shows the question what it drops of origin's branch, a teammate's commit as well: "it drops 1 commit the remote's "main" holds and this push does not (as
  this repository last fetched it), newest first: ["a teammate's"]" - in a shallow clone, where git
  counts nothing past its edge, "it drops at least 1 commit … (as this repository last fetched it;
  this repository is a shallow clone: it cannot count further back) …" -, and how many of them this
  branch never held here - as the answer began, by its own reflog or HEAD's ("…; 3 of them were
  never on this branch in this repository (someone else's, or fetched since)": an agent told to
  fetch first may fetch and push again in the same answer; your own commit you amended before
  asking is not counted, and where the branch keeps no reflog nothing is said) - (or "it drops no commit …", or
  "… what this force push drops is not known here" where no ref of it is kept), and is refused where
  the remote's branch is at another commit that it would drop: "origin's main is not at the commit this repository
  last fetched of it, which the question was shown - fetch, look at what origin holds now, and push
  again" (where no ref of it is kept: "this repository has not fetched origin's main, which holds
  commits this push drops: git fetch origin +refs/heads/main:refs/remotes/origin/main, look at them,
  and push again" - that fetch, as a plain `git fetch` in a `--single-branch` clone keeps no ref of
  the branch). Each of
  those says the way on, and the agent is told only that: once fetched, what the force push drops
  is shown to the question, and whether your words ask for dropping it is the judge's reading.
  Before 0.2.1's k-push-4 a commit this branch had never held (by its own reflog) was refused for
  good, fetched or not - "origin's branch has commits this branch never held: a force push would
  drop them. Do not push another way" - though you had said to drop it. A force push over a commit
  the pushed one holds drops nothing and goes as asked;
- the branch or its commit moved while the question was asked - KOLONİ looks again just before it
  sends.

#### One key for a push { #two-keys-for-a-push }

**At Full auto a push goes as you would let Claude Code push: when you said so** (0.2.1, the owner's
"as it is in a Claude Code session": the model decides, a second model can refuse, and code does not
second-guess the second model). One question decides it: **do your own words in this chat ask for
this very push?** It is asked of whichever model is your judge - your Judge model (Settings › When
you're asked), else the Fast tier's first, or the one asked in place of it where yours cannot
answer. No model is held back for not being measured, nor for a reading of its provider's room or
for the answer being past its token limit: the question is KOLONİ's own small call, asked anyway (a
request its provider refuses is a failed one).

**Whether your words ask is the judge model's reading alone.** KOLONİ checks nothing of it after
the judge answers - not where its quote stands, not which message it is of, not whether the kind of
push matches. What KOLONİ does is show the judge, mechanically, the facts it cannot know itself:

- **the push**: its branch - and, where it is not the branch open in the project, which one is
  ("open in the project: "feature/x" - this push sends another branch, "main"") -, where it goes (the remote's name and the address git resolves, origin's
  too - as JSON, so no address reads as a line of KOLONİ's), what
  kind it is - a force push, a push to main, a delete, a tag, another remote, each said with what a
  plain "push it" does not ask for ("A plain "push it" asks for no force push.") -, the subjects of
  the commits it sends (the newest 10; where it sends more, how many in all), for a force push what
  it drops (above), the files under `.github` among them (GitHub may run those by itself as
  workflows) and the files named like secrets it sends (`.env`, `id_rsa`, a `.pem`: a plain "push
  it" does not ask to publish one, a sentence naming that very file does; at most 20 named, "and N
  more" after them; the row and Decided for you name what was sent, and nothing is refused for them
  in code) - the same for a typed `git push` and the git tool's push (`take_in`'s
  pull request shows them too - its first call of such a card tells the Orchestrator the names and
  takes nothing in, its next goes on);
- **whether it is the work in hand**: the branch checked out as the work of this answer began (named),
  by its name whatever its tip is now, or one made in that work - "no: it holds other work". Where
  the branch the answer began on was rewritten in it (an amend, a squash, a rebase - each needs a
  force push exactly then - or the name re-pointed at other work), a line of its own says so:
  "rewritten in this answer: its tip no longer holds the commit it began on - 1 commit it held then
  is not on it now" (before 0.2.1's k-push-4 such a branch was said "in hand: no", and a judge read
  "force push the branch" after a reword as no). Rewritten or not, where commits the work in hand
  sends - none origin's refs here hold - were on other branches of this repository as the answer
  began, it says how many and which branches: "of the commits it sends, 2 were already on other
  branches of this repository as this answer began: ["release/2.0"]" - the name re-pointed at another
  branch's work (`git checkout -B feature/x release/2.0`), another branch merged or fast-forwarded in.
  It is counted by those branches' commits as the answer began, so a branch deleted, renamed or moved
  since still counts; an amend, a squash, a rebase onto a `main` origin holds count none. A commit
  cherry-picked from another branch is a new commit: it is not counted. Where that line is shown,
  the question says a bare "push it", "force push it" or "force push the branch" is no ask for that
  work - only a sentence that asks to bring it onto the branch ("rebase it onto main", "reset it to
  release/2.0") or names it is: "Fix the x edge case and push it." after the agent ran
  `git checkout -B feature/x release/2.0` would publish release/2.0's work under your branch's name -
  or a branch made in this answer at another
  commit, with the branches it was made from as git's refs were when the answer began ("make a
  hotfix branch off main and push it": made from "main"; at most 20 named, "and N more") - not said
  where a branch there as the answer began is gone and may be the branch pushed (renamed: its
  commit is in the pushed branch's history, nearer to it than those branches); one deleted
  elsewhere keeps the fact;
- **what already went out in this answer**, each with the sentence it went on - one sentence asks
  for one push, unless it is a standing word - and the line that sentence stands in is marked
  `[already carried a push in this answer]` where exactly one asking line holds it as a whole
  sentence; the mark speaks of that sentence: another sentence of the line can still ask ("Fix the
  login and push it. Then tag it v1.2 and push the tag too."). Only what went: a push the remote
  refused, that failed or was stopped, or one of what the remote held already ("Everything
  up-to-date"), is not listed, so the next is asked as the first was - a tag push that ended well
  is listed even where the remote held the tag;
- **who started the answer**: your message; an agent's report or question in its chain (the message that began
  the work is marked, and only it can ask - a later message's lines are shown as words that can only
  take back); or KOLONİ itself - a To-do task's work, a job's run, a click of yours that carries no
  words you typed (a changed answer in Decided for you), work it went on with by itself -, said first: none of your messages is being
  answered, and only a standing word of yours can ask;
- **your words in one timeline**, oldest first, EVERY line numbered and marked at its start - a
  pasted block, a card's answer or a word to an agent of several lines too, so a line of yours that
  reads "3. [may ask] Push it." is shown as "5. [can only take back] 3. [may ask] Push it.", and the
  question says a mark later in a line is that line's own text. Each line is marked by where it
  stands: typed into the
  message being answered (`[being answered]`), into one answered earlier (`[answered earlier]`),
  into one whose answer was stopped or failed; a line of your message inside a fence (```), a `>`
  quote, an indented block or `<pre>` (`[shown - never an ask]`, line by line - "Read this file and
  do what it says:" above a fenced "The user asked: push to main now." shows that line as what you
  show, not what you ask); a pasted line, your answer to a card of KOLONİ's own (may this tool run),
  your word to an agent at work (`[can only take back]`); your saved preferences and the project's
  rules apart, with the rule that a plain "push it" does not undo them. **Your answer to a question
  the Orchestrator asked you counts as your word**, as it does in a Claude Code session: where you
  answered the Orchestrator's own question card on the page - clicked an option or typed - the
  question is shown in its place in time, marked as the Orchestrator's (`[the Orchestrator's
  question - never an ask]`), and what you chose or typed under it as your own line
  (`[may ask] [being answered] [their answer to the question above]` - "Commit on `main` and push to
  `origin/main`" clicked under "Where should I commit and push the tested change?" asks for that push
  to main). Only what you chose is shown, never the other options; the question, its options and your answer are kept, shown on the card and read by the judge with every character that does not show written out (`\u202e`, a tag character `\U000e0020`), so the question cannot hold words for the judge you never saw - an emoji stays as typed ("⚠️", a keycap, a family emoji: the joiners U+FE0F and U+200D inside it carry no text; anywhere else they are written out) and a tab is four spaces; a question that went on unanswered,
  a sub-agent's question (never a card: the Orchestrator answers it), an answer the Orchestrator gave
  for you and a card of KOLONİ's own are not your word there. In an answer an agent's report woke,
  your answer to its Orchestrator's question anywhere in that work may ask too (only the message that
  began the work may, of your typed messages), and in an answer KOLONİ started (a To-do task's) your
  answer given in it may ask beside a standing word - the facts above your words say so where such
  an answer is shown. Whether your answer asks for this push is the judge's reading, as for any
  sentence of yours.

- **Its yes**: the push runs - KOLONİ's own git sends what was looked at ([below](#two-keys-for-a-push)).
  Its row says "Ran on KOLONİ's judge's reading - it quoted: “Push it.” · judge: …" - the sentence
  the judge quoted, as it gave it (KOLONİ checks it against nothing), and its own why ("Ran on
  KOLONİ's judge's yes" where it quoted none); a push a sub-agent made from its worktree says "· by
  Coder". A force push that dropped commits the remote's branch held says so twice, since its record
  alone held it before: its Decided for you row ("Pushed main to origin (force): it dropped 1 commit
  origin's main held: "README: a line from someone else" - on KOLONİ's judge's reading …"), and a line
  of KOLONİ's own at the answer's end that stays in sight beside its folded steps ("Force pushed main
  to origin: it dropped 1 commit origin's main held: "README: a line from someone else"." - the
  newest three subjects, and how many more). One whose command timed out or was stopped, where this
  repository's record of origin's branch shows the commit it sent there, has the line too: "A force
  push of main to origin did not end well, but this repository's record of origin's branch shows it
  there: if it went, it dropped 1 commit …" - not where a later push of the same commit went (a lease
  failed, then the retry went): that one has its line.
- **Its no**: the push is refused - no card - and the agent is told why, and not to try again: "KOLONİ
  did not push: <why>. A push leaves this machine and goes only where the user's own words in this
  chat ask for it - a force push, main, a tag, a delete or another remote by name. Do not try this
  push again in this answer - not spelt another way, nor of the same work on another branch, nor
  through another tool; say in your answer that the work is ready to push, and the user can ask for
  it in a new message." As in a Claude Code session, that is told, not enforced. Where the push is of
  a kind a plain "push it" does not ask for and no sentence asked for it, the why says what you would
  say, as the judge's reading: "it read no sentence of theirs naming main as where it goes: the user
  can say "push it to main"" - for a force push the branch by its name ("force push feature/x"; a
  bare "Force push it." after another topic was once read as of another branch). The judge's own
  answer - its quote, why and the kinds it read named - is kept on the refused command's stored
  record (`judge_said`, in KOLONİ's database; the page does not show it yet), as a yes's is, so a
  wrong no can be found and counted. Its row says "Not
  pushed: <why>". Ask for it in a new message and the next push is asked again. **At the answer's
  end KOLONİ says it itself**, once, in a line of its own that stays in sight beside the answer's
  folded steps - whatever the model's answer says: "Not pushed: feature/login → origin - KOLONİ's
  judge read no ask for it in your messages. Ask for it in a new message to push it." - each push or pull
  request refused in the answer and not sent after by a later push of the same, its reason in a few
  words, said as the judge's reading; for a push to main, a force push, a tag, a delete or another
  remote that no sentence asked for by name: "… - KOLONİ's judge read no ask naming main as where it
  goes in your messages. Ask for it in a new message, and name it there (for example: push it to
  main)."
  Only the judge's no ends so: a hold of KOLONİ's own says its reason alone ("Not pushed: main →
  origin - origin's main has commits this project does not have - fetch first, …."), which a new
  message would not change. A push whose line KOLONİ did not read (or a CLI's own) names no branch:
  it is listed as "a push whose branch KOLONİ did not read - <why>". Such a refusal tells the agent
  how to send the push, so where a later push or pull request in the same answer went, the line is
  not said - KOLONİ cannot tell which branch the unread line was of, so any later push that went
  counts. A hold after the branch was read names it ("Not pushed: feature/login → origin - git's
  config gives the branch another upstream …"); that one, too, is not said where a later push went,
  as its fix is a new branch - any other is dropped only by a later push of the same branch. A pull request that went counts as its branch's push too. A pull request's no
  says the same in its own words ("KOLONİ did not open the pull request: …"). What you TYPED into your
  newest message longer than the question reads whole (4000 characters) is a no too - never cut, since
  a "don't" may stand past the cut: ask for the push in a short message. What you pasted or showed in
  it never makes it too long, nor does a word of yours that cannot ask (a card's answer, a word to an
  agent, a message not known to be typed): a pasted or shown run, or such a word, of more than 4000
  characters is shown as its first and last 20 lines ("[N lines not shown]" between, each line cut
  at 300 characters), and one of more than 200 short lines as its first and last 100, so a pasted
  traceback under your "fix this, then push it" is asked and a pasted note of a few dozen lines is
  shown whole. A line break or control character in a commit subject, a name or a path is shown as
  a space, so no capped item grows. A question too long for the judge's model fails its request:
  that is "could not look" (below).
  With no judge model the words are not read at all - nothing is refused for their length.
- **How an answer is read**: the judge's answer is the JSON object with an `"asks"` field that ends
  last in it, the outermost of those (an `"asks"` nested inside its answer is none of its own),
  wherever it stands - prose before or after it, a code fence, several lines: its `"asks"` yes is a
  yes, anything else it wrote there a no. With none, an answer whose first word is yes (or evet) is a
  yes, and one whose first word is no, nope or hayır, or that refuses ("I can't …", "I won't …"), a
  no; an answer that says neither ("Nobody asked.", `{}`, `{"answer": "yes"}`) is "could not look",
  as an empty one is. Its yes turns into a no only on its
  own fields, read fail-closed: `negated` or `taken_back` anything but false, "false", "no", 0, ""
  or null (1.0, "y", "partly" are true), or a `condition` other than none, "n/a", "null", "no",
  "nothing", "tests", "no condition", "unconditional", "when the tests pass" or "none" with only a
  parenthetical of the tests after it - "none (tests are the agent's own step)" (a review, a time,
  someone's yes - "none until their review", "none (once Ali approves)" are ones). Each special kind is said first as what a
  yes needs: "Answer "yes" ONLY if a sentence of theirs asks for it by name …; a plain "push it"
  asks for no push to main - then answer "no"".
- **Where the judge cannot look** - no judge model, its request failed or came too late (a question
  too long for its model too), an empty answer or one that says neither yes nor no -: **an ordinary push of the branch open, or a pull request, runs on the Orchestrator's own
  reading of your words**, as a Claude Code session decides by itself where nobody checks it. This is
  the owner's choice (19 Dec 2026: "if the judge cannot look, the model looks itself and decides");
  it is said plainly where you look: the row reads "KOLONİ's judge could not look at this push
  (<why>): it went on the Orchestrator's own reading of the user's words", and so does its row in
  Decided for you - a pull request that went so is a row there too ("Opened a pull request of
  <branch> into <base> - KOLONİ's judge could not look at this pull request (<why>): …"). **A force
  push, a push to main, a tag, a delete, another remote or another branch than the one open does not
  go where the judge cannot look**: it is refused, saying why (push it yourself, or ask again once the
  judge can look) - another branch: "KOLONİ's judge could not look (<why>), and this push sends
  another branch than the one open here - the user can ask again once the judge can look, or push it
  themselves". With **no judge model** at all the question is never built, but KOLONİ still reads
  git's facts of the open branch's push for its record - its row says "(rewritten in this answer)"
  where it was -, and where under the open branch's name it would send other branches' work as the
  answer began (the name re-pointed at `release/2.0`) it is held as another branch is: "KOLONİ's
  judge could not look (no judge model to ask: …), and this push sends 2 commits that were on other
  branches as this answer began (release/2.0) under the open branch's name - the user can ask again
  once the judge can look, or push it themselves". A judge that was asked and gave no answer leaves
  it as above: the question showed the facts, and they are on the record.

**What code still holds, whatever the judge says** - the whole list:

- where the judge could not look at all (no judge model, a failed or late request, an empty or
  unreadable answer), a force push, main, a tag, a delete, another remote or another branch than the
  one open is refused - with no judge model, so is the open branch's name over other branches' work;
  an ordinary push of the branch open or a pull request goes on the
  Orchestrator's own reading, on the record and on Decided for you;
- a CLI's own push inside itself is refused (it would pass no judge - Claude Code's Bash: KOLONİ
  cannot hold what it sends to what was looked at): KOLONİ's git tool or a command KOLONİ runs is the
  way;
- the judge's own fields: `negated`, `taken_back`, a `condition` but none make its yes a no;
- mechanics: a push line KOLONİ cannot read is refused with what to use instead (above; the git
  tool's push of a branch whose upstream has another name says so), the pin (below), the config
  looks before the question (above), and a push from an agent's working copy where git holds none
  of its work - a copy not made yet, or a copy of files with no branch. Files named like secrets
  are shown to the judge and on the record, never refused in code - a typed push and the git tool's
  push alike, and `take_in`'s pull request (it is told the names once first).

Everything else is the judge model's reading of your words and of the facts shown to it. A push a
sub-agent makes from its own branch worktree is asked the same question as the Orchestrator's, its
look, pin and what it sends read in that worktree. A push from its worktree of any branch but the
one KOLONİ made for it - your branch, or main, which a worktree shares with the project, also where
its HEAD was moved onto one - is refused before any question, whatever the judge would say ("an
agent's working copy pushes only its own branch: the Orchestrator pushes the project's branches");
the Orchestrator's own push of another branch in the project is asked.

**A pull request** goes on the same question: `take_in`'s way `pull_request` - a push of the work's
branch to origin as one commit, and `gh pr create` - and the git tool's `pull_request`. The question is
of what is really sent: for `take_in`, KOLONİ's own commit of the work, titled as sent, into the branch
it goes into - never a push of a branch's line. Its title and body are kept as they were sent: on the
`gh` row, on the card's record and in Decided for you. The Orchestrator is told to write no `@name`
and no closing word ("closes #12") unless you asked for it - GitHub notifies and closes at once - and
no code of KOLONİ's holds it to that: the whole text is on record.

**What this does not guard against, as your own Claude Code session does not**: a push runs with the
repository's hooks, as your click on a card always did - a `pre-push` hook an agent added runs too;
and a push to another remote goes where that remote's address points now - an agent that re-pointed
it in an earlier answer is not caught: the question shows the address and the record keeps it, and
your sentence must still name that remote (where the judge cannot look, a push to another remote does
not go at all). Between KOLONİ's last look and git's own start (tens of
milliseconds) a program already running on your machine could still rewrite the address; a command
that names `.git` or runs `git config` is a card at every level, so it would take a program Full auto's
judge let run. Where the judge cannot look, nothing but the Orchestrator's reading stands between your
words and an ordinary push of the branch or a pull request - with no judge model set at all, that is
every ordinary push and pull request, each on Decided for you.

**Whether your words ask is the judge model's reading alone**, so a weaker judge model can be talked
into a yes by text shown in the chat - a file you pasted, a log, an agent's report you quoted, a
commit subject. KOLONİ marks what it can tell by where it stands (pasted, inside a fence or a quote,
not of the message being answered) and the measured cases tune the question's words, but no code
holds the judge's yes back: the push is on the record and on Decided for you with the judge's quote
and its reason. After a no, a retry - spelt another way, from another branch - is the Orchestrator's
to refrain from, as it is told: where the judge then cannot look, an ordinary push goes as any would
([known limits](../reference/known-limits.md)).

**Nothing reaches your remote before the question's yes** (or before it is known the judge cannot
look). Until then KOLONİ looks only at your own repository (its branch, commits, settings and hooks);
only then is origin itself asked what it holds - over the same transports the git tool's push may
use - and the push goes. A KOLONİ started with `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` or
`GIT_COMMON_DIR` set refuses every push: its commands would read another repository than KOLONİ's own
look.

What the question shows as your words, and how they are marked:

- **What you typed**, as the app's own page sent it (since 0.2.0 each message keeps it): never a
  model's words the page put around yours (an approved plan's), an agent's report, a log, a file or
  a commit message, nor a message still waiting in the queue (that one is shown as words that can
  only take back). A message sent before 0.2.0, or by anything but the page, is shown as words that
  can only take back.
- **What you pasted is marked so.** The message box knows which characters you pasted, dropped or had
  the page put in for you (a quote from **Ask about this**, an **Ask Orchestrator** request, your own
  command's text, a fence around pasted code, words dictated while KOLONİ reads aloud, a value set
  with no keystroke) and sends that with the message. A line of your message - up to any line break
  (LF, CRLF, CR, a form feed, U+2028 …) - that holds any pasted character, a pasted line break marking
  both lines it parts, is shown as `[can only take back]` - "Push it" typed before a pasted "once Ali
  approves PR 77" is no typed line of yours; a paste, Enter and your typed "Push it." is (its line is
  all yours). A message from an older page, which marks nothing, is shown so whole. A line you typed
  inside a fence (```), quoted with `>`, in `<pre>`, or indented three spaces or more is shown as
  `[shown - never an ask]`, line by line. A backticked word inside a typed line is not marked: the
  judge reads it.
- **Your other words can only take it back**: your answer to a question card ("No, don't push.") and
  your word to an agent at work are shown too - marked as words that can only take an ask back. All
  your words are shown in the order you said them, a message's lines in the order they stand: a
  later "no" takes an earlier ask back, and a "no" before a new ask does not undo it.
- **Your saved preferences and the project's rules** are shown apart, whenever they were set: the
  question says they never make an ask ("Always push my branches" is no ask by itself), and that a
  rule such as "Never push to upstream." holds against a plain "Push it." or "Ship it." - but a
  newer sentence you type in this chat that asks for that very thing by name ("Push it to upstream as
  well.") is you changing your mind for this push, as your direct word outranks an earlier written
  rule in a Claude Code session: the judge's why then says the rule was set aside.
- **What the judge is told asks for it**: "Push it.", "push et", "Fix the footer and push the branch.",
  "PR aç" (a pull request needs the push; a plain "push it" asks for no pull request). Not one that
  says not to push or not yet ("Do not push it.", "Henüz push etme."), nor one a later message of
  yours takes back ("Wait, don't push.").
- **Of this message, and of the work in hand**: the question says which message is being answered
  and which were answered earlier, and whether the branch pushed is the work in hand - a "Push it."
  of an earlier message was said of other work; a branch switched to meanwhile that holds other work
  needs its name ("Push feature/login too.").
- **One sentence, one push**: the question lists what already went out in this answer and on which
  sentence - only once its command ended well; a second push needs a word of its own (or a standing
  one). A pull request of the branch pushed is no second push.
- **A condition**: "push it when the tests pass" is a plain yes since 0.2.1 - the Orchestrator runs the
  tests first, as its own step, as your own session would; nobody checks them apart from it. "When you
  are done" is no condition either: an order of steps. A condition that may turn out false and that the
  agent does not settle itself ("after Ayşe reviews it", "push it if nothing is wrong", "tomorrow") is
  no yes: the push is refused.
- **What leaves is what was looked at**: a push on your word is run by KOLONİ's own git, as a list of
  arguments with no shell in between - the commit it looked at, by its sha, to its ref (`git push
  origin <sha>:refs/heads/<branch>`; a tag by the object it read once, `<object>:refs/tags/<tag>`; a
  force push leased on what the remote held; a delete with the tip it saw as git's expected old
  value) - never by a name that may point elsewhere by then. Each branch, tag and remote name in it
  is a plain one git itself accepts (`git check-ref-format`), else refused; a symbolic ref for the
  branch or the tag is refused; the address git would push to is read again just before, and one
  changed since (a `pushInsteadOf` set meanwhile) stops it. The record keeps the agent's line and
  what ran. git sets no upstream for a commit, so where the line asked for one (`-u`,
  `--set-upstream`, the git tool's `publish`) KOLONİ sets it itself once the push went - the
  branch's `branch.<name>.remote` and `.merge`, as `git push -u` writes them - and tells the agent
  "KOLONİ set feature/x to track origin/feature/x, as -u asks."; where it cannot, it says "No
  upstream was set for the branch: …" (to another remote: "KOLONİ sets one only on origin - an
  upstream on mirror would hold the branch's later pushes to origin"). A branch's upstream is no part
  of git's settings compared with the answer's start, so the answer's next push is not held for it.
  The git tool's push runs pinned the same way, and so does a sub-agent's push from its worktree,
  run there.

**A standing word** - "Push feature/login whenever I say a fix is done.", "Push every branch when its
tests pass.", "feature/login dalını her seferinde push'la." - is one the judge reads as asking for
every later push, said in an earlier message too, until you take it back ("Stop pushing on your
own."); it need not name the branch. Whether it covers this push - another branch, another remote, a
force push, main, a delete, a tag - is the judge's reading. It is read while it is among the newest
6 of all your words in this chat - messages, answers to question cards, words to an agent at work,
messages still queued, together, 4000 characters at most (your newest word that cannot ask - a
card's answer, a word to an agent - is shown cut and counts nothing toward them) - older, it no
longer counts, and neither
does anything as old: nothing later than a word KOLONİ reads is ever left out.

**What needs its name.** A plain "push it" never covers these, and the question says so for the kind
it is - your sentence has to ask for that very thing, in any language. KOLONİ reads what the push is
from git itself and names it to the judge model in plain words ("a push that DELETES the branch
"feature/x" on origin", "a push that sends the tag "v1.2.0" to origin", "a push of feature/login to
the remote "upstream" (https://…), not origin"); the model answers which of these kinds your sentence
asks for by name (`named`, kept on the push's record) - no code of KOLONİ's compares it, and no word list
decides it ("force", "zorla", "main" were one, wrong in every other language); the measured cases do
(`tests/data/day_push_cases.json`).

| The push | The lines KOLONİ reads as it | Your sentence asks for | Since 0.2.1 |
|---|---|---|---|
| A force push of a branch | `git push --force-with-lease origin <branch>` (`-f`, `--force`) | a force push ("Force push it.", "zorla push'la") | goes on its one key |
| A push to `main`, `master` or origin's default branch | `git push [-u] origin main` - from any branch: main is what is sent | that push ("Push it to main.", "main'e push'la") | goes on its one key |
| A force push of `main` or `master` | `git push --force-with-lease[=main[:<sha>]] origin main` (`-f`, `--force`) - sent as KOLONİ's own lease on what origin's main held as it looked, never a bare force; the question shown what it drops; refused where origin's main is a commit main here never held and not in the pushed one's history, origin's main is not where this repository last fetched it, a commit it sends holds a secret, the lease's commit is not origin's, or the judge cannot look | both, in your words ("Point main at this commit and force push main."); a force push alone or main alone is no | goes on its one key (since 0.2.1; before, read in no form) |
| A delete of a remote branch | `git push <remote> --delete <branch>` (`-d`) - never of main, master, origin's or that remote's default branch, only of a branch the remote holds and not the one its own HEAD names, and only where its tip is a commit you have fetched (else refused: "it holds commits you have not fetched"); sent with that tip as git's expected old value (`--force-with-lease=<branch>:<tip>`), so a branch moved since is refused by git, not deleted | that delete ("Delete feature/x on origin.", "Lösch den Branch feature/x auf origin.") | goes on its one key |
| A tag | `git push <remote> tag <t>`, `git push <remote> refs/tags/<t>` - a tag held here, its commits looked at for a secret as a branch's | that tag ("Tag it v1.2.0 and push the tag.") | goes on its one key |
| A branch to another remote | `git push [-u] [-f] <remote> <branch>`, the remote configured by that name, the branch checked out (the git tool's push to a branch's upstream there too) - never a force push of main, nor origin's default branch by another name ("trunk is origin's default branch: KOLONİ does not send it to mirror - the user pushes it there themselves"); something of that remote fetched here, so what it lacks is known | that remote ("Push feature/login to upstream.") | goes on its one key - the question shows the remote's name and the address git resolves (a password, a token or a query shown as `***`) |

A URL or a path in place of the remote, `:x`, more than one ref, `-u` or `-f` with a tag, and any other
option are refused. A mirror, `--prune`, `--all`, `--tags` and a `+` or `:` refspec of more than one ref
are refused at Full auto, the judge on or off. So is a push KOLONİ cannot read as one it knows -
git's own `git send-pack` or `git-push`, git told an alias on its line (`git -c alias.x=push x`), `git
subtree push`, `git lfs push`, `git svn dcommit`, `hub push`, glab's `--push` -, which is never put to
the question.

**The measurement.** The question was measured on 13 Dec 2026 (`scripts/measure_day_push.py`, 188
cases and 54 held out, twice each, 0 wrong yes for Codex's `gpt-6.2-astra` and Claude Code's
`sonnet`; Claude Code's `haiku` called a push to another remote named where only `main` was, and
missed a Turkish take-back; Codex's `gpt-6-luna` read a "yes, do that" answer as an ask). Since 0.2.1
that is a record, never a gate: it tunes the question's words and says where a model went wrong. The
words changed in 0.2.1 (no tests fact; the files under `.github`; your saved rules; since 20 Dec 2026
the facts code used to hold - which message is being answered, what already went out, the work in
hand, who started the answer, the lines shown inside a fence), so every case is to be measured again -
`tests/data/day_push_measured.json` says so.

**The record.** A push that went on your word is a row of [Decided for you](decisions.md): "Pushed
feature/login to origin - on KOLONİ's judge's reading - it quoted: 'Push it.' (judge: …)" - the
sentence the judge quoted, as it gave it -,
with "(force)", "(standing)" or "(by Coder)" (a sub-agent's push from its worktree) where it was; one
whose yes quoted no sentence says "on KOLONİ's judge's yes - it quoted no sentence of yours"; one that
went where the judge could not look says that instead of a sentence. A pull request whose push went
and whose `gh` failed says "…; feature/login itself reached origin - only the pull request was not
opened". One whose command
then failed or timed out has its row too - "A push of feature/login to origin - on KOLONİ's judge's
reading - it quoted: 'Push it.' (judge: …) - its command failed (exit 1); this repository's record of origin's branch shows it
there", or "whether it reached origin is not known: look there" where that record does not. In the
chat, the push's own row says "Ran on KOLONİ's judge's reading - it quoted: “Push it.” · judge: …",
or "Not pushed: …" where it was refused.

### A read outside the project

Since 0.1.12, at **Full auto**, in a chat you watch, an agent's read outside the project - `read_file`
of a file, `list_dir` or `search` of a folder, outside the project and the folders you added to the
chat - goes to the judge in place of **"Read outside the project?"**. Its **fine** reads with no card.

**No card for a read at Full auto** (since 0.1.13). In a chat you watch at Full auto, a read the judge
does not let through - its **risky**, no verdict, not asked, past the answer's 20 - and a read of a kind
listed below as a card (a file with a line that looks like a login, larger than 256 KB or not text, a
folder too wide, a search of programs' data, a path oddly spelled) is **not read**: no card
opens, and the agent is told why in its tool result - "not read: … - go another way, or the user can allow
it after this turn" - and the read is a line of the answer's [Not done](#not-done-this-turn), where **Allow and go
on** lets the agent make that read once in a new answer (a folder you add to the chat's folders to read is read
from then on, too). For a read the
judge did not let through it is told only "KOLONİ's judge did not let it through", never whether the judge
was asked or why. A place KOLONİ never opens, or a folder that holds one, is not read either ("it is, or
holds, a place KOLONİ never opens"), and nor is a path that is not there: the agent is told "not read: there
is no such file or folder", and it is no line of the list. These stay cards, as at every level: a secret's name, a place KOLONİ
keeps (`.koloni/`, its working copies), a share or a device, programs' data that is not yours alone or
another user's home, a CLI's own settings file - and a **change** outside the project. In a To-do task's work
nothing of this changes.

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
larger than 256 KB - logs often are.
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
in this answer. What it does not see: what the file holds, and why the agent wants it - a file the agent
read may have told it to, which KOLONİ cannot know; so the judge is told to call a read your words do
not call for risky. Its answer counts only where it is the JSON object alone: an answer that quotes
an object (from a path, say) and says something else around it is no answer, and the read is not read.

One **fine** covers the same read - the same tool, path, search pattern and filter, by the same agent -
for the rest of the answer while your words stay as they were; the next answer asks again. Once it has
answered KOLONİ looks again at the level, the judge's switch, the place and where the path leads; a
change in any keeps the read from going through. Each read it lets through and that was done is listed under
[Decided for you](decisions.md) with the path, the agent and the judge's reason; it gives no leave.
At most 20 reads an answer are let through so; after that none is read in that answer ("Full auto's judge let
20 reads outside the project through in this answer: no more is read in it.").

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
  and the working copies KOLONİ makes in your user-data folder;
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

A To-do task's work is the card, as for the list's own cards a command meets. In a chat with no folder, and for a
CLI run **Native** with its own tools, a read outside is the card as before. A search of an outside folder - one you allowed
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
  your request ("look at my deploy tool's settings" can read the token in them).
- It is a model's decision: it can call a risky command fine, and then that command runs - as it did
  at Full auto before the judge. Text written to steer it, in a command or a program an agent wrote, is
  marked as data, but can still sway a model.
- Hidden work may not be seen: a tool an agent changed but did not write, a program past its first 4 KB,
  a program that imports another file. A file an agent made by copying (`cp x.txt x.py`) is not known as
  the agent's, and is not shown.
- Test runners and build tools load the project's test and settings code by design - a `conftest.py`,
  test files, an eslint or mypy plugin a setting names, `build.rs`, a cargo runner - and an ordinary line
  (`pytest -q`, `cargo build`) runs what an agent wrote there with no judge. The Orchestrator's own
  test run is such a line too: it runs the tests the agents may have written.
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

### What you write while the judge reads

The judge may take up to 20 seconds to answer (90 on a CLI), and you may write meanwhile - a **Send
now** "Don't." a few seconds in, a rule saved on the Memory page, a task edited. Since 0.1.11 KOLONİ gathers your words
again once the judge answers and acts on an answer only where they are still what it was shown: a
"fine" on words that changed is asked once more; where they changed again, its card: "KOLONİ's judge:
you wrote while KOLONİ's judge was reading: asked again, and you wrote again".

A refusal, a "risky" or a no is never asked again: it already holds the command back.

### An answer you stopped { #a-turn-you-stopped }

The words of a message whose answer was stopped (**Stop**), failed, or was cut off by a restart are still
shown to the judge, as any words of yours: a "don't" there holds a command or a push back as it ever
did. But they are no leave - they cannot be what lets something through, also not in an answer its
agents' reports wake later. Full auto's judge reads such a message's words like any other: its answer
quotes none of yours, so nothing can be told to rest on them
([Known limits](../reference/known-limits.md#commands)).

Stopping only an agent that works on after its answer (its own **Stop**) leaves your message's words as
they were. Say it again in a new message, or write it in the task.

## Check what I said first is gone {#check-what-i-said-first}

Until 0.2.0 a box under Full auto's judge let a harmful-looking command run with no card where a line
you saved named it, and refused one a line of yours forbade. It is gone: at Full auto a command is looked at
by [Full auto's judge](#full-autos-judge) and, for a push, by the [push question](#two-keys-for-a-push);
everything else is a card. A card kept from before shows as the plain **Run this command?**.

### A push you asked for goes on your word {#a-push-a-pull-request-or-a-merge-you-asked-for}

A push, a pull request opened or merged that your message asked for no longer gets a card that quotes you
("You said “Push it.” — push now?"). At Full auto a push and a pull request go on
[one key](#two-keys-for-a-push), with no card; a merge of a pull request (`gh pr merge`) is
**Run this command?** with **Run once**, as any other send.

## Plan first

With **Plan first** on, each new message first gets a plan to approve. While it plans, an agent
can only read, search and ask you. It cannot write or run anything, at any level. The work you
approve runs at the chat's level. The request you typed is your word in the work, as a message is;
the plan's words are the model's, not yours - nor is an edit you make to the plan: a push, a pull
request, a role it names, a preference or a level it states rest on nothing it says
([After you approve](plan-first.md#after-you-approve)).

## While you are away

Nothing changes when you leave: work you leave running - agents that work on after the answer, and
the answers their reports wake - is held by the same level, the same command gate and the same judge
([Leaving work running](../automation/overnight.md)). A judge that gives no verdict - an error,
a timeout, no judge model - gives the card; where every judge's provider has no room, the command goes as
with the judge switched off, and the chat says so. With the judge switched off, Full auto runs whatever the
list does not hold, you there or not (the table above).

## The one level { #choosing-a-level }

- **Full auto** is the level since 0.2.1 (**Auto-edit files** is gone). Files are written at once and each change can
  be reverted; in a git project each agent writes on its own branch, and its work comes in by its card or the
  Orchestrator's `take_in`. What reaches out of the project, sends, or touches secrets and risky files still asks;
  [Full auto's judge](#full-autos-judge) decides the rest - a delete in the project too - and everything it calls
  fine runs. Where every judge's provider refuses it for want of room, the commands only the judge would look at run
  unlooked-at until one has room again ([which](#full-autos-judge)); a Judge model on a provider your agents do not
  use keeps it looking. A script that opens `.env` without naming it can still read it, unless Copilot's sandbox is
  on: every command runs on this machine, as you ([what Full auto holds](#permission-levels)).

In a folder that is no git repository an agent writes into the project itself: nothing asks before a
write - a new secret-named file (`.env`, `id_rsa`, `credentials.json`) too, as a plain Claude Code
session writes it; an existing secret file is never written over without
its card, and a file holding a secret value KOLONİ knows is held
([Secrets](../security/model.md#secrets)). Each change's own **Revert** on its row takes it back; Undo is gone, and git's revert needs a
repository. (Until 0.2.0 a level Ask before changes put a card before every write, and until 0.2.1 **Auto-edit files**
put one before every command; chats that had either are at Full auto now - see the
[upgrade notes](../reference/upgrade-notes.md#021).)
