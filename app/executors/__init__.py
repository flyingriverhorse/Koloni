"""Where an agent's commands run: `executor_for` gives the host or the Docker executor."""

from pathlib import Path

from app.db.models import Project
from app.executors.base import Executor, StartError
from app.executors.docker import DockerExecutor
from app.executors.host import HostExecutor


def executor_for(location: str, project: Project, runtime_root: Path, hide: bool) -> Executor:
    """The executor for a command's recorded location, `host` or `docker`.
    `runtime_root`: the app's; `hide`: the app's Hide secret files from commands, read as the
    command starts - it matters to a container alone, which is given none of this machine's
    variables: only its files are hidden. StartError for `docker` where the project has no
    Docker image set, and for any other location."""
    if location == "host":
        return HostExecutor(project.pass_env)
    if location == "docker":
        if not project.docker_image:
            raise StartError("no Docker image is set for this project")
        # (A container is given none of this machine's variables: only its files are hidden.)
        empty = runtime_root / "empty" if hide else None
        return DockerExecutor(
            Path(project.root_path),
            project.docker_image,
            project.docker_network,
            empty,
            runtime_root / "empty-git",  # (git's hooks and config read-only: `git_locked`)
        )
    raise StartError(f"unknown execution location: {location}")
