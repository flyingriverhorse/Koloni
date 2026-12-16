"""Runs commands in a fresh container with the project folder mounted at /workspace."""

import asyncio
import contextlib
import os
import subprocess
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath
from typing import NamedTuple

from app.executors.base import StartError
from app.executors.host import NO_COPY_PATH, ProcessCommand
from app.shell.commands import secret_files
from app.workspace.project_view import hooks_path

CONTAINER_PREFIX = "koloni-"
STATUS_TTL_SECONDS = 10.0


@dataclass(frozen=True)
class DockerStatus:
    """Whether a Docker daemon answers (`available`) and, where not, why (`error`)."""

    available: bool
    error: str | None


async def _exec(argv: list[str], timeout: float) -> tuple[int, str]:
    """Run a short docker CLI call; returns (exit code, combined output).
    After `timeout` seconds the call is killed and TimeoutError raised; OSError where it cannot
    be started."""
    process = await asyncio.create_subprocess_exec(
        *argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout)
    except TimeoutError:
        process.kill()
        raise
    return process.returncode or 0, output.decode("utf-8", errors="replace")


_cached: tuple[float, DockerStatus] | None = None


def forget_status() -> None:
    """Drop the cached Docker status, so the next `docker_status` asks again."""
    global _cached
    _cached = None


async def docker_status() -> DockerStatus:
    """Whether a Docker daemon answers; cached briefly (`STATUS_TTL_SECONDS`) because the UI
    polls it. Where it does not, the status says why: the docker command was not found, it did
    not answer in 5 s, it could not be run, or Docker is not running."""
    global _cached
    if _cached and time.monotonic() - _cached[0] < STATUS_TTL_SECONDS:
        return _cached[1]
    try:
        code, output = await _exec(["docker", "version", "--format", "{{.Server.Version}}"], 5.0)
    except FileNotFoundError:
        status = DockerStatus(False, "the docker command was not found")
    except TimeoutError:
        status = DockerStatus(False, "Docker did not answer in time")
    except OSError as exc:
        status = DockerStatus(False, f"could not run docker: {exc.strerror or exc}")
    else:
        if code == 0:
            status = DockerStatus(True, None)
        else:
            lines = output.strip().splitlines()
            detail = lines[-1] if lines else "no answer"
            status = DockerStatus(False, f"Docker is not running ({detail[:200]})")
    _cached = (time.monotonic(), status)
    return status


def container_name(command_id: str) -> str:
    """The name of the container of the command `command_id`: `CONTAINER_PREFIX` and its id."""
    return f"{CONTAINER_PREFIX}{command_id}"


class GitParts(NamedTuple):
    """What of a mounted folder's git a command in the container could write to have the host run a
    program at its next git command (a commit of the git tool's or the page's): its git folder's
    `hooks` and `config` - whether each is there - and the folder `core.hooksPath` names in the
    folder (as written, from it; None: none) and whether that is there."""

    hooks: bool
    config: bool
    hooks_path: str | None = None
    hooks_path_there: bool = False


def git_parts(root: Path) -> GitParts | None:
    """`GitParts` of the folder a container gets; None where it holds no git folder of its own: no
    repository, or a worktree's `.git` file, whose git folder is not in the container. Blocking."""
    git = root / ".git"
    if not git.is_dir() or git.is_symlink():
        return None
    held = None
    with contextlib.suppress(OSError):
        held = (git / "config").read_bytes()
    named = _inside(root, hooks_path(held))
    return GitParts(
        (git / "hooks").is_dir(),
        held is not None,
        named,
        bool(named) and (root / named).is_dir(),
    )


def _inside(root: Path, path: str | None) -> str | None:
    """The folder `core.hooksPath` names, by its path from `root` (as written: never casefolded -
    the container's path is spelt so), where it is in it; else None (one outside it is not in the
    container). Git's own `.git/hooks` is none: it is covered as that. (A config written with CRLF
    leaves `hooks_path` a CR.)"""
    path = (path or "").strip()
    if not path:
        return None
    if Path(path).is_absolute():
        try:
            path = Path(path).relative_to(root).as_posix()
        except ValueError:
            return None
    parts = [part for part in path.replace("\\", "/").split("/") if part not in ("", ".")]
    rel = "/".join(parts)
    return None if not parts or ".." in parts or rel.casefold() == ".git/hooks" else rel


