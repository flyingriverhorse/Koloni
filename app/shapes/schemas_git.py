"""Source Control's requests and answers (`app.api.git`), and Discard all's, of the kept copies
(`app.api.merges`); and the branch a merge's card shows."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

# One path of the project, as git names it; what it may be is the engine's to say (`git._rel`).
GitPath = Annotated[str, StringConstraints(min_length=1, max_length=4096)]
# shortcut: one request names at most this many files; the bar sends a list in pieces past it.
MOST_PATHS = 5000


class GitByOut(BaseModel):
    """The last agent whose change of a file KOLONİ has on record as in the project
    (`handoff.last_on`) - not who wrote what is in it now."""

    agent: str
    at: datetime
    conversation_id: str


class GitEntryOut(BaseModel):
    """One file of a list: its path, git's letter for it (M, A, D, R, C, T, U, ?), the name it had
    (a rename), and whether its name is a secret's."""

    path: str
    letter: str
    was: str | None = Field(default=None, validation_alias="from")
    secret: bool
    by: GitByOut | None = None


class GitIdentity(BaseModel):
    """The user's name and e-mail as git takes them in this repository, from any of its settings;
    a PUT sets them with `git config --local`."""

    name: str = Field(max_length=200)
    email: str = Field(max_length=200)


class GitDiscardOut(BaseModel):
    """A discard that can be brought back."""

    id: str
    path: str
    kind: str
    created_at: datetime


class GitStateOut(BaseModel):
    """The repository as Source control shows it (`git.state`). `born` False: the branch
    has no commit yet; else `head` is the last one's id. `busy`: why nothing is discarded now,
    and a commit asks first - a turn of the project at work, a Take in that waits. `remotes`:
    whether `git remote` lists any - where none does, there is nowhere to publish a branch to.
    `remote`: what the page calls the one a push of the branch goes to: "GitHub", or its own name;
    none where it is not known. `pulls_from`: the one the branch follows, only where its pushes are
    set to go to another.
    `upstream_here`: the branch follows one of this repository's own, on no remote. `there`: the
    remote's branch of its name ("origin/main"), where the branch has no upstream though that one
    is there. `merge_message`: what git would write as the message of the merge under way."""

    branch: str | None
    detached: bool
    born: bool
    head: str | None
    upstream: str | None
    ahead: int | None
    behind: int | None
    stashes: int | None
    staged: list[GitEntryOut]
    changed: list[GitEntryOut]
    untracked: list[GitEntryOut]
    conflicted: list[GitEntryOut]
    under_way: str | None
    merge_message: str | None
    identity: GitIdentity | None
    remotes: bool
    remote: str | None
    pulls_from: str | None
    upstream_here: bool
    there: str | None
    busy: str | None
    discards: list[GitDiscardOut]


class GitPathsIn(BaseModel):
    """A request naming the files it is about: at least one path, at most `MOST_PATHS`."""

    paths: list[GitPath] = Field(min_length=1, max_length=MOST_PATHS)


class GitStageIn(GitPathsIn):
    """Stage files. `secrets_too`: the user was asked about the secrets among them
    (`GitStagedOut.left_out`); `marks_too`: about the conflict marks still in them (`marked`)."""

    secrets_too: bool = False
    marks_too: bool = False


class GitStagedOut(BaseModel):
    """What staging did. `left_out`: the secrets by their names that were not staged; `marked`: the
    files in conflict that were not, as git's marks still stand in them - ask, and send them
    again."""

    left_out: list[str]
    marked: list[str]


class GitDiscardIn(GitPathsIn):
    """Discard files. `for_good`: the user was asked about what cannot be brought back
    (`not_kept`)."""

    for_good: bool = False


class GitDiscardedRow(BaseModel):
    """One file a discard threw away: `id` to bring it back by, None where it cannot be."""

    id: str | None
    path: str
    kind: str


