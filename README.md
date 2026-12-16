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
project itself); what it changed comes back on a card with the diff and the agent's report; the
Orchestrator takes it in with `take_in`, or you **Merge** or **Discard** it. Stop never loses half-done work.
Secrets go only into the command that needs them.

It runs on your machine, listens on `127.0.0.1` only, and sends no telemetry. Each CLI still sends
your code to its own service, as it always did. KOLONİ is an alpha: expect rough edges and read
[Known limits](docs/reference/known-limits.md).

## See it

<table>
<tr>
<td width="50%"><img src="docs/images/team-canvas.png" alt="A team on the canvas: the Orchestrator and a Web app team frame with its recipe's steps, its lead and its Coder"><br><sub><b>The canvas.</b> Every agent is a box with its model, state and what it did; a team is a frame with its steps and tokens.</sub></td>
<td width="50%"><img src="docs/images/take-in.png" alt="An older version's Ready for you panel asks: take the work into the project?"><br><sub><b>The card.</b> Work waits on a card until it is taken in - by the Orchestrator with <code>take_in</code>, or by you. (The picture shows an older card, <b>Teams' work is ready</b>; today an agent's branch waits on <b>Merge koloni/… into main?</b>, with <b>Merge</b> and <b>Discard</b>.)</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/images/ready-decided.png" alt="Work, on its Ready for you tab beside To-do: what waits for your word, and Decided for you - one decision of the Orchestrator&#39;s with its reason, OK and Change"><br><sub><b>Ready for you.</b> What waits for your word in one list, and what was decided for you while you were not looking - each with why, OK and Change; your To-do on the tab beside it.</sub></td>
<td width="50%"><img src="docs/images/usage.png" alt="The Usage page for all projects: what the month cost in a sentence, the budget of all of KOLONİ as ten cells, the last 30 days in a strip, and the table by provider and model"><br><sub><b>Usage.</b> What the month cost and how much of its budget is used, day by day; tokens, AI credits and plan windows as the CLIs reported them; nothing invented.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/images/talk-while-agents-work.png" alt="The chat while its Coder works in the background: the line &quot;1 agent at work&quot; over the chat, opened to At work in this chat with the Coder, since when, and its Stop and Message; the Orchestrator's answer to &quot;how is it going?&quot; while the Coder works on; and the message box with your next words"><br><sub><b>Talk while agents work.</b> The Orchestrator's answer ends while its agents work; you go on writing, and each agent's report wakes its next answer.</sub></td>
<td width="50%"><img src="docs/images/checked-section.png" alt="The Checked section under an answer: Tests passed: python check.py - 2 passed, and under it No review: run_checks runs none"><br><sub><b>Checked.</b> Under each answer, what ran, what passed and what did not, from KOLONİ's own record - never from the model's words.</sub></td>
</tr>
</table>

<sub>The recording above is a real run of an older version (Claude Code, haiku), sped up five times: today's card is a branch's <b>Merge</b>, and the rail has no Ready, Board or Triggers. The screenshots are from the app with a scripted test model, so their model names read "fake-qwen".</sub>

## How it works

1. **Add a provider** on the Models page: a CLI you are signed in to, your llama.cpp server, or an
   API key. Each role can run on a different one; a role on Copilot can take `fusion`.
2. **Open a folder** and write what you want, at one of two levels: **Auto-edit files** or
   **Full auto**. **Plan first** adds a plan to approve before anything moves.
3. **The Orchestrator works or delegates.** 32 built-in roles (Coder, Reviewer, Tester, Researcher,
   UI designer, Security reviewer, …) and your own; teams with stages; recipes you draw.
4. **Agents work on; the work waits on its card.** Each agent works on a git branch of its own, and the
   Orchestrator's answer can end while it works: you go on writing, and its report wakes the Orchestrator.
   The work waits on a card, **Merge koloni/coder-3f2a91 into main?**, with the diff; the agent's report
   says which tests it ran. The Orchestrator takes it in (`take_in`) when it judges it ready, at every level - unless you said
   you want to look first - and runs your tests with `run_checks` where it judges them worth running (say
   "run the tests" to have them run); **Merge** and **Discard** on the card are yours. **Checked** under
   the answer says what passed, what failed and what did not run.

