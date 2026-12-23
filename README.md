<div align="center">

<img src="frontend/public/brand/koloni-3d-256.png" width="120" alt="KOLONİ's bee">

# KOLONİ

**Your coding agents, working together in one chat on your own machine.**

[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue)](LICENSE)
[![Python 3.12 | 3.13 | 3.14](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-blue)](pyproject.toml)

**[Guide](https://koloni.skyulf.com/manual/)** ([in this repo](docs/index.md)) ·
**[Quick start](#quick-start)** ·
**[Security](#limits-and-safety)** ·
**[Why KOLONİ](docs/getting-started/why-koloni.md)**

</div>

<p align="center">
  <img src="docs/images/main-screen.png" width="100%"
       alt="The chat on the left; on the canvas, your message, the Orchestrator and the Reviewer it opened">
</p>

KOLONİ runs Claude Code, Codex, GitHub Copilot CLI, agy, and API or local models side by side.
You write to one agent, the Orchestrator. It does small jobs itself and hands bigger ones to other
agents, each on a git branch of its own. You see what each one did. The Orchestrator merges what it
judges ready, or you merge or discard it yourself.

## What you get

- **One chat, many agents.** Coder, Reviewer, Tester: [each on the model you pick](docs/agents/roles.md).
- **No waiting.** [Keep talking](docs/use/talk-while-agents-work.md) while agents work; stop any one of them.
- **See what really happened.** [The canvas](docs/use/chat-and-canvas.md) shows every agent, command and changed file.
- **Review first, if you like.** Say "I'll look first": [finished work waits](docs/use/workspace.md) for your Merge.
- **Several tries, best one kept.** [`/candidates`](docs/use/candidates.md) has agents solve the same task separately.
- **It remembers.** [Project memory](docs/memory.md) keeps your rules, your preferences and the facts you approve.
- **Know what it costs.** [Usage](docs/money/usage.md) shows tokens, plan limits and a monthly budget.

<table>
<tr>
<td width="50%"><img src="docs/images/agent-window.png" alt="The Reviewer's window: its task, its report and the steps it took"><br><sub>What one agent did, step by step</sub></td>
<td width="50%"><img src="docs/images/source-control.png" alt="Source Control: a file's diff, staged changes, the commit button and the branch graph"><br><sub>Your git repository, beside the chat</sub></td>
</tr>
</table>

## Quick start

Needs [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/), Python 3.12–3.14, Node.js 24
and one model from the [table below](#models).

**Windows** (PowerShell):

```powershell
git clone https://github.com/flyingriverhorse/Koloni.git
cd Koloni
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r requirements-dev.lock
uv pip install --python .venv/Scripts/python.exe --no-deps -e .
npm --prefix frontend ci
npm --prefix frontend run build
.venv/Scripts/python.exe -m app.main
```

<details>
<summary><b>macOS and Linux</b></summary>

```bash
git clone https://github.com/flyingriverhorse/Koloni.git
cd Koloni
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements-dev.lock
uv pip install --python .venv/bin/python --no-deps -e .
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python -m app.main
```

</details>

KOLONİ opens in your browser and shows the first steps: add a model, open a folder, write what you
want. Ctrl+C in the terminal stops it. Updating, Docker, another port: [Install](docs/getting-started/install.md).

## Models

| Model | Sign in first |
|---|---|
| Claude Code | `claude auth login` |
| Codex | `codex login` |
| GitHub Copilot CLI | `gh auth login` |
| agy (experimental) | in agy; [read Google's terms](docs/models/subscription-rules.md) |
| Anthropic or OpenAI-compatible API | your API key |
| llama.cpp on your machine | nothing |

A CLI's use counts against your own plan with its vendor. [Set up a CLI](docs/models/setup-cli.md)

## Limits and safety

- KOLONİ is an alpha. It is used daily on Windows, less tested on Linux, and not yet tried on a real Mac.
- It listens only on `127.0.0.1` and sends no telemetry. Your code does go to the model providers you use.
- At Full auto, the default, agents run commands without asking. A second model, or the CLI's own check, looks at risky ones; it is no wall.
- API keys are stored as plain text in `runtime/`. Keep that folder private.

More: [Security model](docs/security/model.md) · [Known limits](docs/reference/known-limits.md) ·
[Report a vulnerability](SECURITY.md)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Questions go to
[Discussions](https://github.com/flyingriverhorse/Koloni/discussions), bugs to
[Issues](https://github.com/flyingriverhorse/Koloni/issues).

## License

[AGPL-3.0-or-later](LICENSE). Running KOLONİ for yourself is free; share it, or offer a modified one over a
network, and you must offer its source too. If that does not fit, there is a
[commercial license](COMMERCIAL-LICENSE.md). Third-party licences:
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

---

<p align="center"><sub>Copyright 2026 Murat H. Unsal · Part of <a href="https://www.skyulf.com/">Skyulf</a>.</sub></p>
