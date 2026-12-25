# Tests and verify

Test what you changed on your computer; GitHub runs everything on your pull request.

## Test what you changed

One test file at a time, from KOLONİ's folder. On Linux and macOS the program is `.venv/bin/python`.

| You changed | Run |
|---|---|
| Python in `app/` | `.venv/Scripts/python.exe -m pytest -q tests/test_<subject>.py` |
| Any Python | `ruff check` and `ruff format` on the changed files, and `ty check app` (each as `.venv/Scripts/python.exe -m …`) |
| The page | in `frontend/`: `npm test -- src/chat/ChatPanel.test.tsx`, `npm run typecheck`, `npm run lint` |
| An API shape | in `frontend/`: `npm run generate:api` |
| The guide | `.venv/Scripts/python.exe scripts/check_docs.py` ([below](#the-guides-checks)) |

Windows, Linux and macOS all run the tests, so do not wait for a fixed time, do not rely on the order of two records made
at once, and guard what only one system has with `sys.platform`.

## The full check

```powershell
cd frontend
npx playwright install chromium   # once; on Linux with --with-deps
cd ..
./scripts/verify.ps1              # on Linux and macOS with pwsh
```

You need it only when you want everything on your own computer. It stops at the first step that fails: pytest, ruff, the
file size check, ty, vulture, pyrefly; then in `frontend/` the API types, oxlint, the type check, complexity, Vitest, the
build, the guide's checks and the Playwright tests. `-BackendOnly` runs the Python steps alone.

!!! warning "It loads the computer heavily"
    `PYTEST_XDIST_AUTO_NUM_WORKERS` sets how many test processes run at once. Set it low if you work beside it.

## On GitHub

A pull request to `main` runs these side by side:

| Workflow | What it runs |
|---|---|
| **PR Check** | On Linux, Python 3.12: pytest, ruff (the format too), file size, ty, vulture, pyrefly, the API types, and the page's lint, format, type check, complexity, unit tests and build |
| **Heavy** | The Playwright tests, the backend on Windows and on Python 3.13 and 3.14, and the rehearsal of an upgrade |
| **macOS** | The backend on a Mac. A failure there does not hold the merge |
| **The guide's checks** | Alone, where only the guide changed |

To try a branch without a pull request: `gh workflow run full.yml --ref <branch>`. It runs the first three.
`.github/CI.md` has the whole table and the reasons.

## Complexity

No function may be more complex than 12: 1 plus each branch, loop, case, catch, `?:`, `&&`, `||` and `??`. Ruff checks
Python (C901), `npm run check:complexity` the page. **Split the function; don't raise the limit.**

Functions that were over 12 before the check came are debt: a `# noqa: C901` in Python, an entry in
`frontend/complexity-baseline.json` for the page. Both lists only shrink. When a function drops under 12, delete its `noqa`,
or run `npm run check:complexity -- --update`. If you rename a function in the baseline, rename its key too.

## File size

No source file may be longer than 1,500 lines (`scripts/check_file_size.py`). **Split it; don't raise the limit.** Files that
were longer before the check came are in `scripts/file_size_allow.txt` with their line count, and may not grow past it. When
one shrinks, run the script with `--update`. If you move a listed file, change its path there by hand.

## Dead code and a second type checker

vulture and pyrefly are not part of KOLONİ's install. Install them once:

```powershell
uv pip install -r requirements-lint.lock
```

- **vulture** fails on code nothing calls. Delete what it finds. A name it takes for dead wrongly goes in `ignore_names` in
  `pyproject.toml`, with why.
- **pyrefly** is a second type checker beside ty (`pyrefly.toml`). Where it is wrong, put `# pyrefly: ignore[<kind>]  # (why)`
  on the line, as its first comment.

## End-to-end tests

The Playwright tests in `frontend/e2e/` start a KOLONİ of their own and a scripted model server, never a real model. They run
with one worker: `npx playwright test e2e/02-commands.spec.ts`, from `frontend/`, after `npm run build`.

`KOLONI_E2E_PORT` (9480) is the test KOLONİ's port, `FAKE_MODEL_PORT` (8081) the model server's; a second stand-in uses the
port after it. Two runs at once need model ports at least 2 apart.

## The guide's checks

```powershell
uv pip install -e ".[docs]"                       # Zensical, once
.venv/Scripts/python.exe scripts/check_docs.py    # --no-build: check runtime/site as it is
```

It builds the guide, writes `docs/changelog.md` from `CHANGELOG.md`, and fails on:

- a link to a page, a `#anchor` or a file that is not there;
- a diagram whose "From:" line names a file that is gone;
- a setting in [Settings](../settings.md) or [Every setting](../reference/all-settings.md) that the app does not show.

### Refreshing the guide's pictures

`frontend/e2e/guide-shots.spec.ts` takes the pictures in `docs/images/` and the videos in `docs/videos/` from the real app,
with the scripted model, in the light theme, in a small shop whose files and answers are in `frontend/e2e/guide-shop.mjs`.
From `frontend/`:

```powershell
npm run build
$env:KOLONI_SHOTS = '1'; $env:KOLONI_E2E_PORT = '9500'; $env:FAKE_MODEL_PORT = '9510'
$env:FAKE_MODEL_NAME = 'qwen3-coder'   # the model's name in the pictures
npx playwright test e2e/guide-shots.spec.ts --workers=1
```

Run the whole file for the pictures you commit: Chats and Usage show what the pictures before them left. While you work on
one, `-g "the main screen"` takes it alone. Look at each one before you commit it. A picture whose text names a folder of
your home fails its test. Take them on Windows: the group Computer is not on Linux, and the guide shows Windows' own. `claude` and `codex`
are stand-ins in this run; your own are not started.

??? note "Pictures taken elsewhere, and how a page shows a video"

    - `banner.png` is drawn by `scripts/brand/banner.py`.
    - The landing page's still pictures, its cards and its share card are taken from its own live scene by
      `node scripts/brand/stills.mjs`; `pages/README.md` says which file is what. The part of three.js the scene is drawn
      with is bundled by `scripts/brand/three.mjs`, whose first lines say how.
    - A video is a `<video>` tag. Its `src` is written from the page's own file (`../videos/ready.webm`), its `poster` from
      the built page, one folder deeper (`../../videos/ready.jpg`): Zensical rewrites the first and not the second.

## Tests against real things

Tests marked `live` use a real model server on port 8080 and signed-in `claude` and `codex`. They run only when you ask:

```powershell
$env:KOLONI_LIVE = "1"
.venv/Scripts/python.exe -m pytest tests/test_live.py -m live
Remove-Item Env:KOLONI_LIVE
```

`pytest tests/test_upgrade_rehearsal.py -m rehearsal` rehearses an upgrade of this checkout to itself, with two apps and a
stand-in model. Before a release, `scripts/upgrade_rehearsal.py` rehearses the upgrade from the last release (`--from <tag>`
from another, `--keep` keeps its logs and data).

## What a model does with plain sentences

After a change of the Orchestrator's instructions, and before a release, `scripts/measure_scenarios.py` sends thirteen
plain requests, in English and Turkish, to a real model through a KOLONİ it starts for each, in a small project of its own.
It writes down what happened: whether the project's tests pass, the files changed, the agents opened (those
the CLI opened inside itself apart), the KOLONİ tools called, what was kept in memory, what waits for you, the time and
the tokens. Your own KOLONİ is not touched. It uses your
CLI's plan, so run it on a cheap model:

```powershell
.venv/Scripts/python.exe scripts/measure_scenarios.py --provider claude_cli --model haiku --out runtime/scenarios/before.json
# a later run, only what changed since
.venv/Scripts/python.exe scripts/measure_scenarios.py --provider claude_cli --model haiku --out runtime/scenarios/now.json --against runtime/scenarios/before.json
```

Keep these files under `runtime/`, which git ignores: they can hold paths with your account's name.

`--only bug,second-chat` runs those two. It is not a gate: there is no score, and "expected" is there for you to compare.
A model does not do the same thing twice, so run a changed line again before you believe it.
