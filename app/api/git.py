"""Source Control: what the user does to the project's own repository from KOLONİ's page -
see what changed, stage and unstage, throw a change away and bring it back, commit as themselves,
take the last commit back, say who they are to git. The engine is `app.git.control`.

Reads are the app's (`require_origin`). Whatever changes something is taken from the app's own
page only (`require_own_origin`: a command an agent runs against the app's address is not the
user's click) and waits its turn at the project's one way in (`AgentRunner.switching`), as a
branch switch does. A discard is not made while a turn of the project works or a Take in waits;
a commit then asks first. One file's diff is `/changes/diff` with a `side`.

Fetch, pull and push are the user's own too (`app.git.sync`): a fetch and a push touch no file of
the project and do not wait at its way in (they may take as long as the network does); a pull moves
the files, so it waits there and is not made under an agent's work."""

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import git
from app.agent import branch_held
from app.api.deps import get_session, require_origin, require_own_origin
from app.db.git_models import GitDiscard
from app.db.models import Conversation, Merge, Project, Run
from app.shapes.schemas_git import (
    GitCommitIn,
    GitCommitOut,
    GitCommitRowOut,
    GitDiscardedOut,
    GitDiscardIn,
    GitIdentity,
    GitPathsIn,
    GitPullIn,
    GitPushIn,
    GitStagedOut,
    GitStageIn,
    GitStashIn,
    GitStashOut,
    GitStashPickIn,
    GitStateOut,
    GitSyncOut,
    GitUndoIn,
)
from app.shapes.serialize import merge_out
from app.teams import handoff

router = APIRouter(prefix="/api/projects/{project_id}/git", tags=["git"])

# The newest discards the bar is told of.
SHOWN = 20


def _project(session: Session, project_id: str) -> Project:
    """The project row, or 404."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


def _busy(session: Session, project: Project) -> str | None:
    """Why the project's files may not be moved now (a turn of the project not over, a Take in
    that waits, or a kept copy), or None."""
    held = branch_held(session, project.id)
    return held[1] if held else None


async def _done(what, *args, **more):
    """An engine call off the loop; what it refuses is the request's 422, in its words."""
    try:
        return await asyncio.to_thread(what, *args, **more)
    except git.Refused as refused:
        raise HTTPException(422, str(refused)) from None


def _discards(session: Session, project_id: str) -> list[GitDiscard]:
    """The project's newest discards (`SHOWN`), newest first."""
    return list(
        session.scalars(
            select(GitDiscard)
            .where(GitDiscard.project_id == project_id)
            .order_by(GitDiscard.created_at.desc(), GitDiscard.id.desc())
            .limit(SHOWN)
        )
    )


@router.get("/state", response_model=GitStateOut | None, dependencies=[Depends(require_origin)])
def git_state(project_id: str, session: Session = Depends(get_session)):
    """The repository's state: staged, changed, untracked and conflicted files, each with the
    agent that last wrote it, and the newest discards. null where the project is no repository's top
    folder, or git does not answer in time."""
    project = _project(session, project_id)
    seen = git.state(Path(project.root_path))
    if seen is None:
        return None
    lists = ("staged", "changed", "untracked", "conflicted")
    by = handoff.last_on(session, project_id, [one["path"] for name in lists for one in seen[name]])
    for name in lists:
        seen[name] = [{**one, "by": by.get(one["path"])} for one in seen[name]]
    return {**seen, "busy": _busy(session, project), "discards": _discards(session, project_id)}


@router.post("/stage", response_model=GitStagedOut, dependencies=[Depends(require_own_origin)])
async def git_stage(
    project_id: str, body: GitStageIn, request: Request, session: Session = Depends(get_session)
):
    """Stage paths, each a file git lists as changed, untracked or in conflict. A secret by its
    name, or a file with another name elsewhere (a hard link), is left out unless `secrets_too`:
    the paths left out are answered (`left_out`). So is a file in conflict with git's marks still
    in it, unless `marks_too` (`marked`). 422 where git refuses."""
    project = _project(session, project_id)
    root = Path(project.root_path)
    async with request.app.state.runner.switching(project.root_path):
        marked = [] if body.marks_too else await _done(git.still_marked, root, body.paths)
        paths = [path for path in body.paths if path not in marked]
        left = await _done(git.stage, root, paths, body.secrets_too) if paths else []
    return {"left_out": left, "marked": marked}


