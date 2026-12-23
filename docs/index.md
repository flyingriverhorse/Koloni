# KOLONİ

KOLONİ is an agent workspace that runs on your own machine.
You chat with an agent, the Orchestrator, in a folder of yours. It reads, searches, edits and runs commands there.
It hands parts of the job to other agents (Coder, Reviewer, Tester and more) when that helps.
The agents run on models you add: an API key, a model server of your own, or a CLI you are signed in to (Claude Code, Codex, GitHub Copilot CLI, agy).
A canvas beside the chat draws each answer from what really happened. What leaves the ordinary - a delete, a send, a step outside the project - a second model, Full auto's judge, looks at first and runs or refuses
(in a chat you set to **Full access**, nothing does). A CLI run **Native**, as a new Claude Code, Codex or Copilot
starts, works with its own tools, and [its own check](models/setup-cli.md#how-it-runs) looks at those instead.

KOLONİ listens only on `127.0.0.1`, on your own machine. It sends no telemetry.

[![Concept map: project, chat, Plan first, answer, card, Orchestrator, Decided for you, Full auto's judge, sub-agent, branch card, role, discussion, memory, knowledge and To-do (story, task or bug)](diagrams/concept-map.svg)](diagrams/concept-map.svg)

*KOLONİ's words and how they hang together. Each is explained in the [Glossary](reference/glossary.md).*

## Start here

- [Quick start](getting-started/quick-start.md): from install to your first approved change.
- [Install](getting-started/install.md): Windows, macOS, Linux and Docker.
- [Permission levels](use/permissions.md): what agents may do without asking you.
- [Memory](memory.md): what a project remembers, and how agents use it.
- [Settings](settings.md): every setting, the same in every project; a project's own are on its [Project page](use/project-page.md).
- [Glossary](reference/glossary.md): KOLONİ's own words.
