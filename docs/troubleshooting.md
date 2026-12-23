# Troubleshooting and FAQ

The messages below are the ones KOLONİ shows, word for word. Text in `{braces}` is filled in by
KOLONİ.

## Starting and opening

**"Open KOLONİ from the link in its window"** ("Each start of KOLONİ makes a new link.")
: You opened an old tab or a bookmark after KOLONİ restarted. Each start makes a new page key. Copy
  the link KOLONİ printed in its window (`KOLONİ is open at http://127.0.0.1:8790/#key=…`) and
  paste it there.

**"KOLONİ cannot reach its server"**
: The page cannot reach KOLONİ. Check that KOLONİ still runs in its window, then press
  **Try again**.

**"This page could not be shown"**
: "Often the page and the server are different versions: restart KOLONİ, then reload. The other
  pages still work." This often happens right after an update. Restart KOLONİ, then press
  **Reload**.

**"KOLONİ serves your keys and files with no TLS: bind to this machine (KOLONI_HOST=… is not), or run the image."**
: KOLONİ stopped because `KOLONI_HOST` names an address other than this machine. Use `127.0.0.1`
  (the default), `::1` or `localhost`, or run the Docker image.

**"KOLONİ can take no more connections (its listening socket broke): it closes. Start it again."**
: In KOLONİ's window and its log (`koloni.log`), on Windows. The system took away the socket KOLONİ
  listens on, so no page could reach it any more. It ends its agents' work in order, as with Ctrl+C,
  and exits with code 1. Start it again.