def git_locked(root: PurePath, parts: GitParts | None, blank: PurePath | None) -> list[str]:
    """The `docker run` mounts that keep a container from writing what of git runs a program on the
    host (`git_parts`): each read-only - the folder itself where it is there, else an empty one of
    `blank`'s, so that none can be made either (since 0.2.0 no look after a command puts them back:
    the owner, 18 Dec 2026). Git in the container still reads them. Nothing where there is no git
    folder.
    shortcut: a submodule's (`.git/modules/*/hooks`) and a nested repository's are not covered - the
    git tool and the page commit the project's own; cover them if KOLONİ commits there."""
    if parts is None:
        return []

    def ro(rel: str, there: bool, kind: str) -> list[str]:
        source = root.joinpath(*rel.split("/")) if there else blank and blank / kind
        return ["-v", f"{source}:{PurePosixPath('/workspace', rel)}:ro"] if source else []

    named = parts.hooks_path
    return [
        *ro(".git/hooks", parts.hooks, "folder"),
        *ro(".git/config", parts.config, "file"),
        *(ro(named, parts.hooks_path_there, "folder") if named else []),
    ]


def docker_argv(
    name: str,
    image: str,
    root: Path,
    cwd: Path,
    network: bool,
    command: str,
    links: dict[str, Path] | None = None,
    hidden: tuple[Path, ...] = (),
    empty: Path | None = None,
    named: tuple[str, ...] = (),
    env: Mapping[str, str] | None = None,
    blank: Path | None = None,
) -> list[str]:
    """The `docker run` command line for one command, as a list.
    `root`: what the container gets as its /workspace - the project folder, or an
    agent's working copy instead of it. `links`: the copy's linked dependency folders,
    each mounted from where it really is (a junction leads nowhere in the container);
    nothing else of the project is mounted then. `cwd` in one of those is where that is
    mounted; StartError for a folder that is not in the container at all. `hidden`: the
    secret files and folders in those, each with `empty`'s empty one of its kind mounted
    over it, read-only; one that is in no mounted folder, or with no `empty`, is not covered.
    `named`: the variables it gets from the client's own environment, by name only; `env`:
    what KOLONİ sets besides, no secret, with its value (its test runs' processes). The
    container is removed when it ends (`--rm`) and has no network unless `network` (then
    `bridge`). Where the system has user ids, it runs as the user that runs KOLONİ, with
    `/tmp` as its home. Git's hooks and config of `root` are read-only in it (`git_locked`; `blank`:
    the empty file and folder put where one is not there)."""
    places = {"": root, **{f"/{at}": target for at, target in (links or {}).items()}}

    def inside(path: Path) -> str | None:
        return next(
            (
                f"/workspace{at}/{path.relative_to(top).as_posix()}".removesuffix("/.")
                for at, top in places.items()
                if path == top or path.is_relative_to(top)
            ),
            None,
        )

    workdir = inside(cwd)
    if workdir is None:
        raise StartError(f"{cwd} is not in the folder the container gets")
    shared = [
        part for at, target in (links or {}).items() for part in ("-v", f"{target}:/workspace/{at}")
    ]
    # shortcut: one mount for each, uncounted - a folder of hundreds of keys and certificates
    # may pass Windows' longest command line - and the project's own CA bundle (*.pem) is
    # emptied too; cover a folder by one mount, or pass a named file, if either is met.
    covered = [
        part
        for path in hidden
        if empty is not None and (at := inside(path))
        for part in ("-v", f"{empty / ('folder' if path.is_dir() else 'file')}:{at}:ro")
    ]
    # Linux and macOS: what a command makes is the user's, not root's - with a home it can write,
    # as the image has none for that uid. (Windows: Docker Desktop maps the owner itself.)
    # shortcut: a command that needs root in the container (apt-get install) now fails, and under
    # rootless Docker (container root is the user there) its files go to a subuid instead; give
    # the project an "as root" switch if a user asks for one, or asks Docker which it is.
    user = (
        ["--user", f"{os.getuid()}:{os.getgid()}", "--env", "HOME=/tmp"]  # pyrefly: ignore[missing-attribute]  # (POSIX: `hasattr` below)
        if hasattr(os, "getuid")
        else []
    )
    return [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "-v",
        f"{root}:/workspace",
        *shared,
        *covered,
        *git_locked(root, git_parts(root), blank),
        "-w",
        workdir,
        "--env",
        "PYTHONDONTWRITEBYTECODE=1",  # (no __pycache__/ left in it)
        *user,
        *(part for name in named for part in ("-e", name)),
        *(part for name, value in (env or {}).items() for part in ("-e", f"{name}={value}")),
        "--network",
        "bridge" if network else "none",
        image,
        "sh",
        "-c",
        command,
    ]


