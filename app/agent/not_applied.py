"""What a card closed with its folder gone says of the work it held (`gone_said`, `GONE_WHOLE`),
and what is put on a branch copy's agent's record as it is kept over a restart (`shown_on`). (Until
K3b-2 it also held what an opener was told of a plain copy's files not taken in - that went with
the plain take-in.)"""

from pathlib import Path

from app import git

MEANWHILE = "changed in the project meanwhile"
# F3b-4b: a waiting branch's card whose worktree and branch were both deleted by hand.
GONE_WHOLE = (
    "its worktree and its branch {branch} are gone (deleted by hand): nothing is left of it"
)


def gone_said(merge, project: Path | None = None) -> str:
    """Why a card whose kept folder is gone is closed: that - and of a waiting branch, whose work
    git keeps on its branch, where it is; where git says that branch is gone too (`project`: where
    to ask), `GONE_WHOLE`."""
    named = (merge.branch or {}).get("name") if (merge.taken or {}).get("waits") else None
    if named and project is not None and git.branch_tip(project, named) == (None, True):
        return GONE_WHOLE.format(branch=named)
    gone = "the folder its files were kept in is gone"
    return f"{gone}; its branch {named} is still in git" if named else gone


def shown_on(agent, copy) -> None:
    """A branch copy kept over a restart (`recover_copies`): the commit its card shows, on its
    agent's record ("shown") where none is - its Discard deletes the branch at it alone."""
    if copy is not None and copy.branch and "shown" not in (agent.copy or {}):
        agent.copy = {**(agent.copy or {}), "shown": git.branch_tip(copy.project, copy.branch)[0]}
