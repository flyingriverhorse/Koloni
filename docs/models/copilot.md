# Copilot on your GitHub account

This page is for GitHub Copilot CLI signed in to GitHub: which models you get, what `fusion` and its routing do, and what
is left of your plan. To add Copilot first, see [Set up a CLI](setup-cli.md#github-copilot-cli).

What Copilot offers changes with your plan, even from one day to the next. So KOLONİ asks Copilot what your account
offers, and offers only that.

## Models

| What your account says | What KOLONİ does |
| --- | --- |
| It lists the model | The model stays on. |
| It does not list the model | KOLONİ switches it off on the provider's list: "not on your Copilot plan now". |
| No premium requests or AI credits are left | The models it no longer lists go off: "your Copilot plan has no premium requests or AI credits left". |
| It lists a model again | KOLONİ switches it back on. |
| None of the tiers `fusion` can run at is on | `fusion` goes off, with Copilot's own words where it gives any. It comes back once one is on. |

- **A model you switched off yourself stays off.**
- **A model Copilot refused while your account listed it stays off too**, and its row says so. Switch it on yourself once
  you think it works.
- An agent picked by tier never gets a model that is switched off.
- **Fill from the catalogue** proposes only what your account offers. Add the provider first: KOLONİ cannot ask an
  account it does not have.

## One routed row: `fusion`

With `fusion`, Copilot picks a model for each request. It is the one such row, and **Fill from the catalogue** proposes
it at the **Fast** tier. The answer shows the model it took.

`auto` is no longer offered. A row you type by hand is marked "not offered by the provider now"; Copilot still takes it,
but it takes no routing. Pick `fusion` instead.

## Routing

`fusion` has a routing: how Copilot picks the model for a request. Set it on the row of the **Models** tab, or under
**Thinking** in the chat's model panel. It is saved on the row, so every chat and agent on that provider and model uses
it. For two chats to differ, add a second Copilot provider.

| Routing | What it does |
|---|---|
| **Default** | **Standard** where your account has it on, else **Fast**. |
| **Standard** | The same as Copilot's Auto at `balance`: one model for each request. |
| **High**, **Max** | Runs each request on several models and keeps one answer. **It costs more.** |
| **Fast** | Copilot's fast Auto tier. Its own picker does not show it. |

A tier your account has off is dimmed, "not on your plan", and is never sent. Before your account was asked, all four are
offered. If Copilot refuses a routing, KOLONİ says to pick another.

??? note "What is sent when your account has neither Standard nor Fast"

    - If another tier of Auto's is on, **Default** sends plain `auto`, and the page says "Default runs as plain auto
      (Copilot picks the tier): your plan has no Fusion Standard." This was not measured on such an account.
    - If only Fusion tiers are on, **Default** sends no tier, and the page says "Pick a tier: your plan has no Fusion
      Standard."
    - A row's tier that your account has off is replaced in the same way.
    - An account whose Auto `balance` has no Fusion routing gets it as **Standard**, sent as
      `--model auto --auto-tier balance`. **Fast** is sent as `--model auto --auto-tier fast`.

## Plan limits

The provider's card, the top bar and **Plan limits** on the Usage page show two counters apart: **chat requests** and
**premium requests**. Where Copilot bills your account by tokens, the second is your **AI credits**, such as "1,398 of
1,500 AI credits left · resets 1 Jan". A plan with no premium requests says "none", never "100% used".

Before it runs Copilot, KOLONİ checks whether the account has room:

- **A named model** is held back when either counter is used up.
- **`fusion`** runs while chat requests are left, even with premium requests used up. On a plan with unlimited chat
  requests it is held back once premium requests are used up.
- **A plan with no premium requests at all** (0 of 0) holds nothing back by itself. The models your account no longer
  lists are switched off instead.

## What KOLONİ asks, and when

KOLONİ asks Copilot which models and tiers your account offers, and what is left of your plan. It runs no model for that.
It asks:

- when you add the provider,
- for the top bar's plan meter, at most once in 10 minutes, and on **Read now** on the card,
- on **Fill from the catalogue** and **Fill tiers**,
- right after Copilot refuses a model or a routing.

Opening the **Models** page or the chat's model panel asks nothing: they show the last answer. A Copilot on a model
server of your own is never asked; its models are the server's.

## What was measured, and what was not

??? note "Measured"

    - 24 Nov 2026: an account with its premium requests used up listed no model by name, only Auto at **Standard** and
      **Fast**. The day before it listed about 14. `auto` still ran, with chat requests left.
    - 10 Dec 2026, Copilot 1.0.124: `fusion` at Standard and `auto` at `balance` were one thing. Both ran on
      `mai-code-2-flash` and cost 1 premium request.
    - 10 Dec 2026, Copilot 1.0.122: `fusion` at Standard was not refused, and cost the same.
    - 22 Dec 2026: the counter of AI credits.

Not measured yet:

- Whether Copilot takes `fast` from KOLONİ as Fast. A run with it went well, but its tier was not read back.
- `fusion` at High and Max.
- Which of the two counters `auto` and `fusion` spend on a plan with premium requests left.
- What a listed model can do: KOLONİ reads only its name.
