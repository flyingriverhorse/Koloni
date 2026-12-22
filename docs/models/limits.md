# Limits

Each provider's window has a **Limits** tab. What it offers depends on how the provider is paid.

## A CLI on a subscription

**Step down a tier at [ ] % of the plan**: once this much of the plan is used, agents picked by tier
move one tier down. A whole number from 50 to 100, or empty for never. "A role that always runs on
one tier, or on one model, is never stepped down: your own rule wins." On the Usage page, **Plan limits** marks
that share with a line on the plan's bar; past it the bar turns orange.

## An API key

- **This key is a plan: count no money**: its runs show no cost on Usage and count nothing in
  KOLONİ's monthly budget.
- Otherwise, **At most $ … a day** and **At most $ … a month**, spent at your prices, in every
  project. Empty means no limit. Past the limit, a new message whose Orchestrator runs on this
  provider asks you first, a model picked by tier moves to the next one of its tier, and no sub-agent
  is opened here.

Press **Save limits** to keep them.

## A model server on this machine

"A model server on this machine spends no money and has no plan: there is nothing to limit."

## When a message would go over a limit

When a provider's limit or KOLONİ's monthly budget is reached, a new message asks first. It
says which limit and how much was spent, then "Send it anyway?". Press **Go on anyway** to send it,
or **Cancel**.

## When an agent would move to a paid provider

Nothing asks you first (0.2.1). Where a sub-agent opens on a provider that is paid per token while
its role's first model is on one that is not - KOLONİ moved it there (the first had no room), or the
Orchestrator picked it - its row in the chat is marked **paid per token**, its window's Details say which beside
its provider ("… is paid per token, … is not"), and the Orchestrator is told the same as the agent starts (or with its
result, where it waited for it). Within one answer, what holds it is yours to set: Settings › Limits and money › **Sub-agents per request** (6 at first) and **Sub-agent levels**, **Stop the work on a message over this many tokens** (none at first), a role's **At most this many tokens**, and a provider's day or month limit (no agent opens on a provider past it). **Stop the work on a message over this many tokens** is the one that stops a whole answer in its middle (a role's limit stops that agent alone) - but a CLI run **Native** says what it used only as its answer ends, so its own tokens stop it only before an answer begins. The monthly budget is checked before a new message and before a woken answer, not in the middle of one, and counts only models with a price. With no budget and no token limit set, a chain of answers is held only by each answer's own **Sub-agents per request**, a provider's limit where set, and each agent's time limits (**Stuck after this many minutes with no progress**, **A background agent runs at most (hours)**).

See also [Usage and budgets](../money/usage.md).
