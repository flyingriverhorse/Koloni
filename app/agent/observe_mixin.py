"""Watching what changes: the files an agent's tools and commands change in its working copy or in
the project. `ObserveMixin` looks at them and puts them on record (`_observe`, `_record_found`),
tells who must know, and settles a watch when a turn ends.
"""

import asyncio
import contextlib
import hashlib
import json
import os
import re
import uuid
from collections.abc import AsyncGenerator, Collection
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, or_, select

from app.agent.cards import (
    _cannot_write,
    _changes_nothing,
    _no_own_writes,
    _only_looks,
    _unasked_note,
)
from app.agent.chain import request_of
from app.agent.ctx import Ctx, _Transcript, _Watch
from app.agent.merge import (
    TooLarge,
    _as_dict,
    _file_now,
)
from app.agent.plan_list import brought_up, marked, shown_steps
from app.agent.words import AGENT_TERMINAL, IN_THE_PROJECT, STOPPED_BY, UNFINISHED
from app.db.models import Agent, Command, FileChange, ToolCall, now
from app.judge import risk_judge
from app.judge.masking import masked
from app.llm import raw, told_changes
from app.llm.model_client import ToolCallRequest
from app.llm.model_native import CLAUDE_WRITES
from app.shapes.serialize import command_event, command_out, file_change_out
from app.shell.commands import (
    MAX_STORED_OUTPUT,
    RECALL_HINT,
    OutputMask,
    recallable,
    secret_values,
)
from app.teams.roles import title_of
from app.workspace import (
    WorkspaceError,
    copies,
    far_or_device,
    koloni,
    secret_in_project,
    sha256_text,
    unified_diff,
)
from app.workspace.changes import DELETED_SHA

if TYPE_CHECKING:
    from app.agent import AgentRunner

# A tool of a CLI's own that it said it started and never said it ended.
NEVER_ENDED = "the CLI started this and never said how it ended: not known whether it finished"
# ...where its turn ended by itself (status "unknown"): nothing was cut off.
NOT_SAID = "how it ended is not known: the CLI did not say"
# ...of a command KOLONİ ended with its answer (`commands_cut`), and the chat's line of it.
CUT_WITH_ANSWER = "KOLONİ ended it with the answer"
CUT_WITH_KOLONI = "KOLONİ closed while it ran"
CUT_WITH_CLI = "its CLI was stopped"
CUT_LINE = (
    "KOLONİ ended the command {name} had left in the background, and the answer it kept open: "
    "nothing was printed or said for {minutes:.2g} minutes, and next to no processor time was used "
    "here."
)

# A native CLI's own tools its model looks at an image with (KOLONİ's view_image
# is never bridged to one), and the arguments that name the file (`AgentRunner._own_look`).
# Measured (3 Nov): Codex's imageView, Copilot's view, agy's file reading (its stream names it
# view_file, AbsolutePath; a live tester's note read_file). shortcut: Claude Code's Read
# of an image is not measured; take it off if a look is seen named otherwise.
IMAGE_LOOKS = frozenset(
    {"codex__imageView", "copilot__view", "agy__view_file", "agy__read_file", "claude__Read"}
)

# A CLI that does not ask before it writes cannot be made to wait: what it changed under
# another agent is put on record, and that agent is told.
CHANGED_WHILE_HELD = "changed while {name} held it"
CHANGED_BY_SOMEBODY = (
    "{path} changed on disk while you hold it: by whom is not known, it can be the user's own "
    "save. Read it again before you change it, and keep what is not yours."
)

OBSERVED_RESULT_CHARS = 4000
# KOLONİ's word on an answer kept cut (`_kept`), as any reader of the record is told it - and as the
# agent that read it is, in its own conversation (`read_it_all`: haiku took "the agent" for another,
# and its whole reading for half of one, 4 of 4 live, 22 Dec 2026).
KEPT_CUT = (
    f"\n[KOLONİ kept only the first {OBSERVED_RESULT_CHARS:,} characters here; the agent was given "
    "all of it then]"
)
KEPT_CUT_YOURS = (
    f"\n[KOLONİ kept only the first {OBSERVED_RESULT_CHARS:,} characters of this in its record. "
    "You were given all of it when you read it: your answer then was made from the whole.]"
)
MAX_CHANGES_PER_LOOK = 200


def _kept(said: str) -> str:
    """What a CLI's own tool answered, as it is kept on record: its start and, where that is not
    all, KOLONİ's word that it is not - a later answer's model, sent the record, would else take
    the CLI's whole reading of a file for one cut off there. The secrets KOLONİ knows are masked."""
    said = raw.hidden(said)
    if len(said) <= OBSERVED_RESULT_CHARS:
        return said
    return said[:OBSERVED_RESULT_CHARS] + KEPT_CUT


def read_it_all(result: str | None) -> str | None:
    """A call's result as the agent that made the call reads it again (`_kept`'s note)."""
    if result and result.endswith(KEPT_CUT):
        return result.removesuffix(KEPT_CUT) + KEPT_CUT_YOURS
    return result


def _within(target: Path, root: Path) -> str | None:
    """Where a path a CLI names is in `root`; None: not in it, or a network path, which is not
    even looked up (KOLONİ would dial the host it names)."""
    if far_or_device(str(target)):
        return None
    try:
        return target.resolve().relative_to(root).as_posix()
    except (ValueError, OSError):
        return None


def _writes_there(ctx: Ctx) -> bool:
    """Whether a native agent could write in the project it works in."""
    return not (_cannot_write(ctx) or _changes_nothing(ctx))


