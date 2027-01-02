"""A copy's files against the project's: merging one file (`_merge_file`), what a Take in card
shows and keeps on record (`kept_on_record`, `_kept_files`), and recovery at start-up
(`recover_copies`, `recover_interrupted`).

Its code reads `_merge_file` here; `AgentRunner` reads the one `app.agent` imports. A test that
replaces it patches both.
"""

import contextlib
import hashlib
import os
import re
import shutil
import time
from collections.abc import Callable, Collection, Mapping
from datetime import datetime
from itertools import pairwise, zip_longest
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import and_, literal_column, or_, select

from app import git
from app.agent.bring_mixin import HELD_BROUGHT, learn_again
from app.agent.chain import work_let_go
from app.agent.ctx import TERMINAL
from app.agent.not_applied import gone_said, shown_on
from app.agent.words import (
    AGENT_TERMINAL,
    MAX_PATHS_TOLD,
    NO_TRIGGER_ALLOWS,
    OPEN,
    SECRET_IN_COPY,
    STEERS_NOTE,
    USERS_WORD_ONLY,
)
from app.checked import request_kept
from app.db.models import (
    Agent,
    Command,
    Conversation,
    Discussion,
    Event,
    FileChange,
    Merge,
    Message,
    Project,
    Question,
    Run,
    ToolCall,
    WebRequest,
    now,
)
from app.llm.told_changes import BESIDE, apart, edited
from app.toolbox import web
from app.workspace import (
    MAX_WRITE_BYTES,
    NOT_WRITTEN_UNATTENDED,
    Workspace,
    WorkspaceError,
    _name,
    copies,
    for_change,
    in_trees,
    sha256_text,
    standing_asks,
    stands_over_later_turns,
    unified_diff,
)
from app.workspace.changes import _current_sha, made_by
from app.workspace.project_view import hooks_folder

# Why a file both sides changed is asked about as a whole, not merged line by line.
NO_DIFF = "there is no diff to show of it, and the project holds another file there"
# A file of a kept card changed in the project since: never taken, nor merged (K3b-2) - the card
# says the user copies it by hand; its note says the state alone.
BY_HAND = "changed in the project since"

# A card shows the diffs of this many of a branch's files; the rest by name.
# shortcut: one git each (`git.branch_diffs`); one `git diff` split by file for hundreds of files.
MOST_BRANCH_DIFFS = 30

MAX_PLANNED_BYTES = 1024 * 1024  # larger files are asked about in words, not as a diff


def _planned_edit(target: Path, tool: str, given: dict) -> tuple[str | None, str] | None:
    """What a file holds and what it would hold after one of Claude Code's own edits,
    when that can be worked out from the request (a whole write, a single replacement);
    None when it cannot."""
    try:
        if target.is_file() and target.stat().st_size > MAX_PLANNED_BYTES:
            return None
        before = target.read_bytes().decode("utf-8") if target.is_file() else None
    except (OSError, UnicodeDecodeError):
        return None
    if tool == "Write" and isinstance(given.get("content"), str):
        return before, given["content"]
    after = edited(before, given) if tool == "Edit" and before is not None else None
    return None if after is None else (before, after)


def _as_dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _text_of(target: Path) -> tuple[bool, str | None]:
    """A file's text, as a change record keeps it: (True, None) for a file that is not
    there, and (False, None) for one no record can hold - not text, or too large."""
    if not target.is_file():
        return True, None
    try:
        data = target.read_bytes()
        if len(data) > MAX_WRITE_BYTES:
            return False, None
        return True, data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return False, None


def _side(place: Path | None) -> tuple[str | None, bool, str | None]:
    """One side of a file, from one read of it: its digest as `copies.digest` gives it
    (`copies.OUTSIDE` for a place behind a link, which is not read), whether a change
    record can hold it, and its text."""
    if place is None:
        return copies.OUTSIDE, False, None
    try:
        if place.is_symlink() or place.is_junction() or not place.is_file():
            return None, True, None
        data = place.read_bytes()
    except OSError:
        return "unreadable", False, None
    digest = hashlib.sha256(data).hexdigest()
    if len(data) > MAX_WRITE_BYTES:
        return digest, False, None
    try:
        return digest, True, data.decode("utf-8")
    except UnicodeDecodeError:
        return digest, False, None


def _merge_file(
    copy: copies.Copy,
    path: str,
    base: dict[str, str] | None = None,
) -> dict | None:
    """One file a working copy changes, as its card shows it: how it stands against the project, and
    the diff from what the project holds now to what the copy holds - None where that is not text.
    "shown": the digests of the two, of the very bytes the diff and the state were made from - Apply
    writes over nothing else. None for a file the copy does not change. Nothing is read through a
    link that leads out of the project or of the copy: such a file is "refused", and says so; so is
    one that held a secret given in the turn when its copy was kept (`Copy.secret_held`), or that
    holds one now - as UTF-8 or UTF-16 bytes, in a file of any text or size, or in its name
    (`_secret_in`); its diff is not made. `base`: as `Copy.state`.

    A file the project changed too is a "conflict" of the two files as wholes, never merged nor
    taken (K3b-2): the user copies it by hand from the card's folder (`BY_HAND`)."""
    (there, as_text, before), (here, is_text, after) = (
        _side(copy.there(path)),
        _side(copy.here(path)),
    )
    found = copy.state(path, base, (there, here))
    if found is None:
        return None
    kind, state = found
    # (Its text is not shown, nor taken: it would be on record whole.)
    held = path in copy.secret_held or _secret_in(copy, path, seen=after)
    if held:
        state = "refused"
    diff = added = removed = None
    if state in ("ready", "conflict") and as_text and is_text:
        diff, added, removed = unified_diff(before, after or "", path)
    why = {
        "refused": SECRET_IN_COPY if held else copies.OUTSIDE,
        # (First: what git ignores is not kept, outside a part copy's part too.)
        "left_out": copies.IGNORED
        if copy.ignored(path)
        else copies.NOT_IN_PART
        if not copy.holds(path)
        else copies.NOT_OFFERED,
    }
    # Why such a file waits on the card at every level (nobody watching: refused instead).
    standing = stands_over_later_turns(Workspace(copy.project), path)
    one: dict = {
        "path": path,
        "kind": kind,
        "state": state,
        "diff": diff,
        "additions": added,
        "deletions": removed,
        "note": why.get(state) or standing and _standing_note(copy.project, path, standing),
        "shown": [there, here],
        # Compared with the project alone: the card says so, and does not say "meanwhile".
        **({"two_way": True} if copy.two_way else {}),
    }
    if state == "conflict" and not copy.two_way:  # (two_way: it only differs - the card says so)
        held = kind == "new" and copy.git and copy.ignored(path)  # (never the copy's: no "since")
        one.update(whole=True, note=copies.NOT_HELD if held else one["note"] or BY_HAND)
    return one


def _files_on_record(changes: list[FileChange], state: str, note: str) -> list[dict]:
    """The files of a working copy as its change records name them, for where the copy
    itself cannot be looked at: each path once, in path order, with no diff."""
    kinds: dict[str, str] = {}
    for change in changes:
        new = change.kind == "create" and change.path not in kinds
        kinds[change.path] = (
            "deleted"
            if change.kind == "delete"
            else "new"
            if new or kinds.get(change.path) == "new"
            else "changed"
        )
    return [
        {
            "path": path,
            "kind": kind,
            "state": state,
            "diff": None,
            "additions": None,
            "deletions": None,
            "note": note,
        }
        for path, kind in sorted(kinds.items())
    ]


