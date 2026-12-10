# The Project page

The **Project page** holds what truly belongs to one project: where its commands run and the secrets they may see,
its project map, tests and git, what a new chat in it starts with, whose memory recall also looks in, what runs
without asking, its folder's rules, and **Delete project**. Everything else is in [Settings](../settings.md).

The page is new in 0.1.11. Before, these were in Settings' level This project (the section **This folder**, and rows
in How agents work, When you're asked, When the work is done, Limits and money and Memory and web); Settings has no
levels now: it is one list, the same in every project. Each setting keeps its value: only the
place where it is shown changed.

## Opening it

The page opens in a window over whatever is shown - the chat, the Chats page, Settings - for the project of the open
chat; what is behind it stays as it was. A chat with no folder has no Project page: its ⚙ opens a smaller window,
**Runs without asking in this chat**, with that chat's own list (opening another chat closes it).

- **⚙** beside the folder button at the top left (its tooltip: "Project page").
- Ctrl+K: **Project**. Its old names find it too - "This folder", and **Project › Commands and secrets**, **Project ›
  New chats start with** and **Project › Runs without asking**, which open it at that part ("Commands and secrets"
  also lists **When you're asked › Commands and secrets**, for what of it stayed in Settings).
- The [Chats](chats.md#the-list) page: **Project page** beside a folder's name (not beside **No folder**). Another
  folder's opens that folder's last chat first, since the page is the open chat's project's; the open chat's folder's
  leaves the chat open. Each chat of a folder has its own **Project page** too, beside **Archive**: it opens that chat
  first, then the page.
- The Memory page: **Change** beside "Search deeper and Recall also look in the memory of…" opens it at **Memory**.
- Settings: the step limit's note, "its Project page, under Limits", opens it at **Limits**, over Settings.

Its head says **Project ·** and the project's name, with its folder's path. Its ✕, Esc or a click beside the window
closes it, and the focus goes back to what opened it (where that is gone, to ⚙). With a change you have not saved -
a field of its **Save**, or a part's test command or a site typed and not added yet - closing asks first: "Close
without saving what you changed?" - **Close without saving** or **Keep editing**; nothing typed is lost by a stray
click. Under the head, a sentence says which of the project's settings and rules the folder's `.koloni/` keeps.

![The Project page in a window over the chat: its head, Project · project with the folder's path and its ✕; scrolled to New chats here start with - New chats' teams and Other folders -, Memory with Also look in the memory of, Limits with Continue gives this many more steps at 25 and its link to Settings › Limits and money, and Runs without asking with Show the rules](../images/project-page.png)

A link in it to Settings (the Limits group's "Settings › Limits and money"), Ctrl+K's **Settings** or a section of it
shows Settings in its place and keeps the window hidden: what you typed and did not save in it is still there, marked
**not saved**, when you open it again - Settings and the page are each saved by their own **Save**. After **Delete
project…** the window closes with its project. Opening a chat of another folder (Ctrl+K, Back) closes the window;
what you had not saved in it is not kept.

## When the folder's settings differ

A few of a project's settings are also kept in the folder's `.koloni/settings.json`, so that they travel with it in
git (see [Settings kept in the folder](../settings.md#settings-kept-in-the-folder)). When the file says something else
than KOLONİ has saved - after a `git pull` from another machine, for example - the top of the page asks: "This
folder's settings ask to run commands in Docker image python:3.12 — use them?", with **Use them** and **Not now**.
Nothing of it is used by itself. Above it, the page says a `.koloni/` file it could not read, and another project's
agent instructions found below this folder (CLI agents load those by themselves).

## Commands

**Run commands on** is one of two:

| Setting | What it does |
|---|---|
| **This machine** | Commands use the project's own tools as they are. They are not isolated. The page also says which shell commands run in. |
| **Docker container** | A fresh container for each command, with this folder mounted. Only the folder is kept. Needs Docker running; where it is not, one line under the choice says so. Then: **Image** (for example `python:3.12`, never pulled for you) and **Allow network access**. On Linux and macOS a command runs as your user, not as root, so the files it makes are yours, except under rootless Docker. |
| **Secret variables commands may see** | Environment variables with secret names are held back from commands and CLIs. Name the ones they may see, separated by commas, for example `OPENAI_API_KEY, NPM_TOKEN`. The page lists what is held back. Copilot's commands never get `GH_TOKEN`, `GITHUB_TOKEN` or `COPILOT_*`, whatever you name here: it signs in its own way. |

How long a command may take, whether secret files are hidden from commands and the planted test key stay in
Settings › [When you're asked › More](../settings.md#commands-and-secrets).

## Tests and git

| Setting | What it does |
|---|---|
| **Project map** | A table of the project's parts, found by their files (`pyproject.toml`, `package.json`, `Cargo.toml`…) without asking a model: Folder, Language, Files, AGENTS.md and Test command. Change a part's test command and save that row (Enter or its **Save**); **Remove** takes yours away, and the Orchestrator is asked for it again; **Refresh** looks again. A command you write there runs in its part's folder without a card, at every level; saved empty, the part has no test. A part with none of yours reads "the Orchestrator is asked at the turn's end", or shows the command kept for it (marked **named**, the Orchestrator's - **turned down** where you said Not this on its card -, or **kept**, KOLONİ's own of before 0.1.11): KOLONİ never guesses one from the files (since 0.1.11). Where no project file makes the root a part, the first row is `./`, **the whole project**: a test command there runs from the project's root, beside the other parts' commands ([Which tests](checked.md#which-tests)). Each row is saved on its own, not by the page's Save. |
| **Named by the Orchestrator** | Shown only where a test command is kept: each, by folder, with whose it is ("named by the Orchestrator", or "kept by KOLONİ before 0.1.11") and when - a "No tests" too, and "turned down by you (Not this)" where you said Not this on its card: not run. **Forget it** clears them, a line you turned down too; the Orchestrator is asked again at the next change. Yours (a part's test command on the map) always wins. See [Checked](checked.md#named-by-the-orchestrator). |
| **Measure command** | A command whose last line of output is a score from 0 to 100, for example `python measure.py`. Recipes use it to pick the best of several candidates ([Recipes](../agents/recipes.md)). Empty: an Evolve is scored by the built-in Judge, a small model's reading ([Candidates](candidates.md#with-no-measure-command-the-judges-score)). |
| **How a team's finished branch reaches yours** | **Merge here** or **Open a pull request**. If you have not chosen, the first finished branch on a GitHub project asks. A pull request lets KOLONİ push this project's finished `koloni/` branches to GitHub and open one with gh; it never merges it. Where it cannot be one now, it is greyed out and says why. The card of a finished branch keeps its choice here too. |

What KOLONİ checks after a change stays in Settings ›
[When the work is done](../settings.md#when-the-work-is-done).

## New chats here start with

"A new chat of this project starts with these; each chat then sets its own." Its permission level, **Plan first**
and model are Settings › How agents work ›
[A new chat starts with](../settings.md#a-new-chat-starts-with)'s, in every project.

| Setting | What it does |
|---|---|
| **New chats' teams** | **Orchestrator decides**, **Manual** or **No teams**. With Manual, the teams a chat kept with **Use for new chats in this project** (its Teams panel). |
| **Other folders** | The folders a new chat starts with, besides the project. Remove one here; add one from a chat's folder button with **Keep for this project**. |

## Memory

**Also look in the memory of**: tick other projects. An agent's recall and your deep search also find their notes,
facts and earlier messages, each tagged with the project. Nothing of theirs is given to an agent at its start, and
nothing is written there. See [Memory](../memory.md). Each project is one row - its name, then its folder (a long one
cut in its middle; point at it for the whole path) -, those it looks in already first, then by name. Past 8 projects
the list scrolls in a box of its own, with how many are chosen over it ("2 of 12 chosen").

## Runs without asking

One row, saying how many rules there are ("2 rules"), with **Show the rules**: each is removed there at once, not by
Save.

- **Sites agents open**: the agents' own browsers open these in every chat of this project without asking, unless
  marked **Ask first**. Add one with **Allow site**.
- **Commands and requests, by chat**: the rules made with **Always run** on a card, grouped by chat. Remove one with
  its ✕. You can also allow plain GET requests to a host for a chat.

See [Permission levels](permissions.md) for what a rule can and cannot cover.

## Limits

| Setting | What it does |
|---|---|
| **Continue gives this many more steps** | How many steps an agent stopped at its step limit gets on top when you press **Continue** on its card (or the Orchestrator does at Full auto): 1 to 200, 25 at first. The step limit itself is the app's: **Steps an agent may take**, in Settings › Limits and money › More limits - the row's note is a link there, and its note there links back here. Before 0.1.11 this row was in Settings › This project › Limits and money. Ctrl+K finds the group as **Project › Limits**. |

## This folder's rules

| Setting | What it does |
|---|---|
| **This folder's rules** | Shown when the folder has `.koloni/rules.md`: every agent working here is given them. Read only here; you change them on the Memory page. |

## Saving

The page has one **Save**, in a bar at its foot, there only while something on it is changed. The bar says what - "2
changes not saved: Secret variables commands may see, Measure command" - or that a value cannot be saved yet (Docker
chosen with no image), with **Save** off until it is fixed. After saving, the bar goes and "Saved" stays in its line;
the first save that puts a setting into the folder's `.koloni/` says "Saved in .koloni/ in this folder (kept in git)".
The cells beside the settings mean what they mean in [Settings](../settings.md#how-a-section-reads).

## Delete project

Below the page, **Delete project…** removes the project from KOLONİ: its chats with their messages, agents' work and
usage, its memory, knowledge, To-do tasks and work while you're away. The dialog counts what goes, offers **Export
first** (the same .zip as **Export everything**, without API keys), and deletes only once you type the project's name.
It cannot be undone.

The folder on disk is not touched: its files, its git and its `.koloni/` stay. Opening the folder again makes it a new,
empty project. What KOLONİ kept of its chats under `runtime/` goes, as a chat's delete takes it: their attachments and
their CLI sessions.

While anything of the project is at work (a turn, a sub-agent, the To-do's turn, jobs while you're away), while a
command it started still runs (such as a dev server), while finished work waits for **Take in** or **Discard**, or
while its knowledge is learning, the delete is refused and says why. After a delete, the next chat opens (a new chat with
no folder where none is left), and Settings shows its list.
