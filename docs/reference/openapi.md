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

The page says where each request that changes something comes from, in its `Origin` header. What only
you may do - answer a card, raise a chat's level, change the settings that guard agents - needs the
page's own origin (403, "origin not allowed", otherwise).

A message, `POST /api/conversations/{id}/messages`, with no `Origin` (a script, a command an agent runs)
is taken only by a chat at **Ask before changes**, never as yours; a chat at Auto-edit files or Full auto
refuses it (403). A file for the next message, `POST /api/conversations/{id}/attachments`, needs the
page's origin at every level. While such a message's turn waits or works, raising that chat's level is refused (409). See
[Security model](../security/model.md#the-page-key).

## The schema

KOLONİ does not serve API docs or its OpenAPI schema. To get the schema, run, from KOLONİ's folder:

```powershell
.venv/Scripts/python.exe scripts/export_openapi.py openapi.json
```

It builds the app with a temporary data folder and writes its OpenAPI description. The page's own types
(`frontend/src/api/generated.ts`) are generated from it with `npm run generate:api` in `frontend/`.
