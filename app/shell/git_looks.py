"""What the git tool's checks (`AgentRunner` git_tool_mixin) ask of the project's git, beside the
`app.git` package and asking as it asks."""

from pathlib import Path

from app.git import (
    Refused,
    _looking,
    _said,
)

# What the git tool's checks ask of the project's git - looks as `where` takes them: read only, no
# program of the repository's run, None where git does not answer.


def default_branch(project: Path) -> str | None:
    """The project's default branch: the remote's (origin/HEAD), else the one git starts a
    repository on (init.defaultBranch), else main or master where there is one; None where
    git says none of these."""
    try:
        git, until = _looking(project)
        remote = (
            _said(project, git, until, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
            or ""
        ).strip()
        if remote.startswith("origin/") and remote != "origin/":
            return remote.removeprefix("origin/")
        started = (
            _said(project, git, until, "config", "--get", "init.defaultBranch") or ""
        ).strip()
        return started or next(
            (
                name
                for name in ("main", "master")
                if _said(project, git, until, "rev-parse", "--verify", "-q", f"refs/heads/{name}")
                is not None
            ),
            None,
        )
    except Refused:
        return None
