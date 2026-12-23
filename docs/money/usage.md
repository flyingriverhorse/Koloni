# Usage and budgets

## The Usage page

Open **Usage** on the left rail. Choose a period - **Today**, **7 days**, **This month**, **30 days** or
**All** - and **This project** or **All projects**. **This month** is the calendar month, as the budget counts it.

![The Usage page for all projects this month: the summary sentence and its boxes, This month's budget (all of KOLONİ) as ten cells with Change in Settings, the last 30 days in one strip, the table by provider and model and the chats that spent most](../images/usage.png)

*The Usage page, counted from the record: no model is asked.*

The page reads from the top:

- **A sentence** on the period, such as "This month about 23.40 USD was spent. This month's budget is 46%
  used. Claude Code has used 62% of the week." The budget's part shows with **All projects** (and in a chat with
  no folder) where KOLONİ has a monthly budget - it is all of KOLONİ's, so This project never shows a project's
  spend as its share; the plan's part is the plan window used most, as the CLIs last said it. With nothing
  priced it says "no money was counted". Under it: **Answers**, **Tokens sent**, **Tokens written** and
  **Cost**, with **set prices**. **Answers** counts the Orchestrator's answers, woken ones too, and says how
  many agents worked in them and, apart, KOLONİ's own requests outside a message: "12 agents", "1 request by
  KOLONİ itself". The Orchestrator's `ask_advisor` is such a request of KOLONİ's in its answer: under the
  advisor's model, and in the spend the line over the chat says.