class DockerCommand(ProcessCommand):
    """A `docker run` client process; killing it means killing the container."""

    def __init__(self, process: asyncio.subprocess.Process, name: str):
        super().__init__(process)
        self._name = name

    async def _kill_tree(self) -> None:
        """Kill the container by name (`docker rm -f` where that fails), then the client if it
        still runs."""
        # Ending the client alone would leave the container running: stop the container.
        try:
            code, _ = await _exec(["docker", "kill", self._name], 15.0)
        except OSError:  # (a TimeoutError is one too)
            code = 1
        if code != 0:
            # Not running yet, or the kill did not take: make sure it cannot go on.
            with contextlib.suppress(OSError, TimeoutError):
                await _exec(["docker", "rm", "-f", self._name], 15.0)
        if self._process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                self._process.kill()

    async def close(self) -> None:
        """`--rm` removes a finished container; only a client still running needs ending."""
        if self._process.returncode is None:
            await self.kill()

    def start_failure(self, code: int, output: str) -> str | None:
        """Why Docker could not start the container, from the last line of its `output`, if the
        exit `code` is 125; else None: the command ran and failed."""
        # docker run exits 125 when Docker itself failed (mount refused, daemon error),
        # as opposed to the command running and failing.
        if code != 125:
            return None
        lines = [line for line in output.strip().splitlines() if line.strip()]
        detail = lines[-1].strip() if lines else "no reason given"
        return f"Docker could not start the container: {detail}"


class DockerExecutor:
    """Runs each command in a fresh container (`docker run --rm`) of `image`, with the project
    folder `root` at /workspace and a network only if `network`."""

    location = "docker"

    def __init__(
        self,
        root: Path,
        image: str,
        network: bool,
        empty: Path | None = None,
        blank: Path | None = None,
    ):
        """`empty`: where the empty file and folder put over its secrets are; None where the
        app's Hide secret files from commands (`AppSettings.hide_secrets`) is off: commands see
        them. `blank`: where the empty file and folder put where git's hooks or config is not
        there are, always (`git_locked`)."""
        self._root, self._image, self._network, self._empty = root, image, network, empty
        self._blank = blank

    async def start(
        self,
        command_id: str,
        command: str,
        cwd: Path,
        copy: Path | None = None,
        links: dict[str, Path] | None = None,
        secrets: Mapping[str, str] | None = None,
        env: Mapping[str, str] | None = None,
    ) -> DockerCommand:
        """Start the command in a container; the running `DockerCommand` back.
        Nothing here falls back to the host: if Docker cannot run it, nothing runs, and
        StartError says why - Docker is not available, the image is not on this machine (the
        message names `docker pull`), `cwd` is not in the folder the container gets, or
        `docker run` could not be started. The container gets
        `copy` in place of the project folder where there is one, with `links` mounted from where
        they really are. Where `empty` is set, each secret file and folder of that folder is
        covered by an empty one, read-only. The variables of `secrets` reach `docker` in its
        environment and its command line names them without their value; `env` is set in the
        container with its values, but for `NO_COPY_PATH`, which only the host executor reads."""
        # Nothing here falls back to the host: if Docker cannot run it, nothing runs.
        status = await docker_status()
        if not status.available:
            raise StartError(f"Docker is not available: {status.error}")
        try:
            code, _ = await _exec(["docker", "image", "inspect", self._image], 15.0)
        except OSError as exc:  # (a TimeoutError is one too)
            raise StartError(f"Docker is not available: {exc}") from None
        if code != 0:
            # "No such image" and "the daemon just went away" both land here: ask again
            # rather than trust a status cached a few seconds ago.
            forget_status()
            status = await docker_status()
            if not status.available:
                raise StartError(f"Docker is not available: {status.error}")
            raise StartError(
                f"the image {self._image} is not on this machine; run: docker pull {self._image}"
            )
        name = container_name(command_id)
        # For an agent that works in a copy the container gets the copy, not the project.
        top = copy or self._root
        hidden: tuple[Path, ...] = ()
        for one in [self._blank] if self._blank is not None else []:
            (one / "folder").mkdir(parents=True, exist_ok=True)
            (one / "file").touch()
        if self._empty is not None:
            (self._empty / "folder").mkdir(parents=True, exist_ok=True)
            (self._empty / "file").touch()
            # (A linked folder - node_modules, .venv, venv - holds what was installed: no
            # secret of the project's, `secret_in_project`.)
            hidden = tuple(top / rel for rel in await asyncio.to_thread(secret_files, top))
        argv = docker_argv(
            name,
            self._image,
            top,
            cwd,
            self._network,
            command,
            links if copy else None,
            hidden,
            self._empty,
            tuple(secrets or ()),
            {k: v for k, v in (env or {}).items() if k != NO_COPY_PATH},
            self._blank,
        )
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                # (`-e NAME` takes the value from here: never on the command line.)
                env={**os.environ, **secrets} if secrets else None,
            )
        except OSError as exc:
            raise StartError(f"could not start docker: {exc.strerror or exc}") from None
        return DockerCommand(process, name)


async def kill_containers(command_ids: list[str]) -> None:
    """Stop containers left running by commands a previous process did not finish.
    It gives up at the first failure to run `docker` (a timeout too): the rest are not tried."""
    for command_id in command_ids:
        try:
            await _exec(["docker", "kill", container_name(command_id)], 15.0)
        except OSError:  # (a TimeoutError is one too)
            return
