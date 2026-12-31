"""A waiting branch's work put into the user's folder on top of what they have not committed, with
no commit (K48), and its Undo - `OnTopMixin`, of `AgentRunner`. The files are `git.put_on_top`'s;
the card is any branch card's, decided by the same step (`_merge_waiting`): its button, or take_in
with way uncommitted. And the Undo of work that was committed: git's revert of that commit."""

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from app import git
from app.agent import waiting
from app.agent.ctx import Ctx, to_its_end
from app.agent.merge import _as_branch
from app.agent.take_in_texts import TOP_CANNOT, TOP_MAY, USERS_MERGE
from app.db.models import Agent, Conversation, FileChange, Merge, Project, Run
from app.shapes.serialize import file_change_out, merge_out
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

LOOK_EVERY = 10.0  # (seconds: git is asked for a waiting card at most so often, `look_again`)
PUT_IN = "put_in"  # (the card's commit step of such work: there is no commit)
UNCOMMITTED = "uncommitted"  # (take_in's `way`, and the button's)
BRANCH_FOR_UNDO = "The branch {branch} is kept here, for Undo"
NO_BIT = "{files}: made a program (its executable bit), which this folder cannot hold"
# Undo: what the card says then (the Orchestrator: `waiting.stopped`).
TAKEN_OUT = "you took it back out (Undo)"
IN_COMMITS = " - your commits still hold its changes to {files}"
REPLACED = (
    "{files} held changes that were not committed: what the agent made of them is there now, what "
    "was there before is kept for Undo"
)
NOT_PUT_IN = "this work is not in your folder uncommitted: there is nothing to undo"
NOTHING_IN = "this work is not in your folder by a commit: there is nothing to undo"
OTHER_BRANCH = "your folder is on the branch {now} now, and this work went into {into}"
BRANCH_GONE = "its branch {branch} is gone, so Undo would lose this work: nothing was taken back"


def _whose(session, merge: Merge) -> tuple[Ctx, str]:
    """The agent a card is of, in its project's folder; and that project."""
    run = session.get_one(Run, merge.run_id)
    conversation = session.get_one(Conversation, run.conversation_id)
    project = session.get_one(Project, conversation.project_id)
    agent = session.get_one(Agent, merge.agent_id)
    root = str(Path(project.root_path))
    ctx = Ctx(run.id, conversation.id, root, agent.id, agent.role_name, (), agent.depth)
    return ctx, project.id


def folder_of(runtime: Path, merge_id: str) -> Path:
    """Where what the files held before is kept for a card's Undo."""
    return runtime / "put-in" / merge_id


def settle(runtime: Path, session) -> None:
    """At the start: files KOLONİ was putting in as it died, their card still waiting, are again as
    they were; where the user changed one since, all stay, and the card says so and where what they
    held is. (Kept for a card decided since: left alone - it may be the only copy.)"""
    for record in list((runtime / "put-in").glob(f"*/{git.RECORD}")):
        try:
            _settled(session, record.parent)
        except Exception:  # (none of them may keep KOLONİ from starting: its folder stays)
            log.exception("what was put in is left as it is: %s", record.parent)
            session.rollback()


def _settled(session, kept: Path) -> None:
    merge = session.get(Merge, kept.name)
    if merge is None or merge.status != "interrupted":
        return
    run = session.get_one(Run, merge.run_id)
    conversation = session.get_one(Conversation, run.conversation_id)
    root = Path(session.get_one(Project, conversation.project_id).root_path)
    why = git.half_back(root, kept)
    if (merge.commit or {}).get("state") == PUT_IN:  # (cut off before the card was closed)
        merge.commit = None
    if why:
        log.warning("%s: %s", kept, why)
        merge.branch = {**(merge.branch or {}), "note": why}
    session.commit()


def looked(look: dict) -> dict:
    """`git.branch_look`'s answer for this way: the branch's own commit is what is scanned and goes
    in (a merge's is its agents' work alone), and what the user had not committed is no hold -
    each file is compared byte for byte instead."""
    return {**look, "share": look["tip"], "yours": [], "over": []}


