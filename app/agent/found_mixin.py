"""Which test commands the end check runs, and how the Orchestrator names them - `FoundMixin`.
KOLONİ guesses no test command. The one list (`proof.test_runs`) is: the project's CI lines the
user approved, alone; else the user's own commands, and for each other folder the one kept with
the project (`Project.tests_found`: the Orchestrator's, or one an earlier KOLONİ kept itself),
never over the user's own. Where none is known, the Orchestrator is asked which command runs the
tests."""

import asyncio
import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, literal_column, select, update

from app.agent.ctx import Ctx
from app.agent.words import CANARY_STOPPED
from app.checked import ci_commands, ledger, proof, test_found
from app.checked.proof import Row, TestRun
from app.db.models import Command, Message, Project, now
from app.judge import risk_judge
from app.shell.cards import USE_IT
from app.shell.commands import sends_canary, suggest_prefix
from app.workspace import project_map

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof

log = logging.getLogger(__name__)

# S8: the project's CI lines, found and offered once; a workflow changed in this turn.
CI_OFFERED = (
    "CI commands found: {lines} - not run until you approve them once (Run these); "
    "a change to a workflow asks again"
)
CI_CHANGED = "CI commands not used: a workflow changed in this turn"
# Slice 3a (spec §4.5): the test command the Orchestrator names - kept with the project, said.
NAMED = "Test command named by the Orchestrator: {command}{where}"
NAMED_CHANGED = "Test command changed by the Orchestrator: {old} → {new}{where}"
NAMED_NONE = (
    "The Orchestrator says this project has no tests (Project page › Tests and git: Forget it)"
)
NAMED_LEFT_OUT = "Not taken as a test command: {what} - {why}"
YOURS_HERE = "your own test command on the project map stands for that folder"
NONE_KEPT = (
    "a test command is kept for this project: Forget it first (Project page › Tests and git)"
)
# ...and where none is known, the end's question to it, once a turn (no fix round spent).
NAME_TESTS = (
    "Not the end yet: KOLONİ knows no test command for this project. Read the project (README, "
    "CI file, scripts) and {how}. Where the project has no tests, say so with an empty list."
)
HOW_TOOL = 'call run_checks with "tests": [{"command": "...", "folder": "."}]'
HOW_JSON = 'answer with one JSON object: {"tests": [{"command": "...", "folder": "."}]}'
NAMED_NOTHING = f"No test command: nothing was run - the Orchestrator named none ({proof.SET_ONE})"
# Slice 3b: a part of the map none of the pass's runs is for, where others run (its guess is gone).
NO_PART_COMMAND = (
    "No test command for {part}: none of its own is run - the Orchestrator can name one "
    "(run_checks), or write it on the project map"
)
# ...and such parts asked about once a turn, at the end (`_proof_parts`).
NAME_PARTS = (
    "Not the end yet: KOLONİ knows no test command for {parts}. Read the project and {how}. For a "
    "part with no tests of its own - none at all, or another command already runs them - name it "
    "with an empty command."
)
NOT_A_PART = "an empty command only for a part of the project map"
# Slice 3b: a named line the user turned down on its "Use it?" card (Not this) - run by no reader,
# asked about no more, until the Orchestrator names another for its folder.
TURNED_DOWN = (
    "you turned down {command}{where} on its card - the Orchestrator may name another; or set "
    "your own on the project map, or Forget it (Project page › Tests and git)"
)
# ...and the same line named again: it stays turned down, the Orchestrator told so (its "no tests"
# never replaces it either: NONE_KEPT - Forget it is the way).
NAMED_TURNED_DOWN = "the user turned it down on its card (Not this): name another"