class GitDiscardedOut(BaseModel):
    """What a discard did. `not_kept`: nothing was touched - these could not be brought back
    (too big, a link, a secret); ask, and send again with `for_good`. Else `discarded` - each
    with the id to bring it back by, None where it cannot be - and `stayed`: the files that
    were written meanwhile, or that git or the system would not let go."""

    discarded: list[GitDiscardedRow]
    stayed: list[str]
    not_kept: list[str]


class GitCommitIn(BaseModel):
    """Make a commit. `amend`: the id of the last commit, as the user was shown it, to change that
    one instead; refused where another one is the last by now. `anyway`: the user was asked about
    the work under way (`GitCommitOut.busy`).
    `hooks` False: without the repository's commit hooks."""

    message: str = Field(min_length=1, max_length=20_000)
    amend: str | None = Field(default=None, pattern=r"^[0-9a-f]{4,64}$")
    signoff: bool = False
    hooks: bool = True
    anyway: bool = False


class GitCommitOut(BaseModel):
    """The commit made - or none and `busy`: an agent is at work in the project, whose
    half-done files a commit now may take; ask, and send again with `anyway`."""

    commit: str | None
    busy: str | None


class GitPullIn(BaseModel):
    """Pull. `rebase`: put your own commits onto what the upstream has, where a plain step
    forward is not possible."""

    rebase: bool = False


class GitPushIn(BaseModel):
    """Push. `publish`, `protected`, `elsewhere`: the user was asked (`GitSyncOut.ask`) and said
    yes - to the push of `branch` to `to` on `remote`, as the question named them: a yes to one
    place opens no other. `head`: the commit the user was shown as that branch's last, by the page
    or by the question - always said: no other one is sent. `upstream`: what the page showed the
    branch to follow (`GitStateOut`), for a push that asks nothing: it goes there and nowhere
    else."""

    head: str = Field(pattern=r"^[0-9a-f]{40,64}$")
    publish: bool = False
    protected: bool = False
    elsewhere: bool = False
    branch: str | None = Field(default=None, max_length=300)
    remote: str | None = Field(default=None, max_length=300)
    to: str | None = Field(default=None, max_length=300)
    upstream: str | None = Field(default=None, max_length=600)


class GitSyncOut(BaseModel):
    """What git said of a fetch, a pull or a push - or, of a push, nothing sent and `ask`: the
    branch is on no remote yet ("publish"), it would go to a branch of another name or to a
    remote set for pushes ("elsewhere"), or to main, master or the remote's default branch
    ("protected"); ask, and send again with the yes and what was asked about. `branch`,
    `remote`, `to`: what a push is of and where it goes; `head`, `count`: its last commit, and how
    many it sends as this repository knows the remote (None: not known); `there`, of a "publish":
    the branch is there already ("origin/main"), only not tracked.
    The same is the `detail` of a push's 409: another commit, branch or place than the request
    named. Nothing was sent, `said` says so, and it is asked anew - as "moved" where there is
    nothing else to ask."""

    said: str | None
    ask: Literal["publish", "elsewhere", "protected", "moved"] | None = None
    branch: str | None = None
    remote: str | None = None
    to: str | None = None
    head: str | None = None
    count: int | None = None
    there: str | None = None


class GitStashOut(BaseModel):
    """One stash: its place in the list now, the commit it is (what it is named by when it is
    brought back or dropped), what was said of it and when it was made (seconds)."""

    index: int
    sha: str
    at: int | None
    message: str


class GitStashIn(BaseModel):
    """Stash: set aside what changed, with a `message`; `untracked`: the new files too."""

    message: str = Field(default="", max_length=200)
    untracked: bool = False


class GitStashPickIn(BaseModel):
    """A stash, by the commit it is (`sha`), to apply or drop; `pop` (apply): drop it once it went
    back on cleanly."""

    sha: str = Field(pattern=r"^[0-9a-f]{40}([0-9a-f]{24})?$")
    pop: bool = False


