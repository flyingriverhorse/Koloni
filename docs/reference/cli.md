# CLIs

What KOLONİ supports for each CLI, and which versions it was measured with. To set one up, see
[Set up a CLI](../models/setup-cli.md).

| CLI | Command | How it runs (a new one starts at the first) | Versions measured |
|---|---|---|---|
| Claude Code | `claude` | Native, session, step | 2.1.310, 2.1.311, 2.1.312 |
| Codex | `codex` | Native, session | 0.163.0, 0.164.0 |
| GitHub Copilot CLI | `copilot` | Native, session | 1.0.129 |
| agy ([experimental](../models/setup-cli.md#experimental-clis)) | `agy` | session, Native (reads, where it was saved so) | 1.3.3, 1.4.7, 1.4.8 |

On a model server of your own, a new one starts as a session. KOLONİ reads the plan of all four without calling a
model; only a Claude Code that does not answer takes one short request on your plan.

## Who decides on a Native CLI's steps

At Full auto, each CLI's own check decides, and KOLONİ asks you nothing:

| CLI | Its check | What KOLONİ does |
|---|---|---|
| Claude Code | [Its auto mode](../use/permissions.md#claude-codes-own-check) | Sees every tool first, records it, and refuses its own limits |
| Codex | [Its sandbox and review](../use/permissions.md#codexs-own-check) | Records a step **after it ran** |
| GitHub Copilot CLI | [Its `assisted` mode](../use/permissions.md#copilots-own-check) | Sees every tool of its own first, records it, and refuses its own limits |
| agy | [Its auto mode](../use/permissions.md#agys-own-check) | Sees every tool first, records it, and refuses its own limits |

At Full access, and where it only reads, Codex asks KOLONİ before its commands and patches, and KOLONİ refuses only its own
limits. A step that Codex's own allow rules cover, or a plain read it counts as safe, may run unasked.

## A version that was not measured

A newer version is never refused. KOLONİ tries it once. If it answers as expected, it runs, with a note that this version
was not measured with KOLONİ. If not, it runs with KOLONİ's tools and the CLI's own tools off.

**Copilot** is asked its version and protocol as KOLONİ starts it:

- From 1.0.114 on, any version that has the permission mode asked for runs **Native**, with that note if it was not
  measured. Its modes were measured with 1.0.129, on Windows.
- An older one, or one without that mode, is stopped before it acts.
- One that does not say its version, or speaks a protocol KOLONİ does not know, runs with KOLONİ's tools. Its card on the
  Models page says why.

??? note "Single behaviours measured on newer versions"

    These do not make them measured versions. More on each is in [Known limits](known-limits.md), under CLIs.

    - Codex 0.172.0: what it asks KOLONİ before, its own sub-agents switched off, **Send now**. Codex 0.179.0: its own
      review, and no sandbox at Full access.
    - Claude Code 2.1.332: **Send now**. Claude Code 2.1.353: its auto mode beside KOLONİ's hook.
      Claude Code 2.1.358: what is left of its plan, asked without a request (Windows).
    - agy 1.5.18: no auto mode. agy 1.6.2: its auto mode beside KOLONİ's hook, one short session, and a level
      given apart from the model's name. agy 1.6.2 and 1.6.4 (26 December 2026): going on in a conversation of before,
      a word sent while it works, and the hooks for both. All on Windows. An agy older than 1.6.2 run **Native** reads your **Send now** in one more run, and its sub-agents take no message
      while they work. It starts each answer anew, run either way.

## What every CLI has in common

- You install it and sign in yourself, in your own terminal.
- Its use counts against your plan with that vendor. KOLONİ shows no bill for it, only
  [what the CLI says itself](../money/usage.md#what-each-cli-says).
- Run **Native**, its model reads its commands' raw output. KOLONİ masks keys only in what it records and shows.

See [Subscription rules](../models/subscription-rules.md) and [Known limits](known-limits.md).