def _branch_files(
    copy: copies.Copy, look: dict, held: Mapping[str, str] | None = None
) -> dict[str, dict]:
    """What a branch changed (`look`, `git.branch_look`'s) as a card shows a copy's
    files: each with its diff from where the two parted - the first `MOST_BRANCH_DIFFS`, none
    of a secret (`git.branch_diffs`), and none of a file git does not diff as text. A file that
    waits for the user's word as Take in has it - one that stands over later turns, but an
    instruction file alone (`standing_asks`) - says why in its note: no such branch is merged
    unasked; an instruction file or one under .github by its own path (`waiting._steers`, never a
    folder named so: `AGENTS.md/x.sh` is a plain file) says the fact alone. `held`:
    files not committed, each with why (a secret given this turn, the project's own file
    there; `Copy.shut_files` too) - refused, as Take in refuses them; one the branch has all the
    same (an agent's own commit) is shown as the branch holds it.
    For a thread."""
    from app.agent.waiting import _steers  # (it imports this module)

    listed = list(look["files"].items())
    try:
        # (From the snapshot it began from - the user's uncommitted work is not the branch's.)
        diffs = git.branch_diffs(
            copy.project,
            look.get("tip") or copy.branch or "",  # (the commit the look pinned: never moved)
            [path for path, _ in listed[:MOST_BRANCH_DIFFS] if not copy.is_brought(path)],
            at=look.get("since") or copy.snapshot_sha,
        )
    except git.Refused:
        diffs = {}
    ws, found = Workspace(copy.project), {}
    for path, letter in listed:
        lines = diffs.get(path, "").splitlines()
        hunk = next((at for at, line in enumerate(lines) if line.startswith("@@")), None)
        body = lines[hunk:] if hunk is not None and hunk >= 2 else []
        standing = stands_over_later_turns(ws, path)
        found[path] = {
            "path": path,
            "kind": {"A": "new", "D": "deleted"}.get(letter, "changed"),
            "state": "ready",
            "note": _standing_note(copy.project, path, standing)
            if standing and (standing_asks(standing) or _steers(copy.project, path))
            else None,
            "diff": "\n".join(lines[hunk - 2 :]) if body and hunk is not None else None,
            "additions": sum(line.startswith("+") for line in body) if body else None,
            "deletions": sum(line.startswith("-") for line in body) if body else None,
        }
        if copy.is_brought(path):  # (its agent committed it: held, `_commit_line`)
            found[path].update(state="refused", note=HELD_BROUGHT, diff=None)
    for path, why in {**(held or {}), **dict.fromkeys(copy.shut_files, copies.SHUT)}.items():
        found.setdefault(
            path,
            {
                "path": path,
                "kind": "changed",
                "state": "refused",
                "note": why,
                "diff": None,
                "additions": None,
                "deletions": None,
            },
        )
    return found


def _secret_forms(copy: copies.Copy, every: bool = True) -> list[bytes]:
    """The secrets given in a branch copy's turn (`Copy.secrets`) - and, with `every`, all KOLONİ
    checks (`Copy.every_secret`) - as they are looked for in bytes: UTF-8 and UTF-16-LE. Not
    `every`: what drops a branch whole (`_secret_branch_gone`) - the turn's alone."""
    known = copy.every_secret() if every else copy.secrets()
    return [form for one in known if one for form in (one.encode("utf-8"), one.encode("utf-16-le"))]


def _secret_in(copy: copies.Copy, path: str, every: bool = False, seen: str | None = None) -> bool:
    """Whether a file of a copy holds a secret given in its turn (`Copy.secrets`; `every`: all
    KOLONİ checks - a branch's own commit) as UTF-8 or UTF-16 bytes, in a file of any text or size
    or none, or in its name: it is not taken in, nor committed - git would keep it. Its name, and
    `seen` - its text as read already, to be shown or recorded -, are looked at first; a file that
    cannot be read while there is a secret to look for holds one."""
    place, forms = copy.here(path), _secret_forms(copy, every)
    if any(form in path.encode() or form in (seen or "").encode() for form in forms):
        return True
    try:
        data = place.read_bytes() if forms and place and place.is_file() else b""
    except OSError:
        return True  # (unread, it may hold one: held, as Take in fails closed)
    return any(form in data for form in forms)


def _made_in(copy: copies.Copy | None, live: copies.Copy | None = None) -> list:
    """Conditions that keep only the records of a line made in this copy - not in a copy of the same
    agent's kept for the user before this one was made, nor in `live`, the copy it works in
    now, where this is another (a kept one). Nothing to say of a copy loaded from disk.
    shortcut: two kept copies of one agent (a new copy that stopped too) are told apart by
    neither - Apply on one takes the other's records of the same path; put the copy's folder
    on each record if that is ever seen."""
    where = [FileChange.created_at >= copy.made_at] if copy is not None and copy.made_at else []
    if live is not None and live is not copy and live.made_at:
        where.append(FileChange.created_at < live.made_at)
    return where


def _few(paths: list[str]) -> str:
    """Paths as an agent is told them: the first `MAX_PATHS_TOLD`, and how many more."""
    more = len(paths) - MAX_PATHS_TOLD
    return ", ".join(paths[:MAX_PATHS_TOLD]) + (f" and {more} more" if more > 0 else "")


def kept_on_record(
    session,
    folder: Path,
    line: list[str],
    why: str,
    always: bool = False,
) -> Merge | None:
    """Put a working copy that is left on disk on record as that: what of it was on its
    way into the project is "interrupted", with where the copy is, and each file that
    is not in the project says so too. `line`: the agent whose copy it is, then the
    agents below it that changed files in it. `why`: what broke it off. None, and
    nothing changed, for a copy that holds nothing of theirs the project lacks - unless
    `always`: the copy is kept whatever is on record of it. Its change records stay
    "in_copy": that is where the changes are."""
    changes = (
        session.scalars(
            select(FileChange)
            .where(*made_by(line), FileChange.status == "in_copy")
            .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
        ).all()
        if line
        else []
    )
    # This folder's, whoever's (a go-on's too); else the agent's interrupted one (before folders).
    older = and_(Merge.kept_in.is_(None), Merge.status.in_(("pending", "interrupted")))
    merge = session.scalar(
        select(Merge)
        .where(or_(Merge.kept_in == str(folder), and_(Merge.agent_id.in_(line[:1]), older)))
        .order_by(Merge.kept_in.is_(None))
    )
    if merge is None and not (changes or (always and line)):
        return None
    note = f"{why}: its files are kept in {folder}"
    if merge is None:
        merge = Merge(
            run_id=session.get_one(Agent, line[0]).run_id,
            agent_id=line[0],
            files=_files_on_record(changes, "refused", note),
        )
        session.add(merge)
    elif not _branch_waits(merge):  # (G55: a waiting branch's files are its branch's, git merges)
        # Until the copy is looked at again (`_show_kept`), nothing of it can be taken.
        merge.files = [
            one if one["state"] == "applied" else {**one, "state": "refused", "note": note}
            for one in merge.files
        ]
    if merge.status != "interrupted":
        merge.status, merge.decided_at = "interrupted", now()
    merge.kept_in = str(folder)
    return merge


def _branch_waits(merge: Merge) -> bool:
    """Whether a card is a finished branch's that waits (`taken.waits`, a branch on it, with the
    commit it began from: a refused commit's card has none, and no Merge - as
    `take_in_mixin.waiting_branch` reads it): its files are what the branch changes, as its card was
    made - never compared as a plain copy's, file by file with the project (whether it merges is
    git's to say, at its Merge)."""
    return bool((merge.taken or {}).get("waits") and (merge.branch or {}).get("start"))


def _waits_watched(session, copy: copies.Copy, run: Run) -> bool:
    """Whether a kept copy is a waiting branch's (`_branch_waits`) of a turn somebody watched: a
    start does not look at it (`recover_copies`) - its Merge looks at the branch again, for its
    asks and the secrets KOLONİ knows then. Only a turn nobody watched has a hold of the look's
    own (`_shown_at_start`)."""
    if not copy.branch or run.unattended:
        return False
    cards = session.scalars(select(Merge).where(Merge.kept_in == str(copy.root)))
    return any(map(_branch_waits, cards))


