![KOLONİ. Your agents, working together in one chat on your own machine.](images/banner.png)

# The KOLONİ guide

You write to one agent, the **Orchestrator**, about a folder of yours. It does small jobs itself and opens other
agents (Coder, Reviewer, Tester and more) for the bigger ones. They run on the models you add: Claude Code, Codex,
GitHub Copilot CLI, an API key, or a model server of your own. Beside the chat, a canvas shows what each agent did.

**New here?** The [Quick start](getting-started/quick-start.md) takes you from nothing to a first finished piece of work.

## What do you want to do?

<div class="grid cards" markdown>

-   **Set it up**

    [Install](getting-started/install.md) it, connect [a CLI](models/setup-cli.md), [an API key](models/setup-api.md) or
    [a local model](models/setup-local.md), and learn its [words](getting-started/concepts.md).

-   **Get work done**

    [Chat](use/chat-and-canvas.md), [keep talking](use/talk-while-agents-work.md) while agents work,
    [agree on a plan first](use/plan-first.md), or [take the best of several ways](use/best-way.md).

-   **Say it aloud**

    [Talk](use/voice.md) and hear the answer, in Turkish or English, with speech models on your computer.

-   **Decide what agents may do**

    [Permission levels](use/permissions.md), [the cards that wait for you](use/ready.md) and the
    [security model](security/model.md).

-   **Bring the work in**

    [Put an agent's work in](use/workspace.md), [commit and push](use/source-control.md), and have
    [GitHub's checks watched](tools/built-in.md#waiting-for-githubs-checks).

-   **Give agents more tools**

    [KOLONİ's own](tools/built-in.md), [the programs on your computer](tools/computer.md),
    [MCP servers](tools/mcp.md) and [skills](tools/skills.md).

-   **Shape how it works**

    Its [roles](agents/roles.md), what a project [remembers](memory.md), the [To-do](automation/todo.md) list,
    [work left running](automation/overnight.md) and [settings](settings.md).

-   **Know what it costs**

    See [usage and set a budget](money/usage.md), and [keep costs down](money/cost.md).

-   **Fix it, update it, look it up**

    [Troubleshooting](troubleshooting.md), [backup and update](backup-and-update.md), the
    [known limits](reference/known-limits.md) and the [glossary](reference/glossary.md).

</div>

![The main screen: the chat at the left; on the canvas your message, the Orchestrator and the Reviewer it opened](images/main-screen.png)

*The chat, and beside it the canvas with the agents of one request.*

## Before you start

- **It runs on your computer.** KOLONİ listens only on `127.0.0.1` and sends no telemetry. The models you add get what
  your agents send them: [Data and privacy](security/privacy.md).
- **It is not a sandbox.** Agents run commands on this computer, as you. At **Full auto** a second model looks first at
  what leaves the ordinary; at **Full access** nothing does; a CLI run **Native** goes by
  [its own check](models/setup-cli.md#how-it-runs).
- **It moves fast.** New releases come often and can change how things work: read the
  [upgrade notes](reference/upgrade-notes.md) before you update.
