# Set up a CLI

A CLI provider runs an agent CLI that you installed and signed in to yourself: Claude Code, Codex,
GitHub Copilot CLI or agy. It runs on your plan with that vendor. KOLONİ never installs a CLI and
never signs in for you. Read [Subscription rules](subscription-rules.md) first.

## Steps

1. **Install the CLI** in your own terminal.
2. **Sign in** in your own terminal (see the table).
3. Models → **Add a provider**, and pick its **Kind**. Set **Path to the command** only if KOLONİ does
   not find it by its name.
4. Choose **How it runs** (see below), and press **Add provider**. **Agents may use this provider** is on for a new
   CLI account (since 0.2.2): turn it off there if only you should pick it ([Agents may use](tiers.md#agents-may-use)).
5. The window goes on at the provider's **Setup** box, which says what is still missing and gives the command
   for it. Did you not do step 1 or 2 yet? Start at 3; the box shows you both.
6. **Test** only checks that the command is found; it does not run it. **Try a real run** runs it once
   on a one-word question, on your plan.

At the first start, KOLONİ adds Claude Code and Codex by itself if they are installed, open to agents too (since
0.2.2; what an older KOLONİ added keeps what it has). It never adds
Copilot or agy by itself (agy is [experimental](#experimental-clis), and Google's terms forbid using
Antigravity through another app: see [Subscription rules](subscription-rules.md)). An agy card on the
Models page, switched on or off, says "Google's terms forbid using Antigravity through another app; your
Google account may be suspended." KOLONİ adds providers only at the first start, so an agy already on the
Models page is left as it is.

## The Setup box

It is on a CLI provider's **Connection** tab, and shown at once when you add one. It has a row for each step,
**Installed** and **Signed in**, and says how many are done ("1 of 2 done"):

- **✓** is done: one line.
- **!** is missing: what to do, the command to copy into your own terminal (on Windows, one for PowerShell and one
  for Command Prompt where they differ) and a link to the vendor's docs. Where nothing is found at the **Path to the
  command** you saved, it says so and gives no install command: correct the path, or clear it.
- **?** is not known: a change is not saved yet, or the CLI did not say. KOLONİ cannot
  tell agy's sign-in, so agy always has this row. On a model server of your own there is no sign-in row: none is used.

Once you ran the command, press **Check again**: KOLONİ looks for the CLI and asks its sign-in again; no model is run.
KOLONİ never runs the commands itself. Just installed the CLI and it still says **Not installed**? Restart KOLONİ, or
give the command's full path in **Path to the command**.

On **Sign-in: Its own for KOLONİ** on Windows, run the sign-in command in a new terminal window and close that window
afterwards: it stays on this provider's folder.

When all is done the box is one line, **✓ Ready**; click it to see the steps. On **Its own for KOLONİ** the signed-in
step then has **To sign in again, or with another account**, with the same command. Your browser may still be on
another account - with several, look which one it is on before you run the command.

When a chat's answer fails because its CLI is not installed or not signed in, **Open Setup** under the error opens
this box. That a CLI is not signed in KOLONİ knows by its own words: Claude Code's and Codex's are tried; GitHub
Copilot's and agy's are not, so the button may be missing there.

## The CLIs

| Kind | Command | Sign in |
|---|---|---|
| **Claude Code (CLI)** | `claude` | `claude auth login` |
| **Codex (CLI)** | `codex` | `codex login` |
| **GitHub Copilot CLI** | `copilot` | `gh auth login`, or a GitHub token |
| **agy (CLI)** | `agy` | agy's own sign-in |

## How it runs

| CLI | Choices (a new provider starts at the first in bold) |
|---|---|
| Claude Code | **Native** · One session per agent · One run per model step |
| Codex | **Native** · One session per agent. As a session its own patch tool cannot be switched off: KOLONİ refuses every patch it asks to make, and it writes with KOLONİ's write_file and edit_file instead. On a model server of your own its session is not yet measured. Codex's One run per model step was cut in 0.1.10: a Codex provider saved so runs as One session per agent. |
| Copilot | **Native** · One session per agent |
| agy ([experimental](#experimental-clis)) | **One session per agent** · Native. As a session its own tools cannot be taken off its list: KOLONİ's hook refuses each one, and it works with KOLONİ's (agy 1.4.9 or newer). **Reads with its own tools**, where every agy started before 0.2.1, is kept by a provider saved so and not offered to another. |

A new **Claude Code**, **Codex** or **GitHub Copilot CLI** provider starts at **Native** (0.2.1): one you add, and a
Claude Code or Codex KOLONİ adds at the first start. One already on the Models page keeps the way it runs. On a model
server of your own a new one starts at **One session per agent**, as Claude Code's auto mode, Codex's review and
Copilot's check may not be there. Change it in the provider's **How it runs**, then **Save**. Know what Native gives
up: the CLI's own check looks at its own tools, not KOLONİ's judge. Codex's above all: at Full auto KOLONİ's own
limits are told to it, not enforced, and KOLONİ sees a step only after it ran ([Codex's own
check](../use/permissions.md#codexs-own-check)).

Under **How it runs** the Models page says both ways side by side:

| Way | Whose tools | Who looks at Full auto | Who looks at Full access |
|---|---|---|---|
| One session per agent, or one run per model step | KOLONİ's | KOLONİ's judge, while it is on, at risky steps | No judge; KOLONİ's own limits still hold |
| Claude Code, Native | Its own | Claude Code's own check (auto mode: a model of Claude's, no wall). KOLONİ sees each step first and refuses only its own limits | No check but those limits |
| Codex, Native | Its own | Codex's own sandbox (no wall; on Windows its commands reach the internet unreviewed in its older sandbox, not in [Windows' own](#codex), which **Sign-in: Its own for KOLONİ** uses on an up-to-date Windows 11) and review. KOLONİ sees a step only after it ran: its limits are told to Codex, not enforced | No sandbox, no review. Codex asks KOLONİ before its commands and patches (a plain read may run unasked); KOLONİ refuses only its limits |
| Copilot, Native | Its own | Copilot's own check (its `assisted` mode: a model's look at each step, no wall): a command can read any file and reach the internet unless that check refuses it. KOLONİ sees each step first and refuses only its own limits | No check but those limits |
| agy, Native | Its own | agy's own check (its auto mode: a sandbox for its commands, a model of its own for one that asks to leave it; its file tools are outside the sandbox). KOLONİ sees each step first and refuses only its own limits | No check but those limits |

A chat's level is changed in its own menu; a new chat starts as Settings › How agents work › **A new chat starts
with** says, or, for a Native provider, what you pick under it (**New chats start at**).

- **One session per agent** and **One run per model step** use KOLONİ's tools and cards, with the CLI's
  own tools off. Where KOLONİ asks Codex with no tools at all - a judge's question, a knowledge guide's
  **Try it** - Codex sometimes lists MCP resources with a tool of its own: KOLONİ's own MCP server, the only
  one such a session has on, answers that it gives none, and up to three such listings go on. Any other
  tool of Codex's own still ends the session.
- **Native** uses the CLI's own tools in your folder; a new Claude Code, Codex or Copilot provider starts so, and the
  CLI works as it does on its own. What their own checks do was measured on Claude Code 2.1.353, Codex 0.179.0 and
  Copilot 1.0.129 (Copilot's on Windows only), not on other versions; where the check is not there, the turn stops and
  says so. agy's is [experimental](#experimental-clis).
  **Claude Code** is checked by its own check since 0.2.1, not by KOLONİ's judge or a card: its auto mode in a Full auto
  chat, no check in a Full access chat. KOLONİ records its tools (a change in its folder once it reports it) and
  refuses only KOLONİ's own limits and what the role may not do; where its auto mode is not there, the turn stops and says so
  ([its own check](../use/permissions.md#claude-codes-own-check)).
  **Codex** is checked by its own sandbox and its own review since 0.2.1: at Full auto KOLONİ sees its steps only after
  they ran, at Full access it asks KOLONİ before its steps (a plain read may run unasked), which refuses only its own limits; where its review is not there,
  the turn stops and says so ([its own check](../use/permissions.md#codexs-own-check)).
  **Copilot** is checked by its own check since 0.2.1: its `assisted` mode in a Full auto chat, no check in a Full access
  chat (`allow-all`). KOLONİ sees each of its tools before it runs and refuses only its own limits; where that mode is not
  there, the turn stops and says so ([its own check](../use/permissions.md#copilots-own-check)).
  **agy** is checked by its own check since 0.2.1: its auto mode in a Full auto chat, no check in a Full access chat.
  KOLONİ records each tool before it runs and refuses only its own limits; where that mode is not there, the turn stops
  and says so ([its own check](../use/permissions.md#agys-own-check)).
  KOLONİ's own tools of the **Team** group reach a Native CLI over its tool bridge: opening sub-agents, asking you, the
  To-do list, notes and memory, and **Notify you** (only where **Show a desktop notification** is on,
  Settings › Notifications, and in a chat with a folder; at most 6 a minute for one chat, as for any agent).
  So do KOLONİ's **browser**, **Diagram pictures** and `show` (a file put beside the chat): the first two where the role has them and the Tools page has them on ([more](../tools/built-in.md)).
  So do the tools of the [MCP servers](../tools/mcp.md#giving-a-server-to-roles) its role has, and its role's
  [skills](../tools/skills.md#giving-a-skill-to-roles) (Claude Code takes those as skills of its own).
- **Reads with its own tools** (an agy provider saved so before 0.2.1): it reads, and is started without leave to write or run.

## Experimental CLIs

agy (since 0.1.8) is less measured and tested than the rest. The Models page lists **agy (CLI)** under
**Experimental** in **Add a provider**'s **Kind**. Nothing has to be switched on first, and its card is tagged
**Experimental**. Picking agy there says Google's terms before you add it. **Native** is a usual choice for Claude Code,
Codex and GitHub Copilot CLI since 0.2.1. **Let agy search too** (Settings › Memory and web) shows where you have an agy
provider, or where it is already ticked.

[![How CLIs are driven: one run per model step, one session per agent, native, and agy's reads; KOLONİ's tool bridge (MCP); what KOLONİ sees of each native CLI's own tools and who decides on them; sign-in folders, going on from the last answer, and compaction](../diagrams/cli-modes.svg)](../diagrams/cli-modes.svg)

*The modes, KOLONİ's tool bridge, and who decides on each CLI's own tools. ([full size](../diagrams/cli-modes.svg))*

## Going on from the last answer { #going-on-from-the-last-turn }

Claude Code, Codex and GitHub Copilot CLI, on any sign-in, go on in their own session from one answer to the next, run
**Native** or as **One session per agent**: each is sent only what is new, and compacts that session itself. agy, a CLI
run **One run per model step**, and Claude Code and Codex on a model server of your own start each answer anew, sent
the whole chat. The others go on only from the same topic's previous answer, run the same way with the same model,
folder, permission level and setup: **New topic** starts a new session ([Topics](../memory.md#topics)), and so does changing **How it runs**. KOLONİ keeps Copilot's
session in a folder of its own under its runtime. Claude Code's and Codex's are in their sign-in folder: the provider's
own under the runtime, or with **Sign-in: My own** [your own `~/.claude` or `~/.codex`](#sessions-in-your-own-folder)
([Data and privacy](../security/privacy.md#where-your-data-is)). Where the CLI cannot go on in it (the session is gone),
it starts a new one sent the whole chat, and the agent's record says so once. Copilot's AI credits and Codex's tokens
are counted per answer, not as the session's growing total.

Measured with the real CLIs on 22 Dec 2026: Claude Code (haiku), Codex and Copilot, run either way, went on in one
session over several answers, Claude Code and Codex with either **Sign-in**. Claude Code (run either way) and Codex (as **One session per agent**) did so past their own compaction too, and still knew the first message's word and rule; Codex no longer knew the
details of files it had read earlier. Copilot past its own compaction is not measured.

Such a session goes on for the whole topic, whatever its size: KOLONİ never ends it for that, and neither
**Summarise a long context at (%)** nor the window set on its role bounds it. Near its window the CLI compacts it
itself (Copilot's and Codex's record says so when it does, Copilot's with the size before and after): from then on
what it knows of the earlier messages is its own summary, and details of them can be lost. So put a rule that must
last in the project's `AGENTS.md`, and press **New topic** for other work: it starts fresh, and cheaper. In a long
Copilot chat **New topic** saves credits: by Copilot's own price list (22 Dec 2026) some models cost more per token
once a request's prompt passes a size - claude-haiku-5.5 five times as much past 100,000 tokens, gpt-6-luna twice as
much for input past 272,000 - and others do not (claude-sonnet-5.6 costs the same throughout).

How full Copilot, Codex or Claude Code says its context is shows in the top bar and the agent's details, while it
works and after ([What each CLI says](../money/usage.md#what-each-cli-says)); that figure is of the CLI's own window.

Every other CLI Orchestrator starts each answer anew and is sent the whole chat. KOLONİ compacts that, as it does for an API
model, past **Summarise a long context at (%)** of the window set on its role, or with none set there, of the window the
catalogue has for its model (Claude Code's, Codex's and Copilot's models; none for agy's, where it is summarised
only against a window set on its role; **New topic** starts without it). Against a catalogued window this is seldom reached: what is measured is the chat
KOLONİ sends, with its older tool outputs already left out past about 240,000 characters, so only a chat whose own
words are very long gets there; what the CLI reads by itself during an answer is not counted. To have it summarised
sooner, set a smaller window on its role. A CLI run **One run per model step** is never compacted: each step is
sent a trimmed history.

When the context of an Orchestrator on a CLI fills during an answer in a chat you are in and it was working alone, KOLONİ
summarises its earlier work and starts the answer again from the summary by itself, once, with a line in the chat
saying so - one that goes on in its own session starts again in a new one; **Stop** stops that too, and what the summary
costs counts in the answer (the CLI's refused start reports no tokens). If its context fills again, the answer fails and
says so: start a **New topic** or set a smaller context
window on the role. Where nothing of its earlier work is left to summarise - a single message larger than its
model takes, say - nothing is started again, and the failure says that after the CLI's own line: send a shorter
message, or use a model with a larger context window. Where the Orchestrator had opened sub-agents, the answer is not started
again: KOLONİ summarises its earlier work after it and the failure says so - send your message again and it goes
on from the summary. A plan's answer and a To-do task's are neither started again nor
summarised this way. (An Orchestrator on an API model is summarised and asked once more inside its step, as before.)

KOLONİ knows such a refusal only by the CLI's own error, never by words its model may have written. GitHub Copilot
CLI's wordings are known: one seen in a live refusal ("Request exceeds the model's prompt budget …", CLI 1.0.107),
the others taken from its package and not yet seen live. That refusal gave Copilot's own limit for gpt-6-luna on
the default context tier as 272,000 tokens of prompt; KOLONİ's catalogue has a larger window for that model
(1,050,000). Run **Native**, Copilot says its session's own window as it works (272,000 for gpt-6-luna,
872,000 for claude-haiku-5.5, measured), and the agent keeps that one where its role sets none. Run as a session, set
the role's window to what your tier takes. Codex's wording ("Codex ran out of room in the model's context window") is
taken from its program (0.179.0) and not yet seen live. Claude Code reports a
failed request in a text that can be its model's words, so its is not recognised yet, and the other CLIs' own
wordings are not known. Where the failure says nothing of a summary, start a **New topic** and send the message
again.

For an Orchestrator on an API model, **Compact now** is in the top bar's **context** button (see
[Chat and canvas](../use/chat-and-canvas.md#the-context-button)).

## Qoder is no longer supported

Since 0.1.8 KOLONİ does not run Qoder, and **Add a provider** no longer offers it. A Qoder provider you
added before stays on the Models page, switched off, with its settings: its card says "no longer
supported", its switch cannot turn it on, and its window says why and has **Delete provider**. A chat or a
role that still names it fails as on any provider switched off, with the reason, until you pick another
model; once it is deleted, they run on your default provider. Move what used it, then delete it. If Qoder
was your default provider (the first on the Models page), make another one the default first, since a new
chat runs on the default; and if it is your only provider, add another: the last one cannot be deleted.

## Sign-in for Claude Code and Codex

**Sign-in** offers **My own** (the sign-in in your home folder) or **Its own for KOLONİ**: a sign-in
folder for this provider alone, so that several accounts can run side by side. For its own, save the
provider, then the [Setup box](#the-setup-box) gives the command to log in to it in your own terminal. KOLONİ never sees the
token. Run **Native** or as **One session per agent**, a provider goes on in its session (Claude Code's) or thread
(Codex's) from a topic's previous answer, on either sign-in. So does an answer an agent's report wakes ([Agents in the
background](../use/talk-while-agents-work.md#agents-in-the-background)). Each wake is a full run of the CLI on your plan.

Claude Code and Codex can also **Use a model server of your own instead (optional)**: a **Model server
address** on this machine or your network.

### With My own, KOLONİ's chats are in your own history { #sessions-in-your-own-folder }

The sessions of KOLONİ's agents, sub-agents' too - your messages, what the agents read and wrote - lie in your own
`~/.claude` or `~/.codex`, beside those of your terminal, and `claude --resume` or `codex resume` can list them.

- **KOLONİ never removes anything there**: not at **New topic**, not when you delete a chat, a project or the provider.
  It only forgets which session it went on in. They stay until you delete them in Claude Code or Codex, or the CLI
  clears old ones itself. Nor are KOLONİ's projects written into your `~/.codex/config.toml` as trusted: KOLONİ tells
  Codex so for the one run, unless your own settings already say something of that folder or its repository. To keep KOLONİ's sessions apart, choose **Its own for KOLONİ**.
- **If you delete one**, or the CLI does not take it any more, the next answer starts a new one sent the whole chat,
  and says so.
- **If you go on in one from a terminal**, KOLONİ's next answer goes on from there too (not tried).
- **If you sign in to another account**, the next answer is on that account, in the same session where the CLI takes it
  (not tried).

## Codex

**Going on in its thread.** Codex goes on in its own thread from the topic's previous answer, as Claude Code does:
each answer starts a new `codex app-server` that resumes the thread with this answer's folder, permission level and sandbox given again, and is sent only what came since its
last answer. The thread is kept by Codex itself, as `sessions/…/rollout-…-<thread>.jsonl`, in your own `~/.codex` with
**Sign-in: My own**, the default ([it stays there](#sessions-in-your-own-folder)), or in the provider's sign-in folder,
`runtime/cli-homes/<provider id>/`, with **Its own for KOLONİ** ([Data and
privacy](../security/privacy.md#where-your-data-is)). **Its own for KOLONİ** means a login of its own: on the **Models**
page set the provider's **Sign-in** to **Its own for KOLONİ**, save,
and run the command the [Setup box](#the-setup-box) gives in your own terminal (it sets `CODEX_HOME` to that folder and runs `codex login`),
finish the login in your browser, then press **Check again**: the box says **Signed in** once Codex's own
`codex login status` says so. KOLONİ never sees the token. Until it is logged in, that provider does not run.

**Codex's sandbox.** Run **Native**, Codex writes and runs commands in a sandbox of its own. With **Sign-in: Its own
for KOLONİ**, or on a model server of your own:

- **Windows 11, up to date** (24H2 from build 26100.9278, 25H2 from build 26200.9278, or later): nothing to set up.
  KOLONİ asks Codex for the sandbox Windows itself has (MXC, `features.prefer_mxc`). It needs no administrator, and
  accounts do not share anything in it, so one's set up does not break another's (two at work at once, and an older
  Codex that does not know the setting, are not tried). Your own sign-in (`~/.codex`) stays as you set it up.
- **An older Windows**: Codex stops before it acts and says so. Update Windows 11, or set up Codex's older sandbox
  once for this account: the message holds the command with the account's folder filled in. Paste it in a PowerShell
  opened as administrator:

    ```powershell
    $env:CODEX_HOME='<the folder>'; codex sandbox setup --elevated --current-user
    ```

    It is for that one account's folder. A second account's setup, or your own Codex's, can make the first one need it
    again: each setup gives new passwords to two Windows accounts all of them share (read in Codex's source, not
    tried). The first command after it can take a minute or two, while Codex sets permissions on your temp folder
    (86 seconds with 130,000 files in it). On a model server of your own, run the provider as **One session per agent**
    instead: its folder is a new one each time.
- **macOS**: built in, nothing to set up.
- **Linux**: install `bubblewrap` with your package manager.

Run as **One session per agent** Codex needs no sandbox: its own tools are off, and KOLONİ's tools write and run
commands (where Codex has no sandbox, tested with a stand-in only).

- A new topic, another model, folder, permission level or what the role may do (its sandbox's mode with it)
  starts a new thread. Where Codex cannot go on in the kept one (it is gone, or Codex refuses), it starts a new
  thread sent the whole chat, and the agent's record says so once.
- Its tokens are counted per request: Codex reports its thread's running total, and each request counts the difference.
- The thread goes on for the whole topic, and Codex compacts it itself near its window; the agent's record says so
  when it does. Where Codex compacts by itself is not measured: a thread grew to 166,000 tokens of a 258,400-token
  window without it.
- On **Its own for KOLONİ**, the thread of another topic is removed when an answer to your message starts in another topic, with its chat or
  project, and at KOLONİ's start for one no agent goes on in; so is one whose answer failed or was stopped,
  and one that is not gone on in.

**A call still running when Codex answers.** Codex has been seen to give its final answer, and finish,
while one of KOLONİ's tools it called was still at work (a 120-second command, "It is still running"). The
answer then waits for that call to end by its own limit - a command's time limit (a command has none unless you
set a **Longest command**; **Stop** ends the wait), a sub-agent's run - and
Codex's answer ends with a line saying so: what the call comes to is on its record, not in the answer.
**Stop** ends the wait, and the call with it, at once. A question to you that is still open (`ask_user`, or a secret asked for) is not waited for: nobody would read its card once the answer is over, so it
closes with the answer, as before. Why Codex answered early is not known yet.
The next answer does not go on in the thread of such an answer - it never saw that call's end -, but in a new one sent
the whole chat.

## GitHub Copilot CLI

- **API key**: leave it empty to use your own GitHub sign-in (`gh`), or give a fine-grained GitHub token
  with the Copilot Requests permission. A token has not been tried on a real account yet.
- **Thinking**: KOLONİ sends Copilot's levels Off to Max (Off as `none`), whether it runs as a session or
  Native; the Models page shows "Off–Max". A level the model does not take gives no error.
- **Model `fusion`**: Copilot picks the model for each request. It is in Copilot's model list (tier fast) and
  takes no thinking level, so KOLONİ sends none. Since 0.1.13 it is the one routed row on your GitHub
  account, where `auto` was: Fusion Standard is Auto's `balance` (measured 10 Dec 2026,
  [One routed row](copilot.md#one-routed-row-fusion)). Pick a model for Copilot: with no model and Medium
  thinking, Copilot's default spent 7.12 AI credits for the same short answer that `auto` answered for 0.18
  (measured once, 7 Nov 2026, Copilot CLI 1.0.105). The agent's node and window, and in the chat the
  head of the Orchestrator's answer and the model button, show the model it picked (`fusion → gpt-6-luna`);
  Copilot's reason is on a quiet line under the answer's head, in the button's tooltip and in the agent's
  **Details**. An agent that goes on from it asks for `fusion` again. `auto` is no longer offered (a row typed
  by hand is marked "not offered by the provider now"; Copilot still takes it, with no routing).
- **Routing** (`fusion` on your GitHub account): on its row of the **Models** tab, beside its **Context**,
  and in the chat's model panel under **Thinking**: **Standard**, **High** or **Max** - High and Max run
  each request on several models and keep one, and cost more - or **Fast**, Copilot's hidden Auto tier, sent
  as `--model auto --auto-tier fast` as before. Once your account was asked, only the tiers it offers can
  be chosen, by Copilot's own names ([Copilot on your GitHub account](copilot.md#routing)). **Default**
  sends **Standard** where your account has it on, else **Fast** where that is on, else none; a tier your
  account has off is never sent.
  It is saved on the model's row, so every chat and agent on that provider and model uses it; for two chats
  to differ, add a second Copilot provider. Run live on 1.0.114: Copilot keeps the tier and says the model
  it picked and why. On a plan without a tier Copilot refuses the request, and KOLONİ says to pick another
  routing.
- **Your account's models**: KOLONİ asks Copilot which models your account offers, and switches off the
  ones it does not list - see [Copilot on your GitHub account](copilot.md).
- **Versions**: KOLONİ asks Copilot its version and protocol as it starts it, the way a run starts it.
  Copilot updates itself when you run it yourself, and KOLONİ then runs that version too. Run **Native**, each PowerShell command starts in the
  agent's folder - its branch's worktree, or the project. A Copilot on the older protocol (before 1.0.114), or one
  without [the mode its level asks for](../use/permissions.md#copilots-own-check), does not run **Native**: its turn stops before it
  acts and says to run it as a session, or to update it. A Copilot that does not
  say its version, or speaks a protocol KOLONİ does not know, runs as **One session per agent**. The provider's
  card on the Models page says why.
- **Changes on models other than Claude**: Copilot gives such models (gpt-6-luna, mai-code-2-flash) its
  `apply_patch` tool instead of `create` and `edit`. Run **Native**, each file of a patch is held to KOLONİ's limits as a write of its own, and has a row of its own; one
  file refused, the whole patch is.
- **Usage**: Copilot's AI credits (or premium requests) are counted from its usage checkpoint, and its tokens from
  there or, run **Native**, from its model calls where the checkpoint says none. See
  [What each CLI says](../money/usage.md#what-each-cli-says).
- **Web**: Copilot has no web search of its own (measured 13 Dec 2026), so it never searches for KOLONİ. It
  reads a page for **Read pages** - after Claude Code and Codex, as each read is one premium request
  ([Reading a page](../tools/built-in.md#reading-a-page)). Run **Native**, it is given KOLONİ's **Search the
  web**, **Web requests** and **Read pages** where its role has them and they are on, judged as for any
  agent; its own `web_fetch` is not given yet.
- Copilot can also use a model server of your own, with **Server type**, **Most prompt tokens** and
  **Most output tokens**. **Never connect to GitHub** then means no sign-in, telemetry or update check,
  and web tools are off.

## Plan meters

For Claude Code, Codex, agy and Copilot, the provider's card shows what is left of the plan - used up and
carried on by your account's credits, how many credits are left - and **Read now** reads it again (for
Claude Code, one short request). For Claude Code, the **Limits** tab also
offers **Keep it fresh from your Claude Code sessions**: a status line you add to your own Claude Code
settings, so that your sessions report what is left of your plan. Its command carries a key of its own,
and KOLONİ takes a reading only with that key and only from a program on this machine - but the key sits on
that command line, where another program on this machine can read it and send a reading too. A reading is
refused where a share is past 100 % or a window resets further off than it is long (more than 5 hours for
the 5-hour window, 7 days for the weekly one), and a reading of KOLONİ's own Claude Code run replaces the
status line's for the same window. No reading holds Full auto's judge back
([Security model](../security/model.md)).

See [CLIs](../reference/cli.md) for what has been measured.