class ObserveMixin:
    """The agent runner's part that watches the files agents change and puts them on record."""

    async def _seen_by_watchers(
        self: "AgentRunner", ctx: Ctx, paths: set[str], copy: copies.Copy | None = None
    ) -> None:
        """Files KOLONİ wrote for one agent are not the doing of a CLI at work beside it:
        each such CLI's watch takes them in, and records only what else it finds.
        Beside it in the project, in whichever conversation: they share the folder - or,
        for files written in a working copy (`copy`), beside it in that copy."""
        if not paths:
            return
        if copy is None:
            # Before any await: a look whose thread read the project while these were being
            # written has its result taken only after this (`_record_found` leaves them out).
            # Only while a native agent there is still to look (`_native_in`).
            here = Path(ctx.folder).resolve()
            for path in paths if str(here) in self._native_in else ():
                data = copies._bytes(here / path)
                self._wrote_for[(str(here), path)] = (
                    None if data is None else hashlib.sha256(data).hexdigest()
                )
            await self.seen_in_project(ctx.folder, paths)
        beside = [watch for watches in list(self._watches.values()) for watch in watches]
        for watch in beside:
            if (
                watch.ctx is None
                or watch.transcript is None
                or watch.copy is not copy
                or (copy is None and watch.ctx.root != ctx.root)
            ):
                continue
            # Its own, or its sub-agent's: taken in when the call it made returns - but not
            # one whose call returned while it works (`_run_from_cli`).
            if (
                watch.ctx.agent_id == ctx.agent_id
                or self._is_above(watch.ctx.agent_id, ctx)
                and not self._answers_out.get(watch.ctx.agent_id)
            ):
                continue
            async with watch.looking:
                found = await asyncio.to_thread(watch.view.changes)
                watch.view.made -= paths  # (nor a document taken in)
                own = [change for change in found if change[0] not in paths]
                self._record_found(
                    watch.ctx,
                    watch.transcript,
                    own,
                    "changed by the CLI",
                    copy=copy,
                    shared=watch.shared,
                )

    async def seen_in_project(self: "AgentRunner", root: str, paths: set[str]) -> None:
        """Put on record files KOLONİ wrote in a project (for an agent, or taking a change back
        for the user), so that none is put down to an agent at work there. They are not the
        doing of a CLI at work in a copy of it: what the project holds now is what a change the
        CLI makes there (`_changed_in_project`) is told apart from."""
        for watch in [watch for watches in list(self._watches.values()) for watch in watches]:
            if watch.project is None or watch.project.root != Path(root):
                continue
            if watch.ctx is not None and watch.transcript is not None:
                # What else is found there was found by no look yet, and is its own.
                await self._look_at_project(watch.ctx, watch.transcript, watch, None, but=paths)
            else:
                async with watch.looking:
                    await asyncio.to_thread(watch.project.changes)

    def native_active(self: "AgentRunner", conversation_id: str) -> bool:
        """Whether an agent of this conversation is working with tools of its own."""
        return self._native.get(conversation_id, 0) > 0

    def _note(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript | None",
        name: str,
        arguments: dict,
        status: str | None,
        result: str | None,
        message_id: str | None = None,
        parent: str | None = None,
    ) -> str:
        """Write down a tool the CLI used on its own; returns the call's id. `parent`:
        the call of the CLI's own sub-agent it was used in. (`transcript` None: on the
        message `message_id`.)"""
        if message_id is None:
            assert transcript is not None
            message_id = transcript.take()
        request = ToolCallRequest(f"cli_{uuid.uuid4().hex[:16]}", name, json.dumps(arguments))
        ((call_id, _payload),) = self._record_calls(
            ctx, message_id, [request], origin="cli", parent=parent
        )
        if status:
            self._set_call(
                ctx.cid, call_id, status=status, result=result, started_at=now(), ended_at=now()
            )
        else:
            self._set_call(ctx.cid, call_id, status="running", started_at=now())
        return call_id

    @contextlib.asynccontextmanager
    async def _looks_held(self: "AgentRunner", project: Path) -> AsyncGenerator[None]:
        """While Take in writes a project (`_apply`), no native agent at work there, or in a
        copy of it, looks: a look runs in a thread beside the writes, and one that read a file
        still half written put it down to its CLI. A look waits for the last file written; let
        go with no await before `_seen_by_watchers`, which marks those files as KOLONİ's before
        any look goes on. Matched by the folder as it resolves: a copy's `project` does, an
        agent's root may not. Last looks too, once a watch is out of `_watches` (`_last_looks`)."""
        here = project.resolve()
        at_work = [one for watches in list(self._watches.values()) for one in watches]
        async with contextlib.AsyncExitStack() as held:
            # (Each once: a lock taken twice would wait for itself.)
            for watch in {id(one): one for one in [*at_work, *self._last_looks]}.values():
                if (
                    watch.ctx is not None
                    and watch.ctx.root
                    and Path(watch.ctx.root).resolve() == here
                ):
                    await held.enter_async_context(watch.looking)
            yield

    def _beside_others(self: "AgentRunner", ctx: Ctx) -> list["_Watch"]:
        """The other native agents at work in this agent's project itself: another chat's, and of
        its own those that only look, or beside one that does. (Its chat's others take turns there:
        `_native_place`. One in a copy of its own writes in that.)
        shortcut: a command KOLONİ runs there for another chat's agent on an API model is not
        seen; count those too if its files are seen put down to a CLI."""
        return [
            one
            for watches in list(self._watches.values())
            for one in watches
            if one.ctx is not None
            and one.copy is None
            and one.ctx.root == ctx.root
            and one.ctx.agent_id != ctx.agent_id
            and (one.ctx.cid != ctx.cid or _only_looks(ctx) or _only_looks(one.ctx))
        ]

    def _shared_with(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether one of those can write there (`_Watch.shared`)."""
        return any(one.ctx and _writes_there(one.ctx) for one in self._beside_others(ctx))

    def _begins_beside(self: "AgentRunner", ctx: Ctx, watch: "_Watch") -> None:
        """An agent's work in the project itself begins: it and each of those share it from now."""
        if watch.copy is not None:
            return
        watch.shared = watch.shared or self._shared_with(ctx)
        for one in self._beside_others(ctx) if _writes_there(ctx) else ():
            one.shared = True

    async def _look(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        how: str,
        parent: str | None = None,
        named: Collection[str] = (),
    ) -> set[str]:
        """Look at the project again, off the event loop, and record what differs - a file that
        steers agents as any other.

        `parent`: the sub-agent of the CLI's own whose tool gave cause to look. What is
        found is put down to it - which is a guess, were the CLI itself changing files at
        the same moment. `named`: the files its step that ended well says it wrote."""
        async with watch.looking:
            # (Asked before it reads: who begins or ends meanwhile counts for the next look too.)
            shared, watch.shared = watch.shared, self._shared_with(ctx)
            found = await asyncio.to_thread(watch.view.changes)
            watch.scratch |= {one[0]: one for one in found if koloni.scratch(one[0])}
            its = [watch.scratch.pop(one) for one in named if one in watch.scratch]
            found = [one for one in found if one not in its] + its
            shared = shared or watch.shared
            beside = watch.copy is None and (shared or _no_own_writes(ctx))
            recorded = self._record_found(
                ctx, transcript, found, how, parent, watch.copy, named, shared, watch.unwritten
            )
            made, watch.view.made = watch.view.made, set()
            await self._record_made(ctx, watch.view.root, made, watch.copy)
            # (Nor what changed closed to KOLONİ, beside one that changes nothing: not its.)
            closed = [] if _changes_nothing(ctx) else watch.view.blocked
            closed = [one for one in closed if one in named or not koloni.scratch(one)]
            for relative in closed[:MAX_CHANGES_PER_LOOK]:
                # There, but closed to KOLONİ: say so rather than say nothing.
                self._note(
                    ctx,
                    transcript,
                    "write_file",
                    {"path": relative},
                    "succeeded",
                    f"{IN_THE_PROJECT if beside else how}: {relative} (KOLONİ is not allowed to "
                    "read it, so there is no diff)",
                    parent=parent,
                )
            blocked = set(closed)
        own = recorded & set(named) if beside else recorded
        if watch.copy is None and own:
            # Its own in the project, not a change there of a CLI at work in a copy
            # beside it (`_look_at_project`, `IN_THE_PROJECT`).
            await self.seen_in_project(str(watch.view.root), own)
        return recorded | blocked

    def _native_looks(self: "AgentRunner", root: str | None, more: int) -> None:
        """A native agent's watch of this project starts (+1), or has had its last look (-1).
        Once none is left there, what KOLONİ wrote there for agents is forgotten: a later
        turn's look is told apart from a snapshot taken after it (`_wrote_for`)."""
        if root is None:
            return
        here = str(Path(root).resolve())
        self._native_in[here] = self._native_in.get(here, 0) + more
        if self._native_in[here] <= 0:
            del self._native_in[here]
            for key in [key for key in self._wrote_for if key[0] == here]:
                del self._wrote_for[key]

    def _still_wrote_for(
        self: "AgentRunner", here: str, found: tuple[str, str | None, str | None]
    ) -> bool:
        """Whether a file found changed holds what KOLONİ last wrote there for an agent
        (`_seen_by_watchers`). One that holds anything else is no longer KOLONİ's write."""
        key = (here, found[0])
        if key not in self._wrote_for:
            return False
        if self._wrote_for[key] == sha256_text(found[2]):
            return True
        del self._wrote_for[key]
        return False

    def _record_found(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        found: list[tuple[str, str | None, str | None]],
        how: str,
        parent: str | None = None,
        copy: copies.Copy | None = None,
        named: Collection[str] = (),
        shared: bool = False,
        unwritten: set[str] | None = None,
    ) -> set[str]:
        """Write down files that differ from what they last held; returns their paths.
        `copy`: the working copy they were found in - then the changes are on record
        as made there ("in_copy"), not as in the project, and only what the copy itself
        changes is written down: a file another agent's changes brought into it
        (`Copy.refresh`) is not the CLI's doing. `named`: as `_look`'s - its own, whatever it was
        started with (agy, reading only, by the user's own settings). `shared`: another chat's
        agent may have written what is not `named` (`_Watch.shared`). `unwritten`: its watch's, of
        the files past the most one look writes down."""
        # (What a command left in `.koloni/` is no work of its: a browser's profile there was "wrote
        # 110 files". What its own write tool wrote is.)
        found = [one for one in found if one[0] in named or not koloni.scratch(one[0])]
        if copy is not None:
            found = [one for one in found if copy.state(one[0]) is not None]
        else:
            # What KOLONİ itself wrote in the project and is still as it wrote it
            # (`koloni.its_own`: `.koloni/.gitignore`, the page's rules) is not
            # the CLI's doing either.
            here = str(Path(ctx.folder).resolve())
            found = [
                one
                for one in found
                if not koloni.its_own(here, one[0], None if one[2] is None else one[2].encode())
            ]
            # Nor what KOLONİ wrote there for another agent, taken in from its copy say, and
            # still as it wrote it - however this look and that write met in time (a look waits
            # for Take in's writes, `_looks_held`).
            # shortcut: another write of KOLONİ's for an agent (its write_file in the project,
            # a branch's merge) still under way when a look read it is put down to the CLI; hold
            # the looks off those writes too if that is seen.
            found = [one for one in found if not self._still_wrote_for(here, one)]
        if _changes_nothing(ctx):  # (what changed beside it, at work at once: not its)
            return set()
        if copy is None and (shared or _no_own_writes(ctx)):
            said = {one[0]: how if one[0] in named else IN_THE_PROJECT for one in found}
        else:
            said = {one[0]: how for one in found}
        unnamed = [one for one in found if said[one[0]] == IN_THE_PROJECT]
        if copy is None and unnamed:
            theirs = self._other_chats(ctx, unnamed)
            found = [one for one in found if one[0] not in theirs]
            said = {one[0]: said[one[0]] for one in found}
        hidden = {path for path in said if said[path] == IN_THE_PROJECT and secret_in_project(path)}
        for relative in sorted(hidden)[:MAX_CHANGES_PER_LOOK]:
            # Maybe the user's own: what a secret file holds is kept nowhere and shown to no
            # model - its name only.
            self._note(
                ctx,
                transcript,
                "write_file",
                {"path": relative},
                "succeeded",
                f"{IN_THE_PROJECT}: {relative} (a secret file: KOLONİ keeps no copy of it)",
                parent=parent,
            )
        found = [one for one in found if one[0] not in hidden]
        if not found:
            return hidden
        seen = {one[0] for one in found}
        unwritten = set() if unwritten is None else unwritten
        # (one it made unrecorded is new when it is first written down, and no news once gone)
        found = [
            (path, None if path in unwritten else before, after)
            for path, before, after in found
            if after is not None or path not in unwritten
        ]
        unwritten -= seen
        # The files nearest the project's top first: a library put into a folder of its own took all
        # the places, and the letter it was for was on no record (live, 1 Jan 2027).
        # shortcut: work deeper than the heap beside it is still passed over; count by folder then.
        if len(found) > MAX_CHANGES_PER_LOOK:
            found.sort(key=lambda one: one[0].count("/"))
        unwritten |= {one[0] for one in found[MAX_CHANGES_PER_LOOK:] if one[1] is None}
        if not found:
            return hidden | seen
        message_id = transcript.take()  # one look is one step, however many files
        for relative, before, after in found[:MAX_CHANGES_PER_LOOK]:
            name = (
                "delete_file" if after is None else "write_file" if before is None else "edit_file"
            )
            call_id = self._note(
                ctx, transcript, name, {"path": relative}, None, None, message_id, parent
            )
            with self._factory() as session:
                row = FileChange(
                    run_id=ctx.run_id,
                    agent_id=ctx.agent_id,
                    tool_call_id=call_id,
                    path=relative,
                    kind="delete" if after is None else "create" if before is None else "modify",
                    before_content=before,
                    after_content=after or "",
                    before_sha=sha256_text(before),
                    # A deleted file has no content to take a digest of.
                    after_sha=sha256_text(after) or DELETED_SHA,
                    status="in_copy" if copy else "applied",
                    decided_at=None if copy else now(),
                    origin=told_changes.BESIDE if said[relative] == IN_THE_PROJECT else "cli",
                )
                session.add(row)
                session.commit()
                payload = file_change_out(row)
            self.bus.emit(ctx.cid, ctx.run_id, "file_change.created", payload)
            _, added, removed = unified_diff(before, after or "", relative)
            # (In a copy nothing was changed under anyone: taking it in compares.)
            under_whom = "" if copy else self._changed_under(ctx, relative, row.after_sha)
            self._set_call(
                ctx.cid,
                call_id,
                status="succeeded",
                ended_at=now(),
                result=f"{said[relative]}: {relative} (+{added} -{removed}){under_whom}",
            )
        more = len(found) - MAX_CHANGES_PER_LOOK
        if more > 0:
            self._note(
                ctx,
                transcript,
                "files_changed",
                {"count": more},
                "succeeded",
                f"{more} more files changed at the same time; they are not recorded one by one",
                message_id,
                parent,
            )
        return hidden | seen

    def _other_chats(
        self: "AgentRunner", ctx: Ctx, found: list[tuple[str, str | None, str | None]]
    ) -> set[str]:
        """Which of these files hold just what an answer of another chat, at work in the project
        during this one, wrote there last by its own record: that chat's work, on record once - as
        what KOLONİ writes for another chat's agent is (`_seen_by_watchers`). So with one of this
        answer's own beside this one, where it is known to be that one's. None this answer has
        any other later record of: put back since, by whom is not known.
        shortcut: one this look finds before the other's CLI has told of it is still not known
        whose; hold the look if that is seen often."""
        with self._factory() as session:
            wrote = session.execute(
                select(
                    FileChange.path,
                    FileChange.after_sha,
                    FileChange.run_id,
                    FileChange.agent_id,
                    FileChange.origin,
                )
                .where(
                    FileChange.run_id.in_([*self._runs_beside(ctx.run_id), ctx.run_id]),
                    FileChange.status == "applied",
                    or_(FileChange.run_id == ctx.run_id, told_changes.on_record()),
                )
                .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
            )
            last = {
                path: sha
                if run != ctx.run_id or (agent != ctx.agent_id and origin != told_changes.BESIDE)
                else None
                for path, sha, run, agent, origin in wrote
            }
        return {
            path
            for path, _before, after in found
            if last.get(path) == (sha256_text(after) or DELETED_SHA)
        }

    def _changed_under(self: "AgentRunner", ctx: Ctx, relative: str, sha: str) -> str:
        """A change found on disk while a CLI that does not ask first worked is to a file
        another agent holds: nothing could be held back, so it is said. Returns what the
        change's record adds ("" when nobody else held the file), and leaves the holder
        a note for its next step - once, like any note. It names nobody: the user may have saved
        it. Nothing where the file holds (`sha`) what the holder's own last change left there.
        shortcut: a look between its write and its record still tells it; hold that look if seen."""
        holder = self.claims.holder(ctx.folder, relative)
        if holder is None or holder == ctx.agent_id or holder in self._line(ctx):
            return ""
        with self._factory() as session:
            its_own = select(FileChange.after_sha).where(
                FileChange.agent_id == holder,
                FileChange.path == relative,
                FileChange.status == "applied",
                FileChange.origin != told_changes.BESIDE,
            )
            newest = literal_column("file_changes.rowid").desc()
            if session.scalar(its_own.order_by(newest).limit(1)) == sha:
                return ""
        held_by = self._ctxs.get(holder)
        if held_by is not None:
            said = CHANGED_BY_SOMEBODY.format(path=relative)
            self._send(ctx, held_by, said, delivered=False, koloni=True)
        return "; " + CHANGED_WHILE_HELD.format(name=self._name_of(holder))

    async def _own_plan_kept(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", steps: list[dict]
    ) -> None:
        """The Orchestrator's plan as its CLI's own tool showed it (Codex's), kept as its steps. In
        an approved plan's work that plan's steps are the request's: it only marks those it has in
        their words (`marked`), and shows as it is in its window alone."""
        with self._factory() as session:
            last, points, approved = self._list_so_far(session, request_of(session, ctx.run_id))
        # (Codex numbers none: one that goes on with a numbered list keeps its numbers.)
        steps = marked(steps, last) if approved else brought_up(steps, last, {})[0]
        if steps != last or not approved:
            kept = {"steps": steps} | ({"done_when": points} if points else {})
            self._note(ctx, transcript, "update_plan", kept, "succeeded", None)
            await self._document_marked(ctx, steps, approved)

    async def _observe(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        phase: str,
        item: dict,
    ) -> None:
        """Turn one thing a native CLI did with its own tools into KOLONİ's records."""
        kind = item.get("type")
        if kind == "live":  # (`run_native`: shown, on no record - but the Orchestrator's plan)
            if item.get("plan") and ctx.depth == 0:  # (as its update_plan call: the Steps card)
                item = {**item, "plan": shown_steps(item["plan"])}
                await self._own_plan_kept(ctx, transcript, item["plan"])
            self._show_live(ctx, item)
            return
        self._touch(ctx)
        if kind == "skill_not_given":  # (`run_native`)
            self._skills_not_given(ctx, item["why"], item["name"])
            return
        if kind == "bridge_not_started":  # (agy's `run_native`: before its task)
            self._note(ctx, transcript, "koloni_tools", {}, "failed", str(item.get("why")))
            return
        if kind == "inside_not_given":  # (`run_native`: they are KOLONİ's agents only)
            names = [watch.roles.pop(name, (name, []))[0] for name in item.get("names") or []]
            self._note(
                ctx,
                transcript,
                "claude__agents",
                {"roles": names},
                "failed",
                f"not offered inside Claude Code: {item.get('why')}",
            )
            return
        if kind == "web_agent_given":  # (`agents_line`)
            watch.web_agent = True
            return
        if kind == "own_refusal":
            self._observe_refused(ctx, transcript, watch, item)
            return
        if kind == "structured_report":  # (`ClaudeNativeClient._control`)
            await self._observe_report(ctx, transcript, item)
            return
        if kind == "turn_over":  # (`_control`: it goes on; counted if it is cut off then)
            watch.spent = item["usage"]
            return
        if kind == "commands_cut":
            if watch.commands:
                watch.cut = f"{CUT_WITH_ANSWER}: {item['minutes']:.2g} minutes of silence"
                name = title_of(ctx.name or ctx.role)
                said = CUT_LINE.format(name=name, minutes=item["minutes"])
                self._koloni_line(ctx.cid, ctx.run_id, said)
            return
        await self._observe_use(ctx, transcript, watch, phase, item, kind)

    def _observe_refused(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", watch: "_Watch", item: dict
    ) -> None:
        """A tool of a CLI's own that its own check did not let run (`own_check.refused`): its row -
        a command's, a change's, any other's, or one made now - says "Not run" and why. Not one
        KOLONİ refused, which is on record so; what the CLI still says of it is no use of it."""
        use_id = str(item.get("id") or "")
        if use_id in watch.denied:
            return
        if use_id:
            watch.denied.add(use_id)
        why = masked(str(item.get("why")))[: risk_judge.WHY_CHARS]
        if command := watch.commands.pop(use_id, None):
            call_id, command_id = command
            with self._factory() as session:
                row = session.get_one(Command, command_id)
                row.status, row.started_at, row.ended_at = "refused", None, now()
                row.judged = risk_judge.not_run(why)
                session.commit()
                payload = command_event(row)
            self.bus.emit(ctx.cid, ctx.run_id, "command.updated", payload)
        elif change := watch.asked.pop(use_id, None):
            call_id, change_id = change
            self._close_asked_change(ctx, call_id, change_id, why)
        elif use_id in watch.asked_other:
            call_id = watch.asked_other.pop(use_id)
        else:
            tool, given = str(item.get("tool")), _as_dict(item.get("arguments"))
            named = given.get("file_path") or given.get("notebook_path")
            name = f"{getattr(ctx.model, 'command', 'claude')}__{tool}"
            name = "edit_file" if named and tool in CLAUDE_WRITES else name
            given = {"path": str(named)} if name == "edit_file" else given
            name = re.sub(r"[^A-Za-z0-9_-]", "_", name)[:64]
            under = watch.under(use_id)
            call_id = self._note(ctx, transcript, name, given, None, None, parent=under)
        said = f"Not run: {why}"
        self._set_call(ctx.cid, call_id, status="denied", result=said, ended_at=now())

    async def _observe_report(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", item: dict
    ) -> None:
        """Put on record a report a CLI handed back in its schema, or why none came. A report
        that came is what its findings are read from, and its text, if any, is its last word."""
        if "asked_again" in item:
            status, said = (
                "failed",
                (
                    "its report did not keep to its schema, so it was "
                    "asked once more: " + "; ".join(item["asked_again"])
                ),
            )
        elif "report" in item:
            status, said = (
                "succeeded",
                ("its report came back in its schema: its findings are read from it"),
            )
        else:
            why = "; ".join(item.get("errors") or []) or "none came back"
            status, said = "failed", f"no report in its schema ({why}): its words are its report"
        self._note(ctx, transcript, "report_schema", {}, status, said, transcript.said())
        if "report" in item:
            self._schema_reports[ctx.agent_id] = item["report"]  # (what `_found` reads)
            if item["report"]["report"].strip():  # (else its words stand)
                await transcript.on_text(item["report"]["report"].strip())  # (its last word)

    async def _observe_use(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        phase: str,
        item: dict,
        kind,
    ) -> None:
        """Handle one use of a tool by its id: an announcement is noted, a use refused before it
        acted is skipped (it did not happen), a sub-agent of the CLI's own or the end of one asked
        about is recorded; anything else goes to `_observe_done`."""
        use_id = str(item.get("id") or "")
        if phase == "announced":
            watch.announced.add(use_id)
            if item.get("parent"):
                watch.inside[use_id] = str(item["parent"])
            return
        if use_id and use_id in watch.denied:
            return  # refused before it acted: it did not happen
        under = watch.under(use_id)
        if kind == "sub_agent":
            self._observe_sub_agent(ctx, transcript, watch, phase, item, use_id, under)
            return
        if use_id in watch.asked and kind != "file_change":
            # A change that was approved, and then the CLI's own tool failed.
            call_id, change_id = watch.asked.pop(use_id)
            reason = str(_as_dict(item.get("error")).get("message") or "the tool failed")
            self._close_asked_change(ctx, call_id, change_id, reason[:500])
            return
        if use_id in watch.asked_other and phase == "completed":
            self._observe_other_end(ctx, watch, use_id, item)
            return
        await self._observe_done(ctx, transcript, watch, phase, item, kind, under)

    def _observe_sub_agent(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        phase: str,
        item: dict,
        use_id: str,
        under,
    ) -> None:
        """Record a sub-agent of the CLI's own, started or ended, as one tool call."""
        if phase == "started":
            # A sub-agent of the CLI's own is not an agent of KOLONİ's: one tool call,
            # running for as long as the sub-agent works. Where leave for it was asked
            # in words, the call made for that question is the one.
            name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{item.get('server')}__{item.get('tool')}")
            said = _as_dict(item.get("arguments"))
            # One of the roles offered to it: which, on its record beside what it asked
            # - by KOLONİ only: one the model wrote into its own input is not kept. (Claude
            # Code's Agent names it subagent_type, Copilot's task agent_type: `OwnAgents`.)
            given = {key: value for key, value in said.items() if key != "koloni_role"}
            asked = watch.asked_other.pop(use_id, None)
            kind = "agent_type" if item.get("server") == "copilot" else "subagent_type"
            if role := watch.roles.get(str(given.get(kind))):
                given = {**given, "koloni_role": role[0]}
            if asked and (role or "koloni_role" in said):
                self._set_call(ctx.cid, asked, arguments=json.dumps(given))
            watch.subs[use_id] = asked or self._note(
                ctx,
                transcript,
                name[:64],
                given,
                None,
                None,
                parent=under,
            )
            watch.at_work.add(use_id)
        elif use_id in watch.at_work:
            watch.at_work.discard(use_id)
            ended = {"completed": "succeeded", "failed": "failed"}
            self._set_call(
                ctx.cid,
                watch.subs[use_id],
                ended_at=now(),
                status=ended.get(str(item.get("status")), "interrupted"),
                result=_kept(str(item.get("text") or "")),
            )

    def _observe_other_end(
        self: "AgentRunner", ctx: Ctx, watch: "_Watch", use_id: str, item: dict
    ) -> None:
        """Record the end of a tool put on record as it was allowed (`_approve`)."""
        call_id = watch.asked_other.pop(use_id)
        if item.get("status") == "unknown":
            self._not_said(ctx, call_id)
            return
        failed = bool(item.get("error")) or item.get("status") == "failed"
        name = f"{item.get('server')}__{item.get('tool')}"
        said = "".join(
            str(block.get("text") or "")
            for block in _as_dict(item.get("result")).get("content") or []
            if isinstance(block, dict)
        )
        # (One the CLI never said the end of is not put down as done: `NEVER_ENDED`.)
        ended = item.get("status") == "interrupted"
        looked = f"{item['looked']}\n" if item.get("looked") else ""  # (`copilot_own`)
        self._set_call(
            ctx.cid,
            call_id,
            ended_at=now(),
            status="interrupted" if ended else "failed" if failed else "succeeded",
            result=NEVER_ENDED if ended else looked + _kept(said),
        )
        if not (ended or failed) and name in IMAGE_LOOKS and watch.transcript is not None:
            given, under = _as_dict(item.get("arguments")), watch.under(use_id)
            self._own_look(ctx, watch.transcript, watch, call_id, name, given, said, under, False)

    async def _observe_done(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        phase: str,
        item: dict,
        kind,
        under,
    ) -> None:
        """Record a command, a file change, an MCP tool or a web search of the CLI's."""
        if kind == "command_execution":
            await self._observe_command(ctx, transcript, watch, phase, item)
        elif kind == "file_change" and phase == "completed":
            await self._observe_changes(ctx, transcript, watch, item)
            await self._mark_told(ctx, watch, item)
        elif kind == "mcp_tool_call" and phase == "completed":
            self._observe_mcp(ctx, transcript, watch, item, under)
        elif kind == "web_search" and phase == "completed":
            self._note(
                ctx,
                transcript,
                "web_search",
                {"query": str(item.get("query") or "")},
                "succeeded",
                "",
                parent=under,
            )

    def _not_said(self: "AgentRunner", ctx: Ctx, call_id: str) -> None:
        """A call whose CLI ended its turn by itself and never said how this ended."""
        self._set_call(ctx.cid, call_id, status="unknown", result=NOT_SAID, ended_at=now())

    def _observe_mcp(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", watch: "_Watch", item: dict, under
    ) -> None:
        """Record a tool of an MCP server the CLI used, once done: refused, cut off, or ended."""
        if item.get("status") in ("interrupted", "unknown") and item.get("id") in watch.commands:
            return  # (a command on record since it was asked about: `_settle_watch` ends it)
        error = item.get("error")
        said = "".join(
            str(block.get("text") or "")
            for block in _as_dict(item.get("result")).get("content") or []
            if isinstance(block, dict)
        )
        failed = bool(error) or item.get("status") == "failed"
        reason = _as_dict(error).get("message") or error
        # A name any model can be shown later: letters, digits, _ and - only.
        name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{item.get('server')}__{item.get('tool')}")
        if item.get("status") in ("denied", "declined"):
            # The CLI itself refused its own tool, or KOLONİ declined a request of the
            # CLI's (`CodexNativeClient._decide`): on record as denied, never as done.
            why = (
                str(reason)
                if item["status"] == "declined"
                else f"refused by the CLI: {reason or 'no reason given'}"
            )
            self._note(
                ctx,
                transcript,
                name[:64],
                _as_dict(item.get("arguments")),
                "denied",
                _kept(why),
                parent=under,
            )
            return
        if (how := item.get("status")) in ("interrupted", "unknown"):
            # It started, and the CLI never said how it ended: not put down as done.
            self._note(
                ctx,
                transcript,
                name[:64],
                _as_dict(item.get("arguments")),
                how,
                NOT_SAID if how == "unknown" else NEVER_ENDED,
                parent=under,
            )
            return
        self._observe_mcp_ended(ctx, transcript, watch, item, under, name, said, failed, reason)

    def _observe_mcp_ended(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        item: dict,
        under,
        name: str,
        said: str,
        failed: bool,
        reason,
    ) -> None:
        """Put on record an MCP tool that ran to its end; an image it looked at is shown."""
        # (One it never asked about: Copilot's own tools; Claude Code's past
        # its hook.)
        unasked = f"{_unasked_note(ctx)}\n" if item.get("unasked") is True else ""
        unasked += f"{item['looked']}\n" if item.get("looked") else ""
        result = unasked + _kept(f"error: {reason}" if failed and reason else said)
        call_id = self._note(
            ctx,
            transcript,
            name[:64],
            _as_dict(item.get("arguments")),
            "failed" if failed else "succeeded",
            result,
            parent=under,
        )
        if not failed and name in IMAGE_LOOKS:
            # Never put to KOLONİ: Codex's imageView (no request comes for it), agy's
            # reading only (no hook), and whatever the CLI says ran unasked.
            unasked = (
                name == "codex__imageView"
                or item.get("unasked") is True
                or name.startswith("agy__")
                and bool(getattr(ctx.model, "reads", False))
            )
            self._own_look(
                ctx,
                transcript,
                watch,
                call_id,
                name,
                _as_dict(item.get("arguments")),
                result,
                under,
                unasked,
            )

    async def _observe_command(
        self: "AgentRunner", ctx, transcript, watch: "_Watch", phase, item
    ) -> None:
        """Record a command the CLI ran with its own tool when it is first seen; once it completes,
        its output (the environment's secret values hidden) and how it ended, and then a look at
        what it changed. `looked`: who looked at it, where KOLONİ was not asked (`codex_own`). One
        its CLI moved to the background goes on, its row running, till it is said how it ended
        (`_settle_watch`: not known where it never is)."""
        cid, run_id = ctx.cid, ctx.run_id
        # Without an id a start and its end cannot be told to belong together.
        item_id = str(item.get("id") or f"anonymous-{phase}-{uuid.uuid4().hex}")
        under = watch.under(item_id)
        looked = {"kind": "risk", "verdict": "off", "why": item.get("looked"), "model": ""}
        judged = {**looked, "looked": False} if looked["why"] else None
        if item_id not in watch.commands:
            text = str(item.get("command") or "")
            call_id = self._note(
                ctx, transcript, "run_command", {"command": text}, None, None, parent=under
            )
            with self._factory() as session:
                row = Command(
                    run_id=run_id,
                    agent_id=ctx.agent_id,
                    tool_call_id=call_id,
                    command=text,
                    cwd=None,
                    location="host",
                    status="running",
                    started_at=now(),
                    timeout_seconds=0,
                    origin="cli",
                    judged=judged,
                )
                session.add(row)
                session.commit()
                watch.commands[item_id] = (call_id, row.id)
                payload = command_out(row)  # whole, as a client builds its row from it
            self.bus.emit(cid, run_id, "command.created", payload)
        if phase != "completed":
            return
        goes_on = item.get("status") == "background"
        call_id, command_id = watch.commands[item_id]
        if not goes_on:
            del watch.commands[item_id]
        # Hidden as KOLONİ's own commands' is, for the screen, the record and other agents.
        # (The CLI's own model has read it whole already.)
        mask = OutputMask(secret_values(os.environ))
        output = mask.hide(str(item.get("aggregated_output") or ""))
        code = item.get("exit_code")
        # A client that is watching gets the output before the command is closed.
        if output:
            self.bus.emit_transient(
                cid, "command.output", {"command_id": command_id, "text": output}
            )
        with self._factory() as session:
            row = session.get_one(Command, command_id)
            output = f"{row.output}\n{output}".strip() if row.output else output  # (moved aside)
            # (by the whole of it: what an earlier part was cut to says nothing of the rest)
            row.output_truncated = row.output_truncated or len(output) > MAX_STORED_OUTPUT
            if item.get("unasked") is True:
                watch.unasked.add(command_id)
            if goes_on:
                row.judged, row.output = judged or row.judged, output[:MAX_STORED_OUTPUT]
                session.commit()
                return
            # (Cut off by a Stop, its CLI says only that it failed.)
            cut = code is None and item.get("status") == "failed" and not item.get("blocked")
            cut = cut and bool(self._stop_of(ctx.agent_id) or self._turn_ends(ctx))
            # (one its CLI was let run and never said a word of: `CodexNativeClient`.)
            row.status = (
                "failed_to_start"
                if item.get("never_started")
                else "killed"
                if cut
                else "blocked"
                if item.get("blocked")
                else "unknown"
                if item.get("status") == "unknown"
                else "exited"
            )
            row.ended_at, row.judged = now(), judged or row.judged
            row.exit_code = code if isinstance(code, int) else None
            row.output = output[:MAX_STORED_OUTPUT]
            session.commit()
            payload = command_event(row)
        self.bus.emit(cid, run_id, "command.updated", payload)
        shown = (
            output
            if len(output) <= OBSERVED_RESULT_CHARS
            else (
                output[:OBSERVED_RESULT_CHARS]
                + "\n[the rest is in the command's record]"
                + (
                    RECALL_HINT.format(id=call_id)
                    if getattr(ctx.model, "collaborates", True)
                    and recallable("run_command", None, None, row.command)
                    else ""
                )
            )
        )
        # A CLI that gives no exit code may still say the command failed.
        # Or say it ended well where its sandbox refused it (`model_native.WRITE_REFUSED`).
        blocked = item.get("blocked")
        failed = bool(blocked) or row.exit_code is None and item.get("status") == "failed"
        ended = "no exit code reported" if row.exit_code is None else f"exit code {row.exit_code}"
        if blocked:
            ended += f", {blocked}"
        # (One it never asked about - its own rules let it, say - is said to be.)
        unasked = f"{_unasked_note(ctx)}\n" if command_id in watch.unasked else ""
        result = f"{unasked}{ended}\n{shown}".rstrip()
        status = "failed" if failed else "succeeded"
        if row.status == "unknown":
            status, result = "unknown", f"{unasked}{NOT_SAID}"
        elif row.status == "killed":
            status, result = "interrupted", f"{unasked}{self._cut_off_by(ctx)}\n{shown}".rstrip()
        self._set_call(cid, call_id, status=status, ended_at=now(), result=result)
        self._counted(
            ctx,
            call_id,
            ToolCallRequest(call_id, "run_command", json.dumps({"command": row.command})),
            status,
            result,
            own=True,
        )
        # A command can change files without saying so.
        await self._look(ctx, transcript, watch, "changed by a command the CLI ran", under)
        if watch.project is not None:
            await self._look_at_project(ctx, transcript, watch, under)

    async def _observe_changes(self: "AgentRunner", ctx, transcript, watch: "_Watch", item) -> None:
        """The CLI says it changed files. What changed is read off the project itself
        (the CLI does not wait to be watched, and a path it names may be anywhere)."""
        root = watch.view.root.resolve()  # the project, or the copy it was started in
        # (Who looked at it, where KOLONİ was not asked: `codex_own`.)
        looked = f" ({item['looked']})" if item.get("looked") else ""
        use_id = str(item.get("id") or "")
        under = watch.under(use_id)
        # (A patch of Codex's was asked about file by file: `parts`, the id of each; and
        # `unasked`, those of its files it changed without being asked about them.)
        for named in [one for one in item.get("unasked") or [] if isinstance(one, str)]:
            self._note(
                ctx,
                transcript,
                "edit_file",
                {"path": named},
                "succeeded",
                f"{_unasked_note(ctx)}: {named}",
                parent=under,
            )
        asked = [
            watch.asked.pop(one)
            for one in (use_id, *(item.get("parts") or ()))
            if one in watch.asked
        ]
        if asked:
            # Changes let be made outside the project: each one's record is its proposal.
            # Whatever else is found, in it, is written down.
            async with watch.looking:
                found = await asyncio.to_thread(watch.view.changes)
                self._record_found(
                    ctx,
                    transcript,
                    found,
                    "changed by the CLI",
                    under,
                    watch.copy,
                    shared=watch.shared,
                )
            declined = "the patch it was part of was declined" if item.get("declined") else None
            for call_id, change_id in asked:
                self._close_asked_change(ctx, call_id, change_id, declined)
            return
        # A step that ended in an error is on record as failed: what the looks find is
        # written down, and nothing it only named is said to have changed.
        failed = item.get("status") == "failed"
        changes = [c for c in item.get("changes") or [] if isinstance(c, dict)]
        named = [] if failed else [_within(root / str(c.get("path")), root) for c in changes]
        its = [one for one in named if one is not None]
        recorded = await self._look(
            ctx, transcript, watch, f"changed by the CLI{looked}", under, its
        )
        for change in changes:
            path, how = change.get("path"), change.get("kind")
            name = "write_file" if how == "add" else "edit_file"
            # A path that is not whole is one in the folder the CLI works in.
            target = root / str(path)
            relative = _within(target, root)
            if relative is None:
                straight = await self._changed_in_project(ctx, transcript, watch, target, under)
                # (A file of the project's that was looked at and not found changed: no note.)
                if straight is None and not failed:
                    where = "its working copy" if watch.copy else "the project folder"
                    self._note(
                        ctx,
                        transcript,
                        name,
                        {"path": str(path)},
                        "succeeded",
                        f"changed a file outside {where}; KOLONİ keeps no copy{looked}",
                        parent=under,
                    )
                continue
            if relative in recorded or how == "delete" or failed:
                continue  # on record now, or (a deletion) noticed at an earlier look
            why = (
                "already shown in the change before"
                if watch.view.covers(relative)
                else "what it held before is not known, so there is no diff"
            )
            self._note(
                ctx,
                transcript,
                name,
                {"path": relative},
                "succeeded",
                f"changed by the CLI{looked}: {relative} ({why})",
                parent=under,
            )

    async def _mark_told(self: "AgentRunner", ctx: Ctx, watch: "_Watch", item: dict) -> None:
        """Of the changes the looks found in the files this step of the CLI's names, those that are
        exactly what the CLI said it wrote (`told_changes`) are marked as its own to the last line
        (`TOLD`): the git tool's stage with `own` takes them. Any other stays as it was seen - it
        can hold the user's own save. Not in a copy: its branch is committed whole."""
        if watch.copy is not None or item.get("status") == "failed":
            return
        root, use_id = watch.view.root.resolve(), str(item.get("id") or "")
        for n, change in enumerate(item.get("changes") or []):
            relative = _within(root / str(change.get("path")), root)
            if relative is None or change.get("said") is None:
                continue
            # (each file of a patch is asked about under an id of its own: `_permit`)
            asked = next((one for one in (use_id, f"{use_id}:{n}") if one in watch.over), None)
            if asked is not None:
                change = {**change, "on": watch.over.pop(asked)}
            said = watch.told.setdefault(relative, [])
            said.append(change)
            del said[: -told_changes.MOST_SAID]
            own = await asyncio.to_thread(self._told_rows, ctx, relative, list(said))
            if own is not None:  # (a look found it before its CLI told of it: its own after all)
                row, result = own
                self.bus.emit(ctx.cid, ctx.run_id, "file_change.updated", row)
                how = "changed by the CLI" + (f" ({item['looked']})" if item.get("looked") else "")
                result = result.replace(IN_THE_PROJECT, how, 1)
                self._set_call(ctx.cid, row["tool_call_id"], result=result)

    def _told_rows(
        self: "AgentRunner", ctx: Ctx, relative: str, said: list[dict]
    ) -> tuple[dict, str] | None:
        """`_mark_told` of one file: its newest change alone, against what the CLI said
        (`told_changes.is_told`) - on an older one, a save of the user's say, the same words can
        give the same text. The change as the page has it, and its call's result, where it was not
        known whose till now. Blocking."""
        with self._factory() as session:
            row = session.scalar(
                select(FileChange)
                .where(
                    FileChange.run_id == ctx.run_id,
                    FileChange.agent_id == ctx.agent_id,
                    FileChange.path == relative,
                    FileChange.status == "applied",
                )
                .order_by(FileChange.created_at.desc(), literal_column("file_changes.rowid").desc())
                .limit(1)
            )
            unknown = row is not None and row.origin == told_changes.BESIDE
            if row is None or not (unknown or row.origin == "cli") or row.kind == "delete":
                return None
            if not told_changes.is_told(row.before_content, row.after_content, said):
                return None
            row.origin = told_changes.TOLD
            session.commit()
            call = session.get(ToolCall, row.tool_call_id) if unknown else None
            return (file_change_out(row), call.result or "") if call else None

    async def _changed_in_project(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        target: Path,
        parent: str | None,
    ) -> bool | None:
        """A CLI at work in a copy says it changed a file by a path that is not in the
        copy. Where that is a file of the project itself, the change is one made in the
        project like any a CLI makes there: on record as that - not as in the copy -
        with what the file held before, so that it is seen and can be taken back. None
        where it is no file of the project's (or the project is not watched), False
        where nothing is found changed there."""
        if watch.project is None:
            return None
        relative = _within(target, Path(ctx.folder).resolve())
        if relative is None:
            return None
        await self._look_at_project(ctx, transcript, watch, parent)
        return relative in watch.straight

    async def _look_at_project(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        parent: str | None,
        but: set[str] | frozenset[str] = frozenset(),
    ) -> None:
        """Look at the project a CLI in a copy was made from, and put down to the CLI
        what differs there. `but`: files KOLONİ has just written there for somebody else
        (`_seen_by_watchers`), which are taken in and not put down to it.

        shortcut: whatever else changes the project while it works (the user's editor,
        another agent's command) is found here too and on its record, which says who is
        not known (`IN_THE_PROJECT`); its own row's Revert is the user's to click.
        Tell them apart if that is ever wanted."""
        if watch.project is None:
            return
        async with watch.looking:
            found = await asyncio.to_thread(watch.project.changes)
        # All that is found, not one file alone: a look moves on what was last seen, so
        # what it is not asked about now would be found by no later look.
        watch.straight |= self._record_found(
            ctx,
            transcript,
            [one for one in found if one[0] not in but],
            IN_THE_PROJECT,
            parent,
        )

    async def _settle_watch(
        self: "AgentRunner", ctx: Ctx, watch: "_Watch", ended: bool = False
    ) -> None:
        """The CLI is done, or was stopped: say how things it was given leave for ended when it
        never reported them (`ended`: that is not known, nothing was cut off). A change is read off
        the disk; a command KOLONİ did not run itself cannot be known to have finished."""
        how, why = ("unknown", NOT_SAID) if ended else ("interrupted", UNFINISHED)
        # First what needs no look at the disk: a failure there must not leave these open.
        for call_id in list(watch.asked_other.values()):
            self._set_call(ctx.cid, call_id, status=how, result=why, ended_at=now())
        watch.asked_other.clear()
        # A sub-agent of its own that was never said to be done is not known to be.
        for use_id in list(watch.at_work):
            self._set_call(ctx.cid, watch.subs[use_id], status=how, result=why, ended_at=now())
        watch.at_work.clear()
        if watch.asked and watch.transcript is not None:
            found = await watch.look(watch.view.changes)
            self._record_found(
                ctx,
                watch.transcript,
                found,
                "changed by the CLI",
                copy=watch.copy,
                shared=watch.shared,
            )
            for call_id, change_id in list(watch.asked.values()):
                self._close_asked_change(ctx, call_id, change_id, None)
        watch.asked.clear()
        for call_id, command_id in list(watch.commands.values()):
            with self._factory() as session:
                row = session.get_one(Command, command_id)
                # (One approved that never ran was cut off by the turn's end.)
                cut = row.started_at is None
                state, said = ("interrupted", UNFINISHED) if cut else (how, why)
                by = watch.cut
                if not cut and row.output:  # (moved to the background: `_observe_command`)
                    unasked = f"{_unasked_note(ctx)}\n" if command_id in watch.unasked else ""
                    by = watch.cut or watch.stopped
                    state, said = "unknown", f"{unasked}{by or NOT_SAID}"
                if row.status in ("proposed", "approved", "running"):
                    row.status, row.ended_at = "killed" if by else state, now()
                    session.commit()
                payload = command_event(row)
            self.bus.emit(ctx.cid, ctx.run_id, "command.updated", payload)
            state = "interrupted" if by else state
            self._set_call(ctx.cid, call_id, status=state, result=said, ended_at=now())
        watch.commands.clear()

    def _cut_off_by(self: "AgentRunner", ctx: Ctx) -> str:
        """What cut an agent's CLI off, as its commands left in the background are told to end.
        shortcut: on Linux and macOS a command its CLI put in a session of its own may outlive it;
        not measured - say only that the CLI was stopped there if one is seen to."""
        if self._closing:
            return CUT_WITH_KOLONI
        if ctx.run_id in self._over:
            return CUT_WITH_ANSWER
        if stop := self._stop_of(ctx.agent_id):
            return stop
        # (its answer's own task is cancelled by the user's Stop alone, past the two above)
        return STOPPED_BY.format(who="the user") if self._turn_ends(ctx) else CUT_WITH_CLI

    def _close_asked_change(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        change_id: str,
        failure: str | None,
    ) -> None:
        """A change outside the project, let be made before the CLI made it: say how it ended. Its
        file is read, as one in the project is looked at: what it holds is the record, should it
        differ from what was shown (live: Copilot's writes there, made, were said to have failed;
        in what the files differed is not measured)."""
        with self._factory() as session:
            change = session.get_one(FileChange, change_id)
            unmade = "it was approved, and the CLI never made the change"
            try:
                # (`wide`: wherever it may write, `_native_outside`)
                held = _file_now(session, change, wide=True)
            except TooLarge:  # (it was not before - `_planned_edit`: written; its record as asked)
                held = change.after_content
            except (WorkspaceError, OSError):
                held = None
                unmade = "KOLONİ could not read the file: whether it changed is not known"
            sha = sha256_text(held)
            applied = (
                failure is None
                and held is not None
                and (sha == change.after_sha or sha != change.before_sha)
            )
            if applied and held is not None:
                change.after_content, change.after_sha = held, sha
            failure = failure or unmade
            change.status, change.decided_at = ("applied" if applied else "failed"), now()
            session.commit()
            payload = file_change_out(change)
            _, added, removed = unified_diff(
                change.before_content, change.after_content, change.path
            )
            path = change.path
        self.bus.emit(ctx.cid, ctx.run_id, "file_change.updated", payload)
        self._set_call(
            ctx.cid,
            call_id,
            ended_at=now(),
            status="succeeded" if applied else "failed",
            result=(f"applied: {path} (+{added} -{removed})" if applied else f"error: {failure}"),
        )

    def _settle_session(self: "AgentRunner", ctx: Ctx) -> None:
        """Close what a session that ended on its own left open: this agent's calls,
        changes, commands and questions, and any sub-agent still marked as at work."""
        self._interrupt_open_calls(ctx.run_id, ctx.cid, ctx.agent_id, ctx.calls_from, ctx.own_calls)
        if ctx.answering:
            return  # its sub-agents are at work for its own, unfinished call
        # Not those an opener did not wait for (`_run_from_cli`, the leads opened beside them
        # too), nor theirs: they work on, and what they report goes to the opener.
        going = self._went_on
        with self._factory() as session:
            agents = session.scalars(select(Agent).where(Agent.run_id == ctx.run_id)).all()
            below = {ctx.agent_id}
            for agent in agents:  # stored parents first
                if agent.parent_agent_id in below and agent.id not in going:
                    below.add(agent.id)
            left = [
                a.id
                for a in agents
                if a.id in below - {ctx.agent_id} and a.status not in AGENT_TERMINAL
            ]
        for agent_id in left:
            self._interrupt_open_calls(ctx.run_id, ctx.cid, agent_id)
            self._set_agent(
                ctx.cid,
                agent_id,
                status="failed",
                ended_at=now(),
                error="the agent that opened it stopped before it finished",
            )
