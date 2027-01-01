# Set up a CLI

Use this page to add an agent CLI you already have, or are about to install: Claude Code, Codex, GitHub Copilot CLI
or agy. It then runs in KOLONİ on your own plan with that vendor. KOLONİ never installs a CLI and never signs in for
you. Read [Subscription rules](subscription-rules.md) first.

## Steps

1. Open **Models** and press **Add a provider**.
2. Pick **Claude Code**, **Codex**, **GitHub Copilot** or, under **Experimental**, **agy**.
3. Press **Add provider**. The rest is under **More settings (optional)**: KOLONİ finds the CLI by itself, and **How it
   runs** stands at the choice marked "(recommended)".
4. It goes on at the **Setup** box. It says what is still missing and gives the command to install it or
   sign in. Run that command in your own terminal. (The [first steps](../getting-started/quick-start.md#2-add-a-model) can
   open one for Claude Code and Codex, with it typed in.)
5. Press **Check again** until the box says **✓ Ready**. For agy it never does, as KOLONİ cannot tell its sign-in: go on
   once **Installed** has its **✓**.
6. Press **Test**, then **Try a real run**. **Test** looks for the command and does not run it. **Try a real run** asks
   the CLI one short question, on your plan.

At its first start KOLONİ adds Claude Code, Codex and Copilot by itself where they are installed. It never adds
agy. Copilot starts on its model `fusion`, which costs little; pick another on the **Models** page.

| CLI | Command | Sign in, in your own terminal |
|---|---|---|
| Claude Code | `claude` | `claude auth login` |
| Codex | `codex` | `codex login` |
| GitHub Copilot CLI | `copilot` | `gh auth login`, or a GitHub token |
| agy | `agy` | agy's own sign-in |

Two more fields matter from the start:

- **Agents may use this provider** is on for a new CLI account, so the Orchestrator may give it work. Turn it off if
  only you should pick it ([Agents may use](tiers.md#agents-may-use)).
- **At most this many agents at once** is 4 for a CLI, because each agent spends your subscription: the
  Orchestrator and three beside it.

## The Setup box

It is on a CLI provider's **Connection** tab. It has one row for **Installed** and one for **Signed in**, and says how
many are done ("1 of 2 done").

![The Setup box at 1 of 2 done: Installed has its check mark; Signed in is missing, with the command claude auth login to copy, the link Sign-in docs, and Check again](../images/cli-setup.png)

*Claude Code is installed, but not signed in yet.*

| Mark | What it means |
|---|---|
| **✓** | Done. |
| **!** | Missing. The row gives the command to copy and a link to the vendor's guide. If nothing is at the **Path to the command** you saved, correct the path or clear it. |
| **?** | Not known: a change is not saved yet, or the CLI did not say. agy always shows this, because KOLONİ cannot tell its sign-in. |

**Check again** looks for the CLI and asks it about its sign-in. It runs no model. On a model server of your own there
is no sign-in row, as none is used.

- **Just installed it?** Press **Check again**. KOLONİ need not be restarted: it looks on your `PATH`, on Windows also as a
  new terminal would see it, and in `~/.local/bin`, where Claude Code's installer puts it.
- **Still "Not installed"?** Write the command's full path in **Path to the command**. `where.exe claude` (Windows) or
  `which claude`, in a terminal where the CLI runs, shows it.
- **To see the steps again**, click **✓ Ready**.
- **When an answer fails** because the CLI is not installed or not signed in, **Open Setup** under the error opens this
  box. The button may be missing for Copilot and agy, whose words for this KOLONİ has not tried.

## How it runs

**How it runs** decides whose tools the CLI works with, and who checks its steps.

![How it runs on a provider's Connection tab: the choice at Native, and under it the two ways side by side with what each does](../images/cli-how-it-runs.png)

*The choice, with what each way does.*

| | **One session per agent, with KOLONİ's tools** | **Native: its own tools, in the project** |
|---|---|---|
| Tools | KOLONİ's. The CLI's own are off. | The CLI's own, as in your terminal. KOLONİ's team tools, browser, MCP servers and skills are added. |
| At Full auto | KOLONİ's judge looks at risky steps, while it is on. | The CLI's own check looks at its own tools. KOLONİ's judge does not. |
| At Full access | No judge. KOLONİ's own limits still hold. | No check. KOLONİ refuses only its own limits. |
| A `git push` | One KOLONİ can read goes only where your own words ask for it, at Full auto. One inside a script is [not seen as a push](../use/permissions.md#two-keys-for-a-push). | The CLI's own: its check decides. KOLONİ asks no question and does not scan what is pushed. |
| Secrets in files and command output | KOLONİ hides the ones it knows before the model reads them. | The model reads what the CLI gives it. KOLONİ hides the secrets it knows in the record and on screen. |

**Which should I take?** Native, for Claude Code, Codex and Copilot: a new provider starts there, and the CLI works as
you know it. Take **One session per agent** when:

- the project's files are not yours to trust,
- you want KOLONİ's judge to look at risky steps, and KOLONİ to hold a push to your words, or
- the CLI runs on a model server of your own. A new one starts so, because the CLI's own check may not be there.

Either way a role that only reads stays so. Change **How it runs** later on the **Connection** tab, then press **Save**. A provider you already have keeps the way it runs.

### What each CLI's own check does

This is what looks at a **Native** CLI in a Full auto chat. None of these checks is a wall. If the check is not there,
the answer stops and says so.

- **Claude Code**: its auto mode, a model of Claude's. KOLONİ sees each step first
  ([more](../use/permissions.md#claude-codes-own-check)).
- **Codex**: its own sandbox and review. **KOLONİ sees a step only after it ran**, so KOLONİ's limits are told to Codex,
  not enforced. On Windows, commands in Codex's older sandbox reach the internet with no review;
  [Windows' own sandbox](#codex) closes that. At Full access Codex asks KOLONİ before its commands and patches (a plain read may
  run unasked) ([more](../use/permissions.md#codexs-own-check)).
- **Copilot**: its `assisted` mode, a model's look at each step. There is no sandbox: a command can read any file and
  reach the internet unless that check refuses it. KOLONİ sees each step first
  ([more](../use/permissions.md#copilots-own-check)).
- **agy**: its auto mode, with a sandbox for its commands. Its file tools are outside that sandbox. KOLONİ sees each
  step first ([more](../use/permissions.md#agys-own-check)).

A chat's level is set in the chat. **New chats start at**, under **How it runs** of a saved Native provider, says where
new chats on it begin: **Same as Settings**, **Full auto** or **Full access**.

[![How CLIs are driven: one session per agent and one run per model step use KOLONİ's tools over its tool bridge; Native uses the CLI's own; what KOLONİ sees of each native CLI's own tools and who decides on them; sign-in folders, going on from the last answer, and compaction](../diagrams/cli-modes.svg)](../diagrams/cli-modes.svg)

*The ways a CLI runs, and who decides on its own tools. ([full size](../diagrams/cli-modes.svg))*

??? note "Other ways to run, and what was measured"

    - **One run per model step, with KOLONİ's tools** is offered for Claude Code only. It starts the CLI again for each
      step. A Codex provider saved so runs as **One session per agent**.
    - **Reads with its own tools; started without leave to write or run** is kept by an agy provider that was saved so.
      It is not offered to others.
    - As a session, Codex's own patch tool and agy's own tools cannot be taken off their lists. KOLONİ refuses each use,
      and they work with KOLONİ's tools instead (agy 1.4.9 or newer). Codex as a session on a model server of your own
      is not yet measured.
    - Where KOLONİ asks Codex with no tools at all (a judge's question, **Ask it something** on a source), Codex may list
      MCP resources with a tool of its own. KOLONİ answers that there are none, up to three times. Any other tool of its
      own ends the session.
    - The checks were measured on Claude Code 2.1.353, Codex 0.179.0 and Copilot 1.0.129 (Copilot on Windows only), not
      on other versions.
    - A Native CLI gets KOLONİ's **Team** tools (opening sub-agents, new skills, asking you, To-do, notes and memory), the
      [browser and Diagram pictures](../tools/built-in.md) where its role has them and the Tools page has them on,
      `show`, its role's [MCP servers](../tools/mcp.md#giving-a-server-to-roles) and the
      [skills](../tools/skills.md#giving-a-skill-to-roles). **Notify you** needs **Show a desktop notification** on and a
      chat with a folder; at most 6 a minute for one chat.

## Sign-in for Claude Code and Codex

**Sign-in** has two choices:

- **My own** uses the sign-in in your home folder (`~/.claude` or `~/.codex`), the one your terminal uses.
- **Its own for KOLONİ** gives this provider a sign-in folder of its own.

To use **Its own for KOLONİ**:

1. Pick it under **Sign-in** and save the provider. Until you log in, the provider does not run.
2. Copy the command from the [Setup box](#the-setup-box) into a **new** terminal window. The command points that window
   at this provider's folder, so close the window afterwards.
3. Finish the login in your browser. Look first which account the browser is on.
4. Press **Check again**.

KOLONİ never sees the token. **To sign in again, or with another account**, in the box, gives the same command later.

### Several accounts

Add one provider for each account, each on **Its own for KOLONİ**. They run side by side, and you never switch accounts.
For a second GitHub account, add a second Copilot provider with a token of that account. A token has not been tried on a
real account yet, and KOLONİ takes the plan reading of two Copilot providers for one: when one is at its limit, the other
is held back too.

**Accounts are not used to get past a limit.** When one account reaches its plan's limit, KOLONİ never moves its work to
another account of the same CLI. It may move to another kind of provider. New sub-agents may open on the account you put
the chat on: that one is your own choice.

### Your own Claude Code setup

A **Native** Claude Code provider has **Use my own Claude Code setup**. Off, it starts with only the project's own
`.claude` settings, and none of your personal skills, plugins, hooks and MCP servers. On, it starts with your setup,
which KOLONİ neither shows nor approves.

Codex run **Native** has your own Codex skills, MCP servers and the connectors of your ChatGPT account (GitHub, its online
workspace) switched off, so what you ask for is made in your project. Copilot starts without your plugins and
MCP servers. Give them through KOLONİ's [Tools](../tools/built-in.md) page instead.

### A model server instead of a plan

Claude Code, Codex and Copilot can also **Use a model server of your own instead (optional)**: give the **Model server
address** on this machine or your network. No sign-in and no plan are used then.

### With My own, KOLONİ's chats are in your own history { #sessions-in-your-own-folder }

With **My own**, the sessions of KOLONİ's agents lie in your own `~/.claude` or `~/.codex`: your messages, and what the
agents read and wrote. `claude --resume` and `codex resume` can list them.

- **KOLONİ never removes anything there**, not even when you delete a chat, a project or the provider. The sessions stay
  until you delete them, or the CLI clears old ones itself. To keep them apart, choose **Its own for KOLONİ**.
- **If you delete one**, the next answer starts a new session, is sent the whole chat, and says so.
- **If you go on in one from a terminal, or sign in to another account**, KOLONİ's next answer goes on in that session,
  on that account, where the CLI takes it. Neither was tried.
- KOLONİ does not write its projects into your `~/.codex/config.toml` as trusted. It tells Codex so for the one run,
  unless your own settings already say something of that folder or its repository.

## Codex

**Its sandbox.** Run **Native**, Codex writes and runs commands in a sandbox of its own. On **My own** it stays as you
set it up. With **Its own for KOLONİ**, or on a model server of your own:

| System | What to do |
|---|---|
| Windows 11, up to date (24H2 from build 26100.9278, 25H2 from build 26200.9278, or later) | Nothing. KOLONİ asks Codex for Windows' own sandbox. No administrator is needed. Two accounts at work at once, and an older Codex, were not tried. |
| An older Windows | Codex stops before it acts and says so. Update Windows, or run the provider as **One session per agent**. |
| macOS | Nothing, it is built in. |
| Linux | Install `bubblewrap` with your package manager. |

**A server on this computer.** On Windows Codex's commands can open `localhost` and `127.0.0.1`: a Tester or a Reviewer
tries your program while it runs. Which sandbox they do it in depends on the agent and its sign-in:

| Agent | Where it runs | What it reaches |
|---|---|---|
| Changes no files, any sign-in | Windows' own sandbox (Windows 11, up to date) | This computer only |
| Writes, a sign-in for KOLONİ alone or a model server | Windows' own sandbox | This computer only |
| Writes, **My own** | The older sandbox, where your `config.toml` says `[windows] sandbox = "elevated"` and the agent has web tools | This computer and the internet, both whole. Otherwise no `localhost` |

In all three KOLONİ's own data is shut to them, the key to its page too. Before each answer KOLONİ checks that the sandbox
really holds Codex's commands so. If it does not, Codex starts with no way to `localhost`. In the older sandbox Codex
leaves a rule on those folders that keeps out its sandbox's own Windows users, nobody else. Where your `config.toml` shuts
the temp folders (`exclude_slash_tmp`, `exclude_tmpdir_env_var`), an agent that writes has no `localhost`
([limits](../reference/known-limits.md#codex-run-native)).

!!! warning "Set up Codex's older sandbox for your own Codex only"
    Do not run `codex sandbox setup --elevated` for an account folder KOLONİ made. The setup belongs to the whole computer:
    done for a second folder, it changes the passwords of the two Windows users the sandbox runs as, and the first folder
    keeps the old ones (seen once, 30 December 2026). KOLONİ never asks for that sandbox in a folder of its own.

Run as **One session per agent**, Codex needs no sandbox: its own tools are off (where Codex has no sandbox, tested with
a stand-in only).

??? note "When Codex answers while a call is still running"

    Codex sometimes gives its final answer while one of KOLONİ's tools it called is still at work. The answer then waits
    for that call to end, and ends with a line saying so. A command has no time limit unless you set a **Longest
    command**. **Stop** ends the wait and the call. A question to you that is still open closes with the answer. The next
    answer starts a new thread and is sent the whole chat. Why Codex answers early is not known yet.

??? note "Where Codex's threads are kept, and when they are removed"

    A thread is a file, `sessions/…/rollout-…-<thread>.jsonl`, in your own `~/.codex` with **My own**, or in
    `runtime/cli-homes/<provider id>/` with **Its own for KOLONİ**
    ([Data and privacy](../security/privacy.md#where-your-data-is)). In that second folder KOLONİ removes the thread of
    another topic when an answer to your message starts in a new topic, with its chat or project, and at KOLONİ's start
    when no agent goes on in it. It also removes one whose answer failed or was stopped.

## GitHub Copilot CLI

- **Sign-in**: leave **API key** empty to use your GitHub sign-in (`gh auth login`), or give a fine-grained GitHub token
  with the Copilot Requests permission. A token has not been tried on a real account yet.
- **Model**: pick one. `fusion` lets Copilot choose a model for each request; the answer shows which one it took
  (`fusion → gpt-6-luna`). With no model, Copilot's default spent 7.12 AI credits on a short answer that `auto` gave for
  0.18 (measured once, 7 Nov 2026).
- **Models your account has, Routing and credits**: see [Copilot on your GitHub account](copilot.md).
- **Thinking**: Off to Max. A level the model does not take gives no error, and `fusion` takes none.
- **Web**: Copilot has no web search of its own. Run Native, it gets KOLONİ's **Search the web**, **Web requests** and
  **Read pages** where its role has them and they are on. For **Read pages** of other agents it comes after Claude Code
  and Codex, as each read is one premium request ([Reading a page](../tools/built-in.md#reading-a-page)).
- **Your own model server**: set **Server type**, **Most prompt tokens** and **Most output tokens**. **Never connect to
  GitHub** then means no sign-in, no telemetry, no update check and no web tools.

??? note "Versions, and changes on models other than Claude"

    - Copilot updates itself when you run it yourself, and KOLONİ then runs that version too.
    - Native needs Copilot 1.0.114 or newer, with [the mode its level asks for](../use/permissions.md#copilots-own-check).
      Without it, the answer stops before it acts and says to update Copilot or run it as a session. A Copilot that does
      not say its version, or speaks a protocol KOLONİ does not know, runs as **One session per agent**; its
      frame says why.
    - Models such as gpt-6-luna and mai-code-2-flash change files with `apply_patch`. Each file of a patch is held to
      KOLONİ's limits and has its own row. If one file is refused, the whole patch is.

## Experimental CLIs

agy is less measured than the rest. It is under **Experimental** in **Add a provider**, and its frame is tagged
**Experimental**.

!!! warning "Google's terms"

    The page says before you add it: "Google's terms forbid using Antigravity through another app; your Google account
    may be suspended." See [Subscription rules](subscription-rules.md).

A new agy starts at **One session per agent**; **Native** is offered too. **Let agy search too** (Settings › Memory and
web) shows once you have an agy provider.

agy works as the other CLIs do in most things:

- It [goes on from its last answer](#going-on-from-the-last-turn), run either way.
- Run **Native** it reads a word you send while it works in the same answer, and a
  [long command](../use/talk-while-agents-work.md#commands-in-the-background) goes on after its answer. Both need a recent
  agy: the word, and going on from the last answer, 1.6.2 or newer.
- A model that agy lists once for each level is offered once, and you choose the
  [level](../agents/roles.md#how-hard-it-thinks) as for any model: Low, Medium, High or Xhigh. A name with its level that you
  saved before keeps working, at that level.

What stays different is under [Known limits](../reference/known-limits.md#agy).

## Going on from the last answer { #going-on-from-the-last-turn }

Claude Code, Codex, Copilot and agy keep one session for a [topic](../memory.md#topics): each answer goes on in it and is
sent only what is new. This holds run **Native** or as **One session per agent**, on either sign-in.

- **A new session starts** with **New topic**, or when the model, folder, permission level, role setup or **How it runs**
  changes. If the CLI cannot go on in the old one, it starts a new one, is sent the whole chat, and the record says so.
- **The CLI compacts its session itself** when its window is nearly full. After that it knows the earlier messages only
  from its own summary, and details can be lost. **Summarise a long context at** does not apply to it. For agy this
  was not measured.
- **Put a rule that must last** in the project's `AGENTS.md`.
- **Press New topic for other work.** It starts fresh, and costs less.
- **An answer that an agent's report wakes is a full run of the CLI on your plan**
  ([Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background)).

Claude Code run **One run per model step**, and Claude Code or Codex on a model server of your own start each answer anew
and are sent the whole chat. So is an agy that only reads. KOLONİ summarises that chat past **Summarise a long context
at** of the number you set for the model, or else of the model's window in the catalogue. For agy the catalogue has none,
so set one under [How much it reads](../agents/roles.md#how-much-it-reads). One run per model step is never summarised:
each step is sent a trimmed history.

**When the context fills during an answer**, and the Orchestrator was working alone, KOLONİ summarises its earlier work
and starts the answer again, once, with a line in the chat. **Stop** stops that too. If it fills again, start a **New
topic** or set a smaller number for the model. In these cases nothing is started again:

- The Orchestrator had opened sub-agents. KOLONİ summarises after the failure: send your message again.
- One message is larger than its model takes. Send a shorter one, or use a model with a larger window.
- It was a plan's answer or a To-do task's.
- KOLONİ did not know the CLI's words for a full context. It knows Copilot's and Codex's, not Claude Code's or agy's.
  Start a **New topic** and send the message again.

??? note "What was measured"

    - On 22 Dec 2026 Claude Code (haiku), Codex and Copilot went on in one session over several answers, run either way.
      Claude Code (either way) and Codex (as a session) did so past their own compaction and still knew the first
      message's word and rule. Codex no longer knew details of files it had read. Copilot past its compaction is not
      measured. A Codex thread grew to 166,000 of its 258,400 tokens without compacting.
    - On 26 Dec 2026 agy 1.6.2 and 1.6.4 went on in their conversation in a new run and remembered it, on 1.6.2 with 11,276 of 15,916 input
      tokens from the cache. How it shortens a conversation that fills its window is not measured.
    - By Copilot's price list of 22 Dec 2026, some models cost more per token once a prompt passes a size:
      claude-haiku-5.5 five times as much past 100,000 tokens, gpt-6-luna twice as much for input past 272,000.
      claude-sonnet-5.6 costs the same throughout.
    - Copilot took 272,000 tokens of prompt for gpt-6-luna on the default context, where the catalogue says 1,050,000.
      Run Native, Copilot says its own window and the agent keeps it where you set no number for the model. As
      a session, set the model's number to what your context tier takes.
    - One of Copilot's wordings for a full context was seen live (CLI 1.0.107). The others, and Codex's (0.179.0), were
      read in their programs.
    - The chat KOLONİ sends leaves out older tool outputs past about 240,000 characters, so only a chat with very long
      messages reaches the summary.

How full the context is shows in the top bar and in the agent's details
([What each CLI says](../money/usage.md#what-each-cli-says)).

## Plan meters

The provider's jar shows what is left of your plan. **Read now** reads it again, without
calling a model; only a Claude Code that does not answer takes one short request on your plan. See [Plan meters](../money/usage.md#plan-meters).

For Claude Code, the **Limits** tab also offers **Keep it fresh from your Claude Code sessions**: a status line you add
to your own Claude Code settings, so that your sessions report what is left. Its command carries a key of its own, and
KOLONİ takes a reading only with that key and only from this machine. The key is on the command line, so another program
on this machine can read it and send a reading too. KOLONİ refuses a reading that cannot be true, a newer reading of its
own replaces it, and no reading holds Full auto's judge back ([Security model](../security/model.md)).

## Qoder is no longer supported

KOLONİ does not run Qoder. A Qoder provider you added before stays on the Models page, switched off for good. A chat or
role that still names it fails and says why. To clear it up:

1. Pick another model for the chats and roles that used it.
2. If it was your default provider, make another one the default. If it is your only provider, add
   another first: the last one cannot be deleted.
3. Open its **Settings** and press **Delete provider**.

See [CLIs](../reference/cli.md) for what has been measured of each CLI.
