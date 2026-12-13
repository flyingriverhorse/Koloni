"""☾ Away: a job on its own branch (`app.nights.away_branch`).
Where the project is a git repository, a job's turn works on `koloni/<task>` in a worktree
(`_away_on_branch`), and its CLI is told so (`_git_section`). Its end commits what is left there
and puts the branch on record, its push waiting for the user's Run in the morning
(`_away_branch_end`). A later turn of the job (its second try, its going-on turn after the user's
decisions) goes on in that worktree (`_as_away_branch`). The morning's push itself is
`push_away_branch`. The same push also goes as the job's turn ends where its Orchestrator asked
for it with the git tool (`_job_asks`), KOLONİ's judge finds the user's own words ask for it
(`_words_ask`) and its checks are green (`_push_as_asked`). Never into the project: that is Take
in's. Three guards: git started in the worktree is set so that a push fails (`copies.no_push`;
no wall: a script of the job's own can still push, and so does git itself where the user's
config has a pushurl or a longer pushInsteadOf - see `copies.git_env`); what moved in the
repository outside the branch is looked at (`away_branch.refs`); and the push is held to what was
checked."""

import asyncio
import hashlib
import logging
import shlex
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import git, judge
from app.agent.context_mixin import git_prompt
from app.agent.ctx import Ctx
from app.agent.judge_mixin import NO_LEAVE, said_in_turn
from app.agent.merge import _as_branch, _few, _git_parts, _kept_as, _kept_branch, _secret_forms
from app.agent.story_branch_mixin import branch_there
from app.agent.words import SECRET_IN_COPY
from app.checked import checks_now
from app.db.away_models import Parked
from app.db.models import Agent, AwayRun, BacklogTask, Conversation, Merge, Project, Run, now
from app.db.settings_models import app_settings
from app.judge.masking import masked
from app.llm import raw
from app.nights import away, away_branch, parked
from app.shell import secret_set
from app.shell.commands import web_off_reason
from app.todo import backlog
from app.toolbox import web
from app.toolbox.tools import ToolError
from app.workspace import copies, secret_in_branch
from app.workspace.project_view import standing as standing_files

if TYPE_CHECKING:
    from app.agent import AgentRunner, _LeadTurn

log = logging.getLogger(__name__)

# What of an earlier Orchestrator's record a later turn of the job goes on with (`_as_away_branch`).
CARRIED = ("tree", "parts", "branch", "on_branch", "start", "snapshot", "from_head", "not_taken")
# Under the job's turn where its branch could not be kept as one at its end.
NOT_ON_BRANCH_END = "KOLONİ: the job's work is kept as a copy, not on its branch: {why}."
# The morning's push: why it pushed nothing - the row stays, to try again.
GONE = "{name} is gone: nothing was pushed"
MOVED_SINCE = "{name} moved since the job ended ({old} → {new}): nothing was pushed"
NOT_NOW = "{why}: nothing was pushed"
TAKEN = "its work was taken in or discarded: nothing to push"
UNDER_WAY = "its push or its Take in is under way"
PUSH_SECRET = "{files} on the branch holds a secret KOLONİ knows - take it off the branch first"
# A file of a job's branch KOLONİ's commit left out (one named as a secret too): it
# stays in the job's worktree.
LEFT_OUT = (
    "KOLONİ: {files} left out of the branch's commit - it holds a secret KOLONİ knows, could not "
    "be read to look for one, or is named as one. It stays in the job's worktree only; the rest "
    "of the work is on the branch."
)
# Why one named as a secret is not committed (`_named_out`): a job's, any other agent's branch.
NAMED_IN_COPY = "named as a secret: written in the job's worktree only, not committed"
NAMED_HELD = "named as a secret: written in its worktree only, not committed"
# (a branch of that name made on origin between its look and the push - git's own words name
# this machine's folders)
ON_ORIGIN = "origin already has a branch named {name}: nothing was pushed"
# ...and what it asks a second Run for.
PUSH_CONFIG = (
    "git's config changed since the job began - a push runs what it names (an address, a "
    "credential helper, an ssh command): look at it, then Run again"
)
PUSH_KEPT_OUT = "It changed {files}, where you said nothing may change while you were away"
# ...and one named as a secret that its agent committed on the branch itself.
PUSH_NAMED = (
    "{files} on the branch is named as a secret (its agent committed it): Run anyway pushes it"
)
# (git resolves origin's push address in every scope of its config: one added since moves it)
PUSH_ELSEWHERE = (
    "A push to origin goes to {now} now, not to {then} as when the job began: Run anyway pushes "
    "it there"
)
REFS_UNKNOWN = "git did not say what the repository's refs are now: what moved is not known"
# ...and why nothing is pushed where the project moved off the branch its push goes into.
INTO_MOVED = (
    "the project is on {now} now, not on {into} as when the job ended: switch back to {into}, "
    "then Run again - nothing was pushed"
)
# A pull request's body: what an agent wrote (its notes, the files' names, its name) in code, so
# that no @mention, closing keyword or link of it is read by GitHub (`away_branch.fenced`).
PUSH_BODY = (
    "{task}\n\nMade by KOLONİ's agents ({name}) while you were away, on the branch `{branch}`, "
    "pushed as one commit.\n\n### Changed files\n{files}\n\n### KOLONİ's checks\n{checks}\n\n"
    "### {name}'s notes\n{notes}\n"
)
_fenced = away_branch.fenced
# What the git tool's push / pull_request is answered in a job on its branch (`_job_asks`)
# - nothing is done then, and nothing promised: the turn's end decides (`_push_as_asked`).
ASKED = (
    "Noted: nothing is pushed now. KOLONİ pushes {branch} to origin itself as this turn ends - as "
    "one commit of its own - where KOLONİ's judge finds the user's own words asked for it (the "
    "task they wrote, or what they said just before they went away), the work is committed and "
    "its checks have passed; else the push waits for the user. Go on with the work."
)
# ...and what any other action of the tool is answered there: said where the tool is first tried,
# so that its plain refusal in a copy is not read as "no git tool here" (seen live, 28 Nov: a job's
# Orchestrator called status first, and never asked for the push its task wanted).
JOB_ONLY = (
    "in this job the git tool takes two actions only - push and pull_request, of the job's own "
    "branch {branch}: call one where the task asks for it, and KOLONİ sends the branch itself as "
    "this turn ends (where the user's own words ask for it and its checks have passed). Read and "
    "commit here with git in the shell; the project's own checkout is not this turn's"
)
ASKED_PR = (
    " The pull request too: KOLONİ opens it then, into the branch the job began from, in its own "
    "words - the title, body, into and publish given here are not used."
)
NO_ORIGIN = "the project has no origin to push to: the branch stays here for the user's Take in"
# ...and what the job's chat says as its turn ends: pushed, or why not - and where it waits.
PUSHED_AS_ASKED = (
    "KOLONİ: {said}. The job asked for it, as your own words did, and its checks are green."
)
# (said of a push with no pull request - the row's own line names one by the project's way)
NO_REQUEST = " - no pull request was opened"
NO_REQUEST_ASKED = ": the job asked for one, your own words for a push alone"
NOT_PUSHED = "KOLONİ: {branch} was not pushed as the job's turn ended - {why}."
PUSH_WAITS = " Its push waits for you under Waiting for you."
NO_WORK = "the turn did not end with work to push"
NIGHT_OVER = "you are back, and KOLONİ pushes by itself only while you are away"
OTHERS_FIRST = "other things of this job wait for your word first"
CHECKS_NOT_GREEN = "its checks are {verdict}"
WEB_OFF = "the web tools are switched off on the Tools page, and a push reaches the internet"
# ...and why the user's words let none go (`_words_ask`): only KOLONİ's judge reads them.
NOT_YOUR_WORDS = (
    "no words of yours ask for a {what}: the task is not one you wrote yourself, and the turn you "
    "went away on is not one you started, or is not known to have run in the half hour before you "
    "went away"
)
WORDS_TOO_LONG = "your words are longer than KOLONİ's judge reads whole"
NAMED_IN_RULES = (
    "a preference or a project rule of yours names a push or a pull request: that is yours to "
    "settle"
)
JUDGE_OFF = "KOLONİ's judge does not read your words (Full auto's judge is off)"
# Where no judge model may read them for the night's question (`_judge_model`: its measured
# models, `judge.NIGHT_MEASURED`)...
JUDGE_NONE = (
    "no judge model may read your words for this: that needs a model that passed this question's "
    "measurement - Claude Code's haiku or sonnet, or Codex's gpt-6-luna, gpt-6-sol or "
    "gpt-6.1-sol, on its own service - as your Judge model (Settings › When you’re asked) or, none "
    "chosen, the Fast tier's first"
)
# ...and where one may, but could not be asked as the turn ended, or gave no answer.
JUDGE_NOT_ASKED = (
    "KOLONİ's judge could not be asked just then (the turn's token limit, no room on its "
    "provider), or did not answer"
)
# (a "no", an answer that cannot be read, or a yes on words that are not yours)
NOT_JUDGED = (
    "KOLONİ's judge read your words, but gave no yes for a {what} that KOLONİ could read and find "
    "in them"
)
# ...and where its yes was to words that changed while it read them (a task edited, a rule
# saved then - a message of the user's ends the night first: NIGHT_OVER)...
WORDS_MOVED = "your words changed while KOLONİ's judge was reading them"
# ...and where it rested only on words of a turn that was stopped or failed (no leave).
STOPPED_TURN = "the words that ask for it were said in a turn that was stopped or failed"
# ...and the sentence it rested a push on.
JUDGE_READ = ' - KOLONİ\'s judge read your words: "{quote}"'
ASKS_FIRST = "you are asked first: {notes}"


