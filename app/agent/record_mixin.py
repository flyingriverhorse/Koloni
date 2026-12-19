"""Record keeping: an agent's messages and tool calls on record, calls left open when a turn is
cut short, a run's status and how it finishes, the roles it did not open, git after a turn,
and the next turn that waits - `RecordMixin`.
"""

import asyncio
import contextlib
import json
import logging
import os
import re
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import and_, func, literal_column, or_, select, true

from app import git
from app.agent import asks_open, waiting
from app.agent.ctx import TERMINAL, Ctx, announce
from app.agent.merge import _forget_secrets, landed
from app.agent.take_in_texts import COMMITTED_NOT_YOURS, COMMITTED_UNSEEN
from app.agent.words import UNFINISHED
from app.db.models import (
    Agent,
    BacklogTask,
    BoardPost,
    Command,
    Conversation,
    Discussion,
    FileChange,
    Merge,
    Message,
    Question,
    Role,
    Run,
    ToolCall,
    WebRequest,
    now,
)
from app.judge import whole
from app.memory import earlier
from app.shapes.serialize import (
    board_post_out,
    conversation_out,
    discussion_out,
    file_change_out,
    message_out,
    question_out,
    run_out,
    tool_call_out,
    web_request_out,
)
from app.teams import board, recipe_run
from app.teams.roles import LEAD, shown_name
from app.todo import backlog
from app.workspace import in_scratch

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")


# (how the git tool's commit says it held others' changes: `GitToolMixin._git_commit`)
COMMITTED_SAID = COMMITTED_NOT_YOURS.split("{files}")[0]
# ...and that it held staged changes it did not see staged: the files as it said them, between
UNSEEN_SAID, UNSEEN_END = COMMITTED_UNSEEN.split("{files}")
UNSEEN_END = UNSEEN_END[:24]


