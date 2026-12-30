# Keeping costs down

What makes a job cost more, and what you can do about it. To see what was spent, open
[Usage](usage.md).

## Ways to keep a job cheap

- **Give models a tier**, so that easy jobs go to a fast model ([Tiers](../models/tiers.md)).
- **Turn off Agents may use** for an expensive model you want to pick only by hand.
- **Set limits**: a **Monthly budget** and **Tokens one message's work may take**
  (Settings › Limits and money), and dollar limits on an API key (its **Limits** tab).
- **Keep few agents**: set **Agents at the same time** and **Sub-agents per request**
  (Settings › Limits and money). Neither has a limit at first.
- **Press New topic for other work.** It starts fresh, and costs less.
- **Switch off tools you do not use**, and give an MCP server only to the roles that need it. Every tool's description is
  sent at every model step.
- **Use a model on your own machine** for work that does not need a large one. It costs no money.
- **On GitHub Copilot CLI, pick a model.** With none, Copilot's default spent 7.12 AI credits for the same short answer that
  `auto` gave for 0.18 (measured once, 7 Nov 2026, Copilot CLI 1.0.105). `fusion` at **Standard** picks one for each
  request. At **High** and **Max** it runs each request on several models, and costs more
  ([Routing](../models/copilot.md#routing)).

## What spends extra requests

| What | When it spends |
|---|---|
| **Full auto's judge** (on at first) | One request of your **Judge model** for each step it looks at, and one more for each push asked for ([what it looks at](../use/permissions.md#full-autos-judge)). On a CLI, that is on your plan. |
| **Advisor model** | One request each time the Orchestrator asks for advice. |
| A web search or page read through a CLI | One run on your plan, more where a page is not read at first. It counts in no budget ([Memory and web](../settings.md#memory-and-web)). |
| **Try a real run** (a CLI on the Models page) | One short run on your plan. |
| **Research my models** (the Models page) | For each model open to agents a web search, and one short request where it found something. Always on a CLI's plan, never on a key paid per token. |
| **Read now** for a Claude Code that does not answer | One short request on your plan (2.1.358 answers without one). |
| Learning a [knowledge](../knowledge.md) topic | Model requests: a press writes at most 40 sections of its guide ([what it may cost](../knowledge.md#what-it-may-cost)). |
| **Candidates** and **Evolve** | Each candidate is its own agent. Evolve opens a new set each round. |
| Agents on a CLI at the same time | Each spends your subscription. |
