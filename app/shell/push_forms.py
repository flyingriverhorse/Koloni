"""Pushes KOLONİ does not read as one it knows (0.1.14). A push it knows - `git push` in the shapes
`push_judge.shape` and `judge.action_of` read - goes the door every push at Full auto goes; these
spell a push (or may) in a way no gate reads, so each is asked at every level, Full auto too, never
put to a judge, and refused in a ☾ Away job (`away_branch.pushes`): git's own plumbing
(`git send-pack`, `git-push` by its program's name), git told an alias on its line (`git -c
alias.x=push x`: what the alias runs is not read, whatever it names), `git subtree push`, `git lfs
push`, `git svn dcommit`, `hub push`, and glab asked to push (`--push`).
shortcut: an exact list, no alias resolver - an alias kept in git's config (`git p` where the user
set `alias.p = push`) is not seen here; setting one (`git config alias.p push`) is asked at every
level already (`standing_asked`'s `.git`)."""

UNREAD_PUSH = "Pushes in a way KOLONİ does not read as a push it knows ({what})."
# git's options before its command that take a value (`_git_sub`'s), and those that set a config
# key: `-c key=value`, `--config-env=key=VAR`.
_VALUED = ("-C", "-c", "--git-dir", "--work-tree", "--config-env")
_PLUMBING = frozenset({"git-push", "git-send-pack"})


def unread_push(words: list[str], program: str) -> str:
    """Why one part of a line (`words`, its program's name `program` as `commands._program` reads
    it) is a push KOLONİ does not read, in a sentence (`UNREAD_PUSH`); "" for none."""
    rest = words[1:]
    if program in _PLUMBING:
        return UNREAD_PUSH.format(what=program)
    if program == "hub" and "push" in rest:
        return UNREAD_PUSH.format(what="hub push")
    if program == "glab" and "--push" in rest:
        return UNREAD_PUSH.format(what="glab --push")
    if program != "git":
        return ""
    at, options = 0, []
    while at < len(rest) and rest[at].startswith("-"):
        step = 2 if rest[at] in _VALUED else 1
        options += rest[at : at + step]
        at += step
    if any("alias." in one.casefold() for one in options):
        return UNREAD_PUSH.format(what="git with an alias on its line")
    sub, after = (rest[at], rest[at + 1 :]) if at < len(rest) else ("", [])
    known = {"send-pack": "", "subtree": "push", "lfs": "push", "svn": "dcommit"}
    if sub in known and (not known[sub] or known[sub] in after):
        return UNREAD_PUSH.format(what=f"git {sub} {known[sub]}".rstrip())
    return ""
