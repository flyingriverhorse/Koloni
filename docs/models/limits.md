# Limits

Press a provider's jar on the Models page, or **Settings** and then **Limits**, to say how much of your plan or your money KOLONİ may use there. What the tab offers
depends on how the provider is paid. Press **Save limits** to keep a change.

| Provider | What you can set |
|---|---|
| A CLI on a subscription | **Step down a tier at [ ] % of the plan** |
| An API key | **This key is a plan: count no money**, or **At most $ … a day** and **At most $ … a month** |
| A model server on this machine | Nothing: it spends no money and has no plan |

## A CLI on a subscription

**Step down a tier at [ ] % of the plan**: once this much of the plan is used, agents picked by tier run one tier lower, and
the Orchestrator, which names a model itself, is told that you want it so. Give a whole number from 50 to 100, or leave it
empty for never. A role that always runs on one tier, or on one model, is never stepped down.

![Codex's Limits tab: Step down a tier at 80 % of the plan, saved, and Save limits](../images/cli-limits.png)

*A CLI's Limits tab.*

On the Usage page a line on the plan's jar marks this share. The jar shows what is **left**, so 80% of the plan is the line
at 20% left. With the honey under it, the jar says "Picks go one tier lower".

## An API key

- **At most $ … a day** and **At most $ … a month** are spent at your prices, in every project. Empty means no limit.
- **This key is a plan: count no money** is for a key paid in credits or by a plan. Its runs show no cost on Usage and do not
  count in the monthly budget.

Past a dollar limit:

- a new message whose Orchestrator runs on this provider asks you first,
- a model picked by tier, or by the Orchestrator itself, moves to the next one of its tier, and
- no sub-agent is opened here.

The tab says so when it cannot keep a limit, for example because your prices are in more than one currency.

## When a message would go over a limit

When a provider's limit or KOLONİ's monthly budget is reached, a new message asks first. It says which limit and how much
was spent, then "Send it anyway?". Press **Go on anyway** or **Cancel**.

## When an agent would move to a paid provider

**Nothing asks you first.** A sub-agent may open on a provider paid per token although its role's first model is on one
that is not: the first had no room, or the Orchestrator picked it. Its row in the chat is then marked **paid per token**,
its window's Details say which provider is paid, and the Orchestrator is told.

What limits the spending of one answer is yours to set:

| Limit | Where |
|---|---|
| **Sub-agents per request** (6 at first) and **Sub-agent levels** (2 at first) | Settings › Limits and money › More limits |
| **Stop the work on a message over this many tokens** (none at first) | Settings › Limits and money. The only one that stops a whole answer in its middle. |
| **At most this many tokens** | A role. It stops that agent alone. |
| Dollars a day or a month | A provider's **Limits** tab. No agent opens on a provider past it. |

Two things to know:

- **A CLI run Native says what it used only as its answer ends.** Its own tokens stop it only before an answer begins.
- **The monthly budget is checked before a new message and before a woken answer**, not in the middle of one, and counts
  only models with a price.

With no budget and no token limit, a chain of answers is held only by **Sub-agents per request**, a provider's limit, and
each agent's time limits (**Stuck after this many minutes with no progress**, **A background agent runs at most
(hours)**).

See also [Usage and budgets](../money/usage.md).
