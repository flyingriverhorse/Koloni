# Settings

The Settings page holds what you set for KOLONİ as a whole: one list of sections, the same in every project and every
chat, a chat with no folder too (0.1.11). A chat keeps only its own permission level, **Plan first** and model, under
the message box - a new chat starts with those of [A new chat starts with](#a-new-chat-starts-with) - and its own
teams, folders and page scripts where they are used ([below](#this-chat)). What truly belongs to one project - where
its commands run, its map, tests and git, the teams and folders a new chat in it starts with, the steps Continue gives -
is on its own [Project page](use/project-page.md), a window over the chat that ⚙ beside the folder button opens.

## Opening Settings

- Press **Settings** (the gear) at the bottom of the left rail. It opens on **How agents work**. Press it again, or
  the close button, to close the page.
- Or press Ctrl+K and choose **Settings**. Ctrl+K also lists each section by name, and opens Settings right at it. A
  section's name before finds it too: "Asking and away" finds **When you're asked**, "Agents" (The app's section
  before 0.1.11) **How agents work**; one folded into another is listed by its old name after the one it is in now -
  **How agents work › Slash commands**, **Limits and money › More limits** - and opens it there, its **More** shown.
  **Project** opens the [Project page](use/project-page.md) in its window, and so do the old names of what moved there (**Project ›
  Runs without asking**, **Project › Commands and secrets**, **Project › New chats start with**, and "This folder")
  and **Project › Limits** (Continue's steps). "Commands and secrets" finds both its parts: **When you're asked ›
  Commands and secrets** opens its **More** here, where how long a command may take and what secret files it sees
  stayed.

Opened from a link or Ctrl+K, the focus is on the section's name. Choosing another page on the rail closes Settings.
The chat under it stays as it was, so a message you were typing is kept.

## One list { #one-list }

Since 0.1.11 Settings has no levels - no This chat, This project or The app to choose between. The list on the left is
its sections, always in this order:

| Section | What it holds |
|---|---|
| **How agents work** | Who changes the files, the language agents answer in, the follow-up tasks; under **More**, when a long context is summarised, the Advisor model, new preferences from your words, experimental features and your slash commands. |
| **When you're asked** | Full auto's judge and its Judge model, when you're away, opening a sub-agent; under **More**, what the judge does with a command it finds risky, disposable deletes, how long a command may take, secret files and the planted test key. |
| **When the work is done** | What KOLONİ checks after a change, how far failing work goes back, the git commit; under **More**, the checks by kind of work and how many test runs go at once. |
| **Limits and money** | The monthly budget and a job's budget; under **More limits**, the agents' limits, a discussion's tokens, how many Candidates a chat may open and a new Evolve's rounds, the unattended limits and the steps an agent may take. |
| **Memory and web** | Noting what the work found, and where a web search asks; under **More**, how much knowledge reads at most. |
| **Notifications** | Desktop notifications and the day's summary. |
| **Voice** | This browser's: how answers are read aloud and dictation. |
| **Your data** | Export, Restore, what KOLONİ's data takes, kept copies, the places no agent opens. |

The page says it at its top: "The same in every project and chat. A chat keeps only its own level, Plan first and
model." What you type in one section is kept while you look at another.

What belongs to one project is on its [Project page](use/project-page.md), a window over whatever is shown: ⚙ beside
the folder button at the top left, **Project page** beside a folder's name or beside each of its chats on the
[Chats](use/chats.md#the-list) page, or Ctrl+K's **Project**. A note in Settings that names a part of the page (the step
limit's "its Project page, under Limits") opens the window over Settings, and its own link back to Settings leaves
what you typed in the window kept until you open it again.

### One set for every project (0.1.11)

Until 0.1.11 most of these were each project's, a level of Settings of their own. Since then they are one set, read by
every chat of every project and by a chat with no folder. The upgrade made that set from your projects: where they
all had the same value, that value; where they differed, the protective value, the largest minutes, the smallest
limits, the budgets and agent limits added up, and of a preference the value you had set - from the project you used
last where you had set different ones ([what and why](reference/upgrade-notes.md#0111)).

KOLONİ says none of this in the app: Settings shows the one set as it is now, not which project had which value
before. What the upgrade kept, and what it changes, is written in the [upgrade notes](reference/upgrade-notes.md#0111).

### Sections by their old names { #the-apps-sections-that-were-this-projects }

| Before | Now |
|---|---|
| This project › Agents · Slash commands (before 0.1.10) | How agents work |
| This project › Asking and away · Commands and secrets (before 0.1.10) | When you're asked (where commands run and the secret variables they see: the Project page) |
| This project › Checks and git (before 0.1.10) | When the work is done |
| This project › Limits and money, Memory and web, Notifications | the sections of the same names |
| This project › New chats start with · Runs without asking · This folder | the [Project page](use/project-page.md) (0.1.11) |
| This project › Limits and money › Continue gives this many more steps | the Project page's **Limits** (0.1.11) |
| The app › Agents (before 0.1.11) | How agents work (Answer in; under More, Summarise a long context at, Advisor model, New preferences from your words, Show experimental features), When you're asked (Judge model), When the work is done › More (the test runs), Limits and money › More limits (the steps and the unattended limits), Memory and web › More (what knowledge reads) |
| This chat (before 0.1.11) | where each is used ([below](#this-chat)) |

Nothing was deleted: a setting few change is under its section's **More**.

## How a section reads

Each section first reads itself in a sentence or two: what happens now, made from its values as they stand - "At Full
auto a small model looks at each command the list does not stop; one it finds risky is refused and its agent goes
another way - after 3 refusals in a row it is told to stop trying." Change
a setting and the sentence changes with it, before anything is saved.

Beside each setting a honeycomb cell says where its value comes from, and the foot of the section says what the cells
mean:

| Cell | Means |
|---|---|
| Full honey | **yours**: not its default - you set it (or the upgrade brought it from your projects). |
| An empty rim | **the default**: as a new KOLONİ has it. |
| Light honey | **changed, not saved**: you changed it here and have not saved it yet. |

A row read from a setting of its own has no cell until it is read.

The settings few change are under a section's **More** (**More limits** in Limits and money), closed until you open
it. Its button says how many settings it holds and names those that are yours - "· 5 settings, 1 yours: secret files
are not hidden from commands" - so a closed one never hides a setting of yours unsaid (When you're asked's sentence
says them too, "Under More: …"). It stays open, and says so, while one of them holds a value that cannot be saved.

## Saving

A section's **Save** is in a bar at its foot, there only while something in the section is changed. The bar says
what, in a status line a screen reader reads out: "2 changes not saved: When the judge finds a command risky, When
you're away" - or that a value cannot be saved yet, with **Save** off until it is fixed. After saving, the bar goes,
"Saved" stays in that line, and the focus goes to it. Enter in a field saves only where something changed and can be
saved.

One Save saves the whole section, the rows kept on their own too (Answer in, the step limit and the other whole
numbers that were The app's Agents'): first the section's settings, then each such row, in order. If one is refused,
the save stops there and says why under the section; what was saved stays saved, the bar then names only what is
left, and **Save** sends that.

A section with changes you have not saved shows a **not saved** tag next to its name in the list. You can move
between sections, and to the Project page, without losing those changes. The **Advisor model**, **New preferences
from your words**, **Show experimental features**, the **Judge model** and your **Slash commands** are kept as you
change them, with no Save. A value changed elsewhere - in the level menu, on a card - shows in its field at once,
unless you typed in that field: a Save never sends an old value back over it.

## A chat's own settings { #this-chat }

A chat has no settings page of its own (0.1.11): each of its own choices is set where it is used.

| Setting | Where |
|---|---|
| Permission level, **Plan first**, model | Under the message box ([Chat and canvas](use/chat-and-canvas.md#writing-a-message)). |
| Teams | **Teams for this chat** over the canvas ([Teams](agents/teams.md#teams-for-a-chat)). |
| Folders | The [folder button](use/chat-and-canvas.md#the-folder-button) at the top left. |
| A page's scripts | Over the page's preview in the Workspace: **Run once**, **Always run in this chat** or **Don’t run**; **Ask each time** (or, over a page its agents never showed, **Turn off Always**) turns Always off ([A page's scripts](use/workspace.md#page-scripts)). |
| Runs without asking | A chat with a folder: on the [Project page](use/project-page.md#runs-without-asking), by chat. A chat with no folder has no Project page: its ⚙ beside the folder button (**Runs without asking in this chat**) opens its list. |

## How agents work

"Every chat follows these, the ones made before too - except A new chat starts with, below." Its sentence: who changes
the files, the language agents answer in, the Scout's follow-up tasks, and what a new chat starts with. The teams and
folders a new chat in a project starts with are on its [Project page](use/project-page.md#new-chats-here-start-with).

| Setting | What it does |
|---|---|
| **Who changes the files** | **Orchestrator delegates the work**: it plans, asks and checks; sub-agents change the files. **Orchestrator decides**: a small change (one or two files, a few lines) it makes itself, bigger work goes to a sub-agent. **Orchestrator does it itself**: it changes the files itself, and may still hand a part to a sub-agent. |
| **Answer in** | The language the agents write in, in every project. **Auto** means the language you write in. Pick one from the list (English, Türkçe, Deutsch, Español, Français, Italiano, Português) or type another. KOLONİ's own screens stay in English. |
| **Suggest follow-up tasks after each turn** | On by default. After a turn that did something, the Scout - the role that looks for what is left - proposes at most three [follow-up tasks](automation/todo.md#follow-up-tasks) for the To-do list; they wait for your **Add to To-do**, **Edit** or **Not wanted**. One small model request per such turn, made once the turn is over, and at Full auto in a turn you started one more for the Orchestrator's decision. **Follow-up tasks from** picks the tier: **Fast tier** (the default), **Balanced tier** or **Strongest tier**. |

### A new chat starts with

What every chat you start begins with (0.1.11). Under its heading: "Only chats you start from now on. A chat made
before keeps its own level, Plan first and model - change those under its message box." A chat then keeps its own:
change it under the message box ([Chat and canvas](use/chat-and-canvas.md)), and that changes only that chat. Chats made before keep theirs; changing a
row here changes no chat that is already there. Until you change them, a new chat starts as it always did. Before
your first chat the message box shows them; a level, Plan first or model you pick there makes that chat with your
pick, at once ([Permissions](use/permissions.md)).

| Setting | What it does |
|---|---|
| **Permission level** | **Ask before changes** (the default), **Auto-edit files** or **Full auto** - see [Permissions](use/permissions.md). At Full auto the row says "Commands run on this machine without asking. In every chat you start." - and, where **After a change** (When the work is done) is Nothing, "Full auto with no checks: nothing checks this chat's changes", as the level's menu does. A chat KOLONİ opens itself - To-do's **Do in chat** and **Plan it in a chat** - starts at Ask before changes whatever this says; so does a chat asked for by a request that does not come from KOLONİ's own page (an agent's command against its address). A job while you're away takes the level of the chat you went away from ([While you're away](automation/overnight.md)). |
| **Plan first** | Off by default. On: each new message of a new chat gets a [plan](use/plan-first.md) to approve before anything changes. A chat with no folder keeps the switch, and plans once it is moved into a folder. |
| **Model** | **Models page's first (now: …)** (the default): the first provider on the Models page, and the model it runs on. Or one of each switched-on provider's models. A choice that cannot be used now - its provider deleted or switched off, that model switched off on the Models page, or a model its provider does not run with (with **Never run a model that is not on this list**, one not on its list; an Anthropic provider with no model named) - stays chosen and says so, and a new chat starts on the Models page's first. |
| **Orchestrator model: automatic** | Off by default. On: the Orchestrator's model is chosen for each message by how hard it is - one more request for each message you send ([Orchestrator model: automatic](models/tiers.md#orchestrator-model-automatic)). With no model of that tier, nothing is asked, and the Orchestrator runs where it otherwise would. |

### More { #how-agents-work-more }

| Setting | What it does |
|---|---|
| **Summarise a long context at (%)** | Once an agent's context passes this much of its model's window, the older part is summarised before its next step. 75 unless you change it, a whole number from 50 to 95. It does not apply to a CLI run step by step. Claude Code run **Native** on its own sign-in for KOLONİ compacts its own session. GitHub Copilot run **Native**, and Codex run **Native** on its own sign-in, go on in their session only until it holds this much of 100,000 tokens (Copilot) or 166,000 (Codex), or of the window set on its role where that is smaller; the next turn then starts anew from KOLONİ's summary. Any other CLI starts each turn anew: KOLONİ compacts it, against its role's window or, with none set, the catalogue's for its model. See [Set up a CLI](models/setup-cli.md#going-on-from-the-last-turn). |
| **Advisor model** | Saved as you change it: "A model the Orchestrator may ask for advice. It sees the Orchestrator's summary and the turn's recent steps, masked." - for its `ask_advisor`, at most 3 times a turn, in every project. **Another provider's than the Orchestrator's** unless you choose one of the models listed (the Judge model's list: those that answer with no tools): then a model on a provider other than the Orchestrator's, the strongest tier first. A choice that cannot be asked now stays chosen and says so. Each ask is one request of that model, in the turn's spend. See [Talking while agents work](use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work). |
| **New preferences from your words** | Saved as you change it: what the Orchestrator does when you say in a chat how you want work done from now on, in every project. **Add them, tell me** (the default): a wish typed alone (one short paragraph: no line break, at most 300 characters, in a chat you watch) goes into Your preferences at once in your own words - never the model's - and the chat says so, with **Undo**; anything longer, or said while you are away, waits on a card. A wish added so does not count where KOLONİ decides whether a command may run until you press **Keep as mine** on the Memory page. **Ask me first**: a card in the chat shows your words and the line, with **Every project** and **Not now**. Either way a wish the Orchestrator heard for this project only waits on a card (**This project**, **Every project**, **Not now**), and one for this task alone is not kept. Only one sentence of your own prose, word for word, is added at once; anything else the Orchestrator understood - several sentences, a wish in other words, words you pasted - waits on a card that shows its wording, and nothing is kept without your yes. See [Memory](memory.md#who-writes-what). |
| **Show experimental features** | Saved as you change it: off by default. Offers agy, and **Native** (a CLI with its own tools), under **Experimental** on the Models page, and **Let agy search too** in Memory and web. It is less measured than the rest. A provider already set up so keeps working either way, tagged Experimental. See [Experimental CLIs](models/setup-cli.md#experimental-clis). |

#### Slash commands

Under **More**, where the open chat has a folder: your own commands for the message box. Each has a **Name**, **What
it does**, the **Text it puts in the box**, and can **Hand it to a role**. Tick **In every project** to use it
everywhere. **Add command** saves a new one; **Edit** and **Delete** change the list - each at once, with no Save.

## When you're asked

Its sentence says what Full auto's judge does now and whom it asks, who answers a card that waits, and when a
sub-agent asks - and, "Under More: …", what is set under its **More**. Its parts are **Commands**, **While you're
away** and **More**. What runs without asking is on the [Project page](use/project-page.md#runs-without-asking).

### Commands { #asking-and-away }

![Settings at When you're asked: the head "The same in every project and chat. A chat keeps only its own level, Plan first and model.", the sections on the left, and on the right its sentence, then under Commands Full auto's judge (on) with its box for your words under it (after its measurement) and the Judge model, Fast tier's first; under While you're away When you're away (the Orchestrator answers what it safely can, after 5 min) and Opening a sub-agent (Ask when it matters); then More, open, with When the judge finds a command risky at Refuse and go on and Agents may delete what is disposable without asking](images/settings-project.png)

*Settings at **When you're asked**: **When the judge finds a command risky** is under the section's **More**, at
**Refuse and go on**, a new KOLONİ's default; **Runs without asking** is on the [Project page](use/project-page.md#runs-without-asking).*

| Setting | What it does |
|---|---|
| **Full auto's judge** | On by default. At **Full auto** - in a chat you watch, a To-do task done in a chat, and a job while you're away - a command the list does not stop is first sent to a small model, your **Judge model** (below) - since 0.1.10, in a chat you watch, a delete in the project, git work thrown away and a stop by name too, written as a plain line, which the list asked of before ([which](use/permissions.md#what-the-judge-decides-in-place-of-the-list)), and since 0.1.11 a plain push of your feature branch to its origin ([which](use/permissions.md#a-push-of-your-feature-branch); one it finds risky waits on its card, never refused), and since 0.1.12, in a chat you watch, an agent's read outside the project - a file read, a folder listed or searched ([which](use/permissions.md#a-read-outside-the-project); since 0.1.13 one it does not let through is not read - no card, its agent told why - and is a line of the turn's [Not done this turn](use/permissions.md#not-done-this-turn)): one it finds risky is refused and the agent goes on (**Refuse and go on**, a new KOLONİ's default) or waits for you on a card (**Ask me**) - **When the judge finds a command risky**, under **More** -, and a job while you're away parks it for you and goes on. Reads, ordinary work (tests, compilers and checkers, local git, a plain `git --version` and the like), and your own test command (unless it runs a program an agent wrote) are not asked about; it never lets a command run that asks - one it gave no answer for, or may not ask about now (the turn past its token limit - said once in the chat), waits for you on a card at either choice, and so does each where there is no model to ask, said once in the chat. It is asked even where its provider's window reads full; only where its provider refuses it for want of room is another Fast-tier model on another provider asked (two at most), and where every one refuses, the command runs as with this switch off - one line in the chat, one row of the turn under Decided for you ([which](use/permissions.md#full-autos-judge)). Its card's **Don't ask about this line again here** keeps the line in this project, offered only where the judge itself looked at it and KOLONİ knows all the line runs: a project file it runs in a plain form (`python x.py`, `make`, `npm run x`, `docker build .`), or one plain `curl`, `wget` or file command (`cp`, `mv`, `rm`, `mkdir`…); any other line - `git` too - is asked about each time. One request of your Judge model for each such command. The same switch is in the level menu, under the levels. Off: Full auto as before. Since 0.1.11 the judge reads new words, "D2". See [Full auto's judge](use/permissions.md#full-autos-judge). |
| **It also lets a delete or a push run when a line you saved names it** | Under **Full auto's judge**: [Check what I said first](use/permissions.md#check-what-i-said-first), a question of the judge's since 0.1.9 - it replaces the row **A harmful-looking command at Full auto**. It works only once your Judge model's measurement has passed - none has yet (Claude Code's **haiku**, measured on 25 Nov 2026, did not): the box says **(after its measurement)** and cannot be ticked - or where you had turned Check what I said first on before 0.1.9 - in every project you had (0.1.11): its box comes ticked, and you may untick it. With the box unticked, a push or a send waits for you on a card at Full auto - one that quotes you, one click, where this turn's messages (the one that started it, or one you sent into it with **Send now**) asked for a push, a pull request or a merge ([how](use/permissions.md#a-push-a-pull-request-or-a-merge-you-asked-for)) -, except a plain push of your feature branch, which goes to Full auto's judge ([which](use/permissions.md#a-push-of-your-feature-branch)); a delete in the project goes to the judge too (with the judge off, its card). A force push or a branch deleted on the remote is never put to your words: a card at every level, whatever you said - but in a chat you watch at Full auto a force push of your feature branch goes to Full auto's judge where its model was measured for it ([which](use/permissions.md#what-the-judge-decides-where-its-model-was-measured)). Where it works, your **Judge model** first reads your preferences, this project's rules as saved on the Memory page and your own messages in this chat (while you're away, in the chat you went away from) - not the folder's `.koloni/rules.md`, nor anything an agent wrote - and the command runs without a card only when a whole line of yours names it and what it touches ("You may delete build/ and dist/.") - one that forbids nothing and sets no condition. A line of your preferences never runs a command, it can only stop one; and of your messages, only this turn's run a push, a pull request or a merge, never an earlier turn's (this project's rules still can). A command a whole sentence of yours forbids ("Never push to main.") is not run and opens no card: the agent is told your sentence (of a message of yours in the chat, only that one of yours forbids it - the sentence itself stays with you), and not to run it again or anything that does the same, and carries on with the rest of its task. A sentence that sets a condition or asks to be asked ("unless", "ask me before") keeps the card, and so does a line that forbids the same delete beside one that allows it ("Never delete ./x." and "You may delete ./x."). Either way the command says which sentence it rested on, and waits under "Decided for you" until you press OK. After 3 such refusals in a row, or 10 in one turn, KOLONİ says so in the chat, and the rest of that turn asks you on a card. Secret files, `.koloni`, files that steer later turns, paths outside the folder, a delete or a send of the whole folder, a force push, and a CLI's command whose folder is not known are always asked (but a force push of your feature branch goes to a measured judge, above), and anything that goes wrong - no model to ask, over the budget, a slow or unreadable answer - opens the card as before. Each such command is one request of your Judge model (on a CLI, of your plan). |
| **Judge model** | Under the judge's rows (The app › Agents before 0.1.11), saved as you change it: whom KOLONİ's judges ask, in every project - [Full auto's judge](use/permissions.md#full-autos-judge), and its question of your words (**Check what I said first**). **Fast tier's first (now: …)**, the first model of your Fast tier that answers with no tools, unless you choose one of the models listed (of every tier, those that answer with no tools - a CLI with tools of its own among them, such as GitHub Copilot CLI run **Native**, asked with them off). A choice that cannot be asked now (its provider gone, closed to agents or down) stays chosen and says so; the Fast tier's first is asked meanwhile. With none to ask, each command Full auto's judge would look at waits for you on a card, and the chat says why. On a CLI each such command waits for it to start. A ☾ Away job's push goes by itself on your words only where this model passed that question's measurement - Claude Code's haiku or sonnet, or Codex's gpt-6-luna, gpt-6-sol or gpt-6.1-sol, on its own service (Codex as a session) - as your choice or, none chosen, the Fast tier's first; with any other, the push waits for you in the morning (but where Check what I said first was kept on from before 0.1.9 - only where every project had it) ([which](automation/overnight.md#in-a-git-repository-each-job-on-its-own-branch)). |

### While you're away

| Setting | What it does |
|---|---|
| **When you're away** | **Everything waits for you**, or **The Orchestrator answers what it safely can**, after a number of minutes (0 to 1440; a new KOLONİ: the second, after 5 minutes). With the second, once you haven't answered for that long - at once while you're away (☾ Away on a chat's line) - the Orchestrator picks, says why, and you see it under "Decided for you". It opens a sub-agent on its role's own model unless that model is at its limit, out of credit, or over this month's budget; a move onto another model that may cost money, commands it may not run, deleting, reaching outside and Take in still wait. An Orchestrator on a CLI uses one request of your plan for each answer. |
| **Opening a sub-agent** | **Ask when it matters**, **Always ask** or **Never ask**. With Never ask, sub-agents open on their own in every chat. |

### More { #commands-and-secrets }

Under **More**, closed until you open it: what Full auto's judge does with a command it finds risky, disposable deletes, how long a command may take, and what of your secret
files commands see (until 0.1.10 the section Commands and secrets). Where commands run and the secret variables they
may see are on the [Project page](use/project-page.md#commands).

| Setting | What it does |
|---|---|
| **When the judge finds a command risky** | Here since 0.1.11, and only while **Full auto's judge** (above) is on: **Refuse and go on** (the default since 0.1.13 for a new KOLONİ; one you upgrade keeps its choice) or **Ask me**. Refuse and go on works as Claude Code's auto mode: the command does not run and no card opens - its agent is told a general reason ("KOLONİ's judge refused this as risky (it may send data off this machine, …). Do it another way, or ask the user.") - never the judge's sentence, which may quote your messages - and goes on; you see the sentence: the command's row says **refused** with **KOLONİ's judge refused: …** under it, and Decided for you lists it as a line of the turn's [Not done this turn](use/permissions.md#not-done-this-turn), with **Allow and go on** and **Leave**. After 3 refusals in a row (a command that runs ends a row) or 20 in a turn, by any of its agents, the agent is told once to stop trying such commands and to say what is left; for the rest of the turn every command only the judge would look at is refused without asking the judge - no card. Ask me puts a risky command on a card, "KOLONİ's judge: …"; a card you turn down is no refusal and never counts. Only the judge's own "risky" is refused: a card the list opens (a push, a secret, a delete out of the project…), and one the judge gave no verdict for (no answer in time, none it could read, a command too long or with orders in it), stays a card either way - and a job while you're away always parks it for you. The **Don't ask about this line again here** box is on Ask me's card only. See [Full auto's judge](use/permissions.md#full-autos-judge). |
| **Agents may delete what is disposable without asking** | Off by default. At **Auto-edit files** and **Full auto**, in a chat you started, a delete KOLONİ checks is disposable runs without a card: a build or cache folder (`build`, `dist`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `coverage`, `.next`, `.turbo`, `target`) below where the command runs, spelt as it is on disk, that git ignores, holding no file git tracks or does not ignore, no link and no repository of its own; a worktree of yours that git lists, not locked and not one of KOLONİ's, holding nothing its commits do not, no link, no secret file and nothing else git ignores; a local branch that neither the project, the turn nor any worktree stands on (with `-D`, only one whose commits the default branch has). Only such a delete alone on its line, in its shell's own form (in PowerShell, KOLONİ's own commands on Windows: `Remove-Item -Recurse dist` or `rm -r build`, never `rm -rf`; in sh, on Linux, macOS, Docker and Claude Code's Bash tool: `rm -rf build`; git's `git worktree remove ../wt/x` and `git branch -d old` in any), never a forced worktree remove; a folder's delete by Codex or agy, whose shell is not said, keeps its card; worktrees and branches only by the Orchestrator in the project. Its row says "Ran without asking · disposable: …", or, where it then failed, "… and failed: exit 1". At **Ask before changes** it still asks. The card of such a delete offers **Allow such deletes in every project**, which turns this on - for every project (0.1.11). See [Disposable deletes](use/permissions.md#disposable-deletes). |
| **Longest command (minutes)** | No limit by default (the box empty, since 0.1.11; it was 10 minutes, at most 60). Set one to stop any command - an agent's or KOLONİ's own test run - that runs longer: 1 to 1440 minutes. With a limit set, it is also what an agent's command gets where it asks for none, and the most it may ask for; an agent may always give its own command a shorter one. Empty the box to take a limit away. A command that keeps running (a dev server) has no limit. A CLI working with its own tools (**Native**) runs its own commands under its own limits; Codex run Native ends its turn when one of its own commands runs a minute past the limit you set (with none set, never for that). With no limit, a command that hangs is stopped by you, or in a turn nobody watches by the job's own ceiling: see [Known limits](reference/known-limits.md#a-command-that-hangs). |
| **Hide secret files from commands** | On by default. Covers commands in Docker and in Copilot's sandbox. |
| **Planted test key (canary)** | On by default. Each message's commands get a made-up key that no agent is told of. A command, web request, browser or MCP call that would send it out is refused and the work stops: something the agent read may have told it to. |

## When the work is done

Its sentence says what runs after a change, how far failing work goes back, and whether the work is offered as a
git commit. **Check by kind of work** and how many of KOLONİ's test runs go at once are under **More**; what runs
before a sub-agent's work is added is said in sight. **Named by the Orchestrator**, **Measure command** and **How a
team's finished branch reaches yours** are on the [Project page](use/project-page.md#tests-and-git).

### After a turn that changed code { #checks-and-git }

![Settings at When the work is done: its sentence, After a change on Test and review with the line of what it does here (it runs the test command the Orchestrator names), Fix rounds on Until it passes, Then a stronger model ticked, what runs When a sub-agent's work is added, Save each sub-agent's work as a git commit, and More closed](images/settings-checks.png)

| Setting | What it does |
|---|---|
| **After a change** | **Test and review** (the default) or **Tests only**: after a turn that changed code, KOLONİ runs the project's tests once on the work as it now stands and says under the answer what was checked and what was not; under **Test and review**, a big or security-touching change is looked over by a read-only Reviewer too. Failing tests and its blocking findings go back to the Orchestrator until it passes, or as many times as **Fix rounds** says; then, with **Then a stronger model** on (the default), the next stronger tier on the Models page tries the fix, and failing work is never taken in ([A stronger model](use/checked.md#a-stronger-model)). In a turn you watch the answer waits for the tests related to the change (with none, at most 1 minute for the whole suite), and the whole suite goes on after it - unless its last run here took at most 30 seconds: then the answer waits for it too; where the work is in its own working copy it waits at most 2 minutes for them all ([How long it waits](use/checked.md#how-long-it-waits)). **Nothing** runs nothing, and the [Checked](use/checked.md) lines still say so. Where the old **Finish only when the tests pass** switch had been turned off, this is Nothing, and says so here. One chat can differ: **Test and review changes** in its permission level's menu ([for one chat](use/checked.md#for-one-chat)). |
| **Fix rounds** | **Until it passes** (the default), or 1 to 10: how often a turn's failing tests, a sure problem in what it wrote, and the Reviewer's blocking findings go back to the Orchestrator - one count for all of them. Until it passes goes on while each round makes progress, and stops where a round changed nothing, at the turn's token limit or the monthly budget, or after 20 rounds - saying why. Then you decide (**Fix it**), or a stronger model tries (below). A recipe's Checks step may set its own ([The Checks step](agents/recipes.md#the-checks-step)). See [When the tests fail](use/checked.md#when-the-tests-fail). |
| **Then a stronger model** | On unless you turn it off. The rounds spent with a test still failing, the next stronger tier on the Models page tries the fix - it says what is wrong first, and its model's use is said; failing work is never taken in, at any level: you decide (**Take in anyway** or **Fix it**). Off, the work waits after the first model's rounds. A Reviewer's hold is not handed on: you decide. See [A stronger model](use/checked.md#a-stronger-model). |

### When a sub-agent's work is added

Before a sub-agent's work is added, the tests it wrote or changed run in its working copy - only those, each of the project's [test commands](use/checked.md#which-tests) narrowed to them (`python -m pytest -q tests/test_new.py`). They run as every test line runs: yours and your CI's test lines at every level; one the Orchestrator named through Full auto's judge at **Full auto**, on its own card below it, and in the chat you went away from only where it is ordinary work - where one is held, the card says why ([When the tests fail](use/checked.md#when-the-tests-fail)). None written: no test before adding, and its card says so; KOLONİ's check at the turn's end still runs every test. There is no command to fill in for it (0.1.7: **Test before adding** is gone), nor a button to run it (since 0.1.11).

### How the work reaches git

| Setting | What it does |
|---|---|
| **Save each sub-agent's work as a git commit** | One commit per piece of work, offered on the card once the changes are in, and only where the folder is the top of a git repository. It is always your click, never made by itself, and nothing is pushed. |

### More { #when-the-work-is-done-more }

| Setting | What it does |
|---|---|
| **Check by kind of work** | **Documents** · **Slides** · **Diagrams** · **Data** · **Pages** · **Config** · **Scripts** · **Code style and types** · **A test for the change**; all on but **Pages** and **A test for the change**, which are off unless you tick them (since 0.1.10). Under **Test and review**, after a turn that wrote such files, KOLONİ checks them without a model - links and headings, whether a diagram parses and is connected, CSV rows and notebook cells, empty slides, JSON, YAML and TOML files that parse (a `package.json`, `pyproject.toml`, GitHub workflow or Compose file in its expected shape), shell and PowerShell scripts that parse (read by their own shell, never run), the project's own ruff, eslint, tsc and mypy where it has them (each asks before it runs unasked, a yes for that line); with **Pages**, a changed page (or the running preview, for a component) in its own browser at 375, 768 and 1280 px, for console errors, sideways scrolling and accessibility - and a sure problem goes back as a fix round. **A test for the change** asks the Orchestrator once for a test where code changed and no test did, under **Tests only** too. Untick a kind to leave it unchecked; the answer then says "Not checked: slides switched off in Settings". Each box keeps what you ticked while a box changed elsewhere follows. See [Checked](use/checked.md#documents-diagrams-data-and-slides), [Pages](use/checked.md#pages) and [A test for the change](use/checked.md#a-test-for-the-change). |
| **KOLONİ's test runs at once** | How many of the test runs KOLONİ makes at a turn's end go at the same time; the rest wait their turn. 1 unless you change it, a whole number from 1 to 4. More finishes sooner and loads the machine more. The agents' own commands are not counted. See [Checked](use/checked.md#how-many-run-at-once). |
| **Test processes per run** | How many processes one of KOLONİ's test runs may start, where its runner reads it (pytest-xdist's `-n auto`). 2 unless you change it, a whole number from 1 to 16. The agents' own commands are not limited. |

## Limits and money

Two are in sight: **Monthly budget** and **Stop the work on a message over this many tokens**, a job's budget. The
rest are under **More limits**, closed until you open it; it says how many there are and how many are yours
(**· 10 settings, all at their defaults**), and stays open while one holds a value that cannot be saved - **Save** is
off until it is fixed. A provider's own limits are on its **Limits** tab (Models), and a night's limits on the **Go
away** card. **Continue gives this many more steps** is each project's: on its
[Project page](use/project-page.md#limits), under **Limits**; the note under **Steps an agent may take** links there.

| Setting | What it does |
|---|---|
| **Monthly budget** | For this calendar month's messages, in every project and in chats with no folder (all of KOLONİ: 0.1.11 added up what your projects had set), in the currency of your prices (else USD). At 80% you are told. At 100% a new message asks before its work starts. Work on a model with no price is not counted. |
| **Stop the work on a message over this many tokens** | A job's budget, in tokens: all the agents working on one message together - yours, a To-do task's, or a job's while you're away. Over it, the work stops as failed and says so: "this turn used N tokens, over the limit of M". A job tried again, or a message that goes on with it, starts from zero. Only what a model reports is counted. Empty: no limit. See [Usage](money/usage.md#a-jobs-budget). |

### More limits

| Setting | What it does |
|---|---|
| **At most this many agents at work** | Counted over all of KOLONİ's chats together, chats with no folder too (0.1.11: before, each project's own; the upgrade added them up). A new agent waits for a free place. Empty: no limit. |
| **Agents at the same time** | The most agents at work at once in one turn, counting the messages you send into it with **Send now**. 1 to 32. Each provider has its own limit too. Above 8 the page warns that this may strain this machine and your subscription. |
| **Sub-agent levels** | How deep sub-agents may open their own, from 1 to 4. |
| **Sub-agents per request** | The most sub-agents opened in one turn outside a recipe, counting the messages you send into it with **Send now**. 1 to 20. |
| **A discussion's tokens, at most** | A token budget for each discussion. Empty: no limit. Its speakers count toward the job's budget too: above that, the job stops first. See [Discussions](agents/discussions.md#when-it-ends). |
| **Candidates at most** | When you ask for Candidates in a chat, the Orchestrator decides how many to open - at most this many, each one an agent run - and a number you type with the request may not ask for more. 3 unless you change it, a whole number from 2 to 5. See [Candidates from the chat](use/candidates.md). |
| **Evolve rounds** | Rounds in all, the first one too: where a new Evolve starts - one added in the recipe editor with **+ Evolve**, or asked for in a chat with `/evolve`. Each recipe's Evolve keeps its own number. 4 unless you change it, a whole number from 2 to 6. **+ Evolve** and `/evolve` read it. |
| **Stuck after this many minutes with no progress** | In a To-do task's turn, and in a job while you're away, the Orchestrator's turn ends once nothing has moved for this long: no file of the turn changed, no agent finished its work, no failing command passed. Each of those starts the minutes again; a card waiting for you, a command or a model step under way, or an agent below the Orchestrator at work - a call of its that brings something new, not one that repeats a call with the result it had - keeps them from running out. 30 unless you change it, a whole number from 5 to 1,440. The turn fails with the reason, its work kept; a To-do task gets its fix round, then is stuck, and its chat's queue goes on. See [Step limits](agents/step-limits.md#the-orchestrator-no-step-count). In a job while you're away it holds each sub-agent too: one that moves nothing of its own work for these minutes is told once, then stopped, and its Orchestrator goes on (in a turn you started or a To-do task's, that is 10 minutes: [When an agent moves nothing](agents/step-limits.md#when-an-agent-moves-nothing)). |
| **An unattended turn runs at most (hours)** | A last resort: a To-do task's turn or a job while you're away ends after this many hours however it goes, its work kept. 8 unless you change it, a whole number from 1 to 72; empty: no limit, so a turn that keeps working (changes, agents at work, messages between agents) can run without end. |
| **Steps an agent may take** | The most model steps one sub-agent takes on a job before it stops: 25 unless you change it, a whole number from 5 to 200. Coordinators get more for their recipes. The Orchestrator counts no steps: it stops when it goes round in circles, or at its role's own limit if you set one. What **Continue** gives on top is each project's: its [Project page](use/project-page.md#limits) › Limits. What happens at the limit, and who may give more: [Step limits](agents/step-limits.md). |

## Memory and web

Its sentence says what is noted by itself and where a web search asks - in every project, and a chat with no folder
searches so too. **Also look in the memory of** is on the [Project page](use/project-page.md#memory).

| Setting | What it does |
|---|---|
| **Note what the work found, by itself** | After each message's work, a fast model writes at most three notes of what it found. One more model request after every message. Off by default. See [Memory](memory.md). |
| **Search address (SearXNG)** | Your own SearXNG server, for example `http://localhost:8888`. An agent's web search asks it first; turn on its JSON format. When it does not answer, the search goes on as below and says so. |
| **Otherwise search with** | **The built-in search first, then a CLI** or **A CLI first, then the built-in search**. |
| **Let agy search too** | Lets agy search the web. While it searches, agy is not held to its search tool: it may read files on this machine or open pages unasked. Shown with **Show experimental features** on (How agents work › More), or where it is already ticked. |

Under **More**:

| Setting | What it does |
|---|---|
| **Knowledge reads at most (files)** | Knowledge from a repository or a folder on this machine stops before it reads more files than this: 50,000 unless you change it, a whole number from 100 to 1,000,000. A learning keeps what it started with. See [Knowledge](knowledge.md#a-repository). |
| **Knowledge reads at most (MB)** | The same, in MB: 300 unless you change it, from 1 to 10,240. |

## Notifications

Its sentence says whether a desktop notification shows and when the day's summary comes. Since 0.1.11 it is one
switch for every project: on, agents in every project's chats have the notify tool, and KOLONİ's own notices - a chat
waiting for you, the budget, a sub-agent done, the Orchestrator going round in circles - come from chats with no folder
too, titled "KOLONİ" (with the project's name where the chat has a folder).

| Setting | What it does |
|---|---|
| **Show a desktop notification** | On Windows; on macOS (terminal-notifier where it is installed, else the system's own); on a Linux desktop with `notify-send`. Greyed out where none is there. Where an agent's notifications go, and what KOLONİ tells you while you are away; off, agents have no notify tool. At most 6 a minute for one chat. |
| **Send the day's summary at** | A time of day, by this computer's clock, for a daily summary of each project that had a turn that day - one notification a project, titled with its name: Usage's Today numbers for the project as text, counted from the record; no model is asked. A project with no turn that day gets none. Needs desktop notifications. If KOLONİ is closed then, it sends the summary late, when it next opens, and only for the last day it missed. |

## Voice

Its sentence says whether Auto-read is on, what it reads, and whose voice reads aloud. This browser's, for every chat: **Auto-read reads** (the whole answer or a short summary), the
**Dictation language**, **Read aloud with** the browser's own voice (its **Rate** and **Pitch**) or
**Read aloud with Gemini** (a **Gemini API key**; once one is saved, the Gemini tab's **Model**, **Voice** and **Rate**, off until then; and **How Gemini says it**), and **How the Orchestrator
speaks**. **Dictate** and **Read aloud** stay beside the message box. See [Voice](use/voice.md).

## Your data

Its sentence says what KOLONİ's data takes on this machine and how many places no agent opens.

**Export**: your KOLONİ data in one `.zip`: chats, agents, providers, memory, skills and
attachments. Not in it: your project folders (their `.koloni/` knowledge too), working copies,
logs, previews, the CLIs' own folders and the database's own backups (before an upgrade, and daily).

- **Include API keys and secrets (keep this file safe)**: without this, the keys KOLONİ stores in
  its settings and secret files you attached to a chat (a `.env`, a key file) are left out. A key that
  was ever written in a chat, in another file you attached, an agent's output or a command stays in
  the file either way, so keep the file private.
- **Export everything** starts the download.

**Restore**: "Restore only a file you exported yourself: it decides which programs KOLONİ may
start."

- **Restore from a file…** takes a `.zip` you exported.
- Nothing changes at once. The restore replaces your data the next time KOLONİ starts: close
  KOLONİ and start it again. Until then you can **Cancel** it. Your data as it was is set aside,
  not deleted.
- After a restore, what starts by itself waits until you press **Resume**. To-do tasks that waited in a chat's queue
  are back on To-do, as at any start of KOLONİ: give them to a chat again.
- If the file had no keys, the page lists the providers that need theirs again.

Under them: how much space KOLONİ's database, backups, working copies and logs take; the working
copies kept for your word - how many, what they take, and each one's chat, agent and when it was
kept, with **Discard**, which asks first and deletes that copy as its card's Discard does - or, where the copy's
folder is a link or a junction, only the link (KOLONİ
never deletes one unasked, so over 1 GB a line warns you); and
**Always blocked**, the places no agent ever opens, in every project; the list is KOLONİ's own and
cannot be changed here.

## The Project page

### New chats start with

The teams and the other folders a new chat in a project starts with: the Project page's
[New chats here start with](use/project-page.md#new-chats-here-start-with). Its level, Plan first and model:
[A new chat starts with](#a-new-chat-starts-with).

### Delete project

At the foot of the Project page: [Delete project](use/project-page.md#delete-project).

### What else is there

What belongs to one project - **Commands** (where they run, the secret variables they see), **Tests and git** (the
project map, Named by the Orchestrator, Measure command, how a team's finished branch reaches yours), **New chats here
start with**, **Memory** (also look in the memory of), **Limits** (Continue gives this many more steps), **Runs without
asking**, the folder's rules and **Delete project** - is on the [Project page](use/project-page.md), with one Save of
its own.

## Settings kept in the folder

A few project settings are also written to the folder's `.koloni/settings.json`, so they travel
with the project in git: where commands run (this machine or Docker), the Docker image and Docker's
network access. The first time, the page says "Saved in .koloni/ in this folder (kept in git)".
Secrets, your addresses and this machine's folders stay in KOLONİ only. Everything in Settings
stays in KOLONİ too: since 0.1.11 the web search order is the app's, and a `search_order` in a
folder's file is not read, asked about or written (the file is left as it is).

When a folder's settings differ from KOLONİ's (for example, after a `git pull` from another
machine), the top of the [Project page](use/project-page.md#when-the-folders-settings-differ) asks whether to use
them, with **Use them** and **Not now**.
