"""A way of the user's `/best` (`best_way`), looked at as it ends: the commands of
what is measured (try_ways' `measure`) run in its own copy (`_measure_in`), once for them all on the
project as it was before them (`_measure_start`), and KOLONİ's evidence of what each changed
(`_evidence`) - `BestWayMixin`."""

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent.ctx import Ctx, _GateRefused
from app.agent.words import CHECK_LEFT, MAX_PATHS_TOLD, UNFINISHED
from app.checked.ledger import MEASURE_CALL
from app.db.models import Message, now
from app.judge import risk_judge
from app.llm.model_client import ToolCallRequest
from app.shell import command_facts
from app.shell.command_runner import longest_seconds
from app.shell.foreground import STOPPED
from app.shell.web_reach import web_off_reason
from app.teams import way_values
from app.teams.way_evidence import Change, Evidence, evidence_of
from app.teams.way_values import Value
from app.toolbox.tools import ToolError
from app.workspace import copies, secret_in_project

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

# Before what the start's run said, on its record under the way: it is no run of its work.
OF_THE_START = "(KOLONİ ran this on the project as it was before the ways.)\n"
# The folder of the start's worktree: this and the id of the way it was made for, beside that one's.
START_IN = "before-"
GONE_TRIES = 20  # (half a second apart: `_start_gone`)
# A changed file's text is read for its lines up to so many bytes, so many files.
# shortcut: a file past these is counted, its lines not (`Change.known`); diff in a stream if met.
TEXT_READ = 256 * 1024
LINES_READ = 4000  # (a diff of two such texts stays short: difflib is quadratic at worst)
FILES_READ = 200


# A measure's longest where the user set none (`longest_seconds`), in seconds. An agent's command
# has none then, but one that never ends would hold the measures of the whole round, till Settings'
# hours for an agent after its answer (8) stop the ways themselves: the start and five ways fit in.
MEASURE_MOST = 3600


