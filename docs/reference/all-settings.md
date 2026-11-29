# Every setting

Where each setting is. Follow the links for what each does.

## Settings › This chat

**Teams** and **Folders** (each set in its own panel), **Page scripts**, and, in a chat with no
folder, **Runs without asking**. The same rows are in the sheet **Chat settings** opens, under the
message box. See [Settings](../settings.md#this-chat).

The sections before 0.1.10, and where they are now (Ctrl+K finds them by either name):

| Before | Now |
|---|---|
| Agents · Slash commands | How agents work (The app's since 0.1.11) |
| New chats start with | the Project page (0.1.11; How agents work in 0.1.10) |
| Asking and away · Commands and secrets | When you're asked (The app's since 0.1.11; where commands run and the secret variables they see: the Project page) |
| Runs without asking | the Project page (0.1.11; When you're asked in 0.1.10) |
| Checks and git | When the work is done (The app's since 0.1.11) |
| This folder | the Project page (0.1.11) |

## The Project page

The open chat's project's own page (0.1.11), in Settings' frame. See [The Project page](../use/project-page.md).

| Section | Settings |
|---|---|
| **Commands** | This machine / Docker container · Image · Allow network access · Secret variables commands may see |
| **Tests and git** | Project map · Named by the Orchestrator · Measure command · How a team's finished branch reaches yours |
| **New chats here start with** | New chats' teams · Other folders |
| **Memory** | Also look in the memory of |
| **Runs without asking** | Sites agents open · Commands and requests, by chat |
| **Limits** | Continue gives this many more steps |

The project map has a test command for each part; **Named by the Orchestrator** has **Forget it**. Below them, **This folder's
rules** (`.koloni/rules.md`, read only) and **Delete project…**; at the top, when the folder's `.koloni/settings.json`
asks for something else, **Use them** / **Not now**.

## Settings › The app

The same in every project and chat (0.1.11: every section but Agents, Voice and Your data was This project's until
then; Settings › This project is gone):

| Section | Settings |
|---|---|
| **How agents work** | Who changes the files · Suggest follow-up tasks after each turn · Follow-up tasks from · Name · What it does · Text it puts in the box · Hand it to a role · In every project |
| **When you're asked** | Full auto's judge · When the judge finds a command risky · It also lets a delete or a push run when a line you saved names it · When you're away · Opening a sub-agent · Agents may delete what is disposable without asking · Longest command (minutes) · Hide secret files from commands · Planted test key (canary) |
| **When the work is done** | After a change · Fix rounds · Then a stronger model · Save each sub-agent's work as a git commit · Check by kind of work |
| **Limits and money** | Monthly budget · Stop the work on a message over this many tokens · At most this many agents at work · Agents at the same time · Sub-agent levels · Sub-agents per request · A discussion's tokens, at most |
| **Memory and web** | Note what the work found, by itself · Search address (SearXNG) · Otherwise search with · Let agy search too |
| **Notifications** | Show a desktop notification · Send the day's summary at |

Under **More**, closed until you open it: in How agents work, your slash commands (**Name** and the rest; where the open
chat has a folder); in When you're asked, **Agents may delete what is disposable without asking**, **Longest command
(minutes)**, **Hide secret files from commands** and **Planted test key (canary)**; in When the work is done, **Check
by kind of work**; in Limits and money (**More limits**), all but **Monthly budget** and **Stop the work on a message
over this many tokens**. The monthly budget and the agents at work count all of KOLONİ: every project and every chat with
no folder together.

**Agents**: **Answer in**, **Steps an agent may take**, **Stuck after this many minutes with no progress**,
**An unattended turn runs at most (hours)**, **Summarise a long context at (%)**, **Knowledge
reads at most**, **KOLONİ's test runs at once**, **Test processes per run**, **Show experimental
features**, **Judge model**, **Advisor model** and **New preferences from your words** (Agents; the step limit, the two unattended limits, knowledge's and the test runs' under
**More limits**),
**Voice** (this browser's), and **Your data** (Export, Restore, kept working copies, Always blocked). See
[Settings](../settings.md#the-app).

## Next to the message box

On the line over the box: the model button (**Provider**, **Model name**, **Thinking**, on GitHub
Copilot's `auto` and `fusion` **Routing**, **Orchestrator model: automatic**) and **☾ Away** (a chat with
a folder). Under the message: **Attach**, the permission level (its menu holds **Full auto's judge**,
**Plan first** and **Test and review changes**), **Auto-read**, **Dictate** and **Send**. Under the box: **Workspace**, **New
topic**, **Chat settings** (this chat's sheet) and **More** (**Compare…**). See
[Chat and canvas](../use/chat-and-canvas.md).

## Models page

- Each provider: on / off; tabs **Models** (each model's Tier, Agents may use, On, note; on GitHub Copilot
  CLI also Context, and Routing on `auto` and `fusion`), **Connection**,
  **Limits**, and **Server** for a model server on this machine. See [Providers](../models/providers.md).
- The page: **Update catalogue**, **Keep the catalogue fresh**, **Fill tiers**, the tier lists.

## Other pages

| Page | Settings |
|---|---|
| **Agents** | Each role's model, tools, knowledge, on / off; teams' stages and default recipe; recipes. See [Roles](../agents/roles.md). |
| **Tools** | KOLONİ's own tools on / off; each MCP server's trust, tools and roles; each skill's roles and scripts. See [KOLONİ's tools](../tools/built-in.md). |
| **Memory** | Your preferences · This project's rules. See [Memory](../memory.md). |
| **Knowledge** | Memory's sources part: each topic's sources, money limit, model and page cap. See [Sources](../knowledge.md). |
| **Usage** | Prices. See [Usage and budgets](../money/usage.md). |

## Before the start

Environment variables: see [Environment variables](environment.md).
