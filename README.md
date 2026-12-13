<div align="center">

<img src="frontend/public/brand/koloni_ari_vektor.svg" width="96" alt="KOLONİ's bee">

# KOLONİ

**Four AI coding CLIs as one team, on your machine, every change on a card.**

[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue)](LICENSE)
[![Python 3.12 | 3.13 | 3.14](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-blue)](pyproject.toml)

**[Guide](https://koloni.skyulf.com/manual/)** ([in this repo](docs/index.md)) ·
**[Quick start](#quick-start)** ·
**[Security](#security)** ·
**[Why KOLONİ](docs/getting-started/why-koloni.md)**

</div>

<p align="center">
  <img src="pages/assets/real-run.gif" width="100%"
       alt="A real run, sped up: one message asks three teams for a small command-line tool; the Orchestrator opens the Web app and Docs teams and a Backend team (a ready team then) on the canvas; the Web app team designs in a room (rooms were removed in 0.1.10); the work comes back on one card and Take in brings four files into the project. Every role on Claude Code with haiku.">
</p>

KOLONİ runs Claude Code, Codex, GitHub Copilot CLI and agy, plus a local llama.cpp server or
any OpenAI-compatible API, side by side in one chat with a canvas. The Orchestrator hands parts of the job to
roles; each sub-agent works on a git branch of its own (in a folder that is no repository, in the
project itself); what it changed comes back on a card with the diff and your tests, and you take it
in or discard it. Stop never loses half-done work.
Secrets go only into the command that needs them.

It runs on your machine, listens on `127.0.0.1` only, and sends no telemetry. Each CLI still sends
your code to its own service, as it always did. KOLONİ is an alpha: expect rough edges and read
[Known limits](docs/reference/known-limits.md).

## See it

<table>
<tr>
<td width="50%"><img src="docs/images/team-canvas.png" alt="A team on the canvas: the Orchestrator, a Web app team frame with its Coder, and the Ready for you card"><br><sub><b>The canvas.</b> Every agent is a box with its model, state and what it did; a team is a frame with its steps and tokens.</sub></td>
<td width="50%"><img src="docs/images/take-in.png" alt="The Ready for you panel asks: take the work into the project?"><br><sub><b>The card.</b> A team's work stays in its copy until you say Take in, or Ask for changes in your own words.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/images/ready-morning.png" alt="Work the morning after a night while you were away, on its Ready for you tab beside To-do: the night&#39;s report with a row per job, and what waits for your word"><br><sub><b>The morning.</b> ☾ Away works your To-do through while you are away; Work's Ready for you says what was done and what waits for your word, your To-do on the tab beside it.</sub></td>
<td width="50%"><img src="docs/images/usage.png" alt="The Usage page for all projects: what the month cost in a sentence, the budget of all of KOLONİ as ten cells, the last 30 days in a strip, and the table by provider and model"><br><sub><b>Usage.</b> What the month cost and how much of its budget is used, day by day; tokens, AI credits and plan windows as the CLIs reported them; nothing invented.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/images/checked-review.png" alt="The Checked section under an answer: Tests passed: python check.py - 2 passed; Review: Reviewer - MERGE, no findings; Not checked: a test for the change switched off in Settings"><br><sub><b>Checked.</b> Under the answer, what KOLONİ itself ran and found - from its records, never the model's word.</sub></td>
<td width="50%"><img src="docs/images/checks-loop.png" alt="The canvas: right of the Orchestrator's three Coders, the Checks · KOLONİ loop - Reviewer ×3, Security reviewer ×3 and Coder · fix ×2, 3 looks, 2 fix rounds, on hold - and its panel listing each round"><br><sub><b>The Checks loop.</b> KOLONİ's looks and the fixes it sent back, one box on the canvas; click it for each round.</sub></td>
</tr>
</table>

<sub>The recording above is a real run (Claude Code, haiku), sped up five times. The screenshots are from the app with a scripted test model, so their model names read "fake-qwen".</sub>

## How it works

1. **Add a provider** on the Models page: a CLI you are signed in to, your llama.cpp server, or an
   API key. Each role can run on a different one; a role on Copilot can take `fusion`.
2. **Open a folder** and write what you want, at one of three levels: **Ask before changes**,
   **Auto-edit files** or **Full auto**. **Plan first** adds a plan to approve before anything moves.
3. **The Orchestrator works or delegates.** 32 built-in roles (Coder, Reviewer, Tester, Researcher,
   UI designer, Security reviewer, …) and your own; teams with stages; recipes you draw.
4. **Take it in.** Before an answer ends a turn that changed code, KOLONİ tests the work itself and
   says under it what was checked. A sub-agent's changes come back as a card with the diff; the tests it
   wrote run in its copy first, before the card - with your own test command at every level, and with
   one the Orchestrator named on its own card below Full auto. Take in, discard, or ask for changes. At Auto-edit and Full auto, clean work lands by
   itself; a git branch merges by itself only at Full auto.

## What is in the box

- **Agents and teams**: roles, teams with stages (Plan → Build → Check → Write & keep up) - three ready
  ones, Web app, Quality and Docs, and the Orchestrator opens any built-in role the work needs beside
  them -, recipes (draw, copy, or describe in a sentence), discussions, Candidates from the chat
  (`/candidates`: the Orchestrator has a role try your message several ways, each in its own copy, and the
  best goes on; where no score tells them apart, or an Evolve has no measure command, the built-in Judge
  reads their changes; with Plan first on, each writes a plan and you pick one); a sub-agent that goes round in circles, or moves nothing for 10 minutes in a
  turn you can be asked in, is told, then stopped. [Roles](docs/agents/roles.md) · [Teams](docs/agents/teams.md) · [Recipes](docs/agents/recipes.md) · [What stops an agent](docs/agents/step-limits.md)
- **Talk while agents work**: **Send now** puts your message into the turn at work and the
  Orchestrator answers it there; it can open agents in the background and stop one; **Stop** on one
  agent stops it alone, its work kept for Take in. A line over the chat says who is at work, the
  Orchestrator's step, what waits and what the turn cost; the Orchestrator can ask a second model for
  advice, note a decision for you and read a pull request's reviews. **Stop** on a running command's row
  ends that command alone (a CLI's own: that CLI's turn), and a command has no time limit unless you or its agent set one. [Talking while agents work](docs/use/talk-while-agents-work.md)
- **Evidence**: the canvas and each agent's window show the tools, commands and real diffs as
  recorded; a link to a project file in an answer opens it in the Workspace, with **Show in folder** and
  **Open** for a document or a picture. Undo a turn; Stop or Stop everything keeps half-done work behind a card.
  [Chat and canvas](docs/use/chat-and-canvas.md) · [Working copies](docs/use/workspace.md)
- **Source Control**: your repository in a bar at the right - what is staged and what is not, each
  file's diff wide in the Workspace, stage, commit as yourself, sync, fetch, pull and push, stashes, the
  branch's graph, and a discard KOLONİ keeps to bring back; a secret is never shown and never staged
  without your word, and a push to main asks once more. [Source Control](docs/use/source-control.md)
- **Proven finish**: KOLONİ does not decide when the work is done - it shows what was checked and what
  was not. In a chat you start, each agent runs the tests of its own change and the Orchestrator runs your
  project's main check with `run_checks` once the work is together; a recipe's, a To-do task's, a story's
  and a ☾ Away job's turn are checked by KOLONİ itself at their end. **Checked** under the answer says what
  passed, what did not, and "Not checked" where nothing ran. It runs your own test command, your CI's
  lines you approved, or one the Orchestrator names from the project - it never guesses one - and green
  needs a count of tests that ran, unless the command is yours or an approved CI line. In the turns KOLONİ
  checks itself, a fix round that undoes the change you asked for is no pass and "leave the tests alone"
  in your message starts none; everywhere,
  fewer tests than at the last green run is a failure whatever the agent says - the new count is kept on your click. [What KOLONİ checked](docs/use/checked.md)
- **Control**: cards for changes, commands, web and HTTP; a send off the machine, a force push and a
  delete out of the project or of all of it ask at every level (a send unless at Full auto **Check what I
  said first** finds a line of yours that allows it; in a chat you watch at Full auto the judge decides a plain push of
  your feature branch, and a force push of it where its model was measured for it); below Full auto a delete asks too, unless you let
  agents delete what KOLONİ checks is disposable (a build folder git ignores, a merged branch); at Full
  auto, **Full auto's judge** (a small model, on by default) looks at the rest - a plain delete in the
  project and git work thrown away too - and refuses one it finds risky, the agent going on another way
  (**Refuse and go on**, a new KOLONİ's default) - or, with **Ask me**, puts it on a card; in a chat you
  watch it also decides a plain read outside the project - your programs' data too, where a login store
  stays a card -: one it lets through is listed under Decided for you, one it does not is not read, and
  the turn's **Not done this turn** lets you allow it once after the turn; where no judge's provider has
  room, the commands it would look at run as with it off, listed once; secret files open only on your word; a key an agent needs comes through `ask_secret` on a hidden card and
  reaches only that command. [Permissions](docs/use/permissions.md) · [Security model](docs/security/model.md)
- **Agents side by side**: each sub-agent on a branch of its own; a command that reaches another agent's worktree,
  your linked `node_modules` or `.venv`, or stops programs by name asks at every level.
  [Working copies](docs/use/workspace.md#working-copies)
- **Knowledge and memory**: experts learn from docs, a public GitHub repository or a folder on
  this machine (code kept as text, a free symbol map, answers with file:line); notes agents keep
  and you approve - one Memory page, with what the project knows and its sources, and one tool,
  Recall, that looks in both; the Orchestrator keeps a wish you state, from your own words only - for
  every project in your preferences, for this project in its rules on your click. [Memory](docs/memory.md) · [Sources](docs/knowledge.md)
- **Work**: one page of two tabs - **Ready for you**, what was done (the last ☾ Away's report), one list
  of what waits for your word and what was decided for you; and your **To-do**; the Chats, Memory, Tools, Usage and
  Settings pages say how each thing stands in the same honeycomb cells. [Ready for you](docs/use/ready.md)
- **Project page**: what belongs to one project - where its commands run, its map and tests, what runs
  without asking, its rules - in a window over the chat (⚙ beside the folder button); everything else is
  one Settings list for every project. [The Project page](docs/use/project-page.md) · [Settings](docs/settings.md)
- **Work over time**: a To-do list of stories and their tasks and bugs - a rough note written
  as one by the Hive keeper - ticked tasks done in a chat one by one, at its level and on its model
  (each story, and each task of no story, with a short notebook its turns go on from; each story in a
  topic of its own, on a git branch of its own that is checked, then merged or sent as a pull request
  when you close the story), with suggested tasks, and
  **☾ Away**: your To-do tasks worked through one at a time, each in its own copy - in a git repository
  on a branch of its own, its push waiting for your Run, or made by KOLONİ as the job ends where the job
  asked for it and its judge finds your own words do too - until you are back, then one summary of what
  is done, decided and waiting.
  [To-do](docs/automation/todo.md) · [☾ Away](docs/automation/overnight.md)
- **Git and GitHub**: a branch per team, started from your folder as it is (uncommitted work too), its
  worktree in your project's `.koloni/worktrees/`, and merged or sent as a pull request from the card,
  carrying the agent's work alone; a push or a pull request you asked for in your message is one click on
  a card that quotes you, and at Full auto, with the judge on, a plain push of your feature branch runs
  on the judge's "fine"; a chat started from
  a GitHub issue with your own `gh`. [Branches](docs/use/workspace.md#branches)
- **Money**: tokens and credits per run, plan meters for each CLI, and one monthly budget for all of KOLONİ.
  [Usage and budgets](docs/money/usage.md)
- **More tools**: MCP servers (each asks before it runs unless you say otherwise) and skills from a
  folder or a GitHub repository. [MCP servers](docs/tools/mcp.md) · [Skills](docs/tools/skills.md)

## Models and CLIs

| Provider | How it runs | Sign in |
|---|---|---|
| Claude Code | session (KOLONİ's tools over MCP) or native (experimental; goes on in its session on its own sign-in) | `claude auth login` |
| Codex | session (KOLONİ's tools over MCP) or native (experimental; goes on in its thread on its own sign-in) | `codex login` |
| GitHub Copilot CLI | session or native (experimental; goes on in its session; asks before its tools; from 1.0.114 on through KOLONİ's own hook); `fusion` picks the model, with a routing (Standard, High, Max, Fast); on GitHub's plan, only the models your Copilot plan lists | `gh auth login` |
| agy (experimental) | reads (its default) or native | agy's own sign-in |
| llama.cpp `llama-server` | OpenAI-compatible, started with `--jinja`; the Server tab starts and stops it | — |
| Anthropic API, any OpenAI-compatible API | per token | your key |

Codex and Claude Code list their own models: each row says whether it is usable now, and an alias says
the model it runs today (`opus → claude-opus-5-5`).

KOLONİ never signs in for you; CLI use counts against your plan with that vendor. Which CLI can do
what, measured: [CLIs](docs/reference/cli.md).

## Quick start

Needs **Python 3.12–3.14** with [uv](https://docs.astral.sh/uv/), **Node.js 24**, **Git**, and at
least one model from the table above.

**Windows** (PowerShell):

```powershell
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r requirements-dev.lock
uv pip install --python .venv/Scripts/python.exe --no-deps -e .
npm --prefix frontend ci
npm --prefix frontend run build
.venv/Scripts/python.exe -m app.main
```

**macOS and Linux**:

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements-dev.lock
uv pip install --python .venv/bin/python --no-deps -e .
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python -m app.main
```

The window prints `KOLONİ is open at http://127.0.0.1:8790/#key=…` and opens it in your browser.
Every request carries that key, so a `curl` from an agent's command cannot approve its own cards.
Your data lives in `runtime/`; `KOLONI_PORT` and `KOLONI_RUNTIME_ROOT` move a second KOLONİ to
another port and folder. Stop with Ctrl+C.

The walk-through, updating (`scripts/update.ps1` / `.sh`, with a database backup), Docker, and
every environment variable: [Quick start](docs/getting-started/quick-start.md) ·
[Backup and update](docs/backup-and-update.md) · [Install › Docker](docs/getting-started/install.md#docker) ·
[Environment variables](docs/reference/environment.md).

**Platforms.** Windows is used and measured every day. Linux: CI's checks on every push and the
full test suite in WSL; a clean install by the guide and the real CLIs are not measured there yet.
The Docker image was built and run once. macOS: not yet. Details: [Install](docs/getting-started/install.md) and [Known limits](docs/reference/known-limits.md).

## Security

- Listens on `127.0.0.1` only; a page key on every request; one user.
- Risky steps wait for your card: secret files, files that steer agents (`.claude/`, `.git/`,
  `.mcp.json`, …) and commands that reach out of the project or off the machine ask at every level,
  with a few exceptions for CLIs run with their own tools ([Known
  limits](docs/reference/known-limits.md#secrets)); below Full auto every harmful or shell-wrapped
  command asks too, and at Full auto Full auto's judge decides a plain delete in the project and a plain
  push of your feature branch to its origin (a push it finds risky waits on its card).
- A secret given on a card goes only into that command's environment, never into the chat, the
  record or the model. A branch holding that turn's secret is deleted, not merged.
- An agent's git on its branch runs none of your repository's hooks, and a pull request never pushes
  commits of yours that origin does not have.
- Keys are stored in plain text in `runtime/data/koloni.db`; keep `runtime/` private. What leaves
  your machine (model providers, web searches, the catalogue): [Data and privacy](docs/security/privacy.md).
- Report a security problem privately: [SECURITY.md](SECURITY.md). Where the walls end:
  [Security model](docs/security/model.md).

## Contributing

```powershell
cd frontend && npx playwright install chromium && cd ..
./scripts/verify.ps1
```

`verify.ps1` runs pytest, Ruff, the 1,500-line file size check, Ty, the frontend's checks, Vitest, the build and the Playwright
tests against a scripted model server. Commits are signed off (`git commit -s`, DCO) and a pull
request agrees to the short [CLA](CLA.md). How to send a change: [CONTRIBUTING.md](CONTRIBUTING.md);
architecture and live tests: [developer pages](docs/developer/architecture.md). Questions go to
[Discussions](https://github.com/flyingriverhorse/Koloni/discussions), bugs to
[Issues](https://github.com/flyingriverhorse/Koloni/issues).

## License

Copyright 2026 Murat H. Unsal. AGPL-3.0-or-later: [LICENSE](LICENSE), [NOTICE](NOTICE). Using
KOLONİ on your own machine is free; if you give it to others or let them use a modified KOLONİ over
a network, you must offer its source under the same license. A
[commercial license](COMMERCIAL-LICENSE.md) is available for those who cannot meet those terms.
Third-party licences: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

---

<p align="center"><sub>Copyright 2026 Murat H. Unsal · Part of <a href="https://www.skyulf.com/">Skyulf</a>.</sub></p>
