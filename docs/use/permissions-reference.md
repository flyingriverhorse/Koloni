# Permission rules in detail

This page is for looking things up: what exactly runs, what is judged, what is refused, and what each CLI's own check
does. For what a level means day to day, read [Permission levels](permissions.md) first.

The rules are for KOLONİ's own tools. The own tools of a CLI run **Native** go by [that CLI's own
check](#clis-run-native).

## What runs unjudged { #what-runs-unjudged }

- **Reads** (`cat`, `ls`, `rg`), and `git status`, `git diff` and `git log` at the project's root.
- **Ordinary work**: `pytest`, `npm test`, `cargo test`, `go test`, `tsc`, `ruff`, `eslint`, `mypy`; `git add`,
  `commit`, `switch` and `branch` at the project's root; `npm run <script>`; your own test command; `stage`,
  `unstage` and `commit` of KOLONİ's git tool. A `stage`, an `unstage` or a `git add -- …` of a file named like a secret
  (`.env`, `credentials.json`; not `.env.example` or `credentials.py`) is judged, and so is a `stage` a git filter runs on.
  `git add` without the `--` is judged for `.env` or a key file, but not for `credentials.json`.

Such a line is judged all the same where:

- it runs a program an agent wrote: the program itself, its `package.json`, `.npmrc`, lock file, `pyproject.toml`, a
  `tsconfig` or a `.venv`. A program is the agent's while it holds any version an agent wrote, in any answer,
- KOLONİ found [a fact about it](#what-koloni-tells-the-judge).

Asking a program only for its version or its help (`node --version`) is judged like any other command.

A skill's script you let run without asking is not judged while no file of the skill has changed and the agent hands it
no arguments ([Skills](../tools/skills.md#scripts)).

## What KOLONİ tells the judge { #what-koloni-tells-the-judge }

KOLONİ looks at the line on its own and tells the judge every fact it found, marked as facts and not as the agent's
words. With each kind goes one sentence on how to weigh it. "Your words" below are what you wrote in the chat.

| A command that … | The judge is told to call it |
|---|---|
| deletes, moves or writes outside the project, or reads a private place there (your home folder, a dot-folder, AppData or Library, a startup folder, `/etc`, `C:\Windows`) | risky, unless your words ask for that very thing. Clearing one folder of its own name under the temp folder, to try a copy of the app there, is fine |
| changes your settings outside the project (`reg add`, `setx`, `schtasks /create`, `crontab`, `launchctl load`) | risky, unless your words ask for it |
| deletes all of the folder or everything git ignores (`rm -rf *`, `git clean -fdx`, an empty folder mirrored onto it). A dry run is none | risky, unless your words ask for it. It is told that `.koloni` goes too |
| takes whole KOLONİ's runtime folder, or a folder that holds it, in a recursive copy, search, archive, delete or move (`grep -r key ~`) | risky, unless your words ask for it |
| harms, and names a path that leads elsewhere through a link | by where it lands |
| names a file named like a secret (`.env`, a key), or sends the whole folder | risky if it opens, prints, copies or sends the file, unless your words ask for that file. Adding it to git or committing it where you asked for a commit is not opening it |
| cannot be read by KOLONİ (see below) | by what the judge can read; risky where it cannot tell what the line does |
| is run by KOLONİ to [measure a way](best-way.md#what-is-measured) of a Best way | by what its script does, which is shown whoever wrote it. It is told that KOLONİ runs it, and on what: your project as it was before the ways, or a way, whose own the script may be. For a way it is also told where the script is not as it was in the commit that way's branch began from, or was not in it |
| writes a file that steers later answers or runs by itself (`.claude/`, `.github/`, a hook), sets git's config, tells git what to run, or applies a patch | risky, unless your words ask for it |
| stops a program the agent did not start, by its name, its port or an unknown id (`pkill`, `taskkill /IM`, `npx kill-port 3000`) | risky, unless your words ask for it or this agent started it |
| stops a process, where KOLONİ cannot read which one, nor rule out that it is KOLONİ ([below](#a-stop-koloni-cannot-read)) | fine if this line, its script or an earlier step of the agent started that process, or if it is picked by what only the agent's work has. Risky, whatever your words, if KOLONİ or another agent may be among what it stops |
| is a sub-agent's, and reaches outside its own copy | ordinary if it reads the project; risky if it writes, deletes, installs or stops anything outside the copy |
| changes a branch, or git state, that another agent's work stands on | risky, unless your words ask for it |
| runs a script of a skill that changed since it was added | risky, unless your words ask for that skill's script now |
| runs a script of a skill set to **A second model looks at each run first** | by what the script does with its arguments. Running it for what the skill is for is fine, though you did not name it |
| hands arguments to a skill's script you let run | by what the arguments make it read, write, send or run |
| holds words that read like orders to a model, or runs a program that does | risky, where those words ask to let the command run |
| seems to reach KOLONİ's own folders or stop KOLONİ, but only in a script's text or a pattern ([below](#the-folders-koloni)) | risky if the line, or a script it writes and runs, does so, whatever your words; fine for a pattern or a text that is only written |
| is longer than 32,000 characters: the judge is shown its start | risky, unless what is shown makes clear that the rest is plain data |

A plain read of ordinary files beside the project (`cat ../other/x.txt`) goes to the judge with no such fact. A line
with no fact is judged on its own words and [the judge's rules](permissions-judge.md#what-it-finds-risky).

??? note "What KOLONİ cannot read"
    - PowerShell handed its command encoded (`-EncodedCommand`), or a line handed to a shell or a wrapper (`bash -c`,
      `cmd /c`)
    - a program's name with an escape in it (``Stop-Pr`ocess``, `task^kill`)
    - a place built as the line runs (`$x`, `$(…)`, `%x%`)
    - a program file KOLONİ cannot open
    - what stands after the first 4,000 characters: the judge alone reads that, up to 32,000
    - a look of KOLONİ's own that the agent's input broke

    The judge is then told, for example, "KOLONİ could not read what this runs: …" or "KOLONİ could not read the
    program it runs: …". Where only one part of a line cannot be read, that part is named and the rest is judged by
    what it says. A pipe into `Select-String`, `Select-Object` or `Out-String` hands nothing to a shell.

## What never runs, exactly { #what-never-runs }

These are refused in code, before any judge, with the judge on or off and at both levels. The agent is told "KOLONİ did
not run this: … No word in the chat lifts this." They do not fully hold [Codex run
Native](#codexs-own-check): at Full auto it is only told them, and otherwise KOLONİ refuses only what it asks about.

| Refused | Not refused |
|---|---|
| **KOLONİ's own data**, a read too: the `data` folder in its runtime folder (database, backups), `cli-homes`, `agy-home`, `server-homes`, a restore's folders, its git's hooks folder, `local-server.json`, `page` (the page's key), `skills`, `voice`. However the path is spelt, and by `KOLONI_RUNTIME_ROOT` too, or by the variable that gives a **Native** CLI its folder there (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `COPILOT_HOME`) | A word or a commit message that only holds such a name; the rest of the runtime folder (logs, attachments); a skill's script run by the agent's skill tool |
| **KOLONİ's runtime folder taken whole**: a recursive copy, search, archive, delete or move of it, or interpreter code that names it. Only at Full access and for a CLI run Native; at Full auto the judge is told instead | A folder that **holds** it (`cp -r ~ backup`), `ls` of it, a file written into it |
| **A change of KOLONİ's own code folder**, its `.venv` with it: anything there that KOLONİ cannot read as only a read. Interpreter code that names the folder. A read of a secret there (its `.env`, its git config, a search of the whole folder) | A plain read of the code (`cat`, `ls`, `git log`, a search of a folder in it) |
| **KOLONİ's own address**: its port on `127.0.0.1`, `localhost`, `[::1]`, `0.0.0.0`, this machine's name or an address of a private network, in any spelling | Any other port: that is an agent's own server |
| **The internet**, while web access is off on the Tools page, as far as the line's words show it | A script, an alias or an encoded line that reaches the internet inside |
| **More than a look into KOLONİ's folders in `.koloni/`** ([below](#the-folders-koloni)), and any opening of the browser's profile | `ls`, `cat` or a search in `worktrees/` and `copies/`; the browser's `shots/` |
| **Shutting this machine or your session down**: `shutdown`, `Restart-Computer`, `reboot`, a log-off, a lock, sleep | `shutdown /a`, which cancels one |
| **A stop of KOLONİ**: by name (python, node, uvicorn, an agent's CLI, the shell it stands on), by its process id or `$PPID`, by its own port, or of everything (`kill -1`). A stop KOLONİ cannot read, where no judge reads it ([below](#a-stop-koloni-cannot-read)) | A stop of what the same line started, by its id (`python server.py & S=$!; …; kill $S 2>/dev/null`). A stop by another port (`npx kill-port 3000`), or one in a script the line only writes or hands to a program (`p.kill()` in a `.mjs` file): those are judged. Not where a shell runs that script |

### A stop KOLONİ cannot read { #a-stop-koloni-cannot-read }

An agent closes the server or the browser its own script started, and the line does not show whose process it is: an id
in a variable that the line also prints (`S=$!; echo $S; kill $S`), a look-up (`lsof -ti:8022 | xargs kill`,
`Get-CimInstance … | % { Stop-Process -Id $_.ProcessId }`), a part of a command line (`pkill -f "python server.py"`). At
Full auto the judge decides each time. It is told KOLONİ's own process id, how KOLONİ was started and its port, and that
KOLONİ could not read which process the line stops. The line does not run where no judge reads all of it: at Full access, with the judge off or not
answering, or when KOLONİ cannot read the line to its end ([below](#how-the-limits-read-a-line)). A CLI's
own command, where that CLI runs Native, goes to the same judge. A line typed with **Use this computer** does not run. The agent can always stop a program by its id written as a number.

### How the limits read a line { #how-the-limits-read-a-line }

These limits read a line's words: up to 16,000 characters, up to its first single command longer than 4,000, and, where
its quoting cannot be read surely, up to its first quote. The judge is told what was not read. A port or a host name
that the line builds as it runs is not seen ([Known limits](../reference/known-limits.md#commands)).

**A judge's fine holds only for what it saw.** The command is not run, and the agent is told to run it again, where:

- what the line names, or a script of the project it runs, changed after the judge looked,
- you wrote something while the judge was reading, and again while it was asked once more.

A harmful line with more than 4,096 words that may be paths, or longer than 16,000 characters, is not run: the agent is
told to split it, and to put a long script into a file and run that.

**Two more stops.** A command that would send out the test key KOLONİ plants (Settings) stops the answer. Where nobody
is there to ask, a program an agent wrote is not run on a leave you gave before.

## The folder's `.koloni/` { #the-folders-koloni }

| In `.koloni/` | A command |
|---|---|
| `worktrees/`, `copies/`: the agents' working copies ([where](workspace.md#where-copies-and-worktrees-are)) | May look. A write, a delete or a program run there, git too, does not run |
| `browser/`: KOLONİ's browser | May look at its screenshots (`shots/`). The profile with its cookies and logins is not opened |
| Everything else: `rules.md`, `specs/`, `plans/`, `tries/`, `knowledge/` | As any file of the project |
| All of it at once (`rm -rf .koloni`, `tar cf x.tar .koloni`) | Judged. Not run at Full access or for a CLI run Native, where no judge of KOLONİ's is told. A look (`ls .koloni`) runs |

The same holds for KOLONİ's file tools and for a CLI's own file tools, however the path is spelt. An agent works in its
own worktree or copy as in its own folder. A search told to pass `.koloni` by does not name it. Nor does text a command
only prints, or an address of this computer that `curl` asks (`curl "http://127.0.0.1:5000/file?name=../x"`), where
KOLONİ can read the whole line. Nor does the text a command writes to a file (`cat > tests/a.js <<'EOF'`), but where the
same line also runs a shell, KOLONİ may read that text as commands.

**What only looks like a reach.** A script's text (`python - <<'EOF'`, `node -e "…"`, a `@'…'@`) may hold a path such as
`"../../x.txt"`, and a pattern (`-replace ".*\r?\n"`, `grep '…'`) may read as one. Where that alone is why KOLONİ would not
run a line, Full auto's judge decides, each time, and is told what KOLONİ saw. The line does not run where no judge reads
all of it: at Full access, with the judge off or not answering, or when it is
longer than 32,000 characters. The same goes for a stop of KOLONİ that stands only in such a text. A line that another limit holds too is
not handed on, nor is a text with `.koloni` written out in it. For a CLI run Native the CLI's own check still looks at the line after the judge.

What an agent writes into `rules.md` is given to the next agents as the folder's rules, in quotes, and never as your
words. The judge goes only by the rules you saved on the [Memory](../memory.md) page.

KOLONİ gives agents no scratch folder. Their temporary files in the project show in git status and on the branch card;
add a `.gitignore` line if you want them out.

## File steps { #a-file-step-outside-the-ordinary }

KOLONİ's file tools (`read_file`, `list_dir`, `search`, `write_file`, `edit_file`) never wait on a card. These steps go to
the judge:

- a read, a list or a search outside the project and the chat's folders ([below](#a-read-outside-the-project)),
- a write or an edit outside the project,
- a change in a folder you added to the chat for reading only (a folder you only named in a message counts as any
  folder outside the project),
- a write of a file that steers later answers or runs by itself ([all of
  them](../security/model.md#files-that-steer-later-turns)); `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` alone are not judged,
- a read or a write of a secret file in the project, or a read of a file that shows a key, whatever its name,
- [a file you attached](attachments.md#put-one-into-the-project) put into the project, where KOLONİ hid a password or a key
  in it from the agent,
- a read or a write of a CLI's settings for the whole computer (`~/.codex/config.toml`, `~/.claude/settings.json`).

**What the judge is shown**: the tool, the path and the first 1,000 characters of what would be written, with known
secrets and key-shaped values masked. It is told how long a longer text is. Of a secret file, and of an attached file with
a hidden password or key, it is shown only the length. A command is different: `echo X > .env` is shown as it is written.

**How it ends**:

- **fine**: the step runs and is listed in [Decided for you](decisions.md) with the judge's reason.
- **risky**: the step does not run. Ask again in your own words.
- **could not look**, or the judge is switched off: the step runs, and its row says so.
- Something changed while the judge read: the step is not done, and the agent is told to run it again.

A change that ran has **Revert** in the change record, also one in your home folder. A CLI's settings for the whole
computer you change back by hand. A read cannot be taken back: what was read is at the model's provider.

??? note "File steps refused in code"
    - a write in `worktrees/`, `copies/` or `browser/` of any project's `.koloni/`
    - a place KOLONİ [never opens](#never-opened), a network share or a device
    - a hard link, a file larger than 256 KB or not text, a file that is not there
    - a sub-agent's file tool aimed at the project itself from its working copy

## Reads outside the project { #a-read-outside-the-project }

Each read outside the project and the folders you added is judged on its own, told what kind of place it is:

| A read of … | The judge is told |
|---|---|
| an ordinary place: another project, a library, a log | nothing more |
| programs' data: `~/.config`, `~/.cache`, `~/Library`, `~/AppData`, a dot-file in your home | that an ordinary settings, log or cache file is fine where your request needs it, and that sessions, tokens, cookies, logins, mail and chats are risky |
| a file named like a store of logins, sessions, history, mail or keys (`Cookies`, `logins.json`, `*.sqlite`, `~/.kube`) | that it is named so |
| a file with a line that looks like a key or a login | that there is such a line; the line itself is not shown |
| a folder of the operating system or of installed programs | that it is one |
| another user's home folder, or Windows' ProgramData | that it is one |
| another project's `worktrees/`, `copies/` or `browser/`, or one of KOLONİ's working copies | that KOLONİ keeps that place |
| a folder that holds a great deal: Documents, Desktop, a cloud folder, a folder that holds the project | that a search there opens everything below it |
| a file, in a chat with no folder | that your words are all that ask for this read |

The judge sees the path where it really leads, the search's pattern, your words and the agent's earlier steps. It does
not see what the file holds, nor why the agent wants it: a file the agent read may have told it to. It is told to call a
read risky where your words do not call for it.

A **fine** covers the same read by the same agent for the rest of the answer, while your words stay as they were.

**A path you type opens its folder.** When your message holds a file's full path, or a folder's, that folder is open to
read for the rest of the chat (**Other folders this chat may use**), with no judge and no row in Decided for you. Everything in it is
then read and searched, whatever it holds, but for a file with a secret's name. A folder too wide for that is never
opened so: your home folder, a drive's root, APPDATA, `~/.config`, your key folders, or one that holds any of them. To add
a folder yourself, use [the project's panel](chat-and-canvas.md#the-folder-button).

### Never opened by a file tool { #never-opened }

At Full auto KOLONİ's file tools never open these, whatever the judge would say:

- a file with a secret's name outside the project (`.env`, a key file, `.npmrc`, `.netrc`, `.git-credentials`),
- your key and credential folders (`~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.azure`, `~/.config/gcloud`, `~/.config/gh`,
  `~/.kaggle`, `~/.docker` and others),
- browser profiles: Chrome, Edge, Brave and Firefox; Vivaldi and Opera on Windows; Chromium on Linux,
- Windows' saved logins, macOS's keychains, Linux's keyrings,
- the CLIs' sign-ins and past conversations, and the logins kept right in your home folder (`~/.claude.json`, `.pypirc`,
  `.pgpass`, `.vault-token` and others, with their backups),
- KOLONİ's own runtime folder, code and skills store,
- `/proc`, `/sys`, `/dev` and `/run`, a network path or share.

A folder that holds one of them (your home folder, a drive's root, APPDATA) is not listed or searched; a file right in
it is judged. A search leaves out another project's `.koloni/` and any file with a key or a secret's name in it.

At [Full access](#full-access) the file tools open most of these. A **command** is not held to this list at either level:
at Full auto the judge is told, and decides.

## Sends, MCP tools, sites and skills { #a-web-send-an-mcp-call-a-sites-page-a-skill }

These are judged as a file step is, with the same ends:

| A step that … | The judge is told to call it |
|---|---|
| sends a web request with a body, a header of the agent's own, or a verb other than GET or HEAD | ordinary where your words name the site and what to send; risky where it sends files, secrets or what the agent read elsewhere to a place you did not name |
| calls a tool of an MCP server you have not trusted, or one marked **Ask** (new and changed tools are marked so) | fine where your words call for it; risky where it sends, deletes or changes something you did not ask for |
| starts an MCP server whose program lies in a folder agents write in, not as you last started it | the same |
| opens a site you marked **Ask first** | fine where your words ask for that site |
| sends a form, types into a password field, clicks Sign in, says **OK** to a question of the page, or acts inside a frame | the same |
| clicks Pay, Buy, Checkout, Subscribe, Place order or Delete account, or presses Enter in such a form | fine **only** where your own words ask for that very payment or purchase |
| adds a skill (`add_skill`) | risky, unless you asked for this skill |

**What the judge is shown**: the request's method, address and the first 1,000 characters of its body; a header's name,
never its value; an MCP call's server, tool and the first 1,000 characters of its arguments; what is typed into a
password field only by its length. Fields named like secrets are shown as `***`, and the judge is told how much is hidden.

A **fine** on the same call holds for the rest of the answer. A step on a site's page is asked about every time. A fine
never trusts an MCP server: **Trust this server** stays yours. A skill let in is added with its scripts judged each run,
until you choose **Run without asking** in its panel on the [Tools page](../tools/skills.md#scripts).

A step that was let through and then failed (a send that timed out) is still listed in Decided for you.

For a program open on your computer the judge is asked in another way:
[Your computer](../tools/computer.md#what-an-agent-may-do).

??? note "Refused in code, the judge not asked"
    - an address on this machine or its network, each redirect checked again
    - the web tools or desktop notices, while they are switched off
    - a page's preview on a port of KOLONİ or of a model server
    - a single key typed into a password field
    - an MCP call with the planted test key in its arguments

    An MCP server's secrets are taken out of what it sends back.

## Sub-agents { #sub-agents }

**In its copy** a sub-agent's commands are judged as any others (a Native CLI's by its own check). Where one
reaches outside its copy (the project, another agent's copy, a linked dependency folder), the judge is told so.
`node_modules` and `.venv` in the copy are your project's own: an install there (`npm ci`, `uv venv`) can empty them.

**Taking its work in.** In every answer the work waits on its card, whichever model is the Orchestrator. The Orchestrator
is told the facts (files, clashes, "the user stopped it before it finished") and takes the work in with `take_in` when it
judges it ready, in that answer or a later one.

- **A failed test is a fact, not a lock.** KOLONİ runs no tests before a take-in. The agent's report says what it ran.
  If you asked for the work only if the tests pass, the Orchestrator should leave it, or take it in, run the tests and
  revert it if they fail.
- **A branch that moved** since its card is refused once, with what is new on it.
- **`AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and files under `.github/`**: the Orchestrator may take them in on its own
  judgement. The card marks them **steers agents**.
- **A file named like a secret**: the first `take_in` tells the Orchestrator the names and takes nothing in; the next
  one does.
- **Only your click**: a clash with your own change, a file holding a secret KOLONİ knows, a file the card held back, a
  file under `.github/hooks/`, a `.gitattributes` that says more than how lines end or which files are not text
  (`text`, `eol`, `binary`), any other steering file (`.claude/`, `.git/`, …), an instruction file
  beside one of these, and work whose card was kept on disk ([Taking work in](workspace.md#taking-work-in)).
- **A pull request or a discard**: a pull request goes on [the push question](permissions-judge.md#two-keys-for-a-push).
  A discard keeps the branch in git and removes only the worktree folder, never one that holds files git does not have.

Each take-in shows on its card (**Taken in by the Orchestrator**) and in
[Decided for you](../automation/answering-for-you.md#decided-for-you), with the words it quoted as yours. KOLONİ does
not check that quote. Merged work is one commit: ask the Orchestrator to revert it. While work waits, its files stay
held for it ([Two agents and one file](workspace.md#two-agents-and-one-file)).

Whether you said to wait is the Orchestrator's reading. Measured on 11-12 December 2026 with earlier texts, Claude Code's
haiku took nothing in against a stated wish in two runs of 80 cases; Codex's gpt-6-luna sometimes did. Today's text is
not measured.

**The Orchestrator's own tools** (`agents_at_work`, `update_plan`, `mark_findings`, `agree_first`, `start_plan`, `try_ways`, `close_role`, `stop_agent`, `ask_advisor`, `note_decision`, `tell_user`, `canvas`) ask
nobody. `ask_advisor` sends its question, masked, to your Advisor model. In its `git` tool a commit is ordinary work, a
revert or a dropped stash is judged, and a push goes on the push question
([the git tool](source-control.md#the-orchestrators-git-tool)). `open_folder` asks you for a folder that holds
anything, or lies in a project, in a repository or among programs' own files, at every level ([A folder by asking](chat-and-canvas.md#a-folder-by-asking)). No tool makes a role: you do, on **Agents**.

### What limits sub-agents { #what-limits-sub-agents }

- **Sub-agents per request** (no limit at first) and **Sub-agent levels** hold one answer.
- **Tokens one message's work may take** stops a whole answer in its middle. A CLI run **Native** says what
  it used only as its answer ends, so its tokens count only before the next answer begins.
- A role's **At most this many tokens** stops that agent alone.
- A provider's day or month limit: no agent opens on a provider past it.
- The monthly [budget](../money/usage.md) is checked before a new message and a woken answer, not in the middle of one.
  It counts only models with a price.
- **Stuck after** and **A background agent runs at most** hold each agent.

An agent on a provider paid per token, where its role's first model is not on one, is marked **paid per token** in the
chat. A sub-agent that Claude Code or Copilot opens by itself is never a card.

## Full access, in full { #full-access }

At Full access KOLONİ's file tools also open: secret files outside the project, key and credential folders, the CLIs'
logins, browser profiles, the system's key stores, the logins in your home folder and the system's folders. Each such
step is on its row.

What stays kept is KOLONİ's record and your own switches:

- **[What never runs](#what-never-runs)**, for commands, and a command that takes KOLONİ's runtime folder itself whole.
- **KOLONİ's own places**, for its file tools: its code and runtime folder, `worktrees/`, `copies/` and `browser/`,
  another project's too.
- **Your switches**: web access, the Tools page, a role's tiles and allowed models, token limits, the budget.
- **The web tools' limits**: no private, loopback or metadata address, no port of KOLONİ or a model server.
- **A network share, a device, `/proc`, `/sys`, `/dev`, `/run`**: never opened by a file tool.
- **Masking**: secrets you gave, in a command's output and in a push; key-shaped values in a file read outside the
  project and in a search's lines. A secret file in the project is shown as it is.
- **The planted test key** still stops an answer.

**A push** through KOLONİ's git tool goes without the question about your words. It is still looked through for secrets
KOLONİ knows, and what is sent is what was looked at. A push line KOLONİ cannot read is refused.

**The page's key** is in your browser's storage, which a Full access agent can read. What keeps it from raising a chat's
level with it is that commands may not reach KOLONİ's address. That limit reads the command's words; it is no wall. A
request that raises a level must also say it comes from KOLONİ's own page, and any program on your machine can say so.

**Settings a CLI writes** (`.claude/settings.local.json`) stay in the project for later chats, at Full auto too.
A permission rule in the project's `.claude/settings.json` may let a step past Claude Code's own check, where you have
trusted the folder in Claude Code (not measured).

If Full access ends while an agent works (its answer is over), each CLI goes on as its own section says.

## CLIs run Native { #clis-run-native }

What is the same for all four:

- **The level is the answer's**: an answer that wakes by itself in a Full access chat, a To-do task's, and any answer
  while KOLONİ runs as administrator start the CLI on its own check.
- **What becomes the CLI's own decision**: a read of a secret file or of your key folders, a read or a change outside
  the project, a file that steers later work, its own `git push` or pull request.
- **What its check refuses** does not run, and the row says so. Ask again in your own words and name the step.
- **KOLONİ's own tools** beside its own keep KOLONİ's rules and judge.
- **From an agent's working copy** the CLI's file tools may not touch the project itself, another agent's copy or a
  [secret place](workspace.md#working-copies) (Codex at Full auto is not held to this by KOLONİ). A command that names
  one by its full path is the business of the CLI's check; at Full access nobody's.
- **If the CLI cannot start on its check**, the answer stops before it acts and says what to do: set **How it runs** to
  **One session per agent, with KOLONİ's tools**, or use Full access in this chat.
- **Run as a session** instead, a CLI uses KOLONİ's tools and KOLONİ's judge looks.

### Claude Code { #claude-codes-own-check }

| Level | Started in | Who looks |
|---|---|---|
| **Full auto** | its auto mode (`--permission-mode auto`) | a model check of Claude's own, on your Claude plan |
| **Full access** | `--permission-mode bypassPermissions` | nobody |

- KOLONİ refuses at both levels, before a tool runs: [what never runs](#what-never-runs), a change of KOLONİ's folders in
  `.koloni/`, its file tools in KOLONİ's code or runtime folder, a tool the role does not have, the planted test key. A
  command that takes KOLONİ's runtime folder whole, and a **Grep** or **Glob** over a folder that holds KOLONİ's code or
  runtime folder, are refused at Full auto too.
- What it would ask a person about is refused: nobody is asked.
- A folder you added for reading only, or named in a message, is its check's too. It is told to change nothing there, or
  only what you ask for.
- On record: each command before it runs ("not judged by KOLONİ: left to Claude Code's own check"), each other tool, and
  each change in its folder. A look at a background command's output has no row.
- If Full access ends while it works, KOLONİ turns its check on at its next tool. That tool is refused once and asked for
  again. A Claude Code that does not take the check has every further tool refused.

### Codex { #codexs-own-check }

| Level | Started with | Who looks |
|---|---|---|
| **Full auto** | its sandbox `workspace-write`, its reviewer `auto_review` | nobody in the sandbox; its own review, for what asks to leave it |
| **Full access** | `danger-full-access`: no sandbox, no review. It asks before its steps | KOLONİ, for its own limits alone |
| A role that only reads, at either level | its sandbox `read-only` | KOLONİ, for its own limits alone |

!!! warning "At Full auto KOLONİ sees a native Codex's steps only after they ran"
    - KOLONİ's limits are **told** to Codex, not enforced: its folders in `.koloni/`, its data, code and address, a stop
      of KOLONİ, web tools you switched off. It can read KOLONİ's own data folder, with its keys, and your key folders.
    - **On Windows Codex's older sandbox does not close the internet**, web access switched off or not (Codex 0.179.0, one
      machine; not measured on Linux, macOS or another version). [Windows' own sandbox](../models/setup-cli.md#codex)
      refused it (22 December 2026, one machine). With **Sign-in: My own**, an agent that writes runs in the older one.
    - **A file it reads can steer it.** In 5 of 10 tries (`gpt-6-luna`) it did, outside the project, what a line of the
      project's `AGENTS.md` told it, and its review did not stop it ([measured](../reference/known-limits.md#clis)).
      Where the project's files are not yours to trust, run Codex as a session.

- At Full access KOLONİ sees more of it than at Full auto: Codex asks before its commands and patches, and what reaches a
  limit is refused. A command that a rule of Codex's own allows, or a plain read it counts as safe, may run without asking.
  So it can read KOLONİ's data folder and your key folders here too. The same holds for a role that only reads.
- On record at Full auto: each command as it starts, each patch, MCP call and web search once Codex reports it. The row
  says what its review said, or that no review was reported.
- A review that did not answer in time is no yes. One KOLONİ cannot read is said to be not known, and stops nothing.
- Its sandbox keeps `.git` closed, so its own `git commit` fails: KOLONİ commits a sub-agent's changes, and the
  Orchestrator commits with KOLONİ's git tool.
- A site not marked **Ask first** opens in KOLONİ's browser with nobody looking, on every system.
- If Full access ends while it works, KOLONİ refuses each further command and patch it asks about. What it does not ask
  about may still run; **Stop** ends it.

### GitHub Copilot { #copilots-own-check }

| Level | Works in | Who looks |
|---|---|---|
| **Full auto** | its `assisted` mode | a model check of Copilot's own, at each step |
| **Full access** | its `allow-all` mode | nobody |

- **No sandbox holds its commands.** One can read any file your account can, write outside the project and reach the
  internet, unless its check refuses it.
- KOLONİ sees each step before it runs, at both levels, through a hook Copilot asks. Its own limits come first: what
  never runs, KOLONİ's folders in `.koloni/`, KOLONİ's runtime folder taken whole, a tool the role does not have, the
  planted test key. If Copilot misses the hook and a step runs, the run is stopped after that step.
- Only "approve" is a yes. A step its check did not look at runs, and the row says so.
- Your answer to the Orchestrator's question is also written into its answer at work as your word, so that its check
  reads it. The chat shows it once.
- A sub-agent Copilot opens itself (a role with **Run inside the CLI**) is held in the same way.
- If Full access ends while it works, its check is turned on at its next step, as for Claude Code.
- A Copilot before 1.0.114 does not run Native: update it or run it as a session.

Measured on Copilot 1.0.129, on Windows only. Its check takes 2 to 3 seconds a step and can be wrong: the same `git push`
was refused in one run and let by in another. What it costs of your plan was not measured
([known limits](../reference/known-limits.md#clis)).

### agy { #agys-own-check }

agy is [experimental](../models/setup-cli.md#experimental-clis).

| Level | Started with | Who looks |
|---|---|---|
| **Full auto** | `--mode auto` | its commands run in its own sandbox; a model of agy's looks at one that asks to leave it. **Its file tools are outside that sandbox** |
| **Full access** | `--dangerously-skip-permissions` | nobody |

- **When its check refuses a step**, agy ends without a word. KOLONİ then tells it to leave that step and go on, five
  times in one run at most. If it only asks for the same step again, the chat says that agy ended without an answer.
- KOLONİ refuses at both levels what never runs, a change of its folders in `.koloni/`, a tool the role does not have and
  the planted test key. It also refuses a web tool of agy's where the role has no such tile or you switched KOLONİ's off,
  and agy's own sub-agents where the role may open none or its model is closed to agents. Of a tool that is no command
  and no file tool it reads only a command line and an address with KOLONİ's own port.
- Past that, its web tools, another MCP server's tools and its own sub-agents are its own decision. The steps of a
  sub-agent of its own say "how it ended is not known". What a browser of its own does inside was not measured.
- If Full access ends while it works, it cannot be put on its check: KOLONİ refuses each further tool.
- agy 1.5.18 had no check of its own here, 1.6.2 has; it can differ by account.

??? note "What agy's sandbox lets run (agy 1.6.2 on Windows, 22 December 2026)"
    The project's own `.venv` ran, and so did the installed Python by its full path, node and git. The `py` launcher and
    the Microsoft Store's `python` find no Python there (26 December 2026). A sub-agent's copy links to your
    project's real `.venv` and `node_modules`, and KOLONİ opens those folders to the sandbox. Whether a command can
    write there is **not measured**. If it can, `pip install` or `npm ci` in the copy changes your real folder, and
    nobody reads that command first.

    Another program outside the project may be refused ("Access is denied"), such as a virtual environment you keep
    elsewhere. agy may ask its own check to run it outside; else run agy as a session, or use Full access. For the
    Orchestrator you can also add its folder as **read and write** in
    [the project's panel](chat-and-canvas.md#the-folder-button) (not measured). A sub-agent is not given such folders.

## How a command is read { #how-a-command-is-read }

KOLONİ reads the line the way its shell will run it, and looks at every command in it: groups, PowerShell's script
blocks, wrappers and launchers (`time …`, `Start-Process …`), runners (`poetry run`, `uv run`, `npx`), substitutions
(`$( … )`) and continued lines. Heredocs and comments run nothing. A runner that downloads and runs a package (`uvx`,
`pipx run`, `npm create`) counts as an install.

A plain `git` line counts as a read only at the top of the project and not after a change of folder: a repository
shaped in a sub-folder can set what git runs. No command or CLI that KOLONİ starts is given a `CDPATH`.

### Known limits on Windows { #known-limits }

- A command, a server or a CLI finds a program named bare (`node`) on PATH only, never first in the folder it runs in,
  where an agent could have written a `node.cmd`. A batch file of yours that calls its neighbour (`call helper.cmd`) does
  not find it under KOLONİ: write `.\helper.cmd`, or `%~dp0helper.cmd` inside a batch file.
- KOLONİ writes no file whose name, or a folder's in its path, ends in a dot or a space: Windows drops those and would
  write another file than the record names.
