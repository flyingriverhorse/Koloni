# KOLONİ's tools

A tool is one thing an agent can do: read a file, run a command, search the web. This page lists KOLONİ's own tools, so
you can look one up. On the left rail, **Tools** has three tabs: **KOLONİ's tools**, **Servers**
([MCP servers](mcp.md)) and **Skills** ([Skills](skills.md)).

- **To choose which role has which tool**: **Agents** › the role › **Tools** ([Roles](../agents/roles.md#what-a-role-may-do)).
  A role needs at least one, and its tiles are all it can do.
- **To switch a tool off for every agent**, the Orchestrator too: the **KOLONİ's tools** tab, [below](#the-switches).

No tool of KOLONİ's own waits for your yes on a card. In a Full auto chat, a step that leaves the ordinary goes to [Full
auto's judge](../use/permissions.md#full-autos-judge). That is a second model's reading, not a wall. In a [Full
access](../use/permissions.md#full-access) chat no judge looks. "Judged" below means that judge.

## Every tool, by group

These are the groups and names of a role's **Tools** tab.

### Files

| Tool | What it does |
|---|---|
| **List folders**, **Read files**, **Search** | Look round the project. A read outside it is judged |
| **Look at images** | Shows the agent a picture of the project, where its model takes images |
| **Write files**, **Edit files** | Create, replace or change files. **Write files** also puts [a file you attached](../use/attachments.md#put-one-into-the-project) into the project, up to 25 MB. Judged: a file that steers agents, a secret file, a file outside the project ([which](../use/permissions.md#a-file-step-outside-the-ordinary)) |
| **Show you a file** | Opens a file beside the chat, including project text files up to 256 KB. Files named like secrets stay hidden. Every agent can use it during its own work unless you turn off its [switch](#the-switches) |
| **Diagram pictures** | Draws a `.drawio` file as a PNG or SVG beside it |

**Read attached files** (code, PDF, Word) has no tile: only its [switch](#the-switches).

An agent does not write a whole file over one it has not read to its end in the same answer: it reads it first, or
changes only a part. A CLI's own write tools are not held to this.

Big files: **Write files** and **Edit files** leave a file over 1 MiB alone and make none larger, but for one you
attached. The agent is then told to use a command, which **Revert** cannot take back, or another file. **Search** skips
files over 256 KB and names up to five of them. Big binary files are left out without a word.

### Commands

| Tool | What it does |
|---|---|
| **Run commands** | Runs a line in your shell. [Some never run](../use/permissions.md#what-never-runs); risky ones are judged |

With it come two tools for a command that keeps running, such as a dev server ([Preview](../use/chat-and-canvas.md#preview)).
One reads what it printed since. It can wait for a text such as "listening on", 30 seconds unless the agent says more, 2
minutes at most. The other stops the command: the Orchestrator any of its chat, another agent only one it
started itself. Both are given in an answer to your own message.

**Read earlier output again** has no tile: only its [switch](#the-switches).

### Web

| Tool | What it does |
|---|---|
| **Search the web** | A few results with their addresses |
| **Web requests** | Calls an address and reads its answer. The site is told that `KOLONI` asks, unless the request gives its own `User-Agent`. Judged: one that sends data |
| **Read pages** | Reads one page for a question ([how](#reading-a-page)) |

### Browser { #browser }

A browser of the agents' own, not yours.

| Tool | What it does |
|---|---|
| **Open a page** | Judged: a site you marked **Ask first** ([Project page](../use/project-page.md)) |
| **Screenshots** | Pictures of the page, 1280 pixels wide and in the light theme at first. The agent can ask for 320 to 1920 pixels, and for the dark theme; the page stays so until it asks for another. It is told when the page is wider than its window. Saved in the project too, or in the agent's working copy, where one that may write files names a new `.png` |
| **Click**, **Type**, **Press keys**, **Scroll** | Use the page. Judged: a form, a sign-in, a payment, an **OK** to a site's question |
| **Read the page**, **Console** | Its text, and what it logged |

An answer can show a page before and after a change. Press either picture to see it in a wide tab.
Only screenshots KOLONİ took in this chat can appear in the answer. Other image addresses stay as text or links.
KOLONİ keeps screenshots named in answers. If the file is gone, you see the caption and “picture no longer kept”.

The browser shows a PDF of the project too: an agent that made one opens it and looks at the page.

Where a page asks “Are you sure?” or for a text, the agent presses **Cancel** unless its step says to press **OK**; what was asked and what it pressed are in the step's result.

A page there starts no program on your computer: an address for one, such as `mailto:` or `tel:`, is not opened. The agent is told the address, and that the page is gone until it opens it again. When you want the program itself, an agent opens it with [**Open a program**](computer.md).

### Computer

**Windows, and a Mac as [Experimental](computer.md#mac).** The programs open on your computer. What an agent may do there, and how to stop it, is on
[Your computer](computer.md).

| Tool | What it does |
|---|---|
| **Open windows**, **Look at a window**, **Read a window** | See what is open and what is in it |
| **Press**, **Write**, **Press keys**, **Scroll**, **Move windows** | Use a window |
| **Open a program** | Only for a role with **Run commands** |

### Team

| Tool | What it does |
|---|---|
| **Notify you** | Sends a message to where you set notifications to go |
| **Open sub-agents** | Gives a task to another agent |
| **New skills** | Adds a skill. Judged, and so are its scripts at each run until you let them run |
| **Ask questions** | The Orchestrator's come to you; an agent's go to the Orchestrator |
| **Message agents**, **Discussions** | Agents can send a message using the name and short ID on a report, such as `Coder 2 #e9c744`, or join [discussions](../agents/discussions.md) |
| **Leave notes**, **Read notes** | One notebook that the agents of an answer share. You read it on the chat's **Talk** tab |

### To-do

| Tool | What it does |
|---|---|
| **Read the To-do list** | All of it, or the open tasks, one status, one story |
| **Add tasks**, **Change tasks** | Act at once. Each is a row of [Decided for you](../use/decisions.md) |

**Change tasks** sets a task's title, detail, what makes it done, priority, kind and status. Done needs its evidence. It
can open again a task you marked done. None of these starts work. More: [Follow-up tasks](../automation/todo.md#follow-up-tasks).

### Memory

| Tool | What it does |
|---|---|
| **Remember** | Keeps one sentence about what the agent learned, by itself ([when](../memory.md#who-writes-what)) |
| **Recall** | Opens what stands behind a sentence, and looks in the project's memory, earlier messages and what the project has [learned](../knowledge.md#how-agents-look-things-up) |

## What leaves your computer

Whatever an agent reads goes to the provider of its model, unless that model runs on your own machine. Beyond that:

| Tool | What is sent, and where |
|---|---|
| **Search the web** | The search words, to your own SearXNG if you set one, to a CLI's search, or to DuckDuckGo |
| **Web requests** | The request, to the address |
| **Read pages** | The address and the question, to the vendor of the CLI that reads it (Anthropic, OpenAI or GitHub) |
| **Browser** | What the page itself loads, and what the agent types there |
| **Look at a window**, **Read a window** | The window's picture or text, to the provider of the agent's model |
| **Notify you** | The message, to the address you set |
| **New skills** | A request to GitHub, for a skill from there |
| **Run commands** | Whatever the command sends (`git push`, `curl`, an installer) |
| Tools of an [MCP server](mcp.md) | What the agent passes, to that server |

## The KOLONİ's tools tab

![The KOLONİ's tools tab: six pictures side by side - Files, Run commands, Look at your app, Look things up, Use this computer, Work together. Look things up is open: its three tools are listed under it, each with a switch](../images/tools-koloni.png)

### The pictures { #the-cells }

Six pictures show what agents can do with KOLONİ's own tools. Each says how many tools it has. Press one, and every tool
in it is listed under the pictures. One is always open, **Files** at first.

Which agents may use a tool is chosen on the **Agents** page. The link over the pictures opens it.

| Picture | Groups of a role's **Tools** tab |
|---|---|
| **Files** | Files |
| **Run commands** | Commands |
| **Look at your app** | Browser |
| **Look things up** | Web |
| **Use this computer** (Windows, Mac) | Computer, and [where it works](computer.md#behind-or-in-front) |
| **Work together** | Team, To-do, Memory |

A picture says how many of its tools are switched off. It turns grey and says "Switched off for every agent" when all of
them are. On a Mac, **Use this computer**
says when a permission is missing.

The search over the page opens the first picture that has the tool and marks it there. Each other picture that has a match
says how many.

A tool this page has no picture for stands under the list, in **Other tools**.

### The switches

Every tool has a switch at its row. Switched off, a tool is given to no agent, the Orchestrator included, whatever its
role says. The role keeps its tile, which then says **off on the Tools page**, and has the tool back when you switch it on.

- **When it counts.** At the next step of an agent at work. A CLI is given its tools as it starts: one of KOLONİ's
  switched off later is refused when called, one of the CLI's own goes with its next answer. A tool switched on again
  comes back with the next answer, or the next agent opened.
- **What the agent is told.** Which tools it would have now are off in every project, to use what it still has, not to
  get round a switch with a command, to say so where the task needed one, and to keep nothing of it in Memory.
- **One tool has no switch:** the one the **Orchestrator** judges a To-do task with (`assess_task`). It has no tile
  on any role either.

Some switches do more than take their own tool:

| Switched off | What else it means |
|---|---|
| **Search the web** | A CLI's own web search goes too |
| **Web requests** | **Read pages** goes with it, and so do a CLI's own page reads |
| **Read pages** | A CLI's own page reads go too |
| **Run commands** | **Open a program** goes with it. No tests, builds or git by command, and no new server. In the answer at work, a command that already runs can still be read and stopped |
| **Write files** and **Edit files**, both | No agent has a tool that changes a file. It is told not to do it with a command either, but no code stops one: switch **Run commands** off too for that |
| **Open sub-agents** | The Orchestrator works alone. It opens no agent, for a discussion neither, and sends none that has finished back to work. It takes no agent's work in (the buttons on a card still do) and tries nothing several ways: [Best way](../use/best-way.md) cannot start. An agent already at work goes on: the Orchestrator can still see it, write to it and stop it. Of [its own tools](#the-orchestrators-own-tools) it keeps all but those marked *. The same holds where only the Orchestrator's tile is unticked, but then **Discussions** still opens the agents it names |
| **Message agents** | A sub-agent's question to the Orchestrator is not answered while it works: it is told to ask in its reply |
| **Ask questions** | The Orchestrator decides by itself and says in its answer what it decided |
| **Use this computer** (Windows, Mac) | Every tool of the group **Computer** goes |
| **Look at a window**, **Read a window** (Windows, Mac) | A click or a key brings back no picture, or no reading. With both off it says only what was done |
| **Light at the screen's edges** (Windows, Mac) | Only the light goes. The bar with Stop still shows |

A tool that is off because of another switch says so at its row, **off with Web requests**, and its own switch waits.

While **Search the web** or **Web requests** is off, a command that KOLONİ sees would reach the internet (`curl`, `git
clone`, an `https` address) is not run. Its row says "Not run: web access is off on the Tools page …".

!!! warning "Codex run Native at Full auto is only told"
    On Windows, with its older sandbox, its commands still reach the internet while the web is off here
    ([its own check](../use/permissions.md#codexs-own-check)).

??? note "CLIs run Native"
    A CLI run **Native** (Claude Code, Codex, Copilot, agy) uses its own file and command tools. A switch here takes those
    of the same kind too. One that starts again, to go on after its report, goes by the switches as they are then.

    - **Run commands** off: it runs none of its own either.
    - **Write files** or **Edit files** off: Claude Code, Copilot and agy lose their own of that kind and keep the other.
      Both off: none of them writes.
    - With any of the three off, Codex works in its read-only sandbox and writes with those of KOLONİ's tools that are
      left. Copilot and agy do so with **Run commands** off.
    - **Read files**, **List folders** or **Search** off: Claude Code, Copilot and agy lose their own of that kind. Claude Code
      finds files by name with one tool that belongs to **List folders** and **Search** both: it goes when both are off.
    - **Search the web** off: Codex is started without its own search. That it obeys
      is not measured.
    - The web and **Open sub-agents** go in the same way where only a role's own tile is empty ([Tiles on a Native
      CLI](../agents/roles.md#tiles-on-a-native-cli)).
    - **Open sub-agents** off: Claude Code and agy open none of their own. Claude Code keeps the one that reads a web page,
      while **Read pages** is on. Copilot is not given the roles you let run inside it. Codex opens none of its own here
      in any case.

    What a switch cannot take:

    - While **Run commands** is on, a command can still read, write or list a file. The agent is told not to get round a
      switch so, but no code stops it.
    - Codex has no tool of its own to read with, only commands. With **Run commands** off it reads with KOLONİ's **Read
      files**, **List folders** and **Search**, and with nothing where those are off too.
    - Copilot lists a folder with the tool it reads a file with: it goes with **Read files**, not with **List folders**.
    - **Look at images** off: Claude Code, Copilot and agy can still open a picture as a file, while **Read files** is on.
    - An agy agent that only reads does not ask KOLONİ about its own tools: the switches for reading, the web and **Open
      sub-agents** do not take those from it.
    - agy's own browser goes with **Web requests** or **Read pages**, not with the tools of **Look at your app**.

    Beside its own tools it is given KOLONİ's browser, **Diagram pictures**, **Show you a file** and, on Windows and a
    Mac, the computer tools, by the same rules as any agent. A browser step that is judged goes to KOLONİ's judge, not to
    the CLI's own check. A site not marked **Ask first** opens with nobody looking, beside Codex's sandbox too.

    An agent that may run commands is also given a tool to start a server that stays on, and the two above to read
    and stop it ([Preview](../use/chat-and-canvas.md#preview)).

    Copilot run Native has no web tool of its own here. It is given KOLONİ's **Search the web**, **Web requests** and
    **Read pages** where its role has them.

## Reading a page { #reading-a-page }

**Read pages** (`read_page`) takes an address and a question. One of your CLIs reads the page and answers. What the agent gets
is what that model made of the page, marked as data from the web, not the page's own text.

1. **Claude Code** reads first, then **Codex**, then **GitHub Copilot**. agy reads no pages here.
2. It runs on the provider's first **Fast** model you left on, else its default, else the first model you left on. A
   provider with none reads nothing.
3. Where no CLI can read it, or the address holds what looks like a secret (`key=`, `token=`), KOLONİ fetches the page
   itself and says so. When one gives up after more than 45 seconds, no other CLI is asked: KOLONİ fetches the page.

A CLI's answer counts only if it read that very address. The moment it does something else, it is stopped. An address on
this machine or in your network is refused.

!!! warning "Each read is a model run on your plan"
    These runs count toward no token limit or budget of KOLONİ's, and KOLONİ does not limit how many there are. **Each
    read by Copilot is one premium request**, more on a model with a multiplier, whether its answer counts or not. If
    Copilot is your only CLI that can read, take **Read pages** off the role, or set up Claude Code or Codex.

A search a CLI answered names that CLI. Copilot does not search here.

## The Orchestrator's own tools { #the-orchestrators-own-tools }

The Orchestrator has these besides its tiles. No sub-agent has them. Those marked * are about agents it opens: they go
where it may open none ([Open sub-agents](#the-switches)).

| Tool | What it does |
|---|---|
| **take_in** * | Takes an agent's finished work into the project ([below](#take-in)) |
| **git** | Status, commit, branch, push, pull request and more ([Source Control](../use/source-control.md#the-orchestrators-git-tool)). Only in a git project |
| **watch_ci** | Waits for GitHub's checks ([below](#waiting-for-githubs-checks)) |
| **learn_source** | Has a source you name learned in the background ([Ask for it in the chat](../knowledge.md#ask-for-it-in-the-chat)). Its [switch](#the-switches) is **Learn a source from the chat** |
| **read_status** | Reads KOLONİ's records of this project: what waits for you, work not taken in, the month's spend, the newest 10 decisions. Reads neither git nor the network. Needs a To-do tool |
| **agents_at_work** | Who is at work in the chat, since when, and what each waits for |
| **stop_agent** | Stops one agent it opened in this chat. That agent's work stays on its branch and waits on its card; in the project itself, what it wrote stays |
| **update_plan** | Shows the steps of a job and tells the Orchestrator how many are done and which went back to waiting |
| **mark_findings** * | Says what became of what an agent found: mended, or left and why. You see it [beside each finding](../use/chat-and-canvas.md#what-an-agent-found) |
| **agree_first** | Puts its plan or design on a card for you to approve, or turns [Spec and plan](../use/plan-first.md#in-words) on, where you asked for it |
| **start_plan** | Starts the work of a plan that waits, where [your message approves it](../use/plan-first.md#approve-in-words). Only there with Plan first on |
| **try_ways** * | Starts a [Best way](../use/best-way.md#in-words), where you asked for it in words, and says in the chat [what the ways are judged by](../use/best-way.md#what-it-looks-for) |
| **open_folder** | In a chat with no folder, in answer to your own message: makes or opens a folder and [goes on there](../use/chat-and-canvas.md#a-folder-by-asking) |
| **close_role** * | Closes a [role you switched off](../agents/roles.md#the-roles) again in this chat, when you say not to use it any more. Only there where you named one |
| **ask_advisor** | Asks a second model for advice: your **Advisor model**, else another provider's. Paid per token, three times an answer unless you set otherwise |
| **note_decision** | Writes a decision it took to **Decided for you** |
| **tell_user** | Answers you, or writes you a question, while it works on: you read it at once, word for word ([Talk while agents work](../use/talk-while-agents-work.md#send-now-and-after-this-turn)) |
| **canvas** | Draws on your Canvas what is clearer seen than told, such as a comparison, a flow or a [chart that follows a file](../use/chat-and-canvas.md#charts), and reads what you put there ([Drawings and notes](../use/chat-and-canvas.md#drawings)) |
| **suggest_preference** | Keeps a sentence of yours as a preference, for this project or for all, as you set it |
| **note_model** | Writes what you say of a model into its note ([Tiers](../models/tiers.md#how-the-orchestrator-chooses)) |

**Agents in the background.** An agent the Orchestrator opens in a chat you write to works on while the answer ends. Its
report wakes the next answer. A command can run in the background too, and the Orchestrator can ask to be told when it
has printed nothing for a while ([Talk while agents work](../use/talk-while-agents-work.md#agents-in-the-background)).

**Tests.** KOLONİ runs no tests by itself. The Orchestrator does, with **Run commands**, when it judges them worth
running: your test command on the [project map](../use/project-page.md#tests-and-git), else as the project's files say.
Its answer says what ran, how it ended and what did not run. "Run the tests" makes it run them. "If the tests pass,
commit it" makes it commit only if every test command passed.

**A look at the result.** Whoever changes something that can be seen or used, the Orchestrator or an agent, is told to look
at it before calling it done: a page in a wide and a narrow window, light and dark, its buttons pressed; a program by using
it; a picture or a deck by opening it; an API by a real request. A program with a window is
[opened on your computer](computer.md) without asking you, where the tools for that are on. A small change gets a small look, and the answer says what
nobody could look at. Anything new that shows on the screen or on paper, be it one box or one list, the Orchestrator is told to
have a [Tester](../agents/roles.md) use as you would; a small edit needs none. These are words to a model: KOLONİ does not check that it looked.

## Taking work in { #take-in }

An agent opened in a chat works on a branch of its own. Its finished work waits on a card, **Put README.md into
your folder?** You can press the card's buttons, or leave it to the Orchestrator. It takes work in with `take_in` when it
judges it ready, unless you said you want to look first ([Sub-agents](../use/permissions.md#sub-agents)).

| You say | What `take_in` does |
|---|---|
| "merge it" (also the default) | The branch goes into the branch the card names, as one commit |
| "open a pull request for it" | The branch is pushed to GitHub as one commit and a pull request opened. Nothing is merged here |
| "drop that branch" | Nothing enters the project. The branch stays in git; only its working folder goes, with what git ignores there |
| "bring that work back" | Work it threw away waits on its card again, as it was. Nothing enters the project |
| "merge it with the message: Add slugify" | As above, with your words |

To take merged work out again, say "take that back": the **git** tool reverts it with a new commit ([Taking work
back](../use/chat-and-canvas.md#taking-work-back)).

The card then says **Taken in by the Orchestrator**, on whose judgement or by which words of yours, and it is a row of
[Decided for you](../use/decisions.md). KOLONİ does not check the words it quotes.

**A pull request needs your word.** The judge reads whether your own words in this chat ask for a push or a pull request of this work
([one key for a push](../use/permissions.md#two-keys-for-a-push)). Where the judge cannot look, the push goes on the
Orchestrator's own reading, and its row says so.

**Tests decide nothing here by code.** The agent's report says which tests it ran. If you want work in only when they
pass, say so: the Orchestrator then leaves work whose tests failed or did not run. It runs the project's tests once
the work is in, and takes it out again if they fail.

**What it leaves to you.** `take_in` answers `WAITS`, and the card stays yours, for:

- a file held back because it holds a secret KOLONİ knows, or an agent that was given a secret while it worked;
- a file that clashes with your own change, a link or a submodule;
- a file that steers agents, except an instruction file or one under `.github/`, which it may take in.

The first holds a pull request and a discard too; the others do not. Nothing is merged while the agent is at work
again, while uncommitted changes are in the way, or where the branch does not merge cleanly.

**With no commit.** Where a merge waits for uncommitted changes, it may put the work into your folder with no
commit: only where every file the agent changed is still as the agent began from. **Undo** on the card takes it out again
([Put in uncommitted](../use/workspace.md#put-in-uncommitted)).

A file only **named** like a secret (`.env`, a `.pem`) is no hold. The Orchestrator is told the names first, and its next call
goes on. A lockfile at the project's root is no hold either; you are told that the agent's install may have emptied linked folders such
as `node_modules`.

??? note "What the first word of its answer means"
    | Answer | Meaning |
    |---|---|
    | `MERGED 3f2a91c` | It is in, as that one commit |
    | `MERGED` with no commit | Your branch held all of it already |
    | `PUT IN` | It is in your folder, with no commit |
    | `PULL REQUEST` | Pushed, and the pull request is open |
    | `PUSHED` | Pushed, but no pull request was opened. The next call opens it without a second push |
    | `DISCARDED` | Left out of the project. Its branch, or its folder, is kept |
    | `ALREADY IN`, `ALREADY DONE`, `DECIDED` | It was settled before, by the Orchestrator or by you |
    | `WAITS` | Nothing was done, and why |

??? note "Before a pull request is sent"
    `take_in` stops with `WAITS`, and asks nobody, where your project left the branch the card was made for, where you have
    commits or a stash that origin lacks, where the branch began from uncommitted work, or where git's settings changed. Commit and push yours first, or press **Open pull request** on the card.

    The judge is told of files under `.github/`, because GitHub may run them.

??? note "The message and the title"
    Without your words the Orchestrator writes one line of what the work does. If it gives none, KOLONİ uses "Merge
    koloni/coder-3f2a91:" and the task's first line. A pull request's description begins with what KOLONİ knows: the
    agent, its branch, the files changed. Secrets KOLONİ knows, and what looks like a token, are masked. A title has at
    most 200 characters, a description 20,000.

    The Orchestrator is told to write no `@name` and no "closes #12" unless you ask, since GitHub acts on them at once. No
    code holds it to that.

??? note "Uncommitted changes in the way"
    The answer says whose they are, and whether the work could go in with no commit. The Orchestrator commits its own and tries again. In a file that holds both, it can
    commit only its own lines ([how](../use/source-control.md#the-orchestrators-git-tool)). Yours are yours to commit
    first. Where KOLONİ cannot tell, it says so.

## Waiting for GitHub's checks

With **watch_ci** the Orchestrator waits for GitHub's checks after a push, without a model step. It needs `gh` installed and
signed in, and the project's origin on github.com.

1. It names a pull request or a branch; with neither, the project's branch is watched.
2. A line in the chat shows it: "Watching GitHub's checks of #12 · 8 of 49 done", with a **Stop** of its own. You can
   write on meanwhile.
3. When the checks end, the result comes into the chat. If no answer is running, it starts one.

| Result | Meaning |
|---|---|
| `CI: green` | Every check passed or was skipped |
| `CI: red` | One failed or was cancelled. The end of the log of at most two failed jobs is with it |
| `CI: still running` | The 3 hours are over, or it could not be settled |
| `CI: none` | GitHub lists no check for the commit |
| `CI: not read` | `gh` gave no good answer for 15 minutes |

**Until it is green.** Say "fix it until GitHub is green and push each fix". The Orchestrator then finds out why, fixes, pushes
and watches again. Each push needs [your word](../use/permissions.md#two-keys-for-a-push): if you asked for the fix but
not for the push, the push waits for you. After a restart of KOLONİ it waits too. If you only asked how the tests ended, it tells you and changes
nothing. Merging the pull request stays yours to ask for.

**Stop** on the answer leaves the watch running. **Stop everything** ends it, and so does KOLONİ's own stop of the answer (over
its token limit, say). A watch you stop starts no answer. Nor does a result that came while the answer you stopped was at
work: the answer to your next message gets it.

??? note "Limits and special cases"
    - KOLONİ asks GitHub every 30 seconds, for at most 3 hours. A chat has at most five watches.
    - Green is not said at once: a minute must pass after the first look, and where the project has GitHub Actions for
      pull requests, one of their jobs must be listed. After half an hour with none, the result says so.
    - A later push to a watched pull request is watched in place of the one before. A branch with no pull request is
      watched by the commit it had.
    - For a commit not pushed yet, the branch's last commit on origin is watched, and the Orchestrator is told which.
    - For a pull request that conflicts with its base, GitHub starts no pull request checks, and KOLONİ says so. The
      Orchestrator [can settle it](../use/source-control.md#a-pull-request-that-conflicts-with-main).
    - A watch goes on after a restart, and a result that came just before it wakes its answer then. A secret you gave for
      the message does not go on, so a failed job's log is then left out and its link given.
    - A sub-agent, a To-do task's answer and an answer that works in a copy have no **watch_ci**.
    - What GitHub says is data to the agent, never your word, and it is masked as a command's output is.
