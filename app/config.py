"""The server's settings: read from the environment once, at the start, by `load_settings`.
`REPO_ROOT` is the checkout the app runs from, or where an installed one has the same files;
`RUNTIME` is where it keeps its data unless told otherwise; `LOCAL_SERVER` is where llama.cpp's
llama-server is looked for before the Models page sets another."""

import hashlib
import os
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit


def root_of(code: Path, prefix: str) -> Path:
    """The folder that holds alembic/, frontend/dist and the rest: the checkout `code` (the folder
    `app` is in), or, where that is an environment's site-packages, the environment itself
    (`prefix`): the wheel puts them there (scripts/hatch_build.py). It is KOLONİ's own code either
    way, its environment with it.
    shortcut: an environment of its own only (`uv tool install`, a venv): `pip install --user` puts
    them elsewhere and KOLONİ does not start; look there too if it is ever put on PyPI."""
    return Path(prefix).resolve() if code.name == "site-packages" else code


def user_data() -> Path:
    """The folder programs keep a user's data in."""
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def runtime_of(code: Path) -> Path:
    """Where KOLONİ keeps its data unless KOLONI_RUNTIME_ROOT says: `runtime` in the checkout; for
    an installed one a folder of the user's own, which no update or uninstall touches."""
    installed = code.name == "site-packages"
    return user_data() / "KOLONI" / "runtime" if installed else code / "runtime"


_CODE = Path(__file__).resolve().parent.parent
REPO_ROOT = root_of(_CODE, sys.prefix)
RUNTIME = runtime_of(_CODE)
INSTALLED = REPO_ROOT != _CODE
# The one folder of its own that KOLONİ opens as a project, for its e2e: a checkout's alone.
E2E_PROJECT = None if INSTALLED else REPO_ROOT / "runtime" / "e2e" / "project"
# The user's own catalogue of models: in the checkout, or in an installed one's data folder.
OWN_CATALOGUE = "catalog.local.json"


def make_runtime(runtime: Path) -> None:
    """Makes an installed KOLONİ's data folder, the user's alone to open (it holds the providers'
    keys). One the user named, or a checkout's, is theirs as it is. Windows' lies in a folder that
    is the user's alone already."""
    if INSTALLED and runtime == RUNTIME and os.name == "posix":
        runtime.parent.mkdir(parents=True, exist_ok=True)
        runtime.mkdir(mode=0o700, exist_ok=True)


# llama.cpp's llama-server: the one on PATH, else only its name - the Models page asks for
# its full path - until another is set there (or by KOLONI_LOCAL_SERVER).
LOCAL_SERVER = Path(shutil.which("llama-server") or "llama-server")


@dataclass(frozen=True)
class Settings:
    """The settings of one start of the server, as `load_settings` reads them.
    Frozen: none changes while the server runs. `allowed_origins` are the app's own addresses
    on `port` (`127.0.0.1` and `localhost`), and Vite's dev page on 5173 too where KOLONI_DEV=1.
    Among the fields with a default are the flags tests turn off (`detect_cli`,
    `catalogue_refresh`) and the stand-ins tests give (`local_server`, `nvidia_smi`)."""

    port: int
    runtime_root: Path
    # Where the MCP servers this KOLONİ starts stand: `mcp_base`'s folder for its
    # runtime; tests give one of their own (KOLONI_MCP_HOME). No default: never ".".
    mcp_home: Path
    db_path: Path
    model_base_url: str
    model_id: str | None
    model_api_key: str | None
    allowed_origins: tuple[str, ...]
    context_char_budget: int
    model_stall_seconds: float
    model_first_token_seconds: float
    frontend_dist: Path
    # The address it listens on: this machine only. The Docker image alone says 0.0.0.0
    # (KOLONI_HOST), its port published as 127.0.0.1:N:N - the container's own address.
    host: str = "127.0.0.1"
    # Offer the CLIs found on PATH (all but Copilot) as providers on the first start.
    detect_cli: bool = True
    # At the start, download the catalogue again where it is older than a week, unless the
    # user turned that off (`models_dev.refresh`). Off in tests: they reach no network.
    catalogue_refresh: bool = True
    # How long a search pattern may run before it is given up (app.workspace).
    search_seconds: float = 20.0
    # The page's key where KOLONI_PAGE_KEY gives one; None: the kept one (`app.page_key`).
    page_key: str | None = field(default=None, repr=False)
    # The model server the Models page starts, and what reads the graphics card;
    # tests give stand-ins.
    local_server: Path = LOCAL_SERVER
    nvidia_smi: str = "nvidia-smi"
    # The built user guide, served at /guide/: where zensical.toml's site_dir puts it, in the
    # checkout - not under KOLONI_RUNTIME_ROOT, which `zensical build` does not read.
    guide_site: Path = REPO_ROOT / "runtime" / "site"