def _shown_at_start(merge: Merge, fresh: dict[str, dict]) -> None:
    """A kept card as a start looked at its folder (`recover_copies`): a plain copy's as it holds
    now (`_show_kept`). A waiting branch's - of a turn nobody watched, or one whose agent's record
    no longer names its tree (`_kept_branch`, looked at as a plain copy): no other is looked at
    (`_waits_watched`) - keeps its branch's files - a file the project changed since is git's to
    merge, never stamped a copy's "conflict" (G55) - but takes every file the look holds back
    for a reason of its own ("refused": a protected path, a secret, a link): its Merge never
    brings a path its card refuses (`_held_back`)."""
    if not _branch_waits(merge):
        _show_kept(merge, fresh)
        return
    held = {path: one for path, one in fresh.items() if one["state"] == "refused"}
    files = {one["path"]: one for one in merge.files}
    merge.files = [one for _path, one in sorted({**files, **held}.items())]


def _no_diff_no_trust(one: dict) -> None:
    """A kept copy's file that has no diff to show: its label is all the card says of
    it, and what the copy was made from is only what its folder says (a command could
    have rewritten it). Wherever the project holds another file there, it is a conflict
    of the two files as wholes: whose is taken is the user's to say."""
    there, here = one["shown"]
    if one["state"] == "ready" and one["diff"] is None and there not in (None, here):
        one.update(state="conflict", whole=True, note=one["note"] or NO_DIFF)


def _kept_files(copy: copies.Copy, unattended: bool) -> dict[str, dict]:
    """What a kept copy holds that the project lacks, as a card shows it: each file as
    it stands against the project now, with its diff - from one look at the copy.
    `unattended`: it is of a turn nobody watched - what no trigger lets such a turn
    change stays refused, also now that somebody looks."""
    ws, fresh = Workspace(copy.project), {}
    for path, _kind, _state in copy.changes():
        one = _merge_file(copy, path)
        if one is None:
            continue
        _no_diff_no_trust(one)
        name = stands_over_later_turns(ws, path) if unattended else None
        if name and one["state"] in OPEN:
            one["state"], one["note"] = "refused", NO_TRIGGER_ALLOWS.format(name=name)
        fresh[path] = one
    return fresh


def as_shown(files: dict[str, dict], how: bool = False) -> dict[str, list]:
    """What a card shows of the files it still asks about, as digests. `how`: and how each stands
    (a file asked about another way with the same digests)."""
    return {
        path: [*(one.get("shown") or ()), *((one["state"], one.get("whole")) if how else ())]
        for path, one in files.items()
        if one["state"] in OPEN
    }


def _moved(copy: copies.Copy, files: dict[str, dict]) -> list[str]:
    """The files a kept card would take ("ready") of which a side is no longer as the card shows
    it: Take in all takes none of the card then (`_kept_taken`)."""
    return [
        path
        for path, one in files.items()
        if one["state"] == "ready" and tuple(one.get("shown") or ()) != copy.sides(path)
    ]


def not_as_seen(
    files: list[dict],
    seen: Mapping[str, list | None],
    keep: Collection[str] = (),
    how: bool = False,
) -> list[str]:
    """The files of a card that are not as the user saw them (`seen`: by path, `as_shown`
    of each): asked about anew, shown again, refused or gone from the card - but for one
    taken since or of which the project's own was kept, and those of `keep`."""
    now = as_shown({one["path"]: one for one in files}, how)
    done = {one["path"] for one in files if one["state"] == "applied" or _kept_the_projects(one)}
    return sorted(
        path
        for path in (seen.keys() | now.keys()) - done - set(keep)
        if list(seen.get(path) or ()) != now.get(path, [])
    )


def _standing_note(project: Path, path: str, standing: str) -> str:
    """A card's note on a file that stands over later turns (`standing`, its name): the fact alone
    of one the Orchestrator takes in on its judgement - an instruction file, a file under .github
    (`waiting._steers`) -, else why it is taken only on the user's word."""
    from app.agent.waiting import _steers  # (it imports this module)

    if standing in NOT_WRITTEN_UNATTENDED and _steers(Path(project), path):
        return STEERS_NOTE.format(name=standing, what=NOT_WRITTEN_UNATTENDED[standing])
    return USERS_WORD_ONLY.format(name=standing)


def _kept_the_projects(one: dict) -> bool:
    """Whether a file is not taken because the user said the project's own is kept."""
    return one["state"] == "refused" and one.get("chose") == "project"


def _shown_again(one: dict, fresh: dict | None) -> None:
    """A file is not as its card has it: the card says of it what holds now, and nothing
    of what it said before. (None: the copy no longer changes the file - it is left for
    `_apply` to take off the card.)"""
    if fresh is not None:
        one.clear()
        one.update(fresh)


def _show_kept(merge: Merge, fresh: dict[str, dict]) -> None:
    """Put what a kept copy holds (`_kept_files`) on its record, beside what of it is
    in the project already."""
    kept = {one["path"]: one for one in merge.files if one["state"] == "applied"}
    merge.files = [one for _path, one in sorted({**kept, **fresh}.items())]


def _kept_as(session, agent_id: str, held: Path) -> tuple[Path | None, list[str], str | None]:
    """What the records say of a kept copy in the folder `held`, for one that does not
    say what it was made from (`copies.kept`): where its files are, the paths its
    agents changed in it, and the part it was made for (None: the whole project). The tree in
    its folder, where the agent's row or a card of its says so; the folder itself - the layout
    before there were trees - where a card says that and the agent is from before a copy's tree
    went on its row. None where no record says which: what the folder holds does not, and such
    a copy is only to discard."""
    agent = session.get_one(Agent, agent_id)
    said = set(session.scalars(select(Merge.kept_in).where(Merge.agent_id == agent_id)))
    said.add((agent.copy or {}).get("tree"))
    recorded = list(
        session.scalars(
            select(FileChange.path).where(
                *made_by(_line_on_record(session, agent_id)),
                FileChange.status == "in_copy",
            )
        )
    )
    part = ((agent.copy or {}).get("parts") or {}).get(str(held / copies.TREE))
    if str(held / copies.TREE) in said:
        return held / copies.TREE, recorded, part
    if str(held) in said and "tree" not in (agent.copy or {}):
        return held, recorded, part
    return None, recorded, part


def work_of(session, agent_id: str) -> str:
    """The agent whose work one goes on with: itself, where it has a card; else the last before it
    that has one - one that changed nothing left none, and its work where it was (`_still_left`)."""
    one = session.get(Agent, agent_id)
    while one is not None:
        if session.scalar(select(Merge.id).where(Merge.agent_id == one.id).limit(1)):
            return one.id
        one = session.get(Agent, one.continues_id) if one.continues_id else None
    return agent_id


def waiting_branch(merge: Merge) -> dict | None:
    """A waiting branch's record on its card (`_kept_for_lead`), as `_kept_branch` gives a kept
    copy's - {"branch", "start", "snapshot", "tip"}. None for any other card, and for one whose
    record is not of KOLONİ's own shape: no branch of `git.BRANCH_PREFIX`'s, no start."""
    state, start = merge.branch or {}, (merge.branch or {}).get("start")
    name, snapshot = state.get("name"), state.get("snapshot")
    if (
        not (merge.taken or {}).get("waits")
        or not isinstance(name, str)
        or not name.startswith(git.BRANCH_PREFIX)
        or not isinstance(start, list)
        or len(start) != 2
        or not all(isinstance(one, str) for one in start)
    ):
        return None
    return {
        "branch": name,
        "start": (start[0], start[1]),
        "tip": state.get("tip"),
        "snapshot": snapshot if isinstance(snapshot, str) else None,
        "card": True,  # (its Discard deletes the branch only at the tip its card shows)
        "brought": state.get("brought"),
        "brought_sha": state.get("brought_sha"),
        # (...or, moved since and its files not read again, at the tip its card said it moved to)
        "shown": state.get("moved_shown") or state.get("tip"),
    }


