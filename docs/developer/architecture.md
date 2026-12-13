# Architecture

KOLONİ is one Python process that serves a React page and an HTTP API on `127.0.0.1`, keeps its data in
SQLite, and runs agents as asyncio tasks.

[![System map: the browser page, KOLONİ's API, agent runner, model clients, MCP, files and commands, and what they reach](../diagrams/system-map.svg)](../diagrams/system-map.svg)

*What runs where. The diagrams' sources are in `docs/diagrams/`, with a README on editing them.*

## Backend (`app/`)

- **`main.py`** builds the app. At the start it applies a staged restore, backs up and migrates the
  database, tidies it, marks work that was cut off as interrupted, seeds the built-in roles and the first
  providers, and sets the page key. It serves the built page from `frontend/dist` on the same origin.
  FastAPI's own docs pages are switched off.
- **`config.py`** holds the settings, **`events.py`** the event bus behind the page's live updates, and
  **`backup.py`** the whole of KOLONİ in one `.zip` and back. These four stay at the root of `app/`.
- **`api/`**: the HTTP routes, all under `/api`.
- **`agent/`**: the agent runner. `AgentRunner` runs one turn per asyncio task. It is split into mixins
  (spawning sub-agents, cards and approvals, memory, limits, discussions, agents that live on after an answer and more); the
  package docstring lists them.
- **`db/`** and **`alembic/`**: SQLAlchemy models and migrations. The database is backed up before a
  migration.
- **`git/`**: running git - a file merged line by line, your commits, and a team's branch and
  worktree, made from a snapshot of your folder.
- **`executors/`**: running a command on this machine or in Docker.

The rest of `app/` is in twelve packages, by what the code is for. A module keeps its own name in its
package: `app/shell/commands.py` is imported as `from app.shell import commands`. In `judge/`, `memory/` and
`workspace/` the module the package is named after is the package's own `__init__.py`, so
`from app import judge` reads the judge as before.

| Package | What it is for | Main modules |
|---|---|---|
| `llm/` | Talking to models and CLIs. The API clients, the CLI drivers, which provider runs a role, the catalogue of models and what a plan has left. | `model_client.py` (OpenAI-compatible), `model_anthropic.py` (the Anthropic Messages API), `model_cli.py` (a CLI as one step per model step), `model_session.py` (a CLI session whose only tools are KOLONİ's, over MCP), `model_native.py` (a CLI with its own tools), `model_agy.py` (agy), `providers.py` (which one runs a role), `cli_surface.py` (the version and protocol of each CLI KOLONİ runs, and whether it was measured), `mcp_bridge.py` (the small program a CLI starts as its MCP server, which relays to KOLONİ's own tools), `limits.py` |
| `shell/` | Shell commands: which ones ask, why a card is asked, running one, and the checks on deletes and secrets. | `commands.py`, `command_runner.py`, `cards.py`, `disposable.py` (whether a delete is disposable) |
| `judge/` | Full auto's judges and what goes on record of your words. The package itself holds what of your words a judge reads (`said`, `sections`) and which judge models are measured for which question. | `__init__.py`, `risk_judge.py` (Full auto's judge of a command), `push_judge.py`, `injection.py`, `masking.py` |
| `checked/` | The checked finish: the changed files' kinds, the tests, code style, CI and coverage, and the agents' `run_checks` and `wait_for_ci`. | `proof.py`, `proof_kinds.py`, `ledger.py`, `ci_commands.py`, `ci_checks.py` |
| `nights/` | Decided for you (`decisions.py`), Change and redo (`redo.py`), Not done this turn (`not_done.py`) - the parts of ☾ Away's package that were never the night. Its runner, rules, parked cards and clock went in 0.1.14; an older night's rows (`away_runs`, `parked`) stay as a record nothing reads. | `decisions.py`, `redo.py`, `not_done.py` |
| `todo/` | To-do: the tasks the user and the Orchestrator edit (nothing runs from it); stories and their notebook. | `backlog.py`, `stories.py`, `topics.py` |
| `memory/` | Memory and knowledge: the project's notes, an expert's knowledge, the map of the project's code and what was said in earlier turns. | `__init__.py`, `knowledge.py`, `code_map.py`, `earlier.py` |
| `teams/` | Roles, teams and recipes, and the work between agents: hand-offs, the shared board, discussions and each role's record. | `roles.py`, `team.py`, `recipes.py`, `recipe_run.py`, `handoff.py` |
| `extensions/` | What you add to the agents: your MCP servers, with KOLONİ as their client, and skills. | `mcp_client.py`, `skills.py`, `package_look.py` |
| `workspace/` | The project's files. The package itself confines file access to the project folder and the folders you open; each sub-agent works in its own copy outside the project, and its changes come back by a three-way merge. | `__init__.py`, `copies.py`, `changes.py`, `attachments.py`, `views.py` |
| `toolbox/` | The code behind the agents' tools: their schemas, the browser, the web, diagrams, and what an agent waits on. | `tools.py`, `browser.py`, `web.py`, `diagram.py` |
| `shapes/` | The API's request and answer shapes (pydantic), and `serialize`, which turns a row into JSON. | `schemas.py`, `serialize.py` |

## Frontend (`frontend/`)

React, Vite, React Flow (the canvas) and Zustand (the store, `src/state/store.ts`).
`src/api/generated.ts` holds the API's types, generated from the backend's schema by
`scripts/export_openapi.py`; after changing an API shape, run `npm run generate:api` in `frontend/`.

## How the page talks to the API

Every `/api` request carries the page key in the `X-KOLONI-Key` header (or `?key=` for event streams and
downloads). The page takes the key from the link KOLONİ prints, or swaps a one-time code for it, and keeps
it in the browser's local storage. A few doors need no key: the health check, Claude Code's status line, and
the one-time code exchange.

Events reach the page over server-sent events, per conversation.

## How a turn flows

1. The page posts a message to the conversation.
2. The server records it and starts a run as an asyncio task.
3. The Orchestrator (the Lead role) works with its tools and may open sub-agents, each in a working copy.
4. Anything that needs the user becomes a card; the run waits for the answer.
5. A finished sub-agent's changes are taken into the project, or put before the user on a card first.
6. Every step is recorded, and the canvas draws the turn from that record.

The same turn, step by step: where it waits for you, and how the page hears of each step.

[![A message's journey: Send, a REST POST, the server records the turn, the agent runner, a model step, a tool call, the permission check, a card in Ready for you where the run waits, the result, and events over the live stream (SSE) to the chat and the canvas](../diagrams/message-flow.svg)](../diagrams/message-flow.svg)

*A message's journey, from Send to the chat and the canvas. ([full size](../diagrams/message-flow.svg))*

## The data model

The database is SQLite, its tables in `app/db/models.py`. A project has chats; a chat has turns (runs);
a turn has agents, and an agent has messages, tool calls, file changes, commands and take-ins (merges).
Memory, knowledge and to-do tasks belong to a project; providers, roles, teams and recipes are
the same for every project. Working copies are folders, not rows.

[![The data model: project, chat, turn, agent, message, tool call, file change, command and merge; discussions; memory, knowledge, to-do tasks and the nights while you're away; providers, roles, teams and recipes](../diagrams/data-model.svg)](../diagrams/data-model.svg)

*The main tables, their keys and how they link. ([full size](../diagrams/data-model.svg))*

## Inside the agent runner

`app/agent/` holds `AgentRunner`, built from mixins, one per part. A turn picks its model by tier, then
loops: in step mode KOLONİ builds the history (compacting it when it is too long), asks the model, and
runs each tool call it asks for. A CLI in session or native mode keeps the loop itself. Limits, slots,
observing, recording and the rest work around every step.

[![Inside the agent runner: a turn starts, tiers pick the model, the loop runs context, compaction, the model step and the tool calls; tool calls go to files, commands, outside, spawn, discussions, questions and talk; limits, slots, observe, record, claims, memory, merge and away work around every step](../diagrams/runner.svg)](../diagrams/runner.svg)

*The agent runner's parts and how a step flows through them. ([full size](../diagrams/runner.svg))*
