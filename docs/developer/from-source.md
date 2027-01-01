# Run from source

To change KOLONİ's code, run it from its source folder: [Install](../getting-started/install.md#install-and-start) sets
that up. A KOLONİ [installed in two lines](../getting-started/install.md#in-two-lines) has no source folder to work in.

## Live reload for the page

On Windows, in KOLONİ's folder:

```powershell
./scripts/dev.ps1
```

It starts the backend and Vite's dev server on port 5173. Open the link the backend prints, **with the port changed to
5173**. A change in `frontend/src/` shows at once. After a change in `app/`, stop the script and start it again; stopping
it stops the backend too.

On Linux and macOS, do the same in two terminals:

```bash
KOLONI_DEV=1 KOLONI_OPEN_BROWSER=0 .venv/bin/python -m app.main
cd frontend && npm run dev
```

`KOLONI_DEV=1` lets the backend take the page on port 5173. Vite sends `/api` to `127.0.0.1:8790`, so leave the backend on
its default port.

!!! tip "Your own KOLONİ uses the same port and data"
    Stop it first. To keep its data apart, set `KOLONI_RUNTIME_ROOT` to an empty folder before you start.

## After changing an API shape

```powershell
cd frontend
npm run generate:api
```

This writes `frontend/src/api/generated.ts` from the backend's schema. The checks fail while the committed file is stale.

## Build this guide

```powershell
uv pip install -e ".[docs]"   # once
zensical serve                # watch it at http://127.0.0.1:8000
```

`zensical build` writes the site to `runtime/site`. [The guide's checks](verify.md#the-guides-checks) find broken links. On
each push to `main` that changes the guide, `.github/workflows/docs.yml` can publish it to GitHub Pages; `.github/CI.md`
has the setup.
