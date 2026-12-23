# CLIs

What KOLONİ supports for each CLI. How to set one up is in [Set up a CLI](../models/setup-cli.md).

| CLI | Command | How it runs (default first; on your own model server a new one starts as a session) | Native asks KOLONİ before | Plan read | Versions measured with KOLONİ |
|---|---|---|---|---|---|
| Claude Code | `claude` | native, session, step | nothing since 0.2.1: [its own check](../use/permissions.md#claude-codes-own-check) decides. KOLONİ sees every tool first, records it and refuses its own limits | yes (one short request) | 2.1.310, 2.1.311, 2.1.312 |
| Codex | `codex` | native, session | nothing at Full auto since 0.2.1: [its own sandbox and review](../use/permissions.md#codexs-own-check) decide, and KOLONİ records a step after it ran. At Full access, and where it only reads, its commands and patches (one its own allow rules cover, or a plain read it counts as safe, may run unasked), for KOLONİ's own limits alone | yes | 0.163.0, 0.164.0 |
| GitHub Copilot CLI | `copilot` | native, session | nothing since 0.2.1: [its own check](../use/permissions.md#copilots-own-check) decides. KOLONİ sees every tool of its own first, through its hook, records it and refuses its own limits | yes | 1.0.129 |
| agy ([experimental](../models/setup-cli.md#experimental-clis)) | `agy` | session, native (reads, where it was saved so) | nothing since 0.2.1: [its own check](../use/permissions.md#agys-own-check) decides. KOLONİ sees every tool first, records it and refuses its own limits | yes | 1.3.3, 1.4.7, 1.4.8 |

Qoder is no longer run since 0.1.8: see [Qoder is no longer supported](../models/setup-cli.md#qoder-is-no-longer-supported).

## A version that was not measured

KOLONİ records the versions of each CLI that its use of the CLI's protocol was measured with: the
last column of the table. A newer version is never refused. KOLONİ
tries it once; if it answers as expected it runs, with a note that this version was not measured with
KOLONİ. If not, it runs the old way: with KOLONİ's tools, and the CLI's own tools off.

Single behaviours were measured on newer versions too, which does not make them measured versions:
Codex 0.172.0 (what it asks KOLONİ before, its own sub-agents switched off, **Send now**) and 0.179.0 (its own review, and no sandbox at Full access), Claude Code
2.1.332 (**Send now**) and 2.1.353 (its auto mode beside KOLONİ's hook) and agy 1.5.18 (a word sent waits for its current run to end; no auto mode) and 1.6.2 (its auto mode beside KOLONİ's hook, and one short session; on Windows). Each is told in [Known
limits](known-limits.md), under Secrets and CLIs.

GitHub Copilot CLI is asked its version and protocol as KOLONİ starts it. On the newer protocol
(1.0.114 on) any version that has the permission mode asked for runs **Native**, with that note when it was not measured
(1.0.129 is the one its modes were measured with, on Windows); one without it, or on the older protocol, is
stopped before it acts. A Copilot that does not say its version, or speaks a protocol KOLONİ does not
know, runs the old way, and the provider's card on the Models page says why. See
[Set up a CLI](../models/setup-cli.md#github-copilot-cli).

## What every CLI has in common

- You install it and sign in yourself, in your own terminal.
- Its use counts against your plan with that vendor. KOLONİ shows no bill for it, only what the CLI says itself:
  Copilot's AI credits, and what a Claude Code answer is worth at list prices
  ([What each CLI says](../money/usage.md#what-each-cli-says)).
- When a CLI runs **Native**, its model reads its commands' raw output; KOLONİ masks keys only in what it
  records and shows.

See [Subscription rules](../models/subscription-rules.md) and [Known limits](known-limits.md).