## What is in the box

- **Agents and teams**: roles, teams with stages (Plan → Build → Check → Write & keep up) - three ready
  ones, Web app, Quality and Docs, and the Orchestrator opens any built-in role the work needs beside
  them -, recipes (draw, copy, or describe in a sentence; a team's lead runs one on its own git branch, and
  its work waits on the lead's card for the Orchestrator's `take_in` or your **Merge**), discussions, Candidates from the chat
  (`/candidates`: the Orchestrator has a role try your message several ways, each on a branch of its own;
  KOLONİ measures each and tells their order, and the Orchestrator takes in the one it judges best and says
  why; with Plan first on, each writes a plan and the Orchestrator proposes one for you to approve); a sub-agent that goes round in circles, or moves nothing for 10 minutes under
  an answer still at work, is told, then stopped. [Roles](docs/agents/roles.md) · [Teams](docs/agents/teams.md) · [Recipes](docs/agents/recipes.md) · [What stops an agent](docs/agents/step-limits.md)
- **Talk while agents work**: the Orchestrator's answer ends while its agents work, and each agent's
  report wakes its next answer; **Send now** puts your message into the answer at work and the
  Orchestrator answers it there; it can stop an agent; **Stop** on one agent stops it alone, its work
  committed on its branch, on its card. A line over the chat says who is at work, the
  Orchestrator's step, what waits and what the answer cost; the Orchestrator can ask a second model for
  advice, note a decision for you and read a pull request's reviews. **Stop** on a running command's row
  ends that command alone (a CLI's own: that CLI's current answer), and a command has no time limit unless you or its agent set one. [Talking while agents work](docs/use/talk-while-agents-work.md)
- **Evidence**: the canvas and each agent's window show the tools, commands and real diffs as
  recorded; a link to a project file in an answer opens it in the Workspace, with **Show in folder** and
  **Open** for a document or a picture. Say "take that back" and the Orchestrator reverts the commit with git; Stop or Stop everything keeps half-done work behind a card.
  [Chat and canvas](docs/use/chat-and-canvas.md) · [Branches and Take in](docs/use/workspace.md)
- **Source Control**: your repository in a bar at the right - what is staged and what is not, each
  file's diff wide in the Workspace, stage, commit as yourself, sync, fetch, pull and push, stashes, the
  branch's graph, and a discard KOLONİ keeps to bring back; a secret is never shown and never staged
  without your word, and a push to main asks once more. [Source Control](docs/use/source-control.md)
- **Proof on record**: KOLONİ does not decide when the work is done - it shows what was checked and what
  was not. In a chat you start, each agent runs the tests of its own change and the Orchestrator runs your
  project's main check with `run_checks` once the work is together (it measures; a review is a Reviewer the
  Orchestrator opens for a big or security-touching change), a recipe's work too, once its lead's branch
  is in. **Checked** under the answer says what
  passed, what did not, and "Not checked" where nothing ran. It runs your own test command, your CI's
  lines you approved, or one the Orchestrator names from the project - it never guesses one - and green
  needs a count of tests that ran, unless the command is yours or an approved CI line. Fewer tests than at the last passing run is said by KOLONİ as a fact, whatever the agent says. [What KOLONİ checked](docs/use/checked.md)
