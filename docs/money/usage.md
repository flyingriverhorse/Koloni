# Usage and budgets

This page shows where to see what KOLONİ used and what it cost, and how to set a budget. KOLONİ estimates nothing: it
shows only what the models and CLIs reported, and "–" where they said nothing.

| You want to know | Where |
|---|---|
| What one answer used | **details** under the answer |
| What a whole request used, and how long it took | **details** under its last answer ([A whole request](#a-whole-request)) |
| What a day, a chat or a model used and cost | [The Usage page](#the-usage-page) |
| How much of a plan is left | The top bar, the provider's card, and **Plan limits** on Usage ([Plan meters](#plan-meters)) |
| How much of the month's money is left | The top bar and Usage ([The monthly budget](#the-monthly-budget)) |

## A whole request { #a-whole-request }

Agents work on after the answer, and their reports start [new answers](../use/talk-while-agents-work.md#agents-in-the-background).
Once all of it is over, **details** under the last answer has two columns: **This answer** and **Whole request**.

- **Time**: of the whole request, from your message to the last end. Waiting is included, for you too.
- **Agents** and **Files**: how many agents worked, and how many files they changed. **View changes** opens them.
- **Tokens**: of every agent in the column's answers, and of KOLONİ's own requests in them. The exact number is under
  the pointer.
- **Cost**: at your prices, or models.dev's for a model you wrote no price for, and apart from it what the CLIs say. The
  line under the table says which it is.

A "+" after a number means that a part of it is not known. The line under the table names whose: "+ and what gpt-6-sol
used: its cost is not known." A row with nothing in it is left out.

While something of it is still at work, only each answer's own numbers show.

## The Usage page

Open **Usage** on the left rail. Choose a period (**Today**, **7 days**, **This month**, **30 days** or **All**) and
**This project** or **All projects**. No model is asked: it is counted from the record.

![The Usage page for all projects this month: the summary sentence and its boxes, This month's budget (all of KOLONİ) as ten cells with Change in Settings, Plan limits with a bar for each of Claude Code's and Codex's limits, the last 30 days in one strip, the table by provider and model, the chats that spent most and who started the work](../images/usage.png)

From the top:

- **A sentence** on the period, such as "This month about 23.40 USD was spent." Under it: **Answers**, **Tokens sent**,
  **Tokens written** and **Cost**.
- **This month's budget (all of KOLONİ)**, with **All projects**.
- **Plan limits**: a bar for each window of each plan, with **Check now**.
- **Day by day**: the last 30 days, whatever the period. A day that ran with nothing known has a dashed stub.
- **By provider and model**: answers, agents, tokens and cost. A CLI on a subscription says **plan** in place of a cost,
  with what it says it spent beside it ("plan · 41 AI credits").
- **Chats that spent most**: the top three. **All N chats, in numbers** opens the full table.
- **Who started it**: **You**, or **KOLONİ itself** for requests outside a message, such as **Try a real run**.
- With **This project**: how many decisions were made for you, with **Open in Ready for you**
  ([Decisions](../use/decisions.md)).
- With **This project** and **Today**: **Failed**, **Files changed** and **Say it in words**.

??? note "How it is counted"

    - **This month** is the calendar month, as the budget counts it.
    - **Answers** counts the Orchestrator's answers, those an agent's report woke too. How many agents worked in them, and
      KOLONİ's own requests, stand apart. In the table, a model's **Agents** count those requests too.
    - An advisor's requests stand under the advisor's model.
    - A chat's cost is its models' costs added up. "≥" means a part of it has no price. Where nothing has a price, or the
      costs are in more than one currency, chats and days are compared by tokens.
    - The budget's share shows only with **All projects**, because the budget is all of KOLONİ's.
    - **A trigger, with nobody watching** is old work, from when KOLONİ had triggers.

## Where the money comes from

KOLONİ shows money only from prices:

1. your own price for a model, if you set one;
2. otherwise the price in KOLONİ's model catalogue (models.dev), in USD.

**A CLI on a plan has no price for a token, so it never has a cost here.** Neither does an API key marked **This key is a
plan: count no money**. Amounts in different currencies are never added together.

### Prices

The **Prices** fold on the Usage page lists the models. Type a price per million tokens sent and written, and a currency,
then press **Save price**. Prices for cache reads and writes are optional; left empty, those tokens are left out of the
cost, which then says "≥". A price belongs to the model's name, whichever provider runs it. **Use models.dev's** goes back
to the catalogue's.

## Plan meters

For Claude Code, Codex, agy and Copilot, the top bar shows how much of the plan is used, from what each CLI last
reported. Click a meter to open Usage. At 90% KOLONİ tells you.

- **Check now**, in **Plan limits** on Usage, asks Codex, agy and Copilot again. It does not ask Claude Code, because that
  takes a request on your plan.
- **Read now** on a provider's card on the Models page reads that one. For Claude Code that is one short request.
- **Past the share where a subscription steps down a tier**, the bar turns orange and its row says so: "Past 80%: a model
  picked by tier on it is one tier lower" ([Limits](../models/limits.md)).
- **A used-up plan that your account's credits carry on** says "on credits", and how many are left. What runs then spends
  those credits ([what that covers](../models/providers.md#plan-meters)).
- **Copilot** has two counters ([Plan limits](../models/copilot.md#plan-limits)).

## The monthly budget

Set it under Settings › Limits and money › **Monthly budget**, in the currency of your prices, or else USD. It is for all
of KOLONİ: this calendar month's messages in every project and every chat, and what KOLONİ asks a model for itself.

- **At 80%** KOLONİ tells you once, on the top bar's bell, and an agent at work is told to do no more than its task needs.
- **At 100%** a new message asks first, in any chat: "Over this month's budget. Send it anyway?" Press **Go on anyway** or
  **Cancel**. **Learn** on a knowledge asks the same way.

!!! warning "What the budget does not hold"

    - Work on a model with no price is not counted, so a CLI on a plan is not either.
    - It is checked before a message starts, not in the middle of an answer. A job's budget (below) stops one in its
      middle.
    - If any price of your own is not in USD, work on a model at the catalogue's USD price is not held. Give those models
      a price of your own.

With prices in more than one currency, the budget is held for each currency on its own. KOLONİ knows no exchange rate.

## A job's budget

Set Settings › Limits and money › **Stop the work on a message over this many tokens**. A job is all the work on one
message, by all its agents. KOLONİ checks before each model step and stops the job once it is over: "the work on this
message used N tokens, over the limit of M". A job tried again, or a message that goes on with it, starts from zero.

It counts tokens, not money, so it holds a CLI on a plan too, where the CLI reports them. **A CLI run Native reports them
only as its answer ends**, so its own tokens stop it only before an answer begins.

The other limits are under [More limits](../settings.md#more-limits). Each provider can also have
[limits of its own](../models/limits.md).

## What each CLI says { #what-each-cli-says }

What a CLI run **Native** says of itself, as measured on 22 December 2026:

| CLI | Tokens | How full its context is | Known cost |
|---|---|---|---|
| Claude Code | yes | yes | what the answer is worth at list prices, in USD |
| Codex | yes | yes | – |
| GitHub Copilot CLI | yes | yes | its AI credits, or premium requests |
| agy | – | – | – |

- **Claude Code's "worth ≈ 0.0018 USD at list prices" is no bill.** On a subscription you pay your plan. The amount
  counts in no budget, no limit and no sum of prices.
- **Tokens** are all model calls of the answer added up, so they are far more than the context holds.
- **The cost** shows under an answer's **details**, in the agent's window, and by model on the Usage page. "≥" means
  some of the runs said none, or were cut short.
- **Run another way, a CLI says less.** As **One session per agent**, Claude Code says its tokens and its amount but not
  its context, and Copilot's tokens may stay "–". As **One run per model step**, Claude Code says its tokens alone.

<a id="cards"></a>What was decided for you, and why, is on Ready for you under **Decided for you**
([Decisions](../use/decisions.md)); Usage has no **Cards** section any more.
