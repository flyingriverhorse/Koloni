# Data and privacy

KOLONİ runs on your machine and listens on `127.0.0.1` only. It sends no telemetry.

## Where your data is

Everything KOLONİ keeps is under `runtime/` in its folder, or under `KOLONI_RUNTIME_ROOT` if you set it:

| Where | What |
|---|---|
| `data/koloni.db` | The database: chats, agents, providers, memory, usage, settings. |
| `data/backups/` | Copies of the database made before upgrades (the last five) and at the first start of a day (the last three). |
| `logs/koloni.log` | KOLONİ's log. It rotates at 10 MB and keeps five old files. |
| `attachments/`, `skills/` | Files you attached, and KOLONİ's copies of skills. |
| `copies/` | Sub-agents' working copies. |
| `cli-homes/<provider id>/` | The sign-in folder of a Claude Code or Codex provider set to **Sign-in: Its own for KOLONİ**: its login and its settings. Claude Code, run **Native** or as **One session per agent**, keeps its sessions there (each one's `projects/…/<session>.jsonl` and `file-history/<session>`), for a topic's next answer to go on in ([Topics](../memory.md#topics)). A session no answer will go on in is removed; the last one of each topic stays until its chat is deleted (one run as One session per agent goes as Copilot's, next row). Codex, run either way, keeps its threads there too (each one's `sessions/…/rollout-…-<thread>.jsonl`, Codex's own record of it): one no answer will go on in is removed - when an answer starts a new thread instead, when its answer failed or was stopped, when an answer to your message starts in another topic, with its chat or project, and at KOLONİ's start for one no agent goes on in. Codex's own index of its threads in that folder is not read or cleared. |
| `cli-homes/copilot-sessions/<id>/` | The home (`COPILOT_HOME`) of a GitHub Copilot session, run **Native** or as **One session per agent**, one folder per session: Copilot's own record of it (`session-state/`), kept for the topic's next answer to go on in ([Topics](../memory.md#topics)). Removed when an answer starts a new session instead, when an answer to your message starts in another topic (**New topic**, or back in an older one), with its chat or project, and at KOLONİ's start for one no agent goes on in (left by an answer KOLONİ was closed in). An agent's command that reaches it never runs, as one that reaches any of KOLONİ's own data ([What never runs](../use/permissions.md#what-never-runs)). |
| `cli-homes/claude-sessions/<id>/` | The empty folder a Claude Code session run as **One session per agent** is started in, one per session: Claude Code finds a session only from the folder it began in. Its transcript is in the provider's sign-in folder (above), and both are removed when Copilot's is (the row above). On your own sign-in the transcript is in your `~/.claude`: it stays, and only this folder is removed. KOLONİ writes nothing in it: each run's settings, pictures and the key to its tools are in the system's temp folder, removed when the run ends. |
| `server-homes/` | Empty homes for Claude Code or Codex run on your own model server, so that none of your own sign-in or settings is used. They are not removed. |
| `agy-home/` | agy's home for one run, removed after it and at each start. |
| `voice/` | What you downloaded for [Talk](../use/voice.md): the speech models and the graphics card's library, and `writer`, your choice at **Written down by**. No sound and no word you said. Not in a backup. |

Working copies of a project with no git, and every branch's worktree, are in the project's own
`.koloni/` ([where](../use/workspace.md#where-copies-and-worktrees-are)). If `runtime/` is inside a git
repository, the other working copies go to `%LOCALAPPDATA%\KOLONI\copies` on
Windows, or `~/.local/share/KOLONI/copies` elsewhere. MCP servers start in KOLONİ's own folder in your
cache (`%LOCALAPPDATA%\KOLONI\mcp` on Windows).

**With Sign-in: My own, KOLONİ's chats are in your own Claude Code or Codex history.** That is the default. What you
write to an agent there, and what it reads and answers, is kept by Claude Code in your `~/.claude` and by Codex in your
`~/.codex`, outside `runtime/`, and `claude --resume` or `codex resume` can show it. KOLONİ never deletes, moves or
clears anything in those two folders, so deleting a chat in KOLONİ leaves its sessions there: delete them in Claude Code
or Codex. The key to KOLONİ's tools is not among it: it is in the system's temp folder, removed when the run ends. With
**Sign-in: Its own for KOLONİ** these sessions are under `cli-homes/` instead, and go with the chat.

GitHub Copilot never uses your own `~/.copilot`. A new session starts in an empty home
of its own under `cli-homes/copilot-sessions/` (above), kept while its topic goes on. In a discussion, and for a
question KOLONİ asks it once, its home is an empty `home` in a
`koloni-cli-…` folder in the system's temp folder (`koloni-limits-…`
for KOLONİ's own short questions: its version, what is left of your plan), removed when its run ends. On
GitHub's plan it signs in with the token you gave the provider, or else your own `gh` login.

KOLONİ's own files in a project are under `.koloni/`: rules, Knowledge, the agents' worktrees and copies, and its
browser's files ([which](../reference/formats.md#the-folders-koloni)).

**API keys are kept in plain text** in the database and its backups. They are never sent back to the
browser, and they are hidden in logs and in command output. Keep `runtime/` private.

## What leaves your machine

Only these, and each only when you set it up or an agent is allowed to:

1. **Model providers**: your messages and the agents' work go to the providers you add. CLIs talk to
   their own vendors. The Orchestrator's `ask_advisor` sends its summary, its question and its
   last steps in the answer, masked, to the **Advisor model** - by default a provider other than the Orchestrator's.
2. **Web searches**: to your own SearXNG if you set one, then a CLI's search and DuckDuckGo, in the
   order you set (a CLI first unless you chose otherwise), and last the Anthropic API with a provider's
   key.
3. **Web requests** agents make, to public addresses: a plain GET runs unasked at Full auto, one that sends data goes to
   Full auto's judge first, with no card ([how](../use/permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill)). A page an agent reads for a
   question (**Read pages**) is such a request: its address and the question also go to the CLI that reads
   it (Claude Code's or Codex's vendor), unless the address holds what looks like a secret - then KOLONİ
   fetches the page itself.
4. **The agents' browser**: previews on this machine, and public sites - one you marked **Ask first** goes to Full auto's
   judge first.
5. **The voice models' download**: from GitHub, and for the graphics card from Hugging Face too, when you press
   **Download**. After that speech is written down and
   read aloud on this computer: no sound and no word of it goes to a speech service, and KOLONİ keeps no
   sound ([Voice](../use/voice.md)).
6. **The model catalogue** (models.dev): when you press **Update catalogue**, and at a start once your
   copy is a week old, unless **Keep the catalogue fresh** is off or `KOLONI_CATALOGUE_REFRESH=0`.
7. **Skills from GitHub**, when you read or add one.
8. **Checking an MCP package**: its name to npm or PyPI, and to osv.dev for known malware, when you
   ask.
9. **Knowledge**: the pages a topic learns from, its research searches, and a repository cloned
   from GitHub when you press **Learn**.
10. **Pushes and pull requests**: on your own click, or where your words in the chat ask for it
    ([one key](../use/permissions.md#two-keys-for-a-push)); and
    reading one's reviews and checks with your own `gh` when the Orchestrator calls its `git` tool's
    `pr_comments`.
11. **Plan and balance checks**: when you press **Check now** or **Read now**.
12. **What agents' commands and MCP servers reach.** Both run with your own rights: Full
    auto's judge looks at a call, not at what the program then does.
13. **Your computer's windows** (Windows, Mac, 0.2.2): the pictures an agent takes of them and what it reads in them go to the
    provider of the model it uses. KOLONİ says so once, the first time ([Your computer](../tools/computer.md)).

## Deleting

- **Chats**: archive them first, then delete them from the archive. "This cannot be undone in KOLONİ."
  Their messages, their agents' work and their usage go too, and the Claude Code sessions their agents
  kept under `cli-homes/` (each one's transcript and file history; anything else Claude Code keeps of a
  session stays), their Codex threads' records there, and their Copilot sessions' homes under
  `cli-homes/copilot-sessions/`, whole, as are Claude Code's folders under `cli-homes/claude-sessions/`.
  Sessions on your own sign-in stay in your `~/.claude` or `~/.codex` (above).
- **Providers, roles, skills, MCP servers, knowledge** and **To-do tasks** can
  each be deleted on their page. A provider's sign-in folder under `cli-homes/` goes with it, its login
  and kept sessions with it.
- **Memory** is never deleted from the page: removing a fact hides it from agents and keeps it in
  History.
- **A project** is deleted on its [Project page](../use/project-page.md#delete-project), once you type its name: its chats, memory,
  knowledge, To-do tasks and usage go, with the files KOLONİ kept of its chats under `runtime/`
  (attachments, CLI sessions), as a chat's delete takes them. Its folder, its git and its `.koloni/` stay.
- **Old live updates** go by themselves: at each start, KOLONİ deletes the events older than 30 days that
  it sent to the page, each tool call with its arguments and result among them. Chats, messages and the
  agents' work are kept apart and stay. **Text tried to give orders** warnings are kept.

To remove everything, stop KOLONİ and delete its `runtime/` folder, and KOLONİ's folders named above
(`KOLONI` under `%LOCALAPPDATA%` or your cache), if they were used.
