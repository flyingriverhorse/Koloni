# Providers

A provider is where your agents' models run: a CLI you already pay for, an API key, or a model server of your own. You
add and change them on the **Models** page, from the left rail. Each provider is a card that shows how it is paid for
and what it has left. Click a card to open its window.

![The Models page: a card each for Local, Claude Code, Codex and an API key, the two CLIs with what is left of the week's plan; Add a provider; and the Strongest, Balanced and Fast tiers with their models](../images/models.png)

*The Models page: a card for each provider, and the three tiers under them.*

## Which way do I add my model?

[![Which way do I add my model: a plan with Claude Code, Codex or GitHub Copilot is added as that CLI, run Native; an API key as Anthropic API or an OpenAI-compatible server; a llama.cpp model as an OpenAI-compatible server on this machine; agy is experimental and Google's terms forbid it; then Test, and give each model a tier](../diagrams/add-model.svg)](../diagrams/add-model.svg)

*Start from what you already have. ([full size](../diagrams/add-model.svg))*

| You have | Kind to pick | The steps |
|---|---|---|
| A plan with Claude Code, Codex or GitHub Copilot | **Claude Code (CLI)**, **Codex (CLI)** or **GitHub Copilot CLI** | [Set up a CLI](setup-cli.md) |
| agy (Google Antigravity) | **agy (CLI)**, [experimental](setup-cli.md#experimental-clis) | [Set up a CLI](setup-cli.md) |
| An Anthropic API key | **Anthropic API** | [Set up an API provider](setup-api.md) |
| A key for another service with the OpenAI API | **OpenAI-compatible server** | [Set up an API provider](setup-api.md) |
| A model on your own machine | **OpenAI-compatible server** | [Set up a local model](setup-local.md) |

## Adding a provider

1. Press **Add a provider**.
2. Give it a **Name** and pick its **Kind**.
3. Fill in what the kind needs: an **Address**, an **API key** or nothing at all for a CLI. "Keys are kept in plain text
   in KOLONİ's local database on this machine."
4. Press **Add provider**. A CLI's window goes on at its [Setup box](setup-cli.md#the-setup-box); any other closes.
5. Open it and press **Test**.
6. On its **Models** tab, give the models a [tier](tiers.md), so that agents can be given one.

The first provider on the page is the **default**: a new chat runs on it.

## The provider window

It has the tabs **Models**, **Connection** and **Limits**. A server on this machine also has **Server**.

What **Connection** holds, besides what you filled in:

| Field | What it does |
|---|---|
| **Default model** | The model used when nothing else names one. |
| **At most this many agents at once** | How many agents may run here at the same time. It starts at 3 for a CLI and 8 for a service. For a llama.cpp server it is the server's own number of slots. |
| **Agents may use this provider** | Whether agents may pick it by themselves ([Agents may use](tiers.md#agents-may-use)). |
| **What it is good for** | A short note that agents read when they choose, up to 300 characters. |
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

Each provider has an **on / off** switch, on its card and at the top of its window. Off, nothing new starts on it: no
chat, no agent, no learning. Its key and settings stay. An answer already running goes on until it ends; **Stop** ends
it now.

## The models of a provider

The **Models** tab lists the models that you and agents can pick, at most 30. Each change saves at once.

| Column | What it does |
|---|---|
| **Tier** | How strong the model is: fast, balanced or strongest. See [Tiers](tiers.md). |
| **Context**, **Max output**, **Thinking** | What the model can read, write, and its thinking levels. For Copilot on your GitHub account, **Context** sets its context tier, and on `fusion` its [Routing](copilot.md#routing). |
| **Price in / out (1M)** | The price for a million tokens; "plan" for a CLI. |
| **Agents may use** | On: agents may pick this model. Off: only you, in a chat's model picker. |
| **On** | Off: the model is not used at all. |

The mark beside a name says whether the model can be used now: **●** yes, **!** no (and why), **?** not known. **Check**
asks the CLI or server for its list again; no model is run. Open a row for **Its note for agents** (up to 240
characters) and **Used in 30 days**.

To put models on the list:

- **Add a model** adds one by name. A name cannot start with `-`.
- **Fill from the catalogue** proposes your rows, what the provider lists, and KOLONİ's model catalogue. Nothing changes
  until you press **Save these models**.
- **More in …**, below the list, holds models the CLI keeps out of its own picker. Press one to add it.

At the top of the page, **Update catalogue** downloads a newer model catalogue, and **Keep the catalogue fresh** lets
KOLONİ do that by itself.

### Codex and Claude Code's own lists

Codex and Claude Code tell KOLONİ which models they have, with no model request. So on these two:

- **●** means the CLI lists the model, **!** "not offered by the provider now" that it does not. A listed model may still
  not run on your account: only a request to it shows that. When Codex refuses one so, KOLONİ switches it off
  ("Not on your plan"), the agent goes to the next model of its list or tier, and no other agent begins with it.
  Where none of them is left, the Orchestrator is told and chooses another.
  A plan under **Plan first** goes to the next strongest model too, and to the chat's own where none is left.
  After a day it may be tried again, or as soon as you press **Check**, on every provider of that account.
  What you named stays: an agent on a model your last message named goes to no other, one on a provider you named only to
  that provider's other models of the tier, and the model you picked for a chat is asked each time.
- An alias shows the model it runs today: `opus → claude-opus-5-5`.
- A row with no note of yours takes the CLI's own description, and says so ("Codex's own list, read 10 Dec").
- **Thinking** shows the levels the CLI gives. A run sends the nearest level the model takes.

Press **Check** after you update the CLI, if its models did not change here. KOLONİ keeps the list until you press it,
sign in again, or change the plan or the command.

??? note "What a row can say, and where the context window comes from"

    - "Cannot be used: not installed" or "not signed in": see the [Setup box](setup-cli.md#the-setup-box).
    - "Not known if usable: the provider does not list its models; it is checked when first used": the CLI is too old to
      answer, or answered something else. It is asked again after five minutes.
    - **Context window** of a Codex model is Codex's own figure ("272,000 tokens, from Codex itself; Codex uses 95 % of
      it"). Where Codex names none, and for the other CLIs, it is the catalogue's figure for the provider's API: the CLI
      may use less. For `gpt-6-luna` the catalogue says 1,050,000 and Codex 272,000. "–" means neither is known. Hold
      the pointer over a cell to read where its figure came from.
    - Codex's figure shows on this page only. A role's **How much it reads** card, and what KOLONİ summarises against,
      use the catalogue's.
    - Measured on 10 Dec 2026 with Codex 0.172.0 and Claude Code 2.1.341.

## Which model a chat uses

The model button under the message box opens **Model for this conversation**. Pick a **Provider** and a **Model name**,
then press **Use this model**. It applies from the next answer.

This model runs the **Orchestrator**. The agents it opens run on their roles' models, and the window lists them: "This
model runs the Orchestrator. Agents run on their roles' models: …". A role set to **As the chat** runs on the chat's
model.

An agent's model is the first of these that can be used:

1. the model the Orchestrator named for the job (for a role whose model or **Try first** list you chose it names none,
   unless you name one in the chat);
2. the models its role lists under **Try first**, unless the job was given a tier;
3. the role's own model (**One model**);
4. the first model of the job's tier, or of the role's;
5. the chat's model;
6. the default provider.

A model that is switched off, down, past its limit or not open to agents is passed over. You set roles and their models
on the [Agents page](../agents/roles.md).

[![Model and tier choice: the order a model is tried in, the tier lists, limits and paid moves](../diagrams/models.svg)](../diagrams/models.svg)

*Where an agent runs: the order, tiers, limits and moves. ([full size](../diagrams/models.svg))*

## Plan meters

For Claude Code, Codex, agy and Copilot, the card and the top bar show how much of the plan is left. **Read now** on the
card reads it again; for Claude Code that is one short request. See [Plan meters](../money/usage.md#plan-meters).

!!! warning "A used-up plan with credits goes on spending"

    If your plan is used up and your account has credits (Codex says so), your messages run on the credits. So does what
    KOLONİ asks of that provider by itself: the [advisor](../agents/step-limits.md), the
    [judge of your words before a push](../use/permissions.md#two-keys-for-a-push), the providers it names to an agent
    whose model failed, and an answer that an agent's report wakes
    ([Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background)). The card says how many
    credits are left, or "on credits: unlimited". With no credits, the plan's limit holds these back.

## A model server on this machine: the Server tab

The **Server** tab starts and stops your own llama.cpp `llama-server`. "It starts only when you press Start, and stops
when KOLONİ closes. No agent can start it; Start runs exactly what is shown here." The steps are in
[Set up a local model](setup-local.md#starting-the-server-from-koloni).