class RecordMixin:
    """Keeps the record of a turn: messages, tool calls, a run's status and its end, the line
    under the answer."""

    # --- record keeping ------------------------------------------------------

    def _save_message(
        self: "AgentRunner", message_id: str, content: str, status: str, blocks: dict | None = None
    ) -> dict:
        """Write a message's final text, status and blocks (the blocks it has where none are
        given); returns the message as it is sent to the page."""
        with self._factory() as session:
            message = session.get(Message, message_id)
            message.content = whole(content)  # (a half of a pair alone, as it is kept)
            message.status = status
            message.blocks = blocks or message.blocks
            session.commit()
            return message_out(message)

    def _set_call(self: "AgentRunner", cid: str, call_id: str, **fields) -> None:
        """Set fields on a tool call's record and send the call to the page."""
        with self._factory() as session:
            call = session.get(ToolCall, call_id)
            for key, value in fields.items():
                setattr(call, key, value)
            session.commit()
            run_id, payload = call.run_id, tool_call_out(call)
        self.bus.emit(cid, run_id, "tool_call.updated", payload)

    def _interrupt_open_calls(
        self: "AgentRunner",
        run_id: str,
        cid: str,
        agent_id: str | None = None,
        after_call: int = 0,
        only: set | None = None,
    ) -> None:
        """Settle what was cut short: the whole run's, or only one agent's (and of that
        agent's calls, only those made after call number `after_call`). With `only` - the
        calls of an answer turn, or the one a CLI no longer waits for (`_run_from_cli`) -
        nothing but those calls and what hangs on them (a card, a command, a discussion): the
        agent's own other work, which may be waiting on the user, is not theirs to settle."""
        with self._factory() as session:
            open_calls = session.scalars(
                select(ToolCall)
                .where(ToolCall.run_id == run_id, ToolCall.status.in_(("pending", "running")))
                .where(
                    ToolCall.agent_id == agent_id if agent_id else true(), ToolCall.seq > after_call
                )
                .where(ToolCall.id.in_(only) if only is not None else true())
                .order_by(ToolCall.seq)
            ).all()
            # (the run's: never what an agent that outlives its answer asked - `_outlives`)
            spared = [] if agent_id else [a for a in self._ctxs if self._lives_on(a)]
            open_calls = [c for c in open_calls if c.agent_id not in spared]
            asked = [c for c in open_calls if c.name in asks_open.QUESTIONS]
            answered = asks_open.heard(session, asked)  # (before their records change)
            for call in open_calls:
                unanswered = call in asked and call.id not in answered
                call.status, call.ended_at = "interrupted", now()
                call.result = asks_open.UNANSWERED if unanswered else UNFINISHED
                _forget_secrets(session, call)
            session.commit()
            payloads = [tool_call_out(call) for call in open_calls]
            said = asks_open.closed(session, asked, answered)
        for payload in payloads:
            self.bus.emit(cid, run_id, "tool_call.updated", payload)
        for line in said:  # (a question closed unanswered is said in the chat)
            self._koloni_line(cid, run_id, line)
        cut_short = [call.id for call in open_calls]
        asks_open.let_go(cut_short)  # (a question's wait its CLI let go of ends with its call)
        if only is None or cut_short:
            self._interrupt_hanging(
                run_id, cid, agent_id, cut_short, None if only is None else cut_short, spared
            )

    def _interrupt_hanging(
        self: "AgentRunner",
        run_id: str,
        cid: str,
        agent_id: str | None,
        cut_short: list[str],
        calls: list[str] | None,
        spared: Sequence[str] = (),
    ) -> None:
        """`_interrupt_open_calls`: what hangs on the calls `calls` - else the run's, or its
        agent's, all of it: its commands, cards, questions and discussion. Never what the agents
        `spared` (those that outlive their answer) wait on: theirs until they end."""

        def of(model):
            if calls is not None:
                return model.tool_call_id.in_(calls)
            if agent_id:
                return model.agent_id == agent_id
            return or_(model.agent_id.is_(None), model.agent_id.not_in(spared))

        self._close_commands(run_id, cid, agent_id, calls, spared)
        # A change still waiting for a decision dies with its run. One the user had said
        # yes to, whose agent never got its place, is not "rejected" - that is the user's
        # own no: it was never made ("discarded"), and when the yes was said stays.
        with self._factory() as session:
            waiting = session.scalars(
                select(FileChange)
                .where(FileChange.run_id == run_id, FileChange.status.in_(("proposed", "approved")))
                .where(of(FileChange))
            ).all()
            for change in waiting:
                self._decided_closed(change.id)
                change.status, change.decided_at = (
                    ("discarded", change.decided_at)
                    if change.status == "approved"
                    else ("rejected", now())
                )
            session.commit()
            payloads = [file_change_out(change) for change in waiting]
        for payload in payloads:
            self.bus.emit(cid, run_id, "file_change.updated", payload)
        # And a search or a request nobody decided on. One the user had said yes to
        # whose call was cut short here - its agent never got its place, or its answer
        # never came - is not left "approved", which is what one that went out is:
        # "interrupted", as its call is. Nor one nobody decided on whose call its CLI let go of (a
        # time limit of its own): nobody rejected it - "interrupted", undecided.
        with self._factory() as session:
            undecided = session.scalars(
                select(WebRequest)
                .where(
                    WebRequest.run_id == run_id,
                    or_(
                        WebRequest.status == "proposed",
                        and_(
                            WebRequest.status == "approved", WebRequest.tool_call_id.in_(cut_short)
                        ),
                    ),
                )
                .where(of(WebRequest))
            ).all()
            for asked in undecided:
                self._decided_closed(asked.id)
                if asked.status == "approved" or calls is not None:
                    asked.status = "interrupted"
                else:
                    asked.status, asked.decided_at = "rejected", now()
            session.commit()
            payloads = [web_request_out(asked) for asked in undecided]
        for payload in payloads:
            self.bus.emit(cid, run_id, "web_request.updated", payload)
        # So does a question nobody answered.
        with self._factory() as session:
            unanswered = session.scalars(
                select(Question)
                .where(Question.run_id == run_id, Question.status == "pending")
                .where(of(Question))
            ).all()
            for question in unanswered:
                question.status = "cancelled"
            session.commit()
            payloads = [question_out(question) for question in unanswered]
        for payload in payloads:
            self.bus.emit(cid, run_id, "question.updated", payload)
        self._interrupt_talks(run_id, cid, agent_id, calls, spared=spared)

    def _close_commands(
        self: "AgentRunner",
        run_id: str,
        cid: str,
        agent_id: str | None,
        calls: list[str] | None,
        spared: Sequence[str],
    ) -> None:
        """`_interrupt_hanging`'s commands: the run's - each agent's but the `spared` ones' -,
        its agent's, or these calls'."""
        if not (spared and not agent_id and calls is None):
            self.commands.close_open(run_id, cid, agent_id, calls)
            return
        with self._factory() as session:
            mine = set(session.scalars(select(Agent.id).where(Agent.run_id == run_id)))
        for one in mine - set(spared):
            self.commands.close_open(run_id, cid, one)

    def _decided_closed(self: "AgentRunner", card_id: str) -> None:
        """A card closed on record is decided once: its waiter hears no, and no later yes reaches
        it (`decide`)."""
        if (waits := self._decisions.get(card_id)) is not None and not waits.done():
            waits.set_result("reject")

    def _interrupt_talks(
        self: "AgentRunner",
        run_id: str,
        cid: str,
        agent_id: str | None,
        calls: list[str] | None = None,
        status: str = "cancelled",
        spared: Sequence[str] = (),
    ) -> None:
        # And a discussion that was going on: the whole run's, the one this agent opened, or one
        # of these calls - cut off ("cancelled"), or broken by an error ("failed": `_discuss_cut`).
        """Close the discussions that were going on: the whole run's, the one this agent opened,
        or those of the calls `calls`, with `status`: "cancelled" (cut off, the default) or
        "failed" (broken by an error: `_discuss_cut`)."""
        with self._factory() as session:
            talks = session.scalars(
                select(Discussion)
                .where(Discussion.run_id == run_id, Discussion.status == "running")
                .where(
                    Discussion.agent_id == agent_id
                    if agent_id
                    else Discussion.agent_id.not_in(spared)
                )
                .where(Discussion.tool_call_id.in_(calls) if calls is not None else true())
            ).all()
            for talk in talks:
                talk.status, talk.ended_at = status, now()
            session.commit()
            payloads = [discussion_out(session, talk) for talk in talks]
        for payload in payloads:
            self.bus.emit(cid, run_id, "discussion.updated", payload)

    def _update_run(self: "AgentRunner", run_id: str, cid: str, **fields) -> None:
        # Several agents may be waiting on the user at once: the turn waits for approval
        # until the last of them has its decision.
        """Set fields on a run and send it to the page. Several agents may be waiting on the user
        at once: each "waiting_approval" is counted, and the turn is "running" again only when
        the last of them has its decision (and not while the turn is being stopped). A turn already
        over keeps its end's status. A change of status tells the To-do list."""
        if fields == {"status": "waiting_approval"}:
            self._asking[run_id] = self._asking.get(run_id, 0) + 1
        elif fields == {"status": "running"}:
            left = self._asking[run_id] = max(0, self._asking.get(run_id, 0) - 1)
            task = self._tasks.get(run_id)
            # Not while another still asks; and a turn being stopped is not "running".
            if left or (task is not None and task.cancelling()):
                return
        with self._factory() as session:
            run = session.get(Run, run_id)
            # (A turn already over keeps its end's status: a wait that ends after it - a card of
            # a file its whole suite wrote, answered once the turn had ended - never makes it
            # look at work again, with nothing at work.)
            if run.status in TERMINAL and fields.get("status") in ("running", "waiting_approval"):
                return
            for key, value in fields.items():
                setattr(run, key, value)
            session.commit()
            payload = run_out(run)
        self.bus.emit(cid, run_id, "run.updated", payload)
        if "status" in fields:  # (a task's row says when its turn waits for you)
            with contextlib.suppress(Exception), self._factory() as session:
                project_id = session.scalar(
                    select(BacklogTask.project_id)
                    .join(Run, Run.task_id == BacklogTask.id)
                    .where(Run.id == run_id)
                )
                announce(self._factory, self.bus, project_id, "backlog.changed")

    def _roles_not_opened(self: "AgentRunner", run_id: str, cid: str, ctx: Ctx) -> None:
        """An Orchestrator's answer that claims a role's work ("Reviewer confirmed the change",
        "I asked Tester to run it") while no agent of that role was ever opened in the chat - in
        this answer or any before it - gets one line of
        KOLONİ's own under it - a "koloni" message, which no agent is given - so the user
        is not told of a check that was not made. Role names as whole words, whatever their case;
        not the Orchestrator's own role. A bare mention, a list of roles, a could / would / can /
        will / may / might / should, or a line ending with "?" is no claim - nor what stands in a
        table row, a quote (">") or code (fenced, or inline), which is not the Orchestrator's own
        word.
        shortcut: English only - the name then a past-tense verb in the same sentence, or "I
        asked / had / opened / let / got / told / sent / made" before it; a claim worded
        otherwise is missed (better than noise) - add its words where a line is seen to mislead."""
        did = (
            r"\b(?:confirmed|checked|reviewed|tested|verified|found|reported|approved|agreed"
            r"|said|wrote|fixed|ran|looked|finished|done|(?:has|have|had) \w+e[dn])\b"
        )
        i_had = r"\bI (?:asked|had|opened|let|got|told|sent|made)\b"
        modal = r"\b(?:could|would|can|will|may|might|should)\b"
        with self._factory() as session:
            message = self.last_answer(session, run_id, ctx.agent_id)
            if message is None:
                return
            # Every agent ever opened in the chat (G45, live: an answer telling an earlier
            # message's agent's report - at work, finished, read by a woken answer - got "Coder
            # was not opened."): a false line is worse than a missed one. Not one declined, nor
            # one still waiting to be let start.
            opened = {
                name.casefold()
                for name in session.scalars(
                    select(Agent.role_name).where(
                        Agent.run_id.in_(select(Run.id).where(Run.conversation_id == cid)),
                        Agent.status.not_in(("rejected", "proposed")),
                        Agent.id != ctx.agent_id,
                    )
                )
            }
            # (A fence left open: the rest of the answer is its code.)
            said = re.sub(r"(```|~~~).*?(?:\1|\Z)", "", message.content, flags=re.S)
            claims = [
                one
                for line in said.splitlines()
                if not line.rstrip().endswith("?") and not line.lstrip().startswith((">", "|"))
                for one in re.split(r"[.!;]", re.sub(r"`[^`]*`", "", line))
                if not re.search(modal, one, re.I)
            ]
            named = [
                name
                for name in session.scalars(select(Role.name).order_by(Role.name))
                if name.casefold() not in opened
                and name.casefold() != LEAD.casefold()
                and (word := rf"\b{re.escape(name)}\b")
                and any(re.search(rf"{word}.*?{did}|{i_had}.*?{word}", one, re.I) for one in claims)
            ]
            if not named:
                return
        self._koloni_line(
            cid,
            run_id,
            f"{', '.join(named)} {'was' if len(named) == 1 else 'were'} not opened.",
        )

    def _closed_not_opened(self: "AgentRunner", run_id: str, cid: str | None) -> None:
        """At the turn's end, however it ended, tell the user of each role refused on a model
        closed to agents that was never opened after all (`_closed_said`)."""
        said = self._closed_said.pop(run_id, None)
        if not said or cid is None:
            return
        with self._factory() as session:
            opened = {
                name.casefold()
                for name in session.scalars(
                    select(Agent.role_name).where(
                        Agent.run_id == run_id, Agent.status != "rejected"
                    )
                )
            }
        for role, text in said.items():
            if shown_name(role).casefold() not in opened:
                self._koloni_line(cid, run_id, text)

    def _koloni_line(
        self: "AgentRunner", cid: str, run_id: str, text: str, blocks: dict | None = None
    ) -> None:
        """A line of KOLONİ's own in the chat - a "koloni" message, which no agent is given -
        once a turn for the same words (an agent refused on a model closed to agents, a role not
        opened). `blocks`: what the page alone reads of it (`Message.question`)."""
        with self._factory() as session:
            if session.scalar(
                select(Message.id)
                .where(Message.run_id == run_id, Message.role == "koloni", Message.content == text)
                .limit(1)
            ):
                return
            note = Message(
                conversation_id=cid, run_id=run_id, role="koloni", content=text, blocks=blocks
            )
            session.add(note)
            session.commit()
            payload = message_out(note)
        self.bus.emit(cid, run_id, "message.completed", payload)

    def _say_landed(
        self: "AgentRunner", cid: str, run_id: str, due: bool, again: bool = False
    ) -> None:
        """Say where the turn's work is, under the Orchestrator's answer - a "landed" message of
        KOLONİ's own, from the records (`merge.landed`), which no agent is given. Nothing said
        where not `due`, nor for a turn that changed no file. `again`: its kept copy was taken in
        or discarded after the turn (`_decide_kept`) - the line it said is written anew; none
        where it said none. (At its end, too, its line of commands run as with Full auto's judge
        off is said anew from its records: `_unasked_said`.)"""
        if not again:
            try:  # (its line of commands run as with the judge off: never in the turn's way)
                self._unasked_said(cid, run_id, [], coming=False)
            except Exception as exc:
                log.warning(
                    "run %s: its line of commands run unasked not said anew: %r", run_id, exc
                )
        if not due:
            return
        try:
            with self._factory() as session:
                said = landed(session, run_id)
                note = session.scalar(
                    select(Message).where(Message.run_id == run_id, Message.role == "landed")
                )
                if said is None or (again and (note is None or note.content == said)):
                    return
                note = note or Message(conversation_id=cid, run_id=run_id, role="landed")
                note.content = said
                session.add(note)
                session.commit()
                payload = message_out(note)
        except Exception as exc:  # (it fails nothing of the turn)
            log.warning("run %s: where its work is not said: %r", run_id, exc)
            return
        self.bus.emit(cid, run_id, "message.completed", payload)

    def _kept_said(self: "AgentRunner", ctx: Ctx, payloads: list[tuple[str, dict]]) -> None:
        """A kept copy was decided (`_decide_kept`): send its events, and write its turn's line
        of where its work is anew (never "Not in the project yet" beside work taken in)."""
        for kind, payload in payloads:
            self.bus.emit(ctx.cid, ctx.run_id, kind, payload)
        self._say_landed(ctx.cid, ctx.run_id, True, again=True)

    async def _git_after(self: "AgentRunner", run_id: str, cid: str, root: Path | None) -> None:
        """Say what the turn did to the project's git, against how it began, in the chat as a
        line of KOLONİ's own - a "git" message, which no agent is given - where there is
        something to say (`git.turn_note`).
        shortcut: another chat's turn in the project, or the user's own hand, at the same time is
        taken for this turn's doing; tell them apart if users are misled by it."""
        before = self._git_at.get(run_id)
        if before is None or root is None:
            return
        clis = self._git_clis.get(run_id, {})
        cli = next(iter(clis.values())) if len(clis) == 1 else None
        reports = list(self._git_said.get(run_id, []))
        own, (trees, merged) = self._switched_by_tool(run_id), self._koloni_git(run_id)
        await self._commits_said(run_id, cid, root, before.get("head"))

        def note() -> str | None:
            after = git.where(root)
            # (its trees as git may list them: as made, and where they really are - macOS's /var)
            koloni = ([*trees, *map(os.path.realpath, trees)], merged)
            return (
                None
                if after is None
                else git.turn_note(root, before, after, cli, reports, own, koloni)
            )

        said = await asyncio.to_thread(note)
        if said is None:
            return
        with self._factory() as session:
            message = Message(conversation_id=cid, run_id=run_id, role="git", content=said)
            session.add(message)
            session.commit()
            payload = message_out(message)
        self.bus.emit(cid, run_id, "message.completed", payload)

    async def _commits_said(
        self: "AgentRunner", run_id: str, cid: str, root: Path, head: str | None
    ) -> None:
        """G109 (b): a commit made in the project during the answer that holds uncommitted changes
        KOLONİ has no record of the Orchestrator making is said in a line of KOLONİ's own
        (`waiting.commits_not_yours`) - not silent, nothing refused. KOLONİ's own merges of a
        branch since the answer began, of any chat, are no such commit."""
        try:
            with self._factory() as session:
                since = session.get_one(Run, run_id).created_at
                koloni = {
                    str((card.commit or {}).get("sha"))
                    for card in session.scalars(
                        select(Merge).where(Merge.status == "applied", Merge.decided_at >= since)
                    )
                }
                # (the git tool's commits that said so as they were made: written down whatever
                # the file holds since)
                # (the git tool's own rows alone: any other command may print these words)
                outputs = [
                    (found[1], said)
                    for said in session.scalars(
                        select(Command.output)
                        .join(ToolCall, ToolCall.id == Command.tool_call_id)
                        .where(
                            Command.run_id == run_id,
                            Command.origin == "koloni",
                            ToolCall.name == "git",
                        )
                    )
                    if (found := re.match(r"Committed ([0-9a-f]{12}):", said or ""))
                ]
            told = {sha for sha, said in outputs if COMMITTED_SAID in said}
            unseen = {  # (as the tool said them - cleaned and cut again, as any names KOLONİ says)
                sha: waiting.cleaned(said.split(UNSEEN_SAID, 1)[1].split(UNSEEN_END, 1)[0], 300)
                for sha, said in outputs
                if UNSEEN_SAID in said and UNSEEN_END in said
            }
            said = await asyncio.to_thread(
                waiting.commits_not_yours, self._factory, cid, root, head, koloni, told, unseen
            )
        except Exception as exc:  # (it fails nothing of the turn)
            log.warning("run %s: its commits not looked at: %r", run_id, exc)
            return
        if said:
            self._koloni_line(cid, run_id, said)

    def _koloni_git(self: "AgentRunner", run_id: str) -> tuple[list[str], dict[str, str | None]]:
        """What KOLONİ did itself to git in the turn (`git.turn_note`'s `koloni`): the worktrees
        of its agents (`Agent.copy`'s tree) and the branches it merged - a card of the
        conversation applied during the turn, by take_in or a click - each with its commit."""
        try:
            with self._factory() as session:
                run = session.get_one(Run, run_id)
                trees = [
                    str(copy["tree"])
                    for copy in session.scalars(select(Agent.copy).where(Agent.run_id == run_id))
                    if isinstance(copy, dict) and copy.get("tree")
                ]
                cards = session.scalars(
                    select(Merge)
                    .join(Run, Run.id == Merge.run_id)
                    .where(
                        Run.conversation_id == run.conversation_id,
                        Merge.status == "applied",
                        Merge.decided_at >= run.created_at,
                    )
                )
                merged = {
                    str(card.branch["name"]): (card.commit or {}).get("sha")
                    for card in cards
                    if isinstance(card.branch, dict)
                    and card.branch.get("name")
                    # (sent as a pull request, not merged - whatever an old card's stored way)
                    and (card.commit or {}).get("state") != "pull_request"
                }
        except Exception as exc:  # (none of it then: the turn's git line is said all the same)
            log.warning("run %s: KOLONİ's own git acts were not read: %r", run_id, exc)
            return [], {}
        return trees, merged

    def _switched_by_tool(self: "AgentRunner", run_id: str) -> set[str]:
        """The branch KOLONİ's own `git` tool last switched the project to in the turn, by its
        calls on record (`GitToolMixin._git_branch`: one that succeeded did switch) - an earlier
        switch of its is no report of a later one back to that branch. A switch by a command of an
        agent's own (`git switch` in a shell), or by a CLI's own tool of that name, is on no such
        call. Nothing where they cannot be read: the turn's git line is said all the same."""
        try:
            with self._factory() as session:
                rows = session.scalars(
                    select(ToolCall.arguments)
                    .where(
                        ToolCall.run_id == run_id,
                        ToolCall.name == "git",
                        ToolCall.origin == "koloni",
                        ToolCall.status == "succeeded",
                    )
                    .order_by(ToolCall.seq.desc())
                ).all()
            for arguments in rows:
                args = json.loads(arguments)
                if isinstance(args, dict) and args.get("action") == "branch":
                    return {str(args.get("name"))}
        except Exception as exc:  # (a deep JSON, the database: none of them is a report then)
            log.warning("run %s: the git tool's calls were not read: %r", run_id, exc)
        return set()

    def _finish(
        self: "AgentRunner", run_id: str, cid: str, status: str, error: str | None
    ) -> list[str]:
        """Put the turn on record as over, with `status` and `error`, and do what follows at
        once: the chat is marked updated, and seen where it is on screen as the turn ends; a To-do
        task worked on here moves (`backlog.turn_ended`); what was said in the turn is indexed for
        recall (`app.memory.earlier`; where that cannot be written the turn ends all the same and is
        indexed at the next start); its agents are closed and a note of where the work stands is
        written (`_continuation_note`); the events go out; then the user's own message queued behind
        the turn starts (`start_next`). Returns the backlog tasks it moved."""
        with self._factory() as session:
            run = session.get(Run, run_id)
            run.status, run.error, run.ended_at = status, error, now()
            conversation = session.get(Conversation, cid)
            conversation.updated_at = now()
            if self.bus.looking(cid):  # (herdr: on screen as it ends - not "done, not seen")
                conversation.seen_at = now()
            # A backlog task worked on here waits for review - with the turn, not after it
            # (and goes back to todo where a turn ends otherwise: `_force_fail`,
            # `recover_interrupted`, a Stop with nothing to stop).
            moved = backlog.turn_ended(session, run, status)
            session.commit()
            payload, conversation_payload = run_out(run), conversation_out(conversation)
            project_id = conversation.project_id
        # What was said in it is found from here on (`app.memory.earlier`). If that cannot be
        # written the turn ends all the same: it is indexed when the app next starts.
        if self._living.get(run_id):  # (agents of it at work past it: once they end)
            self._index_due.add(run_id)
        with contextlib.suppress(Exception), self._factory() as session:
            if run_id not in self._index_due:
                earlier.index_run(session, run_id)
                session.commit()
        self._close_agents(run_id, cid, status, error)
        try:
            self._continuation_note(run_id, cid)
        except Exception as exc:  # (it fails nothing of the turn)
            log.warning("run %s: no continuation note: %r", run_id, exc)
        self.bus.emit(cid, None, "conversation.updated", conversation_payload)
        self.bus.emit(cid, run_id, "run.finished", payload)
        # The user's own message queued behind the turn goes next (`start_next`). None raises.
        self.start_next(cid)
        try:  # (a report that came while it worked wakes an answer now: `_wake`)
            self.wake_held(cid)
        except Exception:  # (never the answer's end: what follows it goes on)
            log.warning("chat %s: a waiting report woke no answer", cid, exc_info=True)
        if project_id is not None and moved:  # (a plain chat has none: None names every one)
            announce(self._factory, self.bus, project_id, "backlog.changed")
        return moved

    @staticmethod
    def _still_waiting(session, cid: str, run_id: str | None, but: str | None = None) -> list[str]:
        """What waits for the user, as it stands now, one line each: the questions of turn
        `run_id` nobody answered - not KOLONİ's own card under no call (such as the one about a
        slow model), which is moot once closed - and, of any turn of the chat but `but`, a plan
        still to decide on and a kept copy still to take in or discard. What somebody wrote is
        quoted (`board.said`)."""
        names = dict(
            session.execute(
                select(Agent.id, Agent.name)
                .join(Run, Run.id == Agent.run_id)
                .where(Run.conversation_id == cid)
            ).all()
        )
        other = Run.id != but if but else true()
        waits = [
            f"{names.get(asked.agent_id, 'an agent')} asked, not answered: "
            f"{board.said(asked.question)}"
            for asked in session.scalars(
                select(Question)
                .where(
                    Question.run_id == run_id,
                    Question.tool_call_id.is_not(None),
                    Question.status.in_(("pending", "cancelled", "interrupted", "parked")),
                )
                .order_by(Question.created_at)
            )
        ]
        waits += [
            f"the plan, to approve or turn down: {board.said(str(plan.get('text') or ''))}"
            for plan in session.scalars(
                select(Run.plan)
                .where(Run.conversation_id == cid, Run.plan.is_not(None), other)
                .order_by(Run.created_at)
            )
            if plan.get("status") == "proposed"
        ]
        waits += [
            f"{names.get(kept.agent_id, 'an agent')}'s work, kept for Take in or Discard "
            f"({len(kept.files)} {'file' if len(kept.files) == 1 else 'files'})"
            for kept in session.scalars(
                select(Merge)
                .join(Run, Run.id == Merge.run_id)
                .where(
                    Run.conversation_id == cid,
                    Merge.status == "interrupted",
                    Merge.kept_in.is_not(None),
                    other,
                )
                .order_by(Merge.created_at)
            )
        ]
        return waits

    def _continuation_note(self: "AgentRunner", run_id: str, cid: str) -> None:
        """As a turn ends, KOLONİ notes where the work stands, from its records and with no model
        (`board.continuation`), on the turn's notebook - past its limits: it is KOLONİ's, not an
        agent's. Only a turn of the user's own message that did not complete says what they
        asked.
        shortcut: a turn a restart cut off (`recover_interrupted`) gets none, and the next
        Orchestrator is told nothing of it; write one there if that is missed."""
        with self._factory() as session:
            run = session.get_one(Run, run_id)
            agents = session.scalars(
                select(Agent)
                .where(Agent.run_id == run_id)
                .order_by(Agent.created_at, literal_column("agents.rowid"))
            ).all()
            waits = self._still_waiting(session, cid, run_id)
            asked = (
                session.scalar(
                    select(Message.content)
                    .where(Message.run_id == run_id, Message.role == "user")
                    .order_by(Message.created_at, literal_column("messages.rowid"))
                    .limit(1)
                )
                if (run.by_user and run.status != "completed")
                else None
            )
            done = [agent.name for agent in agents if agent.depth and agent.status == "completed"]
            left = [
                f"{agent.name} ({agent.status})"
                for agent in agents
                if agent.depth and agent.status in ("failed", "cancelled", "interrupted")
            ]
            for row, team, _lead in self._rows_of_turn(session, cid, run_id):  # (it has ended)
                state = row.state or {}
                if state.get("run_id") != run_id or state.get("status") == recipe_run.WAITING:
                    continue
                what = f"{team.name} ({state.get('recipe') or 'no recipe'}"
                if state["status"] in (recipe_run.DONE, recipe_run.IN):
                    # (One done with steps its lead left out says which, as a stopped one's why.)
                    out = state.get("skipped") and state.get("why")
                    done.append(what + (f": {recipe_run.told(out)}" if out else "") + ")")
                elif state["status"] != recipe_run.READY:  # (its copy waits: above)
                    why = f": {recipe_run.told(state['why'])}" if state.get("why") else ""
                    left.append(f"{what}, {state['status']}{why})")
            files = list(
                dict.fromkeys(
                    path
                    for path in session.scalars(
                        select(FileChange.path)
                        .where(FileChange.run_id == run_id, FileChange.status == "applied")
                        .order_by(FileChange.created_at)
                    )
                    if not in_scratch(path)
                )
            )
            note = board.continuation(
                board.ENDED.get(run.status, run.status),
                waits,
                asked,
                done,
                files[: board.FILES_NAMED]
                + (
                    [f"{len(files) - board.FILES_NAMED} more"]
                    if len(files) > board.FILES_NAMED
                    else []
                ),
                left,
            )
            if note is None:
                return
            last = session.scalar(select(func.max(BoardPost.seq)).where(BoardPost.run_id == run_id))
            post = BoardPost(
                run_id=run_id,
                conversation_id=cid,
                agent_id=None,
                content=note,
                seq=(last or 0) + 1,
                koloni=True,
            )
            session.add(post)
            session.commit()
            payload = board_post_out(post)
        self.bus.emit(cid, run_id, "board.posted", payload)

    def start_next(self: "AgentRunner", cid: str) -> None:
        """Start the oldest queued run of a conversation, if nothing else is running."""
        if self._closing:
            return
        with self._factory() as session:
            runs = session.scalars(
                select(Run)
                .where(Run.conversation_id == cid, Run.status.not_in(TERMINAL))
                .order_by(Run.created_at, literal_column("runs.rowid"))
            ).all()
            if not runs or runs[0].status != "queued":
                return
            run = runs[0]
            run.status, run.started_at = "running", now()
            session.commit()
            run_id, payload = run.id, run_out(run)
        self.bus.emit(cid, run_id, "run.updated", payload)
        self.start(run_id)
