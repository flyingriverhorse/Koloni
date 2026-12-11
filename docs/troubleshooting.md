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

**"The {command} command was not found on this machine. Install it in your own terminal (KOLONİ does not), then press Check on the Models tab"**
: The CLI is not installed, or not on your `PATH`. Install it with the command shown, or set
  **Path to the command** on the provider's **Connection** tab. The card says "not installed".

**"{command} is not signed in. Sign in in your own terminal (KOLONİ does not), then press Check on the Models tab"**
: Sign in to the CLI in your own terminal with the command shown, then press **Check**. The card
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
  Copilot account or CLI does not take - also one your account's own list names, refused as the turn
  starts. KOLONİ switches that model off on the Copilot provider's **Models** tab and asks your account
  again; pick another model. See [Copilot on your GitHub account](models/copilot.md#models).

**"not on your Copilot plan now: Copilot's own list does not offer it"**
: Beside a model switched off on the Copilot provider's **Models** tab: your plan no longer lists that
  model. With your premium requests used up it says "your Copilot plan has no premium requests now: its
  named models are off until Copilot lists them again". KOLONİ switches it back on once your account
  lists it again; a model you switched off yourself stays off. See
  [Copilot on your GitHub account](models/copilot.md#models).

**"{CLI} {version} could not be asked before it acts ({why}); run it as a session instead"**
: KOLONİ runs a CLI with its own tools only when the CLI asks KOLONİ before each tool, and this one did
  not, so nothing ran. Open the provider and set **How it runs** to **One session per agent, with KOLONİ's tools**. See
  [Set up a CLI](models/setup-cli.md#how-it-runs).

**Tokens show as "–" or "unknown" for a CLI**
: GitHub Copilot CLI run as a session reports no token counts, and KOLONİ estimates none. The Usage page
  shows "–" and the agent's window "unknown". Run **Native**, it reports its tokens and AI credits (or
  premium requests). A CLI on a plan never has a cost either. To see how much of your plan is
  used, look at the provider's plan meter, which Copilot has on your GitHub account (not on a model
  server of your own). See [Usage and budgets](money/usage.md#plan-meters).

## When a turn fails

A failed turn shows **"Run failed: {Provider}: {reason}."** with a next step under it:

| Reason | Next step shown |
|---|---|
| limit reached, resets {time} | "Wait until it resets, or pick another model." |
| out of credits | "Add credits to that account, or pick another model." |
| not signed in, or its key was refused | "Sign in to it again, or pick another model." |
| the CLI stopped without finishing | "Send the message again." |
| it ended without an answer | "Send the message again." |
| model server unreachable | "Check that the model server is running, or pick another model." |
| no model provider is set up | "Add one on the Models page." |

**"the CLI stopped without finishing"**
: The CLI closed in the middle of its turn. The turn ends within a few seconds, even if a command the
  CLI started was still running. The programs it started end with it, as they do when you press
  **Stop**, so none keeps running or spending your plan.

**"model server did not start answering within {seconds} seconds"**
: The model took too long to start. A large local model can be slow to load. Raise
  `KOLONI_MODEL_FIRST_TOKEN_SECONDS` (default 900) before you start KOLONİ.

**"model server sent nothing for {seconds} seconds"**
: The model stopped in the middle of an answer. Raise `KOLONI_MODEL_STALL_SECONDS` (default 120)
  if your model pauses for long.

**"Interrupted by a server restart. Send a message to continue."**
: KOLONİ stopped while the turn ran. Nothing is run again by itself. Send a message to go on.

**"Not sent: KOLONİ restarted"**
: KOLONİ stopped while your message was queued, so it never reached the Orchestrator. Press **Send**
  under it to send it now, as your newest message.

**"Stopped at its step limit."**
: An agent used all its steps for this job. A sub-agent's limit is Settings › Limits and money ›
  More limits › **Steps an agent may take**, with more for a coordinator's recipe. The Orchestrator has none unless
  you set one on the **Lead** role. Send a message to go on, or split big work into smaller
  messages. See [Step limits](agents/step-limits.md).

**"stopped going round in circles: …"**
: An agent repeated a call with the same result 10 times in a row, the same call failed the same
  way 5 times, or it wrote the same message 5 times, with nothing moving in between - after it was told once to try
  another way. A sub-agent
  stopped so fails, and its Orchestrator is told and goes on; for the Orchestrator itself, in a turn you
  started, a card asked you first: **Go on** or **Stop here**. Read its last calls in the chat, then say
  in a new message what to do differently. See
  [Step limits](agents/step-limits.md#when-an-agent-goes-round-in-circles).

**"stopped: nothing of its work moved for 10 minutes"**
: A sub-agent changed no file, passed no failing command, opened no agent and got nothing new from a call for 10
  minutes (in a job while you're away, for Settings' **Stuck after this many minutes with no progress**), twice - it
  was told once in between. It fails, and its Orchestrator is told and goes on; no card asks you. See
  [Step limits](agents/step-limits.md#when-an-agent-moves-nothing).

**"{name} came to its limit of {taken} steps before its work was done."**
: A sub-agent with nothing kept reached the app's step limit, and its card asks: **Continue (+{n}
  steps)** or **Stop here**. At Full auto the Orchestrator answers it once for each agent in a turn. See
  [Step limits](agents/step-limits.md#a-sub-agent-with-nothing-kept).

**"stopped at its role's limit of {limit} steps"**
: A sub-agent reached the step limit set on its role. While the turn still runs, its kept work's card
  offers **Continue (+{n} steps)**; {n} is the Project page's **Limits › Continue gives this
  many more steps** (each project's). Without kept work there is no card. Only you give more past a role's limit: the
  Orchestrator's go on is refused there, at **Full auto** and while you're away too. The role's limit counts the agent's earlier steps, in
  later turns too: after the turn, raise **At most this many steps** under **Safety stops for one
  agent** in the role's form (Agents page), then ask the Orchestrator to go on. A CLI working with its
  own tools takes no steps KOLONİ can count, so this limit does not hold it.

**"Stopped after the {n} steps it was given"**
: An agent reached the end of the steps it was given by a Continue, or by the Orchestrator's call at
  Full auto. {n} is the job's whole count, the steps it had taken plus those given: after a Continue of
  25 at 25 steps it reads 50. No
  Continue / Stop here card comes for it again in this turn. If it changed files, its kept work's card
  has **Continue** while the turn runs; otherwise ask for more in your next message. See
  [Step limits](agents/step-limits.md#going-on-by-message).

**"could not work: Codex kept trying its own tools, which are off when it runs one step at a time (in a discussion, or on a Codex version not measured with KOLONİ)."**
: Or "could not review: …" for a reviewer. Codex runs one step at a time when it speaks in a discussion,
  and on a Codex version KOLONİ has not measured whose session did not answer (its card then says
  "not measured; running the old way"). There its own tools are off, and Codex sometimes tries them.
  KOLONİ tells it to use KOLONİ's tools and tries the step again. A step that asks for any of KOLONİ's
  tools starts the count anew. The third such step in a row (one that tried Codex's own tools and asked
  for none of KOLONİ's) ends the agent. Each step tried again counts toward its step limit. On a version
  not measured, update Codex, or set **How it runs** to **Native** to let it use its own tools. See
  [Set up a CLI](models/setup-cli.md#how-it-runs).

## Money

**"Over this month's budget. Send it anyway?"**
: KOLONİ's monthly budget is used up (in every project and chat). Press **Go on anyway** to send it, or **Cancel**. A
  provider's own limit shows the same way, starting "Over {provider}'s limit of …". Change the budget
  under Settings › **Limits and money** (all of KOLONİ's), and a provider's limits on its **Limits** tab.

## Commands and Docker

**"Docker is not running: a container cannot be chosen."**
: The Project page › Commands ([Run commands on](use/project-page.md#commands)). Start Docker, then open the page again.

**"the image {image} is not on this machine; run: docker pull {image}"**
: KOLONİ never pulls an image for you. Run the command shown in your own terminal.

**"Permission denied" on files in the project, with commands in Docker on Linux**
: Commands in Docker run as your user now. Files an older version of KOLONİ made in the project, such
  as `dist/`, `node_modules/` or `.coverage`, may still belong to root. Give them back to yourself in
  your own terminal, in the project's folder: `sudo chown -R "$(id -u):$(id -g)" .`

**You rejected a command, and the same change comes back as a file change**
: You rejected a command that writes a file or applies a patch. The agent is told "If the change is
  still needed, make it with edit_file / write_file", so it makes the same change as a file change:

    - at **Ask before changes**, it waits on a file-change card with its diff;
    - at **Auto-edit files**, it is written at once, and **Revert** takes it back;
    - from a sub-agent, it comes back with its working copy's card (**Take in** or **Discard**).

  If you do not want the change at all, tell the agent so. See
  [Permission levels](use/permissions.md#the-cards).

## Taking work in

**"Changed on both sides, and git does not put them together: {files}"**
: You and an agent changed the same lines. Press **Let an agent resolve the conflicts**, or resolve
  them yourself.

**"Your uncommitted changes are in the way (commit, stash or unstage them first): {files}"**
: Commit, stash or unstage your own changes to those files, then try again.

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
set one: it runs until you press **Stop** on its row (or on the turn); in a To-do task's turn or a job while
you're away, the turn ends at **An unattended turn runs at most (hours)** (8 by default) - or a night's stop time -
and the command with it. Set a **Longest command** (Settings › When you're asked › More) to have such commands
ended for you. See [Known limits](reference/known-limits.md#a-command-that-hangs).

**Why can an agent still read `.env` at Full auto?**
A script that opens `.env` without naming it (it builds the name, say) is not caught. A command that
names it, or searches the whole folder, is asked about at every level, but when it runs **Native**, Codex
runs a read an allow rule of its own covers without asking KOLONİ (0.172.0 asks before a plain read of
`.env`), and agy reading with its own tools reads it without asking at any level. Only Docker and Copilot's sandbox hide secret files from commands. See
[Known limits](reference/known-limits.md#secrets) and [Permission levels](use/permissions.md).

**At Full auto, why did a read outside the project still ask me?**
Since 0.1.12 Full auto's judge decides a plain read outside the project in a chat you watch, and since
0.1.13 such a read asks nothing there: the judge lets it through, or it is not read - the agent is told why,
and the read is a line of the turn's [Not done this turn](use/permissions.md#not-done-this-turn), where
**Allow and go on** lets the agent make it once. That goes too for a read the judge cannot answer, past 20 in
a turn, a search of your programs' data, a file that holds a key and a folder too wide to judge. The **Read
outside the project?** card still comes with Full auto's judge switched off, in a turn nobody watches (a
To-do task's, a chat you went away from, a ☾ Away job), and, at every level, for a store of logins, cookies
or chats in your programs' data by its name, a secret's name such as `token` or `keys.txt`, ProgramData,
another user's home and a place KOLONİ keeps (another project's `.koloni/`, its working copies in your
user-data folder); a CLI's own settings file asks on a card of its own. See [A read outside the
project](use/permissions.md#a-read-outside-the-project).

**Why did the answer wait for the whole test suite this time?**
Since 0.1.12, where the last run of the same test command in that folder took 30 seconds or less, the
answer waits up to 40 seconds for the whole suite, and a failure goes back to be fixed. A longer suite, or
one with no run on record, still goes on after the answer; if it fails then, KOLONİ says so once under the
answer. See [How long it waits](use/checked.md#how-long-it-waits).

**The tests failed and no fix round ran, or the rounds ended on "Not a pass": why?**
Where your message asked that the tests be left alone ("do not touch the tests"), a red test starts no fix
round: nothing is changed, and you decide. Where a fix round put a file you asked to change back as it was,
that is no pass and nothing more runs: you decide, and KOLONİ does not take the round's change back for
you (its own Undo does). See [A stronger model](use/checked.md#a-stronger-model).

**Are canvas positions saved?**
No. The canvas is drawn from the record each time.

**Which systems are tested?**
Windows the most. Linux and the Docker image less, macOS not yet. See
[Install](getting-started/install.md#how-well-each-system-is-tested).
