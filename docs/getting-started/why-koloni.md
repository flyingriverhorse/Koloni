# Why KOLONİ

An agent CLI works in one terminal, one session at a time. KOLONİ puts the agents you already use, and the models you
choose, in one chat on your own computer, and shows what they did.

## What it adds

| You get | How |
|---|---|
| **Many agents, one chat** | The Orchestrator hands parts of a job to other roles, each on a git branch of its own. You go on talking while they work. |
| **The models you have** | Claude Code, Codex, GitHub Copilot CLI and agy, an API key, or a model server of your own, side by side. Each agent shows the model it really ran on. |
| **What really happened** | The canvas is drawn from KOLONİ's record, not from what a model says: agents, commands and how they ended, files and their diffs. What KOLONİ does not know is shown as unknown. |
| **A second look** | At **Full auto** a second model looks first at what leaves the ordinary, and refuses what it finds risky. A CLI run **Native** goes by [its own check](../models/setup-cli.md#how-it-runs), its `git push` too. |
| **Pushes on your word** | Except for a CLI run **Native** and in a [Full access](../use/permissions.md#full-access) chat, a push goes only where you asked for it. |
| **Memory with sources** | A learned sentence can point to lines of a file. If they changed, no agent is given it at the start until you look. |
| **Work that goes on** | Say "do these two, I'm going": the agents work on, and each report wakes the Orchestrator. |
| **Local** | KOLONİ listens on `127.0.0.1` only, keeps its data in a folder on your computer, and sends no telemetry. |

## What it is not

- **Not finished.** Expect rough edges: new releases come often and can change how things work. See
  [Known limits](../reference/known-limits.md).
- **Not a sandbox.** Agents' commands run on this computer, as you. KOLONİ and its judge read a command before it runs;
  they are no wall. See [Security model](../security/model.md).