@router.post("/unstage", status_code=204, dependencies=[Depends(require_own_origin)])
async def git_unstage(
    project_id: str, body: GitPathsIn, request: Request, session: Session = Depends(get_session)
):
    """Unstage paths."""
    project = _project(session, project_id)
    async with request.app.state.runner.switching(project.root_path):
        await _done(git.unstage, Path(project.root_path), body.paths)


def _prune(session: Session, project_id: str, own: set[str]) -> None:
    """Drop the project's oldest discards past `git.DISCARDS_KEPT` and `git.DISCARDS_BYTES`
    together - never one of this request's (`own`: they fit by themselves, `git.thrown`)."""
    found = session.execute(
        select(GitDiscard.id, func.coalesce(func.length(GitDiscard.content), 0))
        .where(GitDiscard.project_id == project_id)
        .order_by(GitDiscard.created_at.desc(), GitDiscard.id.desc())
    ).all()
    # (this request's count first, wherever the clock put them among the others)
    rows = sorted(found, key=lambda row: row[0] not in own)
    held, drop = 0, []
    for at, (row_id, size) in enumerate(rows):
        held += size
        if row_id not in own and (at >= git.DISCARDS_KEPT or held > git.DISCARDS_BYTES):
            drop.append(row_id)
    if drop:
        session.execute(delete(GitDiscard).where(GitDiscard.id.in_(drop)))


def _recorded(session: Session, records: list[git.Discarded], rows: dict[str, GitDiscard]) -> None:
    """After a discard, however it ended: a record whose file went keeps its row, with what the
    discard left; one whose file stayed loses it; one the discard never got to look at
    (`PENDING`: it was cut short) keeps its row as it is - its file may have gone all the same,
    and the undo looks then (`git.left_after`)."""
    for one in records:
        row = rows.get(one["path"])
        if row is None or one["left"] == git.PENDING:
            continue
        if one["gone"]:
            row.left = one["left"]
        else:
            session.delete(row)
    session.flush()


@router.post("/discard", response_model=GitDiscardedOut, dependencies=[Depends(require_own_origin)])
async def git_discard(
    project_id: str, body: GitDiscardIn, request: Request, session: Session = Depends(get_session)
):
    """Throw changes away. Each file's bytes are on record before it is touched: a discard whose
    record was lost could not be brought back. The record stays wherever the file went, whatever
    git said. 409 while a turn of the project is not over, a Take in waits or a copy is kept;
    files whose bytes could not be kept are not discarded unless `for_good` (`not_kept`)."""
    project = _project(session, project_id)
    root = Path(project.root_path)
    async with request.app.state.runner.switching(project.root_path):
        if why := _busy(session, project):
            raise HTTPException(409, why)
        records = await _done(git.thrown, root, body.paths, True)
        lost = [one["path"] for one in records if not one["kept"]]
        if lost and not body.for_good:
            return {"discarded": [], "stayed": [], "not_kept": lost}
        rows = {
            one["path"]: GitDiscard(
                project_id=project.id,
                path=one["path"],
                kind=one["kind"],
                content=one["content"],
                mode=one["mode"],
                left=git.PENDING,
            )
            for one in records
            if one["kept"]
        }
        session.add_all(rows.values())
        session.commit()
        try:
            no_hooks = request.app.state.settings.runtime_root / "no-hooks"
            await _done(git.discard, root, records, no_hooks)
        finally:
            _recorded(session, records, rows)
            _prune(session, project.id, {row.id for row in rows.values()})
            session.commit()
    return {
        "discarded": [
            {"id": rows[one["path"]].id if one["kept"] else None, **_shown(one)}
            for one in records
            if one["gone"]
        ],
        "stayed": [one["path"] for one in records if not one["gone"]],
        "not_kept": [],
    }


def _shown(one: git.Discarded) -> dict:
    """The path and kind of a discarded file, as the page is told."""
    return {"path": one["path"], "kind": one["kind"]}


@router.post(
    "/discards/{discard_id}/undo", status_code=204, dependencies=[Depends(require_own_origin)]
)
async def git_discard_undo(
    project_id: str, discard_id: str, request: Request, session: Session = Depends(get_session)
):
    """Bring a discarded change back, once: the file as it was thrown away. Not over a file
    written since (422, and the record stays), nor while a turn of the project works (409).
    A record whose discard was cut short is looked at first: where its file is what a discard
    leaves it is brought back; where nothing was thrown away the record just goes."""
    project = _project(session, project_id)
    root = Path(project.root_path)
    async with request.app.state.runner.switching(project.root_path):
        row = session.get(GitDiscard, discard_id)
        if row is None or row.project_id != project.id:
            raise HTTPException(404, "no such discard")
        if why := _busy(session, project):
            raise HTTPException(409, why)
        left = row.left
        if left == git.PENDING:
            left = await _done(git.left_after, root, row.path, row.kind, row.content)
        if left != git.PENDING:
            await _done(git.put_back, root, row.path, row.content, row.mode, left)
        session.delete(row)
        session.commit()