def _kept_branch(session, agent_id: str, held: Path) -> dict | None:
    """The branch a kept copy in the folder `held` is a worktree of, as its agent's record
    says - {"branch", "start", "snapshot", "tip"} - only where that record names this copy's tree
    (KOLONİ's own record: never the copy's `BASE_FILE`, which its agent can write). None for a copy
    of no branch, or one the record says nothing sure of."""
    record = session.get_one(Agent, agent_id).copy or {}
    branch, start, snapshot = record.get("on_branch"), record.get("start"), record.get("snapshot")
    if (
        record.get("tree") != str(held / copies.TREE)
        or not isinstance(branch, str)
        or (not branch.startswith(git.BRANCH_PREFIX))
        or not isinstance(start, list)
        or len(start) != 2
        or not all(isinstance(one, str) for one in start)
    ):
        return None
    return {
        "branch": branch,
        "start": (start[0], start[1]),
        "tip": record.get("tip"),
        "snapshot": snapshot if isinstance(snapshot, str) else None,
        "shown": record.get("shown"),  # (the commit its card shows: `_keep_copy`, a restart's)
        "brought": tuple(one for one in record.get("brought") or () if isinstance(one, str)),
        "brought_sha": record.get("brought_sha"),
    }


def _as_branch(copy: copies.Copy, record: dict | None) -> copies.Copy:
    """A kept copy loaded from disk (`copies.kept`) as the branch copy it is (`_kept_branch`;
    None: as it is): its files merge line by line from what the branch was made of
    (`Copy.started_from`) - and its git is held to its project's (`git.vouch`: both of KOLONİ's
    records, never the worktree's), wherever the worktree is."""
    if record is not None:
        git.vouch(copy.root, copy.project)
        copy.branch, copy.start, copy.snapshot_sha = (
            record["branch"],
            record["start"],
            record["snapshot"],
        )
        copy.brought = tuple(record.get("brought") or ())
        copy.brought_sha = dict(record.get("brought_sha") or {})
        learn_again(copy)
    return copy