- **This month's budget (all of KOLONİ)**, with **All projects**, as ten cells, each a tenth of the budget:
  honey as it fills, a red-orange rim on what is left from 80%, all red-orange once it is over, with the amount,
  the share used and the days left in words beside them. Once all are full, new work waits for your word (see
  [The monthly budget](#the-monthly-budget)).
- **Plan limits** beside it: a bar for each window of a plan, with **Check now** (see [Plan meters](#plan-meters)).
- With **This project** and **Today**, the day's own numbers: **Failed** and **Files changed**, and **Say it in
  words**.
- **Day by day**: the last 30 days in one strip, whatever the period, a bar a day. It is money where any of it is
  priced, else the tokens the models reported. A day that ran with nothing known has a dashed stub, never a zero.
  Under it: the first day, the day that spent most, and today.
- **By provider and model**: answers, agents, tokens and cost for each model. A CLI on a subscription, or an API
  key marked as a plan, says **plan** instead of a cost; what its CLI says it spent stands beside it, such as
  "plan · 41 AI credits" ([What each CLI says](#what-each-cli-says)). A model's **Agents** count KOLONİ's own requests to it outside a message too, and the line under
  the table says how many there were: 12 agents and 1 request are 13 there.
- **Chats that spent most**: the top three, each opening its chat. **All N chats, in numbers** unfolds the full
  table, which every column sorts.
- **Who started it**: a bar each for **You**, **KOLONİ itself** (requests KOLONİ makes outside a message, such as
  a real run of a CLI from the Models page) and **A trigger, with nobody watching** (work before 0.1.10, when
  triggers were removed). **In numbers** unfolds its table.
- With **This project**, one line on the period's decisions: "12 decisions were made for you this month, 2 of them
  you haven't seen.", with **Open in Ready for you**, where **Decided for you** lists each. See
  [Decisions](../use/decisions.md).

A chat's or a day's cost is its models' costs added up, as the budget adds them. Where none of them has a price,
or the costs are in more than one currency, the chats, the starters and the strip are compared by their tokens
instead, and a sum of only part of them says "≥".

"Nothing is estimated": tokens are only what the models reported, and what was not reported shows as
"–".

## What each CLI says { #what-each-cli-says }

What a CLI run **Native** says of itself, as measured on 22 December 2026. KOLONİ keeps it on the agent's record,
so it is there after the answer and after a reload; what a CLI does not say stays "–".

| CLI | Tokens | Context (how full, of what window) | Known cost |
|---|---|---|---|
| Claude Code | yes | yes | what the answer is worth at list prices, in USD |
| Codex | yes | yes | – (it says none) |
| GitHub Copilot CLI | yes | yes | its AI credits, or premium requests, its older unit |
| agy | – | – | – |

- **Tokens** are the agent's model calls of that answer added up. So a native CLI's tokens in are far more than its
  context holds, and the two are shown apart: "context 5%" in the top bar and the agent's window is the CLI's own word.
- **Claude Code's amount** is shown as "worth ≈ 0.0018 USD at list prices". It is no bill: on a subscription you pay
  your plan. It counts in no budget, no limit of spend and no sum of prices, and is left out where Claude Code does
  not say it is by list prices, or runs on a model server of your own. "≥" means some of the runs added up said none, or
  were cut short.
- **Copilot's** tokens come from its session's usage checkpoint, or, where that says none (as today's does), from its
  model calls. Run as a session, only the checkpoint is read, so with today's Copilot its tokens may stay "–" there.
- **Known cost** under an answer's **details** has these beside what is priced. They also show in the agent's window,
  such as "1,200 in / 300 out · 0.42 AI credits", and added up by model on the Usage page.
- Run **One session per agent**, Claude Code says its tokens and its amount but not its context; **One run per model
  step**, its tokens alone.

## Cards

Usage's **Cards** section, which counted the command cards asked by why and suggested a delete rule,
was taken out in 0.1.10. What was decided for you, and why, is on Ready for you under **Decided for
you** ([Decisions](../use/decisions.md)).

## Where the money comes from

KOLONİ shows money only from prices:

1. your own price for a model, if you set one;
2. otherwise the price in the bundled models.dev catalogue, in USD.

A CLI on a plan has no price for a token, so it never has a cost here (what it says itself is
[shown apart](#what-each-cli-says)). Neither does an API key marked
**This key is a plan: count no money**. A cost shown with "≥" means part of it has no price. Amounts in
different currencies are never added together.

### Prices

The **Prices** fold lists the models and their prices per million tokens sent and written, and
optionally for cache reads and writes. Type a price and a currency, then **Save price**. "A price
belongs to the model's name, whichever provider runs it." **Use models.dev's** goes back to the
catalogue's price.

## The monthly budget

Set it under Settings › Limits and money › **Monthly budget**, in the currency of your prices (else
USD). It is all of KOLONİ's: it counts this calendar month's messages in every project and in chats with no
folder, and what KOLONİ asks a model for itself, by this machine's clock. (Before 0.1.11 each project had its own;
the upgrade added them up - see the [upgrade notes](../reference/upgrade-notes.md#0111).)

- At 80%, KOLONİ tells you once - "KOLONİ has used 80% of its monthly budget", a note on the top bar's
  bell ([The bell](../use/chat-and-canvas.md#writing-a-message)) -, the top bar's pill shows it, and an
  agent at work is told to do what its task needs and no more.
- At 100%, a new message asks first, in any chat: "Over this month's budget. Send it anyway?" Press **Go on
  anyway** or **Cancel**. **Learn** on a knowledge asks the same way.
- Work on a model with no price is not counted.
- If your prices are in more than one currency, the budget is held for each currency on its own (KOLONİ knows no
  exchange rate, and never adds one to another): over it in any one, a new message asks. The top bar's pill, the
  80% note and Usage go by the currency nearest the budget, and say that each is held on its own. Where any price of your own is not in USD, work on a model at the catalogue's (USD) price counts as work with no price and is not held (Usage shows "ran on a model with no price"): give those models a price of your own to have them held.

The Usage page shows **This month's budget (all of KOLONİ)** under All projects as ten cells, how much is used, the
days left in the month, and **Change in Settings →**. The top bar's pill and the 80% note's **Open** on the bell open Usage
there, on All projects.

## A job's budget

Settings › Limits and money › **Stop the work on a message over this many tokens**, in sight next to the
monthly budget - in every project and in chats with no folder. A job is the work on one message. KOLONİ checks
it before each model step (and as a CLI session's messages arrive) and stops the job once all its agents together
have gone over it: "the work on this message used N tokens, over the limit of M". It counts tokens, not money, so it holds a
CLI on a plan too, where the CLI reports them. A CLI run **Native** reports them only as its answer ends: its own tokens
stop it only before an answer begins, never in the middle of one. A job tried again, or a message that goes on with it, starts from zero.

The limits few change - how many agents work at once in all of KOLONİ, the sub-agents', a discussion's tokens -
are under **More limits** in the same section. No agent counts steps (none has since 0.2.0): these limits on
tokens and money are what hold its spend ([What stops an agent](../agents/step-limits.md)).

## Providers' own limits

Each provider can have a limit in dollars a day or a month, or step down a tier when a plan runs low: its **Limits**
tab on the Models page. See [Limits](../models/limits.md).

## Plan meters

For Claude Code, Codex, agy and Copilot, the top bar shows how much of the plan is used, from what each
CLI last reported. Copilot's chat requests and its premium requests or AI credits show apart
([Copilot on your GitHub account](../models/copilot.md#plan-limits)). Near the limit (90%), KOLONİ tells you. A plan
used up that your account's credits carry on says "on credits" beside its meter, how many are left on hover; its
row of **Plan limits** says the number ("on credits: 15,476.37 left"). On the Usage page, **Plan limits** shows the
same with **Check now**: "These are the limits of the account the CLI on this machine is signed in to." Where
a subscription steps down a tier (its **Limits** on the Models page), a line on its bar marks that share; past it
the bar turns orange and its row says so: "Past 80%: a model picked by tier on it is one tier lower".
