"""An agent's work that waits for the Orchestrator's take_in (0.2.0), said as the measured texts
say it (`take_in_texts`): the facts under its report (`facts_line`), each later turn's list of
work still waiting (`waiting_line`), and why take_in leaves a piece on its card (`held_why`).
Plain data in, text out: the records are read where they are kept (`take_in_mixin`) - but for what a
take_in of a name nothing waits under is told (`nothing_in`)."""

import contextlib
import hashlib
import itertools
import os
import re
import sys
import time
import unicodedata
from collections.abc import Collection, Iterable
from datetime import datetime, timedelta
from functools import partial
from itertools import pairwise
from pathlib import Path, PurePosixPath

from sqlalchemy import func, literal_column, or_, select

from app import git
from app.agent.merge import _as_branch, _few, closed_gone
from app.agent.not_applied import GONE_WHOLE as GONE_WHOLE
from app.agent.not_applied import MEANWHILE
from app.agent.take_in_texts import (
    BEGAN_FACT,
    BRANCH_OVER_USERS_LEAD,
    BRANCH_USERS_LEAD,
    BRANCH_YOURS_LEAD,
    CLICK_ONLY,
    COMMIT_NOT_YOURS,
    COMMIT_UNSEEN,
    FILES_MANY,
    FILES_ONE,
    GIT_IGNORES,
    IN_FOLDER,
    IN_THE_WAY,
    IN_THE_WAY_BOTH,
    IN_THE_WAY_MIXED,
    IN_THE_WAY_UNSURE,
    IN_THE_WAY_YOURS,
    IN_WORKTREE,
    LOCK_FACT,
    MAY,
    MERGED_OVER,
    NAMED_AGAIN,
    NAMED_FACT,
    NEW_BRANCH,
    NOT_MERGED,
    NOT_ON_IT,
    NOT_OPENED,
    NOTHING_WAITS,
    ON_BRANCH,
    ON_CARD,
    ONLY_IGNORED,
    OWN_ENV,
    STEERS_FACT,
    STORED_WORD,
    TAKE_BACK,
    TAKE_BACK_FIRST,
    TELL_SHUT,
    USERS_CARD,
    USERS_DISCARDS,
    USERS_MERGE,
    USERS_TAKES,
    USERS_WHY,
    WAITING_HEAD,
    WAITING_LINE,
    WAITS_FACTS,
    WAITS_FOR_USER,
    WORKTREE_KEPT,
    WORKTREE_STAYS,
)
from app.agent.words import AGENT_TERMINAL, SECRET_IN_COPY, SECRET_NOT_SHOWN
from app.db.models import Agent, Command, Conversation, FileChange, Merge, Project, Run
from app.git.merge import GIT_OWN
from app.judge import masking
from app.workspace import INSTRUCTION_FILES, _name, copies, secret_in_branch, standing_names
from app.workspace.project_view import UNREAD_FOLDERS

TAKEN_ALONE = ("ready", "merged")  # (a file KOLONİ takes in with nobody asked)
# What steers later agents and goes in on take_in like any file, said in its facts (`steering`): an
# instruction file, a file under .github - never .claude, .git, .koloni or a secret.
STEERS = INSTRUCTION_FILES | {".github"}
# A lockfile at the project root: taken in as any file, said after MERGED (`merged_facts`).
ROOT_LOCKS = frozenset(
    {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "uv.lock", "poetry.lock"}
)
SAID_MOST = 300  # characters of the user's words kept beside a take-in
TASK_MOST = 80  # characters of an agent's task its waiting line shows
NAME_MOST = 120  # characters of a path KOLONİ's own sentence names to a model (`paths_said`)
# In the facts, where the user stopped the work's agent or the one it worked for (G38, live: the
# Orchestrator took the half-done branch in, in the same answer): a fact, not a lock - its card's
# `branch["by_user"]` (`take_in_mixin._branch_waits`).
BY_USER_FACT = "the user stopped it before it finished"
# ...and where its agent stopped otherwise before it finished (the answer's Stop, an error, a limit,
# KOLONİ's own stop): the Orchestrator cannot know it from its list (`branch["unfinished"]`).
UNFINISHED_FACT = "its agent stopped before it finished"
# ...and where KOLONİ closed, or died, under it (`branch["cut_off"]`).
CUT_OFF_FACT = "its agent was cut off as KOLONİ closed: the work so far may be half done"
# take_in of a name no waiting card bears (G25, live: "WAITS: nothing named ... Nothing was taken
# in: tell the user it waits on its card" five times - no reason, and a card it named had been
# withdrawn as its agent went on): so, plainly, and what does wait, by the handle take_in wants.
NOTHING_NAMED = "WAITS: {why}, so nothing was taken in. {now}"
WENT_ON = (
    "{name}'s card was withdrawn when its agent went on with new work (message_agent): its work "
    "waits under a new handle - listed below once it waits"
)
STILL_AT_WORK = "{name} is still at work: its work waits once it is done."
WAITS_NOW = "What waits now, each by the name take_in wants: {handles}."
NONE_WAITS = "No work waits to be taken in now."
# ...where the name is on a kept card of the user's (`USERS_CARD`, G56): what to do with that fact.
TELL_KEPT = "Tell the user it waits there."
# ...and, nothing waiting for take_in, the chat's other kept cards of the user's (`USERS_CARD`).
KEPT_NOW = "Nothing waits for take_in now; {cards}."
HELD_KEY = re.compile(r"#[0-9a-f]{32}")  # (a held path as its card keeps it: `held_key`)
# A finished branch's look (`_branch_ready`): nothing on it to merge, nothing in its worktree.
NOTHING_TO_MERGE = "nothing to merge"
# A branch with no start on record (none since starts were kept): kept on a card all the same.
NO_START = "its branch has no start on record: git cannot say what it would merge"
# A waiting branch's card whose worktree folder and branch were both deleted by hand: closed when
# it is next looked at (F3b-4b: `gone_whole`).


def from_ref(project: Path, tree: Path, record: dict) -> copies.Copy | None:
    """C18: a waiting branch's copy whose worktree folder is gone (deleted by hand), from its
    card's record alone (`waiting_branch`), while git still has its branch: its merge needs no
    worktree (`git.merge_branch`) and takes the branch only at the tip its card shows
    (`card_closed.MOVED`). None where the folder is there (unread: only to discard), or the branch
    is gone too."""
    if os.path.lexists(tree) or git.branch_tip(project, record["branch"])[0] is None:
        return None
    return _as_branch(copies.Copy(project, tree, {}, {}, {}, git=True), record)


def gone_whole(session, merge: Merge, project: Path) -> str | None:
    """F3b-4b: a waiting branch's card whose worktree folder AND branch are both gone - closed
    (`closed_gone`), so it stands in no take_in's way by name. Why; None for any other card.
    Nothing is deleted: nothing is left to delete."""
    name = (merge.branch or {}).get("name")
    if not ((merge.taken or {}).get("waits") and isinstance(name, str) and merge.kept_in):
        return None
    if os.path.lexists(merge.kept_in) or git.branch_tip(project, name) != (None, True):
        return None  # (its folder there, its branch there, or git did not say)
    closed_gone(merge, why := GONE_WHOLE.format(branch=name))
    return why


