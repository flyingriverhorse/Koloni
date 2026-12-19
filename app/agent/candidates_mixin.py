"""A candidate of the user's `/candidates` or `/evolve` (`chat_candidates`), measured as it ends:
the project's measure command run in its own copy (`_measure`), and KOLONİ's evidence of what it
changed there (`_evidence`) - `CandidatesMixin`."""

import asyncio
import contextlib
import hashlib
import json
import logging
import re
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent.ctx import Ctx
from app.agent.words import CHECK_LEFT, MAX_PATHS_TOLD
from app.checked.ledger import MEASURE_CALL
from app.checked.proof import is_test
from app.db.models import Conversation, Message, Project, now
from app.llm.model_client import ToolCallRequest
from app.shell.commands import web_off_reason
from app.teams import candidates, evolve
from app.teams.candidates import Change, Evidence, evidence_of
from app.toolbox.tools import ToolError
from app.workspace import copies, secret_in_project

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

NO_MEASURE = evolve.NO_MEASURE
MEASURE_TAIL = 10  # (lines)
# A changed file's text is read for its lines up to so many bytes, so many files.
# shortcut: a file past these is counted, its lines not (`Change.known`); diff in a stream if met.
TEXT_READ = 256 * 1024
LINES_READ = 4000  # (a diff of two such texts stays short: difflib is quadratic at worst)
FILES_READ = 200


def changes_of(
    runner: "AgentRunner", child: "Ctx", copy: copies.Copy, seeded: dict, moved: list[str]
) -> tuple[list[Change], tuple[str, ...], frozenset[str] | None]:
    """What `CandidatesMixin._evidence` reads of a candidate: its change since its seed
    (`seeded`, `moved`), the changed files its project's measure command names, and what the
    conftest.py files over its changed test files ask for (`_asked`). Blocking: in a thread."""
    changes = runner._changes_of(child.run_id, child.agent_id, copy, seeded, moved)
    asked = _asked(copy, changes)
    with runner._factory() as session:
        measure = runner._project(session, child.cid)
        command = measure.measure_command if measure else None
    measured = tuple(p for p in moved if command and evolve.names_one(command, [p]))
    return changes, measured, asked


def _asked(copy: copies.Copy, changes: list[Change]) -> frozenset[str] | None:
    """`candidates.conftest_names` of the conftest.py files from each changed Python test file's
    folder up to the project's root - each as the candidate's copy holds it and as it was at its
    seed (`changes`' text then, where it changed). None: one not read (too big, not text, its
    text then not known) - every name an added import binds is refused. Blocking."""
    then = {one.path: one for one in changes}
    over = {
        "/".join((*parts[:at], "conftest.py"))
        for one in changes
        if is_test(one.path) and one.path.casefold().endswith(".py")
        for parts in [one.path.replace("\\", "/").split("/")[:-1]]
        for at in range(len(parts) + 1)
    }
    if not over:  # (no Python test file changed: nothing an added import could bind)
        return frozenset()
    texts: list[str | None] = []
    for path in sorted(over):
        place = copy.here(path)
        now = None
        with contextlib.suppress(OSError, UnicodeDecodeError):
            if place is not None and place.is_file() and place.stat().st_size <= TEXT_READ:
                now = place.read_bytes().decode("utf-8")
        changed = then.get(path)
        if changed is None and place is not None and place.exists():
            texts.append(now)  # (as it was at the seed: not changed since)
        elif changed is not None:
            texts += [now] if not changed.gone else []
            texts += [changed.before] if changed.existed else []
    return None if _plugin_named(copy, then) else candidates.conftest_names(texts)


