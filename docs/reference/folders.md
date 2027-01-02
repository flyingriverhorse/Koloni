# Folder layout

Where KOLONİ keeps its files, so that you can back them up, look into them or delete them.

## KOLONİ's own data: `runtime/`

It is in KOLONİ's folder; [installed in two lines](../getting-started/install.md#in-two-lines), it is
`%LOCALAPPDATA%\KOLONI\runtime` on Windows and `~/.local/share/KOLONI/runtime` elsewhere. `KOLONI_RUNTIME_ROOT` puts it
anywhere else. Git ignores it. Keep it private: the database holds
your API keys in plain text, and `page/` the key to KOLONİ's page.

| Path | What it holds |
|---|---|
| `data/koloni.db` | The database: chats, agents, providers and their keys, memory, usage, settings. |
| `data/models.md` | What the web says of your models, from **Research my models**, and what you wrote in it ([more](../models/providers.md#research)). |
| `data/models-before.md` | That file as it was before the last research, for its **Undo**. |
| `data/backups/` | Copies of the database: before an upgrade and by the update script (the last five), and at the first start of a day (`daily-…`, the last three). |
| `logs/koloni.log` | The log. It rotates at 10 MB and keeps five old files. |
| `attachments/` | Files you attached to messages, per chat, and the files an attached one replaced in your project, until you revert the change. |
| `skills/` | KOLONİ's copies of skills. |
| `copies/` | Sub-agents' working copies ([below](#outside-runtime)). |
| `cli-homes/` | The CLIs' sign-ins and sessions that are KOLONİ's own ([below](#the-clis-sessions)). |
| `server-homes/` | Empty settings folders for Claude Code and Codex on a model server of your own, with none of your sign-in. They are not removed. |
| `agy-home/` | agy's home for one run that keeps no session, removed after it and at each start. |
| `voice/` | What you downloaded for [Voice](../use/voice.md): the speech models, the graphics card's part, and your choice at **Written down by**. No sound, and no word you said. |
| `models_dev.json` | The model catalogue, once updated. |
| `local-server.json` | The **Server** tab's settings, with the server's key if you gave it one. |
| `page/koloni.key` | The key in KOLONİ's link ([what it is](../security/model.md#the-page-key)). Deleted, KOLONİ makes a new one at its next start. |
| `before-restore/` | Your data as it was before a restore. KOLONİ never removes it. |

### The CLIs' sessions

A session is a CLI's own record of a conversation: what you wrote, what the agent read and answered. A topic's next answer
goes on in it ([Topics](../memory.md#topics)).

| In `cli-homes/` | What it is |
|---|---|
| `<provider id>/` | The sign-in folder of a Claude Code or Codex provider set to **Sign-in: Its own for KOLONİ**, with its login, its settings and its sessions. It goes with the provider. |
| `copilot-sessions/<id>/` | The home of one GitHub Copilot session. |
| `agy-sessions/<id>/` | The home of one agy session. Between two answers it holds agy's conversation: its messages, its notes and pictures, its list of conversations and an installation number. KOLONİ's keys and settings are written anew for each run. |
| `claude-sessions/<id>/` | The empty folder in which Claude Code, run as **One session per agent**, is started. Claude Code finds a session only from the folder it began in. |

KOLONİ removes a session once no answer will go on in it: when an answer starts a new one instead, when another topic
starts, when its chat or project is deleted, and at KOLONİ's next start for one that was left over. With a native Claude
Code, the last session of each topic stays until its chat is deleted. In Claude Code's and Codex's own folders for KOLONİ, only
the sessions go: anything else they keep there stays.

With **Sign-in: My own** the sessions are not here but in your own `~/.claude` or `~/.codex`, and KOLONİ never removes them
there ([Data and privacy](../security/privacy.md#your-own-cli-history)).

## Outside `runtime/`

- **An agent's worktree** is in the project's own `.koloni/worktrees/`. In a project with no git its copy is in
  `.koloni/copies/` ([where](../use/workspace.md#where-copies-and-worktrees-are)).
- **The agents' browser and the pictures they looked at**, those of your windows too, are in the project's
  `.koloni/browser/` and `.koloni/images/`. Deleting the project in KOLONİ leaves both: delete them yourself
  ([how long they stay](../security/privacy.md#where-your-data-is)).
- **Other working copies**, where `runtime/` is inside a git repository (as in KOLONİ's own folder):
  `%LOCALAPPDATA%\KOLONI\copies` on Windows, `~/.local/share/KOLONI/copies` elsewhere.
- **MCP servers** start in `%LOCALAPPDATA%\KOLONI\mcp` on Windows, `~/Library/Caches/KOLONI/mcp` on macOS,
  `~/.cache/KOLONI/mcp` on Linux.
- **The system's temp folder** holds a CLI run's settings, pictures and the key to KOLONİ's tools (`koloni-cli-…`), and
  what KOLONİ's own short questions to a CLI need (`koloni-limits-…`). The temporary files of a Codex that may not
  write in the project are there too (`koloni_reads_…`). They are removed when the run ends.
- **GitHub Copilot CLI** never uses your own `~/.copilot`. On GitHub's plan it signs in with the token you gave the
  provider, else with your own `gh` login.

## In your project

KOLONİ's own files are under `.koloni/` ([what is in it](formats.md#the-folders-koloni)). Where KOLONİ makes
the folder a git repository, it puts the line `.koloni/` into your `.gitignore`. It never changes that file otherwise.

## What an export holds

**Export everything** holds the database, `skills/`, `attachments/`, `models_dev.json`, `models.md` and `local-server.json`; the keys
KOLONİ stores in its settings only if you tick them in. A key ever written in a chat, an attached file, an agent's output
or a command is in it either way. It does not hold your projects and their `.koloni/`, working copies, logs, CLI sign-ins,
`voice/`, the page's key or the database's backups. See [Backup and update](../backup-and-update.md).