class FoundMixin:
    """The test commands the end check runs: the list, the Orchestrator's naming of them, the
    project's CI lines."""

    async def _runs_found(
        self: "AgentRunner", ctx: Ctx, held: "Proof", found: dict | None
    ) -> list[TestRun]:
        """The test runs of this pass, in the order of the module's list. With none known, the
        Orchestrator is asked which command runs the tests (`_ask_named`); its answer is read at
        the next pass, before anything else. A run's folder is the map part's own spelling
        (`test_found.saved`). Map parts none of the runs is for, where some run: said, and kept
        for `_proof_parts`. A line the user turned down on its card, where nothing of theirs
        runs: one "not run" row of why and how to change it - never green, nor asked about."""
        held.named_parts = []
        if held.named_asked == "asked" and not held.asked_call:
            held.named_asked = "read"
            held.rows += self._named_answer(ctx, held)
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return []
            off = proof.root_off(project)  # (the user's "no test" for the whole project)
            root, yours = project.root_path, set(project.test_commands or {})
            turned = test_found.saved(project.tests_found, off, found, refused=True)
        paths = [one.path for one in held.changes]
        runs = await asyncio.to_thread(self._test_runs, ctx, found, paths, "empty")
        await self._ci_runs(ctx, held, root)  # (S8: what of the project's CI is said)
        if any(run.ci for run in runs):
            return runs
        ran = {test_found.folder_key(run.cwd) for run in runs}  # (a part's "no tests" too)
        turned = {
            at: one["command"] for at, one in turned.items() if test_found.folder_key(at) not in ran
        }
        held.rows += [
            proof.row("tests", "not_run", proof.NOT_RUN.format(why=_turned(at, line)), line)
            for at, line in turned.items()
        ]
        ran |= {test_found.folder_key(at) for at in turned}
        # (the Orchestrator said the project has no tests: its root's empty command)
        none = any(not run.command and test_found.folder_key(run.cwd) == "." for run in runs)
        if none or held.named_asked == "none":
            held.named_asked = "none" if none else None
        runs = [run for run in runs if run.command]
        if none and runs:  # (its "no tests" said where a part's tests run: never green on those)
            held.rows.append(proof.row("tests", "not_run", NAMED_NONE))
        # (a map part none runs for, not set by the user, its "" too: said, as a note - where one
        # runs, or a part was turned down: `ran` holds that one, never asked about itself)
        if runs or turned:
            held.named_parts = [
                part["path"]
                for part in (found or {}).get("parts", [])
                if part["path"] not in yours
                and test_found.folder_key(part["path"].removeprefix("./").rstrip("/") or ".")
                not in ran
            ]
            held.rows += [
                proof.row("tests", "note", NO_PART_COMMAND.format(part=one))
                for one in held.named_parts
            ]
        if not runs and not off and not none and not turned:
            self._ask_named(held)
        return runs

    def _ask_named(self: "AgentRunner", held: "Proof") -> None:
        """KOLONİ knows no test command: mark that the Orchestrator is asked which one runs the
        project's tests, once a turn ("asked"). The pass's word is then the question
        (`_named_question`, `ProofMixin._proof_tests`) - a nudge that spends no fix round.
        Nothing is marked in run_checks' own pass (`held.asked_call`): its `tests` is the way
        there. Where the chat stood when it was asked is kept - by row, not time (an answer may
        share the question's clock tick): only an answer after it is read (`_named_answer`)."""
        if held.named_asked is None and not held.asked_call:
            with self._factory() as session:
                last = select(func.max(literal_column("messages.rowid"))).select_from(Message)
                held.named_after = session.scalar(last) or 0
            held.named_asked = "asked"

    def _named_question(self: "AgentRunner", ctx: Ctx, asked: str = NAME_TESTS, **more) -> str:
        """The question, as the Orchestrator can answer it: by run_checks where it has the tool,
        else in one JSON object (`_named_answer`)."""
        return asked.format(how=HOW_TOOL if self._checks_offered(ctx) else HOW_JSON, **more)

    async def _proof_parts(self: "AgentRunner", ctx: Ctx, held: "Proof") -> str | None:
        """Tests ran, but parts of the project map have no test command of any kind
        (`held.named_parts`): the end's last step asks the Orchestrator once a turn, naming them
        (`_ask_named`: no fix round spent, not in run_checks' own pass); its answer is read as
        the end question's - an empty command keeps a part's "no tests of its own". Returns the
        question; None where none is asked."""
        if held.named_parts:
            self._ask_named(held)
        if not held.named_parts or held.named_asked != "asked":
            return None
        return self._named_question(ctx, NAME_PARTS, parts=", ".join(held.named_parts))

    def _named_answer(self: "AgentRunner", ctx: Ctx, held: "Proof") -> list[Row]:
        """The Orchestrator's answer to the question - its last words written after it was put
        (`held.named_after`), whole -, read as data (`test_found.named_in`, then as run_checks'
        `tests` is); nothing readable - no words after it, only tool calls -: no row here (the
        tests' own says the Orchestrator named none). Where it named them by the tool meanwhile,
        they are kept already. A line that names the turn's planted key stops the turn as a
        command naming it does (`_named_canary`)."""
        with self._factory() as session:
            said = session.scalar(
                select(Message.content)
                .where(
                    Message.run_id == ctx.run_id,
                    Message.agent_id == ctx.agent_id,
                    Message.role == "assistant",
                    Message.content != "",
                    literal_column("messages.rowid") > (held.named_after or 0),
                )
                .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
                .limit(1)
            )
        tests = test_found.named_in(said or "")
        if tests is None:
            return []
        self._named_canary(ctx, tests)
        return self._tests_named(ctx, tests)

    def _named_canary(self: "AgentRunner", ctx: Ctx, tests: object) -> None:
        """A named line that holds the turn's planted key, or its variable's name, stops the turn
        as such a command does (`sends_canary`, a command's reading) - before anything of it is
        kept or run."""
        canary = self._canaries.get(ctx.run_id)
        lines = (
            [one.get("command") for one in tests if isinstance(one, dict)]
            if isinstance(tests, list)
            else []
        )
        if canary and any(
            isinstance(one, str) and sends_canary(one, canary, True) for one in lines
        ):
            self._over_budget(ctx.run_id, CANARY_STOPPED)
            raise asyncio.CancelledError  # (here, as `_refuse_call` does: not at a later wait)

    def _named_unplain(self: "AgentRunner", ctx: Ctx, run: TestRun) -> bool:
        """Whether `run` is the very line the Orchestrator named for its folder (the project's kept
        entry, `from` "orchestrator") and no ordinary work (`risk_judge.ordinary` with `npm_run`, as
        `_risk_line` reads it, but not given `here`: a venv's Python by its path is not ordinary to
        it). The user's absence gives such a line no leave (`ProofMixin._runs_unasked`): it is asked
        as an agent's own command is. Below Full auto it gets a card unless a rule of the chat or a
        yes this turn covers it (never where it runs a program an agent wrote); at Full auto it is
        judged as any command of an agent's, and runs with no card where neither the list nor the
        judge finds harm. A card while a job's night runs is parked. The user's, CI's, one an
        earlier KOLONİ kept itself: no."""
        if run.yours or run.ci or risk_judge.ordinary(run.command, npm_run=True):
            return False
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            off = project is None or proof.root_off(project)
            kept = test_found.saved(project.tests_found if project else None, off)
        one = kept.get(test_found.folder_key(run.cwd)) or {}  # (`saved` keys by `folder_key`)
        return one.get("from") == "orchestrator" and one.get("command") == run.command

    async def _ci_runs(self: "AgentRunner", ctx: Ctx, held: "Proof", root: str) -> None:
        """Say what is known of the lint, typecheck and test lines of the project's CI workflows
        - run where the user approved exactly these once (Run these) and no workflow changed
        since, nor in this turn (`proof.test_runs`); what of the CI is left out said beside (e2e
        steps, a line not plain, a file not read). Where none is kept: nothing said. Else the
        found lines are offered under the answer with the offer's own name (its card: not run
        until approved, at Full auto and away too). The files are hashed first and read again
        only when they changed (`ci_commands.found`, in a thread: repository text, bounded) -
        lines and hash of the same bytes."""
        place = Path(root)
        mark = await asyncio.to_thread(ci_commands.fingerprint, place)
        if mark == ci_commands.NONE:
            return
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return
            known = dict(project.ci_commands or {})
        approved, offered = known.get("approved"), known.get("offered")
        if not (
            (approved or {}).get("hash") == mark
            or (offered or {}).get("hash") == mark
            and (offered or {}).get("offer")
        ):
            got = await asyncio.to_thread(ci_commands.found, place)
            mark = got.mark
            listed = [one._asdict() for one in got.runs]
            offered: dict[str, Any] | None = {
                "hash": mark,
                "offer": ci_commands.offer_id(mark, listed),
                "commands": listed,
                "said": got.said,
            }
            self._ci_offered(ctx, offered)  # pyrefly: ignore[bad-argument-type]  # (set just above)
        if (approved or {}).get("hash") != mark:
            approved = None
        if not ((approved or offered or {}).get("commands")):
            return
        if any(
            one.path.replace("\\", "/").startswith(f"{ci_commands.WORKFLOWS}/")
            for one in held.changes
        ):
            self._ci_said(held, "ci", CI_CHANGED)
            return
        if approved is None:
            shown = offered or {}
            self._ci_said(
                held,
                "ci_offer",
                CI_OFFERED.format(lines=", ".join(one["command"] for one in shown["commands"])),
                shown.get("offer"),
            )
            for one in shown.get("said") or []:  # (what of the CI is left out, and why)
                self._ci_said(held, "ci", one)
            return
        for one in approved.get("said") or []:
            self._ci_said(held, "ci", one)

    def _test_runs(
        self: "AgentRunner",
        ctx: Ctx,
        found: dict | None = None,
        changed: list[str] | None = None,
        also: str = "",
    ) -> list[TestRun]:
        """`proof.test_runs` of the chat's project, as this turn has it (`changed`: its paths;
        None, its changes on record; `also` as its own). Blocking: called in a thread."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return []
            if changed is None:
                changed = ledger.kept_paths(session, ctx.run_id)
            return proof.test_runs(project, found, changed, also)

    def _ci_offered(self: "AgentRunner", ctx: Ctx, offered: dict) -> None:
        """The project's offer, now: what Run these may approve - only by its own name."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is not None:
                project.ci_commands = {**(project.ci_commands or {}), "offered": offered}
                session.commit()

    @staticmethod
    def _ci_said(held: "Proof", kind: str, text: str, offer: str | None = None) -> None:
        """A CI row, once; an offer replaces an earlier one (its lines may be the same, its
        files not: Run these approves the offer by its name)."""
        if kind == "ci_offer":
            held.rows = [one for one in held.rows if one["kind"] != "ci_offer"]
        if all(one["text"] != text for one in held.rows):
            made = proof.row(kind, "note", text)
            if offer:
                made["offer"] = offer
            held.rows.append(made)

    def _project_changed(self: "AgentRunner", ctx: Ctx, project_id: str) -> None:
        """Tell the page that what KOLONİ saved of the project changed, so Settings shows it at
        once, not on a reload: the page reads the project again."""
        self.bus.emit(ctx.cid, ctx.run_id, "project.changed", {"project_id": project_id})

    async def _may_use(
        self: "AgentRunner", ctx: Ctx, run: TestRun, line: str, call_id: str
    ) -> None:
        """Make the card of `run` - the line the Orchestrator named, as this pass runs it
        (`line`) - ask "Use it?" in place of Run once · Always run · Reject (`USE_IT`, where
        nothing but no rule asks it: `CommandRunner.run`). Only below Full auto, and not in an
        Away job's turn, parked or not (`_away_now`), for the very line named (none of the
        coverage flags), one an Always run rule could cover (`suggest_prefix`), in a folder the
        map has a part for (the root is one). Else its card is the usual one.
        shortcut: a line run with the coverage flags (pytest-cov or Vitest's coverage named in
        the project: `coverage.tool_of`) keeps the usual card, which names the flagged line; run
        that pass without the flags if such projects are seen to miss the card."""
        if not run.named or line != run.command or not suggest_prefix(line):
            return
        if self._away_now(ctx) or self._full_auto(ctx):
            return
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            root = project.root_path if project is not None else None
        key = test_found.folder_key(run.cwd)
        if root is not None and await asyncio.to_thread(_part, root, key) is not None:
            self.commands.use_it[call_id] = True

    def _used(self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, call_id: str) -> str:
        """Read what the user answered on this run's own card (`call_id`) and keep it. Where the
        user answered Always (`said_always`), the line is theirs in this very pass
        (`held.always`), and the command the Orchestrator named becomes their own command on the
        map (`_named_yours`) - any chat's end check, and an Away job's, run it without the
        level's card from then on (what asks at every level still asks, and below Full auto so
        does a line whose program an agent wrote: `ProofMixin._runs_unasked`). A wider rule of a
        chat's (`python -m pytest`) lets it run without a card in that chat alone, and keeps
        nothing. On its "Use it?" card (`USE_IT`) Use it is that Always, with no rule (none
        offered); Not this - the user's own click alone: `decided_at`, set only by the app's own
        page's answer, never where KOLONİ closed the card - marks the entry "refused", while it
        still names that very line: no reader runs it. Read after a Stop too. Returns the row's
        why where an entry was marked refused; else ""."""
        key = test_found.folder_key(run.cwd)
        with self._factory() as session:
            ran = session.execute(
                select(Command.id, Command.asked_reason, Command.status, Command.decided_at)
                .where(Command.tool_call_id == call_id)
                .order_by(Command.created_at.desc())
                .limit(1)
            ).first()
        said = ran is not None and self.commands.said_always(ran.id)
        if said:
            held.always.add((run.command, run.cwd))
        no = ran is not None and (ran.asked_reason, ran.status) == (USE_IT, "rejected")
        if run.yours or '"' in key or not (said or no and ran.decided_at):
            return ""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return ""
            pid, place = project.id, f'$."{key}"'
            _keys_normalized(session, project)
            refused = func.json_set(Project.tests_found, f"{place}.refused", func.json("true"))
            kept = (
                self._named_yours(session, project, run, place)
                if said
                else _entry_set(session, pid, run.command, place, refused)
            )
            session.commit()
        if kept:
            self._project_changed(ctx, pid)
        return _turned(run.cwd, run.command) if kept and not said else ""

    @staticmethod
    def _named_yours(session, project: Project, run: TestRun, place: str) -> bool:
        """Always on the own card of a command the Orchestrator named: it becomes the user's own
        on the project map (`Project.test_commands`, by the part's path as the map has it:
        `set_part_test`'s key), and KOLONİ keeps it no more: no card of the level's from then on,
        its exit code enough (what asks at every level still asks, and below Full auto so does a
        line whose program an agent wrote: `ProofMixin._runs_unasked`). Only while the entry
        still names that very line. Not committed.
        shortcut: a folder the map has no part for is not moved (the map would not run it) - the
        chat's Always rule alone covers it, as for any other line; add the part if that is met.
        And the map is read on the loop (`project_map.scan`: cached, a light walk of its markers'
        times) - once an Always; off it if a big project is seen to stall there."""
        part = _part(project.root_path, test_found.folder_key(run.cwd))
        gone = func.json_remove(Project.tests_found, place)
        if part is None or not _entry_set(session, project.id, run.command, place, gone):
            return False
        project.test_commands = {**(project.test_commands or {}), part: run.command}
        return True

    @staticmethod
    def _no_runs_row(held: "Proof") -> list[Row]:
        """Where nothing was run: the Orchestrator asked and named none, it said there are none,
        or no command - none where a line the user turned down says why (`_runs_found`: then the
        pass's only tests row, an earlier pass's gone)."""
        asked = held.named_asked
        said = NAMED_NOTHING if asked == "read" else NAMED_NONE if asked == "none" else None
        none = [proof.row("tests", "not_run", said or proof.NO_COMMAND)]
        return [] if any(one["kind"] == "tests" for one in held.rows) else none

    def _tests_named(self: "AgentRunner", ctx: Ctx, tests: object) -> list[Row]:
        """Keep the test commands the Orchestrator named, read as data (`test_found.named`) -
        each taken one kept as the project's for its folder (`_name_one`), an empty list as "no
        tests" at the root -, and return their rows: what was left out and why, and each command
        named or changed."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            root = project.root_path if project is not None else None
        if root is None:
            return []
        taken, left = test_found.named(tests, Path(root))
        if any(not command for command, _folder in taken):  # (a part's "no tests": a map part's)
            parts = {
                test_found.folder_key(one["path"].removeprefix("./").rstrip("/") or ".")
                for one in project_map.scan(root)["parts"]
            }
            left += [
                (f'"" in {at}/', NOT_A_PART)
                for one, at in taken
                if not one and test_found.folder_key(at) not in parts
            ]
            taken = [(one, at) for one, at in taken if one or test_found.folder_key(at) in parts]
        rows = [
            proof.row("found", "note", NAMED_LEFT_OUT.format(what=what, why=why))
            for what, why in left
        ]
        for command, folder in taken or ([("", ".")] if tests == [] else []):
            rows += self._name_one(ctx, command, folder)
        return rows

    def _name_one(self: "AgentRunner", ctx: Ctx, command: str, folder: str) -> list[Row]:
        """Keep one named command for its folder ("": no tests there), replacing the whole entry
        KOLONİ kept there (a turned-down mark of an older line goes with it) - but never over the
        user's own command on the map (said; the very line that is theirs there says nothing),
        and nothing where it is kept already. The old command's last green run (`_green_of`) goes
        with the change, marked carried (`BeforeMixin._green`: a drop against it is the turn's),
        in the same write. A line the user turned down on its card stays turned down (said), and
        "no tests" never replaces a kept command (said). Returns its row ([] for "no tests": the
        tests' own row says it)."""
        key = test_found.folder_key(folder)
        where = "" if key == "." else f" in {folder}/"
        entry = {"command": command, "from": "orchestrator", "at": now().isoformat()}
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return []
            yours = {
                (test_found.folder_key(part.removeprefix("./").rstrip("/") or "."), line)
                for part, line in (project.test_commands or {}).items()
            }
            if (key, command) in yours:  # (the very line that is theirs: nothing to say or keep)
                return []
            if key in {at for at, _line in yours}:  # (the map's part, in whatever case it is)
                what = test_found.what_of(command) if command else "no tests"
                return [
                    proof.row("found", "note", NAMED_LEFT_OUT.format(what=what, why=YOURS_HERE))
                ]
            was = {
                test_found.folder_key(at): one for at, one in (project.tests_found or {}).items()
            }
            old = (was.get(key) or {}).get("command")
            if old == command:  # (slice 3b: one the user turned down on its card stays so - said)
                said = NAMED_LEFT_OUT.format(
                    what=test_found.what_of(command), why=NAMED_TURNED_DOWN
                )
                return [proof.row("found", "note", said)] if was[key].get("refused") else []
            if old and not command:  # (a kept command is no "no tests" of a word's: Forget it)
                return [
                    proof.row(
                        "found", "note", NAMED_LEFT_OUT.format(what="no tests", why=NONE_KEPT)
                    )
                ]
            green = dict(project.tests_green or {})
            carried = _green_of(green, old, key)
            pid = project.id
            _keys_normalized(session, project)
            session.execute(
                update(Project)
                .where(Project.id == pid)
                .values(
                    tests_found=func.json_set(
                        Project.tests_found, f'$."{key}"', func.json(json.dumps(entry))
                    )
                )
            )
            if carried is not None and command:
                cwd, run = carried
                project.tests_green = {**green, f"{cwd} {command}": {**run, "carried": True}}
            session.commit()
        self._project_changed(ctx, pid)
        if not command:
            return []
        said = NAMED_CHANGED.format(old=old, new=command, where=where) if old else None
        return [proof.row("found", "note", said or NAMED.format(command=command, where=where))]


def _green_of(green: dict, old: str | None, key: str) -> tuple[str, dict] | None:
    """The last green run a command named for the folder `key` is held to (`BeforeMixin._green`
    keeps each as "<folder> <command>"): the replaced command's there; where it replaces the
    Orchestrator's "no tests" - a later name would go round the drop -, the folder's newest of
    any. Where nothing was kept there: none (Forget it took its runs too). With its folder as
    written there; None: none.
    shortcut: a folder with a space in its name is found by the replaced command's only."""
    if old is None:
        return None
    found = []
    for at, run in green.items():
        cwd = at[: -len(old) - 1] if old and at.endswith(f" {old}") else None
        cwd = cwd if old else at.split(" ", 1)[0]
        if cwd is not None and test_found.folder_key(cwd) == key and isinstance(run, dict):
            found.append((str(run.get("at") or ""), cwd, run))
    newest = max(found, key=lambda one: one[0]) if found else None
    return (newest[1], newest[2]) if newest else None


def _turned(at: str, command: str) -> str:
    """Why a line the user turned down on its card is not run, with its folder (`at`)."""
    key = test_found.folder_key(at)
    return TURNED_DOWN.format(command=command, where="" if key == "." else f" in {at}/")


def _part(root: str, key: str) -> str | None:
    """The project map's part for the folder `key` (`folder_key`), by its path as the map has it
    (`set_part_test`'s key) - the root's `project_map.ROOT`; None: the map has no part there."""
    if key == ".":
        return project_map.ROOT
    return next(
        (
            one["path"]
            for one in project_map.scan(root)["parts"]
            if test_found.folder_key(one["path"].removeprefix("./").rstrip("/") or ".") == key
        ),
        None,
    )


def _entry_set(session, pid: str, command: str, place: str, found) -> bool:
    """The project's kept entries set to `found` (made of them in SQL) - only while the one at
    `place` still names that very line, `command`. Not committed."""
    named = func.json_extract(Project.tests_found, f"{place}.command") == command
    done = session.execute(
        update(Project).where(Project.id == pid, named).values(tests_found=found)
    )
    return done.rowcount == 1


def _keys_normalized(session, project: Project) -> None:
    """An entry saved under a folder's key before keys were one per folder (`Web` on Windows) is
    written again under `folder_key` - so a save, or an Always, finds it there. Only where
    nothing changed the entries meanwhile (another chat's save stands)."""
    found = dict(project.tests_found or {})
    fixed = {test_found.folder_key(folder): one for folder, one in found.items()}
    if list(fixed) == list(found):
        return
    session.execute(
        update(Project)
        .where(
            Project.id == project.id,
            func.json(Project.tests_found) == func.json(json.dumps(found)),
        )
        .values(tests_found=fixed)
    )
