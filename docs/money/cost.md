# Keeping costs down

## What spends extra requests

Some settings make one more model request each time. Each says so where you switch it on.

| What | When it spends |
|---|---|
| **Full auto's judge** (Settings › When you're asked; on by default) | One request of your Judge model (Settings › When you're asked; the Fast tier's first unless you choose one - on a CLI, of your plan) for each command at Full auto that is no read nor ordinary work, and for each file step, web send, MCP call, site's-page step or added skill that leaves the ordinary; one more for each push asked for ([what it looks at](../use/permissions.md#full-autos-judge)). |
| **Try a real run** (Models page, a CLI) | One short run, on your plan. |
| **Read now** for Claude Code (a provider's card) | One short request. |
| Learning a knowledge topic (Memory › Sources to look things up in) | Model requests, up to the limit you set. |
| Candidates and Evolve (`/candidates`, `/evolve`) | Each candidate is its own agent; Evolve opens a new set each round. |
| Agents on a CLI working at the same time | They spend your subscription at the same time. |

## Ways to keep a job cheap

- Give models tiers, and let roles ask for a tier, so easy jobs go to a fast model. See
  [Tiers](../models/tiers.md).
- Turn off **Agents may use** for an expensive model you want to pick only by hand.
- Set a **Monthly budget** (all of KOLONİ's) and a job's budget, **Stop the work on a message over this many tokens**
  (Settings › Limits and money), and dollar limits on API keys (a provider's **Limits** tab).
- Keep **Agents at the same time** and **Sub-agents per request** low (Settings › Limits and money ›
  More limits).
- Give an MCP server only to the roles that need it, and switch off tools you do not use: every tool's
  description is sent at every model step.
- Use a model server on your own machine for work that does not need a large model: it spends no money.
- On GitHub Copilot CLI, give the provider a model. Copilot's `fusion` at **Standard** (Auto's balance)
  picks one for each request; with no model and Medium thinking, Copilot's default spent 7.12 AI credits for
  the same short answer that `auto` answered for 0.18 (measured once, 7 Nov 2026, Copilot CLI 1.0.105).
  At **High** and **Max** Fusion runs each request on several models: it costs more. See
  [GitHub Copilot CLI](../models/setup-cli.md#github-copilot-cli).

See [Usage and budgets](usage.md).
