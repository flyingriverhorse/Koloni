<div align="center">

<img src="docs/images/banner.png" width="100%" alt="KOLONİ. Your agents, working together in one chat on your own machine.">

<br>

**Write to one agent. It puts Claude Code, Codex, Copilot and local models to work.**

[![PR Check on main](https://img.shields.io/github/actions/workflow/status/flyingriverhorse/Koloni/pr-check.yml?branch=main&style=flat-square&label=PR%20Check)](https://github.com/flyingriverhorse/Koloni/actions/workflows/pr-check.yml)
[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-F2A81D?style=flat-square)](LICENSE)
[![Python 3.12, 3.13 and 3.14](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-F2A81D?style=flat-square)](pyproject.toml)
[![Windows and Linux; macOS not yet tried on a real Mac](https://img.shields.io/badge/runs%20on-Windows%20%7C%20Linux%20%7C%20macOS%20(untried)-F2A81D?style=flat-square)](#limits-and-safety)

**[Website](https://koloni.skyulf.com)** ·
**[Guide](https://koloni.skyulf.com/manual/)** ·
**[Quick start](#quick-start)** ·
**[Models](#models)** ·
**[Security](#limits-and-safety)** ·
**[Why KOLONİ](docs/getting-started/why-koloni.md)**

</div>

<br>

<img src="docs/images/main-screen.png" width="100%" alt="The chat on the left; on the canvas, your message, the Orchestrator and the Reviewer it opened">

That agent, the Orchestrator, does small jobs itself and hands bigger ones to others, each on a git branch
of its own. It merges what it judges ready; say "I'll look first" and
[it waits on a card for you](docs/use/workspace.md).

## What it does

| You get | How |
|---|---|
| 🐝 **One chat, many agents** | Coder, Reviewer, Tester: [each on the model you pick](docs/agents/roles.md) |
| 💬 **No waiting** | [Keep talking](docs/use/talk-while-agents-work.md) while agents work, or stop one |
| 🎙️ **Say it aloud** | [Talk](docs/use/voice.md) in Turkish or English, with speech models on this computer |
| 🖥️ **Uses your programs** | On Windows, agents can [see and use the programs open on your computer](docs/tools/computer.md); on a Mac this is experimental |
| 🔍 **Follow the work** | [The canvas](docs/use/chat-and-canvas.md#the-map-of-the-steps) maps the steps, who works on each and what a review sent back |
| 📂 **Read the changes** | [Open files beside the chat](docs/use/workspace.md#the-workspace), compare changes and ask about the lines you pick |
| 📐 **Agree on it first** | [A plan you approve step by step](docs/use/plan-first.md), or a design, before the work starts |
| 🏁 **The best of several ways** | [`/best`](docs/use/best-way.md) has agents do one task side by side, each its own way, and keeps the best |
| 🧠 **It remembers** | [Project memory](docs/memory.md) keeps your rules and preferences, what agents learned, and [the sites and repositories](docs/knowledge.md) you had it read: the next chat starts with it |
| 📊 **Know what it costs** | [Usage](docs/money/usage.md) shows tokens, plan limits and your budget |

## See it

<table>
<tr>
<td width="50%"><img src="docs/images/agent-window.png" alt="The Reviewer's window: its task, its report and the steps it took"><br><sub>What one agent did, step by step</sub></td>
<td width="50%"><img src="docs/images/source-control.png" alt="Source control: the way of a change from your folder to the remote, the files of the next commit and one file's lines before and after"><br><sub>Your git repository, from your folder to the remote</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/images/chats.png" alt="The Chats page: a comb of the chats that wait for you, work or just finished, and a list of the others"><br><sub>What is done and what waits for you</sub></td>
<td width="50%"><img src="docs/images/usage.png" alt="The Usage page: a jar of honey for what is left of each plan and of the budget, the days, and where it went"><br><sub>What is left, and where it went</sub></td>
</tr>
</table>

<sub>Pictured with a scripted test model.</sub>

## Quick start

Needs [Git](https://git-scm.com/) and one model from the [table below](#models). The two lines bring the rest.

**Windows** (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
& "$HOME/.local/bin/uv" tool install --managed-python --python 3.12 https://github.com/flyingriverhorse/Koloni/releases/download/v0.2.5/koloni_agent-0.2.5-py3-none-any.whl
```

**macOS and Linux**:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv tool install --managed-python --python 3.12 https://github.com/flyingriverhorse/Koloni/releases/download/v0.2.5/koloni_agent-0.2.5-py3-none-any.whl
```

Then open a new terminal and type `koloni`.

<details>
<summary><b>From the source folder, to change KOLONİ's code</b></summary>

Also needs [uv](https://docs.astral.sh/uv/), Python 3.12–3.14 and Node.js 24. Windows (PowerShell):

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

macOS and Linux:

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

KOLONİ opens in your browser and shows the first steps. Ctrl+C in the terminal stops it. Updating, Docker, another port: [Install](docs/getting-started/install.md).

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

- KOLONİ is in daily use on Windows. Linux and macOS pass the automatic tests of every release; hands-on use on a Mac is still to come.
- New releases come often and can change how things work: [Upgrade notes](docs/reference/upgrade-notes.md).
- It listens only on `127.0.0.1` and sends no telemetry. What your agents read does go to the model providers you use.
- At Full auto, the default, agents run commands without asking. A second model, or the CLI's own check, looks at risky ones; it is no wall.
- On Windows and on a Mac, agents can also use the programs open on your computer, with your sign-ins. [Switch it off](docs/tools/computer.md#switching-it-off) on the Tools page.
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