THIS_MACHINE = ("localhost", "127.0.0.1", "::1")


def is_local(base_url: str | None) -> bool:
    """Whether an address names this machine: a model server here costs nothing to use.
    False for no address, or one that cannot be read; `THIS_MACHINE` are the host names."""
    try:
        return urlsplit(base_url or "").hostname in THIS_MACHINE
    except ValueError:
        return False


def mcp_base() -> Path:
    """KOLONİ's folder for the MCP servers it starts, in the user's own cache. npm, npx and uv
    look for their settings and packages in the folders above where they start, and none of
    those can be a project: on Windows AppData/Local holds the browsers' profiles, so it and
    every folder above it are kept out (`workspace._kept_out`), and the folder's parent is one
    of KOLONİ's own places, which no file tool opens.
    shortcut: off Windows, ~/.cache or ~/Library/Caches holds no place KOLONİ never opens,
    so it could be listed as a project; make it such a place if KOLONİ is run there."""
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/AppData/Local")
        return Path(local) / "KOLONI" / "mcp"
    if sys.platform == "darwin":
        return Path(os.path.expanduser("~/Library/Caches")) / "KOLONI" / "mcp"
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return Path(cache) / "KOLONI" / "mcp"


def drop_uvs_home() -> None:
    """Takes the PYTHONHOME that uv's python.exe set for this process's own Python (Windows) out of
    what its children get: any other Python fails at once with it. One the user set stays. Each
    process of KOLONİ's that starts others calls it: its own launcher set it anew."""
    uvs = os.environ.get("UV_INTERNAL__PYTHONHOME")  # (its mark, beside the one it set)
    if uvs and uvs == os.environ.get("PYTHONHOME"):
        del os.environ["PYTHONHOME"], os.environ["UV_INTERNAL__PYTHONHOME"]


def drop_own_venv() -> None:
    """Takes a VIRTUAL_ENV that is KOLONİ's own (started from its activated `.venv`, or by `uv
    run`) out of what its children get: to an agent's `uv pip install` in a project it says that
    KOLONİ's own packages are the ones to change. Any other stays."""
    if Path(os.environ.get("VIRTUAL_ENV") or os.sep).is_relative_to(REPO_ROOT):
        del os.environ["VIRTUAL_ENV"]


