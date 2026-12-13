"""The text an agent's opener carries about changes of its working copy that did not reach the
project. It is built where the working copy is merged or taken in (`AgentRunner._merge`,
`_take_in`)."""

from app.agent.ctx import Ctx
from app.agent.words import MAX_PATHS_TOLD, SECRET_IN_COPY, SECRET_NOT_SHOWN

NOT_APPLIED = (
    "These changes of {name}'s were not applied to the project: {files}. Do not go on "
    "as if they were there"
)
MEANWHILE = "changed in the project meanwhile"
PROJECTS_LINES = (
    "In {files} the user kept the project's own lines where {name} had changed the same "
    "ones: {name}'s version of those lines is not there."
)
# Of a file taken together with the project's own changes (else the user's line is taken for
# the agent's). Each file with the lines of it that are the project's, where it added any.
THEIRS_KEPT = (
    "In {files} the project's own changes made meanwhile were kept beside {name}'s: they "
    "are not {name}'s doing."
)
# Of a branch merged with no card: its agents' own reports may still say "not merged".
MERGED_UNASKED = (
    "KOLONİ merged {branch} into {into} by itself (commit {sha}): {what} in the project now, "
    "not waiting for the user, and the branch is gone."
)
MERGED_NOTHING_UNASKED = (
    "KOLONİ merged {branch} into {into} by itself: it brought nothing new - {into} held all of its "
    "changes already, so no commit was made - and the branch is gone."
)


def branch_went_in(ctx: Ctx, files: dict, branch: str, into: str, sha: str, unasked: bool) -> str:
    """What an agent's opener is told where git merged its branch (`AgentRunner._branch_went_in`):
    where KOLONİ merged it with no card (`unasked`), that it did - of only part of it, the part
    that is not in (`not_applied`, after) - then `not_applied`'s text."""
    said = not_applied(ctx, files, None)
    if not unasked:
        return said
    whole = all(one["state"] == "applied" for one in files.values())
    what = "its changes are" if whole else "its changes but those said next are"
    said_as = MERGED_UNASKED if sha else MERGED_NOTHING_UNASKED  # ("": no commit was made)
    line = said_as.format(branch=branch, into=into, sha=sha[:7], what=what)
    return f"{line} {said}".strip()


def not_applied(ctx: Ctx, files: dict, why: str | None) -> str:
    """What an agent's opener is told about the changes that did not reach the project.
    The result is "" when every file was applied and nothing needs saying about a clash.
    `why` is one reason given for all the files that were not applied; without it each file
    gives its own (its `note`, else "changed in the project meanwhile"), each reason once with
    its files. At most `MAX_PATHS_TOLD` of those files are named, the rest counted ("and N
    more"); one refused for a secret (`SECRET_IN_COPY`) by none (`SECRET_NOT_SHOWN`, counted). A
    file that was applied is mentioned too when the user kept the project's own lines
    where the agent had changed the same ones (the agent's version of those lines is not there),
    or when the project's own changes made meanwhile were kept beside the agent's (they are not
    the agent's doing)."""
    left = [one for one in files.values() if one["state"] != "applied"]
    lines = [
        path
        for path, one in files.items()
        if one["state"] == "applied" and one.get("chose") == "project"
    ]
    theirs = [
        f"{path} ({one['theirs']})" if one["theirs"] else path
        for path, one in files.items()
        if one["state"] == "applied" and "theirs" in one
    ]
    kept_lines = " ".join(
        filter(
            None,
            [
                PROJECTS_LINES.format(name=ctx.name, files=", ".join(lines[:MAX_PATHS_TOLD]))
                if lines
                else "",
                THEIRS_KEPT.format(name=ctx.name, files=", ".join(theirs[:MAX_PATHS_TOLD]))
                if theirs
                else "",
            ],
        )
    )
    if not left:
        return kept_lines
    # Each reason once, with the files it goes for - a file refused for a secret by no path: its
    # name may hold the secret (in a later turn nothing masks it).
    named = [one for one in left if one.get("note") != SECRET_IN_COPY]
    by_reason: dict[str, list[str]] = {}
    for one in named[:MAX_PATHS_TOLD]:
        reason = "" if why else one.get("note") or MEANWHILE
        by_reason.setdefault(reason, []).append(one["path"])
    told = [
        ", ".join(paths) + (f" ({reason})" if reason else "") for reason, paths in by_reason.items()
    ]
    if len(named) > MAX_PATHS_TOLD:
        told.append(f"and {len(named) - MAX_PATHS_TOLD} more")
    if held := len(left) - len(named):
        told.append(SECRET_NOT_SHOWN + (f" ({held} files)" if held > 1 else ""))
    said = NOT_APPLIED.format(name=ctx.name, files="; ".join(told))
    return " ".join(filter(None, [f"{said}: {why}." if why else f"{said}.", kept_lines]))


def gone_said(merge) -> str:
    """Why a card whose kept folder is gone is closed: that - and of a waiting branch, whose
    work git keeps on its branch, where it is."""
    named = (merge.branch or {}).get("name") if (merge.taken or {}).get("waits") else None
    gone = "the folder its files were kept in is gone"
    return f"{gone}; its branch {named} is still in git" if named else gone


def shown_on(agent, copy) -> None:
    """A branch copy kept over a restart (`recover_copies`): the commit its card shows, on its
    agent's record ("shown") where none is - its Discard deletes the branch at it alone."""
    if copy is not None and copy.branch and "shown" not in (agent.copy or {}):
        from app import git

        agent.copy = {**(agent.copy or {}), "shown": git.branch_tip(copy.project, copy.branch)[0]}
