# Tiers and Agents may use

The Orchestrator [chooses a model](#how-the-orchestrator-chooses) for each agent it opens. Two settings stand behind that.
**Agents may use** says which models it may choose from. The **tiers** are the reserve: the order models are tried in
where none was named.

## Tiers

A model is **fast**, **balanced** or **strongest**, or has no tier. To set them:

- choose the tier on the model's cell on the Models page; or
- open **If a model cannot run: who is next** at the foot of that page and press **Fill tiers from the catalogue**. It
  proposes tiers; look them over, then press **Save these tiers**.

A tier hands out no jobs. It is used where the Orchestrator named no model, where the one it named cannot run, and for a
role you set to **One tier**. **A model with no tier is only ever picked by name.**

### The tier lists

At the foot of the Models page, **If a model cannot run: who is next** opens **Strongest**, **Balanced** and **Fast**. Each
lists its models in the order they are tried. To change the order, or a model's tier, drag it, move it with Alt and an arrow
key, or press **Earlier** and **Later** under the model's **More**. Each move saves at once. A model agents may not use is
marked "off for agents".

A greyed model shows how its provider looked when the page last read it ("not answering"). A provider that is not
installed, not signed in or without a key is passed over, and so is a model server that has not answered for two minutes.
The next model is tried. Press the provider's **Check** once you put it right. If every model of a tier looks so, the first is still tried.
A model on [a plan that is used up](limits.md#a-plan-that-is-used-up) is passed over too.

## Agents may use

Each model has an **Agents may use** switch, named **Agents** on its cell:

- **On**: agents may pick the model by themselves, for example by its tier.
- **Off**: only you pick it, in a chat's model picker. KOLONİ starts no agent on it, not even for a role whose own model
  it is. The Orchestrator is told why.

A provider with no list of models has one switch for all of it, **Agents may use this provider**.

| Provider | At first |
|---|---|
| A CLI on your plan (Claude Code, Codex, GitHub Copilot CLI, agy), and each model you add to its list | On |
| "Local", the provider KOLONİ makes at its first start, while its address is on this machine | On |
| An API key, or another model server (a CLI on one too) | Off: it may cost money per token |

A provider you already had keeps what it had.

**Never run a model that is not on this list** goes further: nothing runs on a model you did not list. A web search
follows it too. A Codex, Claude Code or agy provider, or an Anthropic key, searches only on its default model; where that
one is not listed, another way to search is used.

### How the Orchestrator chooses { #how-the-orchestrator-chooses }

KOLONİ has no table of which model does what. The Orchestrator gets the list of the models it may use, with your notes, and
chooses for each agent it opens the model and how hard it thinks: first the quality the job needs, then what is left of
the plan, then speed. Where two are equally good, a plan comes before a model paid per token.

- **What is left of a plan** is told with your message, as each plan was last read: "Codex: 93% of its week left, read 5
  min ago". A plan nobody read is "not known". Nothing is started to find out.
- **Your word comes first.** Name a model in the chat and that one is used. **Your word** on a model, or on all
  models of a provider, counts before what [the web says](providers.md#research) and what KOLONİ measured.
- **Say it once, and it stays.** "Never give this to haiku again" or "use Astra for the big coding jobs": the
  Orchestrator writes it into that model's note, on every provider that lists the model. The chat shows **Noted on …**
  what was written and the sentence it is from, with **See in Models** and **Undo**, which brings back the note before. It
  is written at once: **Ask me first** (Settings) is for your preferences only. A model has one note, up to 240
  characters: a second wish is joined to the first where both hold. The line says what the new note stands in place of. To
  go back more than one step, press **Undo** on the newest line first.
- **A role whose model you chose** (**One model** or a **Try first** list) keeps it, unless you name another in the chat.
  A role on **One tier** keeps to that tier, also when you name a model of another: change the role for that.
- **A model that cannot run** (its server is down or busy, or a limit is reached) gives way once to the next one of its tier,
  and the agent's line says so. One you named for the job does not, also when you named it some messages before: the
  Orchestrator tells you instead.
- **Bad work** goes back to the same agent once. If that does not mend it, a stronger model gets the job, and you read why.
- **A Tester or a Reviewer gets a strong model**, no weaker than the one that did the work, but for a check with an obvious
  result or a small job where a miss is easily mended: what a check misses, nobody sees. Where the work matters, one of another maker than wrote it is taken first, if one
  is open with plan left, such as Astra for what Opus wrote: each sees what the other misses. Some models refuse a check, a
  security one above all; then a strong one of the same maker does it. The Orchestrator is told so, not held to it. Your own
  choice for the role, or a model you name in the chat, comes first.
- **You see the choice.** The agent's line in the chat shows its model, its level and the reason: "Codex · gpt-6.3-astra ·
  High: a hard bug, and Codex has 93% of its week left". "No reason given" stands where the Orchestrator named a model
  and did not say why. An agent opened with no model named shows model and level only.

### Which model an agent gets { #which-model-an-agent-gets }

This holds for every agent KOLONİ starts. It does not hold for the chat's own model, which is your pick.

- **With a list of models**, an agent runs only on a row with **Agents may use** on. The **Default model** counts only if
  it is such a row.
- **With no model named**, KOLONİ takes the list's model of the agent's tier, else the **Default model**, else the first
  allowed row.
- **If your account has none of a tier's models**, the agent does not go to another tier by itself. The Orchestrator is
  told, and chooses another model for the job.
- **If no row is allowed**, the agent does not open, and the Orchestrator is told to have you turn on **Agents may use**.
- **A model named that is off the list** is refused, and the Orchestrator is told what you can do. A role's **Try first**
  list passes over it and tries the next.
- **A model named together with a tier**: the model counts. A provider named with a tier: that provider's model of the
  tier. A model named without its provider is looked for on the role's own provider first, then on those not past
  their limit, a plan before a key paid per token. The Orchestrator is told which was taken.
- **An agent that goes on with its work** keeps its model while that is still allowed. Otherwise it takes its tier's
  allowed model, or is refused and says why.

??? note "What Agents may use does not cover"

    - **A role run inside a CLI** by the CLI itself (**Run inside the CLI**, for example Claude Code's own sub-agents),
      on a model your list does not name: it runs there all the same, unless **Never run a model that is not on this
      list** is on. With no model of its own it runs on the chat's model. Where its model is off for agents it does not
      run inside the CLI: it is held as any other role.
    - **Another model Claude Code names for a sub-agent of its own**, where agents may use every model of the provider and
      **Never run a model that is not on this list** is off. Anywhere else KOLONİ refuses it.
    - **A CLI's web search or page read.** It starts on that provider's first **Fast** model, else its **Default model**,
      else the CLI's own default (not where **Never run a model that is not on this list** is on).
    - **A role set to a provider with no list** whose **Agents may use this provider** is off. It still opens there, on
      its default model.

## A role's model

On the Agents page each role chooses who picks its model: **Orchestrator**, **As the chat**, **One tier** or **One
model**. See [Roles](../agents/roles.md).

## The Orchestrator's model

The Orchestrator runs on the model you pick in the chat, or on the Orchestrator role's own model where you gave it one.
It [chooses a model](#how-the-orchestrator-chooses) for each sub-agent it opens. See
[Which model a chat uses](providers.md#which-model-a-chat-uses), also for what runs where you picked none.