def load_settings(env: Mapping[str, str] | None = None, repo_root: Path | None = None) -> Settings:
    """The `Settings` of this start, from `env` (the process environment unless given) and the
    checkout at `repo_root` (`REPO_ROOT` unless given).
    Every variable is optional; the ones read are KOLONI_RUNTIME_ROOT (default: `RUNTIME`, or
    `runtime` in the `repo_root` given), KOLONI_PORT (8790), KOLONI_PAGE_KEY,
    KOLONI_MODEL_BASE_URL, KOLONI_MODEL_ID, KOLONI_MODEL_API_KEY, KOLONI_DEV (`1`: Vite's
    origins are allowed too), KOLONI_CONTEXT_CHARS
    (240000), KOLONI_MODEL_STALL_SECONDS (120), KOLONI_MODEL_FIRST_TOKEN_SECONDS (900),
    KOLONI_HOST (127.0.0.1), KOLONI_DETECT_CLI and KOLONI_CATALOGUE_REFRESH (those two: `0`
    turns it off), KOLONI_SEARCH_SECONDS (20),
    KOLONI_LOCAL_SERVER, KOLONI_NVIDIA_SMI and KOLONI_MCP_HOME (default: a folder of
    `mcp_base()` for each runtime folder). A value that is not a number in the numeric ones
    raises ValueError, but for KOLONI_SEARCH_SECONDS, which falls back to its default
    (`_seconds`). When `env` is the process environment, KOLONI_PAGE_KEY is read once and taken
    out of it: no agent's process inherits it. Nor uv's PYTHONHOME (`drop_uvs_home`), nor
    KOLONİ's own VIRTUAL_ENV (`drop_own_venv`)."""
    env = os.environ if env is None else env
    root = repo_root or REPO_ROOT
    runtime = Path(env.get("KOLONI_RUNTIME_ROOT") or (root / "runtime" if repo_root else RUNTIME))
    port = int(env.get("KOLONI_PORT") or 8790)
    page_key = env.get("KOLONI_PAGE_KEY") or None
    if env is os.environ:
        # Read once and taken out: no agent's process inherits it.
        os.environ.pop("KOLONI_PAGE_KEY", None)
        drop_uvs_home()
        drop_own_venv()
    return Settings(
        port=port,
        runtime_root=runtime,
        db_path=runtime / "data" / "koloni.db",
        model_base_url=(env.get("KOLONI_MODEL_BASE_URL") or "http://127.0.0.1:8080/v1").rstrip("/"),
        model_id=env.get("KOLONI_MODEL_ID") or None,
        model_api_key=env.get("KOLONI_MODEL_API_KEY") or None,
        allowed_origins=(
            f"http://127.0.0.1:{port}",
            f"http://localhost:{port}",
            # Vite's dev page (scripts/dev.ps1) only then: an agent's Vite page is on 5173 too.
            *(
                ("http://127.0.0.1:5173", "http://localhost:5173")
                if env.get("KOLONI_DEV") == "1"
                else ()
            ),
        ),
        context_char_budget=int(env.get("KOLONI_CONTEXT_CHARS") or 240_000),
        model_stall_seconds=float(env.get("KOLONI_MODEL_STALL_SECONDS") or 120),
        model_first_token_seconds=float(env.get("KOLONI_MODEL_FIRST_TOKEN_SECONDS") or 900),
        frontend_dist=root / "frontend" / "dist",
        guide_site=root / "runtime" / "site",
        host=env.get("KOLONI_HOST") or "127.0.0.1",
        detect_cli=(env.get("KOLONI_DETECT_CLI") or "1") != "0",
        catalogue_refresh=(env.get("KOLONI_CATALOGUE_REFRESH") or "1") != "0",
        search_seconds=_seconds(env.get("KOLONI_SEARCH_SECONDS"), 20.0),
        page_key=page_key,
        local_server=Path(env.get("KOLONI_LOCAL_SERVER") or LOCAL_SERVER),
        nvidia_smi=env.get("KOLONI_NVIDIA_SMI") or "nvidia-smi",
        # One folder for each runtime: the e2e's KOLONİ never clears the user's servers' folders.
        mcp_home=Path(
            env.get("KOLONI_MCP_HOME")
            or mcp_base() / hashlib.sha256(str(runtime.resolve()).encode()).hexdigest()[:12]
        ),
    )


def _seconds(value: str | None, default: float) -> float:
    """A number of seconds a setting gives - or `default` where it gives none that is a
    positive, finite number: a wrong value does not keep the app from starting."""
    try:
        number = float(value or "")
    except ValueError:
        return default
    return number if 0 < number < float("inf") else default