@router.post("/commit", response_model=GitCommitOut, dependencies=[Depends(require_own_origin)])
async def git_commit(
    project_id: str, body: GitCommitIn, request: Request, session: Session = Depends(get_session)
):
    """Commit the staged changes as the user. While a turn of the project is not over, a Take in
    waits or a copy is kept it answers `busy` with why and does not commit, unless `anyway`."""
    project = _project(session, project_id)
    async with request.app.state.runner.switching(project.root_path):
        if (why := _busy(session, project)) and not body.anyway:
            return {"commit": None, "busy": why}
        made = await _done(
            git.commit_own,
            Path(project.root_path),
            body.message,
            amend=body.amend,
            signoff=body.signoff,
            no_hooks=None if body.hooks else request.app.state.settings.runtime_root / "no-hooks",
        )
    return {"commit": made, "busy": None}


@router.post("/commit/undo", dependencies=[Depends(require_own_origin)])
async def git_commit_undo(
    project_id: str,
    request: Request,
    body: GitUndoIn | None = None,
    session: Session = Depends(get_session),
) -> dict:
    """The last commit taken back, its changes staged again: the commit HEAD is at now. Where it
    brought an agent's work in, that work's card says so."""
    project = _project(session, project_id)
    async with request.app.state.runner.switching(project.root_path):
        if why := _busy(session, project):
            raise HTTPException(409, why)
        sha = body.sha if body else None
        head = await _done(git.undo_commit, Path(project.root_path), sha)
        if sha:
            _undone_said(request, session, project, sha)
        return {"head": head}


def _undone_said(request: Request, session: Session, project: Project, sha: str) -> None:
    """The card of the work a commit brought in says it was taken back, in its chat."""
    found = session.execute(
        select(Merge, Run)
        .join(Run, Run.id == Merge.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            Conversation.project_id == project.id,
            Merge.commit["sha"].as_string().startswith(sha),
        )
    ).tuples()
    for merge, run in found.all():
        merge.commit = {**(merge.commit or {}), "undone": True}
        session.commit()
        request.app.state.bus.emit(run.conversation_id, run.id, "merge.updated", merge_out(merge))


@router.put("/identity", response_model=GitIdentity, dependencies=[Depends(require_own_origin)])
async def git_identity(
    project_id: str, body: GitIdentity, request: Request, session: Session = Depends(get_session)
):
    """The user's name and e-mail for this repository alone (`git config --local`)."""
    project = _project(session, project_id)
    async with request.app.state.runner.switching(project.root_path):
        return await _done(git.set_identity, Path(project.root_path), body.name, body.email)


@router.post("/fetch", response_model=GitSyncOut, dependencies=[Depends(require_own_origin)])
async def git_fetch(project_id: str, session: Session = Depends(get_session)):
    """Fetch from the remote; touches no file and does not wait at the project's way in."""
    project = _project(session, project_id)
    return {"said": await _done(git.fetch, Path(project.root_path))}


@router.post("/pull", response_model=GitSyncOut, dependencies=[Depends(require_own_origin)])
async def git_pull(
    project_id: str, body: GitPullIn, request: Request, session: Session = Depends(get_session)
):
    """Pull (with `rebase` where asked); it moves the files, so it waits at the project's way in
    and is 409 while a turn of the project is not over, a Take in waits or a copy is kept."""
    project = _project(session, project_id)
    async with request.app.state.runner.switching(project.root_path):
        if why := _busy(session, project):
            raise HTTPException(409, why)
        return {"said": await _done(git.pull, Path(project.root_path), body.rebase)}