def why_none(ended: str | None, said: str, refused: dict | None, most: int = MEASURE_MOST) -> str:
    """Why a measure's command gave no exit code, in `way_values`'s words: `refused`, the record it
    was kept from running by (`_GateRefused`); else how its own record ended (None: it has none) and
    what the run said of it. `most`: its longest, in seconds."""
    if refused is not None:
        if refused.get("looked"):
            return way_values.JUDGED
        if refused.get("verdict") == "unasked":
            return way_values.NOT_JUDGED
        why = refused.get("why")
        if why == risk_judge.CAPPED_WHY:
            return way_values.CAPPED
        return way_values.CHANGED if why == risk_judge.CHANGED_AFTER else way_values.LIMITED
    if ended == "timed_out":
        return way_values.TIMED_OUT.format(minutes=most // 60)
    if ended in (None, "failed_to_start"):
        return way_values.NOT_STARTED
    return way_values.STOPPED_BY_USER if STOPPED in said else way_values.STOPPED


class BestWayMixin:
    """The part of the agent runner that measures a way and reads its evidence."""

    async def _measure_start(
        self: "AgentRunner", child: Ctx, copy: copies.Copy, command: str
    ) -> Value:
        """The project as it was before the ways, measured as they are: in a worktree of its
        own at the commit this one's branch (`copy`) began from, so with what the user had not
        committed. The worktree and its branch go whatever comes: its end, an error, Stop. One that
        could not be made has no value, and no way is lost.
        shortcut: a file git ignores that a way was given (`bring`) is not in it: a measure
        that needs it fails here, which is said; bring it here too if that is met.
        shortcut: KOLONİ killed meanwhile leaves the branch, with nothing of anyone's on it, for
        the user to delete; put it on record if that is ever seen."""
        commit = copy.snapshot_sha or (copy.start[1] if copy.start else None)
        if commit is None:
            return Value(why=way_values.NOT_STARTED)
        root = self.settings.runtime_root
        # (not begun with an agent's id: a start would take it for that agent's copy)
        name = copies.free(root, START_IN + child.agent_id)
        making = asyncio.ensure_future(
            asyncio.to_thread(copies.make_branch, copy.project, root, name, name[:15], at=commit)
        )
        try:
            made = await asyncio.shield(making)
            return await self._measure_in(child, made, command, OF_THE_START)
        except Exception as exc:
            log.warning("run %s: the project before was not measured: %r", child.run_id, exc)
            return Value(why=way_values.NOT_STARTED)
        finally:
            gone = asyncio.ensure_future(self._start_gone(making))
            self._removing.add(gone)  # (to its end, whatever Stop comes meanwhile)
            gone.add_done_callback(self._removing.discard)
            await asyncio.shield(gone)

    async def _start_gone(self: "AgentRunner", making: "asyncio.Future[copies.Copy]") -> None:
        """`_measure_start`'s worktree taken away with its branch, once its command is gone (one
        that could not be made left nothing: `copies.make_branch`). Tried again for a moment: on
        Windows a killed process may hold the folder shut a little longer, and no record of this
        branch would have the next start delete it."""
        with contextlib.suppress(Exception):
            made = await making
            for _try in range(GONE_TRIES):
                ending = self.commands.ending(made.workspace().root)
                await self._remove_copy_later(made, ending, True)
                if not os.path.lexists(made.root):
                    return
                await asyncio.sleep(0.5)
            log.warning("the folder and branch of a start's measure stay: %s", made.root)

    async def _measure_in(
        self: "AgentRunner", child: Ctx, copy: copies.Copy | None, command: str, of: str = ""
    ) -> Value:
        """`command` - the Orchestrator's, never the user's own word - run in `copy`: KOLONİ's call,
        on the way's record (`of` before what it said), held to the limits and put to the
        judge as any command of an agent's (`_run_in_copy`), each time, for `MEASURE_MOST` or the
        user's own longest at most; never in the project. What
        it writes there is put back (`Copy.put_back`). Returns the value it printed
        (`way_values.value_of`), or why there is none.
        shortcut: a way may change in its copy what the command reads, and so what it prints:
        the Orchestrator is told so (`best_way.VALUE_IS`), and it is not undone - what is measured
        is often the very file it was to change.
        shortcut: `Command.output` keeps the first 1 MiB - a measure that prints more loses its
        last line, and so its value."""
        with self._factory() as session:
            message_id = session.scalar(
                select(Message.id)
                .where(Message.agent_id == child.agent_id, Message.role == "assistant")
                .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
                .limit(1)
            )
            most = longest_seconds(session) or MEASURE_MOST
        if copy is None or message_id is None:
            return Value(why=way_values.NO_COPY)
        off = self._off()
        if "run_command" in off or web_off_reason(command, off):
            return Value(
                why=way_values.COMMANDS_OFF if "run_command" in off else way_values.WEB_OFF
            )
        moved = await asyncio.to_thread(lambda: [path for path, _kind, _state in copy.changes()])
        was, held = await asyncio.to_thread(copy.snapshot, moved)
        # (Under its own kind of call: KOLONİ's run, never one of the way's - `on_the_work`.)
        request = ToolCallRequest(
            f"{MEASURE_CALL}{uuid.uuid4().hex[:16]}",
            "run_command",
            json.dumps({"command": command}),
        )
        ((call_id, _payload),) = self._record_calls(child, message_id, [request])
        self._set_call(child.cid, call_id, status="running", started_at=now())
        code, output, said, ended, refused = None, "", UNFINISHED, None, None
        status = "interrupted"  # (what Stop leaves of it)
        which = command_facts.OF_BEFORE if of else command_facts.OF_A_WAY
        try:
            code, output, said, ended = await self._run_in_copy(
                child, copy.workspace(), command, call_id, most, which
            )
            status = "failed" if code is None else "succeeded"
        except ToolError as exc:
            said, refused = f"error: {exc}", exc.record if isinstance(exc, _GateRefused) else None
            status = "denied" if refused else "failed"
        finally:
            back = asyncio.ensure_future(
                self._measure_back(child.cid, call_id, copy, was, held, status, of + said)
            )
            self._removing.add(back)  # (to its end, whatever Stop comes meanwhile)
            back.add_done_callback(self._removing.discard)
            await asyncio.shield(back)
        if code is None:
            return Value(why=why_none(ended, said, refused, most))
        return (
            way_values.value_of(output)
            if code == 0
            else Value(why=way_values.FAILED.format(code=code))
        )

    async def _measure_back(
        self: "AgentRunner",
        cid: str,
        call_id: str,
        copy: copies.Copy,
        was: dict[str, str | None],
        held: dict[str, bytes | None],
        status: str,
        said: str,
    ) -> None:
        """What a measure's command wrote put back, once it is gone (Stop: its kill may still go
        on), and its call closed with how it ended."""
        try:
            ending = self.commands.ending(copy.workspace().root)
            await asyncio.gather(*ending, return_exceptions=True)
            touched = await asyncio.to_thread(copy.moved_since, was)
            if stuck := copy.put_back(touched, was, held):
                said += f"\n\n{CHECK_LEFT.format(files=', '.join(stuck[:MAX_PATHS_TOLD]))}"
            if touched:
                with contextlib.suppress(OSError):
                    copy.save()
        finally:
            self._set_call(cid, call_id, status=status, result=said, ended_at=now())

    async def _evidence(self: "AgentRunner", child: Ctx) -> Evidence | None:
        """KOLONİ's evidence of a way that finished (`way_evidence.evidence_of`): what it
        changed in its copy since that was seeded (`_seeded`) - read from disk, never from its
        records nor its words - and the facts read from that change. KOLONİ runs none of its tests:
        what it ran is its report's and its record's (`ledger.did`). Kept with its values
        (`_scored`): KOLONİ's record, no file of a copy. None where it has no copy of its own, or
        its evidence failed (logged): none made up."""
        copy, seeded = self._copies.get(child.agent_id), self._seeded.get(child.agent_id)
        if copy is None or seeded is None:
            return None
        try:
            moved = await asyncio.to_thread(copy.moved_since, seeded)
            if not moved or await self._changed_nothing(copy):
                return evidence_of([], nothing=True)
            changes = await asyncio.to_thread(
                self._changes_of, child.run_id, child.agent_id, copy, seeded, moved
            )
            return await asyncio.to_thread(evidence_of, changes)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # (no evidence is no reason to lose the way's work)
            log.warning("run %s: no evidence of %s: %r", child.run_id, child.agent_id, exc)
            return None

    def _changes_of(
        self: "AgentRunner",
        run_id: str,
        agent: str,
        copy: copies.Copy,
        seeded: dict[str, str | None],
        moved: list[str],
    ) -> list[Change]:
        """Each file of `moved` as it was when the copy was seeded and as it is: its text then is
        the one the copy was made from, where its digest is the seed's (else not known); a secret's
        is never read. Blocking: called in a thread."""

        def read(place) -> bytes | None:
            with contextlib.suppress(OSError):
                if place is not None and place.is_file() and place.stat().st_size <= TEXT_READ:
                    return place.read_bytes()
            return None

        def text(data: bytes | None) -> str | None:
            if data is None or b"\0" in data or data.count(b"\n") > LINES_READ:
                return None
            return data.decode("utf-8", "replace")

        found = []
        for at, path in enumerate(moved):
            was, here = seeded.get(path), copy.here(path)
            gone = here is None or not here.is_file()
            look = at < FILES_READ and not secret_in_project(path)
            then = [copy.started_from(path)] if look and was else []
            before = next(
                (one for one in then if one and hashlib.sha256(one).hexdigest() == was), None
            )
            after = read(here) if look and not gone else None
            found.append(Change(path, was is not None, gone, text(before), text(after)))
        return found
