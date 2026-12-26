"""What KOLONİ's own record holds around the project's sentences: who wrote each, the tests run and
the files changed in the answer it was written in, and how the file it rests on was changed since.
Gathered once for all the sentences that are read, a query a thing: asked sentence by sentence, the
Memory page of five hundred took seconds. For one reading; nothing is kept past it."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import cached_property

from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from app import memory as kept
from app.checked.ledger import TESTS
from app.db.models import Agent, Command, Conversation, FileChange, Memory, Message, Run
from app.llm.told_changes import on_record
from app.teams.roles import shown_name
from app.workspace import Workspace, WorkspaceError

MOST_FILES = 5  # of the files an answer changed, as many as a record's evidence names


def _proven(record: Memory) -> bool:
    """Whether KOLONİ has evidence to name for a record: an agent wrote it, in an answer."""
    return record.origin == "agent" and record.tier != "preference" and record.run_id is not None


class Around:
    """Of `records`, read in the project `project_id` whose folder is `root`."""

    def __init__(self, session: Session, project_id: str, root: str, records: Sequence[Memory]):
        self._session, self._project, self._root = session, project_id, root
        self._records = records
        self._read: dict[str | None, list[str] | None] = {}
        self._modified: dict[str, tuple[datetime | None, bool | None]] = {}

    @cached_property
    def names(self) -> dict[str, str]:
        """The names of the agents that wrote them, by agent id."""
        return kept._names(self._session, list(self._records))

    @cached_property
    def _runs(self) -> set[str]:
        """The answers they were written in, where there is evidence to name."""
        return {one.run_id for one in self._records if one.run_id and _proven(one)}

    @cached_property
    def _tests(self) -> dict[str, list[Row]]:
        """The tests agents ran in those answers, the newest first."""
        found = defaultdict(list)
        for ran in self._session.execute(
            select(Command.run_id, Command.command, Command.exit_code, Command.created_at)
            .where(Command.run_id.in_(self._runs), Command.status == "exited")
            .order_by(Command.created_at.desc())
        ):
            if TESTS.search(ran.command):
                found[ran.run_id].append(ran)
        return found

    @cached_property
    def _files(self) -> dict[str, list[str]]:
        """The files changed in those answers."""
        found = defaultdict(list)
        for run, path in self._session.execute(
            select(FileChange.run_id, FileChange.path)
            .where(FileChange.run_id.in_(self._runs), FileChange.status == "applied")
            .distinct()
            .order_by(FileChange.path)
        ):
            found[run].append(path)
        return found

    @cached_property
    def _changes(self) -> dict[str, dict]:
        """The last change an agent made to each file of the project, as far as on record, by its
        path whatever its case (as `changed_in_turn` tells it)."""
        rows = self._session.execute(
            select(FileChange.path, FileChange.agent_id, Agent.name, FileChange.created_at)
            .join(Run, Run.id == FileChange.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .join(Agent, Agent.id == FileChange.agent_id)
            .where(Conversation.project_id == self._project, FileChange.status == "applied")
            .where(on_record())  # (nobody is named for the others)
            .order_by(FileChange.created_at.desc())
        )
        found: dict[str, dict] = {}
        for path, agent, name, at in rows:
            if path.casefold() not in found:
                found[path.casefold()] = {
                    "agent_id": agent,
                    "agent_name": shown_name(name),
                    "at": at,
                }
        return found

    @cached_property
    def _turns(self) -> list[tuple[datetime, datetime | None]]:
        """When each answer of the project began and ended (None: it runs)."""
        rows = self._session.execute(
            select(Run.started_at, Run.ended_at)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .where(Conversation.project_id == self._project, Run.started_at.is_not(None))
        )
        return [(start, end) for start, end in rows if start]

    @cached_property
    def _ways(self) -> dict[str, dict[str, list[dict]]]:
        """By answer that said KOLONİ's facts of candidates under a sentence it kept ("Learned: …",
        `Message.blocks`): each sentence it kept, by id, with those facts."""
        runs = {one.run_id for one in self._records if one.run_id and one.kind == "tried"}
        said = self._session.execute(
            select(Message.run_id, Message.blocks).where(
                Message.run_id.in_(runs),
                Message.role == "koloni",
                Message.content.startswith("Learned: "),
            )
        )
        found: dict[str, dict[str, list[dict]]] = defaultdict(dict)
        for run, blocks in said:
            for one in (blocks or {}).get("memory") or ():
                found[run][one] = blocks.get("ways") or []
        return {run: kept_ for run, kept_ in found.items() if any(kept_.values())}

    def ways(self, record: Memory) -> list[dict]:
        """The candidates a sentence speaks of, as KOLONİ measured them; [] for none. One the user
        said is still true, or corrected, stands in the place of the agent's: it has its facts."""
        said, one = self._ways.get(record.run_id or ""), record
        while said and one.id not in said:
            before = self._session.get(Memory, one.supersedes_id) if one.supersedes_id else None
            if before is None or before.run_id != record.run_id:
                return []
            one = before
        return said[one.id] if said else []

    def tested(self, record: Memory) -> Row | None:
        """The last test an agent ran before it wrote a sentence, in that answer."""
        if not _proven(record):
            return None
        ran = self._tests.get(record.run_id or "", ())
        return next((one for one in ran if one.created_at <= record.created_at), None)

    def proof(self, record: Memory) -> dict | None:
        """The last test run before an agent wrote a sentence and the files changed in that answer.
        The model writes none of it. None where nothing is."""
        test = self.tested(record)
        files = self._files.get(record.run_id or "", []) if _proven(record) else []
        if test is None and not files:
            return None
        return {
            "test": test and test.command,
            "exit_code": test and test.exit_code,
            "files": files[:MOST_FILES],
            "more_files": max(0, len(files) - MOST_FILES),
        }

    def lines(self, record: Memory) -> list[str] | None:
        """The file a record rests on, as lines, read once (`_source_lines`)."""
        path = record.source_path if record.source_kind == "file" else None
        if path not in self._read:
            self._read[path] = kept._source_lines(self._root, record)
        return self._read[path]

    def last_change(self, record: Memory) -> dict | None:
        """The last change an agent made to the file a record rests on, as far as on record."""
        if record.source_kind != "file" or not record.source_path:
            return None
        return self._changes.get(record.source_path.casefold())

    def modified(self, record: Memory) -> tuple[datetime | None, bool | None]:
        """When the file a record rests on was last changed on disk, and whether that was while an
        answer of this project was at work - any agent, or a command of theirs, may have written
        it. (None, None) when it cannot be told."""
        if record.source_kind != "file" or not record.source_path:
            return None, None
        path = record.source_path
        if path not in self._modified:
            try:
                changed = Workspace(self._root).resolve(path).stat().st_mtime
                at = datetime.fromtimestamp(changed, UTC)
            except (WorkspaceError, OSError, OverflowError, ValueError):
                self._modified[path] = None, None
            else:
                at_work = any(
                    start <= at and (end is None or end >= at) for start, end in self._turns
                )
                self._modified[path] = at, at_work
        return self._modified[path]
