# Tiers and Agents may use

## Tiers

A tier is how strong you say a model is: **fast**, **balanced** or **strongest**. You set it in the
**Tier** column of a provider's **Models** tab. **Fill tiers** fills them from the catalogue.

Tiers let KOLONİ pick a model for a job instead of one fixed name:

- a role can ask for a tier instead of one model;
- an agent that opens another can name the tier for the job, within its role's range.

**A model with no tier is only ever picked by name.**

### The tier lists

Below the provider cards, the Models page shows three lists: **Strongest**, **Balanced** and
**Fast**. Each lists its models, numbered in the order they are tried. Drag a model, or use its move
up and move down buttons, to change the order; each move saves at once. A model that agents may not
use is marked "off for agents". With no tiers at all, the page says "No model has a tier yet".

A model greyed with its provider's state ("not answering") shows how that provider looked when the
page read it. A provider that is not installed, not signed in or without a key is passed over until
KOLONİ sees it again: the page reads it, or you press its **Check**. A model server is passed over
after not answering for two minutes. Where every model of a tier looks so, the first is still tried.

## Agents may use

Each model has an **Agents may use** switch. On, agents may pick the model by themselves, for
example by its tier. Off, only you pick it, in a chat's model picker: KOLONİ starts no agent on it,
not even for a role whose own model it is (that agent does not open, and the Orchestrator is told
why).

A provider with no list of models has one switch for the whole provider: **Agents may use this
provider**. When you add a CLI account (Claude Code, Codex, GitHub Copilot CLI, agy), it is on from the start (since
0.2.2), and so is each model you put on its list; one click turns it off, before or after you add it. The CLIs KOLONİ
adds by itself at its first start are on too. For an API key
or a model server (a CLI on one too) it starts off: it may cost money per token. What you added before keeps what it had.
**Never run a model that is not on this list** keeps agents to the listed models. A web
search follows it too: a Codex, Claude Code or agy provider, or an Anthropic key, searches only on its
default model, so where that model is not listed, or the provider has no default model, the search
goes the next way.

An agent KOLONİ starts runs on a model you allowed for agents; where a provider has no list, on its
Default. Where a provider has a list, an allowed model is a row of that list with **Agents may use**
on; the provider's **Default model** counts only where it is such a row itself. That holds for every
agent KOLONİ starts: one the Orchestrator opens, one it goes on with in a later answer, a candidate, a
discussion's new member, and a move to the
next model after a failure. An agent gone on with runs on the model it ran on before, if that model
is still allowed for agents; otherwise on the tier's allowed model, or it is refused and says why.
A provider with a list is never started with no model named (a CLI's own default, a model server's
first): KOLONİ takes the list's model of the agent's tier, else the **Default model** where it is an
allowed row, else the list's first allowed model in your order (the agent's reason and the role's
**Runs on** line say "the first model allowed for agents on …"); only where the list has no allowed
model at all does the agent not open, and the Orchestrator is told to tick **Agents may use** for
one. A model named that is off the list is refused, and the Orchestrator is told what you can do:
add it to the list, or tick **Agents may use**. A role's **Try first** list passes over a model off
the list and tries the next. Your chat's own model (the Orchestrator's) is your pick and is not held
to this.

**Not covered:** a role run inside a CLI by the CLI itself (**Run inside the CLI**, for example
Claude Code's own sub-agents): its own model is not held to **Agents may use** (only to a model
switched off or outside **Never run a model that is not on this list**), and with no model of its
own it runs on the chat's model unless that one is off for agents. And a CLI's web search or page
read, which starts on that provider's first **Fast** model (since 0.2.0), else its **Default model**,
whether or not **Agents may use** is on for it (on its own default where it has none, unless **Never run
a model that is not on this list** is on). And a
provider with no list of models whose **Agents may use this provider** is off: a role set to that
provider still opens on it, on its own default model.

**What it is good for** (for a provider) and **Its note for agents** (for a model) are short notes that
agents read when they choose.

## A role's model

On the Agents page each role chooses who picks its model: **Orchestrator**, **As the chat**, **One tier**
(Fast, Balanced or Strongest) or **One model**. See [Roles](../agents/roles.md).

## The Orchestrator's model

The Orchestrator runs on the model chosen in the chat's model picker - or on the Orchestrator role's
own model where you gave it one (see [Which model a chat uses](providers.md#which-model-a-chat-uses)).
It chooses a tier for each sub-agent it opens. Until 0.2.0 the picker also had **Orchestrator model:
automatic**, which asked a fast model how hard each message was; it is gone, and a chat that had it on
runs on its picked model.