def counted(files: list[dict]) -> list[dict]:
    """The files that are the agent's change: not one git ignores, which is never kept."""
    return [one for one in files if one.get("note") != copies.IGNORED]


def files_said(files: list[dict]) -> str:
    n = len(counted(files))
    return FILES_ONE if n == 1 else FILES_MANY.format(n=n)


def place(branch: str | None, folder: str | None = None) -> str:
    """Where work waits; `folder`: its worktree, where nothing of it is committed."""
    if branch and folder:
        return IN_FOLDER.format(branch=branch, folder=masking.masked(folder))
    return ON_BRANCH.format(branch=branch) if branch else ON_CARD


def nothing_in(session, cid: str, name: tuple, at: tuple, handles: list[str]) -> str:
    """`nothing_named` from the records of chat `cid`: `name` (as named, casefolded, its handle or
    None) - its handle's card withdrawn as its agent went on (a go-on's: no files, no folder,
    `_waiting_back`) - and the agents of that name at work in `at` (the turn's chain, the chat's
    agents past their answer)."""
    named, key, handle = name
    olds = select(Merge).join(Run, Run.id == Merge.run_id).where(Run.conversation_id == cid)
    went = handle is not None and any(
        old.status == "discarded" and not (old.files or old.kept_in)
        for old in session.scalars(olds.where(Merge.id.startswith(handle)))
        if (old.taken or {}).get("waits")
    )
    busy = _busy(session, key, at)
    kept = session.execute(
        select(Merge, Agent.name)
        .join(Run, Run.id == Merge.run_id)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(
            Run.conversation_id == cid, Merge.status == "interrupted", Merge.kept_in.is_not(None)
        )
        .order_by(Merge.created_at)
    ).all()
    cards = [  # (the user's kept cards: never take_in's - `_waiting` lists those that wait)
        (who.casefold(), users_card(who, card.files, card.kept_in, (card.taken or {}).get("why")))
        for card, who in kept
        if not (card.taken or {}).get("waits")
    ]
    mine = [said for who, said in cards if who == key]
    others = [said for who, said in cards if who != key]
    return nothing_named(named, went, busy, handles, (mine, others))


def _busy(session, key: str, at: tuple) -> list[str]:
    """The agents of that name (casefolded) at work, in `nothing_in`'s `at`."""
    found = session.scalars(
        select(Agent.name).where(
            or_(Agent.run_id.in_(at[0]), Agent.id.in_(at[1])),
            Agent.depth > 0,
            Agent.status.not_in(AGENT_TERMINAL),
        )
    )
    return [one for one in dict.fromkeys(found) if one.casefold() == key]


def went_in(session, chain: list[str], key: str, handle: str | None = None) -> Merge | None:
    """The newest card of an agent of that name (casefolded) - of that handle, where one names it -
    the Orchestrator decided earlier in this turn's chain (taken in, sent, discarded); None for
    none."""
    found = session.execute(
        select(Merge, Agent.name)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(func.json_type(Merge.taken) == "object", Merge.status.in_(("applied", "discarded")))
        .order_by(Merge.decided_at.desc())
    ).tuples()
    return next(
        (
            merge
            for merge, name in found
            if (merge.taken or {}).get("run") in chain
            and (merge.taken or {}).get("by") == "orchestrator"
            and name.casefold() == key
            and (handle is None or merge.id.startswith(handle))
        ),
        None,
    )


def newer_than(session, cid: str, key: str, done: Merge, at: tuple) -> bool:
    """Whether an agent of that name has work newer than its piece `done`: on a card - the user's
    too, a worktree that could not be read - or under way (`at`, as `nothing_in`'s)."""
    kept = session.execute(
        select(Merge.created_at, Agent.name)
        .join(Run, Run.id == Merge.run_id)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(
            Run.conversation_id == cid, Merge.status == "interrupted", Merge.kept_in.is_not(None)
        )
    ).tuples()
    since = done.decided_at or done.created_at
    return any(made > since and name.casefold() == key for made, name in kept) or bool(
        _busy(session, key, at)
    )


def stays_said(commit: dict) -> list[str]:
    """Of a merged, or sent, card's notes, that its worktree is there still: for take_in. All of
    one put in with no commit: which of the user's files hold the agent's text now, too."""
    says = tuple(one.partition("{")[0] for one in (WORKTREE_KEPT, WORKTREE_STAYS))
    put = commit.get("state") == "put_in"
    notes = [one for one in commit.get("notes") or [] if put or one.startswith(says)]
    return [f"{masking.masked(one)}." for one in notes]


def tell_shut(files: list[dict]) -> list[str]:
    """`TELL_SHUT` of a merged, or sent, card's files that stayed out unopened (`left_out`)."""
    shut = [one["path"] for one in files if (one.get("note") or "").startswith(NOT_MERGED)]
    return [TELL_SHUT.format(files=paths_said(shut))] if shut else []


def lost_with(tree: Path) -> str | None:
    """What a merged, or sent, branch's worktree holds that would go with it: `git.unsaved`, or a
    repository inside with files in it, of whose own edits git says nothing (`_unsaved_names`).
    None: nothing but commits and what git ignores - or no worktree at all (C18's). Blocking."""
    if not tree.exists():
        return None
    return git.unsaved(tree) or ", ".join(_unsaved_names(tree)) or None


def left_out(tree: Path, files: dict[str, dict], holds: str | None) -> list[str]:
    """A merged, or sent, card's note of its worktree, kept for what git did not commit (`holds`:
    `lost_with`), with those files by name - one that holds a secret by none; [] where nothing
    keeps it. Of `files`, one that waited to be opened (`copies.SHUT`) says that it stayed out:
    nothing looks at it again. Blocking."""
    for one in files.values():
        if one.get("note") == copies.SHUT:
            one["note"] = NOT_MERGED + (IN_WORKTREE if holds else "")
    if not holds:
        return []
    hidden = [path for path, one in files.items() if one.get("note") == SECRET_IN_COPY]
    names = [path for path in _unsaved_names(tree) if path != "?"]
    shown = [path for path in names if not held_name(path, hidden)]
    told = [paths_said(shown)] if shown else []
    told += [SECRET_NOT_SHOWN] if len(shown) < len(names) else []
    which = f" ({'; '.join(told)})" if told else ""
    return [WORKTREE_KEPT.format(folder=tree, files=which)]


def gone_but(copy: copies.Copy) -> str:
    """`unopened` of a worktree that went with nothing to merge, and where it stays: such a folder
    cannot be deleted."""
    if not copy.unread or not copy.root.exists():
        return unopened(copy)
    folder = masking.masked(str(copy.root))
    return f"{unopened(copy)} {WORKTREE_STAYS.format(folder=folder)}."


def unopened(copy: copies.Copy) -> str:
    """`NOT_OPENED` of what the last look at a finished agent's worktree could not open."""
    closed = [*copy.unread, *copy.shut_files]
    return NOT_OPENED.format(files=paths_said(closed)) if closed else ""


def takes_in(files: list[dict]) -> bool:
    """Whether a kept card offers Take in: a file of it is ready (as the page's card counts)."""
    return any(one.get("state") == "ready" for one in counted(files))