- **Control**: cards for changes, commands, web and HTTP; a send off the machine, a force push and a
  delete out of the project or of all of it ask at every level (at Full auto a push goes only on your word: a sentence
  you typed asking for it, read by a judge model measured for that question, beside the judge's "fine"); below Full auto a delete asks too, unless you let
  agents delete what KOLONİ checks is disposable (a build folder git ignores, a merged branch); at Full
  auto, **Full auto's judge** (a small model, on by default) looks at the rest - a plain delete in the
  project and git work thrown away too - and refuses one it finds risky, the agent going on another way
  (**Refuse and go on**, a new KOLONİ's default) - or, with **Ask me**, puts it on a card; in a chat you
  watch it also decides a plain read outside the project - your programs' data too, where a login store
  stays a card -: one it lets through is listed under Decided for you, one it does not is not read, and
  the answer's **Not done** lets you allow it once after the answer; where no judge's provider has
  room, the commands it would look at run as with it off, listed once; secret files open only on your word; a key an agent needs comes through `ask_secret` on a hidden card and
  reaches only that command. [Permissions](docs/use/permissions.md) · [Security model](docs/security/model.md)
- **Agents side by side**: each sub-agent on a branch of its own; a command that reaches another agent's worktree,
  your linked `node_modules` or `.venv`, or stops programs by name asks at every level.
  [Branches and Take in](docs/use/workspace.md#working-copies)
- **Knowledge and memory**: experts learn from docs, a public GitHub repository or a folder on
  this machine (code kept as text, a free symbol map, answers with file:line); notes agents keep
  and you approve - one Memory page, with what the project knows and its sources, and one tool,
  Recall, that looks in both; the Orchestrator keeps a wish you state, from your own words only - for
  every project in your preferences, for this project in its rules on your click. [Memory](docs/memory.md) · [Sources](docs/knowledge.md)
- **Work**: one page of two tabs - **Ready for you**, one list
  of what waits for your word and what was decided for you; and your **To-do**; the Chats, Memory, Tools, Usage and
  Settings pages say how each thing stands in the same honeycomb cells, and the bell in the top bar lists what
  happened out of sight. [Ready for you](docs/use/ready.md)
- **Project page**: what belongs to one project - where its commands run, its map and tests, what runs
  without asking, its rules - in a window over the chat (⚙ beside the folder button); everything else is
  one Settings list for every project. [The Project page](docs/use/project-page.md) · [Settings](docs/settings.md)
- **Work over time**: a To-do list of stories and their tasks and bugs - a rough note written
  as one by the Hive keeper - that you and the Orchestrator both edit: tell it which tasks to work
  on, nothing starts by itself (each story, and each task of no story, with a short notebook); the
  Orchestrator adds what is left itself. Going away? Say so - "do these two, I'm going": the agents work on in the background,
  each report wakes the Orchestrator's next answer, and a card holds only its own agent; one rule set
  holds whether you are there or not, and the token limit for one message bounds the whole chain.
  [To-do](docs/automation/todo.md) · [Leaving work running](docs/automation/overnight.md)
- **Git and GitHub**: a branch per agent, started from your folder as it is (uncommitted work too), its
  worktree in your project's `.koloni/worktrees/`, and merged or sent as a pull request from the card,
  carrying the agent's work alone; "take that back" and the Orchestrator's git tool reverts the commit; a
  push or a pull request is a card, and at Full auto a push you typed for goes with no card where your
  judge model was measured for that question; a chat started from
  a GitHub issue with your own `gh`. [Branches](docs/use/workspace.md#branches)
- **Money**: tokens and credits per run, plan meters for each CLI, and one monthly budget for all of KOLONİ.
  [Usage and budgets](docs/money/usage.md)
- **The web**: a search asks a CLI first (after your own SearXNG, where you set one), then KOLONİ's own
  search; **Read pages** has a CLI read one page for a question and hands back what it made of it, as data.
  [Settings › Memory and web](docs/settings.md#memory-and-web) · [Reading a page](docs/tools/built-in.md#reading-a-page)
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
  command asks too, and at Full auto Full auto's judge decides a plain delete in the project; a push goes
  without a card only on a sentence you typed asking for it, read by a judge model measured for that
  question.
- A secret given on a card goes only into that command's environment, never into the chat, the
  record or the model. A branch holding a secret given for that work is deleted, not merged.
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
