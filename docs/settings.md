# Settings

Settings holds what you set for KOLONİ as a whole. It is one list, the same in every project and every chat. You do not
have to set anything here to start.

To open it, press **Settings** (the gear) at the bottom of the left rail, or press Ctrl+K and type a section's name.

**Not here:**

- A chat's own permission level, **Plan first** and model are at its message box ([more](#this-chat)).
- What belongs to one project, such as the secrets its commands may see, is on its
  [Project page](use/project-page.md): click the project's name on its tab.
- Providers, models and their own limits are on the [Models](models/providers.md) page.

## One list { #one-list }

| Section | What it holds |
|---|---|
| **How agents work** | What a new chat starts with, and the language agents answer in |
| **When you're asked** | The judge of commands, what happens when you do not answer, and desktop notifications |
| **Limits and money** | The monthly budget, and how much work one message may start |
| **Memory and web** | Where a web search asks |
| **Voice** | Reading aloud, dictation and talk |
| **Your data** | Export, restore, what KOLONİ's data takes, and the link to KOLONİ |

The sections are the cells on the left, and each says in a few words how it stands. The last cell, with your project's
name, opens its [Project page](use/project-page.md).

Settings that few people change are under **Rarely needed** at the foot of a section, closed until you open it. Its
button says how many there are and which are yours.

### How a section reads { #how-a-section-reads }

- **Each row** has a name, a line that says what it does as it stands, and its control. **ⓘ** says more, with a link to
  this guide.
- **Back to …** beside a name shows when the setting is not as KOLONİ comes. It puts it back.
- **The picture on the right** shows what your settings do, for example what happens when you write in a new chat. It
  changes with them. Click a cell to go to its setting. What KOLONİ does not know, it says it does not know.

### Find a setting { #find-a-setting }

- **Find a setting**, at the top, takes plain words: `how many agents at once`, `stop spending`. What has the most of your
  words stands first, and you can change it right there. What has fewer of them is folded below. Old names work too.
- If what you look for is on another page, such as a model's tier or the theme, it names the page and takes you there. If
  nothing is found, it says so and lists the sections.
- **Ctrl+K** finds the same settings, from any page.
- **What I changed** lists only the settings that are not as KOLONİ comes.

### Saving

There is no Save button. A switch or a choice is saved as you make it. What you type is saved when you press Enter or
leave the field. Text you are still typing when the browser window closes is not saved.

- **"Saved."** at the foot of the page says what was saved. **Undo** takes back that one setting, as long as it was not
  changed again since.
- **"Not saved."** under a name means the value cannot be used, and says the rule. What you typed stays there for you to
  correct. **Esc** in the field drops it and shows the saved value.
- If KOLONİ could not save it, or did not answer for 15 seconds, the row shows the old value again, says why and what you chose, and has **Try again**.
- **Full access** asks first, each time you turn it on.

## How agents work

| Setting | What it does | At first |
|---|---|---|
| **Answer in** | The language agents write in, in every chat, the ones made before too. Pick one or type another. Empty is the language you write in; if a cheap model still answers in another one, pick yours here. KOLONİ's own screens stay in English. | The language you write in |
| **Keep this computer awake while agents work** | This computer does not fall asleep by itself while an answer or an agent is at work, or while work waits for a plan to be back. The screen may go dark. | On |