# A runner's config at the project's root that may load a plugin (`-p`) for every test.
CONFIGS = ("pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "pyproject.toml")
CONFIGS += ("setup.cfg", "tox.ini")
PLUGIN_OPTION = re.compile(r"(?:^|[\s\"'\[,=])-p(?:[\s=\"']|$)|(?:^|[\s\"'=])-p\w", re.M)


def _plugin_named(copy: copies.Copy, then: dict[str, Change]) -> bool:
    """Whether a runner config at the project's root names a plugin with -p (its fixtures reach
    every test: `addopts = -p fix.parcels_fixtures`) - as the copy holds it, or as it was at the
    seed; one not read (too big, not text, its text then not known) counts as naming one."""
    for name in CONFIGS:
        place, changed = copy.here(name), then.get(name)
        texts: list[str | None] = []
        with contextlib.suppress(OSError, UnicodeDecodeError):
            if place is not None and place.is_file():
                big = place.stat().st_size > TEXT_READ
                texts.append(None if big else place.read_bytes().decode("utf-8"))
        if changed is not None and changed.existed:
            texts.append(changed.before)
        if any(one is None or PLUGIN_OPTION.search(one) for one in texts):
            return True
    return False


class CandidatesMixin:
    """The part of the agent runner that measures a candidate and reads its evidence."""

    async def _measure(self: "AgentRunner", child: Ctx) -> dict:
        """A candidate that finished, scored: the project's measure command run in its own copy
        - KOLONİ's call, on the candidate's record - asked about as any command of its own is
        (`self.commands.run`'s card, the level, the rules; never in the project). What it writes
        there is put back (`Copy.put_back`). Returns its score (None: none), the line
        it was read from, its exit code, why there is none, and its last lines.
        shortcut: a candidate may change in its copy what the command reads (a test, the
        measure script) and so print 100 - as an agent may with its tests for the check; read
        the command's files from the project if that is ever seen.
        shortcut: `Command.output` keeps the first 1 MiB - a measure that prints more loses its
        last line, and so its score."""
        with self._factory() as session:
            command = session.get_one(
                Project, session.get_one(Conversation, child.cid).project_id
            ).measure_command
            message_id = session.scalar(
                select(Message.id)
                .where(Message.agent_id == child.agent_id, Message.role == "assistant")
                .order_by(Message.created_at.desc())
                .limit(1)
            )
        copy = self._copies.get(child.agent_id)
        if not command or copy is None or message_id is None:
            return {
                "score": None,
                "line": None,
                "exit_code": None,
                "why": NO_MEASURE if not command else "it has no copy of its own",
            }
        if off := web_off_reason(command, self._off()):
            return {"score": None, "line": None, "exit_code": None, "why": off}
        moved = await asyncio.to_thread(lambda: [path for path, _kind, _state in copy.changes()])
        was, held = await asyncio.to_thread(copy.snapshot, moved)
        # (Under its own kind of call: KOLONİ's run, never one of the candidate's - `on_the_work`.)
        request = ToolCallRequest(
            f"{MEASURE_CALL}{uuid.uuid4().hex[:16]}",
            "run_command",
            json.dumps({"command": command}),
        )
        ((call_id, _payload),) = self._record_calls(child, message_id, [request])
        self._set_call(child.cid, call_id, status="running", started_at=now())
        try:
            code, output, said, ended = await self._run_in_copy(
                child, copy.workspace(), command, call_id, ask=True
            )
        except ToolError as exc:
            code, output, said, ended = None, "", f"error: {exc}", None
        touched = await asyncio.to_thread(copy.moved_since, was)
        if stuck := copy.put_back(touched, was, held):
            said += f"\n\n{CHECK_LEFT.format(files=', '.join(stuck[:MAX_PATHS_TOLD]))}"
        if touched:
            with contextlib.suppress(OSError):
                copy.save()
        self._set_call(
            child.cid,
            call_id,
            status="denied" if ended == "rejected" else "failed" if code is None else "succeeded",
            result=said,
            ended_at=now(),
        )
        score = evolve.score_of(output) if code == 0 else None
        line = next((one.strip() for one in reversed(output.splitlines()) if one.strip()), None)
        why = (
            None
            if score is not None
            else "no number"
            if code == 0
            else f"the measure command failed (exit code {code})"
            if code is not None
            else "the measure command was declined"
            if ended == "rejected"
            else said.partition("\n")[0].removeprefix("error: ")
        )
        # (Its last lines, for a next round's candidates - `MEASURED_SO_FAR`.)
        tail = "\n".join(output.rstrip().splitlines()[-MEASURE_TAIL:])[-MEASURE_TAIL * 150 :]
        return {
            "score": score,
            "line": line and line[:200],
            "exit_code": code,
            "why": why,
            "tail": tail or None,
        }

    async def _evidence(self: "AgentRunner", child: Ctx) -> Evidence | None:
        """KOLONİ's evidence of a candidate that finished (`candidates.evidence_of`): what it
        changed in its copy since that was seeded (`_seeded`) - read from disk, never from its
        records nor its words - and the flags read from that change. KOLONİ runs none of its tests:
        what it ran is its report's and its record's (`ledger.did`). Kept with its score
        (`_scored`): KOLONİ's record, no file of a copy. None where it has no copy of its own,
        or its evidence failed (logged): none made up."""
        copy, seeded = self._copies.get(child.agent_id), self._seeded.get(child.agent_id)
        if copy is None or seeded is None:
            return None
        try:
            moved = await asyncio.to_thread(copy.moved_since, seeded[0])
            if not moved or await self._changed_nothing(copy):
                return evidence_of([], nothing=True)
            changes, measured, asked = await asyncio.to_thread(
                changes_of, self, child, copy, seeded[0], moved
            )
            return await asyncio.to_thread(evidence_of, changes, False, measured, None, asked)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # (no evidence is no reason to lose the candidate's work)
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
