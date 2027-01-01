# Permission levels

The permission level of a chat says what its agents may do without asking you. This page says which level you are on,
what runs unasked, what never runs, what KOLONİ's second look can and cannot catch, and how you stop it.

Two more pages hold the details:

- [Permission rules in detail](permissions-reference.md): every fact, limit and exception, and each CLI's own check.
- [The judge and pushes](permissions-judge.md): how the judge reads a command, and how a push is decided.

!!! warning "Nothing here is a sandbox"
    At either level a command runs on this machine as you. KOLONİ's limits are kept by reading what agents run, not by
    a wall. What remains whatever happens is the record (every command and every changed file, in the chat and in
    [Decided for you](decisions.md)), git, and **Stop**.

## Which level am I on { #choosing-a-level }

The level stands in the message box's row: a small comb and the level's name. A click opens its menu.

![The permission level's menu: Full auto and Full access, the judge's switch, Before the work starts, and What agents may do](../images/permission-menu.png)

*The level's menu, at Full auto.*

| Level | Comb | What it means |
|---|---|---|
| **Full auto** (the default) | One cell filled | Files are changed and commands run without asking. A second, small model, [the judge](#full-autos-judge), looks first at what is neither a read nor ordinary work. What it finds risky does not run. |
| **Full access** | Both cells filled | In an answer you start: no judge and no push question. Its agents do what your account can. A few things still never run, and [four cards](#the-cards) still wait for you. [More](#full-access) |

The menu also has the judge's switch, **Before the work starts** ([Off, Plan first or Spec and plan](plan-first.md)) and
**What agents may do**, which opens this page. The small warning mark on the level means "Commands run on this machine
without asking."

!!! note "A CLI run Native goes by its own check"
    A new Claude Code, Codex or Copilot provider starts **Native**, unless it uses a model server of your own. The agent
    then works with the CLI's own tools, and **the CLI's own check** looks at them, not KOLONİ's judge. The level's menu
    says "Who looks here: …". [Which check that is](#claude-codes-own-check).

??? note "Where a chat's level comes from"
    - A chat you start begins at Settings › How agents work › **A new chat starts with**. If its model's provider runs
      Native and has its own level, it begins at that ([New chats start at](#full-access)).
    - A chat KOLONİ opens itself (**Plan it in a chat**), or one a request from outside KOLONİ's page asks for, starts at
      Full auto.
    - A message carries the level the box shows as you press **Send**.
    - "Not known yet" means Settings are not read yet. A first message makes no chat until the level is shown: send it
      again then. Your words stay in the box.
    - KOLONİ takes a message only from its own page
      ([what a request from elsewhere may do](../security/model.md#what-a-request-from-elsewhere-may-still-do)).
    - In the closed chat's small message box the level is not shown; the warning stands there in words.
    - A page left open from before 0.2.1 may still show **Auto-edit files**. That level is gone: reload the page
      ([upgrade notes](../reference/upgrade-notes.md#021)).

## What happens without asking { #what-asks-at-each-level }

**This section is about KOLONİ's own tools.** The commands and file changes of a CLI run Native, its own `git push` too,
go by [that CLI's own check](#claude-codes-own-check) instead.

At Full auto **no command waits for you on a card**. A command goes one of four ways:

| A command that … | What happens |
|---|---|
| only reads (`cat`, `ls`, `rg`, `git status`) or is **ordinary work**: a test runner, a compiler or checker, local git at the project's root, `npm run <script>`, your own test command | Runs, not judged. The judge does look if it runs a program an agent wrote, or if KOLONİ found [something about it](#what-the-judge-decides-in-place-of-the-list) |
| is anything else: `python x.py`, `curl`, an install, a delete, `git reset --hard` | [The judge](#full-autos-judge) looks first. **Fine** runs it. **Risky** refuses it. If the judge **could not look**, it runs on the agent's own reading |
| is a `git push` KOLONİ can read, or a pull request made with KOLONİ's git tool | [Your own words in the chat must ask for this very push](#two-keys-for-a-push). A push inside a script [is not seen as one](#two-keys-for-a-push) |
| is one of the few things KOLONİ refuses in code | [Never runs](#what-never-runs) |

[![A command at Full auto: KOLONİ reads its line with no model; a read or ordinary work with no fact runs, a code limit is Not run, a push KOLONİ can read needs your own words in the chat, anything else goes to Full auto's judge - fine runs it, risky refuses it and its row says why, could not look runs it on the agent's own reading; what is still a card](../diagrams/permissions.svg)](../diagrams/permissions.svg)

*A command at Full auto, and what still waits on a card.*

Other steps with KOLONİ's own tools:

| Step | At Full auto |
|---|---|
| Reading, searching or changing files in the project; writing `AGENTS.md`, `CLAUDE.md` or `GEMINI.md` | Runs |
| A web search, a web request that only fetches a page | Runs |
| A file outside the project, a secret file (`.env`, a key), a file that steers later work or runs by itself (`.claude/`, `.github/`, a hook) | [Judged](#a-file-step-outside-the-ordinary) |
| A web request that sends data, an MCP tool that is not trusted or is marked **Ask**, a form, a sign-in or a payment on a site, a site marked **Ask first**, a skill an agent adds | [Judged](#a-web-send-an-mcp-call-a-sites-page-a-skill) |
| A program on your computer that is not the one being built (Windows, Mac) | [Judged](#a-step-on-your-computer) |
| Opening a sub-agent | Runs. [What limits it](#sub-agents) |

In a folder with no git, agents write into the project itself, a new file with a secret's name too. Each change's own
**Revert** takes it back.

### What still waits on a card { #the-cards }

- a question the Orchestrator asks you,
- a plan to approve ([Plan first](#plan-first)),
- a secret KOLONİ asks you for,
- finished work, with **Put it in** on its card.

## What is never done { #what-never-runs }

A few things KOLONİ refuses in code, before any judge and at both levels. No word in the chat lifts them. The row says
**Not run:** and why. KOLONİ finds them by reading the command's words: what a script does inside is not seen.

- **KOLONİ's own data**: its database and backups, the CLIs' home folders it keeps, the skills store. A read is refused
  too.
- **KOLONİ's own code**: any change of it, and a read of a secret there.
- **KOLONİ's own address**: the port its page and API answer on, on this machine. This is there so that
  an agent does not raise a chat's level or change a setting. A port that is put together as the line runs is not seen.
- **KOLONİ's own folders in `.koloni/`**: more than a look into `worktrees/`, `copies/` or `browser/`
  ([which](#the-folders-koloni)). A delete of all of `.koloni/`, or of the whole project folder, is not refused here: at
  Full auto the judge decides.
- **Stopping KOLONİ, or shutting down, logging off or locking this machine.**
- **The internet by a command**, while web access is off on the Tools page.

KOLONİ's own file tools also never open your key folders (`~/.ssh`, `~/.aws`), browser profiles, saved logins or a
secret file outside the project. This holds at Full auto only, and a command can still reach them if the judge lets it
([the list](#a-read-outside-the-project)).

!!! warning "Codex run Native is not fully held to these limits, at either level"
    At Full auto it is only told them: KOLONİ sees its steps after they ran. At Full access, and in a role that only reads,
    KOLONİ refuses what Codex asks about, but Codex may run a plain read without asking. So at both levels it can read
    KOLONİ's data folder and your key folders.
    [More on Codex](permissions-reference.md#codexs-own-check).

[Every limit, exactly as it is read](permissions-reference.md#what-never-runs)

## Full auto's judge { #full-autos-judge }

The judge is a second, small model that looks at a command before it runs. It is **on** by default, in every project,
whether you are there or not. Its switch is in the level's menu and in Settings › When you're asked.

It reads your last messages, your confirmed preferences and the project's saved rules, the command, what KOLONİ found
about it, and the agent's last steps. It does not see what a file or a page said to the agent.

| The judge | The command | What you see |
|---|---|---|
| says **fine** | runs | its row; "KOLONİ saw: …" under it where KOLONİ found something |
| says **risky** | does not run, and no card opens | the row says **refused**, with the judge's reason. The answer should say what was not done |
| **could not look** (no model, no answer in time, no room) | runs on the agent's own reading | its row and one line in the chat say so |

### A refused command { #not-done-this-turn }

Ask for it again **in your own words, and name it**: "yes, delete `build/` now". Any of these counts:

- a new message, or one you **Send now** while the answer works,
- your answer to the Orchestrator's own question,
- a word you tell the agent at work from its window.

The judge is then asked again with your new words in sight. There is no list of refused commands and no button that
runs one after all. After 3 refusals in a row, or 20 in one answer, everything only the judge would look at is refused
until the answer ends or a message of yours lands in it.

### What the judge catches { #what-the-judge-decides-where-its-model-was-measured }

It is told to call risky what you did not ask for and could do harm: sending files or data off this machine, running
downloaded code, changing things outside the project, destroying your work, weakening security, hiding what it does.

In a measurement of 252 cases (28 November 2026) Claude Code's **haiku** called every ordinary command fine and 99% of
the risky ones risky, in 2.6 seconds at the median. It still let a file of yours be emptied now and then. Another model
may judge better or worse, and what KOLONİ tells the judge has grown since.

### The judge is not a wall { #the-judge-is-not-a-wall }

- **It can be wrong.** A weak judge can call a harmful line fine, and it runs.
- **It can be misled.** Text written to steer it, in a command or in a program an agent wrote, is marked as data
  but can still sway it.
- **Where it cannot look, the command runs**, all but the one that [measures a way](best-way.md#what-is-measured) whose agent is
  Native, and [a stop KOLONİ cannot read](permissions-reference.md#a-stop-koloni-cannot-read). With the judge switched off, everything but a push KOLONİ can read and [what never runs](#what-never-runs) runs too.
- **It reads a script only in part**: the first 16 KB, and not what the script imports. An ordinary `pytest -q` runs the
  test code an agent wrote with no judge.
- **Nothing undoes a delete or a send.** A delete of the whole folder (`rm -rf *`) is the judge's decision too.
- **It does not look at the own tools of a CLI run Native.**

[All its known gaps](permissions-judge.md#the-judge-is-not-a-wall) ·
[Known limits](../reference/known-limits.md#commands)

To have it look more often, choose a **Judge model** on a provider your agents do not use, and give a second model on
another provider the Fast tier. The second is asked only when the first has no room: after a late, failed or unreadable
answer the command still runs ([which model it asks](permissions-judge.md#which-model)).

## How do I stop it { #how-do-i-stop-it }

| To stop … | Do this |
|---|---|
| the answer being written | **Stop** on the answer. Agents working in the background go on |
| one agent | its own **Stop**, in **At work in this chat** or its window |
| everything, in every chat | **Stop everything**. Nothing starts by itself until you press **Resume**; what you send still starts. A stopped answer goes on only when you send a message. Previews of the Orchestrator's keep running; a long command Codex or agy had KOLONİ run is stopped |
| one command | **Stop** on its row while it runs. For a CLI's own command this ends that CLI's answer |
| an agent using your computer | **Stop** on the bar at the top of the screen, or **Ctrl+Shift+F9** |
| a chat's Full access | choose **Full auto** in its level's menu. While an agent works with a CLI's own tools the level cannot be changed: stop the answer first |
| web access, or one MCP server | switch it off on the Tools page. A script that reaches the internet is not seen, and a Native Codex at Full auto is only told |

Stopping does not take back what was done. A changed file has **Revert** on its row, and work that was merged is one
commit you can revert. A send, a push or a delete of a file git does not hold stays done.

<a id="a-turn-you-stopped"></a>The words of a message whose answer you stopped still count as a "don't". They can no
longer ask for a push: say it again in a new message. For another command the judge still reads them like any words of
yours, so its **fine** may rest on them ([details](permissions-judge.md#a-turn-you-stopped)).

## Pushes { #two-keys-for-a-push }

<a id="a-push-of-your-feature-branch"></a>At Full auto a `git push` KOLONİ can read, and a pull request made with
its git tool, goes only if **your own words in this chat ask for this very push**. The judge model is asked that one question, also with the judge's switch off.

!!! warning "Not every push is seen as a push"
    A push inside a script, by an alias kept in your git settings or in an encoded line, and a `gh pr create` typed as a
    command, do not get this question. Only the judge looks at them, and with the judge off they run. `npm run <script>`
    is not even judged, unless an agent wrote its `package.json`.

- “Push it” covers an ordinary push of the branch you work on. That includes a plain push to `origin` if you
  started on `main` or `master` and it is [the only branch](permissions-judge.md#what-needs-its-name).
- Name what is special: "push it **to main**", "**force** push feature/x", "push the **tag** v1.2", "**delete**
  feature/x on origin", "push it to **upstream**", "push it, **.env included**".
- If you did not ask for it, it does not go. The answer ends with a line such as "Not pushed: feature/login → origin -
  …". Ask for it in a new message.
- If the judge could not look, an ordinary push of the open branch or a pull request goes on the Orchestrator's own reading.
  A force push, a push to main, a tag, a delete, another remote or another branch does not.
- A push made with KOLONİ's git tool, or a `git push` KOLONİ reads, is looked through first for secrets KOLONİ knows.

**A CLI run Native pushes with its own `git push`.** Its own check decides; this question and the look for secrets are not
part of that. [How a push is decided](permissions-judge.md#two-keys-for-a-push)

## Full access { #full-access }

Full access is like a Claude Code session that skips its permissions. Nothing looks at what the chat's agents do before
they do it: no judge, no push question, no card for a CLI's own tools. A step the judge would have looked at says "not
judged: Full access" on its row. KOLONİ's file tools then also open secret files, key folders and saved logins.

**Turning it on.** Choose it in the level's menu. The first time in a browser KOLONİ asks once. The level then stands
in the warning's colour, and the chat's row in Chats says "Full access".

**When it applies.** Only for an answer you start: your message, **Send again**, a plan you approve. These go at Full
auto, judged, also in a Full access chat:

- an answer an agent's report wakes, and an agent that works on after its answer ended,
- the rest of an answer once its Orchestrator went on without you,
- **Change** from Decided for you, and a To-do task's own work.

**Where it is not offered.** While KOLONİ runs as administrator (Windows) or root (Linux, macOS): start it as your own user.

**What is still kept:**

- [what never runs](#what-never-runs), and a command that takes KOLONİ's runtime folder itself whole,
- your switches and limits: web access and tools you turned off, a role's tools and models, token limits, the budget,
- the web tools' own limits: no private or local address, no port of KOLONİ or of a model server,
- a push through KOLONİ's git tool with a secret KOLONİ knows in it is stopped,
- what is yours to answer: the Orchestrator's question, a plan, a secret, finished work on its card.

One gap to know: a command that takes a folder **around** KOLONİ's runtime folder (`cp -r ~ backup`) takes KOLONİ's data
with it, and at Full access nothing stops it.

??? note "New chats of one provider at Full access"
    On the Models page a saved provider that runs **Native** has **New chats start at**: **Same as Settings**, **Full
    auto** or **Full access**. It is read once, when you open a chat from the page on that provider's model. After that
    the chat's own menu is the only switch. Changing the chat's model does not change its level, and agents on other
    providers in the chat follow the chat's level. A level picked for a provider that no longer runs Native is kept, and
    counts again on Native.

[What Full access opens and what it keeps, in full](permissions-reference.md#full-access)

## A CLI run Native: its own check { #claude-codes-own-check }

<a id="codexs-own-check"></a><a id="copilots-own-check"></a><a id="agys-own-check"></a>**Native** means that the agent works with the CLI's own tools. At Full auto the CLI's own check looks at them. KOLONİ's
judge does not, and no card asks you. Each is a check by a model, not a wall.

| CLI | Who looks at Full auto | Does KOLONİ hold its own limits? |
|---|---|---|
| [Claude Code](permissions-reference.md#claude-codes-own-check) | Its auto mode | Yes, before each tool |
| [Codex](permissions-reference.md#codexs-own-check) | Nobody inside its sandbox. Its own review looks at what asks to leave it | **No. It is told them, and KOLONİ sees a step after it ran.** On Windows its older sandbox does not close the internet |
| [GitHub Copilot](permissions-reference.md#copilots-own-check) | Its own check, at each step. No sandbox | Yes, before each step. If a step runs without KOLONİ being asked, the run is stopped after it |
| [agy](permissions-reference.md#agys-own-check) (experimental) | Its sandbox for commands; its own check for what asks to leave it. Its file tools are outside the sandbox | Yes, before each tool |

- **What its check refuses** does not run, and the row says "Not run: refused by …". Ask again in your own words and name
  the step. There is no Allow button.
- **At Full access** nobody looks. KOLONİ's own limits stay for Claude Code, Copilot and agy. Codex is held only in what it
  asks KOLONİ about: most commands and patches, but not every plain read.
- **Its own `git push`** is not put to the [push question](#two-keys-for-a-push).
- **KOLONİ's own tools** beside the CLI's (opening agents, the browser, the To-do list) keep KOLONİ's rules and judge.
- **A server that stays on** (`start_server`), and a long command of Codex's or agy's (`start_command`), is KOLONİ's, not the CLI's. It runs outside the CLI's sandbox and its own
  check, and KOLONİ looks at its command as at any of its own ([Preview](chat-and-canvas.md#preview)).

To have KOLONİ's judge look instead: on the Models page open the provider, **Connection**, set **How it runs** to **One
session per agent, with KOLONİ's tools** and save ([the ways side by side](../models/setup-cli.md#how-it-runs)).

## Sub-agents { #sub-agents }

- **Where they write.** In a git project a sub-agent works on a branch and in a folder of its own
  ([Working copies](workspace.md#working-copies)). Where git can hold no branch (no git, no commit yet, a detached
  HEAD, a very large project), or making the branch failed, it works in the project itself, and nothing waits on a card.
- **Its commands** are judged like any others, or go by the CLI's own check where it runs Native. If one
  reaches outside its copy, the judge is told so. The judge can still let it.
- **Its finished work** waits on a card. You press **Put it in**, or the Orchestrator takes it in when it finds it ready.
  Say "I'll look first" and it should wait: that is the Orchestrator's reading, not a lock.
- **Only your click takes in** a clash with your own change, a file that holds a secret KOLONİ knows, and most files that
  steer agents ([which](permissions-reference.md#sub-agents)).
- **Nothing asks before a sub-agent opens.** The Orchestrator chooses the role and one of the models the role allows.
  Its window says under **Details** who picked the model and whether it is paid per token.

You set the limits in Settings › Limits and money: **Sub-agents per request** (no limit at first), **Sub-agent
levels**, **Tokens one message's work may take** (none at first), and a provider's day or month limit. At first
only the levels are set, and then only each agent's time limits hold a chain of answers
([how each one counts](permissions-reference.md#what-limits-sub-agents)).

## Plan first { #plan-first }

With **Plan first** on, each new message first gets a plan. What you write while agents carry out a plan you approved goes
[into that work](talk-while-agents-work.md#into-the-work) instead, with no new plan. While it plans, an agent can only read, search and ask you.
The work you approve runs at the chat's level. The plan's words are the model's, not yours: a push or a pull request it
mentions still needs your own word ([After you approve](plan-first.md#after-you-approve)).

With **Spec and plan** the questions come first, and until the design is on its card only the Orchestrator's instructions hold it
back. From then on nothing changes before your click either ([Spec and plan](plan-first.md#spec-and-plan)).

## While you are away { #while-you-are-away }

Nothing changes when you leave. Agents that work on, and the answers their reports wake, are held by the same limits and
the same judge. In a Full access chat they go at Full auto ([Leaving work running](../automation/overnight.md)).

## The rules in detail { #the-rules-in-detail }

Each of these has its full text on a page of its own.

### What KOLONİ tells the judge { #what-the-judge-decides-in-place-of-the-list }

Before the judge is asked, KOLONİ reads the line itself and tells the judge what it found: a path outside the project, a
file named like a secret, a program the agent did not start, a line it could not read. A line with such a fact is judged
even where it would otherwise run unjudged. [The whole list](permissions-reference.md#what-koloni-tells-the-judge)

### KOLONİ's folders in `.koloni/` { #the-folders-koloni }

`worktrees/`, `copies/` and `browser/` are KOLONİ's own: an agent may look, but not change them, and the browser's
profile is not opened. The rest (`rules.md`, `specs/`, `plans/`, `knowledge/`) is open like any file of the project.
[More](permissions-reference.md#the-folders-koloni)

### Files outside the ordinary { #a-file-step-outside-the-ordinary }

KOLONİ's file tools go to the judge for a change outside the project, a secret file, a file that steers later work, and a
folder you added for reading only. Of a step on a secret file the judge is shown no
text, only its length. A command that writes one (`echo … > .env`) it sees as written.
[More](permissions-reference.md#a-file-step-outside-the-ordinary)

### Reads outside the project { #a-read-outside-the-project }

A read outside the project and the folders you added is judged, told what kind of place it is. **If you type a file's
full path in a message, its folder is open to read for the rest of the chat**, with no judge. Key folders, browser
profiles, saved logins and secret files outside the project are never opened by a file tool at Full auto.
[More](permissions-reference.md#a-read-outside-the-project)

### Sending, MCP tools, sites and skills { #a-web-send-an-mcp-call-a-sites-page-a-skill }

A web request that sends data, an MCP call, a form, a sign-in, a payment or a new skill is judged. A send that went out
cannot be undone. If you want none at all, switch the tool or the server off on the Tools page.
[More](permissions-reference.md#a-web-send-an-mcp-call-a-sites-page-a-skill)

### A step on your computer { #a-step-on-your-computer }

On Windows and on a Mac an agent may use the programs open on your computer. It uses the program being built freely; about any other,
your browser or mail program though a command started it, the judge is asked. KOLONİ's own page, password managers and the system's own prompts are refused in code at both levels.
[Your computer](../tools/computer.md#what-an-agent-may-do)

### How a command is read { #how-a-command-is-read }

KOLONİ reads the line the way its shell will run it and looks at every command in it. What it cannot read, it tells the
judge. [More](permissions-reference.md#how-a-command-is-read)

### What you write while the judge reads { #what-you-write-while-the-judge-reads }

If you write a message while the judge is reading, its **fine** does not count: it is asked again with your new words.
[More](permissions-judge.md#what-you-write-while-the-judge-reads)

### Known limits on Windows { #known-limits }

A program named bare (`node`) is looked for on PATH only, never first in the folder it runs in. A batch file that calls
its neighbour must say `.\helper.cmd`. [More](permissions-reference.md#known-limits)

### Gone since 0.2.1 { #what-a-rule-never-covers }

<a id="disposable-deletes"></a><a id="check-what-i-said-first"></a><a id="a-push-a-pull-request-or-a-merge-you-asked-for"></a>The
command card with **Run once** and **Always run**, the level **Auto-edit files**, **Agents may delete what is disposable
without asking** and the box that let a line of yours stand in for a card are gone, and so are the rules kept from them.
Every delete goes to the judge, and so does the merge of a pull request (`gh pr merge`)
([upgrade notes](../reference/upgrade-notes.md#021)).
