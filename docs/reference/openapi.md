# HTTP API

KOLONİ's page talks to KOLONİ through an HTTP API under `/api`, on `127.0.0.1`. The API is made for the
page; it is not a public interface and may change between versions.

## The page key

Every `/api` request must carry the page key, in the `X-KOLONI-Key` header (or `?key=` for event streams
and downloads). Without it the answer is 401: "open KOLONİ from the link in its window". The key is in the
link KOLONİ prints at the start, after `#key=`.

A few doors need no key:

- `GET /api/health`;
- `POST /api/limits/claude-session`: Claude Code's status line;
- `POST /api/open`: swapping the one-time code for the key;
- the frames that show files and views.

## Where a request comes from

The page says where each request that changes something comes from, in its `Origin` header. Nearly
every request that changes something needs the page's own origin (403, "origin not allowed",
otherwise): answering a card, raising a chat's level or choosing its model, a file for the next message,
adding or changing a provider, a role or a project, the app's settings and categories. A request
with no `Origin` (a script, a command an agent runs) may still start a chat (never send a message: that
needs the page at every level), rename or narrow a chat, stop things, and a few more - the list is
[What a request from elsewhere may still do](../security/model.md#what-a-request-from-elsewhere-may-still-do).

A message, `POST /api/conversations/{id}/messages`, with no `Origin` is never taken as yours: a chat refuses it
(403). While such a message's work waits or runs, or a plan it
wrote waits or its work runs, raising that chat's level is refused (409).

The page sends a message with `shown_level`, the level its box showed as Send was pressed (`full_auto` or
`full_access`, 0.2.1): a chat above it refuses the message (409, nothing written), and says both levels. `auto_edit`,
gone in 0.2.1, is refused by name (422: "Auto-edit is gone in 0.2.1 - a chat is at Full auto or Full access now"), wherever a
level is sent - a chat's `permission_mode`, Settings' `new_chat_mode` too. A message may carry `candidates` (`{kind: "candidates" | "evolve", most: 2-5 | null}`, the
app's own page only: [Candidates from the chat](../use/candidates.md)). A plan approved
(`POST /api/runs/{id}/plan/approve`) and a message sent again (`POST /api/runs/{id}/send`) take it too. Left out, nothing is checked, as before.

## The schema

KOLONİ does not serve API docs or its OpenAPI schema. To get the schema, run, from KOLONİ's folder:

```powershell
.venv/Scripts/python.exe scripts/export_openapi.py openapi.json
```

It builds the app with a temporary data folder and writes its OpenAPI description. The page's own types
(`frontend/src/api/generated.ts`) are generated from it with `npm run generate:api` in `frontend/`.
