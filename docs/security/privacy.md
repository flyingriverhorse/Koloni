# Data and privacy

What KOLONİ keeps on your computer, what leaves it and to whom, and how to delete it. KOLONİ runs on your computer and
sends no telemetry. It listens on `127.0.0.1` only. In Docker that holds only while you publish its port as
[`-p 127.0.0.1:8790:8790`](../getting-started/install.md#docker): without `127.0.0.1:` your network reaches it.

## What leaves your machine

Each of these happens when you set it up, ask for it, or an agent does it as part of its work. Some of the downloads
further down also start by themselves: the model catalogue, and what is left of a Claude Code, Codex, agy or Copilot plan.

| What leaves | To whom | When |
|---|---|---|
| Your messages, and what the agents read, write and run for them | The model providers you added; a CLI talks to its own vendor | At each step of an agent |
| A command or step to check, with some of what led to it | The provider of Full auto's judge. If that one has no room, up to two other providers with a **Fast** model | When a step [goes to the judge](../use/permissions.md#full-autos-judge) |
| The Orchestrator's summary, question and last steps, with the secrets KOLONİ knows hidden | The provider of the **Advisor model** | When the Orchestrator asks for advice |
| Pictures of a window, and the words read in it (Windows, Mac) | The provider of the model of the agent that looks | When an agent uses [your computer](../tools/computer.md). KOLONİ says so once, the first time |
| Search words | Your SearXNG if you set one; else a CLI's search or DuckDuckGo, in the order you set; last the Anthropic API | When an agent searches the web |
| Web requests | The site. A page read for a question (**Read pages**) also goes, with the question, to the vendor of the CLI that reads it | When an agent opens a page or calls an address |
| The agents' browser | The site | When an agent opens a public page |
| Pushes and pull requests | Your git host | On your click, or where [your words ask for it](../use/permissions.md#two-keys-for-a-push) |
| Issues, reviews, and the state of checks, read with your own `gh` | GitHub | When you or an agent asks for one; while KOLONİ watches a pull request's or a commit's [checks](../tools/built-in.md#waiting-for-githubs-checks), every 30 seconds |
| What agents' commands and MCP servers send | Anyone they reach | They run with your own rights: Full auto's judge looks at the call, not at what the program then does |

**The downloads KOLONİ makes itself:**

| What | From | When |
|---|---|---|
| The speech models (0.7 GB) | GitHub | You press **Download** for [Voice](../use/voice.md) |
| The graphics card's part for Voice (0.6 GB): its library, and its model | The library from KOLONİ's own release `card-1` on GitHub, the model from Hugging Face | You press its **Download** |
| The model catalogue | models.dev | You press **Update catalogue**; and at a start once your copy is a week old, unless **Keep the catalogue fresh** is off or `KOLONI_CATALOGUE_REFRESH=0` |
| Skills | GitHub | You read or add one |
| The check of an MCP package: its name | npm or PyPI, and osv.dev for known malware | You ask for it |
| **Research my models**: the names of your models | Your SearXNG if you set one, DuckDuckGo, or the search of the CLI whose plan pays; then the pages found, and what they say to that CLI | You press it |
| Knowledge: pages, research searches, a repository | The sites, GitHub | You press **Learn**, or ask for it in a chat |
| What is left of a plan or a balance | The provider | You press **Check now** or **Read now**. Claude Code, Codex, agy and Copilot are also asked while a page shows their plan, at most every ten minutes, before an agent opens on a plan last read longer ago than that, and when one refuses a model for its limit |

**Your voice stays here.** What you say is written down on this computer, and answers are read aloud on it. No sound goes
to a speech service, and KOLONİ keeps none. The written words are a message like any other: they go to the model
provider.

## Where your data is

Most of what KOLONİ keeps is in its `runtime/` folder, or where `KOLONI_RUNTIME_ROOT` says: the database
(`data/koloni.db`), its backups, the log, your attachments, and the sessions of CLIs with a sign-in of KOLONİ's own.

**Each project's own `.koloni/` folder holds more:**

- `browser/`: the agents' browser. The cookies and logins of the sites an agent used go when its browser closes. If KOLONİ
  was ended by force, they stay until an agent next opens a browser in that project. KOLONİ keeps screenshots for a
  week, or longer while an answer in the same chat names them.
- `images/`: copies of the pictures agents looked at, those of your windows too, kept a week. Old screenshots and pictures
  are deleted only as a browser opens or a new picture comes: in a project you no longer use they stay.
- the agents' worktrees and copies, what they tried (`tries/`), and the project's rules, plans and Knowledge.

[Folder layout](../reference/folders.md) lists each folder, those outside `runtime/` too.

!!! warning "Keep `runtime/` private"
    API keys are kept in **plain text** in the database, its backups and `before-restore/`, and in `local-server.json` if
    you gave the **Server** tab one. The key to KOLONİ's page is in `page/koloni.key`. KOLONİ never sends them back to the browser, and hides them in logs and in command
    output. An export leaves them out unless you tick them in, but **a key that was ever written in a chat, an attached
    file, an agent's output or a command is in the export either way**.

### Your own CLI history

**Sign-in: My own** is the default for Claude Code and Codex. KOLONİ's chats are then in your own history: what you write
to an agent, what it reads and what it answers is kept in your `~/.claude` or `~/.codex`, and `claude --resume` or
`codex resume` can show it. KOLONİ never deletes anything there, so deleting a chat in KOLONİ leaves its sessions:
delete them in Claude Code or Codex.

With **Sign-in: Its own for KOLONİ** the sessions are in `runtime/cli-homes/` and go with the chat. GitHub Copilot never
uses your own `~/.copilot`: its sessions are always there too.

## Deleting

| What | What goes, and what stays |
|---|---|
| **A chat** (archive it first, then delete it from the archive) | Its messages, its agents' work, its usage and its CLI sessions in `runtime/` go. Sessions on your own sign-in stay. "This cannot be undone in KOLONİ." |
| **A project** (on its [Project page](../use/project-page.md#delete-project), by typing its name) | Its chats, memory, knowledge, To-do and usage go, with the files KOLONİ kept of its chats. Its folder, its git and its `.koloni/` stay, with pictures and what else is in it: delete `.koloni/browser/` and `.koloni/images/` yourself. |
| **A provider** | Its sign-in folder in `runtime/cli-homes/` goes with it: the login and the sessions. |
| **Roles, skills, MCP servers, knowledge, To-do tasks** | Each on its own page. |
| **A sentence in memory** (yours or an agent's) | It is hidden from agents and kept in **History**: memory is never deleted from the page. |
| **Old live updates** | At each start KOLONİ deletes the events older than 30 days that it sent to the page, tool calls with their results among them. The chats stay, and so do warnings of text that tried to give orders. |

In the database's backups, deleted data stays until newer backups replace them. A copy in `before-restore/` stays until
you delete it.

To remove everything, stop KOLONİ and delete `runtime/`, the `.koloni/` folder of **each project** you opened, and
KOLONİ's other folders [outside `runtime/`](../reference/folders.md#outside-runtime). Before you delete a `.koloni/`, look
for work you want in `worktrees/` and `copies/`, and for rules, plans and Knowledge of yours.