def told(said: str, top: str | None) -> str:
    """What take_in is told of a merge that waits for uncommitted changes, with this way beside it
    (`_top_look`'s `top`)."""
    if top is None:
        return said
    if top:
        return said + TOP_CANNOT.format(why=top)
    return said.removesuffix(USERS_MERGE).rstrip(": ") + TOP_MAY


class OnTopMixin:
    """Work put in with no commit, of `AgentRunner`."""

    async def _since(self: "AgentRunner", copy: copies.Copy, look: dict) -> str:
        """The commit a branch's files began from: its snapshot, or where it left the project's."""
        return look.get("since") or await asyncio.to_thread(
            git.merge_base, copy.project, "HEAD", look["tip"]
        )

    async def _top_look(
        self: "AgentRunner", copy: copies.Copy, look: dict, merge_id: str | None = None
    ) -> str | None:
        """Whether a branch that waits for uncommitted changes could go in on top of them now:
        "" it could, else why not; None where nothing uncommitted is in its merge's way. A put of
        its card's (`merge_id`) that broke off is taken back first."""
        if not look["dirty"] or not look["tip"]:
            return None
        try:
            since = await self._since(copy, look)
        except git.Refused as exc:
            return str(exc)
        scratch = self.settings.runtime_root / "put-in"
        if merge_id and (
            why := await asyncio.to_thread(git.half_back, copy.project, scratch / merge_id)
        ):
            return why
        return await asyncio.to_thread(
            git.on_top_why, copy.project, since, look["tip"], list(look["files"]), scratch
        )

    async def _looked_how(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        copy: copies.Copy,
        look: dict,
        way: str,
        unasked: bool,
    ) -> tuple[dict, str | None, str | None]:
        """`_merge_waiting`'s look by the way it goes: the look, what take_in is told of its own
        uncommitted edits under the branch (G108: they hold nothing for it), and `_top_look`."""
        if way == "pull_request" and not unasked:
            return look, None, None
        top = await self._top_look(copy, look, merge_id) if way != "pull_request" else None
        if way == UNCOMMITTED:
            return looked(look), None, top
        if not unasked:
            return look, None, top
        look, lead = await asyncio.to_thread(waiting.lead_look, self._factory, ctx.cid, copy, look)
        return look, lead and told(lead, top), top

    async def _dirty_said(
        self: "AgentRunner",
        cid: str | None,
        copy: copies.Copy,
        look: dict,
        top: str | None,
    ) -> str | None:
        """Why a merge waits for uncommitted files (`waiting.in_the_way`; `cid`: take_in's chat,
        told too whether this work could go in beside them)."""
        if not look["dirty"]:
            return None
        root, began = copy.project, self._git_began(cid) if cid else None
        said = await asyncio.to_thread(
            waiting.in_the_way, self._factory, cid, look["dirty"], root, began
        )
        return said if cid is None else told(said, top)

    def _whose_told(self: "AgentRunner", merge_id: str, why: str) -> str:
        """take_in's refusal, with whose work put in uncommitted lies in its way (the card's
        "taken_in"): the Orchestrator would take it for the user's."""
        with self._factory() as session:
            taken_in = (session.get_one(Merge, merge_id).branch or {}).get("taken_in")
        return f"{why} ({taken_in})" if taken_in and taken_in not in why else why

    async def _top_way(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        copy: copies.Copy,
        look: dict,
        why: str | None,
    ) -> tuple[dict | None, str | None]:
        """`_put_on_top` unless something holds the work (`why`): its commit step, or why not."""
        try:
            return (None, why) if why else (await self._put_on_top(ctx, merge_id, copy, look), None)
        except git.Refused as exc:
            return None, str(exc)

    async def _put_on_top(
        self: "AgentRunner", ctx: Ctx, merge_id: str, copy: copies.Copy, look: dict
    ) -> dict:
        """The files written (`_merge_waiting`, under the one way in): the card's commit step.
        `git.Refused` with why, nothing changed."""
        since, kept = (
            await self._since(copy, look),
            folder_of(self.settings.runtime_root, merge_id),
        )
        # (looked at before they go: files with uncommitted work that is not the chat's own)
        gone = [path for path in look["dirty"] if look["files"].get(path) == "D"]
        by = await asyncio.to_thread(waiting._whose_now, self._factory, ctx.cid, copy.project, gone)
        async with self._looks_held(copy.project):
            files, no_bit = await to_its_end(
                asyncio.to_thread(
                    git.put_on_top, copy.project, since, look["tip"], list(look["files"]), kept
                )
            )
        await self._seen_by_watchers(ctx, set(files))
        self._keep_branches.add(copy.branch or "")
        notes = [BRANCH_FOR_UNDO.format(branch=copy.branch)]
        over = [path for path in files if path in look["dirty"]]
        notes += [REPLACED.format(files=waiting.paths_said(over))] if over else []
        notes += [NO_BIT.format(files=waiting.paths_said(no_bit))] if no_bit else []
        with self._factory() as session:  # (the card as it waits now: what Undo makes of it again)
            merge = session.get_one(Merge, merge_id)
            was = {"was_in": merge.kept_in, "taken": merge.taken}
        # (each file's digests before and after, as it was put in: whose it is - `waiting._put_in`.
        # None where the user's own work went with a file: a rename has it under a new name.)
        # shortcut: a block of the user's moved from a file that stays into another reads as the
        # chat's there, as in the Orchestrator's own writes; compare their texts if that is seen.
        record = json.loads((kept / git.RECORD).read_text("utf-8"))["files"]
        put = [{key: one[key] for key in ("path", "was", "now")} for one in record]
        was["put"] = put if set(by.values()) <= {"yours"} else []
        return {"state": PUT_IN, "message": "", "since": since, "notes": notes, **was}

    async def look_again(self: "AgentRunner", merge_id: str) -> None:
        """`_card_look`, at most once in LOOK_EVERY a card: asked for sooner, it comes by itself as
        that is over (a commit made in between is seen), once however often it was asked for."""
        now, last = time.monotonic(), self._card_looks.get(merge_id)
        if last is not None and last > now:
            return
        wait = 0.0 if last is None else max(0.0, last + LOOK_EVERY - now)
        self._card_looks[merge_id] = now + wait
        if not wait:
            await self._card_look(merge_id)
            return

        async def later() -> None:
            await asyncio.sleep(wait)
            await self._card_look(merge_id)

        self._telling.add(task := asyncio.create_task(later()))
        task.add_done_callback(self._telling.discard)

    def others_looked_at(self: "AgentRunner", merge_id: str, project_id: str, root: Path) -> None:
        """A card's work went into the project, or came back out: the other cards waiting there, as
        git has them now - it may be in their way, or no more, and the user would learn it only on
        pressing Merge."""
        with self._factory() as session:
            others = session.scalars(
                select(Merge.id)
                .join(Run, Run.id == Merge.run_id)
                .join(Conversation, Conversation.id == Run.conversation_id)
                .where(
                    Conversation.project_id == project_id,
                    Merge.id != merge_id,
                    Merge.status == "interrupted",
                    Merge.kept_in.is_not(None),
                )
            ).all()

        async def looks() -> None:
            for one in others:
                async with self._way_in(root):  # (this one's own way in is over)
                    pass
                await self._card_look(one, clear=True)

        if others:
            self._telling.add(task := asyncio.create_task(looks()))
            task.add_done_callback(self._telling.discard)

    async def _card_look(self: "AgentRunner", merge_id: str, clear: bool = False) -> None:
        """A waiting card that something was in the way of, as git has it now: a commit of the
        user's own by hand tells KOLONİ nothing (K60). Nothing is merged. The card stays as it is
        where its branch is no longer as it shows it, or git does not say: its Merge says that. Nor
        is it looked at while a merge of its project runs. `clear`: one nothing was in the way of
        too."""
        from app.agent import BRANCH_ON_YOURS  # (it imports this)

        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            state, kept_in, waits = dict(merge.branch or {}), merge.kept_in, merge.taken
            if merge.status != "interrupted" or not kept_in or not (waits or {}).get("waits"):
                return
            if not (clear or state.get("dirty") or state.get("conflicts")):
                return
            run = session.get_one(Run, merge.run_id)
            project = session.get_one(
                Project, session.get_one(Conversation, run.conversation_id).project_id
            )
            project_id, root = project.id, Path(project.root_path)
            agent = session.get_one(Agent, merge.agent_id)
            ctx = Ctx(
                *(run.id, run.conversation_id, str(root), agent.id, agent.role_name, ()),
                agent.depth,
            )
        record = {**state, "branch": state.get("name"), "snapshot": state.get("snapshot")}
        copy = _as_branch(copies.Copy(root, Path(kept_in), {}, {}, {}, git=True), record)
        async with self._card_looking:
            if self._way_in(root).locked():
                return
            async with self._way_in(root):
                look = await self._branch_look(copy)
                top = await self._top_look(copy, look)
        if look["tip"] is None or look["tip"] != state.get("tip"):
            return
        blocked, noted, _asks, said_too = self._merge_asks(copy, look, {}, [], project_id)
        fresh = {**state, **{key: look[key] for key in ("conflicts", "dirty")}}
        fresh |= {"taken_in": said_too["taken_in"], "on_top": top}
        if blocked or look["drift"]:
            fresh["on_top"] = None
        if BRANCH_ON_YOURS.partition("}")[2] in (state.get("note") or ""):
            fresh["note"] = noted
        with (
            self._factory() as session
        ):  # (decided, or shown anew, while git was asked: that is it)
            merge = session.get_one(Merge, merge_id)
            as_it_was = merge.status == "interrupted" and dict(merge.branch or {}) == state
        if as_it_was and merge_id not in self._deciding and fresh != state:
            self._shown_again(ctx, merge_id, None, fresh)

    async def undo_work(self: "AgentRunner", merge_id: str) -> None:
        """The user's Undo of a card's work. Put in with no commit: each file as it was before, only
        where every one is still as it was put in (`git.take_off`), and the card waits again - its
        branch still holds the work. Committed: one commit that reverts that one (`_reverted`).
        `git.Refused` with why, nothing changed."""
        if merge_id in self._deciding:
            raise git.Refused("this card is being decided right now")
        self._deciding.add(merge_id)
        try:
            with self._factory() as session:
                merge = session.get_one(Merge, merge_id)
                made = (merge.commit or {}).get("state") == "committed"
                ctx, project_id = _whose(session, merge)
            await to_its_end(self._reverted(merge_id) if made else self._undone(merge_id))
            self.others_looked_at(merge_id, project_id, Path(ctx.folder))
        finally:
            self._deciding.discard(merge_id)

    async def _reverted(self: "AgentRunner", merge_id: str) -> None:
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            step = dict(merge.commit or {})
            if not step.get("sha") or step.get("undone"):
                raise git.Refused(NOTHING_IN)
            ctx, _project_id = _whose(session, merge)
            paths = {one["path"] for one in merge.files if one["state"] == "applied"}
            into = (merge.branch or {}).get("into")
        root, no_hooks = Path(ctx.folder), self.settings.runtime_root / "no-hooks"
        # (the lock of the git actions, then the way in)
        async with self.switching(ctx.folder), self._way_in(root):
            async with self._looks_held(root):
                try:
                    now = (await asyncio.to_thread(git._on_a_branch, root))[2]
                    if into and now != into:
                        raise git.Refused(OTHER_BRANCH.format(now=now, into=into))
                    await asyncio.to_thread(git.revert, root, step["sha"], no_hooks, merges=True)
                except git.Refused as exc:
                    raise git.Refused(f"Not undone: {exc}") from None
            await self._seen_by_watchers(ctx, paths)
        self._out_again(merge_id)

    def _out_again(self: "AgentRunner", merge_id: str) -> None:
        """The card of work whose commit was reverted says so."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            merge.commit = {**(merge.commit or {}), "undone": True}
            ctx, _project_id = _whose(session, merge)
            session.commit()
            payload = merge_out(merge)
        self._kept_said(ctx, [("merge.updated", payload)])

    async def _reverts_seen(self: "AgentRunner", run_id: str, root: Path, head: str | None) -> None:
        """At an answer's end: work of the project's cards whose commit was reverted since it began
        at `head` with no Undo - by the git tool, or in a shell - is out as after the user's Undo.
        Only on the branch it went into: on another it is still in that one."""
        try:
            gone = await asyncio.to_thread(git.reverted, root, head)
            if not gone:
                return
            now = ((await asyncio.to_thread(git.where, root)) or {}).get("branch")
            with self._factory() as session:
                run = session.get_one(Run, run_id)
                project_id = session.get_one(Conversation, run.conversation_id).project_id
                out = [
                    merge.id
                    for merge in session.scalars(
                        select(Merge)
                        .join(Run, Run.id == Merge.run_id)
                        .join(Conversation, Conversation.id == Run.conversation_id)
                        .where(Conversation.project_id == project_id, Merge.status == "applied")
                    )
                    if (step := merge.commit or {}).get("sha") in gone
                    and not step.get("undone")
                    and ((merge.branch or {}).get("into") or now) == now
                ]
            for merge_id in out:
                self._out_again(merge_id)
            if out:
                self.others_looked_at(out[0], project_id, root)
        except Exception as exc:  # (it fails nothing of the turn)
            log.warning("run %s: its reverts not looked at: %r", run_id, exc)

    async def _undone(self: "AgentRunner", merge_id: str) -> None:
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            step, state = dict(merge.commit or {}), dict(merge.branch or {})
            if merge.status != "applied" or step.get("state") != PUT_IN:
                raise git.Refused(NOT_PUT_IN)
            ctx, project_id = _whose(session, merge)
        root = Path(ctx.folder)
        branch, tip = str(state.get("name")), str(state.get("tip"))
        async with self._way_in(root):
            if (await asyncio.to_thread(git.branch_tip, root, branch))[0] is None:
                raise git.Refused(BRANCH_GONE.format(branch=branch))
            kept = folder_of(self.settings.runtime_root, merge_id)
            async with self._looks_held(root):
                files = await asyncio.to_thread(git.take_off, root, kept)
            await self._seen_by_watchers(ctx, set(files))
            record = {**state, "branch": branch, "snapshot": state.get("snapshot")}
            tree = Path(step["was_in"])
            copy = _as_branch(copies.Copy(root, tree, {}, {}, {}, git=True), record)
            # (The files are out: whatever git says from here, the card waits again.)
            held, top = [], None
            look: dict = {"conflicts": [], "dirty": []}
            try:
                held = await asyncio.to_thread(git.held_by_head, root, step["since"], tip, files)
                look = await self._branch_look(copy)
                top = await self._top_look(copy, look)
                note = look["note"] or self._branch_notes(copy, look, project_id)[0]
            except (git.Refused, OSError) as exc:
                note = str(exc)
        in_commits = waiting.paths_said(held) if held else ""
        still = IN_COMMITS.format(files=in_commits) if held else ""
        state.update({key: look[key] for key in ("conflicts", "dirty")})
        state.update(taken_out=TAKEN_OUT + still, in_commits=in_commits)
        state.update(note=note, on_top=top)
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            merge.status, merge.kept_in, merge.decided_at = "interrupted", step["was_in"], None
            merge.commit, merge.branch = None, state
            merge.taken = step["taken"]
            merge.files = [
                {**one, "state": "ready"} if one["state"] == "applied" else one
                for one in merge.files
            ]
            changes = session.scalars(
                select(FileChange).where(FileChange.id.in_(step.get("changes") or ()))
            ).all()
            for change in changes:
                change.status, change.decided_at = "in_copy", None
            session.commit()
            payloads = [("merge.updated", merge_out(merge))] + [
                ("file_change.updated", file_change_out(change)) for change in changes
            ]
        await asyncio.to_thread(git.drop, kept)  # (now that the card says so)
        self._kept_said(ctx, payloads)