??? note "Keep this computer awake: what it does not do"

    - It cannot help when you close the lid, put the computer to sleep yourself, or the battery runs out. On battery, some
      laptops fall asleep all the same.
    - A long command an agent left running counts as work until it ends: a development server it started keeps the
      computer awake until you stop it.
    - Work that goes on by itself [when a plan is back](use/talk-while-agents-work.md#when-the-plan-is-back) keeps the computer
      awake until then, a day at most.
    - Work that only waits for your answer does not keep the computer awake, nor does a preview left on or a wait for GitHub's checks.
    - Nothing is held once the last work ends, you turn the switch off, or KOLONİ closes or crashes. Your power settings are not
      changed.
    - On Linux it needs `systemd-inhibit`, and your desktop may refuse its own **Suspend** while agents work. Where the
      system does not let KOLONİ do this, the switch cannot be used and says so.

    While it holds the computer awake, the panel of [the state](use/chat-and-canvas.md#the-top-bar) in the top bar says "Keeping
    this computer awake".

Whether the Orchestrator changes files itself is not set here: its role's Tools tiles say it. With **Run commands** still
ticked, a command of its own can change files ([Roles](agents/roles.md#a-roles-panel)).

### A new chat starts with

What each chat you start from now on begins with. Chats you already have keep their own.

| Setting | What it does | At first |
|---|---|---|
| **Permission level** | **Full auto**: commands run, and a judge looks at the risky ones. **Full access**: no judge, no card and no push question; it asks you to confirm, and is not offered while KOLONİ runs as administrator or root. See [Permissions](use/permissions.md#full-access). | Full auto |
| **Before the work starts** | **Plan first** gives you a [plan](use/plan-first.md) to approve before anything changes. **Spec and plan** asks you what is open, then gives you a [design](use/plan-first.md#spec-and-plan) to approve. | Nothing |
| **Model** | The provider and model a new chat runs on. | The provider marked **default** on the Models page |

- A Native provider's own **New chats start at** (Models page) goes before **Permission level**.
- A chat KOLONİ opens itself, or that a request from outside its page asks for, always starts at Full auto.
- In the list, **(default)** is what the provider runs on where no model is named: it follows a change of that default. The
  same model without it stays that model.
- If the chosen model cannot be used, the row says so, and a new chat starts on the Models page's default.

### Rarely needed { #how-agents-work-more }

| Setting | What it does | At first |
|---|---|---|
| **Summarise a long context at** | When a chat fills this much of the model's window, KOLONİ summarises the older part. 50 to 95%. | 75% |
| **Advisor model** | A model the Orchestrator may ask for [advice](use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work). Each ask is one request of that model. | One on another provider than the Orchestrator's, strongest tier first |
| **Advisor asks in one answer** | How many times in one answer the Orchestrator may ask an advisor on an API key. Empty: no limit. | 3 |
| **New preferences from your words** | What happens when you say in a chat how you want work done from now on. **Add them, tell me** or **Ask me first**. | Add them, tell me |

??? note "Summarise a long context: where it does not apply"

    Claude Code, Codex, Copilot and agy, run **Native** or as **One session per agent**, go on in a session of their own,
    which KOLONİ does not summarise. A CLI run step by step is not summarised either. An agy that only reads, and Claude Code or Codex on a model server of your own, is
    summarised against the number you set for its model, or else the catalogue's. See
    [Set up a CLI](models/setup-cli.md#going-on-from-the-last-turn).

??? note "Advisor: what is counted"

    The advisor sees the Orchestrator's summary and its recent steps, with secrets masked. Past the limit an ask is refused, and
    the Orchestrator decides without it. The limit counts only an advisor
    paid with an API key. It does not count one on a CLI, on a model on this machine, or on a key marked **This key is a
    plan: count no money**. Two cases spend without being counted: a plan at its limit that runs on your account's
    credits, and a CLI you logged in with an API key.

??? note "New preferences: what is added, and when you are asked"

    - **Add them, tell me** keeps one sentence of yours, word for word: in Your preferences, or for this project alone. The
      chat says so, with **Undo**. It does not count where KOLONİ decides whether a command may run until you press **Keep as mine** on the
      Memory page.
    - Anything else the Orchestrator understood waits on a card that shows its wording: several sentences, a wish in other
      words, a quoted paste.
    - **Ask me first** shows a card each time, with **This project**, **Every project** and **Not now**.
    - A wish for this task alone is not kept.

    See [Memory](memory.md#who-writes-what).

#### Slash commands

Your own commands for the message box, under **Rarely needed** where the open chat has a folder. Press **Add command** and give a
**Name**, **What it does** and the **Text it puts in the box**. You can also **Hand it to a role**, and tick **In every
project**.

## When you're asked

### Commands { #asking-and-away }

![Settings at When you're asked: at the top Find a setting and What I changed; on the left the sections as cells, each with how it stands, the project's last; in the middle Commands, at Full auto (A judge looks at commands, on, and the Judge model) and Questions (When you do not answer: The Orchestrator decides, It goes on after 5 min, and Show a desktop notification), then Rarely needed (2); on the right a picture of what happens to a command at Full auto and to a question to you](images/settings-project.png)

*Settings at **When you're asked**.*

| Setting | What it does | At first |
|---|---|---|
| **A judge looks at commands** | [Full auto's judge](use/permissions.md#full-autos-judge). At Full auto a small model looks at each command that is no read and no ordinary work. One it finds risky does not run: its row says why, and you can [ask again](use/permissions.md#not-done-this-turn) in your own words. The same switch is in the chat's level menu. | On |
| **Judge model** | The model that KOLONİ's judges ask. It also reads whether your words ask for a [push](use/permissions.md#two-keys-for-a-push). | The first of your Fast tier that can answer |
| **Ask it even if closed to agents** | On, the Judge model you choose is asked also where it, or its provider, is closed to agents. Agents still may not use it. Off, it is passed over and the page says so ([which model](use/permissions-judge.md#which-model)). | Off |

- **Off, commands run with no judge.** One that harms, or that KOLONİ found a fact about, says "not judged: Full auto's
  judge is off" on its row.
- **Where the judge cannot look, or there is no model to ask**, the command runs on its agent's own reading, and an
  ordinary push goes on the Orchestrator's own reading of your words. A force push, or one to main, is then refused. Its row says so, and the chat and Decided
  for you count such commands.
- **A few things never run**, judge on or off ([which](use/permissions.md#what-never-runs)).
- **Each look is one request** of the Judge model, on your plan where it is a CLI.
- **It does not look at a Native CLI's own tools**: the CLI's
  [own check](models/setup-cli.md#what-each-clis-own-check-does) does.

What the judge is told, and all it looks at, is in [Full auto's judge](use/permissions.md#full-autos-judge).

### Questions { #while-youre-away }

<a id="notifications"></a>

| Setting | What it does | At first |
|---|---|---|
| **When you do not answer** | What happens when you do not answer the Orchestrator's own question. **The Orchestrator decides** what can be undone; or **It waits** for you, as long as it takes. | The Orchestrator decides |
| **It goes on after** | The minutes before it decides. 0 to 1440; 0 is at once. | 5 |
| **Show a desktop notification** | KOLONİ tells you on the desktop when a chat waits for you, the budget is near or a sub-agent is done. Agents get a tool to notify you, at most 6 times a minute for one chat. | Off |

When it decides without you, it records each choice under **Decided for you**. It leaves for you what goes out or cannot
be undone: a push, a send, a delete, spending. KOLONİ's own cards, such as a secret an agent asks for or finished work,
wait for you at either choice. See
[Answering for you](automation/answering-for-you.md#when-you-are-not-at-the-screen).

Desktop notifications work on Windows, on macOS, and on a Linux desktop with `notify-send`. Where none of these is
there, the setting is greyed out.

### Rarely needed { #commands-and-secrets }

| Setting | What it does | At first |
|---|---|---|
| **Longest command** | Stops a command of an agent's that runs longer. 1 to 1440 minutes. Empty: no limit. | No limit |
| **Planted test key (canary)** | Gives commands a made-up key that no agent is told of. Whatever would send it out is refused, and the work stops: something the agent read may have told it to. | On |

- With no limit, a command that hangs runs until you stop it, or until **A background agent runs at most** ends
  it ([Known limits](reference/known-limits.md#a-command-that-hangs)).
- An agent may give its own command a shorter limit, never a longer one.
- A command that keeps running, such as a dev server, has no limit.
- A **Native** CLI runs its commands under its own limits. Codex run Native ends its answer when a command of its own runs
  a minute past the limit you set.

The secret variables that commands may see are on the [Project page](use/project-page.md#commands).

## Limits and money

| Setting | What it does | At first |
|---|---|---|
| **Monthly budget** | How much all of KOLONİ may spend this calendar month, in the currency of your prices. At 80% you are told; at 100% a new message asks first. Work on a model with no price is not counted. | None |
| **Tokens one message's work may take** | A limit for all the agents that work on one message, the answers their reports wake, and [what you write while they work](use/talk-while-agents-work.md#into-the-work). Over it, the work stops as failed and says so. A message that goes on with it starts from zero. | None |

Only what a model reports is counted. See [Usage and budgets](money/usage.md#a-jobs-budget). A provider's own limits are on
its [Limits](models/limits.md) tab.

### The team

| Setting | What it does | At first |
|---|---|---|
| **Agents at the same time** | In one answer. 1 to 32, or empty for no limit. Above 8, the page warns that it may strain this machine and your subscription. | No limit |
| **Sub-agents per request** | How many sub-agents one answer may open in all. 1 to 20, or empty for no limit: the Orchestrator then decides how many the job needs. | No limit |
| **Sub-agent levels** | How deep sub-agents may open their own. 1 to 4. | 2 |

### Rarely needed { #more-limits }

| Setting | What it does | At first |
|---|---|---|
| **Agents at work, all chats together** | In all of KOLONİ's chats. A new agent waits for a free place. | No limit |
| **Tokens of one discussion** | A limit for each [discussion](agents/discussions.md#when-it-ends). It counts toward the message's limit too. | No limit |
| **Ways at most** | How many ways the Orchestrator may open in one round of a [Best way](use/best-way.md). Each is an agent run. 2 to 5. | 3 |
| **Rounds at most** | How many rounds a [Best way](use/best-way.md#another-round) runs, the first one too. All that start in the work on one message share them. 1 to 6. | 4 |
| **Stuck after** | A background agent that moves nothing for this long is told once, then stopped. Its work is kept. 5 to 1,440 minutes. | 30 |
| **A background agent runs at most** | A last resort: a background agent is stopped after this long however it goes. Its work is kept. 1 to 72 hours. Empty: no limit. | 8 |

- Messages you send with **Send now** count in **Agents at the same time** and **Sub-agents per request**. Each provider
  has its own limit on agents too, which holds with these two empty, in all chats together
  ([At most this many agents at once](models/providers.md#the-provider-window)). Where agents wait for it, an
  Orchestrator goes before the sub-agents.
- A background agent is one that works on after the Orchestrator's answer, such as work you
  [leave running](automation/overnight.md).
- **Stuck after** does not run out while a command or model step is under way. For a CLI run Native, the hours are the only clock.
- Both clocks stop while the agent waits for you. A card asking for a secret does not stop either clock while the agent works on.
- An agent below an answer still at work is only told, after 10 minutes, and so is its opener
  ([When an agent moves nothing](agents/step-limits.md#when-an-agent-moves-nothing)).
- No agent has a limit on steps ([What stops an agent](agents/step-limits.md)).

## Memory and web

| Setting | What it does | At first |
|---|---|---|
| **Your own search (SearXNG)** | The address of your own SearXNG server, for example `http://localhost:8888`. A web search asks it first; if it does not answer, the search goes on as below and says so. Turn on its JSON format. | Empty |
| **Otherwise search with** | **A CLI first** or **The built-in first**; the other is asked if it fails. The built-in search goes through DuckDuckGo. | A CLI first |
| **Let agy search too** | Lets agy search the web. **While it searches, agy may read files on this machine or open pages unasked.** Shown where you have an agy provider. | Off |

**A search or a page read through a CLI is a model run on your plan.** It counts toward no token limit or budget of
KOLONİ's. Claude Code and Codex search; they and Copilot also read pages, and for Copilot each read is one premium
request. The run uses the provider's first **Fast** model, else its default one. If a page is not read, the next CLI
tries, which is one more run ([Read pages](tools/built-in.md#reading-a-page)).

### Rarely needed { #memory-and-web-more }

| Setting | What it does | At first |
|---|---|---|
| **Knowledge reads at most, files** | [Knowledge](knowledge.md#a-repository) from a repository or a folder stops before it reads more files. 100 to 1,000,000. | 50,000 |
| **Knowledge reads at most, size** | The same, in MB. 1 to 10,240. | 300 |

A learning that has started keeps the limits it started with.

## Voice

What each part does, and how to talk with KOLONİ, is in [Voice](use/voice.md).

For every browser on this computer:

- **What it needs**, at the top, has the speech models: **Reads aloud** and **Writes down what you say**, each with
  **Download**, **Cancel** or **Remove**.
- **Written down by**: **Automatic**, **Graphics card** or **Processor**
  ([On the graphics card](use/voice.md#on-the-graphics-card)).

For this browser only:

- **What is read**: a summary or the whole answer.
- **Voice** (one of twenty-two) and **Rate**. **Listen** reads a sample.
- **Microphone**, with **Try the microphone**.
- **Let me interrupt while it reads**.
- **When you pause, it waits**: 0.8, 1.5 or 2.5 seconds; four in the middle of a sentence.
- **How the Orchestrator speaks**: your words on its tone. Under **Rarely needed**, as **Written down by** is.

## Your data

**A backup** holds the next two, **Export everything** and **Restore from a file**.

### Export

**Export everything** (press **Export**) puts your KOLONİ data in one `.zip`: chats, agents, providers, memory, skills and attachments.

- **Not in it**: your project folders with their `.koloni/` knowledge, working copies, logs, previews, the CLIs' own
  folders, and the database's own backups.
- **Include API keys and secrets (keep this file safe)**: without this tick, the keys in KOLONİ's settings and the secret
  files you attached (a `.env`, a key file) are left out.

!!! warning "Keep the file private either way"

    A key that was ever written in a chat, in another file you attached, in a text file an agent wrote or put into the
    project, in an agent's output or in a command is in the file, ticked or not.

### Restore

"Restore only a file you exported yourself: it decides which programs KOLONİ may start."

1. At **Restore from a file** press **Choose a file**, and choose a `.zip` you exported.
2. Close KOLONİ and start it again. The restore replaces your data then. Until then you can **Cancel** it.
3. Press **Resume** when you want what starts by itself to start again.
4. If the file had no keys, give them again to the providers the page lists.

Your data as it was is set aside, not deleted.

### The link to KOLONİ { #the-link }

Each browser needs KOLONİ's link once. After that the plain address and a bookmark work in it, also after a restart.

- **Copy the link** puts it on the clipboard, to paste in another browser on this computer. Whoever has the link can use
  KOLONİ on this computer. Where the browser refuses the clipboard, the link is shown selected, for you to copy.
- **Make a new link** is for when someone else may have it. It asks first. The old one stops working at once, and your other browsers ask
  for the new one. This browser goes on, its other tabs too. The new link is also in KOLONİ's window.

### What it takes, and what stays closed

- The picture on the right shows how much space the database, backups, working copies and logs take, and what goes in an
  export.
- **Old backups** is there when KOLONİ has more than one [backup of its own database](backup-and-update.md#backups-koloni-makes-by-itself).
  **Delete old backups** asks once, with how many there are, their size, and the size and date of the newest, which
  stays. If the newest is much smaller than the largest one that would go, it may hold less, and the question says so. The
  others are deleted for good. Nothing is deleted if the newest is damaged or made by a newer KOLONİ than this one, or if
  the backups changed while it asked: then it asks again.
- **Work kept for your word** lists the working copies that wait for you, with their chat, agent and date. **Open chat**
  goes to the chat. **Throw it away** asks first, then deletes
  that copy. Where the copy's folder is a link, only the link goes. KOLONİ never deletes one by itself, and warns you
  above 1 GB.
- **Throw all away** deletes every copy in that list for good, after asking once. For many copies this can take a while.
  A copy that came since stays, and so does one whose agent or chat is at work, one being taken in, and one that cannot be
  deleted now. A copy that holds more than its card shows (a later commit, or files not saved to git) stays each time:
  open its chat to look at it first. The page says how many are left and why.
- **Places KOLONİ's own file tools never open**, closed until you open it, lists what is always blocked at Full auto. You cannot change it here. A file
  step in the system's folders on the list goes to Full auto's judge. At Full access only KOLONİ's own places stay closed,
  and a CLI run Native goes by its own check, not by this list
  ([which places](security/model.md#places-agents-never-open)).

## A chat's own settings { #this-chat }

| Setting | Where |
|---|---|
| Permission level, **Plan first**, model | At the message box ([Chat and canvas](use/chat-and-canvas.md#writing-a-message)) |
| Folders | [The project's panel](use/chat-and-canvas.md#the-folder-button), from its tab over the canvas |
| A page's scripts | Over the page's preview in the Workspace ([A page's scripts](use/workspace.md#page-scripts)) |
| Runs without asking | On the [Project page](use/project-page.md#runs-without-asking), by chat. In a chat with no folder: from its tab |

## Looking for a setting that moved? { #the-apps-sections-that-were-this-projects }

<a id="one-set-for-every-project-0111"></a><a id="when-the-work-is-done"></a><a id="test-runs"></a><a id="settings-kept-in-the-folder"></a><a id="new-chats-start-with"></a><a id="delete-project"></a>

Ctrl+K and **Find a setting** know old names too. Since 0.1.11 there is one set of settings for every project; how the upgrade
made it from your projects is in the [upgrade notes](reference/upgrade-notes.md#0111).

| Before | Now |
|---|---|
| Agents, Slash commands | How agents work |
| Notifications | When you're asked, under Questions |
| More, More limits | Rarely needed, at the foot of its section. Agents at the same time, Sub-agents per request and Sub-agent levels: Limits and money, under The team |
| Asking and away, Commands and secrets | When you're asked. The secret variables commands see: the [Project page](use/project-page.md#commands) |
| New chats start with: folders | The Project page, [New chats here start with](use/project-page.md#new-chats-here-start-with) |
| Runs without asking, This folder, Delete project | The Project page: [Runs without asking](use/project-page.md#runs-without-asking), [rules](use/project-page.md#this-folders-rules), [Delete project](use/project-page.md#delete-project) |
| Checks and git, When the work is done | Gone. The Orchestrator judges when to run the tests and have a change reviewed ([its own tools](tools/built-in.md#the-orchestrators-own-tools)) |
| KOLONİ's test runs at once, Test processes per run | Gone: KOLONİ makes no test runs of its own |
| Continue gives this many more steps | Gone, with the step limit |
| Note what the work found, by itself | Gone ([Memory](memory.md#who-writes-what)) |
| What the judge does with a command it finds risky | Gone: it is refused, and you can [ask again](use/permissions.md#not-done-this-turn) |
| `.koloni/settings.json` in a folder | Read no more, and left as it is ([upgrade notes](reference/upgrade-notes.md#021)) |
