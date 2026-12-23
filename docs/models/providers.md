# Providers

A provider is where your agents' models run. Open **Models** on the left rail to see them. Each
provider is a card that shows how it is paid for (**subscription** for a CLI, **this machine** for a
server on your own computer, **API key** otherwise) and what it has left. A click on a card opens
its window.

![The Models page: the Local provider card, Add a provider, and the Strongest, Balanced and Fast tiers](../images/models.png)

*The Models page with one provider, a model server on this machine.*

## Kinds of provider

| Kind | What it is |
|---|---|
| **OpenAI-compatible server** | A server that speaks the OpenAI API and supports tool calls, such as llama.cpp's `llama-server` or a hosted API. Other OpenAI-compatible servers (Ollama, …) should work but are not tested. |
| **Anthropic API** | Anthropic's API, with your key. |
| **Claude Code (CLI)**, **Codex (CLI)**, **GitHub Copilot CLI**, **agy (CLI)** ([experimental](setup-cli.md#experimental-clis)) | A CLI on this machine that you are signed in to. It runs on your plan with that vendor. |

## Adding a provider

Press **Add a provider** ("A CLI with your subscription, an API key, or a server of your own").
Give it a **Name** and a **Kind**, then:

- For a server: its **Address** and, if it needs one, an **API key**. "Keys are kept in plain text in
  KOLONİ's local database on this machine."
- For the Anthropic API: an **API key** and a **Default model**.
- For a CLI: **Path to the command**, if it is not found by its name. KOLONİ never signs in for you.
  Once you add it, its window stays open at the **Setup** box, which says whether the CLI is installed and signed in, and
  gives the command for what is missing ([docs](setup-cli.md#the-setup-box)).

Press **Add provider** to save it. A CLI's window then goes on at its Setup; any other closes.

## The provider window

The window has the tabs **Models**, **Connection** and **Limits**. A server on this machine also
has **Server**.

**Connection** holds what you filled in when you added it, and:

- **Default model**: the model used when nothing else names one.
- **At most this many agents at once**: how many agents may run on this provider at the same time.
- **How it runs** (CLIs only):

| Option | What it means |
|---|---|
| One session per agent, with KOLONİ's tools | One CLI session per agent, using KOLONİ's tools and cards. agy's recommended way. |
| One run per model step, with KOLONİ's tools | Claude Code only: the CLI runs once per model step, slower, and the answer arrives all at once. |
| Native: its own tools, in the project | The CLI uses its own tools in your folder. A new Claude Code, Codex or Copilot provider starts here: its own check looks, not KOLONİ's judge, and Codex's steps KOLONİ sees at Full auto only after they ran. agy's own check looks too ([experimental](setup-cli.md#experimental-clis)). |
| Reads with its own tools; started without leave to write or run | agy only, and only where it was saved so before 0.2.1: it reads, and cannot change anything. |

- **New chats start at** (a saved provider that runs **Native**, 0.2.1), under How it runs: **Same as Settings** -
  the level Settings' **A new chat starts with** says, shown in brackets -, **Full auto** or **Full access**, saved
  at once, the first Full access in a browser with a confirm. A chat you open from this page on the provider's model
  starts at it; chats already open keep their own level, changed in their own menu. With any other way to run, and
  for an API or local model, there is no such choice and Settings' level says; a level you picked is kept and counts
  again on Native. Not offered while KOLONİ runs as administrator (root). See
  [Full access](../use/permissions.md#full-access).
- **Sign-in** (Claude Code and Codex): **My own** uses the sign-in in your home folder; **Its own for
  KOLONİ** keeps a separate one, and the [Setup box](setup-cli.md#the-setup-box) shows the command to log in to it.
  KOLONİ never sees the token.

The buttons at the bottom:

- **Save** saves the changes.
- **Test** checks the provider. For a CLI it only says whether the command was found: "It was not
  run, so sign-in is not checked." For the Anthropic API it asks for the model's details, which spends
  nothing. For an OpenAI-compatible server it sends one small request ("Call the ping tool.") to see
  whether the model can use tools; on a paid service that costs a few tokens. It then says "Reachable"
  and the model.
- **Try a real run** (CLIs): runs the CLI once on a one-word question. This counts against your plan.
- **Make default**: makes this provider the default, the first one in the list.
- **Remove key**: shown when a key is saved.
- **Delete provider**: deletes it at once, without asking. The last provider cannot be deleted ("At
  least one provider is needed"). Chats and roles that used it go back to having no choice.

## Switching a provider off

Each provider has an **on / off** switch, on its card and at the top of its window. "Off: nothing new
starts on it - no chat, no agent, no learning; its key and settings stay. An answer already running goes
on until it ends; Stop ends it now." Its card then says "switched off".

## The models of a provider

The **Models** tab lists the models that agents and you can pick, at most 30. Each row has:

| Column | What it does |
|---|---|
| **Tier** | How strong the model is: fast, balanced or strongest. See [Tiers](tiers.md). |
| **Context**, **Max output**, **Thinking** | What the model can take in, write out, and its thinking levels. On GitHub Copilot CLI on your GitHub account, **Context** sets its context tier, and on `fusion` its **Routing** ([GitHub Copilot CLI](setup-cli.md#github-copilot-cli)). |
| **Price in / out (1M)** | The price per million tokens; "plan" for a CLI. |
| **Agents may use** | On: agents may pick this model by themselves. Off: only you pick it, in a chat's model picker; KOLONİ starts no agent on it ([Agents may use](tiers.md#agents-may-use)). |
| **On** | Off: the model is not used. |

Open a row for more, such as **Its note for agents** (what the model is for, up to 120 characters)
and **Used in 30 days**. Each change saves at once.

Beside each model's name a mark says whether it can be used now: **●** usable now, **!** cannot be used
(and why), **?** not known. A CLI or server that lists its models is asked when you open the provider and
on **Check**; no model is run.

### Codex and Claude Code's own lists

Codex and Claude Code list their own models with no model request: Codex's app server answers `model/list`,
and Claude Code's first answer as it starts (to KOLONİ's `initialize`) names its models; KOLONİ sends it
nothing else. Measured on 10 Dec 2026 (Codex 0.172.0, Claude Code 2.1.341).

- Each row is marked by that list: **●** where the CLI lists it, **!** "not offered by the provider now"
  where it does not.
- An alias shows the model it runs today: `opus → claude-opus-5-5`. What is sent stays what you chose,
  the alias or the full name; both are usable. Claude Code's `default` is not a row: it is "no model named".
- A row with no note of yours takes the CLI's own description as **Its note for agents**, with where it
  came from beside it ("Codex's own list, read 10 Dec"). The team guide the Orchestrator reads says it as
  that CLI's list's words, after your own note and before the catalogue's; and that a listed model is not
  proven to run on your account: only a request to it shows that.
- **Thinking** shows the levels the CLI's list gives for the model, before the catalogue's; a run sends
  the nearest level the model takes.
- Models the CLI keeps out of its own picker (Codex's hidden ones, Claude Code's older ones) are under
  **More in …** below the list: press one to add it. **Fill from the catalogue** proposes only what the
  CLI's own picker shows.
- The list is read only while the CLI says it is signed in, and kept until you press **Check**, sign in
  again, change its plan or command, or the CLI's file changes (an update of one installed through a
  `.cmd` file may leave that file as it was: press **Check**). A CLI that is not
  installed or not signed in marks each row **!** "Cannot be used: not installed" (or "not signed in"). One
  too old to answer, or that answers something else, shows what it showed before: "Not known if usable: the
  provider does not list its models; it is checked when first used"; it is asked again five minutes on. Claude Code gets 30 seconds to answer, Codex 40.
- **Context window** of a Codex model is first the figure Codex's own catalogue gives: with its list KOLONİ reads
  that catalogue (`codex debug models`, no model request; 15 more seconds at most), and the row says "Context window
  272,000 tokens, from Codex itself; Codex uses 95 % of it". Where Codex does not name the model, the window is
  models.dev's, said to be the provider's API figure: the CLI may use less (for `gpt-6-luna` models.dev gives
  1,050,000 tokens, Codex's catalogue 272,000). Copilot's, Claude Code's and agy's models show models.dev's figure
  the same way, or "–" (an alias like `fable` shows which model's figures they are). On a Codex row "–" reads "Not
  known: models.dev does not list it, and Codex's own catalogue did not say" - the catalogue may also not have been
  read (an older Codex, a read that timed out, not signed in, none yet since KOLONİ started: press **Check**). Hold
  the pointer over a cell to read where its window came from. Codex's figure is shown on this page only: a role's **How much it reads** card
  and what KOLONİ summarises against keep the catalogue's window.

**Add a model** adds one by name (a name is one line and cannot start with `-`: it goes to a CLI as the value of `--model`, so one that looks like an option is refused where a provider's, a chat's, a role's (its **Try first** list too) or a knowledge's model is saved, and **Fill from the catalogue** and a server's list skip it; a name already saved that starts so is not changed, but nothing is started with it - agents are not offered it. A role run inside Claude Code is given its model only where that model may run: on the provider's list where **Never run a model that is not on this list** is ticked, and switched on). **Fill from the catalogue** proposes a list: your rows first, then
what the provider lists with your key, then the bundled models.dev catalogue's models (of Copilot's and agy's, only
those the CLI itself lists, where it answered), with their
details; nothing changes until you press **Save these models**. At the top of
the page, **Update catalogue** downloads a newer catalogue, and **Keep the catalogue fresh** lets
KOLONİ do that by itself.

## Which model a chat uses

The model button under the message box opens **Model for this conversation**: a **Provider** (the
first option is the default) and a **Model name**. **Use this model** applies it from the next answer.
It runs the Orchestrator. The agents it opens run on their roles' models - a role with no model of its
own takes its tier's first, not the chat's - and the window lists them for this chat: "This model runs the
Orchestrator. Agents run on their roles' models: gpt-6.1-sol: Coder, Debugger · haiku: Reviewer", grouped
by model. A role whose **Which model** is **As the chat**, or that is set to the chat's provider with no model
of its own, runs on the chat's model and shows the one you are choosing.

An agent's model is chosen in this order:

1. the models the role lists under **Try first**, in your order, unless the agent that opens it gave the job a tier;
2. the role's own model (**One model**);
3. the first model of the role's tier, or of the tier the opener gave the job;
4. the chat's model;
5. the default provider, the first one in the list.

A model past its limit, down, switched off or not one agents may use is passed over, and the next is
tried. Roles and their models are set on the Agents page.

[![Model and tier choice: the order a model is tried in, the tier lists, limits and paid moves](../diagrams/models.svg)](../diagrams/models.svg)

*Where an agent runs: the full order, tiers, limits and moves. See also [Tiers](tiers.md) and [Limits](limits.md).*

## Plan meters

For Claude Code, Codex, agy and Copilot, the top bar shows how much of the plan is used, from what
each CLI last reported. Click a meter to open Usage. On a provider's card, **Read now** reads the plan
again; for Claude Code that is one short request. A plan used up that your account's credits carry on
(Codex says so) says so: its card with how many are left ("0% left this week · on credits: 15,476.37 left"),
its meter "Codex 100% · on credits", the number on hover, and "on credits: unlimited" where the credits have no end;
otherwise the balance is behind the card's ⓘ. Claude Code's, Copilot's and agy's readings carry no credits.

**What a used-up plan with credits still runs** (0.2.1). Everything you type already ran on the credits. Since 0.2.1 so
does what KOLONİ asks of that provider by itself: the [advisor](../agents/step-limits.md), the
[judge of your words before a push](../use/permissions.md#two-keys-for-a-push), the providers named to an agent whose
model failed, and the Orchestrator's answer that an agent's report wakes
([Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background)). **These spend your account's
credits**; before, they stopped at the full window. Without credits, or where the reading knows none, a plan at its
limit holds them back as before.

## A model server on this machine: the Server tab

For an OpenAI-compatible server on this machine, the **Server** tab starts and stops your llama.cpp
`llama-server`. Set **Program** to the full path of `llama-server` in your llama.cpp build (the one on
PATH is filled in when there is one), choose the **Model** from the `models` folder next to it, set the context, GPU layers and the other
values, then press **Start**. **Server output** shows what the server prints. "It starts only when you
press Start, and stops when KOLONİ closes. No agent can start it; Start runs exactly what is shown
here."
