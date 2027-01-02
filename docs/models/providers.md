# Providers

A provider is where your agents' models run: a CLI you already pay for, an API key, or a model server of your own. You
add and change them on the **Models** page, from the left rail.

![The Models page: a frame for Claude Code, Codex and Local, the two CLIs with a jar that shows what is left of the plan, and in each frame its models as cells; beside them the model that is open, with your word on it](../images/models.png)

*The Models page: a frame for each provider with its models, and beside them what you opened.*

## What the page shows

- **A frame for each provider.** Its line says how it is paid for and when its plan was last read, with **Read now** or
  **Check**, **Settings** and its on / off switch.
- **A jar.** The honey is what is **left** of the plan, with the credits under it where the CLI says them. For a key paid
  per token the jar says what you spent today. No honey and "not known" means nobody read the plan yet. Press the jar for
  the provider's limits.
- **A cell for each model.** Without a click it says whether the model can be used now or why not, what it is good for, its
  [tier](tiers.md), how much it reads, and whether **Agents** may use it. A gold edge means you wrote the words yourself.

What a model is good for is the first of these that is known: your word (**You:**), what [the web says](#research)
(**Web:**), the CLI's own list, KOLONİ's catalogue. With none, the cell says **Say what it is good for**.

**not checked yet** means nobody asked since KOLONİ started: by itself the page asks only what is left of a plan. Open the
provider or one of its models, or press **Read now** or **Check**.

Press a model's name to read it beside:

- **Your word**: what it is good for, up to 240 characters. It is kept as you leave the box; if it cannot be saved, it
  stays there with the reason.
- **Lately, and why it was picked**: its last jobs, each with the Orchestrator's reason and what became of it. Press one to
  open its agent.
- **From the web**: what a [research](#research) found, with its pages.
- **Agents may use it**, and for Copilot **Context** and **Routing**.
- **More**: **On**, its tier and place in the reserve, its sizes, thinking levels and price with where each came from, what
  it was used for in 30 days, and **Remove from the list**.

## Research my models { #research }

**Research my models**, at the top of the page, looks up on the web what the models open to agents are good at, and keeps
two short sentences on each, with its pages and the day.

- It starts only when you press it, and stops with **Stop**. Each model is kept as it is looked up, so one that stops half
  way, by **Stop**, an error or the plan's limit, keeps what it finished; the others stay as they were. The page says how
  many were looked up and why it stopped. The button then reads **Research the other 4** and looks up only those that
  were left; **or all 10** beside it goes over all of them. After KOLONİ restarts it is **Research my models** again.
- **It runs on a plan, never on a key paid per token.** The plan of Claude Code, Codex or GitHub Copilot with the most left
  pays, and the page says which. A plan that is used up does not pay with its credits: before each model the page looks at
  the plan's last reading, and stops at its limit. If what is left of no plan is known now, press **Read now** first.
- What it finds is in the file `models.md` in [KOLONİ's data folder](../reference/folders.md). **Read or edit it all** opens it
  beside. What you write there stays, and so does an entry you change: the next research leaves it as it is.
  When a later research finds nothing on a model, the entry it had stays. Save the file as UTF-8 when you edit it in another
  program: where KOLONİ cannot tell its encoding, it writes nothing in it and says so.
- **Undo** brings back the file as it was before the last research. Where you went on with the rest, that is before the
  first of those rounds. What you wrote in it since goes too; it asks first.

The Orchestrator reads what was found as a quotation from the web, after your own word. A web page can be wrong, or
written to sell: that is why its pages stand beside it. It opens no model that is not open to agents.

## Which way do I add my model?

[![Which way do I add my model: a plan with Claude Code, Codex or GitHub Copilot is added as that CLI, run Native; an API key as Anthropic or Another service; a llama.cpp model as Your own model server; agy is experimental and Google's terms forbid it; then Test, and give each model a tier](../diagrams/add-model.svg)](../diagrams/add-model.svg)

*Start from what you already have. ([full size](../diagrams/add-model.svg))*

| You have | What to pick | The steps |
|---|---|---|
| A plan with Claude Code, Codex or GitHub Copilot | **Claude Code**, **Codex** or **GitHub Copilot** | [Set up a CLI](setup-cli.md) |
| agy (Google Antigravity) | **agy**, [experimental](setup-cli.md#experimental-clis) | [Set up a CLI](setup-cli.md) |
| An Anthropic API key | **Anthropic** | [Set up an API provider](setup-api.md) |
| A key for another service with the OpenAI API | **Another service** | [Set up an API provider](setup-api.md) |
| A model on your own machine | **Your own model server** | [Set up a local model](setup-local.md) |

## Adding a provider

1. Press **Add a provider** and say what you have: **Claude Code**, **Codex** or **GitHub Copilot**, a key for **Anthropic** or
   **Another service**, or **Your own model server**. agy is under **Experimental**.
2. Fill in what it needs: an **Address**, an **API key**, a **Default model**, or nothing at all for a CLI. The rest is folded
   under **More settings (optional)**. "Keys are kept in plain text in KOLONİ's local database on this machine."
3. Press **Add provider**. A CLI goes on at its [Setup box](setup-cli.md#the-setup-box).
4. Press **Test** on its **Connection** tab.
5. Give its models a [tier](tiers.md), so that there is a next one where a model cannot run.

The provider marked **default** is the one a new chat runs on. On a fresh install KOLONİ gives that place, once, to the first
CLI that is ready; after that only you change it, with **Make default**.

## A provider's settings { #the-provider-window }

**Settings** on a provider's frame opens them beside the models. They have the tabs **Models**, **Connection** and **Limits**. A server on this machine also has **Server**.

What you type on **Connection** is kept when you press **Save**; leaving with something unsaved asks first. It holds, besides
what you filled in:

| Field | What it does |
|---|---|
| **Default model** | The model used when nothing else names one. |
| **At most this many agents at once** | How many agents may run here at the same time. It starts at 4 for a CLI, the Orchestrator and three beside it, and at 8 for a service. While you set no number for a CLI, the Orchestrator's answer to you does not wait for a place. For a llama.cpp server it is the server's own number of slots. |
| **Agents may use this provider** | Whether agents may pick it by themselves ([Agents may use](tiers.md#agents-may-use)). |
| **Your word on all its models together** | A short note that the Orchestrator reads when it chooses, up to 300 characters. |
| **How it runs** (a CLI) | Whose tools the CLI works with: [Session or Native](setup-cli.md#how-it-runs). |
| **New chats start at** (a saved Native provider) | The permission level of a new chat on this provider: **Same as Settings**, **Full auto** or **Full access**. It saves at once. Chats already open keep their level. See [Full access](../use/permissions.md#full-access). |
| **Sign-in** (Claude Code, Codex) | **My own** or **Its own for KOLONİ**: [which account it uses](setup-cli.md#sign-in-for-claude-code-and-codex). |

The buttons at the bottom:

- **Save** saves the changes.
- **Test** checks the provider. What it does depends on the kind:
    - An OpenAI-compatible server gets one small request, to see whether the model can use tools. On a paid service that
      costs a few tokens. It then says "Reachable" and the model.
    - The Anthropic API is asked for the model's details, which spends nothing.
    - A CLI is only looked for: "It was not run, so sign-in is not checked." For Copilot on GitHub it also says when
      Copilot says it is signed out. On a model server of your own, the server is asked too.
- **Try a real run** (a CLI) asks it one short question. This counts on your plan. It says which model answered, and
  **Add it to the list** puts that model on the list.
- **Make default** makes it the first in the list.
- **Remove key** shows when a key is saved.
- **Delete provider** deletes it at once, without asking. Chats and roles that used it go back to having no choice. The
  last provider cannot be deleted.

## Switching a provider off

Each provider has an **on / off** switch, on its frame. Off, nothing new starts on it: no
chat, no agent, no learning. Its key and settings stay. An answer already running goes on until it ends; **Stop** ends
it now.

## The models of a provider

A provider has at most 30 models. Each change saves at once, on the model's cell or beside it.

| Setting | What it does |
|---|---|
| **Tier** | How strong the model is: fast, balanced or strongest. See [Tiers](tiers.md). |
| **Agents** | On: agents may pick this model. Off: only you, in a chat's model picker. |
| **On** | Off: the model is not used at all. |
| **Your word** | What it is good for. The Orchestrator reads it first. |
| **Context**, **Routing** (Copilot on your GitHub account) | Its context tier, and for `auto` and `fusion` its [Routing](copilot.md#routing). |

The words beside a name say whether the model can be used now: "usable", "not checked yet", or why not. **Check** asks the
CLI or server for its list again; no model is run.

To put models on the list, open the provider's **Settings**. On its **Models** tab:

- **Add a model** adds one by name. A name cannot start with `-`.
- **Fill from the catalogue** proposes your rows, what the provider lists, and KOLONİ's model catalogue. Nothing changes
  until you press **Save these models**.
- **More in …**, below the list, holds models the CLI keeps out of its own picker. Press one to add it.

At the foot of the page, **Update catalogue** downloads a newer model catalogue, and **Keep the catalogue fresh** lets
KOLONİ do that by itself.

### Codex and Claude Code's own lists

Codex and Claude Code tell KOLONİ which models they have, with no model request. So on these two:

- "usable" means the CLI lists the model, "not offered by the provider now" that it does not. A listed model may still
  not run on your account: only a request to it shows that. When Codex refuses one so, KOLONİ switches it off
  ("Not on your plan"), the agent goes to the next model of its list or tier, and no other agent begins with it.
  Where none of them is left, the Orchestrator is told and chooses another.
  A plan under **Plan first** goes to the next strongest model too, and to the chat's own where none is left.
  After a day it may be tried again, or as soon as you press **Check**, on every provider of that account.
  What you named stays: an agent on a model you named for the job goes to no other, one on a provider you named only to
  that provider's other models of the tier, and the model you picked for a chat is asked each time.
- An alias shows the model it runs today: "Today it is claude-opus-5-5".
- A model with no word of yours and none from the web shows the CLI's own description, and says so ("Codex's own list:").
- **Thinking levels** shows the levels the CLI gives. A run sends the nearest level the model takes.

Press **Check** after you update the CLI, if its models did not change here. KOLONİ keeps the list until you press it,
sign in again, or change the plan or the command.

??? note "What a model can say, and where the context window comes from"

    - "Cannot be used now: not installed" or "not signed in": see the [Setup box](setup-cli.md#the-setup-box).
    - "Not checked yet: the provider does not list its models; it is checked when first used": the CLI is too old to
      answer, or answered something else. It is asked again after five minutes.
    - **Context window** of a Codex model is Codex's own figure ("272,000 tokens, from Codex itself; Codex uses 95 % of
      it"). Where Codex names none, and for the other CLIs, it is the catalogue's figure for the provider's API: the CLI
      may use less. For `gpt-6-luna` the catalogue says 1,050,000 and Codex 272,000. "?" on a cell means
      neither is known. Where a figure came from stands under it, in the model's **More**.
    - Codex's figure shows on this page only. A role's **How much it reads** card, and what KOLONİ summarises against,
      use the catalogue's, or [the number you set](../agents/roles.md#how-much-it-reads).
    - Measured on 10 Dec 2026 with Codex 0.172.0 and Claude Code 2.1.341.

## Which model a chat uses

The model's name on the line over the message box opens **Model for this conversation**. Pick a **Provider** and a **Model name**,
then press **Use this model**. It applies from the next answer.

This model runs the **Orchestrator**, which plans the work, hands it out and checks what comes back. Where the Orchestrator's
role has a model of its own, that one runs it, and the window says so. Pick a strong one:
a small model skips more of that. It can still give small jobs to cheaper models. The agents it opens run on their roles'
models, and the window lists them: "Agents run on their roles' models: …". A role set to **As the chat** runs on the chat's
model. Where you pick one of the **Fast** tier, a line there says so; the chat runs on it all the same.

Where you picked no model, a chat runs on its provider's **Default model**. With none of those either, on a CLI:

- **On a new installation** the Orchestrator runs on the first **Strongest** model of the provider's
  [list](tiers.md). The agents it opens with no model named take a **Balanced** one, so the strong model
  is not spent on small jobs. A strong model uses a small plan up faster.
- **Where KOLONİ was used before this rule**, the chat stays on the list's **Balanced** model, or the nearest to it.
- **With an empty list**, as on the first day, KOLONİ names none and the CLI runs its own default. Codex marks that
  one in its list, so the first steps and the model's button name it, unless your Codex settings use a profile. Claude Code
  does not say it reliably: the button says only "own default", and each answer names the model that wrote it.

An agent's model is the first of these that can be used:

1. the model the Orchestrator named for the job (for a role whose model or **Try first** list you chose it names none,
   unless you name one in the chat);
2. the models its role lists under **Try first**, unless the job was given a tier;
3. the role's own model (**One model**);
4. the first model of the job's tier, or of the role's;
5. the chat's model;
6. the default provider.

A model that is switched off, down, past its limit or not open to agents is passed over. So is one on a plan that was
[used up](limits.md#a-plan-that-is-used-up) when KOLONİ last read it. You set roles and their models on the
[Agents page](../agents/roles.md).

[![Model and tier choice: the order a model is tried in, the tier lists, limits and paid moves](../diagrams/models.svg)](../diagrams/models.svg)

*Where an agent runs: the order, tiers, limits and moves. ([full size](../diagrams/models.svg))*

## Plan meters

For Claude Code, Codex, agy and Copilot, the jar and the top bar show how much of the plan is left. **Read now** on the
frame reads it again, without calling a model; only a Claude Code that does not answer takes one short request on your plan. See [Plan meters](../money/usage.md#plan-meters).

!!! warning "A used-up plan with credits goes on spending"

    If your plan is used up and your account has credits (Codex says so), your messages run on the credits. So does what
    KOLONİ asks of that provider by itself: the [advisor](../agents/step-limits.md), the
    [judge of your words before a push](../use/permissions.md#two-keys-for-a-push), the providers it names to an agent
    whose model failed, and an answer that an agent's report wakes
    ([Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background)). The jar says how many
    credits are left, or "on credits: unlimited". With no credits, the plan's limit holds these back, and
    [KOLONİ's own picks go to another model](limits.md#a-plan-that-is-used-up).

## A model server on this machine: the Server tab

The **Server** tab starts and stops your own llama.cpp `llama-server`. "It starts only when you press Start, and stops
when KOLONİ closes. No agent can start it; Start runs exactly what is set here." The steps are in
[Set up a local model](setup-local.md#starting-the-server-from-koloni).
