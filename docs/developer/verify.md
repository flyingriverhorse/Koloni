# Tests and verify

## The full check

```powershell
cd frontend
npx playwright install chromium   # once
cd ..
./scripts/verify.ps1
```

`verify.ps1` stops at the first step that fails. In order:

1. `pytest -q -n auto` (in parallel);
2. `ruff check app tests scripts alembic`;
3. `scripts/check_file_size.py` (below);
4. `ty check app`;
5. `vulture`: code nothing calls, in `app/` and `scripts/` (below);
6. `pyrefly check`: a second type checker beside ty (below);
7. in `frontend/`: the generated-API-types check, oxlint, the type check, the complexity check, Vitest,
   the build, the guide's checks (below; skipped when Zensical is not installed), and the Playwright
   end-to-end tests.

`-BackendOnly` runs only the first six. On Linux and macOS, run the script with `pwsh`; on Linux,
install Playwright's browser with `--with-deps`.

The parallel test run can load a machine heavily. `PYTEST_XDIST_AUTO_NUM_WORKERS` sets how many processes
`-n auto` starts.

## Complexity

No function may be more complex than 12 (McCabe: 1 plus each branch, loop, case, catch, `?:`, `&&`,
`||` and `??`). Python's gate is ruff's C901 in the `ruff` step: a failure names the function and its
value (`is too complex (14 > 12)`). The frontend's is `npm run check:complexity`
(`frontend/scripts/complexity.mjs`), which fails when a function not in
`frontend/complexity-baseline.json` is over 12, or a baselined one went up; each line gives the file,
line, key (`file::Outer>name`) and value. Split the function; don't raise the limit.

Functions that were already over 12 when the gates came in are debt: a `# noqa: C901` on the `def` line
in Python, an entry in the baseline in the frontend. Both lists only shrink. When a function drops
under 12, delete its `noqa`; the frontend check says `you can lower or remove N baseline entries`, and
`npm run check:complexity -- --update` rewrites the baseline, lowering or dropping entries, never
adding one. Renaming a baselined function makes it look new: rename its key in the baseline by hand.

## File size

No source file may be longer than 1,500 lines. `scripts/check_file_size.py` reads the `.py`, `.ts` and
`.tsx` files under `app/`, `frontend/src/`, `scripts/` and `tests/` that git tracks or would track
(gitignored files and the generated `frontend/src/api/generated.ts` are skipped) and fails on a file over
the limit. Split it; don't raise the limit.

The files that were already over it when the check came in are listed in `scripts/file_size_allow.txt`,
each with its line count then (`10612 app/agent/__init__.py`). The list only shrinks: a listed file fails
when it grows past its count, and when it drops to 1,500 lines or under or is gone - take its line off. A
listed file that shrank is a note with its new count. `scripts/check_file_size.py --update` lowers each
count to its file's own and takes off the files at the limit or under, or gone, then checks; it never
raises a count nor adds a file. Moving or renaming a listed file makes it look new: change its path in the
list by hand.

## Dead code and a second type checker

These two are the maintainers' and CI's only: they are in neither `requirements-dev.lock` nor an install
or update of KOLONİ. Install them into your `.venv` once (the `lint` extra, locked against the dev lock):

```powershell
uv pip install -r requirements-lint.lock
```

Without them, `verify.ps1` stops at its `vulture` step with that line.

`vulture` fails on code nothing calls in `app/` and `scripts/`, where it is 80% sure or more
(`[tool.vulture]` in `pyproject.toml`; under 80 it is mostly FastAPI routes and pydantic fields it cannot
see used). Delete what it finds; a name it takes for dead wrongly goes in `ignore_names` there, with why.

`pyrefly check --min-severity warn` is a second type checker beside ty, on `app/` (`pyrefly.toml`): its
default checks but `invalid-annotation`, which the runner's mixins (`self: "AgentRunner"`) trip, and its
warnings fail it too. Fix what it finds. Where it is wrong, put `# pyrefly: ignore[<kind>]  # (why)` on the
line as its first comment - ruff then leaves the line's length alone; where `ruff format` would split the
line for the comment, a `# fmt: skip` on the statement keeps it. `pyrefly-baseline.json` holds, for now,
findings in files that other open branches change.

## End-to-end tests

