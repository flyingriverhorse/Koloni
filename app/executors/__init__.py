"""Where an agent's commands run: `executor_for` gives the host executor, this machine."""

from app.db.models import Project
from app.executors.base import Executor
from app.executors.host import HostExecutor


def executor_for(project: Project) -> Executor:
    """The executor of a project's commands: this machine, with the project's variables passed
    on (`pass_env`)."""
    return HostExecutor(project.pass_env)
