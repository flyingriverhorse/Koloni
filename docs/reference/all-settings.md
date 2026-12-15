# Every setting

Where each setting is. Follow the links for what each does.

## Settings

One list of sections, the same in every project and chat - a chat with no folder too (0.1.11: no levels; This chat,
This project and The app are gone). See [Settings](../settings.md).

| Section | Settings |
|---|---|
| **How agents work** | Who changes the files · Answer in · Permission level · Plan first · Model · Summarise a long context at (%) · Check by kind of work · Advisor model · New preferences from your words · Show experimental features · Name · What it does · Text it puts in the box · Hand it to a role · In every project |
| **When you're asked** | Full auto's judge · Judge model · When you're away · Opening a sub-agent · When the judge finds a command risky · Agents may delete what is disposable without asking · Longest command (minutes) · Hide secret files from commands · Planted test key (canary) |
| **Limits and money** | Monthly budget · Stop the work on a message over this many tokens · At most this many agents at work · Agents at the same time · KOLONİ's test runs at once · Test processes per run · Sub-agent levels · Sub-agents per request · A discussion's tokens, at most · Candidates at most · Evolve rounds · Stuck after this many minutes with no progress · A background agent runs at most (hours) |
| **Memory and web** | Search address (SearXNG) · Otherwise search with · Let agy search too · Knowledge reads at most (files) · Knowledge reads at most (MB) |
| **Notifications** | Show a desktop notification |

Under **More**, closed until you open it: in How agents work, **Summarise a long context at (%)**, **Check by kind of
work**, the **Advisor model**, **New preferences from your words**, **Show experimental features** and your slash commands (**Name** and the
rest; where the open chat has a folder); in When you're asked, **When the judge finds a command risky**, **Agents may
delete what is disposable without asking**,
**Longest command (minutes)**, **Hide secret files from commands** and **Planted test key (canary)**; in Limits and money
(**More limits**), all but **Monthly budget** and **Stop the work on a message over this many tokens**; in Memory and
web, what **Knowledge reads at most**. **Let agy search too** shows with experimental features on. A setting few change
is under its section's **More**; nothing was deleted. The monthly budget and the agents at work count all of KOLONİ:
every project and every chat with no folder together.

Then **Voice** (this browser's: Auto-read reads, the dictation language, reading aloud with the browser's voice or
Gemini, how the Orchestrator speaks) and **Your data** (Export, Restore, kept working copies, Always blocked).

Where the sections were before (Ctrl+K finds them by either name):

| Before | Now |
|---|---|
| Agents · Slash commands (This project's, before 0.1.10) | How agents work |
| New chats start with | the Project page (0.1.11; How agents work in 0.1.10) |
| Asking and away · Commands and secrets | When you're asked (where commands run and the secret variables they see: the Project page) |
| Runs without asking | the Project page (0.1.11; When you're asked in 0.1.10) |
| Checks and git | When the work is done - gone in 0.2.0 |
| This folder | the Project page (0.1.11) |
| The app › Agents (before 0.1.11) | How agents work, When you're asked (Judge model), Limits and money › More limits (test runs since 0.2.0, unattended limits; steps gone in 0.1.14), Memory and web › More (knowledge) |
| When the work is done (gone in 0.2.0) › More | Check by kind of work: How agents work › More; the test runs: Limits and money › More limits |
| When the work is done › Save each sub-agent's work as a git commit | gone in 0.2.0: taking a branch's work in is a commit ([upgrade notes](upgrade-notes.md#020)) |
| When the work is done › After a change · Test and review changes (the level menu's) | gone in 0.2.0: the Orchestrator judges when to run the checks ([Checked](../use/checked.md#what-run_checks-runs)) |
| This chat (before 0.1.11) | where each is used: under the message box, Teams for this chat, the folder button, a page's preview, the Project page ([a chat's own settings](../settings.md#this-chat)) |

## The Project page

The open chat's project's own page (0.1.11), in a window over the chat: ⚙ beside the folder button opens it. See [The Project page](../use/project-page.md).

| Section | Settings |
|---|---|
| **Commands** | This machine / Docker container · Image · Allow network access · Secret variables commands may see |
| **Tests and git** | Project map · Named by the Orchestrator · Measure command · How a team's finished branch reaches yours |
| **New chats here start with** | New chats' teams · Other folders |
| **Memory** | Also look in the memory of |
| **Runs without asking** | Sites agents open · Commands and requests, by chat |

The project map has a test command for each part; **Named by the Orchestrator** has **Forget it**. Below them, **This folder's
rules** (`.koloni/rules.md`, read only) and **Delete project…**; at the top, when the folder's `.koloni/settings.json`
asks for something else, **Use them** / **Not now**.

## Next to the message box

On the line over the box: the model button (**Provider**, **Model name**, **Thinking**, on GitHub
Copilot's `fusion` **Routing**). Under the message: **Attach**, the permission level (its menu holds **Full auto's judge**
and **Plan first**), **Auto-read**, **Dictate** and **Send**. Under the box: **Workspace**, **New
topic** and **More** (**Candidates**, **Evolve**) - no settings (in a chat with no folder, ⚙ beside the folder button opens
**Runs without asking in this chat**). Over a web
page's preview in the Workspace: **Run once**, **Always run in this chat**, **Don’t run** / **Ask each time** (**Turn off Always** over a page its agents never showed). See [Chat and canvas](../use/chat-and-canvas.md) and
[a chat's own settings](../settings.md#this-chat).

## Models page

- Each provider: on / off; tabs **Models** (each model's Tier, Agents may use, On, note; on GitHub Copilot
  CLI also Context, and Routing on `fusion`), **Connection**,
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
