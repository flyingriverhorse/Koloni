# Usage and budgets

This page shows where to see what KOLONİ used and what it cost, and how to set a budget. KOLONİ estimates nothing: it
shows only what the models and CLIs reported, and "–" where they said nothing.

| You want to know | Where |
|---|---|
| What one answer used | **details** under the answer |
| What a whole request used, and how long it took | **details** under its last answer ([A whole request](#a-whole-request)) |
| What a day, a chat or a model used and cost | [The Usage page](#the-usage-page) |
| How much of a plan is left | The top bar, the provider's jar on the Models page, and the jars on Usage ([Plan meters](#plan-meters)) |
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

Open **Usage** on the left rail. It says what is left, what was spent and where it went. No model is asked: it is counted
from the record.

![The Usage page for all projects this month: on the shelf a jar of honey for each plan and one for the monthly budget, with their names on the board's edge, the last 30 days under it, where it went by chat, and on the right the reading of the month](../images/usage.png)

**What is left** is a shelf of jars like the one for [skills](../tools/skills.md#the-shelf), one for each plan and, with **All
projects**, one for the monthly budget. The honey is what is left: a full jar is unused, an empty one is used up. The words
under a jar say when it refills; the lid of the one you press opens.

- A plan's large jar is its main limit, such as the week. The small ones beside it are its other limits, such as 5 hours.
- A dashed jar with no honey has no level that is known now, and says why: **Not read**, **Read too long ago to
  say**, **Filled again since it was read**, or **Its CLI names no limit**, as with a Copilot plan that has none. KOLONİ
  guesses no level, and does not say when a plan will run out.
- **Not read just now, last read 3 h ago**: the last **Check now** failed. The honey is the last reading's.
- A CLI on a model server of your own is on no plan, so it has no jar.
- An API that says its rate limits or its balance has a line under the shelf.

**Day by day** shows the last 30 days, whatever the period. A day that ran with nothing known has a dashed stub.

**Where it went** has three tabs, the most first. **As a table** shows every row with its numbers.

- **Chats**: what each chat used and cost.
- **Models**: a CLI on a subscription says **plan** in place of a cost, with what it says it spent beside it ("plan · 41 AI
  credits").
- **Who started it**: **You**, or **KOLONİ itself** for requests outside a message, such as **Try a real run**.

**Press a jar, a day or a row** and its reading opens on the right (below, in a narrow window): when a limit refills and when
it was read, a day's numbers, a chat with **Open chat**, a model with its price. **‹ Summary** goes back.

The summary is of the period you choose (**Today**, **7 days**, **This month**, **30 days** or **All**), for **This project**
or **All projects**: a few sentences (what was spent, which plan is past its
limit and runs on credits, with how many are left, which has the least left, and which plans that is not known of), then
**Answers**, **Tokens sent**, **Tokens written** and **Cost**. With **This project** it also has:

- how many decisions were made for you, with **Open in Work** ([Decisions](../use/decisions.md));
- for **Today**: **Failed**, **Files changed** and **Say it in words**.

??? note "How it is counted"

    - **This month** is the calendar month, as the budget counts it.
    - **Answers** counts the Orchestrator's answers, those an agent's report woke too. How many agents worked in them, and
      KOLONİ's own requests, stand apart. In the table, a model's **Agents** count those requests too.
    - An advisor's requests stand under the advisor's model.
    - A chat's cost is its models' costs added up. "≥" means a part of it has no price. Where nothing has a price, or the
      costs are in more than one currency, chats and days are compared by tokens. Otherwise **Tokens** and **Money** above
      the days choose by which.
    - The budget's jar shows only with **All projects**, because the budget is all of KOLONİ's.
    - **A trigger, with nobody watching** is old work, from when KOLONİ had triggers.

## Where the money comes from

KOLONİ shows money only from prices:

1. your own price for a model, if you set one;
2. otherwise the price in KOLONİ's model catalogue (models.dev), in USD.

**A CLI on a plan has no price for a token, so it never has a cost here.** Neither does an API key marked **This key is a
plan: count no money**. Amounts in different currencies are never added together.

### Prices

On the Usage page press a model under **Where it went** › **Models**, or **Set prices** in the summary for the list of all of
them. Type a price per million tokens sent and written, and a currency, then press **Save price**. Prices for cache reads and writes are optional; left empty, those tokens are left out of the
cost, which then says "≥". A price belongs to the model's name, whichever provider runs it. **Use models.dev's** goes back
to the catalogue's.

## Plan meters

For Claude Code, Codex, agy and Copilot, the top bar shows how much of the plan is **left**, such as "7%", from what
each CLI last reported: of its windows, the one with the least left. At 20% or less it is in the warning colour. Click the jars
for each plan in words, when it fills again, how old the reading is, and **Open Usage**. When the monthly budget is near its
end it is there too, with **Open the budget**. A plan that was never read is not there. At 10% left KOLONİ tells you.

- **By itself**: while a page shows them, KOLONİ asks each of the four again, at most every ten minutes. It also asks when
  a model is refused for its plan's limit, and before it opens an agent on a plan last read longer ago than that. No model is
  called and it costs nothing of your plan.
- **Check now**, above the jars on Usage, asks all four now, without calling a model either.
- **Read now** on a provider's frame on the Models page reads that one.
- **A Claude Code that does not answer** is read from its own runs here and your own sessions. Only your **Read now**
  then takes one short request on your plan, and the reading says it came from a short run.
- **A Claude Code that is signed out, or runs on an API key,** gives no plan limits, and says so. Numbers read before stay,
  with their time.
- **Where a subscription steps down a tier**, its jar has a dashed line across it. With the honey under it the jar says "Picks go one tier
  lower" ([Limits](../models/limits.md)).
- **A used-up plan that your account's credits carry on** says "on credits", and how many are left. What runs then spends
  those credits ([what that covers](../models/providers.md#plan-meters)).
- **Copilot** has two counters ([Plan limits](../models/copilot.md#plan-limits)).

## The monthly budget

Set it under Settings › Limits and money › **Monthly budget**, in the currency of your prices, or else USD. It is for all
of KOLONİ: this calendar month's messages in every project and every chat, and what KOLONİ asks a model for itself.

- **At 80% spent** the budget joins the plans in the top bar ("Budget 20%"), KOLONİ tells you once, on the top bar's bell, and an agent at work is told to do no more than its task needs.
- **At 100% spent** a new message asks first, in any chat: "Over this month's budget. Send it anyway?" Press **Go on anyway** or
  **Cancel**. **Learn** on a knowledge asks the same way.

!!! warning "What the budget does not hold"

    - Work on a model with no price is not counted, so a CLI on a plan is not either.
    - It is checked before a message starts, not in the middle of an answer. A job's budget (below) stops one in its
      middle.
    - If any price of your own is not in USD, work on a model at the catalogue's USD price is not held. Give those models
      a price of your own.

With prices in more than one currency, the budget is held for each currency on its own. KOLONİ knows no exchange rate.

## A job's budget

Set Settings › Limits and money › **Tokens one message's work may take**. A job is all the work on one
message, by all its agents. KOLONİ checks before each model step and stops the job once it is over: "the work on this
message used N tokens, over the limit of M". A job tried again, or a message that goes on with it, starts from zero.

It counts tokens, not money, so it holds a CLI on a plan too, where the CLI reports them. **A CLI run Native reports them
only as its answer ends**, so its own tokens stop it only before an answer begins.

The other limits are in [Limits and money](../settings.md#limits-and-money) too. Each provider can also have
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
- **It is the answer's own part.** Where an answer goes on in Claude Code's session, the total Claude Code says may hold that
  of an answer before it. KOLONİ takes that off. If Claude Code also compacted the conversation in that answer, or
  sub-agents of its own worked, it can stay in, and the amount is then too high. Where the part cannot be told, none is shown.
  Amounts from before version 0.2.5 stay as they were, and some of them are too high.
- **Tokens** are all model calls of the answer added up, so they are far more than the context holds.
- **The cost** shows under an answer's **details**, in the agent's window, and by model on the Usage page. "≥" means
  some of the runs said none, were cut short, or their own part could not be told.
- **Run another way, a CLI says less.** As **One session per agent**, Claude Code says its tokens and its amount but not
  its context, and Copilot's tokens may stay "–". As **One run per model step**, Claude Code says its tokens alone.

<a id="cards"></a>What was decided for you, and why, is on Work under **Decided for you**
([Decisions](../use/decisions.md)); Usage has no **Cards** section any more.
