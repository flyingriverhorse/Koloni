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

### A plan that is used up { #a-plan-that-is-used-up }

This needs no setting. Where a plan is used up and the account has no credits to go on with, KOLONİ picks no model on it:

- **A sub-agent** picked by tier, or by its role's **Try first** list, opens on the next model there. Where none is left it
  opens on the chat's model, if agents may use that one. Its line says why: "Codex's 5-hour plan is used up: the next strongest model".
- **A plan** under [Plan first](../use/plan-first.md#plan-first) is written by the next strongest model, and by the chat's
  own where none is left.
- **What you chose yourself stays**: the chat's model, a role's **One model**, and a model you named for a job are still
  asked, and say so if they are refused.

KOLONİ goes by what the plan last said of itself. Where that is more than ten minutes old, it asks the plan again before it
opens an agent there, and waits at most five seconds for that answer, however many agents open; with none, it goes by what
it knew. It also asks again when a model is refused for its plan's limit. Neither calls a model. If the refusal comes only
once the model is asked, a plan goes on to the next model all the same, and a sub-agent once. The chat says it
[in one line](../troubleshooting.md#when-a-turn-fails).

If the Orchestrator's own plan runs out in the middle of an answer, the work
[goes on when the plan is back](../use/talk-while-agents-work.md#when-the-plan-is-back), or at once with another model you press.

Work never goes to [another account of the same CLI](setup-cli.md#several-accounts) for this. The account you put the chat
on is your own choice: its plans and new sub-agents may run there.

Claude's paid extra usage is not seen, so a Claude plan at 100% is passed over also where you pay for more. agy's plan is
never passed over, since its limits are kept for each group of models.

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
| **Sub-agents per request** (no limit at first) and **Sub-agent levels** (2 at first) | Settings › Limits and money, under The team |
| **Tokens one message's work may take** (none at first) | Settings › Limits and money. The only one that stops a whole answer in its middle. |
| **At most this many tokens** | A role. It stops that agent alone. |
| Dollars a day or a month | A provider's **Limits** tab. No agent opens on a provider past it. |

Two things to know:

- **A CLI run Native says what it used only as its answer ends.** Its own tokens stop it only before an answer begins.
- **The monthly budget is checked before a new message and before a woken answer**, not in the middle of one, and counts
  only models with a price.

At first only the levels are set: then nothing here limits how many agents one answer opens or what they spend, and only
each agent's time limits hold a chain of answers (**Stuck after**, **A background agent runs at most**).

See also [Usage and budgets](../money/usage.md).