The Playwright tests start their own KOLONİ and a scripted model server, never a real one. They run with
one worker.

- `KOLONI_E2E_PORT` sets the test KOLONİ's port (9480 by default).
- `FAKE_MODEL_PORT` sets the scripted model server's port (8081 by default); a stand-in llama server
  uses the next port. Two runs at once need model ports at least 2 apart.

## The guide's checks

```powershell
uv pip install -e ".[docs]"                       # Zensical, once
.venv/Scripts/python.exe scripts/check_docs.py    # --no-build: check runtime/site as it is
```

It builds the guide, then fails on a link to a missing page or `#anchor`, a link in `README.md`,
`SECURITY.md` or `CHANGELOG.md` to a missing file, a file a diagram's "From:" line names that is gone,
or a setting the guide's [Settings](../settings.md) and [Every setting](../reference/all-settings.md)
pages name that the app's Settings page does not show (exact text, ignoring case). CI runs it on each push,
and the Pages workflow before it publishes the guide.

### Refreshing the guide's pictures

The guide's screenshots in `docs/images/` and its short videos in `docs/videos/` are taken from the
real app by `frontend/e2e/guide-shots.spec.ts`, with the scripted model, in the light theme: pictures at
1280×800, videos at 1280×720. A video is Playwright's own WebM recording, with a JPEG poster beside
it; a page shows it with a `<video>` tag. The spec is skipped in an ordinary run. To take them again, build first, then from `frontend/`:

```powershell
npm run build
$env:KOLONI_SHOTS = '1'; $env:KOLONI_E2E_PORT = '9500'; $env:FAKE_MODEL_PORT = '9510'
npx playwright test e2e/guide-shots.spec.ts --workers=1
```

A picture or video whose text names a folder of your home fails its test, so neither shows your own
paths. Look at each one before you commit it. `source-control.png` is not among them: it is the `look-page.png` that
`e2e/k-source-control.spec.ts` leaves in the system's temp folder (`koloni-docs/scm-shots`).

The landing page's still pictures, its cards and its share card are taken from its own live scene by
`node scripts/brand/stills.mjs`; `pages/README.md` says which file is what. The part of three.js the scene is drawn with
is bundled by `scripts/brand/three.mjs`, whose first lines say how.

In a page, a video's `src` is written from the page's own file (`../videos/ready.webm` in
`docs/use/ready.md`) and its `poster` from the built page, one folder deeper
(`../../videos/ready.jpg`): Zensical rewrites the first and not the second.

## Tests against real things

Tests marked `live` are left out of `verify`, and run only where `KOLONI_LIVE=1` is set too - a `-m`
on the command line replaces the default that leaves them out, so without the variable a live test is
skipped ("set KOLONI_LIVE=1 to run it"):

```powershell
$env:KOLONI_LIVE = "1"
.venv/Scripts/python.exe -m pytest tests/test_live.py -m live
Remove-Item Env:KOLONI_LIVE
```

It needs a model server on port 8080 and, for its CLI tests, signed-in `claude` and `codex`.

So are tests marked `rehearsal`: `pytest tests/test_upgrade_rehearsal.py -m rehearsal` starts two apps and e2e's
stand-in model (`node`) to rehearse an upgrade of this checkout to itself. Before a release PR,
`.venv/Scripts/python.exe scripts/upgrade_rehearsal.py` rehearses the upgrade from the last release (`--from <tag>`
from another; `--keep` keeps its logs and data).

## CI

Each push and pull request to `main` runs the same checks once, on Ubuntu with Python 3.12
(`.github/workflows/pr-check.yml`): pytest, ruff, the file size check, ty, vulture and Pyrefly, the API types, the
frontend's lint, typecheck, complexity, unit tests and build, and the guide's checks. A change to the guide or the
plans alone runs only the guide's checks, or nothing.

End-to-end tests, the backend on Windows and on Python 3.13 and 3.14, and the upgrade rehearsal run in `heavy.yml`, on each
pull request to `main` beside PR Check, by hand from the Actions tab, or weekly once the repository
variable `HEAVY_WEEKLY` is `true`; the Docker image only by hand. `full.yml` runs both on a branch with
no pull request (`gh workflow run full.yml --ref <branch>`). The repository is public, so GitHub's
standard runners cost nothing; `.github/CI.md` has the table and the reasons.
