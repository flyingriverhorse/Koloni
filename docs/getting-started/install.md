# Install

KOLONİ runs from its source folder. You install a few tools once, then build and start it. In a hurry? The
[Quick start](quick-start.md) has the same commands and goes on to a first piece of work.

## What you need

- **[Git](https://git-scm.com/downloads)**, on your `PATH`. KOLONİ uses it for every agent's branch.
- **[uv](https://docs.astral.sh/uv/)** and **Python 3.12, 3.13 or 3.14**. uv installs KOLONİ's Python packages.
- **[Node.js 24](https://nodejs.org/en/download)**, to build the page.
- **At least one model**, any of:
    - a CLI from the table below, installed and signed in **in your own terminal**. First steps can
      open that terminal for Claude Code and Codex; you sign in there yourself, and what KOLONİ uses counts against your plan with that vendor;
    - an API key: Anthropic's, or one of a service that speaks the OpenAI API;
    - a model server of your own that speaks the OpenAI API and supports tool calls, such as llama.cpp's `llama-server`
      started with `--jinja`. Others (Ollama, …) should work but are not tested.

| CLI | Command | Sign in |
|---|---|---|
| Claude Code | `claude` | `claude auth login` |
| Codex | `codex` | `codex login` |
| GitHub Copilot CLI | `copilot` | `gh auth login`, or a GitHub token, or a model server of your own |
| agy ([experimental](../models/setup-cli.md#experimental-clis)) | `agy` | agy's own sign-in |

### How well each system is tested

| System | State |
|---|---|
| Windows | Used and tested every day, with the real CLIs. |
| Linux | The automatic tests run on every pull request. A clean install and daily use are less tested, and the real CLIs are not measured there yet; desktop notifications (`notify-send`) are not yet tried on a real desktop. |
| macOS | The automatic tests run on GitHub's Macs. Not yet used on a real Mac. |
| Docker | The image was built and started. It is the least tested way to run KOLONİ. |

Agents can use [the programs on your computer](../tools/computer.md) on Windows, and on a Mac as Experimental.

## Install and start

Open a terminal where KOLONİ's folder should go, and run:

=== "Windows (PowerShell)"

    ```powershell
    git clone https://github.com/flyingriverhorse/Koloni.git
    cd Koloni
    uv venv .venv --python 3.12
    uv pip install --python .venv/Scripts/python.exe -r requirements-dev.lock
    uv pip install --python .venv/Scripts/python.exe --no-deps -e .
    npm --prefix frontend ci
    npm --prefix frontend run build
    .venv/Scripts/python.exe -m app.main
    ```

=== "macOS and Linux"

    ```bash
    git clone https://github.com/flyingriverhorse/Koloni.git
    cd Koloni
    uv venv .venv --python 3.12
    uv pip install --python .venv/bin/python -r requirements-dev.lock
    uv pip install --python .venv/bin/python --no-deps -e .
    npm --prefix frontend ci
    npm --prefix frontend run build
    .venv/bin/python -m app.main
    ```

The last line starts KOLONİ. Run it again, in the same folder, each time you want to start it. It prints one line, and
opens the page in your browser:

```
KOLONİ is open at http://127.0.0.1:8790/#key=…
```

- **The link has a key.** The page sends it with every request, so that a command an agent runs cannot approve cards or
  change your settings. The key stays the same: after a restart an open tab goes on, and so does a bookmark of
  `http://127.0.0.1:8790`.
- **Another browser** needs the link once. Copy it from the window, or in the browser where KOLONİ is open: Settings ›
  **Your data** › **Copy the link**. After that the plain address works there too.
- **A saved copy of the window's output** (a log file, `docker logs`) holds the link too: keep it private. **Make a new
  link**, beside **Copy the link**, ends the old one.
- **To stop**, press Ctrl+C in the window. A model server you started from the Models page and the agents' browsers stop
  with it.
- **No page to open?** Without the `npm … run build` step KOLONİ serves only its API.

### When Windows refuses npm { #windows-refuses-npm }

"Running scripts is disabled on this system": Windows' own PowerShell may refuse every script, and `npm` there is one. You
need not loosen that rule for your computer:

- Write `npm.cmd` instead of `npm`: `npm.cmd --prefix frontend ci`, then `npm.cmd --prefix frontend run build`.
- Run the update script with the rule off for that one run:
  `powershell -ExecutionPolicy Bypass -File scripts/update.ps1`

### Where your data goes

In `runtime/` inside KOLONİ's folder: the database, working copies, backups and logs. **API keys are stored there in plain
text**, so keep the folder private. To keep it elsewhere, set `KOLONI_RUNTIME_ROOT` before you start.

### Another port

KOLONİ uses port 8790. To use another one, for example for a second KOLONİ next to the first:

=== "Windows (PowerShell)"

    ```powershell
    $env:KOLONI_PORT = 8800; .venv/Scripts/python.exe -m app.main
    ```

=== "macOS and Linux"

    ```bash
    KOLONI_PORT=8800 .venv/bin/python -m app.main
    ```

Give each KOLONİ its own `KOLONI_RUNTIME_ROOT` too: two of them must not share a database.

Other settings from the shell, such as not opening the browser, are in
[Environment variables](../reference/environment.md). KOLONİ reads no `.env` file.

### This guide inside KOLONİ

KOLONİ can serve this guide at `http://127.0.0.1:8790/guide/`, offline and for the version you run. The **Learn more →**
links in its hints open it there. Build it once:

=== "Windows (PowerShell)"

    ```powershell
    uv pip install --python .venv/Scripts/python.exe -r pyproject.toml --extra docs
    .venv/Scripts/zensical build
    ```

=== "macOS and Linux"

    ```bash
    uv pip install --python .venv/bin/python -r pyproject.toml --extra docs
    .venv/bin/zensical build
    ```

From then on the update script rebuilds it.

## Update

Stop KOLONİ, run `./scripts/update.ps1` (Windows) or `./scripts/update.sh` in its folder, and start it again.
If Windows says that running scripts is disabled, [run it like this](#windows-refuses-npm).
[Backup and update](../backup-and-update.md#updating) says what the script does and when it refuses.

## Docker

The image holds the page, the API and the database in one container. It is for API keys and model servers: **no CLI is in
it**. Agents' commands run inside the container, as KOLONİ does.

```bash
docker build -t koloni .
docker run -it --name koloni -p 127.0.0.1:8790:8790 \
  -v koloni-data:/data \
  -v "$HOME/code/my-app:/projects/my-app" \
  koloni
```

- **Keep `127.0.0.1:` in `-p`.** Without it, the page is open to your network.
- **Never mount Docker's socket** into the container: whoever has the socket has full control of your computer.
- **The link** with the key is printed at the start; `docker logs koloni` shows it again, to anyone
  who can read that log. **Make a new link** in Settings › **Your data** ends an old one.
- **Your data** is in the `koloni-data` volume, with keys in plain text.
- **Your projects** are the folders you mount under `/projects`. Open one with **+** over the canvas.

??? note "A model server on your computer, another port, updating, and limits"

    - **A model server on your computer**: add `-e KOLONI_MODEL_BASE_URL=http://host.docker.internal:8080/v1`. On Linux,
      also add `--add-host=host.docker.internal:host-gateway`, and start the model server on the docker0 address (for
      example `--host 172.17.0.1`), never on `0.0.0.0`.
    - **Another port**: use the same number on both sides and in `KOLONI_PORT`:
      `-e KOLONI_PORT=8800 -p 127.0.0.1:8800:8800`.
    - **To update**: `git pull`, build the image again, remove the old container (`docker rm -f koloni`), and start a new
      one with the same `koloni-data` volume. The database is backed up and upgraded as KOLONİ starts.
    - **On Linux**, files KOLONİ writes in a mounted folder belong to uid 1000, the container's user.
    - **MCP servers** started with `npx` or `uvx` do not run in it: the image has no Node.js, `npx` or `uv`.
