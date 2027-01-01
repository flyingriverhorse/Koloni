"""What a CLI is told of the project's git: the git section of its instructions (`git_prompt`)."""

from app import git
from app.teams.team import quoted
from app.told.everyone import (
    GIT_IN_COPY,
    GIT_IN_PROJECT,
    GIT_NO_NAME,
    GIT_ON_BRANCH,
    GIT_PROMPT,
    GIT_REPORT,
    GIT_TAKE_IN,
)

GIT_NAMELESS = GIT_NO_NAME.format(
    name=git.KOLONI_ID["GIT_AUTHOR_NAME"], email=git.KOLONI_ID["GIT_AUTHOR_EMAIL"]
)


def git_prompt(
    branch: str,
    in_copy: bool,
    reports: bool,
    own: str = "",
    takes_in: bool = False,
    nameless: bool = False,
) -> str:
    """The git section of a CLI's instructions: `own`, the branch of the worktree it works in;
    `takes_in`, offered take_in; `nameless`, as `git.nameless` said when the turn began."""
    if own:
        where = GIT_ON_BRANCH.format(own=quoted(own))
    elif in_copy:
        where = GIT_IN_COPY
    else:
        where = GIT_NAMELESS if nameless else GIT_IN_PROJECT
        where += GIT_TAKE_IN if takes_in else ""
    return GIT_PROMPT.format(
        branch=f"branch {quoted(branch)}" if branch else "no branch (a detached HEAD)",
        where=where,
        report=GIT_REPORT if reports else "",
    )
