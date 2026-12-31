# Architecture

KOLONİ is one Python process. It serves a React page and an HTTP API on `127.0.0.1`, keeps its data in SQLite, and runs
agents as asyncio tasks. Helpers run beside it, each a process of its own: the CLIs, your MCP servers, the agents' browser,
the speech models, and on Windows and a Mac the program that uses your computer.

[![System map: the browser page, KOLONİ's process with its API, agent runner and database, the helper processes for speech and for your computer, the CLIs, and what they reach](../diagrams/system-map.svg)](../diagrams/system-map.svg)

*What runs where. ([full size](../diagrams/system-map.svg); [how the diagrams are
edited](../diagrams/README.md))*

## Where to start reading

| You want to change | Start at |
|---|---|
| What an agent may do, or a new tool | `app/toolbox/tools.py` (what the model is offered), `app/agent/loop_mixin.py` (where a call is run) |
| What an agent is told | `app/told/`, whose docstring says which file is read when |
| How a command is held | `app/shell/command_facts.py`, `app/agent/risk_judge_mixin.py` |
| A CLI | `app/llm/model_native.py`, `app/llm/model_session.py`, `app/llm/cli_surface.py` |
| Something on the page | `frontend/src/App.tsx`, then the folder of that page ([below](#frontend-frontend)) |
| What the page and the server say to each other | `app/shapes/`, then `npm run generate:api` |
| What is saved | `app/db/models.py`, and a new migration in `alembic/versions/` |

The tests are in `tests/` (Python), beside each file in `frontend/src/` (`*.test.tsx`), and in `frontend/e2e/`
(Playwright).

## How an answer flows { #how-a-turn-flows }

1. The page posts a message to the chat.
2. The server records it and starts a run, the Orchestrator's answer, as an asyncio task.
3. The Orchestrator (the role `Lead` in the code) works with its tools and may open sub-agents, each on a git branch of
   its own. Its answer can end while they work.
4. A step out of the ordinary goes to Full auto's judge. What needs you becomes a card. An agent asking for a secret
   works on where it can.
5. A sub-agent's finished work waits until the Orchestrator's `take_in` or your **Put it in** takes it in. Its report wakes a
   new answer if the one that opened it has ended. So does the end of GitHub's checks that KOLONİ was asked to watch.
6. Every step is recorded, and the page draws the chat and the canvas from that record.

[![A message's journey: Send, a POST, the server records the message, the agent runner, a model step, a tool call, KOLONİ's limits and Full auto's judge, a card for you, the result, and events over the live stream to the chat and the canvas](../diagrams/message-flow.svg)](../diagrams/message-flow.svg)

*A message's journey, from Send to the chat and the canvas. ([full size](../diagrams/message-flow.svg))*

## Backend (`app/`)

At the root of `app/`:

- `main.py` builds the app: it applies a waiting restore, backs up and migrates the database, marks work that was cut
  off, seeds the built-in roles and sets the page key.
- `config.py` holds the settings, `events.py` the bus behind the page's live updates, `backup.py` the export and restore.
- `levels.py` holds the two permission levels. `listening.py` and `stops.py` are small helpers of the server's loop and of
  cancelling.

| Package | What it is for | Start with |
|---|---|---|
| `api/` | The HTTP routes, all under `/api` | one file a subject |
| `shapes/` | The API's request and answer shapes | `schemas.py`, `serialize.py` |
| `db/` | The tables | `models.py`, `session.py` |
| `agent/` | The agent runner ([below](#inside-the-agent-runner)) | `__init__.py`, whose docstring lists the parts |
| `told/` | The standing instructions the agents are given, by who reads them | `__init__.py`, whose docstring gives the order |
| `llm/` | Models and CLIs: the clients, the CLI drivers, which provider runs a role, what a plan has left | `providers.py`, `model_client.py`, `model_native.py`, `model_session.py`, `mcp_bridge.py` |
| `toolbox/` | The code behind the agents' tools: their schemas, the browser, the web, diagrams | `tools.py`, `browser.py`, `web.py` |
| `shell/` | How a command's line is read, the few limits kept in code, running it | `command_facts.py`, `own_data.py`, `command_runner.py` |
| `executors/` | Starting a command on this computer | `host.py` |
| `judge/` | Full auto's judge, the push question, the scan for text that gives orders, hiding of keys | `risk_judge.py`, `push_ask.py`, `injection.py`, `masking.py` |
| `checked/` | What agents ran and wrote, and what `gh` says of GitHub's checks | `ledger.py`, `ci_checks.py` |
| `git/` | Running git: branches, worktrees, merges, your own commits and pushes | `copies.py`, `merge.py`, `remote.py` |
| `workspace/` | The project's files; access is confined to the folders you open | `__init__.py`, `copies.py` |
| `memory/` | Project memory, Knowledge, the map of the code | `__init__.py`, `knowledge.py` |
| `teams/` | Roles, and the work between agents: hand-offs, discussions, the ways of a Best way | `roles.py`, `handoff.py` |
| `todo/` | To-do: stories and tasks | `backlog.py`, `stories.py` |
| `nights/` | Decided for you | `decisions.py` |
| `extensions/` | Your MCP servers and skills | `mcp_client.py`, `skills.py` |
| `voice/` | Talk: the models' files, and the process they run in | `engine.py` (KOLONİ's side), `worker.py` (the process) |
| `computer/` | Your computer's programs (Windows, macOS) | `client.py` (KOLONİ's side), `worker.py` (the process) |

## Frontend (`frontend/`)

React, Vite, React Flow for the canvas, and Zustand for the store. In `frontend/src/`:

| Folder | What it holds |
|---|---|
| `App.tsx`, `shell/` | The frame: the top bar, the rail, the chat list, Settings, Backup |
| `state/` | The store (`store.ts`), and how a live event changes it (`applyEvent.ts`) |
| `api/` | The client (`client.ts`), live events (`sse.ts`), the generated types |
| `chat/`, `canvas/`, `inspector/`, `topics/`, `discussion/` | A chat: its messages, its picture, an agent's details |
| `agents/`, `models/`, `tools/`, `memory/`, `knowledge/`, `backlog/`, `ready/`, `usage/` | One page each (`backlog/` is To-do, `ready/` is Work) |
| `changes/`, `git/`, `views/`, `commands/`, `claims/`, `notes/`, `board/` | Diffs and merge cards, Source Control, file views, command rows, who holds which file, notes, what waits |
| `voice/` | Talk, dictation, reading aloud |
| `theme/` | The styles, light and dark |

`src/api/generated.ts` is generated from the backend's schema: after a change of an API shape run `npm run generate:api`
in `frontend/`.

## How the page talks to the API

Every `/api` request but [a few](../reference/openapi.md#the-page-key) must carry the page key in the `X-KOLONI-Key` header. The page takes the key from the link KOLONİ
prints, or swaps a one-time code for it. Live updates reach the page as server-sent events, per chat. See [HTTP
API](../reference/openapi.md).

## The data model

The tables are in `app/db/models.py` and the files beside it. A project has chats, a chat has answers (`runs`), an answer
has agents, and an agent has messages, tool calls, file changes, commands and take-ins (`merges`). Memory, knowledge and
To-do tasks belong to a project. Providers and roles are the same for every project. Working copies are folders, not rows.

[![The data model: project, chat, answer (run), agent, and what an agent leaves; watched GitHub checks; discussions; memory, knowledge and to-do; providers and roles](../diagrams/data-model.svg)](../diagrams/data-model.svg)

*The main tables and how they link. ([full size](../diagrams/data-model.svg))*

## Inside the agent runner

`AgentRunner` in `app/agent/` is built from mixins, one a subject; the package's docstring lists them. An answer starts and
a model is picked for the agent. Then it loops. With an API model KOLONİ builds the history (shortened when it is too
long), asks the model, and runs each tool call. A CLI in session or native mode keeps the loop itself.

[![Inside the agent runner: an answer starts, a model is picked, the loop of history, model step and tool calls; what a tool call passes through; and where the calls go](../diagrams/runner.svg)](../diagrams/runner.svg)

*The agent runner's parts and how a step goes through them. ([full size](../diagrams/runner.svg))*
