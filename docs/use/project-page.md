# The Project page

The **Project page** holds the settings that belong to one project: the secrets its commands may see, its test commands, the folders and
sites its agents may use, and **Delete project**. Everything else is in [Settings](../settings.md) and is the same in every
project.

## Open it

Click the project's name on its tab over the canvas, then **Project page**, or press Ctrl+K and type "project". On the [Chats](chats.md#the-list) page,
**Project page** is over the list, or at each folder's heading under **All projects**.

The page opens over what you are doing. Esc, its ✕ or a click beside it closes it. A chat with no folder has no Project page: its tab
has **Runs without asking in this chat**.

![The Project page in a window over the chat: its head, Project · shop with the folder's path and its ✕; scrolled to New chats here start with - its folders -, Memory with Also look in the memory of, Runs without asking with Show the rules, and Delete project…](../images/project-page.png)

**To save**, press **Save** in the bar at the foot. The bar is there only while something is changed, and says what. Closing with a
change you have not saved asks first. A part's test command and the list of sites are saved on their own. Opening a chat of another
folder closes the page, and what you had not saved is lost.

At the top, the page names a `.koloni/` file it could not read, and agent instructions of another project found below this folder.
CLI agents load those by themselves.

## Commands { #commands }

An agent's commands run on this computer, as you. KOLONİ does not isolate them. The page says which shell they run in.

| Setting | What it does |
|---|---|
| **Secret variables commands may see** | KOLONİ holds back environment variables with secret names. Name the ones commands and CLIs may see, separated by commas: `OPENAI_API_KEY, NPM_TOKEN` |

The page lists what is held back. Copilot's commands never get `GH_TOKEN`, `GITHUB_TOKEN` or `COPILOT_*`, whatever you name
here. How long a command may take is in
[Settings](../settings.md#commands-and-secrets).

## Tests and git { #tests-and-git }

| Setting | What it does |
|---|---|
| **Project map** | The parts of your project, each with its test command |
| **Measure command** | A command whose last line is a score from 0 to 100, such as `python measure.py`. [Candidates](candidates.md) are measured with it, and so is the project before them. You can leave it empty: candidates and Evolve work without it |

**Your test commands.** The Orchestrator is told to run the project's tests with them. It runs them when the work is together
and it judges them worth running, and says how they ended. KOLONİ runs no tests of its own.

1. Find the part in the **Project map**. KOLONİ finds parts by their files, such as `pyproject.toml` or `package.json`, and asks no model.
2. Write its test command and press Enter or the row's **Save**. The command runs in the part's folder.
3. To test the whole project at once, use the row `./`, **the whole project**, where it is shown.

A part with no command of yours reads "none: the Orchestrator finds one". **Remove** takes your command away. A command saved empty
means the part has no test. **Refresh** looks for parts again.

!!! warning "Your test command runs without a judge"

    A command you write here runs without Full auto's judge looking at it, except where it runs a program an agent wrote or KOLONİ
    finds a reason to look.

**What an agent's copy lacks.** In a big project the map also names what git ignores and an agent's own copy does not get: "Not copied
(git ignores, the project is big): …". For a big folder with no git it says "Too big to copy: agents work in the folder itself."
See [Working copies](workspace.md#working-copies).

**Git.** Where KOLONİ made the folder a git repository, a line here says so, with its first commit and what it left out. A project
that is no repository yet has the button **Make this a git repository** ([Source Control](source-control.md#a-folder-with-no-git)).

## New chats here start with { #new-chats-here-start-with }

| Setting | What it does |
|---|---|
| **Other folders** | The folders a new chat starts with, besides the project. Add one from [the project's panel](chat-and-canvas.md#the-folder-button) with **Keep for this project**. Remove it here |

A new chat's permission level, model and **Before the work starts** are in Settings, for every project:
[A new chat starts with](../settings.md#a-new-chat-starts-with).

## Memory { #memory }

**Also look in the memory of**: tick other projects. An agent's recall and your deep search then find their learned sentences and earlier
messages too, each with its project's name. Agents are given nothing of theirs at the start, and nothing is written there. See
[Memory](../memory.md).

## Runs without asking { #runs-without-asking }

**Show the rules** opens the list. A rule you remove goes at once.

- **Sites agents open**: every chat of this project may open these sites in the agents' own browsers. Add one with **Allow site**. Marked
  **Ask first**, Full auto's judge looks at each opening first.
- **Requests, by chat**: web rules that chats kept from before 0.2.1. Remove one with its ✕. A rule that covers nothing any more says
  so.

[Permission levels](permissions.md) says what else runs without asking, and what is judged.

## This folder's rules { #this-folders-rules }

| Setting | What it does |
|---|---|
| **This folder's rules** | Shown when the folder has `.koloni/rules.md`. Every agent that works here is given them. You read them here and change them on the Memory page |

## A guide for someone new: /onboarding { #onboarding }

Write **`/onboarding`** in a chat of the project, or ask in your own words: "write a guide for someone new here". The Orchestrator
reads the project, its git log, what it has learned, its skills and tool servers and the to-do list. Then it writes `ONBOARDING.md` at the
top of the project, in the language of your README:

- what the project is, how to set it up and run it, and where things are
- how work goes here: branches, tests, review
- the skills, tool servers and learned sources there are
- what trips people up, and a small real job to begin with

What only you know it asks you first, a thing or two in one message. A part it has nothing true for is left out. It is told to write no
key, no personal detail, nobody's usage and no path of your computer. KOLONİ does not enforce that, so read the file before
you share it. It is told to commit nothing unless you ask.

Write `/onboarding` again later to bring the file up to date. It is told to change only the lines that are wrong or missing, to
keep what a person wrote, and to say what it took out. A smaller model may still write the file anew: look at the change
before you commit it.

**The one who is new** opens the project in KOLONİ, or in another assistant that reads files, and writes "read ONBOARDING.md and
let's begin". The file ends with a few lines for that assistant: see what is set up already, then go on one step at a time.

With **Plan first** on, `/onboarding` is off until you switch it off.

## Delete project { #delete-project }

**Delete project…** at the foot of the page removes the project from KOLONİ: its chats with their messages, attachments and CLI
sessions, its agents' worktrees, copies and usage, its memory, knowledge and To-do. **It cannot be undone.**

1. Press **Delete project…**. The window counts what goes.
2. Press **Export first** if you want a copy. It is the same .zip as **Export everything**, without API keys.
3. Type the project's name, and delete.

**Your folder on disk stays**: its files, its git with every branch, and what you or your project keep in `.koloni/`. Opened again, it is
a new, empty project.

The delete is refused, and says why, while an answer or an agent is at work, a command it started still runs (a dev server, say), a
kept copy waits for **Take in** or **Discard**, or its knowledge is learning. A finished branch on its **Merge** card does not stop
it: the card goes with the chat, and the branch stays in git.