@router.post("/push", response_model=GitSyncOut, dependencies=[Depends(require_own_origin)])
async def git_push(project_id: str, body: GitPushIn, session: Session = Depends(get_session)):
    """A push of the branch to its upstream is the click's own word. Three things are asked
    once more: a branch that is on no remote yet (it leaves the machine for the first time), a
    push that goes elsewhere than a plain `git push` would (a branch of another name, a remote
    set for pushes), and one to main, master or the remote's default branch. The click holds for
    the commit and the branch the page showed, and a yes for the place it was asked about too:
    where one of them is another by now nothing is sent, and it is asked anew (409: `GitSyncOut`).
    So is a push with nothing else to ask that would not go where the page showed the branch to
    follow - its remote was set to another meanwhile, or is an address, which no page names."""
    root = Path(_project(session, project_id).root_path)
    to, head, count = await _done(git.outgoing, root)
    # (an address may stand in the remote's place, with a password in it: no page is told that)
    remote = git.without_login(to["remote"])
    where = {"branch": to["branch"], "remote": remote, "to": to["to"]}
    now = {**where, "head": head, "count": count}
    needs = [ask for ask in ("publish", "elsewhere", "protected") if to[ask]]

    async def question(ask: str) -> dict:
        there = await _done(git.there, root) if ask == "publish" else ""
        return {"said": None, "ask": ask, "there": there or None, **now}

    said_yes = body.publish or body.elsewhere or body.protected or body.remote or body.to
    same = where == {"branch": body.branch, "remote": body.remote, "to": body.to}
    # (what nothing is asked about goes where the page said, or is asked about)
    # shortcut: a remote that is fetched under another name than its own (a refspec set by hand)
    # never matches, and each push there is asked about; compare the refs if that bites.
    astray = not needs and not said_yes and body.upstream != f"{to['remote']}/{to['to']}"
    if (body.head, body.branch) != (head, to["branch"]) or (said_yes and not same) or astray:
        again = await question(needs[0] if needs else "moved")
        raise HTTPException(409, {**again, "said": git.WAS_MOVED})
    for ask in needs:
        if not getattr(body, ask):
            return await question(ask)
    try:
        return {
            "said": await asyncio.to_thread(git.push, root, body.publish, shown=(to, head)),
            **now,
        }
    except git.Moved:  # (since the look above: looked at again, and asked)
        return await git_push(project_id, body, session)
    except git.Refused as refused:
        raise HTTPException(422, str(refused)) from None


@router.post("/track", response_model=GitSyncOut, dependencies=[Depends(require_own_origin)])
async def git_track(project_id: str, session: Session = Depends(get_session)):
    """The branch follows the remote's branch of its name (`state`'s `there`) from now on; nothing
    is sent, and no file is touched."""
    return {"said": await _done(git.track, Path(_project(session, project_id).root_path))}


# --- stashes: what is set aside (it never leaves the machine) ---------------------------------


@router.get(
    "/stashes", response_model=list[GitStashOut] | None, dependencies=[Depends(require_origin)]
)
def git_stashes(project_id: str, session: Session = Depends(get_session)):
    """What is set aside (it never leaves the machine); null where git gives no answer."""
    return git.stashes(Path(_project(session, project_id).root_path))


@router.post("/stash", response_model=GitSyncOut, dependencies=[Depends(require_own_origin)])
async def git_stash(
    project_id: str, body: GitStashIn, request: Request, session: Session = Depends(get_session)
):
    """It takes the changed files out of the folder: not under an agent's work (409)."""
    project = _project(session, project_id)
    async with request.app.state.runner.switching(project.root_path):
        if why := _busy(session, project):
            raise HTTPException(409, why)
        said = await _done(git.stash_put, Path(project.root_path), body.message, body.untracked)
    return {"said": said}


@router.post(
    "/stashes/apply", response_model=GitSyncOut, dependencies=[Depends(require_own_origin)]
)
async def git_stash_apply(
    project_id: str, body: GitStashPickIn, request: Request, session: Session = Depends(get_session)
):
    """Apply (or, with `pop`, pop) a stash; not under an agent's work (409)."""
    project = _project(session, project_id)
    async with request.app.state.runner.switching(project.root_path):
        if why := _busy(session, project):
            raise HTTPException(409, why)
        said = await _done(git.stash_apply, Path(project.root_path), body.sha, body.pop)
    return {"said": said}


@router.post("/stashes/drop", status_code=204, dependencies=[Depends(require_own_origin)])
async def git_stash_drop(
    project_id: str, body: GitStashPickIn, request: Request, session: Session = Depends(get_session)
):
    """Gone for good: the page asks before it sends this."""
    project = _project(session, project_id)
    async with request.app.state.runner.switching(project.root_path):
        await _done(git.stash_drop, Path(project.root_path), body.sha)


# --- history: the last commits HEAD holds, read only -----------------------------------------


@router.get(
    "/log", response_model=list[GitCommitRowOut] | None, dependencies=[Depends(require_origin)]
)
def git_log(project_id: str, most: int = 50, session: Session = Depends(get_session)):
    """The last `most` commits HEAD holds, read only; null where git gives no answer."""
    return git.log(Path(_project(session, project_id).root_path), most)
