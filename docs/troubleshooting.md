# Troubleshooting and FAQ

Find the message you see, or the thing that does not work. Messages are given as KOLONİ shows them; text in `{braces}` is
filled in by KOLONİ.

Something with your voice, or with an agent on your computer? See [Voice](use/voice.md#when-something-is-wrong) and
[Your computer](tools/computer.md#if-something-does-not-work).

## Starting and opening

**"Open KOLONİ from the link in its window"**
: This browser has no key for KOLONİ, or an old one: KOLONİ was not opened in it yet (a private window counts, and so does
  `localhost` in place of `127.0.0.1`), its site data was cleared, or a [new link](settings.md#the-link) was made. Copy the
  link in KOLONİ's window (`KOLONİ is open at http://127.0.0.1:8790/#key=…`) and paste it there. If KOLONİ is open in
  another browser, copy it there instead: Settings › **Your data** › **Copy the link**. A restart alone does not ask for it.

**"KOLONİ cannot reach its server"**
: Check that KOLONİ still runs in its window, then press **Try again**.

**"This page could not be shown"**
: Often the page and the server are different versions, right after an update. Restart KOLONİ, then press **Reload**. The
  other pages still work.

**The port is already in use**
: The error comes from the system. Another KOLONİ, or another program, uses port 8790. Start KOLONİ on
  [another port](getting-started/install.md#another-port), with its own `KOLONI_RUNTIME_ROOT`.

**"KOLONİ serves your keys and files with no TLS: bind to this machine (KOLONI_HOST=… is not), or run the image."**
: `KOLONI_HOST` names an address other than this computer. Use `127.0.0.1` (the default) or `localhost`, or run the
  Docker image.

**"KOLONİ can take no more connections (its listening socket broke): it closes. Start it again."**
: On Windows, in KOLONİ's window and its log. The system took away the socket KOLONİ listens on. KOLONİ ended its agents'
  work in order, as with Ctrl+C. Start it again.

## Updating

The update script stops at the first problem and prints `update: {why} - stopped, nothing after it ran.`

| `{why}` | What to do |
|---|---|
| `tracked files have uncommitted changes: commit or stash them first` | Commit or stash your changes to KOLONİ's files. |
| `something answers on 127.0.0.1:{port} - stop KOLONİ first (Ctrl+C in its window)` | Stop KOLONİ. |
| `this folder is not a git checkout; update it with git first (git clone)` | KOLONİ's folder must come from `git clone`. |
| `this is a linked working copy; run the update in the main checkout` | Run it in the main KOLONİ folder. |
| `{step} failed` | That step's own output says why. |

Then run it again.

## Models

**"{Provider} isn't answering at {address}."**
: The model server does not answer. Start it (one on this computer: Models → the provider → **Server**), or press **Pick
  another model**. A message that failed for this has **Set up an AI model**, which leads to the first
  steps. **Details** lists each provider that is down; **✕** hides the bar until something else goes wrong.

**"{Role} can't run: {why}"**
: The role's model is not one its provider may run, or the provider cannot be opened here. Pick another model for the role
  on the Agents page, or change the provider's list on the Models page.

**"{Provider} has no model it may run with by default."**
: Open the provider on the Models page and check its **Default model**.

**"{model} does not support tool calls; chat works, file tools are off."**
: Pick a model that supports tool calls. For llama.cpp, start `llama-server` with `--jinja`.

### CLIs

**The Setup box says "Not installed" or "Not signed in"**
: Run the command it shows in your own terminal, then press **Check again**. Installed, and still not found? Fill
  in **Path to the command** ([how to find it](models/setup-cli.md#the-setup-box)).

**"The {command} command was found. It was not run, so sign-in is not checked."**
: This is what **Test** says for a CLI. **Try a real run** checks sign-in too; it counts against your plan.

**"Claude Code's own check is not available here: …"** (or Copilot's, or agy's), **"Codex could not be started on its own sandbox and review here: …"**
: The provider runs **Native**, and this account, CLI version or model server does not have the CLI's own check, so nothing
  ran. On the provider's **Connection** tab set **How it runs** to **One session per agent, with KOLONİ's tools** and
  **Save**: KOLONİ's judge looks then. Or use Full access in that chat. See
  [How it runs](models/setup-cli.md#how-it-runs).

**"{CLI} {version} could not be asked before it acts ({why}); run it as a session instead"**
: With its own tools a CLI runs only if it asks KOLONİ before each one (Codex at Full auto, on its own sandbox and review,
  does not have to). This one did not ask, so nothing ran. Set **How it runs** to **One session per agent, with KOLONİ's
  tools**.

**"Codex could not be started: it has no sandbox here to write and run commands in. …"**
: On Windows, a Codex run **Native** with **Sign-in: Its own for KOLONİ**. Update Windows 11, or set **How it
  runs** to **One session per agent, with KOLONİ's tools**, which needs no sandbox. See [Codex](models/setup-cli.md#codex).

**`python` in a native Codex on Windows says "The file cannot be accessed by the system"**
: Python is not installed, or only Windows' placeholder for it is found. Use the project's `.venv`, or install Python.

**"Copilot can't use {model} on your account: pick another model"**, or **"… from --model flag is not available."**
: Your Copilot account or CLI does not take this model, though a list offered it. KOLONİ switches it off on the provider's
  **Models** tab and asks your account again. Pick another model.

**"not on your Copilot plan now: Copilot's own list does not offer it"**
: Your plan no longer lists this model, or your premium requests or AI credits are used up. KOLONİ switches it on again once
  your account lists it; one you switched off yourself stays off. See
  [Copilot on your GitHub account](models/copilot.md#models).

**Tokens show as "–" or "unknown" for a CLI**
: KOLONİ counts only what a CLI reports, and estimates none. [What each CLI says](money/usage.md#what-each-cli-says) lists
  which numbers each gives. A CLI on a plan has no cost of KOLONİ's counting either: look at its
  [plan meter](money/usage.md#plan-meters).

**"could not work: Codex kept trying its own tools, which are off when it runs one step at a time …"**
: Codex runs one step at a time in a discussion, and on a Codex version KOLONİ has not measured (its card says "not
  measured; running the old way"). It tried its own tools three steps in a row, and KOLONİ ended the agent. Update Codex, or
  set **How it runs** to **Native**. For a reviewer it begins "could not review: …".

## When an answer fails { #when-a-turn-fails }

A failed answer shows **"Run failed: {Provider}: {reason}."** with a next step under it:

| Reason | What to do |
|---|---|
| not signed in, or its key was refused | Sign in again, or pick another model. For a CLI on your plan, **Open Setup** opens its [Setup box](models/setup-cli.md#the-setup-box). |
| not installed on this machine | Install it, or check its path in the provider. **Open Setup** shows the command. |
| the CLI stopped without finishing, or it ended without an answer | Send the message again. The programs the CLI started ended with it. |
| model server unreachable | Check that the model server is running, or pick another model. |
| no model provider is set up | Add one on the Models page. |

**"Codex's plan is used up; it is back at 14:00."**
: A plan at its limit, or an account out of credits, is no failure, so nothing is red. One line says it for each plan
  and answer: which agents went on with another model, which did not finish, and whether any was opened since. No time
  stands there where the provider named none. Where the Orchestrator itself stopped, wait until the plan is back or pick
  another model, then write "go on": [the work carries on where it stopped](use/talk-while-agents-work.md#go-on). The CLI's own
  words are folded under the line, and an agent's are in its window.

**"model server did not start answering within {seconds} seconds"**
: A large local model can be slow to load. Raise `KOLONI_MODEL_FIRST_TOKEN_SECONDS` (900) before you start KOLONİ.

**"model server sent nothing for {seconds} seconds"**
: The model stopped in the middle of an answer. If yours pauses for long, raise `KOLONI_MODEL_STALL_SECONDS` (120).

**"the model server's connection closed before the answer was over"**
: What came stays in the chat, and it is not the whole answer. Send "go on". If it comes back, look at the server's own log:
  it may have crashed or run out of memory. A server that never says how its answers end cannot be told apart, and its
  half answer looks like a whole one.

**"Interrupted by a server restart. Send a message to continue."**
: KOLONİ stopped while the answer ran. Nothing is run again by itself.

**"Not sent: KOLONİ restarted"**
: Your message was still queued, and never reached the Orchestrator. Press **Send** under it.

### An agent that gets nowhere

**"KOLONİ counted of Coder's work: …"**, **"KOLONİ: nothing of Coder's work moved for 10 minutes."**
: A note to the agent that opened Coder. Nothing was stopped: that agent decides, and you have **Stop** on Coder's box. See
  [What stops an agent](agents/step-limits.md#when-an-agent-goes-round-in-circles).

**"stopped: nothing of its work moved for {minutes} minutes"**
: An agent working in the background changed no file, passed no failing command, opened no agent and learned nothing new,
  for the minutes of **Stuck after**, twice. See
  [When an agent moves nothing](agents/step-limits.md#when-an-agent-moves-nothing).

??? note "Messages only old chats show"

    - **`step_limit`**, **"stopped at its role's limit of {limit} steps"**, **"Stopped after the {n} steps it was given"**,
      **"{name} came to its limit of {taken} steps before its work was done."**: a chat from before 0.2.0. There is no step
      limit any more, and its cards cannot be answered. Send a message to go on.
    - **"stopped going round in circles: …"**, or a "Go on / Stop here" card: a chat from before 0.2.1. KOLONİ stops no agent
      for that now. Read its last calls, then say in a new message what to do differently.
    - **"{name}: Qoder is no longer supported (0.1.8) …"**: pick another model for the chat or the role, then delete the
      Qoder provider on the Models page ([more](models/setup-cli.md#qoder-is-no-longer-supported)).

## Money

**"Over this month's budget. Send it anyway?"**
: Press **Go on anyway**, or **Cancel**. The budget is all of KOLONİ's; change it under Settings › **Limits and money**. A
  provider's own limit asks the same way ("Over {provider}'s limit of …"); change it on the provider's **Limits** tab.

## Commands

**An agent's command did not run**
: No command waits on a card. Its row says which of these it was:

    - **"KOLONİ's judge refused: …"**: Full auto's judge found it risky. To have it run, ask again in your own words, naming
      it ("yes, delete `build/` now"). See [A refused command](use/permissions.md#not-done-this-turn). For a push, say
      "push it".
    - **"Not run: …"**: one of the few things KOLONİ never runs, whatever anyone says, such as shutting the computer down, a
      stop of KOLONİ itself, a path in KOLONİ's own data, or the internet while web access is off. The list is under
      [What never runs](use/permissions.md#what-never-runs). Do it yourself if you mean it.
    - **"Not run: what it names changed after KOLONİ's judge looked"**, or "the user wrote while KOLONİ's judge was reading":
      the agent was told to run it again if it still needs it.
    - **"it has more than 4,096 words that may be paths, or is longer than 16,000 characters: …"**: the agent was
      told to split it, and to put a long script into a file and run that.

    A CLI run **Native** goes by [its own check](models/setup-cli.md#how-it-runs), and its row says "Not run: refused by …" with that check's name.

## Taking work in

**"main and {agent} both changed {files}, and git cannot put the two together."**
: The branch and your project changed the same lines. Ask the Orchestrator to have the agent settle it: it puts the files together
  on its branch, and its next card goes in. Or merge it yourself with git, or press **Throw it away**.

**"Your folder has changes that are not committed: {files}"**
: Press **Put in uncommitted** on the card, where it is offered: the agent's changes go in with no commit
  ([how](use/workspace.md#put-in-uncommitted)). Or commit, stash or unstage your changes to those files, then press **Put it in**.

**"git's lock file is in the way: {file} - if no git is running in this repository now, delete that file (KOLONİ does not) and try again."**
: A git that was cut off left the file behind, and every later commit fails. Look that no git command, editor or other
  program works in the repository. Then delete the file the message names, and try again. No work is lost meanwhile.

**"Changed in your project since - Put it in leaves these: copy what you want by hand from {folder}"**
: On a card of work kept as files: your project changed those files too, so **Put it in** does not write over them. Copy what
  you want from the folder before you press **Throw it away**.

## Folders

**"{path} cannot be opened as a folder: {why}"**
: Some places are never opened: a drive's root, a folder that holds your secrets (such as `.ssh` or a CLI's settings),
  KOLONİ's own folder, and network paths. The folder browser marks them "always blocked". Pick a folder inside your
  projects.

## Restore

**"not restored: {why}"**
: The file is not a KOLONİ export, was made by a newer KOLONİ (update first), or is damaged.

**"A restore could not be applied at the last start: it is kept in {path}, and KOLONİ's log says why."**
: Your data was not replaced. The log is `runtime/logs/koloni.log`.

## This guide

**"The guide is not built yet"**
: Run the commands that page shows in KOLONİ's folder, then reload. See
  [This guide inside KOLONİ](getting-started/install.md#this-guide-inside-koloni).

??? note "In your own copy of KOLONİ on GitHub, the guide is not published"

    The Guide workflow builds the guide and pushes it to the `gh-pages` branch. It publishes by itself only once the
    repository variable `PAGES_ENABLED` is `true` (a run by hand always publishes). The site shows only after Settings →
    Pages → **Deploy from a branch**, `gh-pages`, `/ (root)`. A broken link or anchor fails the build, and nothing is
    published.

## FAQ

**Is anything on screen simulated?**
No. The canvas, the agents and the usage come from what was recorded. A value KOLONİ does not know is shown as unknown.

**Does KOLONİ send anything about me?**
No telemetry. What leaves your computer is the requests to the providers you add, the web searches, requests and tools you
allow, and downloads such as the speech models. See [Data and privacy](security/privacy.md).

**A command hangs. Can I give it some input?**
No: what it reads from its input ends at once, so most that ask for some stop there. One that waits for a window or the
network has no time limit unless you set one. Press **Stop** on its row. The limit is **Longest command** (Settings › When you're asked, under Rarely needed).
See [Known limits](reference/known-limits.md#a-command-that-hangs).

**Can an agent read `.env` at Full auto?**
Yes, it can happen. A command that names it goes to Full auto's judge, which may let it run where your words ask for that
file. A script that opens it without naming it is not caught. A CLI run **Native** goes by
[its own check](models/setup-cli.md#how-it-runs); agy, reading with its own tools, asks nobody at any level. Nothing hides
secret files from commands. See [Known limits](reference/known-limits.md#secrets).

**An agent did not read a file outside the project. Why?**
Full auto's judge refused it, and the row says why. [Ask again](use/permissions.md#not-done-this-turn) with the file's full
path, or add the folder to the chat's folders. See
[A read outside the project](use/permissions.md#a-read-outside-the-project).

**The tests failed and nothing fixed them. Why?**
The Orchestrator says what failed and decides: it fixes the work, hands it back, or tells you. Say "fix the failing tests".

**Are canvas positions saved?**
No. The canvas is drawn from the record each time.

**Which systems are tested?**
Windows the most. See [Install](getting-started/install.md#how-well-each-system-is-tested).
