"""What a CLI is told of the project's git: the git section of its instructions (`git_prompt`)."""

from app import git
from app.teams.team import quoted

# Said to a CLI in a project that is a git repository, as git was when the turn
# began: the branch is the repository's, and quoted. Only what is so for where it works: until
# 0.2.1 every CLI was told "Don't ... commit or merge - KOLONİ does that. If you must, ask first
# with ask_user" - untrue for the Orchestrator, which commits its own work (no commit is made for
# it), and G98 (live): one asked the user for leave to commit its own edit.
# Claude Code tells its model of the empty folder a Session starts it in: "Is a git repository:
# false" (haiku then said it of the project in 4 of 16 plans, 27 Dec 2026).
GIT_PROMPT = (
    "Git: the project is a git repository, on {branch}. Where your environment notes say "
    '"Is a git repository: false", that is an empty folder KOLONİ started you in, never the '
    "project: do not say or plan as if the project had no git. {where}{report}"
)
GIT_IN_PROJECT = (
    "You work in the project itself. Where git has no name to commit with, ask the user which name "
    "and e-mail to use: never take an account's."
)
# ...where it has none and the repository no remote (`git.nameless`): nothing goes out under the
# name, so nobody is asked (30 Dec 2026, live: one asked a workshop's owner in the middle of the
# work). The command is one KOLONİ lets by unasked (`command_facts.commits_as`).
GIT_NAMELESS = (
    "You work in the project itself. Git has no name to commit with here, and the repository has "
    "no remote: do not ask for a name, and never take an account's. A commit of yours is KOLONİ's, "
    "for that commit alone: git -c user.name={name} -c user.email={email} commit. After one, say "
    "in a line of your answer that the user can set their own name in Source Control."
).format(name=git.KOLONI_ID["GIT_AUTHOR_NAME"], email=git.KOLONI_ID["GIT_AUTHOR_EMAIL"])
# ...to one offered take_in (the Orchestrator, at its own work): it commits its own, and how
# another agent's work comes in. (Not a sub-agent left in the project, nor a plan answer's.)
# (30 Dec 2026, live: a whole app built in an empty folder, nothing of it committed or said so.)
GIT_TAKE_IN = (
    " Commit your own work with git where the work calls for it - that needs no leave from the "
    "user. A project you built from nothing you commit when it is done. Where finished work stays "
    "uncommitted, say so in a line of your answer. Another agent's work comes in with take_in, not "
    "with a merge of your own."
)
# ...to one in its branch's worktree: KOLONİ commits there at its end (`_commit_line`), from that
# branch alone (`git.commit_branch` refuses a worktree switched to another).
GIT_ON_BRANCH = (
    "You work in a worktree of it on its branch {own}: KOLONİ commits what you changed there when "
    "your work ends, and your own commits there go with it. Stay on that branch - KOLONİ commits "
    "from it - and merge nothing: your work is taken in from its card."
)
GIT_IN_COPY = (
    "You work in a copy of it, which is not a git repository: when your work is over, your changes "
    "are taken into the project from its card."
)
GIT_REPORT = (
    " If you switch a branch, open a worktree, commit or merge with your own git, call report_git "
    "right after."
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
