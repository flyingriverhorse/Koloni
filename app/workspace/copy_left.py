"""What an agent made in its working copy that Take in leaves there, said in one line. This module
is split from `app.workspace.copies`, which gives the name on as its own."""

import contextlib
import os
from pathlib import Path

# Seen live: a Coder made a .venv in its copy; Take in left it out, as it should, and nobody
# said so - the Lead told the user the venv was there. Of the folders Take in leaves out, the ones
# an agent makes to install or build into (`__pycache__` and the tools' caches go unsaid: every
# run makes them), how each is made again in the project.
MADE_HOW = {
    ".venv": "`python -m venv .venv`",
    "venv": "`python -m venv venv`",
    "node_modules": "`npm install`",
    "dist": "its build",
    "build": "its build",
}
MADE_NAMED = 3
LEFT_IN_COPY = "The {names} made in the copy {stay} out of the project: make {it} there with {how}."


def left_in(tree: Path) -> str:
    """One line on the dependency and build folders an agent made at the top of a copy's tree.
    They are the copy's own folders, not the project's linked in, and Take in leaves them out; ""
    for none. Not one git has files of: a new build there goes in (`git.built_since`).
    shortcut: the top of the tree only - a part's own node_modules below it goes unsaid; look one
    level down if that is missed."""
    try:
        made = sorted(
            entry.name
            for entry in os.scandir(tree)
            if entry.name.casefold() in MADE_HOW
            and entry.is_dir(follow_symlinks=False)
            and not entry.is_junction()
        )
    except OSError:
        return ""
    if made:
        from app import git  # (here: git's executors import commands, which imports this)

        with contextlib.suppress(git.Refused):  # (no repository, say: all of them stay)
            had = {path.split("/")[0] for path in git.tracked(tree, made)}
            made = [name for name in made if name not in had]
    made = made[:MADE_NAMED]
    if not made:
        return ""
    one = len(made) == 1
    return LEFT_IN_COPY.format(
        names=", ".join(made),
        stay="stays" if one else "stay",
        it="it" if one else "them",
        how=" and ".join(dict.fromkeys(MADE_HOW[name.casefold()] for name in made)),
    )