def users_card(name: str, files: list[dict], folder: str | None, why: str | None = None) -> str:
    """`USERS_CARD` of a kept card that is no waiting branch's: its agent, files, folder (masked, as
    read_status says it) and what the card offers - and why it is there, where that is on record."""
    offers = USERS_TAKES if takes_in(files) else USERS_DISCARDS
    card = USERS_CARD.format(
        name=name, files=files_said(files), folder=masking.masked(folder or ""), offers=offers
    )
    return USERS_WHY.format(card=card, why=cleaned(why, 300)) if why else card


def nothing_named(
    named: str,
    went: bool,
    busy: list[str],
    handles: list[str],
    kept: tuple[list[str], list[str]] = ([], []),
) -> str:
    """`NOTHING_NAMED`: `named`'s card was withdrawn as its agent went on (`went`), or none bears
    it - or its work is on a kept card of the user's (`kept`: those of that name, then the chat's
    others, each `users_card`); the agents of that name still at work (`busy`); the `handles` of
    what waits."""
    mine, others = kept
    why = "; ".join(mine) or (WENT_ON if went else NOTHING_WAITS).format(name=named)
    now = [STILL_AT_WORK.format(name=one) for one in busy] + ([TELL_KEPT] if mine else [])
    if handles:
        now.append(WAITS_NOW.format(handles=", ".join(handles)))
    elif others:
        now.append(KEPT_NOW.format(cards="; ".join(others)))
    elif not mine:
        now.append(NONE_WAITS)
    return NOTHING_NAMED.format(why=why, now=" ".join(now))


def paths_said(paths: list[str]) -> str:
    """Paths as a model is told them in KOLONİ's own sentence: each on one line, masked, no
    control character, cut at `NAME_MOST` - the first of them (`_few`)."""
    return _few([cleaned(path, NAME_MOST) for path in paths])


def cleaned(said: str, most: int) -> str:
    """Words of anyone's (a path, a commit's subject) in KOLONİ's own sentence: on one line,
    masked, nothing that does not print (a control, a bidi mark), cut at `most`."""
    one = "".join(ch for ch in masking.masked(" ".join(said.split())) if ch.isprintable())
    return one if len(one) <= most else one[: most - 1] + "…"


Writes = dict[str, list[tuple[str, str | None, str | None]]]


def _own_of(cid: str, *columns):
    """The chat Orchestrator's own writes in the project as a query of `columns` (the path and the
    time first), oldest first."""
    return (
        select(FileChange.path, FileChange.created_at, *columns)
        .join(Run, Run.id == FileChange.run_id)
        .join(Agent, Agent.id == FileChange.agent_id)
        .where(
            Run.conversation_id == cid,
            FileChange.status == "applied",
            Agent.depth == 0,  # (in the project itself: a sub-agent's are on its branch)
            # (not an attached file a user's tick saved, before 0.2.4: the user's)
            FileChange.after_from.is_(None) | FileChange.tool_call_id.is_not(None),
        )
        .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
    )


