# Copilot on your GitHub account

GitHub Copilot CLI on your GitHub account runs only what your Copilot plan offers, and what it offers
changes with the plan. On 24 Nov 2026 an account whose premium requests were used up listed no model by
name, only Auto at **Standard** and **Fast**. The day before, the same account listed about 14 models.
So KOLONİ asks Copilot itself what your account offers, and offers only that. Copilot's own routed
model is one row, `fusion` (see [One routed row](#one-routed-row-fusion)).
(Set up the provider first: [Set up a CLI](setup-cli.md#github-copilot-cli).)

## What KOLONİ asks, and when

KOLONİ asks Copilot two things in one start, with no model request: which models and Auto tiers your account
offers (`models.list`), and what is left of your plan (`account.getQuota`). It starts Copilot the way the
plan meter does, in an empty home of KOLONİ's own, signed in with your `gh` login or the provider's token.

It asks:

- as the provider is added (the top bar reads it within seconds),
- by the top bar's plan meter, at most once in 10 minutes, and on **Read now** on its card in **Models**,
- when you fill its tiers (**Fill from the catalogue**, **Fill tiers**),
- at once after Copilot refuses a model or a routing.

Opening the **Models** page or the chat's model panel asks nothing: they show what your account offered when it
was last asked.

A Copilot on a model server of your own is never asked: its models are the server's.

## Models

| What your account says | What KOLONİ does |
| --- | --- |
| It lists the model | The model stays on. |
| It does not list the model | KOLONİ switches the model off on the provider's list and says why: "not on your Copilot plan now". |
| It has no premium requests or AI credits left | The models it no longer lists go off with "your Copilot plan has no premium requests or AI credits left". |
| One of its tiers with a Fusion routing is on (Standard counts) | `fusion` stays on. |
| None of its tiers with a Fusion routing is on | `fusion` goes off, in Copilot's own words where it says them: "This tier is not available for the user's Copilot plan." |
| It lists a model it did not list before | KOLONİ switches the model back on. |

A model you switched off yourself stays off: KOLONİ switches back on only what it switched off. So does
a model Copilot refused while your account listed it, whatever the list says later; its row says so.
Switch it on yourself once you think it works.

- **Fill from the catalogue** proposes only what your account offers. When it lists no model by name,
  the fill says so. A Copilot not added yet is not filled: add it first, and KOLONİ then asks your
  account. **Fill tiers** asks it too; a Copilot whose account does not answer is left as it is.
- The model names the chat's model panel offers are your account's too.
- An agent picked by tier never gets a model that is switched off. A model Copilot refuses at its first
  request is switched off the same way, and your account is asked again at once.

## One routed row: `fusion`

Since 0.1.13 a Copilot on your GitHub account offers one routed row, `fusion`, where it offered `auto` and
`fusion`. Measured on 10 Dec 2026 (Copilot 1.0.124, the same prompt to both): `fusion` at Standard and `auto`
at `balance` were one thing. Each said Copilot's `balance` tier, ran on `mai-code-2-flash` and cost 1 premium
request. Copilot's own picker shows no "auto" either, only Fusion: Standard, High and Max.

- **Fill from the catalogue** proposes `fusion` at the **Fast** tier, the tier `auto` had.
- `auto` is no longer offered: a row you type by hand is marked "not offered by the provider now", though
  Copilot still takes it. It takes no routing: a list that gives it one is not saved. Pick `fusion`.
- Upgrading carries your `auto` row over to `fusion`; see the
  [upgrade notes](../reference/upgrade-notes.md#0113).

## Routing

`fusion` takes a routing, on its row of the **Models** tab and in the chat's model panel.

- Once your account was asked, it offers every tier that has a Fusion routing, by Copilot's own names: on
  24 Nov 2026 **Standard** (on: it is Copilot's Auto `balance`, which has one), and **High** and **Max**,
  both off. An account whose Auto `balance` has no Fusion routing offers it as **Standard**, sent as Auto's
  own, `--model auto --auto-tier balance` (measured the same thing as Fusion Standard, 10 Dec 2026).
- `fusion` is offered wherever Copilot's Auto is, at any tier: no account that used `auto` loses its row.
  Where no tier of Auto's or Fusion's is on, `fusion` itself is switched off; once one is on again, a
  `fusion` KOLONİ switched off comes back on by itself (one you switched off stays off).
- It offers **Fast** too: Copilot's hidden Auto tier, on in the account though Copilot's own picker does
  not show it. KOLONİ sends it as it always did, `--model auto --auto-tier fast`: the one way a run with it
  was measured (a native run that went well).
- A tier your account has off is dimmed, "not on your plan", with Copilot's own words in its tooltip.
  A routing a row already had that the account no longer lists stays on the row, dimmed, until you pick
  another.
- `fusion` with **Default** starts at **Standard** where your account has it on, else at **Fast** where that
  is on (an account with no Fusion tier on, where `auto` ran before). Where it has neither, Default sends
  plain `auto` if a tier of Auto's is on, as its Default ran before 0.1.13 (not measured on such an
  account), and its routing, on the Models tab and in the chat's model panel, says "Default runs as plain
  auto (Copilot picks the tier): your plan has no Fusion Standard."; with only Fusion tiers on, Default
  sends no tier (Copilot picks its own) and its routing says "Pick a tier: your plan has no Fusion
  Standard." A tier on the row that your account has off is never sent: Standard goes in its place where
  it is on, else Fast, else plain `auto` or no tier as for Default. Before your account was asked, the
  row's tier is sent as it is, and Default sends none.
- Measured on 10 Dec 2026 (Copilot 1.0.122): `fusion` at Standard was not refused and ran on
  `mai-code-2-flash` for 1 premium request.
- Before your account was asked (a new provider, or Copilot not answering), the routing offers every tier
  Copilot's package knows: Standard, High, Max and Fast.

## Plan limits

The provider's card, the top bar and **Plan limits** on the Usage page show Copilot's **chat requests**
and **premium requests** apart, for example "0% of chat requests used (200 of 200 left) · premium
requests: none on your plan". A plan with no premium requests says "none", never "100% used". Where Copilot says your
account is billed by tokens, the second counter is your **AI credits**, and every rule below holds for it as for
premium requests. The provider's card on the Models page says how many are left and when they reset, such as "1,398 of
1,500 AI credits left · resets 1 Jan" (seen on 22 December 2026).

Before it runs Copilot, KOLONİ checks whether the account has room:

- A named model is held back when either counter is used up.
- `fusion`, and an `auto` you type by hand, run while chat requests are left, even with premium requests
  used up: on 24 Nov 2026 `auto` ran with premium at 0 and chat requests left, and `fusion` at Standard is
  `auto` at `balance` (10 Dec 2026). They are held back when every counter is used up, and on a plan with
  unlimited chat requests (no chat counter) once premium requests are used up.
- A plan with no premium requests at all (0 of 0) holds nothing back by itself: the models your account
  no longer lists are switched off instead (above).

## Not measured yet

- Whether Copilot takes `fast` from KOLONİ as Fast, not as its own default. A run with it went well, but
  the tier it ran at was not read back.
- `fusion` at High and Max: not run.
- Which of the two counters `auto` and `fusion` spend on a plan with premium requests left.
- What a listed model carries: KOLONİ reads only its name.