**The port is already in use**
: KOLONİ has no message of its own for this; the error comes from the system. Another KOLONİ (or
  another program) uses port 8790. Start KOLONİ on another port with `KOLONI_PORT`, and give it its
  own `KOLONI_RUNTIME_ROOT`. See [Install](getting-started/install.md#another-port).

## Updating

The update script stops at the first problem and prints `update: {why} - stopped, nothing after it
ran.` The reasons:

| `{why}` | What to do |
|---|---|
| `tracked files have uncommitted changes: commit or stash them first` | Commit or stash your own changes to KOLONİ's files, then run it again. |
| `something answers on 127.0.0.1:{port} - stop KOLONİ first (Ctrl+C in its window)` | Stop KOLONİ, then run it again. |
| `this folder is not a git checkout; update it with git first (git clone)` | KOLONİ's folder must be a git checkout. |
| `this is a linked working copy; run the update in the main checkout` | Run the script in the main KOLONİ folder. |
| `{step} failed` | That step's own output says why. |

When it works, it says `Updated to {commit}. Restart KOLONİ; the database is migrated when it starts`,
and where the backup is.

## Models

**"{Provider} isn't answering at {address}."**
: The bar at the top. The model server does not answer. Start it (for a server on this machine,
  Models → the provider → **Server**), or press **Pick another model**. The bar speaks only of the
  providers the open chat would run on: the one chosen for the chat, and where its Orchestrator and
  roles would run. With several down it names them all ("2 providers aren't answering: …");
  **Details** lists each. **✕** hides it for this session until something else goes wrong.

**"{Role} can't run: {why}"**
: The bar at the top. A role this chat would use (the Orchestrator, too) cannot run where it would
  now: its model is not one its provider may run, or the provider cannot be opened here. Pick
  another model for the role on the Agents page, or change the provider's list on the Models page.

**"{Provider} has no model it may run with by default."**
: The provider's default model is not one it may run. Open the provider on the Models page and
  check its **Default model**.

**"{model} does not support tool calls; chat works, file tools are off."**
: This model can talk but cannot use KOLONİ's tools. Pick a model that supports tool calls. For
  llama.cpp, start `llama-server` with `--jinja`.

**A CLI's Setup box says "Not installed"**
: The CLI is not installed, or not on your `PATH`. Run the command shown in your own terminal, or set
  **Path to the command** above it, then press **Check again**. Still not found right after you installed it? Restart
  KOLONİ: a program that is running does not see a `PATH` changed after it started. The card says "not installed".

**A CLI's Setup box says "Not signed in"**
: Sign in to the CLI in your own terminal with the command shown, then press **Check again**. The card
  says "not signed in".

**"The {command} command was found. It was not run, so sign-in is not checked."**
: This is what **Test** says for a CLI. To check sign-in too, press **Try a real run**. It counts
  against your plan.

**"{name}: Qoder is no longer supported (0.1.8) …"**
: A chat or a role still names a Qoder provider added before 0.1.8, which KOLONİ no longer runs. Pick
  another model for the chat or the role, then delete the Qoder provider on the Models page. See
  [Qoder is no longer supported](models/setup-cli.md#qoder-is-no-longer-supported).

**"Copilot can't use {model} on your account: pick another model"**
: Or, when Copilot runs as a session and refuses it as it starts: "GitHub Copilot CLI exited with code 1:
  Error: Model "{model}" from --model flag is not available." KOLONİ's list offers a model that your
  Copilot account or CLI does not take - also one your account's own list names, refused as an answer
  starts. KOLONİ switches that model off on the Copilot provider's **Models** tab and asks your account
  again; pick another model. See [Copilot on your GitHub account](models/copilot.md#models).

**"not on your Copilot plan now: Copilot's own list does not offer it"**
: Beside a model switched off on the Copilot provider's **Models** tab: your plan no longer lists that
  model. With your premium requests or AI credits used up it says "your Copilot plan has no premium
  requests or AI credits left: its named models are off until Copilot lists them again". KOLONİ switches it back on once your account
  lists it again; a model you switched off yourself stays off. See
  [Copilot on your GitHub account](models/copilot.md#models).

**"{CLI} {version} could not be asked before it acts ({why}); run it as a session instead"**
: KOLONİ runs a CLI with its own tools only when the CLI asks KOLONİ before each tool (Codex at Full auto, on its own
  sandbox and review, does not), and this one did not, so nothing ran. Open the provider and set **How it runs** to **One session per agent, with KOLONİ's tools**. See
  [Set up a CLI](models/setup-cli.md#how-it-runs).

**"Claude Code's own check is not available here: …"** (or Copilot's, or agy's), or **"Codex could not be started on its own sandbox and review here: …"**
: The provider runs **Native**, as a new Claude Code, Codex or Copilot one does, and this account, CLI version or model
  server does not have the CLI's own check (Claude Code's auto mode, Codex's sandbox and review, Copilot's assisted mode, agy's auto mode), so nothing
  ran. On the Models page open the provider, **Connection**, set **How it runs** to **One session per agent,
  with KOLONİ's tools** and **Save**: KOLONİ's judge looks then. Or use Full access in that chat. See
  [Set up a CLI](models/setup-cli.md#how-it-runs).

**"Codex could not be started: it has no sandbox here to write and run commands in. …"**
: On Windows, a Codex provider run **Native** with **Sign-in: Its own for KOLONİ**: this Windows does not have the sandbox
  Codex uses there, so nothing ran. Update Windows 11. Or set up Codex's older sandbox once for this account: copy the
  command out of the message into a PowerShell opened as administrator
  (`$env:CODEX_HOME='<the folder>'; codex sandbox setup --elevated --current-user`). Or run the provider as **One session per agent, with
  KOLONİ's tools** (**Connection**, **How it runs**), which needs none. See [Codex](models/setup-cli.md#codex).

**`python` in a native Codex on Windows says "The file cannot be accessed by the system"**
: Python is not installed, or only Windows' placeholder for it is found. Use the project's `.venv`, or install Python.

**Tokens show as "–" or "unknown" for a CLI**
: KOLONİ counts only what a CLI reports, and estimates none: where it said none (a run stopped before
  it did; Copilot on a model server of your own is not measured) the Usage page shows "–" and the
  agent's window "unknown". [What each CLI says](money/usage.md#what-each-cli-says)
  lists which numbers each gives. An answer from before 0.2.1 keeps its "–". A CLI on a plan never has a cost of
  KOLONİ's counting either. To see how much of your plan is
  used, look at the provider's plan meter, which Copilot has on your GitHub account (not on a model
  server of your own). See [Usage and budgets](money/usage.md#plan-meters).

## When an answer fails { #when-a-turn-fails }

A failed answer shows **"Run failed: {Provider}: {reason}."** with a next step under it:

| Reason | Next step shown |
|---|---|
| limit reached, resets {time} | "Wait until it resets, or pick another model." |
| out of credits | "Add credits to that account, or pick another model." |
| not signed in, or its key was refused | "Sign in to it again, or pick another model."; for a CLI on your plan, **Open Setup** opens its [Setup box](models/setup-cli.md#the-setup-box) |
| not installed on this machine | "Install it, or check its path in the provider."; **Open Setup** opens the CLI's [Setup box](models/setup-cli.md#the-setup-box), with the command that installs it |
| the CLI stopped without finishing | "Send the message again." |
| it ended without an answer | "Send the message again." |
| model server unreachable | "Check that the model server is running, or pick another model." |
| no model provider is set up | "Add one on the Models page." |

**"the CLI stopped without finishing"**
: The CLI closed in the middle of its answer. The answer ends within a few seconds, even if a command the
  CLI started was still running. The programs it started end with it, as they do when you press
  **Stop**, so none keeps running or spending your plan.

**"model server did not start answering within {seconds} seconds"**
: The model took too long to start. A large local model can be slow to load. Raise
  `KOLONI_MODEL_FIRST_TOKEN_SECONDS` (default 900) before you start KOLONİ.

**"model server sent nothing for {seconds} seconds"**
: The model stopped in the middle of an answer. Raise `KOLONI_MODEL_STALL_SECONDS` (default 120)
  if your model pauses for long.

**"Interrupted by a server restart. Send a message to continue."**
: KOLONİ stopped while the answer ran. Nothing is run again by itself. Send a message to go on.

**"Not sent: KOLONİ restarted"**
: KOLONİ stopped while your message was queued, so it never reached the Orchestrator. Press **Send**
  under it to send it now, as your newest message.

**`step_limit`** · **"stopped at its role's limit of {limit} steps"** · **"Stopped after the {n} steps it was given"** · **"{name} came to its limit of {taken} steps before its work was done."**
: An agent of a chat from before 0.2.0 stopped at a step limit - none stops so since: the step limit is gone, and
  its cards may show in another way, or not at all, and cannot be answered. Send a message to go on with it. What holds an agent now is the
  tokens and money you set, the clocks of work nobody watches, and **Stop**: see [What stops an agent](agents/step-limits.md).

**"stopped going round in circles: …"**
: An agent of a chat from before 0.2.1 stopped by KOLONİ's loop guard (or asked about on a "Go on / Stop here" card).
  KOLONİ stops none so since: an agent that repeats itself is told what it repeats, and so is the agent that opened
  it, which decides. Read its last calls in the chat, then say in a new message what to do differently. See
  [What stops an agent](agents/step-limits.md#when-an-agent-goes-round-in-circles).

**"KOLONİ counted of Coder's work: …"** · **"KOLONİ: nothing of Coder's work moved for 10 minutes."**
: A note to the agent that opened Coder: what KOLONİ counted of it, a fact. Nothing was stopped; the opener may let it
  go on, message it or stop it, and you have **Stop** on its box. See
  [What stops an agent](agents/step-limits.md#when-an-agent-goes-round-in-circles).

**"stopped: nothing of its work moved for {minutes} minutes"**
: An agent that worked on after its answer changed no file, passed no failing command, opened no agent and got nothing
  new from a call for Settings' **Stuck after this many minutes with no progress**, twice - it was told once in
  between. It fails; no card asks you. (A chat from before 0.2.1 may show it for a sub-agent of an answer at work,
  after 10 minutes: KOLONİ only tells those now.) See
  [What stops an agent](agents/step-limits.md#when-an-agent-moves-nothing).

**"could not work: Codex kept trying its own tools, which are off when it runs one step at a time (in a discussion, or on a Codex version not measured with KOLONİ)."**
: Or "could not review: …" for a reviewer. Codex runs one step at a time when it speaks in a discussion,
  and on a Codex version KOLONİ has not measured whose session did not answer (its card then says
  "not measured; running the old way"). There its own tools are off, and Codex sometimes tries them.
  KOLONİ tells it to use KOLONİ's tools and tries the step again. A step that asks for any of KOLONİ's
  tools starts the count anew. The third such step in a row (one that tried Codex's own tools and asked
  for none of KOLONİ's) ends the agent. On a version
  not measured, update Codex, or set **How it runs** to **Native** to let it use its own tools. See
  [Set up a CLI](models/setup-cli.md#how-it-runs).

## Money

**"Over this month's budget. Send it anyway?"**
: KOLONİ's monthly budget is used up (in every project and chat). Press **Go on anyway** to send it, or **Cancel**. A
  provider's own limit shows the same way, starting "Over {provider}'s limit of …". Change the budget
  under Settings › **Limits and money** (all of KOLONİ's), and a provider's limits on its **Limits** tab.

## Commands

**My agent's command did not run**
: No command waits on a card since 0.2.1. Its row says which of three it was:

    - **"KOLONİ's judge refused: …"** - Full auto's judge found it risky. Its agent went on without it and its answer
      says what was not done. To have it run, ask for it again in your own words, naming it ("yes, delete `build/`
      now"): the judge reads your new message when it looks again ([A refused command](use/permissions.md#not-done-this-turn);
      a push goes on its own question: say "push it").
    - **"Not run: …"** - one of the few things KOLONİ never runs, whatever anyone says: the internet while web access
      is off on the Tools page, a change of KOLONİ's own folders in `.koloni/`, a path inside KOLONİ's own data folder, shutting the machine
      or session down, a stop of KOLONİ itself. Nothing lifts it; do it yourself if you mean it.
    - **"Not run: what it names changed after KOLONİ's judge looked"** (or "the user wrote while KOLONİ's judge was
      reading") - the agent was told to run it again if it still needs it; "it names more than 256 paths, or is
      longer than 16,000 characters: …" - told to split it into shorter commands.

  See [Permission levels](use/permissions.md#what-asks-at-each-level).

## Taking work in

**"Changed on both sides, and git does not put them together: {files}"**
: The branch and your project changed the same lines. Ask the Orchestrator to send the agent on: KOLONİ
  merges your branch into the agent's first, and the agent puts the files together - its next card
  merges. Or **Discard** it, or merge it yourself with git.

**"Changed in your project since - Take in leaves these: copy what you want by hand from {folder}"**
: On a kept card: those files changed in your project after the card was made, so **Take in** does not
  write over them. Copy what you want of them from the folder it names before you **Discard** the card.

**"Your uncommitted changes are in the way (commit, stash or unstage them first): {files}"**
: Commit, stash or unstage your own changes to those files, then try again.

**"git's lock file is in the way: {file} - if no git is running in this repository now, delete that file (KOLONİ does not) and try again."**
: git holds `index.lock` while it writes. One that was cut off (the machine went down, a program ended it) leaves the
  file behind, and every later commit there fails. Look that no git command, editor or other program works in the
  repository, delete the file the message names, then commit or take the work in again. No work is lost meanwhile.

## Folders

**"{path} cannot be opened as a folder: {why}"**
: Some places are never opened as a project: a drive's root, a folder that holds your home folder's
  secrets (such as `.ssh` or a CLI's settings), KOLONİ's own folder, and network paths. In the folder
  browser they are tagged "always blocked". Pick a folder inside your projects instead.

## Restore

**"not restored: {why}"**
: The file could not be restored. For example, "it is not a KOLONİ export: it has no manifest.json",
  or "it was made by a newer KOLONİ (…): update KOLONİ first". Restore only a file you exported
  yourself.

**"A restore could not be applied at the last start: it is kept in {path}, and KOLONİ's log says why."**
: Your data was not replaced. KOLONİ's log, in `runtime/logs/koloni.log`, says why.

## This guide

**"The guide is not built yet"**
: At `/guide/`, or after a **Learn more →** link. KOLONİ serves this guide only once it is built. Run
  the commands that page shows in KOLONİ's folder, then reload. See
  [This guide inside KOLONİ](getting-started/install.md#this-guide-inside-koloni).

**On GitHub, the guide is not published**
: Only in your own copy of KOLONİ on GitHub. The Guide workflow builds this guide and pushes it to the
  `gh-pages` branch; it publishes by itself only once the repository variable `PAGES_ENABLED` is
  `true` (a run by hand always publishes). The site shows only after Settings → Pages → **Deploy from a
  branch**, `gh-pages`, `/ (root)`. A broken link or anchor fails the build, and nothing is published.

## FAQ

**Is anything on screen simulated?**
No. The canvas, the agents and the usage come from what was recorded. A value KOLONİ does not know is
shown as unknown.

**Does KOLONİ send anything about me?**
No telemetry. What leaves your machine is the requests to the providers you add, and the web searches,
requests and tools you allow. See [Data and privacy](security/privacy.md).

**Can I give a running command some input?**
No. A command gets no input: what it reads from its input ends at once, so most that ask for some stop there.
One that waits all the same - for a window it opened, or the network - has no time limit since 0.1.11 unless you
set one: it runs until you press **Stop** on its row (or on the answer); an agent that works on after its
answer is stopped at **A background agent runs at most (hours)** where you set it, and the command with it. Set a **Longest command** (Settings › When you're asked › More) to have such commands
ended for you. See [Known limits](reference/known-limits.md#a-command-that-hangs).

**Why can an agent still read `.env` at Full auto?**
A script that opens `.env` without naming it (it builds the name, say) is not caught. A command that
names it, or searches the whole folder, goes to Full auto's judge, told it names a secret - and the judge's fine runs
it, where your words ask for that file. When it runs **Native**, Codex
reads it on [its own sandbox and review](use/permissions.md#codexs-own-check), KOLONİ not asked; Claude Code, Copilot and agy, run **Native**, where [their](use/permissions.md#claude-codes-own-check) [own](use/permissions.md#copilots-own-check) [checks](use/permissions.md#agys-own-check) let them; and agy reading with its own tools reads it without asking at any level. Nothing hides secret files from commands. See
[Known limits](reference/known-limits.md#secrets) and [Permission levels](use/permissions.md).

**At Full auto, why did a read outside the project still ask me?**
Since 0.2.1 KOLONİ's own file tools never ask on a card: Full auto's judge decides each read or
change outside the project, told what kind of place it is - it lets it through, or it is not done and the agent is
told why; you [ask again](use/permissions.md#not-done-this-turn) in your own words, naming the file's full path, or
add the folder to the chat's folders. Where the judge cannot look, or is switched off, the step runs and its row
says so. A CLI run **Native** asks on no card for its own tools either: its own check decides. See [A read outside the project](use/permissions.md#a-read-outside-the-project).

**The tests failed and nothing fixed them: why?**
Since 0.2.0 no answer sends failing work back by itself: the Orchestrator runs the tests itself, says what
failed, and decides - it fixes the work, hands it back to its agent, or tells you. Say "fix the failing tests" to
ask. See [The Orchestrator's own tools](tools/built-in.md#the-orchestrators-own-tools).

**Are canvas positions saved?**
No. The canvas is drawn from the record each time.

**Which systems are tested?**
Windows the most. Linux and the Docker image less, macOS not yet. See
[Install](getting-started/install.md#how-well-each-system-is-tested).