def _put_in(session, cid: str) -> list[tuple]:
    """What KOLONİ put into the project for the chat with no commit (`on_top`), taken in by the
    Orchestrator or by the card's button, each file as `_own_of` gives a write: (path, time, kind,
    before, after digests, and where its texts are: the project's folder, the commits before and
    after). None once it is undone: its card has no such step then."""
    found = session.execute(
        select(Merge.decided_at, Merge.commit, Merge.branch, Project.root_path)
        .join(Run, Run.id == Merge.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .join(Project, Project.id == Conversation.project_id)
        .where(Run.conversation_id == cid, Merge.status == "applied")
        .order_by(Merge.decided_at)
    ).tuples()
    return [
        (
            one["path"],
            when,
            "create" if one["was"] is None else "delete" if one["now"] is None else "modify",
            one["was"],
            one["now"],
            (Path(root), str(commit["since"]), str((branch or {}).get("tip"))),
        )
        for when, commit, branch, root in found
        # (`put`: none on a card of before 0.2.5)
        for one in (commit or {}).get("put") or []
    ]


def _in_time(puts: list[tuple], writes: Iterable[tuple]) -> list[tuple]:
    """Both, oldest first: of one time, what was put in first (an edit comes after its take_in)."""
    return sorted([*puts, *writes], key=lambda one: one[1])


def _put_text(root: Path, commit: str, path: str, sha: str | None) -> str | None:
    """The text of a file put in, by its digest: as `commit` holds it, checked out or as stored
    (`held_as`); None where git no longer has it, or it is no text."""
    for way in (True, False) if sha else ():
        with contextlib.suppress(git.Refused, UnicodeDecodeError):
            held = git.blob_at(root, commit, path, 2**20, filters=way)
            if held is not None and hashlib.sha256(held).hexdigest() == sha:
                return held.decode("utf-8")
    return None


def own_writes(factory, cid: str | None) -> Writes:
    """The chat Orchestrator's own writes in the project, and what KOLONİ put there for the chat
    with no commit (`_put_in`), by `path_key`: (kind, before, after digests), oldest first - none
    for None (the user's own click)."""
    writes: Writes = {}
    if cid is None:
        return writes
    columns = (FileChange.kind, FileChange.before_sha, FileChange.after_sha)
    with factory() as session:
        found = _in_time(_put_in(session, cid), session.execute(_own_of(cid, *columns)).tuples())
        for path, _at, kind, before, after, *_texts in found:
            writes.setdefault(path_key(path), []).append((kind, before, after))
    return writes


def own_texts(factory, cid: str, path: str) -> list[tuple]:
    """`own_writes` of one file, each with its texts as kept and how it was recorded: (kind, before,
    after digests, before, after text, origin - "cli": what the watcher saw change while a CLI
    worked, which can be the user's own save; `told_changes.TOLD` where the CLI said exactly that;
    what was put in is KOLONİ's own doing, each of its texts read from git only as it is called),
    oldest first (`own_stage`)."""
    columns = (
        FileChange.kind,
        FileChange.before_sha,
        FileChange.after_sha,
        FileChange.before_content,
        FileChange.after_content,
        FileChange.origin,
    )
    with factory() as session:
        writes = session.execute(_own_of(cid, *columns)).tuples().all()
        puts = _put_in(session, cid)
    key = path_key(path)
    texts = [
        (name, when, kind, was, now)
        + (partial(_put_text, root, since, name, was), partial(_put_text, root, tip, name, now))
        + ("koloni",)
        for name, when, kind, was, now, (root, since, tip) in puts
        if path_key(name) == key
    ]
    return [one[2:] for one in _in_time(texts, writes) if path_key(one[0]) == key]


# Since when the chat's commands count, and the files that held someone else's uncommitted change as
# its answer began, by `path_key` (`_changed_before`); None: not known.
Began = tuple[datetime, set[str]] | None
# (a file's time and a command's are read from two clocks of the system: Windows' ticks ~15 ms)
CLOCKS = timedelta(milliseconds=50)


def built(factory, cid: str | None, root: Path, paths: Iterable[str], began: Began) -> set[str]:
    """K365: of `paths`, the build output (`UNREAD_FOLDERS`) a command of the chat's agents wrote or
    deleted in the project since `began`. No look keeps a record of what changes in those folders,
    so by what the disk says: it held no change of others' as the answer began, and was written
    last while such a command ran - not a server, nor one of an agent in a working copy. A deleted
    one has no time of its own: its folder's stands in, the nearest one left of the build folder.
    shortcut: one the user saved, or deleted, in a build folder while a command ran is taken for
    the command's - over its whole run: minutes, or most of the turn for one a CLI has in the
    background; and any folder of such a name counts, one of hand-written files too. And what a
    command changed outside those folders is not looked at: where no record says whose it is, the
    user may have saved it in their editor meanwhile (told, as ever); a look at the project
    before and after each command could say, if that is told too often."""
    if cid is None or began is None:
        return set()
    since, dirty = began
    asked = [
        path
        for path in paths
        if (key := path_key(path)) not in dirty and UNREAD_FOLDERS & {*key.split("/")[:-1]}
    ]
    if not asked:
        return set()
    with factory() as session:
        ran = [
            ((started - CLOCKS).timestamp(), (ended + CLOCKS).timestamp())
            for started, ended, copy in session.execute(
                select(Command.started_at, Command.ended_at, Agent.copy)
                .join(Run, Run.id == Command.run_id)
                .join(Agent, Agent.id == Command.agent_id)
                .where(
                    Run.conversation_id == cid,
                    Command.started_at >= since,
                    Command.ended_at.is_not(None),
                    Command.keep_running.is_(False),
                )
            )
            if (copy or {}).get("state") not in ("own", "parent")
        ]
    return {path for path in asked if any(a <= _written(root, path) <= b for a, b in ran)}


def made_in_answers(factory, cid: str, root: Path, paths: Iterable[str], began: Began) -> set[str]:
    """Of `paths`, changed as an answer of the chat begins, those last written since `began` while
    an earlier one ran, or a command of its agents between two: the chat's own, left uncommitted.
    Not one that held someone else's change before that, whoever wrote it last."""
    if began is None:
        return set()
    since, dirty = began
    with factory() as session:
        times = select(Run.started_at, Run.ended_at).where(
            Run.conversation_id == cid, Run.started_at.is_not(None), Run.ended_at >= since
        )
        commands = (
            select(Command.started_at, Command.ended_at)
            .join(Run, Run.id == Command.run_id)
            .where(
                Run.conversation_id == cid,
                Command.started_at >= since,
                Command.ended_at.is_not(None),
                Command.keep_running.is_(False),
            )
        )
        ran = [
            ((started - CLOCKS).timestamp(), (ended + CLOCKS).timestamp())
            for asked in (times, commands)
            for started, ended in session.execute(asked)
        ]
    return {
        path
        for path in paths
        if path_key(path) not in dirty and any(a <= _written(root, path) <= b for a, b in ran)
    }


def _written(root: Path, path: str) -> float:
    """When `path` was last written or made, or the nearest folder left of a deleted one - 0.0 where
    its whole build folder is gone: the folder over it changes with any other file. (Made too: one
    copied with its old time, as a build copies a picture on Windows, was made later.)"""
    at = root / path
    while at != root and not os.path.lexists(at):
        at = at.parent
    if at != root / path and not UNREAD_FOLDERS & {*path_key(str(at.relative_to(root))).split("/")}:
        return 0.0
    try:
        seen = at.lstat()
    except OSError:
        return 0.0
    made = seen.st_birthtime if sys.platform == "win32" else seen.st_ctime
    return max(seen.st_mtime, made)


def in_the_way(factory, cid: str | None, dirty: list[str], root: Path, began: Began = None) -> str:
    """Why a merge waits for uncommitted files (`dirty`, in project `root`): told to take_in of chat
    `cid`, a file whose every uncommitted change is the chat Orchestrator's own (`_whose_now`) is
    its own to commit - not one only seen to change while its CLI worked, maybe the user's save
    (`own_stage.watched`: told as not known) -, the rest the user's; None (the user's own click) -
    all the user's. `began`: as `built` takes it. Reads git: called off the event loop."""
    by = _whose_now(factory, cid, root, dirty, began)
    yours, mixed, theirs, unsure = ([path for path in dirty if by[path] == one] for one in WHOSE)
    holds = "holds" if len(mixed) == 1 else "hold"
    said = [IN_THE_WAY_MIXED.format(files=paths_said(mixed), holds=holds)] if mixed else []
    said += [IN_THE_WAY_UNSURE.format(files=paths_said(unsure))] if unsure else []
    if yours and theirs:
        said.insert(0, IN_THE_WAY_BOTH.format(yours=paths_said(yours), theirs=paths_said(theirs)))
    elif yours or theirs:
        said.insert(
            0, (IN_THE_WAY_YOURS if yours else IN_THE_WAY).format(files=paths_said(yours or theirs))
        )
    return "; ".join(said)


WHOSE = ("yours", "mixed", "theirs", "unsure")


def _whose_now(
    factory, cid: str | None, root: Path, paths: list[str], began: Began = None
) -> dict[str, str]:
    """Whose the uncommitted change of each of `paths` is (`whose`, since HEAD) - a file the chat
    wrote that is not wholly its own looked at closer, as digests alone cannot say it (its own
    writes committed, the user's lines in the file all the while): "mixed" where a change of its own
    is not in HEAD yet, "theirs" where none is, "unsure" where that cannot be told, or the looks
    took over `own_stage.MOST_SECONDS`; what a command of the chat's built (`built`) is "yours".
    Blocking: it reads git."""
    from app.agent import own_lines, own_stage  # (it imports this module)

    writes = own_writes(factory, cid)
    by = {path: whose(root, path, writes.get(path_key(path))) for path in paths}
    others = [path for path, one in by.items() if one != "yours"]
    by |= dict.fromkeys(built(factory, cid, root, others, began), "yours")
    until = time.monotonic() + own_stage.MOST_SECONDS
    for path in [one for one in paths if by[one] != "yours" and writes.get(path_key(one))]:
        left = None
        if cid is not None and time.monotonic() <= until:
            token = own_lines.UNTIL.set(until)
            left = own_stage.left(root, path, own_texts(factory, cid, path))
            own_lines.UNTIL.reset(token)
        by[path] = {True: "mixed", False: "theirs", None: "unsure"}[left]
    for path in paths:  # (one only seen to change while its CLI worked: maybe the user's save)
        if cid and by[path] == "yours" and own_stage.watched(factory, cid, root, path):
            by[path] = "unsure"
    return by


def lead_look(factory, cid: str, copy: copies.Copy, look: dict) -> tuple[dict, str | None]:
    """G108: take_in's look (`look`) of a branch begun from the folder as it was (`copy`'s
    snapshot): what that snapshot held uncommitted in a file its agent changed ("yours": still not
    committed, "over": committed since) - where that was wholly the chat Orchestrator's own writes
    (`whose`, from the snapshot's parent to it), nobody's uncommitted work is under it: an "over"
    one holds nothing (its "own_over": `_merge_asks` asks nothing for it), the merge goes as any
    other's. And what take_in is told in its own terms where the card's note is about those files
    (`BRANCH_ON_YOURS`, `BRANCH_OVER_YOURS`): its words, "" where the holds were all let go (the
    card's note is then nothing for take_in), None where its note is not theirs. "over" itself
    stays: the card keeps its own words. Blocking: it reads git."""
    snapshot, root = copy.snapshot_sha, copy.project
    paths = [*(look.get("yours") or []), *(look.get("over") or [])]
    if not paths or not snapshot:
        return look, None
    writes = own_writes(factory, cid)
    own = {
        path
        for path in paths
        if whose(
            root,
            path,
            writes.get(path_key(path)),
            f"{snapshot}^",
            held_as(root, snapshot, path) or set(),
        )
        == "yours"
    }
    over = look.get("over") or []
    # ("own_over": the holds let go, said above the answer once it merged - `merged_over`)
    look = {**look, "own_over": [one for one in over if one in own]}
    held = [one for one in over if one not in own]
    if yours := look.get("yours") or []:
        said = BRANCH_YOURS_LEAD if set(yours) <= own else BRANCH_USERS_LEAD
        return look, said.format(files=paths_said(yours))
    if not over or look.get("drift") or look.get("special"):
        return look, None
    return look, BRANCH_OVER_USERS_LEAD.format(files=paths_said(held)) if held else ""


def and_lead(named: str | None, lead: str | None) -> str | None:
    """take_in's first call of a branch that holds files named like secrets (`NAMED_TOLD`, `named`)
    and began over uncommitted edits (`lead_look`'s words, `lead`): both said in one call, so its
    next one after its commit goes in - or, where the work waits for the user's Merge
    (`USERS_MERGE`), with no next call of take_in told. `named` alone where there is no `lead`
    (or "": let go)."""
    if named and lead and lead.endswith(USERS_MERGE):
        named = named.removesuffix(NAMED_AGAIN)
    return f"{named}; and {lead}" if named and lead else named


def merged_over(name: str, files: list[str], sha: str) -> str:
    """`MERGED_OVER`: KOLONİ's line where take_in merged a branch over uncommitted changes it took,
    by its record, for the chat Orchestrator's own (`lead_look`'s "own_over")."""
    return MERGED_OVER.format(name=name, files=paths_said(files), sha=sha[:12])


def not_yours(
    factory, cid: str | None, root: Path, paths: list[str], began: Began = None
) -> list[tuple[str, str]]:
    """G109: of `paths`, those staged whole now (all of their change staged: of one staged in part
    KOLONİ cannot tell whose lines are staged) whose change is not wholly the chat Orchestrator's
    own writes (`_whose_now`, `began`) - a file it never wrote too: each with whose it is ("mixed",
    "theirs", "unsure").
    Blocking: it reads git."""
    seen = git.state(root)
    if seen is None:
        return []
    staged = {path_key(one["path"]) for one in seen["staged"]}
    staged -= {path_key(one["path"]) for one in seen["changed"]}
    ask = [path for path in paths if path_key(path) in staged]
    by = _whose_now(factory, cid, root, ask, began)
    return [(path, one) for path, one in by.items() if one != "yours"]


MOST_COMMITS = 20  # (an answer's commits looked at, and files of each)


def commits_not_yours(
    factory,
    cid: str,
    root: Path,
    head: str | None,
    koloni: set[str],
    told: Collection[str] = (),
    unseen: dict[str, str] | None = None,
    began: Began = None,
) -> str | None:
    """G109 (b): KOLONİ's line at an answer's end (`COMMIT_NOT_YOURS`) for each commit made in the
    project since it began at `head` - a commit as HEAD's reflog says it ("commit: ..."; never a
    merge, a revert, a cherry-pick, a pull, nor KOLONİ's own merge of a branch, `koloni`) - that
    holds a file whose change in it is both the chat Orchestrator's own writes and others'
    ("mixed", `whose` from the commit's parent: the live case), or one the chat never wrote
    ("theirs") beside a file it did ("yours" or "mixed") in the same commit - a sweep (`git commit
    -am`, `git add -A`) of others' work with its own; a commit of files the chat never wrote alone
    (a plain "commit my changes") is said nothing - and that is on disk as
    committed - or of one the git tool's commit
    already said so of (`told`, its first 12: looked at as it was made, staged whole) - and, for
    a commit the tool said held staged changes it did not see staged (`unseen`: its first 12 ->
    the files as it said them), `COMMIT_UNSEEN`. None where none.
    Only a file that held someone else's change as the answer began (`began`; not known: none). Any
    other was changed in it, often by a command no record names - a PDF it printed, a program it
    built, a script's edit -, and was said to be the user's 21 times of 21 in our trials.
    shortcut: what the user saves while the answer runs and it then commits is not said; look at
    the files before and after each command if that is missed.
    shortcut: a file changed again after a commit made otherwise is not looked at (whose lines
    went in cannot be told), nor one staged and then changed before the tool's commit, nor a
    commit with no reflog (`core.logAllRefUpdates` off), nor past a commit's first
    `MOST_COMMITS` files - and the user's own commit meanwhile, or one another chat's CLI made in
    its own shell, is taken as this answer's; tell them apart (by the commands' times) if users
    are misled."""
    from app.agent import own_stage  # (it imports this module)

    try:
        exe, folder = git.repository(root)
        logged = git._reflog(folder / "logs" / "HEAD")
        since = [*itertools.takewhile(lambda one: one[0] != head, reversed(logged))]
        if head is not None and len(since) == len(logged):
            return None  # (where the answer began is not in the reflog: nothing to tell from)
        span = f"{head}..HEAD" if head else "HEAD"
        code, out, _said = git._in(root, exe, "rev-list", "--no-merges", "-n", "200", span)
        # (a commit with no parent - by git, not the reflog's word: an amended first one is "amend")
        roots = git._in(root, exe, "rev-list", "--max-parents=0", "-n", "200", span)
        detached = git._in(root, exe, "symbolic-ref", "-q", "HEAD")[0] != 0
    except git.Refused:
        return None
    kept = set(out.decode("ascii", "replace").split()) if code == 0 else set()
    # (oldest first; still in HEAD's history - not one taken back since)
    made = {sha: says.partition(": ")[2] for sha, says in reversed(since) if _a_commit(says)}
    first = set(roots[1].decode("ascii", "replace").split()) if roots[0] == 0 else set()
    writes = own_writes(factory, cid)
    lines = []
    # (`koloni`: whole, or the first 12 the git tool says)
    known = {one[:12] for one in koloni}
    for sha in [one for one in made if one in kept and one[:12] not in known][:MOST_COMMITS]:
        subject = cleaned(made[sha], 72)
        if files_said := (unseen or {}).get(sha[:12]):
            said = COMMIT_UNSEEN.format(sha=sha[:12], subject=subject, files=files_said)
            lines.append(taken_back(said, sha, sha in first, detached))
        by = {
            path: (now, whose(root, path, writes.get(path_key(path)), f"{sha}^", now))
            for path in (git._reverted(root, exe, sha) or [])[:MOST_COMMITS]
            if (now := held_as(root, sha, path))
        }
        before = {path for path in by if path_key(path) in (began[1] if began else ())}
        # (a file the chat never wrote is said where the commit holds one it did: swept in beside)
        beside = any(one != "theirs" or path not in before for path, (_now, one) in by.items())
        files = [
            path
            for path, (now, one) in by.items()
            if path in before
            and (one == "mixed" or (beside and one == "theirs"))
            and (
                copies.digest(root / path) in now
                or sha[:12] in told
                # (staged with own beside one staged whole: only its own changes went in)
                and not own_stage.alone(root, path, own_texts(factory, cid, path), sha)
            )
        ]
        if files:
            said = COMMIT_NOT_YOURS.format(sha=sha[:12], subject=subject, files=paths_said(files))
            lines.append(taken_back(said, sha, sha in first, detached))
    return "\n".join(lines) or None


def taken_back(said: str, sha: str, first: bool, detached: bool = False) -> str:
    """`said` with its way back for a repository's first commit, which has no `~1`
    (`TAKE_BACK_FIRST`) - none where HEAD is `detached`: `update-ref -d HEAD` deletes HEAD itself
    there, and git sees no repository after it; as it is for any other."""
    back = TAKE_BACK.format(sha=sha[:12])
    if not first:
        return said
    if not detached:
        return said.replace(back, TAKE_BACK_FIRST)
    kept = re.sub(r"\s*(- i|I)f they were yours and not ready, $", "", said.replace(back, ""))
    return kept.rstrip(" .") + "." if kept.strip() else ""


def _a_commit(says: str) -> bool:
    """Whether a reflog entry is a commit of what was staged: "commit: ...", an amend, a first
    one - not a merge's own commit."""
    return says.startswith(("commit:", "commit (amend):", "commit (initial):"))


def held_as(root: Path, at: str, path: str) -> set[str | None] | None:
    """The digests of `path` as commit `at` holds it - as checked out and as stored ({None}: not
    there). G107: a write's `before_sha` is of the bytes on disk, where an agent or an editor may
    have left LF while git checks the file out CRLF (`core.autocrlf`): either is what the commit
    holds, and two exact digests never make two contents alike. None where it is not known: git
    refuses, or it is there and was not read (over 2 MiB) - never "yours" then."""
    try:  # (over a write's 1 MiB: never equal)
        blobs = [git.blob_at(root, at, path, 2**21, filters=way) for way in (True, False)]
        if None in blobs:  # (not there - or there, not read: over 2 MiB in a form, git did not say)
            exe, _folder = git.repository(root)
            if git._in(root, exe, *git.UNASKED, "cat-file", "-e", f"{at}:{path}")[0] == 0:
                return None
    except git.Refused:
        return None
    return {hashlib.sha256(blob).hexdigest() if blob is not None else None for blob in blobs}


def whose(
    root: Path,
    path: str,
    writes: list[tuple[str, str | None, str | None]] | None,
    at: str = "HEAD",
    now: set[str | None] | None = None,
) -> str:
    """Whose `path`'s change since commit `at` is, by the Orchestrator's `writes` (kind, before,
    after, oldest first): "yours" where the file now (`now`: its digests; else as on disk) is
    what an unbroken chain of them left - its first began from what `at` holds (or made a file it
    has not), each next from what the one before left: no change of anyone else's before,
    between or after them; writes before that chain are in `at` already. "mixed" where the chat
    wrote to it since `at`, or it is as a write of the chat's left it, but not so; "theirs" else.
    shortcut: a CLI's writes are what the watcher saw change while it worked (`observe_mixin`),
    which can be the user's own save in their editor - the texts ask the model to look at the
    diff; upgrade when the CLIs' own write events name their files."""
    start = held_as(root, at, path) if writes else None
    if start is None or writes is None:
        return "theirs"
    now = {copies.digest(root / path)} if now is None else now
    reached: set[str | None] = set()
    was, live = None, False
    for kind, before, after in writes:
        live = before in start or (live and before == was)
        was = None if kind == "delete" else after
        if live:
            reached.add(was)
    if now & reached:
        return "yours"
    return "mixed" if reached or now & {after for _kind, _before, after in writes} else "theirs"


def path_key(path: str) -> str:
    """A path as git names it, compared: `\\` as `/`, no `./`, NFC, casefolded, each part without
    the dots and spaces Windows drops at its end (`cfg.txt.` is `cfg.txt` there) - one held back
    is held under every spelling of it."""
    named = unicodedata.normalize("NFC", path.replace("\\", "/"))
    while named.startswith("./"):
        named = named[2:]
    return "/".join(part.rstrip(" .") or part for part in named.split("/")).casefold()


def held_key(path: str) -> str:
    """A path held back, as its card keeps it: a hash of its `path_key` - a name may hold a
    secret's value, which no row keeps. One that is a key already is itself."""
    if HELD_KEY.fullmatch(path):
        return path
    return "#" + hashlib.sha256(path_key(path).encode("utf-8", "surrogatepass")).hexdigest()[:32]


def held_name(path: str, held) -> bool:
    """Whether `path` is one of `held` (paths, or their `held_key`s), however either is spelt."""
    return held_key(path) in {held_key(one) for one in held}


def clashes_said(files: list[dict], branch: str | None, clash: list[str] | None) -> str:
    """The facts' {clashes}: of a branch, the files git does not put together with the project's
    (`clash`) - never its files' own states, which an older restart stamped as a copy's (G55);
    of a card with no branch, the files the project changed too."""
    if clash:
        return paths_said(clash)
    return "none" if branch else clashes_of(files)


def clashes_of(files: list[dict]) -> str:
    """The files the project changed too where the two clash; "none"."""
    clash = [one["path"] for one in files if one["state"] == "conflict"]
    return paths_said(clash) if clash else "none"


TAKEN_OUT_FACT = "the user took it back out of the project (Undo)"
IN_COMMITS_FACT = ", whose commits still hold its changes to {files}"


def stopped(state: dict) -> str:
    """The facts' {stopped}, from a card's branch state: that the user took it back out (`on_top`:
    "taken_out"); else `BY_USER_FACT` where the user stopped the
    work's agent or the one it worked for (`by_user`), `CUT_OFF_FACT` where KOLONİ's end cut it off
    (`cut_off`), `UNFINISHED_FACT` where it stopped otherwise before it finished (`unfinished`); ""
    where it finished."""
    if state.get("taken_out"):
        still = IN_COMMITS_FACT.format(files=state["in_commits"]) if state.get("in_commits") else ""
        return f"; {TAKEN_OUT_FACT}{still}"
    if state.get("by_user"):
        return f"; {BY_USER_FACT}"
    if state.get("cut_off"):
        return f"; {CUT_OFF_FACT}"
    return f"; {UNFINISHED_FACT}" if state.get("unfinished") else ""


def facts_line(
    name: str,
    files: list[dict],
    branch: str | None,
    may: str,
    clash: list[str] | None = None,
    stopped_said: str = "",
    folder: str | None = None,
):
    """`WAITS_FACTS`: under the agent's report, where its work waits (`folder`: as `place`'s).
    `clash`: of a branch, the files git does not put together with the project's; `stopped_said`:
    `stopped`'s words."""
    return WAITS_FACTS.format(
        name=name,
        files=files_said(files),
        place=place(branch, folder),
        clashes=clashes_said(files, branch, clash),
        stopped=stopped_said,
        may=may,
    )


def waiting_line(
    name: str,
    task: str | None,
    files: list[dict],
    branch: str | None,
    may: str,
    clash: list[str] | None = None,
    stopped_said: str = "",
    folder: str | None = None,
) -> str:
    """`WAITING_LINE`: a piece of an earlier turn, in the list each turn's instructions hold
    (`clash`, `stopped_said`, `folder`: as `facts_line`'s)."""
    first = masking.masked(" ".join((task or "").split()))
    task = first if len(first) <= TASK_MOST else first[: TASK_MOST - 1] + "…"
    return WAITING_LINE.format(
        name=name,
        task=task or "its task",
        files=files_said(files),
        place=place(branch, folder),
        clashes=clashes_said(files, branch, clash),
        stopped=stopped_said,
        may=may,
    )


def new_branch_said(session, cid: str, named: str, made: copies.Copy | None) -> str:
    """What spawn_agent answers of the new branch its agent works on (`made`), and of the chat's
    work that waits on other branches: seen live, a repair of such work was given to an agent on a
    new branch, which found nothing to repair. "" where it has none, or goes on on its own
    (`named` in full: `_branch_again`)."""
    from app.agent.take_in_mixin import _handle_of, _waiting  # (it imports this module)

    if made is None or not made.branch or not made.start or named.startswith(git.BRANCH_PREFIX):
        return ""
    work = ", ".join(
        f"{state['name']} ({_handle_of(merge, agent)}, {files_said(merge.files)})"
        for merge, agent in _waiting(session, cid)
        if (state := merge.branch or {}).get("name")
    )
    said = NEW_BRANCH.format(branch=made.branch, into=made.start[0])
    return said + (NOT_ON_IT.format(work=work) if work else "")


def waiting_block(lines: list[str]) -> str:
    return "\n".join([WAITING_HEAD, *lines]) if lines else ""


def held_why(files: list[dict], but: Collection[str] = ()) -> str | None:
    """Why take_in leaves a piece on its card, all of it: a file KOLONİ would not take with nobody
    asked - a clash with the project's own change, one refused (a secret, a path through a link),
    left out, a file that stands over later turns (its card's note) - each reason once with its
    files, a secret's file by none; a stored "on the user's word" said as their click
    (`CLICK_ONLY`). None where every file goes in by itself; one that could not be opened
    (`copies.SHUT`) keeps none of the others. `but`: paths left out - an instruction file or a file
    under .github, which take_in puts in like any other (`steering`)."""
    by: dict[str, list[str]] = {}
    hidden = 0
    for one in counted(files):
        if one["state"] == "applied" or one["state"] in TAKEN_ALONE and not one.get("note"):
            continue
        if one["path"] in but or one.get("note") == copies.SHUT:
            continue
        if one.get("note") == SECRET_IN_COPY:
            hidden += 1
            continue
        why = one.get("note") or (MEANWHILE if one["state"] == "conflict" else one["state"])
        by.setdefault(why.replace(STORED_WORD, CLICK_ONLY), []).append(one["path"])
    told = [f"{paths_said(paths)}: {why}" for why, paths in by.items()]
    told += [SECRET_NOT_SHOWN] if hidden else []
    return "; ".join(told) or None


def steering(files: list[dict], project: str | Path | None) -> list[str]:
    """The paths of a piece's files that steer later agents only as an instruction file or a file
    under `.github` does (`STEERS`): what take_in puts in on the Orchestrator's judgement like any
    file, its facts naming it (`STEERS_FACT`; the owner, 18 Dec 2026). Decided from each path and
    where it leads in the project now - never from its card's note, which old cards word
    otherwise: every standing name in it one of `STEERS`, no `..`, no link on the way (a link may
    lead to `.git/hooks`). A file in a clash, refused or left out is not one: it stays a hold.
    Blocking."""
    return [
        one["path"]
        for one in counted(files)
        if one["state"] in TAKEN_ALONE
        and project is not None
        and _steers(Path(project), one["path"])
    ]


def clause_of(files: list[dict], project: str | Path | None, why: str | None, state: dict) -> str:
    """What a piece's facts say of taking it in - one clause at every level and in every turn, so
    the line and the tool never disagree: `WAITS_FOR_USER` where its card is the user's alone
    (`why`), or where its instruction files (`steering`) stand beside another hold - or beside what
    a branch's merge never takes unasked, its `special` (git's own reading of the tree, a link, a
    submodule); else `MAY` - after `STEERS_FACT` where it changes an instruction file or a file
    under .github, and `NAMED_FACT` where its branch holds files named like secrets: facts, the
    judgement the model's. Before either, `BEGAN_FACT` where its branch began from the user's
    uncommitted work (the state's "snapshot"), what of its own stays out (`left_said`). Blocking: a
    few paths followed in the project."""
    began = [BEGAN_FACT] if state.get("snapshot") else []
    began += left_said(state)
    steer, others = steer_holds(files, project)
    special = state.get("special") or []
    others = (others if steer else None) or (paths_said(special) if special else None)
    if others or why:
        return " ".join([*began, WAITS_FOR_USER])
    said = began + ([STEERS_FACT.format(files=paths_said(steer))] if steer else [])
    # (a fact, no hold: take_in names them once, then it is the Orchestrator's - `NAMED_TOLD`)
    said += [NAMED_FACT.format(files=paths_said(named))] if (named := state.get("named")) else []
    return " ".join([*said, MAY])


def left_said(state: dict) -> list[str]:
    """What an agent wrote that git leaves out of its branch, as said: a .env to run the app with
    (`OWN_ENV`), anything else (`ignored_said`)."""
    stays = state.get("stays")
    env = OWN_ENV.format(files=paths_said(stays)) if stays else ""
    return [said for said in (env, state.get("ignored")) if said]


def ignored_made(copy: copies.Copy, but: Collection[str]) -> list[str]:
    """What an agent made in its branch's worktree that git ignores there: a whole folder by its
    name. Not `but`, what was brought in for it, nor installed packages and caches, which every
    run makes. Where git does not say, "?": it counts as there. For a thread."""

    def made(path: str) -> bool:
        if path in but or PurePosixPath(path).name.casefold() in copies.NEVER_TAKEN:
            return False
        at = copy.root / path
        files = (one for one in at.rglob("*") if not one.is_dir()) if at.is_dir() else [at]
        return any(not copy.is_brought(one.relative_to(copy.root).as_posix()) for one in files)

    found = git.listed(copy.root, "--others", "--ignored", "--directory")
    # (A folder that holds only such ones is listed too, right before them.)
    listed = ["?"] if found is None else found
    holds = {
        path for path, after in pairwise(listed) if path[-1:] == "/" and after.startswith(path)
    }
    return [path for path in listed if path not in holds and made(path)]


def picture(copy: copies.Copy) -> tuple[str | None, list[tuple], list[tuple], list[tuple]] | None:
    """A branch's worktree as it is now: its branch's commit, and by size and times each file git
    has there that is not as committed, each new to it, then each it ignores - no cache, link of
    KOLONİ's or file brought in, as `ignored_made`. Two alike: nothing was written, deleted or
    renamed in between. None: git did not say. For a thread."""
    own = {path for path in copy.links if copies._is_link(copy.root / path)}

    def seen(names: list[str]) -> list[tuple]:
        found: list[tuple] = []
        for at in (copy.root / name for name in names if name not in own):
            for file in at.rglob("*") if at.is_dir() else [at]:
                path = file.relative_to(copy.root)
                if file.is_dir() or copies.under(path.parts, copies.NEVER_TAKEN):
                    continue
                if copy.is_brought(path.as_posix()):
                    continue
                times: tuple = ()  # (deleted, and that not committed)
                with contextlib.suppress(OSError):
                    now = file.lstat()
                    times = now.st_size, now.st_mtime_ns, now.st_ctime_ns
                found.append((path.as_posix(), *times))
        return sorted(found)

    (changed, new), ignored = _unsaved(copy.root), ignored_made(copy, own)
    if "?" in changed or "?" in ignored:
        return None
    tip = git.branch_tip(copy.project, copy.branch or "")[0]
    return tip, seen(changed), seen(new), seen(ignored)


def ignored_said(copy: copies.Copy, made: list[str], merges: object) -> str:
    """`ignored_made`, as said (`GIT_IGNORES`; `ONLY_IGNORED` where nothing `merges`)."""
    said = GIT_IGNORES if merges else ONLY_IGNORED
    folder = masking.masked(str(copy.root))
    return said.format(files=paths_said(made), folder=folder) if made else ""


def is_env(path: str) -> bool:
    """A `.env`, `.env.local` ... by its name: what an app is tried with, never a key's own file."""
    name = PurePosixPath(path).name.casefold()
    return name == ".env" or name.startswith(".env.")


def merged_facts(paths: list[str], project: str | Path | None) -> str:
    """What MERGED says of the paths a take_in brought in: a root lockfile (`LOCK_FACT`), a file
    that steers agents (`STEERS_FACT`); "" for neither. Blocking: a few paths followed."""
    locks = [path for path in paths if path.casefold() in ROOT_LOCKS]
    steer = [path for path in paths if project is not None and _steers(Path(project), path)]
    said = [LOCK_FACT.format(files=paths_said(locks))] if locks else []
    return " ".join(said + ([STEERS_FACT.format(files=paths_said(steer))] if steer else []))


def steer_holds(files: list[dict], project: str | Path | None) -> tuple[list[str], str | None]:
    """`steering`'s paths, and what else holds the piece on its card (`held_why` of the rest)."""
    steer = steering(files, project)
    return steer, held_why(files, but=steer)


def unheld(
    files: dict[str, dict], steer: list[str] | None, project: str | Path | None
) -> dict[str, dict]:
    """A waiting branch's files as take_in's merge sees them: its instruction files and files under
    .github (`steer`, as take_in found them) wait no more - only where they still are ones, as the
    branch holds them now (`steering`). A new mapping: `files` stay as they are, what a refused
    merge's card shows again. Blocking."""
    opened = set(steer or ()) & set(steering(list(files.values()), project))
    return {path: {**one, "note": None} if path in opened else one for path, one in files.items()}


def steers_named(path: str) -> bool:
    """`steering`'s look at a path's own words: the file itself an instruction file, or under
    `.github` - each standing name in it one of `STEERS`, an instruction file's name only as its
    last part -, no `..`, no secret's name (`secret_in_branch`: a plain copy never held a new
    file by it), none git reads the tree by (`GIT_OWN`: the merge's `special`), not under
    `.github/hooks` (`scripts/measure_take_in.py` says its facts by this alone)."""
    parts = re.split(r"[\\/]", path)
    names = [_name(part) for part in parts]
    standing = standing_names(parts)
    # shortcut: .github/hooks is click-only until measured whether a CLI KOLONİ starts runs hooks
    # from it; open it then
    hooks = (".github", "hooks") in itertools.pairwise(names)
    return (
        bool(standing)
        and set(standing) <= STEERS
        and not INSTRUCTION_FILES & set(names[:-1])
        and ".." not in parts
        and not hooks
        and not secret_in_branch(path)
        and names[-1] not in GIT_OWN
    )


def _steers(project: Path, path: str) -> bool:
    parts = re.split(r"[\\/]", path)
    if not steers_named(path):
        return False
    try:
        led = os.path.normcase(str((project / path).resolve()))
        return led == os.path.normcase(str(project.resolve().joinpath(*parts)))
    except (OSError, ValueError, RuntimeError):
        return False


def said_kept(said: str | None) -> str | None:
    """The user's words take_in relied on, as kept: masked, on one line, cut - model text. None
    where nothing of it can be read (blank, or only marks no font draws: a zero-width space)."""
    if not said or not any(unicodedata.category(ch)[0] in "LNPS" for ch in said):
        return None
    line = masking.masked(" ".join(said.split()))
    return line if len(line) <= SAID_MOST else line[: SAID_MOST - 1] + "…"


def _unsaved_names(tree: Path) -> list[str]:
    """`_unsaved`, both together."""
    changed, new = _unsaved(tree)
    return sorted({*changed, *new})


def _unsaved(tree: Path) -> tuple[list[str], list[str]]:
    """What a worktree holds that is not committed, by name (`git status`, no filter run): each
    file changed - and each repository inside with files in it (`git.gitlinks`), whose own changes
    git is not asked for -, and each new to git. "?" where git does not say: it counts as holding.
    """
    try:
        exe, _folder = git.repository(tree)
        code, out, _said = git._in(
            tree,
            exe,
            *git.UNASKED,
            "status",
            "--porcelain=v1",
            "-z",
            "--untracked-files=all",
            "--ignore-submodules=dirty",
            "--no-renames",
            seconds=git.SHORT_SECONDS,
            **git.UNASKED_ENV,
            **git._no_filters(tree, exe, git.SHORT_SECONDS),
        )
        inside = git.gitlinks(tree) if code == 0 else None
        if inside is None:
            return ["?"], []
        # (an empty folder: a submodule nobody set up here)
        kept = {path for path in inside if os.path.isdir(tree / path) and os.listdir(tree / path)}
    except (git.Refused, OSError):
        return ["?"], []
    found = [one for one in out.decode("utf-8", "surrogateescape").split("\0") if len(one) > 3]
    new = {entry[3:] for entry in found if entry.startswith("??")}
    return sorted({entry[3:] for entry in found if entry[:2] != "??"} | kept), sorted(new)


def clashes_now(copy: copies.Copy, card: dict) -> list[str]:
    """The files a waiting branch clashes in with the one its card (`Merge.branch`) was made for,
    looked at now as take_in does: the card may be from before another agent's work went in. Where
    the project is on another branch, or git does not say, the card's word stands."""
    with contextlib.suppress(git.Refused):
        look = git.branch_look(copy.project, copy.branch or "", copy.start, copy.snapshot_sha)
        if look["into"] == card.get("into"):
            return look["conflicts"]
    return card.get("conflicts") or []


def unsaved_work(copy: copies.Copy) -> str | None:
    """`git.unsaved` of a branch's worktree, KOLONİ's own links in it (`Copy.links`: the project's
    `.venv`, `node_modules`) not counted: git on POSIX sees a link as a file, which a folder's
    pattern (`.venv/`) does not ignore - no work of an agent's. None only where git lists names and
    every one is such a link, still a link on disk (a file an agent put in its place is work); an
    answer with no list (a merge under way, git did not say) stands. For a thread.
    shortcut: where something else is unsaved too, git's count names the links with it."""
    said = git.unsaved(copy.root)
    if said is None or not copy.links:
        return said
    names = _unsaved_names(copy.root)
    own = {path for path in copy.links if copies._is_link(copy.root / path)}
    counted = said.split(" ", 1)[0] == str(len(names))  # (git's count of these very names)
    return None if counted and names and set(names) <= own else said
