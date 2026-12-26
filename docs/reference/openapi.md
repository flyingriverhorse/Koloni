# HTTP API

KOLONİ's page talks to KOLONİ through an HTTP API under `/api`, on `127.0.0.1`. It is made for the page. It is not a public
interface and may change with any version.

## The page key

Every `/api` request must carry the page key in the `X-KOLONI-Key` header, or as `?key=` for event streams and downloads.
Without it the answer is 401: "open KOLONİ from the link in its window". The key is in the link KOLONİ prints at the start,
after `#key=`, and stays the same until the user makes a new link (`POST /api/open/new`, from KOLONİ's own page only).

These need no key: `GET /api/health`, `POST /api/limits/claude-session` (Claude Code's status line), `POST /api/open` (swaps
the one-time code for the key), and the frames that show files and views.

## Where a request comes from

The page names itself in each request's `Origin` header. Nearly every request that changes something needs that; without it
the answer is 403, "origin not allowed". A script of yours may still read, start a chat, narrow or rename one, and stop
things. It cannot send a message. The list is [What a request from elsewhere may still
do](../security/model.md#what-a-request-from-elsewhere-may-still-do).

A message carries `shown_level`, the level the page showed as Send was pressed: `full_auto` or `full_access`. If the chat is
above it, the answer is 409 and nothing is written.

## The schema

KOLONİ does not serve API docs. To write the OpenAPI schema to a file, from KOLONİ's folder:

```powershell
.venv/Scripts/python.exe scripts/export_openapi.py openapi.json
```

It uses a temporary data folder. On Linux and macOS the program is `.venv/bin/python`.