# What of the repository a night's jobs are compared with: taken once, at Go away (`night_base`).
BASE = ("refs", "config", "hooks", "push_to", "push_shown")


def git_state(project: Path) -> dict:
    """What of git runs something, or says where a push goes, as it is now: its config in every
    scope (`away_branch.config_digest`), its hooks (`_git_parts`) and the address a push to origin
    goes to (`git.push_address`), by its digest and as it is shown (`web.kept_url`: never a
    password, since it is kept on records the page reads). Blocking: git is asked, the hooks
    read."""
    url = git.push_address(project)
    return {
        "config": away_branch.config_digest(project),
        "hooks": _git_parts(standing_files(str(project)), project)["hooks"],
        "push_to": hashlib.sha256(url.encode()).hexdigest() if url else "",
        "push_shown": web.kept_url(url),
    }


def night_base(project: Path) -> dict:
    """What every job of a night is compared with, taken once as the user goes away: the
    repository's refs and `git_state`, so that what an earlier job planted is seen by a later
    one's push too. Blocking."""
    return {"refs": away_branch.refs(project), **git_state(project)}


def _push_words(title: str, name: str, report: str | None) -> dict:
    """What a job's push says of itself (`_push_held`'s `what`): the task's first line (nothing
    past it, such as a trailer, goes into the commit or the PR), its agent's name and notes. No
    secret KOLONİ knows (the set a branch's merge and push look for), nor a mention, goes into a
    commit's message or a PR's words."""
    known = secret_set.checked()
    notes = raw.hide((report or "").strip(), known)  # (one pass: overlaps leave nothing)
    first = (title.strip().splitlines() or ["?"])[0]
    return {"title": away_branch.titled(first, known)[:72], "name": name, "notes": notes}


def _nothing(why: object) -> str:
    """Why nothing was pushed, said once."""
    said = str(why)
    return said if said.rstrip(".").endswith("nothing was pushed") else NOT_NOW.format(why=said)


def _night_leave(answer: str, words: list[str], leave: list[str]) -> str | None:
    """The night's yes (`away_branch.night_says`) read on the words that give leave (`leave`).
    Where its quote is found in a word that gives none too (a stopped or failed turn's), only a
    whole sentence of a leave word is leave (`judge.source_of`): "Push it." of a stopped turn is no
    part of the task's "QA must approve before we push it.". None: no leave."""
    quote = away_branch.night_says(answer, leave)
    held = [one for one in words if one not in leave]
    if quote is None or away_branch.night_says(answer, held) is None:
        return quote
    whole = judge.source_of(away_branch.night_quote(answer) or "", {"message": leave})[0]
    return quote if whole == "message" else None