def recover_copies(session_factory, runtime_root: Path) -> None:
    """The working copies a previous process left behind; no turn is running any more.
    One that holds what never reached the project - its card was waiting, or its agent
    was at work - is the user's: it stays on disk, without its links, on record as
    interrupted with where it is (`kept_on_record`), and its files are shown as a card
    shows them, to be taken or discarded (`AgentRunner.decide_kept`). Whether it holds
    such work the copy itself says, by what it was made from - a command's doing too;
    where that cannot be read, the change records say it, and each file of the copy
    that is not the project's is shown against that alone, as a conflict
    (`copies.kept`). The others are deleted, and what is on record of a copy that is
    not there is closed - but a waiting branch's whose branch git still has (C18: merged from
    its ref). One the Orchestrator left with work git does not hold (`left` on its
    agent's record: `_left_waiting`) stays, no card.
    A waiting branch's of a watched turn is not looked at (`_waits_watched`): it stays. A branch
    whose worktree goes here goes too, still at the commit it began from, as where an agent ends
    with nothing written, or at the one its merge took in (`_drop_empty`). (What a close or a
    crash cut off is put on its branch once the app has started: `AgentRunner.settle_cut_off`.)"""
    empty: list[tuple[str, Path, dict | None]] = []
    with session_factory() as session:
        # (C18's cards, looked at before the sweep below deletes anything: their lines stay too)
        still, kept = _on_ref(session)

        def keep(name: str, under: list[Path]) -> bool:
            held = copies.place(runtime_root, name, under)
            first = name.split("-")[0]
            line = _line_on_record(session, _last_in(session, held / copies.TREE) or first)
            if not line:
                return False
            agent = session.get_one(Agent, line[0])
            if (agent.copy or {}).get("left") == str(held / copies.TREE):  # (`_left_waiting`)
                return True  # (its work is nowhere else: the user's to copy or discard)
            run = session.get_one(Run, agent.run_id)
            project = session.get_one(
                Project, session.get_one(Conversation, run.conversation_id).project_id
            )
            tree, recorded, part = _kept_as(session, line[0], held)
            copy = fresh = None
            record = _kept_branch(session, line[0], held)
            try:
                copy = _as_branch(
                    copies.kept(
                        Path(project.root_path), runtime_root, name, tree, recorded, part, under
                    ),
                    record,
                )
                # Looked at once: whether it holds anything, and what its card shows - but a
                # waiting branch's card of a watched turn, which shows what its branch changes and
                # whose Merge looks again (G55): its look ran git for each file, minutes at start.
                fresh = (
                    None
                    if _waits_watched(session, copy, run)
                    else _kept_files(copy, run.unattended)
                )
                if fresh == {}:
                    empty.append((project.root_path, copy.root, record))
                    return False  # all it held is in the project
            except Exception:
                # Whatever is wrong with this copy, the app starts: it is kept, only to discard.
                copy = None
            # One that names what it was made from (readable or not) was not thrown away
            # (`copies.forget`): it stays whatever is on record; only a copy with a tree ever did.
            noted = os.path.lexists(held / copies.BASE_FILE)
            folder = copy.root if copy else tree or (held / copies.TREE if noted else held)
            found = kept_on_record(session, folder, line, "interrupted by a restart", always=noted)
            if found is None:
                empty.append((project.root_path, held / copies.TREE, record))
                return False
            shown_on(agent, copy)  # (a branch's: the commit its card shows, for its Discard)
            if (
                copy is None
                and tree is None
                and folder == held
                and "tree" not in (agent.copy or {})
            ):
                # No record says how it is laid out, and the folder its card now names
                # is not to say it at the next start: it stays only to discard.
                agent.copy = {**(agent.copy or {}), "tree": None}
            elif copy is not None and fresh is not None:
                _shown_at_start(found, fresh)
            kept.extend({*line, *_line_on_record(session, first)})
            session.flush()  # one made just now has its id
            still.append(found.id)
            return True

        copies.clear(runtime_root, keep)
        _drop_empty(session, empty, runtime_root)
        # git's records of KOLONİ's own worktrees whose folder is gone go, in each project an
        # agent worked on a branch of: git keeps them, locked (`git.LOCK_REASON`).
        # shortcut: a crash between `git worktree add` and its agent's record leaves that one
        # record; look in every project in git if one is ever seen to stay.
        # (Worked out once, anew since the sweep: it looks at the disk for every project known.)
        tops = git.real_tops(copies.folders(runtime_root))
        for root in set(
            session.scalars(
                select(Project.root_path)
                .join(Conversation, Conversation.project_id == Project.id)
                .join(Run, Run.conversation_id == Conversation.id)
                .join(Agent, Agent.run_id == Run.id)
                .where(Agent.copy["on_branch"].as_string().is_not(None))
            )
        ):
            with contextlib.suppress(git.Refused, OSError):
                git.forget_worktrees(Path(root), tops, runtime_root / "no-hooks")
        for change in session.scalars(
            select(FileChange).where(
                FileChange.status == "in_copy", FileChange.agent_id.not_in(kept)
            )
        ):
            change.status, change.decided_at = "discarded", now()
        for merge, root in session.execute(
            select(Merge, Project.root_path)
            .join(Run, Run.id == Merge.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .outerjoin(Project, Project.id == Conversation.project_id)
            .where(Merge.status.in_(("pending", "interrupted")), Merge.id.not_in(still))
        ).tuples():
            # (its copy deleted by hand, if a kept one - a waiting branch's: its branch too, if
            # git says so: GONE_WHOLE)
            _closed_there(merge, Path(root) if root else None)
        session.commit()


def _drop_empty(session, empty: list[tuple[str, Path, dict | None]], runtime_root: Path) -> None:
    """The branches of copies that went (`recover_copies`: project, tree, `_kept_branch`), each
    once its worktree is gone and only at a commit with no work of its own: the one it began from,
    or one its merge took in (`_merged_tips`) - a merge whose worktree could not be deleted then
    leaves both to this start."""
    for project, tree, record in empty:
        if record is None or os.path.lexists(tree):
            continue
        began = record["snapshot"] or record["start"][1]
        for at, held in ((began, None), *_merged_tips(session, project, record["branch"])):
            with contextlib.suppress(git.Refused, OSError):
                git.drop_branch(
                    Path(project),
                    tree,
                    record["branch"],
                    runtime_root / "no-hooks",
                    at=at,
                    held=held,
                )


def _merged_tips(session, project: str, branch: str) -> list[tuple[str, tuple[str, str]]]:
    """The commits at which a branch was merged, by this project's cards, where git still has the
    merge's commit in the branch it went into (each with that branch and where it is): taken back
    since (a reset, an undo), the branch alone holds the work. But for a merge that kept it (the
    user's "Keep this branch after merging": its card says so) or sent it as a pull request."""
    from app.agent import BRANCH_KEPT_HERE, BRANCH_KEPT_TOLD  # (here: it imports this)

    kept = {said.format(branch=branch) for said in (BRANCH_KEPT_HERE, BRANCH_KEPT_TOLD)}
    cards = session.scalars(
        select(Merge)
        .join(Run, Run.id == Merge.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .join(Project, Project.id == Conversation.project_id)
        .where(
            Project.root_path == project,
            Merge.status == "applied",
            Merge.branch["name"].as_string() == branch,
        )
    )
    return [
        (tip, (into, at))
        for one in cards
        if (step := one.commit or {}).get("state") == "committed"
        and not kept.intersection(step.get("notes") or [])
        and isinstance(tip := one.branch.get("tip"), str)
        and (into := one.branch.get("into"))
        and (at := git.tip_with(Path(project), into, step.get("sha")))
    ]


def _closed_there(merge: Merge, project: Path | None) -> None:
    """`closed_gone` - but where the project's own folder is not there either (its drive is away),
    a kept card's copy is not known to be gone: it stays."""
    if not (merge.kept_in and project is not None and not project.is_dir()):
        closed_gone(merge, gone_said(merge, project))


def _last_in(session, tree: Path) -> str | None:
    """The agent that worked last in a kept copy's `tree`, as the records say: one sent on in a
    later answer works in the folder of the agent it goes on from (`_waiting_back`), whose id names
    that folder."""
    return session.scalar(
        select(Agent.id)
        .where(Agent.copy["tree"].as_string() == str(tree))
        .order_by(Agent.created_at.desc(), literal_column("agents.rowid").desc())
        .limit(1)
    )


# G56 (live): KOLONİ closed - or died - while an agent worked, and its work was kept on a card of
# the user's: the chat said nothing of it. A line of KOLONİ's own, for the user (no agent reads it),
# where that work could not be put on its branch (`AgentRunner.settle_cut_off`).
CLOSED_KEPT = (
    "KOLONİ closed while {name} was at work: its changes so far are kept on a card ({folder}): "
    "Put it in or Throw it away there."
)


def closed_gone(merge: Merge, gone: str) -> None:
    """A card whose kept folder is gone, closed (`recover_copies`; F3b-4b: `waiting.gone_whole`):
    what of it is not in the project says `gone`. Nothing is deleted."""
    if merge.status == "interrupted":
        merge.files = [
            one if one["state"] == "applied" else {**one, "state": "refused", "note": gone}
            for one in merge.files
        ]
    taken = any(one["state"] == "applied" for one in merge.files)
    merge.status, merge.decided_at = "applied" if taken else "discarded", now()
    merge.kept_in = None


def _on_ref(session) -> tuple[list[str], list[str]]:
    """C18: the waiting branches' cards (`taken.waits`, a branch of KOLONİ's) whose worktree folder
    is not on disk as the app starts - deleted by hand - unless git says their branch is gone: they
    stay, merged from the branch (`waiting.from_ref`). Their ids, and the agents of their lines."""
    ids: list[str] = []
    line: list[str] = []
    for merge, root in session.execute(
        select(Merge, Project.root_path)
        .join(Run, Run.id == Merge.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .join(Project, Project.id == Conversation.project_id)
        .where(Merge.status == "interrupted", Merge.kept_in.is_not(None))
    ).tuples():
        name = (merge.branch or {}).get("name")
        if (
            (merge.taken or {}).get("waits")
            and isinstance(name, str)
            and name.startswith(git.BRANCH_PREFIX)
            and not os.path.lexists(merge.kept_in or "")
            and git.branch_tip(Path(root), name)
            != (None, True)  # (closed only where git says gone)
        ):
            ids.append(merge.id)
            line.extend(_line_on_record(session, merge.agent_id))
    return ids, line


def merged_branches(session, where) -> dict[str, str | None]:
    """The branches KOLONİ merged into the project, by take_in or a click, each with its commit, of
    the conversations `where` says. Whenever it was: an agent sent on in a later answer still names
    a branch that came in, and was deleted, in an earlier one. A name used again is as its newest
    work ended. Not one sent as a pull request, nor one put in with no commit: those are not
    merged, whatever way an old card stored."""
    newest = {
        branch["name"]: (status, commit or {})
        for branch, status, commit in session.execute(
            select(Merge.branch, Merge.status, Merge.commit)
            .join(Run, Run.id == Merge.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .where(where)
            .order_by(Merge.created_at)
        )
        if (branch or {}).get("name")
    }
    return {
        name: commit.get("sha")
        for name, (status, commit) in newest.items()
        if status == "applied" and commit.get("state") not in ("pull_request", "put_in")
    }


def _line_on_record(session, owner: str) -> list[str]:
    """An agent and the agents below it that changed files in its working copy, as the
    records have it; nothing for a name that is no agent's."""
    agent = session.get(Agent, owner)
    if agent is None:
        return []
    line = [owner]
    for below in session.scalars(
        select(Agent).where(Agent.run_id == agent.run_id).order_by(Agent.depth)
    ):
        if below.parent_agent_id in line and (below.copy or {}).get("state") == "parent":
            line.append(below.id)
    return line


# How long the turns' copies of what a look took back before 0.2.0 are kept, in days
# (`_prune_taken_back`).
TAKEN_BACK_DAYS = 14


def prune_commit_sides(runtime_root: Path, session) -> None:
    """Take away what was kept of taken files for their commit (copies of the project's files,
    kept before 0.2.0) where none will be offered by a kept card: gone, committed - or offered
    before 0.2.0, which no card offers any more - and what is kept for the Undo of a card that is
    gone (`on_top.folder_of`)."""
    with contextlib.suppress(OSError):
        for folder in (runtime_root / "commit-sides").iterdir():
            m = session.get(Merge, folder.name)
            if (m and (m.commit or {}).get("state", m.status)) != "interrupted":
                shutil.rmtree(folder, ignore_errors=True)
    with contextlib.suppress(OSError):
        for folder in (runtime_root / "put-in").iterdir():
            if folder.name.startswith("top-"):  # (a look's, maybe of a KOLONİ at work beside this)
                gone = folder.stat().st_mtime < time.time() - 86400
            else:
                gone = session.get(Merge, folder.name) is None
            if gone:
                shutil.rmtree(folder, ignore_errors=True)


def _prune_taken_back(runtime_root: Path) -> None:
    """Take away the turns' copies of what a command's look took back (before 0.2.0) older than
    TAKEN_BACK_DAYS: no look writes there now, so the folder empties itself."""
    old = time.time() - TAKEN_BACK_DAYS * 86400
    with contextlib.suppress(OSError):
        for turn in (runtime_root / "taken-back").iterdir():
            if turn.stat().st_mtime < old:
                shutil.rmtree(turn, ignore_errors=True)


def _git_parts(files: dict[str, bytes], root: Path) -> dict[str, str]:
    """What of git's folder runs at a commit, of the standing files (`standing_files`), as
    digests: its hooks all together - with the folder `core.hooksPath` names -, and its config
    (with a `.git` that is a file or a link: where git's folder is)."""
    digests = {"hooks": hashlib.sha256(), "config": hashlib.sha256()}
    folder = hooks_folder(root, files.get(".git/config"))
    for rel in sorted(files):
        top, _, rest = rel.partition("/")
        if _name(top) == ".git":
            part = "hooks" if rest and _name(rest) != "config" else "config"
        elif folder and rel.casefold().startswith(f"{folder}/".casefold()):
            part = "hooks"
        else:
            continue
        digests[part].update(b"%s\0%d\0" % (rel.encode(), len(files[rel])) + files[rel])
    return {part: digest.hexdigest() for part, digest in digests.items()}


def _digest_now(ws: Workspace, path: str) -> str | None:
    """A digest of what a project file holds now; None for a file that is not there. A
    file that cannot be read as text is like nothing an agent has seen; one too large to be
    written here is told by its size and date ("large:..."), and one that cannot be opened is
    "unreadable"."""
    try:
        target = ws.resolve(path)
        if target.is_file() and target.stat().st_size > 4 * MAX_PLANNED_BYTES:
            # Too large to be written here at all: told apart by its size and its date.
            at = target.stat()
            return f"large:{at.st_size}:{at.st_mtime_ns}"
        return sha256_text(ws.read_text_or_none(path))
    except (WorkspaceError, OSError):
        return "unreadable"


def recover_interrupted(session_factory) -> int:
    """Settle work a previous process left open; nothing is ever re-run. The number of runs marked
    interrupted."""
    restarted = "interrupted: the server restarted before this tool call finished"
    from app.agent import learn_mixin, long_command_mixin  # (they import the agent's modules)

    with session_factory() as session:
        long_command_mixin.cut_off_said(session)  # (before its calls and commands are closed here)
        learn_mixin.cut_off_said(session)
        runs = session.scalars(select(Run).where(Run.status.not_in(TERMINAL))).all()
        for run in runs:
            run.status, run.ended_at = "interrupted", now()
        for run in runs:
            work_let_go(session, run)
        cut_short = []
        # Every open call, whatever its run says (20 Nov: a CLI's discuss call, given up
        # on before 0.1.3, stayed "running" after its turn completed): none is running any more.
        for call in session.scalars(
            select(ToolCall).where(ToolCall.status.in_(("pending", "running")))
        ):
            call.status, call.result, call.ended_at = "interrupted", restarted, now()
            cut_short.append(call.id)
            _forget_secrets(session, call)
        for change in session.scalars(
            select(FileChange).where(FileChange.status.in_(("proposed", "approved")))
        ):
            # A crash between writing the file and recording it leaves the change "proposed"
            # although it is on disk: say what is true. One the user had said yes to and that was
            # never made is "discarded", not their no - and when they said it stays.
            change.status = (
                "applied"
                if _is_on_disk(session, change)
                else "discarded"
                if change.status == "approved"
                else "rejected"
            )
            change.decided_at = change.decided_at or now()
        # (A copy's changes that never reached the project: with the copies, in `recover_copies`.)
        # Every open command, whatever its run says: nothing is running any more.
        for command in session.scalars(
            select(Command).where(Command.status.in_(("proposed", "approved", "running")))
        ):
            # A command that was running is not run again; one never started is dropped -
            # as "interrupted" too where the user had said yes to it: "rejected" is
            # their own no. (Such a one never started: it has no `started_at`.)
            command.status = "rejected" if command.status == "proposed" else "interrupted"
            command.ended_at = now()
        # A search or request waiting for a yes never went out. One with its yes, its call cut short
        # above, is "interrupted" like that call; "approved" went out, "rejected" is the user's no.
        for asked in session.scalars(select(WebRequest).where(WebRequest.status == "proposed")):
            asked.status, asked.decided_at = "rejected", now()
        for asked in session.scalars(
            select(WebRequest).where(
                WebRequest.status == "approved", WebRequest.tool_call_id.in_(cut_short)
            )
        ):
            asked.status = "interrupted"
        _recover_agents(session)
        for question in session.scalars(select(Question).where(Question.status == "pending")):
            question.status = "interrupted"
        for message in session.scalars(select(Message).where(Message.status == "streaming")):
            message.status = "complete"
        for talk in session.scalars(select(Discussion).where(Discussion.status == "running")):
            talk.status, talk.ended_at = "interrupted", now()
        session.commit()
    return len(runs)


def _recover_agents(session, *where) -> list[Agent]:
    """`recover_interrupted`'s agents: none is left at work - of those `where` picks, where nothing
    of KOLONİ works them any more (a turn settled with no task left, `runs.stop`); returned."""
    found = list(session.scalars(select(Agent).where(Agent.status.not_in(AGENT_TERMINAL), *where)))
    for agent in found:
        # Who held which file went with the process: nobody waits for one any more.
        agent.waiting_for = None
        if agent.status == "running" and agent.ended_at is not None:
            # It had finished and was only answering another agent's message.
            agent.status = "failed" if agent.error else "completed"
            continue
        # An agent that was never started is dropped; one at work is not resumed.
        agent.status = "rejected" if agent.status == "proposed" else "interrupted"
        agent.ended_at = now()
    return found


class TooLarge(WorkspaceError):
    """A changed file larger than a change record holds (`MAX_WRITE_BYTES`): it is not read."""


def _change_workspace(session, change: FileChange, wide: bool = False) -> Workspace:
    root = session.scalar(
        select(Project.root_path)
        .join(Conversation, Conversation.project_id == Project.id)
        .join(Run, Run.conversation_id == Conversation.id)
        .where(Run.id == change.run_id)
    )
    if root is None:
        raise WorkspaceError("it is no project's")
    return for_change(root, change.path, wide)


def _file_now(session, change: FileChange, wide: bool = False) -> str | None:
    """What a change's file holds now, None where there is none; WorkspaceError where it is not
    read (`wide`: `Workspace.resolve`'s), TooLarge for its size."""
    ws = _change_workspace(session, change, wide)
    target = ws.resolve(change.path)
    if target.is_file() and target.stat().st_size > MAX_WRITE_BYTES:
        raise TooLarge(f"{change.path!r} is larger than 1 MiB")
    return ws.read_text_or_none(change.path)


def _is_on_disk(session, change: FileChange) -> bool:
    """Whether the project file currently holds exactly this change's new content; one too large to
    compare is a CLI's to have written (as `_close_asked_change` has it): KOLONİ writes none so."""
    try:
        if change.after_from:
            ws = _change_workspace(session, change)
            return _current_sha(ws, change.path, change) == change.after_sha
        return sha256_text(_file_now(session, change)) == change.after_sha
    except TooLarge:
        return change.origin in ("cli", BESIDE)
    except (WorkspaceError, OSError):
        return False


def _forget_secrets(session, call: ToolCall) -> None:
    """An `http_request` (or `read_page`) call as it is kept once its request has been decided -
    gone, failed, rejected or cut short: what looks like a secret in its address and its body
    is hidden (`web.kept`) in the call, in the request the user was asked about, and
    in the events that told of either while the user could still look."""
    if call.name not in ("http_request", "read_page"):
        return
    call.arguments = _kept(web.kept, call.arguments)
    for asked in session.scalars(select(WebRequest).where(WebRequest.tool_call_id == call.id)):
        asked.target = _kept(web.kept_url, asked.target)
    told = select(Event).where(
        # By the conversation: that is what the events are indexed by.
        Event.conversation_id
        == select(Run.conversation_id).where(Run.id == call.run_id).scalar_subquery(),
        Event.run_id == call.run_id,
        Event.type.in_(("tool_call.created", "tool_call.updated", "web_request.updated")),
    )
    for event in session.scalars(told):
        payload = event.payload if isinstance(event.payload, dict) else {}
        if event.type == "web_request.updated":
            if payload.get("tool_call_id") == call.id:
                event.payload = {**payload, "target": _kept(web.kept_url, payload.get("target"))}
        elif payload.get("id") == call.id:
            event.payload = {**payload, "arguments": _kept(web.kept, payload.get("arguments"))}


def _kept(how: Callable, text: object) -> str:
    """A text as `how` keeps it (`web.kept`, `web.kept_url`) - or, where that fails or
    gives what cannot be stored, a fixed text in its place: what could not be hidden is
    not kept as it came, and hiding never stops a turn, a Stop or the app's start."""
    try:
        hidden = how(text)
        hidden.encode("utf-8")
        return hidden
    except Exception:
        return '{"unreadable": "***"}' if how is web.kept else "***"


# Where a turn's work is at its end, said by KOLONİ from the records - not the model's words.
NAMED_LANDED = 3  # files named in that line; the rest counted


def _named(paths: list[str]) -> str:
    more = len(paths) - NAMED_LANDED
    shown = paths[:NAMED_LANDED]
    if more > 0:
        return f"{', '.join(shown)} and {more} more"
    return " and ".join([", ".join(shown[:-1]), shown[-1]] if shown[1:] else shown)


def _text_left(change: FileChange) -> str | None:
    """A file's text as a change left it; None: it deleted the file."""
    return None if change.kind == "delete" else change.after_content


def _net(before: str | None, after: str | None, path: str) -> tuple[int, int] | str:
    """The lines (added, removed) between two texts of a file, or "deleted"."""
    return "deleted" if after is None else unified_diff(before, after, path)[1:]


def _went_in(changes: list[FileChange]) -> dict[str, tuple[int, int] | str | None]:
    """Each file the turn's own records put in the project: (added, removed) lines, "deleted",
    or "binary" (an attached file that is not text) - from its first record to its last, as
    `changes.in_copy` reads a copy. One changed back, or made and deleted, went in as nothing."""
    ends: dict[str, list[FileChange]] = {}
    for change in changes:
        # ("merged": what went into a pull request, or a branch with nothing to merge - not here.)
        if change.status == "applied":
            ends.setdefault(change.path, [change, change])[1] = change
    went: dict[str, tuple[int, int] | str | None] = {}
    for path, (first, last) in ends.items():
        after = _text_left(last)
        if first.before_content == after:
            continue
        # (binary: its text says what it is)
        binary = after is not None and last.after_from and sha256_text(after) != last.after_sha
        went[path] = "binary" if binary else _net(first.before_content, after, path)
    return went


# How a file went into the project: its lines (added, removed), a word, or None - no count.
type _How = tuple[int, int] | str | None


class _Took(NamedTuple):
    """A file a branch's merge took in: when, its text before and after (`_branch_sides`), its
    count."""

    at: datetime
    sides: tuple[str | None, str | None] | None
    how: _How


def _as_merged(one: dict) -> _How:
    """A file its merge took in, as the merge counts it. (No count is no sign of a binary: a
    branch's 31st file, a mode-only change...)"""
    if one["kind"] == "deleted":
        return "deleted"
    plus, minus = one.get("additions"), one.get("deletions")
    return None if plus is None or minus is None else (plus, minus)


def _branch_sides(session, merge: Merge, path: str, until) -> tuple[str | None, str | None] | None:
    """What a file held where a merged branch began and at its end, by the records its merge closed
    (`until`: when the next one did); None: none names the file."""
    rows = session.scalars(
        select(FileChange)
        .where(
            *made_by(_line_on_record(session, merge.agent_id)),
            FileChange.path == path,
            FileChange.status == "merged",
            FileChange.decided_at >= merge.decided_at,
            *([FileChange.decided_at < until] if until else []),
        )
        .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
    ).all()
    return (rows[0].before_content, _text_left(rows[-1])) if rows else None


def _with_branches(
    session, went: dict[str, _How], changes: list[FileChange], merges
) -> dict[str, _How]:
    """`went` (the turn's own records, as they stand) where a branch's merge took in a file they
    name too: what both put in the project (`_both`). A merge between two of a file's own records
    is within their net change already."""
    went, own = dict(went), dict[str, list[FileChange]]()
    for change in changes:
        if change.status == "applied":
            own.setdefault(change.path, []).append(change)
    branches = sorted((m for m in merges if m.branch and m.decided_at), key=lambda m: m.decided_at)
    took: dict[str, list[_Took]] = {}
    for merge, after in zip_longest(branches, branches[1:]):
        for one in merge.files:
            if one["state"] == "applied" and one["path"] in own:
                sides = _branch_sides(session, merge, one["path"], after and after.decided_at)
                took.setdefault(one["path"], []).append(
                    _Took(merge.decided_at, sides, _as_merged(one))
                )
    for path, merged in took.items():
        rows = own[path]
        first = [one for one in merged if one.at <= rows[0].created_at]
        then = [one for one in merged if one.at > rows[-1].created_at]
        if (first or then) and went.get(path) != "binary":
            stands = [went.pop(path)] if path in went else []
            went |= _both(path, rows, first, stands, then)
    return went


def _both(
    path: str, rows: list[FileChange], first: list[_Took], stands: list[_How], then: list[_Took]
) -> dict[str, _How]:
    """What a file's own records (`rows`; `stands`: their count, [] where none of it stands) and the
    merges before and after them put in the project: the net change where each begins as the one
    before it ended, else all of them added up. {}: nothing."""
    was, now = rows[0].before_content, _text_left(rows[-1])
    if not stands and not then:  # (put back to what the merge left: the merge's stands)
        now = was
    sides = [*(one.sides for one in first), (was, now), *(one.sides for one in then)]
    known = [one for one in sides if one is not None]
    if len(known) == len(sides) and all(a[1] == b[0] for a, b in pairwise(known)):
        was, now = known[0][0], known[-1][1]
        return {} if was == now else {path: _net(was, now, path)}
    counts = [*(one.how for one in first), *stands, *(one.how for one in then)]
    lines = [one for one in counts if isinstance(one, tuple)]
    if len(lines) < len(counts):
        # (part of it has no count - a branch's 31st file: the last one's alone is not the whole)
        return {path: counts[-1] if isinstance(counts[-1], str) else None}
    return {path: (sum(plus for plus, _ in lines), sum(minus for _, minus in lines))}


# The states (`Agent.copy`) of an agent that got no copy: it works in the project itself.
NO_COPY = ("too_big", "no_branch", "failed")


def _ran_in_project(session, run_id: str) -> bool:
    """Whether an agent of the turn ran a command in the project itself, not in a copy: what such
    a command wrote is on no record."""
    ran = Command.run_id == run_id, Command.started_at.is_not(None)
    on = Command.agent_id == Agent.id
    copies_of = session.scalars(select(Agent.copy).join(Command, on).where(*ran))
    return any(copy is None or copy.get("state") in NO_COPY for copy in copies_of)


def _drawn_in_project(session, run_id: str) -> list[str]:
    """The pictures diagram_image wrote in the project itself in a turn, off its results: they are
    on no change record (`AgentRunner._diagram`). One drawn in a copy is among its card's files.
    shortcut: one a sub-agent drew before its copy was made is not counted; tell them apart in the
    call's record if that is seen."""
    calls = session.execute(
        select(ToolCall.result, Agent.copy)
        .join(Agent, ToolCall.agent_id == Agent.id)
        .where(
            ToolCall.run_id == run_id,
            ToolCall.name == "diagram_image",
            ToolCall.status == "succeeded",
        )
        .order_by(ToolCall.started_at, literal_column("tool_calls.rowid"))
    )
    said = [one or "" for one, copy in calls if copy is None or copy.get("state") in NO_COPY]
    found = (re.match(r"drew .+?\.\w+ as (.+) \([\d,]+ bytes\)", one) for one in said)
    return [one[1] for one in found if one]


def _in_the_project(
    went: dict[str, tuple[int, int] | str | None], where: str = "In the project"
) -> str:
    """ "In the project: a.py, b.py (deleted) and c.py: +3 −1 in all.": three named, the rest
    counted, and the lines of those whose count is known; one file, "a.py (+3 −1)". `where`: of
    files written outside it ("Outside the project")."""
    names = [
        path if how is None or isinstance(how, tuple) else f"{path} ({how})"
        for path, how in went.items()
    ]
    counts = [how for how in went.values() if isinstance(how, tuple)]
    lines = f"+{sum(a for a, _ in counts)} −{sum(d for _, d in counts)}"
    if counts and len(went) == 1:
        return f"{where}: {names[0]} ({lines})."
    return f"{where}: {_named(names)}{f': {lines} in all' if counts else ''}."


BESIDE_LANDED = "Changed in the project meanwhile, by whom is not known"


def _cut_off_said(session, run_id: str, merges: list[Merge]) -> list[str]:
    """`landed`'s words where KOLONİ closed, or died, while the turn's agents worked and what one
    wrote waits on its card (`branch["cut_off"]`); [] for any other."""
    cut = [
        merge.agent_id
        for merge in merges
        if merge.status == "interrupted" and merge.kept_in and (merge.branch or {}).get("cut_off")
    ]
    if not cut:
        return []
    on = [one for one in merges if one.status == "applied" or (one.branch or {}).get("went_on")]
    done = [one.agent_id for one in on]
    names = session.scalars(
        select(Agent.name)
        .where(
            Agent.run_id == run_id,
            Agent.depth > 0,
            # (not one whose work is in, or that went on with it since)
            Agent.id.not_in({*done} - {*cut}),
            # (one still at work as another's end writes the line is being cut off too)
            or_(
                Agent.status == "interrupted",
                Agent.status.not_in(AGENT_TERMINAL),
                Agent.id.in_(cut),
            ),
        )
        .order_by(Agent.created_at, literal_column("agents.rowid"))
    ).all()
    were, they = ("were", "they") if names[1:] else ("was", "it")
    return [
        f"KOLONİ closed while {_named(names)} {were} at work: what {they} had written may be half "
        'done. Write "go on" to have it finished.'
    ]


def _went_on_said(session, merges: list[Merge]) -> list[str]:
    """`landed`'s words where an agent's card was withdrawn as it was sent on in a later answer
    (`_waiting_back`); [] for none."""
    on = [merge.agent_id for merge in merges if (merge.branch or {}).get("went_on")]
    if not on:
        return []
    names = [session.get_one(Agent, one).name for one in dict.fromkeys(on)]
    return [f"{_named(names)} went on with this work in a later answer."]


def _under(path: str, top: str) -> bool:
    return path.replace("\\", "/").removeprefix("./").casefold().startswith(top)


def landed(session, run_id: str) -> str | None:
    """One line of where a turn's work is - in the project, sent as a pull request, waiting
    on Work, or nowhere - from its file changes and merges. None for a turn that changed
    no file anywhere, or only files under `.koloni/` and took them back.
    What was tried (`copies.TRIES`) is not the work: on none of it.
    shortcut: a kept copy's files are only those on record (`_show_kept`); a command's change in
    the project is on no record - said as commands that ran in it, or a file it put back as none."""
    records = session.scalars(
        select(FileChange)
        .where(FileChange.run_id == run_id)
        .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
    )
    tried = f"{copies.TRIES}/"
    changes = [c for c in records if not (in_trees(c.path) or _under(c.path, tried))]
    merges = session.scalars(
        select(Merge).where(Merge.run_id == run_id).order_by(Merge.created_at)
    ).all()
    drawn = _drawn_in_project(session, run_id)
    named = {c.path for c in changes} | {one["path"] for merge in merges for one in merge.files}
    drawn += request_kept.made_on_disk(session, run_id, {*named, *drawn})
    drawn = [path for path in drawn if not _under(path, tried)]
    if not changes and not merges and not drawn:
        return None
    # (the Orchestrator's own scratch files: taken back, they are no news - the user's Undo is)
    scratch = {c.path for c in changes if _under(c.path, ".koloni/")}
    scratch -= {c.path for c in changes if c.status == "reverted"}
    only_scratch = not merges and not drawn and all(c.path in scratch for c in changes)
    # (what was found there beside an agent in its own copy is said apart: `told_changes.BESIDE`)
    changes, beside = apart(changes)
    back = {
        one["path"]
        for merge in merges
        if (merge.commit or {}).get("undone")
        for one in merge.files
        if one["state"] == "applied"
    }
    merges = [merge for merge in merges if not (merge.commit or {}).get("undone")]
    went, waiting, sent = request_kept.as_on_disk(session, run_id, _went_in(changes)), [], []
    went = _with_branches(session, went, changes, merges)
    unknown = request_kept.as_on_disk(session, run_id, _went_in(beside))
    recorded = {change.path for change in changes if change.status == "applied"}
    # (first: what the user asked for, before the script that made it)
    went = {path: None for path in drawn if path not in recorded} | went
    for merge in merges:
        if (merge.commit or {}).get("state") == "pull_request":
            url = merge.commit.get("url")
            sent.append(f"Sent as a pull request{': ' + url if url else ''}.")
        waits = merge.status == "interrupted" and merge.kept_in
        for one in merge.files:
            # (what went in, as its merge counts it - unless the turn's own records name it too:
            # `_with_branches`, and a copy's Take in, whose records give its net change)
            if one["state"] == "applied" and one["path"] not in recorded:
                went[one["path"]] = _as_merged(one)
            # (Only what its card offers to take: not one refused, nor one left out of it.)
            elif (
                waits
                and one["state"] in ("ready", "merged", "conflict")
                and (one["path"] not in waiting)
            ):
                waiting.append(one["path"])
    # (a file outside the project is on record by its full path: F708 G129)
    outside = {path: how for path, how in went.items() if Path(path).is_absolute()}
    inside = {path: how for path, how in went.items() if path not in outside}
    said = [_in_the_project(inside)] if inside else []
    said += [_in_the_project(outside, "Outside the project")] if outside else []
    unknown = {path: how for path, how in unknown.items() if path not in went}  # (said once)
    said += [_in_the_project(unknown, BESIDE_LANDED)] if unknown else []
    said += sent
    if waiting:
        waits = "waits on its" if len(waiting) == 1 else "wait on their"
        said.append(f"Not in the project yet: {_named(waiting)} {waits} card on Work.")
    said += _cut_off_said(session, run_id, merges) + _went_on_said(session, merges)
    if said:
        return " ".join(said)
    was_in = {change.path for change in changes if change.status == "reverted"} | recorded | back
    if gone := sorted(was_in - set(went)):  # (taken in, then changed back: none of it stands)
        if real := [path for path in gone if path not in scratch]:
            return f"Nothing of this answer is in the project now: {_named(real)} changed back."
        if only_scratch:
            return None
    ran = _ran_in_project(session, run_id)
    ran_said = "No file change on record reached the project, but commands ran in it."
    return ran_said if ran else "Nothing reached the project."