class GitCommitRowOut(BaseModel):
    """One commit of the branch's history (`git.log`): what it says of itself is the
    repository's words, one cut line each."""

    sha: str
    parents: list[str]
    at: int | None
    author: str
    refs: list[str]
    subject: str


class DiscardAllIn(BaseModel):
    """The kept copies the user was asked about, by their cards: no other is discarded."""

    model_config = ConfigDict(extra="forbid")

    merge_ids: list[str] = Field(min_length=1, max_length=100_000)


class NotDiscardedOut(BaseModel):
    merge_id: str
    why: str


class DiscardedAllOut(BaseModel):
    """How many kept copies are gone, and each that stays with why. One that was decided meanwhile
    is neither."""

    discarded: int
    left: list[NotDiscardedOut]


class MergeBranchOut(BaseModel):
    """A line's work on its own git branch, on its way into the project's: the branch, the one it
    merges into (None where git did not say), the files both changed that git does not put
    together, the user's files in the way (uncommitted where the branch changes them, or any
    staged), and why git did not say or merge. Merge waits while any. `pr_offered`: the project's
    origin is on GitHub (git's config): the card offers Open pull request beside Merge - a card
    stored before 0.2.0 with `ask_way` or `way` "pull_request" reads so (`way_is_gone`).
    `taken_in`: whose Take in, in the folder and not committed, is among what is in
    the way; `started`: that the branch began from the user's last commit, not their folder as it
    was, and why; `not_taken`: what of theirs its snapshot left out (a secret, a link) - both
    said, never in the way (not in `note`, which the card counts so). `on_top`: where uncommitted
    changes are in the way, "" - its changes can go in on top of them with no commit - or why not;
    `taken_out`: that they were in so, and Undo took them out. `cut_short`: how its agent did not
    finish - "by_user" stopped by the user, "cut_off" as KOLONİ closed or died, "unfinished"
    otherwise; left out where it finished. `made_ignored`: what it made that git ignores, the first
    of them by name ("?": git did not say) - it goes with its worktree. `only_ignored`: it made
    nothing else, so nothing can be put in (the note, which says that, is left out)."""

    @model_validator(mode="before")
    @classmethod
    def how_cut_short(cls, data):
        if isinstance(data, dict):
            ways = ("by_user", "cut_off", "unfinished")
            if way := next((one for one in ways if data.get(one)), None):
                return {**data, "cut_short": way}
        return data

    @model_validator(mode="before")
    @classmethod
    def nothing_else_made(cls, data):
        said = (data.get("ignored") or "").rstrip(".") if isinstance(data, dict) else ""
        if said and (data.get("note") or "").rstrip(".") == said:
            return {**data, "note": None, "only_ignored": True}
        return data

    @model_validator(mode="before")
    @classmethod
    def way_is_gone(cls, data):
        if isinstance(data, dict) and (data.get("ask_way") or data.get("way") == "pull_request"):
            return {**data, "pr_offered": True}
        return data

    name: str
    into: str | None = None
    conflicts: list[str] = Field(default_factory=list)
    dirty: list[str] = Field(default_factory=list)
    note: str | None = None
    # The project's origin is on GitHub: the card offers Open pull request.
    pr_offered: bool | None = Field(None, exclude_if=lambda value: not value)
    taken_in: str | None = Field(None, exclude_if=lambda value: value is None)
    started: str | None = Field(None, exclude_if=lambda value: value is None)
    not_taken: str | None = Field(None, exclude_if=lambda value: value is None)
    on_top: str | None = Field(None, exclude_if=lambda value: value is None)
    taken_out: str | None = Field(None, exclude_if=lambda value: value is None)
    cut_short: Literal["by_user", "cut_off", "unfinished"] | None = Field(
        None, exclude_if=lambda value: value is None
    )
    made_ignored: list[str] = Field(default_factory=list, exclude_if=lambda value: not value)
    only_ignored: bool | None = Field(None, exclude_if=lambda value: not value)