def _elsewhere(held: dict, state: dict) -> list[str]:
    """The note where a push to origin goes elsewhere now than as the night began; [] if not."""
    if state["push_to"] == (held.get("push_to") or ""):
        return []
    then, now = held.get("push_shown") or "none", state["push_shown"] or "none"
    return [PUSH_ELSEWHERE.format(now=now, then=then)]


class AwayBranchMixin:
    """The agent runner's part that runs an Away job on its own branch and pushes it."""

    async def _away_on_branch(self: "AgentRunner", run_id: str, t: "_LeadTurn", ctx: Ctx) -> None:
        """Start a job's turn on its branch in a worktree, where its Go away found a git
        repository: its earlier try's worktree, kept (`_as_away_branch`), or a new one
        (`_working_copy`). git started there is set so that a push fails (`copies.no_push`; no
        wall, see `copies.git_env`), and the repository's refs and git's config go on its
        record. Where git will not now, the job
        works in a copy, is told why, and its card says so."""
        with self._factory() as session:
            task = away.job_of(session, ctx.cid)
            night = session.get(AwayRun, task.away_run_id) if task and task.away_run_id else None
            job = (
                next((one for one in night.jobs if one.get("task_id") == task.id), None)
                if night and task
                else None
            )
            kept = [
                merge
                for merge in away.kept_copies(session, ctx.cid)
                if self._undecided(merge)
                and "away" in (session.get_one(Agent, merge.agent_id).copy or {})
            ]
        if (
            not t.root
            or task is None
            or night is None
            or job is None
            or job.get("mode") in (None, "copy")
        ):
            return
        if ctx.agent_id not in self._copies and kept:  # (its earlier try's: TRIES)
            self._resume_in[run_id] = kept[-1].id
            self._resume_held(ctx)
        copy, why = self._copies.get(ctx.agent_id), None
        if copy is None:
            mode, why = await asyncio.to_thread(away_branch.mode_of, Path(t.root))
            if mode != "copy":
                self._on_branch[ctx.agent_id] = git.task_branch(task.title, task.id)
                await self._git_start(ctx)
                copy = await self._working_copy(ctx, ctx.agent_id)
                why = self._no_branch.pop(ctx.agent_id, None)
        if copy is None or not copy.branch:
            said = (why or away_branch.NO_GIT_NOW).rstrip(".")
            self._nudge(ctx, away_branch.NOT_ON_BRANCH_NOW.format(why=said))
            with self._factory() as session:
                night = session.get_one(AwayRun, night.id)
                night.jobs = [
                    {**one, "mode": "copy", "mode_why": said}
                    if one.get("task_id") == task.id
                    else one
                    for one in night.jobs
                ]
                session.commit()
            return
        copies.no_push(copy.root)
        with self._factory() as session:
            record = session.get_one(Agent, ctx.agent_id).copy or {}
        was = record.get("away") or {}
        # (the night's, taken at Go away - what an earlier job planted is seen by this one's
        # push too; a card without it: as this job first began)
        base = job.get("base") or {key: was[key] for key in BASE if key in was}
        base = base or await asyncio.to_thread(night_base, Path(t.root))
        now_away = {**was, "mode": job["mode"], **base}
        self._set_agent(ctx.cid, ctx.agent_id, copy={**record, "away": now_away})

    def _named_out(
        self: "AgentRunner", ctx: Ctx, copy: copies.Copy, changed: list[str]
    ) -> dict[str, str]:
        """What KOLONİ's commit on an agent's branch leaves out for its name alone: a file there
        named as a secret (`workspace.secret_in_branch`: .env, id_rsa, .env.sample,
        api_keys.json), by path, with why - a job's, whose push goes to origin, and every other
        agent's (the second review of 0.1.14: its merge put a new .env into `git log -p main`).
        Its deletion goes in. One the agent committed itself is its branch's (`_named_in`)."""
        why = NAMED_IN_COPY if ctx.run_id in self._away_jobs else NAMED_HELD
        return {
            path: why
            for path in changed
            if secret_in_branch(path) and (place := copy.here(path)) and place.is_file()
        }

    def _no_push_if_away(self: "AgentRunner", merge: Merge, copy: copies.Copy) -> None:
        """Where a kept copy opened again (a morning's Run line) is a job's branch, git started
        there is set so that a push fails (`copies.no_push`; no wall, see `copies.git_env`):
        after a restart too, which forgot this process's trees."""
        with self._factory() as session:
            if "away" in (session.get_one(Agent, merge.agent_id).copy or {}):
                copies.no_push(copy.root)

    @staticmethod
    def _night_branches(
        session: Session, night: AwayRun | None, copy: copies.Copy
    ) -> dict[str, str]:
        """The branches of a night's own jobs (each its own push), this one's and those its other
        jobs' records name, each to the commit KOLONİ pushed of it ("" for none yet): what is not
        counted as changed outside a job's branch (`away_branch.moved`). A `koloni/` branch of
        another day's is the user's to count."""
        found = {copy.branch or "": ""}
        for task in away.tasks_of(session, night) if night is not None else []:
            mine = (
                away_branch.record(session, task.conversation_id) if task.conversation_id else None
            )
            if mine and (name := (mine[0].copy or {}).get("on_branch")):
                found[str(name)] = str((mine[1].get("push") or {}).get("sha") or "")
        return {name: sha for name, sha in found.items() if name}

    def _git_section(self: "AgentRunner", ctx: Ctx, seen: dict, copy: copies.Copy | None) -> str:
        """A CLI's git section of its instructions: in a job on its branch, that branch's
        (`AWAY_GIT`); elsewhere `git_prompt`'s."""
        if copy is not None and copy.branch and ctx.run_id in self._away_jobs:
            return away_branch.AWAY_GIT.format(branch=copy.branch)
        return git_prompt(seen["branch"], copy is not None, self._reports_git(ctx))

    def _as_away_branch(
        self: "AgentRunner", session: Session, ctx: Ctx, merge: Merge, copy: copies.Copy
    ) -> copies.Copy:
        """Load the kept copy `_resume_held` opens as the job's branch, where it is one and this
        turn is the job's (its second try, its going-on turn): so its commits go on there, and
        its record is carried to this Orchestrator. git started there is set so that a push
        fails (`copies.no_push`; no wall, see `copies.git_env`), in any turn. Any other turn
        (Fix it, a message of the user's) has it as a plain copy: it never merges by itself."""
        record = session.get_one(Agent, merge.agent_id).copy or {}
        found = _kept_branch(session, merge.agent_id, copy.root.parent)
        if found is None or "away" not in record:
            return copy
        copies.no_push(copy.root)  # (in any turn there - a Fix it's too, after a restart)
        if not away.job_turn(session, session.get_one(Run, ctx.run_id)):
            return copy
        copy = _as_branch(copy, found)
        copy.secrets = lambda run_id=ctx.run_id: self.given_spellings(run_id)
        carried = {key: record[key] for key in CARRIED if key in record}
        session.get_one(Agent, ctx.agent_id).copy = {
            "state": "own",
            **carried,
            # (not its ask for a push, `_job_asks`: each turn's own)
            "away": {key: value for key, value in record["away"].items() if key != "asked"},
        }
        return copy

    async def _away_branch_end(self: "AgentRunner", ctx: Ctx, status: str) -> None:
        """Commit what a job's agents left on its branch and put the branch on record as its turn
        ends, before its worktree is kept (`_set_aside`): the commit is `_commit_line`'s, a
        branch holding a secret given this turn is dropped (`_secret_branch_gone`), and what goes
        on record for the morning is its tip, its commits and files, its checks' verdict, what
        moved outside it - with its push row where it has an origin and the turn completed.
        Never raises: what goes wrong is logged, and the worktree is kept as a copy is."""
        try:
            await self._away_branch_ends(ctx, status)
        except Exception as exc:
            log.warning("run %s: its branch's end not on record: %r", ctx.run_id, exc)

    async def _away_branch_ends(self: "AgentRunner", ctx: Ctx, status: str) -> None:
        """The work of `_away_branch_end`, which logs what this raises; only in a job's turn on
        its branch. Where the commit is refused, the work stays a plain copy, and that is said."""
        copy = self._copies.get(ctx.agent_id)
        if ctx.run_id not in self._away_jobs or copy is None or not copy.branch:
            return
        with self._factory() as session:
            record = session.get_one(Agent, ctx.agent_id).copy or {}
            task = away.job_of(session, ctx.cid)
        held = record.get("away")
        if copy is None or not copy.branch or copy.start is None or not isinstance(held, dict):
            return
        first = ((task.title if task else "").strip().splitlines() or [copy.branch])[0]
        # (no secret KOLONİ checks, nor a mention, goes into a commit's message - masked, then cut)
        first = away_branch.titled(first, copy.every_secret())[:72]
        try:
            left = await self._commit_line(ctx, copy, first)
        except git.Refused as exc:  # (off its branch, a pick under way, ...: a plain copy)
            copy.branch = None
            self._set_agent(
                ctx.cid, ctx.agent_id, copy={**record, "away": {**held, "why": str(exc)}}
            )
            self._koloni_line(ctx.cid, ctx.run_id, NOT_ON_BRANCH_END.format(why=exc))
            return
        look = await self._branch_look(copy)
        if gone := await self._secret_branch_gone(ctx, copy, look):
            self._koloni_line(ctx.cid, ctx.run_id, gone)
            return
        secret = [path for path, why in left.items() if why == SECRET_IN_COPY]
        # (one named as a secret its agent committed itself is on the branch - its push asks)
        by_name = [path for path, why in left.items() if why == NAMED_IN_COPY]
        secret += [path for path in by_name if look["files"].get(path, "D") == "D"]
        # (one its agent committed itself is on the branch with it: the push's refusal alone names
        # it, PUSH_SECRET - asked of the branch's own files, as `holding` counts one it lacks)
        if mine := [path for path in secret if look["files"].get(path, "D") != "D"]:
            mine = await asyncio.to_thread(
                git.holding, copy.project, look["tip"], mine, _secret_forms(copy)
            )
        # (kept out of git - its name masked too -, said; the rest goes on. Each
        # turn's own: a later turn of the job carries the earlier one's record)
        named = [raw.hide(path, copy.every_secret()) for path in secret if path not in mine]
        held = {**held, "left_out": named}
        if named:
            self._koloni_line(ctx.cid, ctx.run_id, LEFT_OUT.format(files=_few(named)))
        held |= await self._branch_on_record(ctx, copy, look, held)
        self._set_agent(ctx.cid, ctx.agent_id, copy={**record, "away": held})
        row = self._push_row(ctx, copy, held, look["into"], status == "completed")
        await self._push_as_asked(ctx, copy, held, row)

    async def _branch_on_record(
        self: "AgentRunner", ctx: Ctx, copy: copies.Copy, look: dict, held: dict
    ) -> dict:
        """What the morning says of a job's branch (`away_branch.row`), read as its turn ends: its
        tip, the branch it goes into, its commits and files, its checks' verdict, what moved
        outside it, whether git's config or hooks changed, and where a push goes."""
        project, tip = copy.project, look["tip"]
        after = await asyncio.to_thread(away_branch.refs, project)
        state = await asyncio.to_thread(git_state, project)
        proof = self._proofs.get(ctx.run_id)
        start = copy.snapshot_sha or (copy.start or ("", ""))[1]
        with self._factory() as session:
            task = away.job_of(session, ctx.cid)
            night = session.get(AwayRun, task.away_run_id or "") if task else None
            ours = self._night_branches(session, night, copy)
        moved = (
            away_branch.moved(held["refs"], after, ours, ours) if held.get("refs") and after else []
        )
        return {
            "tip": tip,
            "into": look["into"],
            "why": look["note"],
            "commits": await asyncio.to_thread(away_branch.commits, project, start, tip)
            if tip
            else None,
            "files": len(look["files"]),
            "checks": checks_now.verdict(
                proof.rows,
                None,
                review=proof.verdict,
                gone_tests=proof.gone_tests,
                loosened=proof.loosened,
                halted=proof.halted,
            )
            if proof is not None
            else checks_now.NOT_COMPLETE,
            "moved": list(dict.fromkeys([*held.get("moved", []), *moved])),
            "config_moved": state["config"] != held.get("config"),
            "hooks_moved": state["hooks"] != held.get("hooks"),
            # (where a push goes, as the job began: the row names it; Run asks where it moved)
            "origin": held.get("push_shown") or state["push_shown"],
        }

    def _push_row(
        self: "AgentRunner", ctx: Ctx, copy: copies.Copy, held: dict, into: str | None, done: bool
    ) -> str | None:
        """The row where the job's push waits for the user's Run under Waiting for you: one row a
        task, KOLONİ's own (`ref_id` None), made again with this turn's tip, since an earlier yes
        never holds for a later tip. Only where the project has an origin, the turn completed and
        the branch holds work; a turn that did not complete closes a row that waits. Returns the
        id of the row that waits now, or None."""
        with self._factory() as session:
            task = away.job_of(session, ctx.cid)
            if task is None or task.away_run_id is None:
                return None
            finish_way = session.get_one(Project, task.project_id).finish_way
            rows = session.scalars(
                select(Parked).where(
                    Parked.task_id == task.id, Parked.kind == "push", Parked.decision.is_(None)
                )
            ).all()
            wanted = done and held.get("mode") == "push" and held.get("tip") and held.get("files")
            what = away_branch.push_line(
                held, copy.branch or "", into, finish_way == "pull_request"
            )
            data = {"branch": copy.branch, "tip": held.get("tip"), "tree": str(copy.root)}
            for row in rows:
                if wanted:
                    row.what, row.data = what, data
                else:
                    row.decision, row.decided_at = "stop", now()
            if wanted and not rows:
                rows = [parked.park(session, task, "push", None, what, data)]
            session.commit()
            return rows[0].id if wanted else None

    def _job_asks(self: "AgentRunner", ctx: Ctx, action: str) -> str | None:
        """The git tool's push or pull_request in a job on its own branch: what its Orchestrator
        is told (`ASKED`). The ask goes on the branch's record (`Agent.copy["away"]["asked"]`:
        "push", or "pull_request" once one was asked for). Nothing is done here, no card made,
        the project's own checkout never read: KOLONİ pushes the job's branch itself as the turn
        ends (`_push_as_asked`), or the row waits. `ToolError` for a push or a pull_request where
        the project has no origin (`NO_ORIGIN`), and for any other action where it has one
        (`JOB_ONLY`: what the tool takes there). None for any other action where it has none, and
        for any other turn in a copy (`IN_A_COPY`)."""
        copy = self._copies.get(ctx.agent_id)
        if ctx.run_id not in self._away_jobs or copy is None or not copy.branch:
            return None
        with self._factory() as session:
            record = session.get_one(Agent, ctx.agent_id).copy or {}
        held = record.get("away")
        if not isinstance(held, dict):
            return None
        if action not in ("push", "pull_request"):
            if held.get("mode") != "push":
                return None  # (no origin: nothing of the tool is for this job - `IN_A_COPY`)
            raise ToolError(JOB_ONLY.format(branch=copy.branch))
        if held.get("mode") != "push":
            raise ToolError(NO_ORIGIN)
        asked = "pull_request" if "pull_request" in (action, held.get("asked")) else "push"
        self._set_agent(ctx.cid, ctx.agent_id, copy={**record, "away": {**held, "asked": asked}})
        return ASKED.format(branch=copy.branch) + (ASKED_PR if action == "pull_request" else "")

    async def _words_ask(self: "AgentRunner", ctx: Ctx, asked: str) -> tuple[str | None, str]:
        """Whether the user's own words ask for what the job asked (`asked`), as KOLONİ's judge
        reads them: ("pull_request", only where the job asked for one too, or "push"; the
        sentence it rested on) or (None, why not). Only the judge reads them, at night too: where
        it cannot read them, the push waits. Their words are those `_night_words` gathers. It is
        never asked where those words are longer than it reads whole (`judge.MOST_CHARS`: never
        cut), past a preference or a project rule that names a push or a pull request
        (`judge.MENTIONS`), where Full auto's judge is off (`JUDGE_OFF`), or where no judge model
        may be asked the night's question (`JUDGE_NONE`: one measured for it, `_judge_model`'s
        `night`). Its yes goes only where their words, gathered again once it answered, are
        those it was shown (`WORDS_MOVED`: a task edited, a rule or preference saved, the turn
        stopped meanwhile; a message of theirs ends the night first, `NIGHT_OVER`); it is never
        asked again. And only where the yes rests on words that give leave (`_judge_reads`)."""
        what = asked.replace("_", " ")
        with self._factory() as session:
            task, gathered = away.job_of(session, ctx.cid), self._night_words(session, ctx)
            if task is None or gathered is None:
                return None, NOT_YOUR_WORDS.format(what=what)
            project = session.get_one(Project, task.project_id)
            # (the night's own question - no box of the project's; its model measured for
            # it, `_judge_model`'s `night`)
            on = app_settings(session).full_auto_judge
            conversation = session.get_one(Conversation, ctx.cid)
            asks = (
                self._judge_model(session, ctx, conversation, project, night=True) if on else None
            )
            picked = asks() if asks else None
        words, texts, leave = gathered
        theirs = [*texts["preferences"], *texts["rules"]]
        if not words:
            return None, NOT_YOUR_WORDS.format(what=what)
        if sum(map(len, words)) > judge.MOST_CHARS:
            return None, WORDS_TOO_LONG
        named = [judge.MENTIONS["push"], judge.MENTIONS["pr"]]
        if any(one.search(judge._plain(text)) for one in named for text in theirs):
            return None, NAMED_IN_RULES
        if not on:
            return None, JUDGE_OFF
        if asks is None:
            return None, JUDGE_NONE
        if picked is None:
            return None, JUDGE_NOT_ASKED
        way, word = await self._judge_reads(ctx, picked, words, leave, asked)
        if way is None:
            return way, word
        with self._factory() as session:
            now_said = self._night_words(session, ctx)
        if now_said is None:  # (the night is over meanwhile: the push is the user's)
            return None, NIGHT_OVER
        return (way, word) if now_said == gathered else (None, WORDS_MOVED)

    def _night_words(
        self: "AgentRunner", session: Session, ctx: Ctx
    ) -> tuple[list[str], dict[str, list[str]], list[str]] | None:
        """The user's own words a job's push is asked of (`_words_ask`), each masked, newest
        first; their preferences and the project's rules (`_users_words`: those hold a push back,
        never ask for one); and those of the words a yes may rest on. None where the chat is no
        job of a night that runs.
        Their words: the task's title and detail where they wrote it themselves (`created_by`
        "user": an agent's task is no word of theirs, nor one an agent's change_task reworded), and
        what they said in the turn they went away on (`AwayRun.run_id`, where the app's own page
        started it, and only where it still ran as the night began, or had ended at most
        `away_branch.WORDS_STILL_SAID` before: an older turn's "push it" was said of other work).
        Each is its own item, newest first, as the night's question says of them (a word sent later
        takes one back). That turn's words are read however it ended, but give no leave where it was
        stopped or failed (`NO_LEAVE`); the task, their own writing, always does. First of all,
        their word for tonight (`AwayRun.word`, written at Go away from the app's own page): newest,
        and always leave."""
        task, night = away.job_of(session, ctx.cid), away.night_of(session, ctx.cid)
        if task is None or night is None or night.started_at is None:
            return None
        project = session.get_one(Project, task.project_id)
        texts = self._users_words(session, night.conversation_id, project.rules)
        turn = session.get(Run, night.run_id)
        since = night.started_at - away_branch.WORDS_STILL_SAID
        # (one not ended - and not on record as over either - still ran as the night began)
        fresh = (
            turn is not None
            and turn.by_user
            and (turn.ended_at >= since if turn.ended_at else turn.status not in backlog.ENDED)
        )
        gives = turn is not None and turn.status not in NO_LEAVE
        timed = (
            [(at, one, gives) for at, one in said_in_turn(session, night.run_id)] if fresh else []
        )
        # shortcut: the task stands among the turn's words by when it was made - an edit since
        # does not move it, and one edited during the night is read as older than the night's
        # word; keep an edit's time on the task if tasks get edited after Go away
        # (words an agent changed since - change_task, `po["reworded"]` - are no word of theirs)
        if task.created_by == "user" and not (task.po or {}).get("reworded"):
            own = "\n\n".join(one for one in (task.title, task.detail) if one)
            timed.append((task.created_at, own, True))
        newest = sorted(timed, key=lambda one: one[0], reverse=True)
        # (the job's own secrets in the same pass as KOLONİ's: a quote of these words is shown)
        also = copy.every_secret() if (copy := self._copies.get(ctx.agent_id)) else ()
        ordered = [(raw.hidden(one, also), leave) for _at, one, leave in newest]
        if night.word:  # (written as they went: newest, and leave however the turn did)
            ordered.insert(0, (raw.hidden(night.word, also), True))
        return [one for one, _ in ordered], texts, [one for one, leave in ordered if leave]

    async def _judge_reads(
        self: "AgentRunner",
        ctx: Ctx,
        picked: tuple[Ctx, str | None],
        words: list[str],
        leave: list[str],
        asked: str,
    ) -> tuple[str | None, str]:
        """Ask the judge for `_words_ask`: the night's own question (`away_branch.night_prompt`)
        of the user's `words` alone, of a pull request first where the job asked for one, then of
        the push, each one request (`_judge_said`: the day's limits and usage). It names what is
        asked for only where its "yes" rests on words of theirs that give leave (`_night_leave`):
        a whole sentence, or a part of one found in them, given as the whole sentence it came
        from (`away_branch.night_says`). A yes found only in a stopped or failed turn's words is
        none (`STOPPED_TURN`)."""
        asking, mode = picked
        answered = stopped = False
        for what in ("pull_request", "push") if asked == "pull_request" else ("push",):
            prompt = away_branch.night_prompt(what, words)
            said = await self._judge_said(ctx, asking, mode, prompt)
            if said is None:
                break
            answered = True
            if quote := _night_leave(said, words, leave):
                return what, quote
            stopped = stopped or away_branch.night_says(said, words) is not None
        if stopped:
            return None, STOPPED_TURN
        if not answered:
            return None, JUDGE_NOT_ASKED
        return None, NOT_JUDGED.format(what=asked.replace("_", " "))

    async def _push_as_asked(
        self: "AgentRunner", ctx: Ctx, copy: copies.Copy, held: dict, row_id: str | None
    ) -> None:
        """As a job's turn ends whose Orchestrator asked for a push or a pull request
        (`_job_asks`), KOLONİ pushes the branch itself, by the path of the morning's Run
        (`_push_held`, with none of its notes seen, so any note asks the user). Only where its
        push row waits (the turn completed, the branch holds work), nothing holds it back
        (`_push_stopped`, looked at again right before it goes) and KOLONİ's judge finds the
        user's own words ask for it (`_words_ask`). Then the row is decided "run", says KOLONİ did
        it (`data["by"]`) and quotes the sentence the judge rested on. In every other case nothing
        goes up, the row waits as it does, and the job's chat says why."""
        asked, name = held.get("asked"), copy.branch or ""
        if not asked:
            return

        def not_pushed(why: str, waits: bool = True) -> None:
            said = NOT_PUSHED.format(branch=name, why=why) + (PUSH_WAITS if waits else "")
            self._koloni_line(ctx.cid, ctx.run_id, raw.hide(said, copy.every_secret()))

        if row_id is None:
            return not_pushed(NO_WORK, waits=False)
        why = self._push_stopped(held, row_id, name)
        way, word = (None, why) if why else await self._words_ask(ctx, asked)
        if way is None:
            return not_pushed(word)
        # (once more: the user came back, or switched the web off, while the words were read)
        if why := self._push_stopped(held, row_id, name):
            return not_pushed(why)
        with self._factory() as session:
            task = session.get_one(BacklogTask, session.get_one(Parked, row_id).task_id)
            night = session.get(AwayRun, task.away_run_id or "")
            agent = session.get_one(Agent, ctx.agent_id)
            root = session.get_one(Project, task.project_id).root_path
            words = (task.title, agent.name or agent.role_name, agent.report)
        try:
            what = {"root": root, "way": way, **_push_words(*words)}
            done = await self._push_held(copy, held, night, what, [])
        except (OSError, ValueError) as exc:
            done = {"state": "refused", "why": NOT_NOW.format(why=exc)}
        if done["state"] == "asks":
            return not_pushed(ASKS_FIRST.format(notes="; ".join(done["notes"])))
        refused = done["state"] == "refused"
        said = done["why"] if refused else parked.pushed_said(name, done)
        if not refused and way == "push":  # (said plainly: the row's line names one by the project)
            said += NO_REQUEST + (NO_REQUEST_ASKED if asked == "pull_request" else "")
        if not refused:  # (and the sentence of theirs it rested on, cut as the judge's quote is -
            # what nobody sees taken out first: bidi, zero-width and control characters)
            quote = masked(word, copy.every_secret())  # (one pass: overlaps leave nothing)
            cut = quote if len(quote) <= judge.QUOTE_CHARS else quote[: judge.QUOTE_CHARS - 1] + "…"
            said += JUDGE_READ.format(quote=cut)
        with self._factory() as session:
            row = session.get_one(Parked, row_id)
            row.result = said
            if not refused:  # (decided - and by KOLONİ: the page and the log never say "you")
                row.decision, row.decided_at = "run", now()
                row.data = {**row.data, "by": "koloni"}
            session.commit()
        self._pushed(ctx.agent_id, done)
        line = f"KOLONİ: {said}.{PUSH_WAITS}" if refused else PUSHED_AS_ASKED.format(said=said)
        self._koloni_line(ctx.cid, ctx.run_id, raw.hide(line, copy.every_secret()))

    def _push_stopped(self: "AgentRunner", held: dict, row_id: str, name: str) -> str | None:
        """Why a job's branch `name` is not pushed by itself whatever the user's words say, as
        things stand now: the night is over (a going-on turn after it, the user back meanwhile:
        the push is theirs), something else of the job waits for them (`parked.LAST`), its checks
        are not green, or the web tools are off on the Tools page (a push is asked at every level
        then, `_git_gate`). None: none of these."""
        with self._factory() as session:
            row = session.get_one(Parked, row_id)
            night = session.get(AwayRun, row.away_run_id)
            others = session.scalar(
                select(Parked.id)
                .where(Parked.task_id == row.task_id, Parked.decision.is_(None))
                .where(Parked.id != row_id)
                .limit(1)
            )
        if night is None or night.status != "running":
            return NIGHT_OVER
        if others:
            return OTHERS_FIRST
        if held.get("checks") != checks_now.GREEN:
            return CHECKS_NOT_GREEN.format(verdict=held.get("checks"))
        if web_off_reason(shlex.join(["git", "push", "origin", name]), self._off()):
            return WEB_OFF
        return None

    async def _origin_is(self: "AgentRunner", copy: copies.Copy) -> str:
        """What a note calls the project's origin, "GitHub" or "origin"
        (`away_branch.origin_name`), read off the event loop."""
        return await asyncio.to_thread(away_branch.origin_name, copy.project)

    async def push_away_branch(
        self: "AgentRunner", away_id: str, task_id: str, decision: str, seen: list[str]
    ) -> dict:
        """The user's Run (or Reject) of a job's push, from Waiting for you. The push is held to
        what was checked: its branch still there at the tip on record, nothing of it taken in, no
        secret KOLONİ knows in what goes up, and a second Run where git's config changed, the
        repository moved outside the branch, a place kept out was changed or the user's own work
        may go up (`notes`). Then ONE commit by KOLONİ is pushed to origin (`git.push_one`), and a
        pull request opened where the project's `finish_way` says so. Returns its result
        ("pushed", "pull_request", "rejected"; or "refused" with why, "asks" with notes: nothing
        pushed). It is kept on the branch's record, but for "asks" and for a refusal before the
        kept work is opened (taken in, decided or under way)."""
        with self._factory() as session:
            task = session.get(BacklogTask, task_id)
            cid = task.conversation_id if task is not None and task.away_run_id == away_id else None
            found = away_branch.record(session, cid) if cid else None
            if found is None:
                return {"state": "refused", "why": TAKEN}
            agent, held = found
            if decision == "reject":  # (whatever became of its work: the row is decided)
                return self._pushed(agent.id, {"state": "rejected"})
            merge = session.scalar(
                select(Merge).where(Merge.kept_in == (agent.copy or {}).get("tree")).limit(1)
            )
            if merge is None or not self._undecided(merge):
                return {"state": "refused", "why": TAKEN}
            if merge.id in self._deciding:
                return {"state": "refused", "why": UNDER_WAY}
            runtime = self.settings.runtime_root
            name = copies.named(runtime, merge.kept_in or "")
            place = copies.place(runtime, name)
            tree, recorded, part = _kept_as(session, agent.id, place)
            on_branch = _kept_branch(session, agent.id, place)
            project = session.get_one(Project, task.project_id)
            night = session.get(AwayRun, away_id)
            what = {"root": project.root_path, "way": project.finish_way}
            words = (task.title, agent.name or agent.role_name, agent.report)
            merge_id = merge.id
        if on_branch is None:
            return {"state": "refused", "why": TAKEN}
        what |= _push_words(*words)
        self._deciding.add(merge_id)
        try:
            copy = _as_branch(
                copies.kept(Path(what["root"]), runtime, name, tree, recorded, part), on_branch
            )
            done = await self._push_held(copy, held, night, what, seen)
        except (OSError, ValueError) as exc:
            done = {"state": "refused", "why": NOT_NOW.format(why=exc)}
        finally:
            self._deciding.discard(merge_id)
        return self._pushed(agent.id, done) if done["state"] not in ("asks",) else done

    async def _push_held(
        self: "AgentRunner",
        copy: copies.Copy,
        held: dict,
        night: AwayRun | None,
        what: dict,
        seen: list[str],
    ) -> dict:
        """Push a job's branch once its kept worktree is opened as the branch it is. "refused"
        where the branch is gone or off the tip on record, the project is on another branch than
        the one it goes into, origin does not answer what it holds (`away_branch.origin_checked`),
        what goes up holds a secret KOLONİ knows, or git refuses the push (`ON_ORIGIN` where it
        is rejected); "asks", with all of `_push_notes`'s notes, where any is not in `seen`
        (first, alone, where a push to origin goes elsewhere now). Else one commit is pushed
        (`git.push_one`), and a pull request opened where the project's way is one (`_push_pr`)."""
        look, name = await self._branch_look(copy), copy.branch or ""
        if look["tip"] is None:
            there = await asyncio.to_thread(branch_there, what["root"], name)
            why = NOT_NOW.format(why=look["note"]) if there else GONE.format(name=name)
            return {"state": "refused", "why": why}
        if look["tip"] != held.get("tip"):
            old, new = (held.get("tip") or "none")[:7], look["tip"][:7]
            return {"state": "refused", "why": MOVED_SINCE.format(name=name, old=old, new=new)}
        if look["into"] != held.get("into"):
            why = INTO_MOVED.format(now=look["into"], into=held.get("into"))
            return {"state": "refused", "why": why}
        state = await asyncio.to_thread(git_state, copy.project)
        if (there := _elsewhere(held, state)) and there[0] not in seen:
            return {"state": "asks", "notes": there}  # (named before origin is asked there)
        try:  # (origin's branches here are origin's, before what is unpushed is counted)
            await asyncio.to_thread(away_branch.origin_checked, copy.project)
        except git.Refused as exc:
            return {"state": "refused", "why": _nothing(exc)}
        notes = await self._push_notes(copy, look, held, night, state)
        if any(note not in seen for note in notes):
            return {"state": "asks", "notes": notes}
        try:
            sent = await self._sent(copy, look)
            files = [path for path, letter in look["files"].items() if letter != "D"]
            if secret := await asyncio.to_thread(
                git.holding, copy.project, sent, files, _secret_forms(copy)
            ):
                raise git.Refused(PUSH_SECRET.format(files=_few(secret)))
            sha = await asyncio.to_thread(
                git.push_one,
                copy.project,
                sent,
                name,
                look["into"] or "",
                (copy.start or ("", ""))[1],
                f"{what['title']}\n\nKoloni-Agent: {what['name']}",
                self.settings.runtime_root / "no-hooks",
                look["tip"],
                copy.snapshot_sha,
                under=copies.folders(self.settings.runtime_root),
            )
        except git.Refused as exc:
            said = str(exc)
            rejected = said.startswith("git push failed") and "[rejected]" in said
            return {
                "state": "refused",
                "why": ON_ORIGIN.format(name=name) if rejected else _nothing(said),
            }
        if what["way"] != "pull_request":
            return {"state": "pushed", "sha": sha}
        return await self._push_pr(copy, look, held, what, sha)

    async def _push_pr(
        self: "AgentRunner", copy: copies.Copy, look: dict, held: dict, what: dict, sha: str
    ) -> dict:
        """Open the pull request of a branch just pushed, where the project's way is one. Where
        it cannot be opened, the result stays "pushed", with why."""
        repo, off = await asyncio.to_thread(git.pr_ready, copy.project)
        body = PUSH_BODY.format(
            task=_fenced(what["title"]),
            name=_fenced(what["name"], inline=True),
            branch=copy.branch,
            files=_fenced(
                "\n".join(
                    f"{path} ({letter})" for path, letter in list(look["files"].items())[:200]
                )
            ),
            checks=held.get("checks") or checks_now.NOT_COMPLETE,
            notes=_fenced(what["notes"][:4000] or "(none)"),
        )
        body = raw.hide(body, copy.every_secret())  # (a file's name holding one, too)
        try:
            if repo is None:
                raise git.Refused(off or "no repository on GitHub")
            url = await asyncio.to_thread(
                git.open_pr,
                copy.project,
                repo,
                copy.branch or "",
                look["into"] or "",
                what["title"],
                body,
                self.settings.runtime_root / "no-hooks",
            )
        except git.Refused as exc:
            return {"state": "pushed", "sha": sha, "why": f"no pull request was opened: {exc}"}
        return {"state": "pull_request", "sha": sha, "url": url}

    async def _push_notes(
        self: "AgentRunner",
        copy: copies.Copy,
        look: dict,
        held: dict,
        night: AwayRun | None,
        state: dict,
    ) -> list[str]:
        """What a push asks a second Run for: the user's own work that may go up with it
        (`_pr_asks`, first: origin's branches were checked against origin), where a push goes now
        if not where it went as the job began, git's config or hooks changed since then, what
        moved outside its branch from the job's start to now (looked at again now, or that it
        cannot be told: `REFS_UNKNOWN`), a place kept out it changed, and a file on the branch
        named as a secret (`PUSH_NAMED`). `state`: `git_state`'s, now."""
        now = await asyncio.to_thread(away_branch.refs, copy.project)
        with self._factory() as session:
            ours = self._night_branches(session, night, copy)
        known = held.get("refs") and now
        moved = away_branch.moved(held["refs"], now, ours, ours) if known else [REFS_UNKNOWN]
        kept = [
            path for path in look["files"] if away.kept_out(night, path, root=str(copy.project))
        ]
        named = [
            path for path, one in look["files"].items() if one != "D" and secret_in_branch(path)
        ]
        return [
            *([asks] if (asks := await self._pr_asks(copy)) else []),
            *_elsewhere(held, state),
            *([PUSH_CONFIG] if state["config"] != held.get("config") else []),
            *([away_branch.HOOKS_MOVED] if state["hooks"] != held.get("hooks") else []),
            *dict.fromkeys([*(held.get("moved") or []), *moved]),
            *([PUSH_KEPT_OUT.format(files=_few(kept))] if kept else []),
            *([PUSH_NAMED.format(files=_few(named))] if named else []),
        ]

    def _pushed(self: "AgentRunner", agent_id: str, done: dict) -> dict:
        """A push's result on the branch's record (`Agent.copy["away"]["push"]`)."""
        with self._factory() as session:
            agent = session.get_one(Agent, agent_id)
            record = agent.copy or {}
            agent.copy = {
                **record,
                "away": {**record.get("away", {}), "push": {**done, "at": now().isoformat()}},
            }
            session.commit()
        return done
