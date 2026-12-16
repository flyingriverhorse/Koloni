"""An agent's work that waits for the Orchestrator's take_in (0.1.14), said as the measured texts
say it (`take_in_texts`): the facts under its report (`facts_line`), each later turn's list of
work still waiting (`waiting_line`), and why take_in leaves a piece on its card (`held_why`).
Plain data in, text out: the records are read where they are kept (`take_in_mixin`) - but for what a
take_in of a name nothing waits under is told (`nothing_in`)."""

import hashlib
import itertools
import os
import re
import unicodedata
from collections.abc import Collection
from pathlib import Path

from sqlalchemy import or_, select

from app import git
from app.agent.merge import _as_branch, _few, closed_gone
from app.agent.not_applied import MEANWHILE
from app.agent.take_in_texts import (
    CLICK_ONLY,
    FILES_MANY,
    FILES_ONE,
    IN_COPY,
    NO_FILE,
    NO_TEST_CHANGED,
    NONE_RAN,
    NOT_RUN_HERE,
    NOTHING_WAITS,
    ON_BRANCH,
    RED_SAID,
    STEER_WAITS,
    STOPPED_BEFORE_TESTS,
    STORED_WORD,
    TESTS_RAN,
    WAITING_HEAD,
    WAITING_LINE,
    WAITS_FACTS,
)
from app.agent.words import (
    AGENT_TERMINAL,
    CHECK_CUT_SHORT,
    SECRET_IN_COPY,
    SECRET_NOT_SHOWN,
    STOPPED_BY,
    TEAM_STOPPED,
)
from app.checked.proof_related import NO_OWN_TESTS
from app.db.models import Agent, Merge, Run
from app.git.merge import GIT_OWN
from app.judge import masking
from app.workspace import INSTRUCTION_FILES, _name, copies, secret_in_branch, standing_names

TAKEN_ALONE = ("ready", "merged")  # (a file KOLONİ takes in with nobody asked)
# What steers later agents and may go in on the user's own words (`steering`): an instruction file,
# a file under .github - never .claude, .git, .koloni, a secret or a lockfile.
STEERS = INSTRUCTION_FILES | {".github"}
SAID_MOST = 300  # characters of the user's words kept beside a take-in
TASK_MOST = 80  # characters of an agent's task its waiting line shows
NOTE_MOST = 160  # characters of KOLONİ's reason its tests did not run, in its facts
NAME_MOST = 120  # characters of a path KOLONİ's own sentence names to a model (`paths_said`)
STALE = "stale: its files changed since they ran"
# Beside its tests in the facts, where the user stopped the work's agent or its team (G38, live:
# the Orchestrator took the half-done branch in, in the same answer): a fact, not a lock.
BY_USER_FACT = "the user stopped it before it finished"
# take_in of a name no waiting card bears (G25, live: "WAITS: nothing named ... Nothing was taken
# in: tell the user it waits on its card" five times - no reason, and a card it named had been
# withdrawn as its agent went on): so, plainly, and what does wait, by the handle take_in wants.
NOTHING_NAMED = "WAITS: {why}, so nothing was taken in. {now}"
WENT_ON = (
    "{name}'s card was withdrawn when its agent went on with new work (message_agent): its work "
    "waits under a new handle - listed below once it waits"
)
STILL_AT_WORK = "{name} is still at work: its work waits once it is done."
WAITS_NOW = "What waits now, each by the name take_in wants: {handles}."
NONE_WAITS = "No work waits to be taken in now."
HELD_KEY = re.compile(r"#[0-9a-f]{32}")  # (a held path as its card keeps it: `held_key`)
# A finished branch's look (`_branch_ready`): nothing on it to merge, nothing in its worktree.
NOTHING_TO_MERGE = "nothing to merge"
# A branch with no start on record (none since starts were kept): kept on a card all the same.
NO_START = "its branch has no start on record: git cannot say what it would merge"
# A waiting branch's card whose worktree folder and branch were both deleted by hand: closed when
# it is next looked at (F3b-4b: `gone_whole`).
GONE_WHOLE = (
    "its worktree and its branch {branch} are gone (deleted by hand): nothing is left of it"
)


def from_ref(project: Path, tree: Path, record: dict) -> copies.Copy | None:
    """C18: a waiting branch's copy whose worktree folder is gone (deleted by hand), from its
    card's record alone (`waiting_branch`), while git still has its branch: its merge needs no
    worktree (`git.merge_branch`) and takes the branch only at the tip its card shows
    (`card_closed.MOVED`). None where the folder is there (unread: only to discard), or the branch
    is gone too."""
    if os.path.lexists(tree) or git.branch_tip(project, record["branch"])[0] is None:
        return None
    return _as_branch(copies.Copy(project, tree, {}, {}, {}, git=True), record)


def gone_whole(session, merge: Merge, project: Path) -> str | None:
    """F3b-4b: a waiting branch's card whose worktree folder AND branch are both gone - closed
    (`closed_gone`), so it stands in no take_in's way by name. Why; None for any other card.
    Nothing is deleted: nothing is left to delete."""
    name = (merge.branch or {}).get("name")
    if not ((merge.taken or {}).get("waits") and isinstance(name, str) and merge.kept_in):
        return None
    if os.path.lexists(merge.kept_in) or git.branch_tip(project, name) != (None, True):
        return None  # (its folder there, its branch there, or git did not say)
    closed_gone(merge, why := GONE_WHOLE.format(branch=name))
    return why


def counted(files: list[dict]) -> list[dict]:
    """The files that are the agent's change: not one git ignores, which is never kept."""
    return [one for one in files if one.get("note") != copies.IGNORED]


def files_said(files: list[dict]) -> str:
    n = len(counted(files))
    return FILES_ONE if n == 1 else FILES_MANY.format(n=n)


def place(branch: str | None) -> str:
    return ON_BRANCH.format(branch=branch) if branch else IN_COPY


def tests_of(check: dict | None) -> str:
    """The agent's own tests as KOLONİ ran them - never its own claim: "passed", "failed", "none"
    (it wrote none, or none ran - pytest's exit 5), "stale: ..." (the files changed since they ran)
    or "not run: <KOLONİ's reason>" (declined on its card, held by a judge, cut short, unread)."""
    if check is not None and (check.get("not_known") or check.get("note") == STOPPED_BEFORE_TESTS):
        return check.get("note") or STOPPED_BEFORE_TESTS  # (never "none": `take_in_mixin`)
    if check is None or check.get("ran_none") or not check.get("command"):
        return "none"
    if check.get("stale"):
        return STALE
    cut = check.get("note") == CHECK_CUT_SHORT  # (Stop or a restart as they ran: not run)
    if (state := check.get("state")) in ("passed", "failed") and not cut:
        return state
    note = _note(check)
    return note if note.startswith("not run") else f"not run: {note or 'it did not run'}"


def _note(check: dict) -> str:
    return masking.masked(" ".join((check.get("note") or "").split()))[:NOTE_MOST]


def said_as(tests: str) -> str:
    """A `tests_of` word as the facts say it, where that word says enough alone."""
    if tests in ("passed", "failed"):
        return TESTS_RAN.format(state=tests)
    return NO_TEST_CHANGED if tests == "none" else tests


def nothing_in(session, cid: str, name: tuple, at: tuple, handles: list[str]) -> str:
    """`nothing_named` from the records of chat `cid`: `name` (as named, casefolded, its handle or
    None) - its handle's card withdrawn as its agent went on (a go-on's: no files, no folder,
    `_waiting_back`) - and the agents of that name at work in `at` (the turn's chain, the chat's
    agents past their answer)."""
    named, key, handle = name
    olds = select(Merge).join(Run, Run.id == Merge.run_id).where(Run.conversation_id == cid)
    went = handle is not None and any(
        old.status == "discarded" and not (old.files or old.kept_in)
        for old in session.scalars(olds.where(Merge.id.startswith(handle)))
        if (old.taken or {}).get("waits")
    )
    busy = session.scalars(
        select(Agent.name).where(
            or_(Agent.run_id.in_(at[0]), Agent.id.in_(at[1])),
            Agent.depth > 0,
            Agent.status.not_in(AGENT_TERMINAL),
        )
    )
    busy = [one for one in dict.fromkeys(busy) if one.casefold() == key]
    return nothing_named(named, went, busy, handles)


def nothing_named(named: str, went: bool, busy: list[str], handles: list[str]) -> str:
    """`NOTHING_NAMED`: `named`'s card was withdrawn as its agent went on (`went`), or none bears
    it; the agents of that name still at work (`busy`); the `handles` of what waits."""
    why = (WENT_ON if went else NOTHING_WAITS).format(name=named)
    now = [STILL_AT_WORK.format(name=one) for one in busy]
    now.append(WAITS_NOW.format(handles=", ".join(handles)) if handles else NONE_WAITS)
    return NOTHING_NAMED.format(why=why, now=" ".join(now))


def users_mark(check: dict | None, finished: bool, why: tuple) -> dict | None:
    """A stopped branch's check, marked `by_user` where `why` - its agent's own stop, its halt's -
    says the user stopped it or its team (its own Stop, its team's, Stop everything), never KOLONİ,
    the Orchestrator or a limit: its facts say so beside its tests (`tests_said`), on its card."""
    users = STOPPED_BY.format(who="the user")
    if check is not None and not finished and (why[0] == users or why[1] in (users, TEAM_STOPPED)):
        check["by_user"] = True
    return check


def tests_said(check: dict | None) -> str:
    """`_tests_said`, and `BY_USER_FACT` after it where the card's check says the user stopped its
    agent, or its team (`by_user`, `users_mark`)."""
    said = _tests_said(check)
    return f"{said}; {BY_USER_FACT}" if check and check.get("by_user") else said


def _tests_said(check: dict | None) -> str:
    """`tests_of` in the facts' words (`WAITS_FACTS`, `WAITING_LINE`): its "none" split into what
    KOLONİ did - the agent changed no test file, its changed tests ran none, or KOLONİ did not run
    them and why (no test command of their part, one that cannot be narrowed: `_own_check`)."""
    said = tests_of(check)
    if said != "none" or check is None:
        return said_as(said)
    if check.get("ran_none"):
        return NONE_RAN
    why = _note(check)
    if not why or why == NO_OWN_TESTS:
        return NO_TEST_CHANGED
    return NOT_RUN_HERE.format(why=why.replace(" - not run", ""))


def paths_said(paths: list[str]) -> str:
    """Paths as a model is told them in KOLONİ's own sentence: each on one line, masked, no
    control character, cut at `NAME_MOST` - the first of them (`_few`)."""
    shown = []
    for path in paths:
        one = "".join(ch for ch in masking.masked(" ".join(path.split())) if ch.isprintable())
        shown.append(one if len(one) <= NAME_MOST else one[: NAME_MOST - 1] + "…")
    return _few(shown)


def path_key(path: str) -> str:
    """A path as git names it, compared: `\\` as `/`, no `./`, NFC, casefolded, each part without
    the dots and spaces Windows drops at its end (`cfg.txt.` is `cfg.txt` there) - one held back
    is held under every spelling of it."""
    named = unicodedata.normalize("NFC", path.replace("\\", "/"))
    while named.startswith("./"):
        named = named[2:]
    return "/".join(part.rstrip(" .") or part for part in named.split("/")).casefold()


def held_key(path: str) -> str:
    """A path held back, as its card keeps it: a hash of its `path_key` - a name may hold a
    secret's value, which no row keeps. One that is a key already is itself."""
    if HELD_KEY.fullmatch(path):
        return path
    return "#" + hashlib.sha256(path_key(path).encode("utf-8", "surrogatepass")).hexdigest()[:32]


def held_name(path: str, held) -> bool:
    """Whether `path` is one of `held` (paths, or their `held_key`s), however either is spelt."""
    return held_key(path) in {held_key(one) for one in held}


def clashes_of(files: list[dict]) -> str:
    """The files the project changed too where the two clash; "none"."""
    clash = [one["path"] for one in files if one["state"] == "conflict"]
    return paths_said(clash) if clash else "none"


def facts_line(
    name: str,
    files: list[dict],
    branch: str | None,
    check: dict | None,
    may: str,
    clash: list[str] | None = None,
):
    """`WAITS_FACTS`: under the agent's report, where its work waits. `clash`: of a branch, the
    files git does not put together with the project's."""
    return WAITS_FACTS.format(
        name=name,
        files=files_said(files),
        place=place(branch),
        tests=tests_said(check),
        clashes=paths_said(clash) if clash else clashes_of(files),
        may=may,
    )


def waiting_line(
    name: str,
    task: str | None,
    files: list[dict],
    branch: str | None,
    check: dict | None,
    may: str,
    clash: list[str] | None = None,
) -> str:
    """`WAITING_LINE`: a piece of an earlier turn, in the list each turn's instructions hold
    (`clash`: as `facts_line`'s)."""
    first = masking.masked(" ".join((task or "").split()))
    task = first if len(first) <= TASK_MOST else first[: TASK_MOST - 1] + "…"
    return WAITING_LINE.format(
        name=name,
        task=task or "its task",
        files=files_said(files),
        place=place(branch),
        tests=tests_said(check),
        clashes=paths_said(clash) if clash else clashes_of(files),
        may=may,
    )


def waiting_block(lines: list[str]) -> str:
    return "\n".join([WAITING_HEAD, *lines]) if lines else ""


def held_why(files: list[dict], but: Collection[str] = ()) -> str | None:
    """Why take_in leaves a piece on its card, all of it: a file KOLONİ would not take with nobody
    asked - a clash with the project's own change, one refused (a secret, a path through a link),
    left out, a steering file or a lockfile (its card's note) - each reason once with its files, a
    secret's file by none; a stored "on the user's word" said as their click (`CLICK_ONLY`). None
    where every file goes in by itself. `but`: paths left out - an instruction file the user's
    message asked for (`steering`).
    shortcut: stricter than `_taken_now` - an instruction file alone, which Full auto takes in by
    itself, waits here too unless take_in quotes the user's words for it (`steering`)."""
    by: dict[str, list[str]] = {}
    hidden = 0
    for one in counted(files):
        if one["state"] == "applied" or one["state"] in TAKEN_ALONE and not one.get("note"):
            continue
        if one["path"] in but:
            continue
        if one.get("note") == SECRET_IN_COPY:
            hidden += 1
            continue
        why = one.get("note") or (MEANWHILE if one["state"] == "conflict" else one["state"])
        by.setdefault(why.replace(STORED_WORD, CLICK_ONLY), []).append(one["path"])
    told = [f"{paths_said(paths)}: {why}" for why, paths in by.items()]
    told += [SECRET_NOT_SHOWN] if hidden else []
    return "; ".join(told) or None


def steering(files: list[dict], project: str | Path | None) -> list[str]:
    """The paths of a piece's files that steer later agents only as an instruction file or a file
    under `.github` does (`STEERS`; the owner, 15 Dec 2026): what the user's own message may
    have asked for, so take_in may put it in on their words. Decided from each path and where it
    leads in the project now - never from its card's note, which old cards word otherwise: every
    standing name in it one of `STEERS`, no `..`, no link on the way (a link may lead to
    `.git/hooks`). A file in a clash, refused or left out is not one: it stays a hold. Blocking."""
    return [
        one["path"]
        for one in counted(files)
        if one["state"] in TAKEN_ALONE
        and project is not None
        and _steers(Path(project), one["path"])
    ]


def clause_of(
    tests: str, files: list[dict], project: str | Path | None, why: str | None, state: dict
) -> str:
    """A piece's facts' clause (`take_in_gates.clause`): its instruction files said (`steering`)
    where they are its only hold; beside another - or what a branch's merge never takes unasked,
    its `special` (git's own reading of the tree, a link, a submodule) - the card is the user's
    (that hold, as why), as take_in then says. Blocking: a few paths followed in the project."""
    from app.agent.take_in_gates import clause

    steer, others = steer_holds(files, project)
    special = state.get("special") or []
    others = (others if steer else None) or (paths_said(special) if special else None)
    return clause(tests, others or why, None if others or not steer else paths_said(steer))


def steer_holds(files: list[dict], project: str | Path | None) -> tuple[list[str], str | None]:
    """`steering`'s paths, and what else holds the piece on its card (`held_why` of the rest)."""
    steer = steering(files, project)
    return steer, held_why(files, but=steer)


def steer_why(steer: list[str]) -> str:
    """take_in's WAITS for instruction files no words of the user's were quoted for."""
    return STEER_WAITS.format(files=paths_said(steer))


def unheld(
    files: dict[str, dict], steer: list[str] | None, project: str | Path | None
) -> dict[str, dict]:
    """A waiting branch's files as its merge on the user's quoted words sees them: the instruction
    files those words opened (`steer`) wait no more - only where they still are ones, as the branch
    holds them now (`steering`). A new mapping: `files` stay as they are, what a refused merge's
    card shows again. Blocking."""
    opened = set(steer or ()) & set(steering(list(files.values()), project))
    return {path: {**one, "note": None} if path in opened else one for path, one in files.items()}


def steers_named(path: str) -> bool:
    """`steering`'s look at a path's own words: the file itself an instruction file, or under
    `.github` - each standing name in it one of `STEERS`, an instruction file's name only as its
    last part -, no `..`, no secret's name (`secret_in_branch`: a plain copy never held a new
    file by it), none git reads the tree by (`GIT_OWN`: the merge's `special`), not under
    `.github/hooks` (`scripts/measure_take_in.py` says its facts by this alone)."""
    parts = re.split(r"[\\/]", path)
    names = [_name(part) for part in parts]
    standing = standing_names(parts)
    # shortcut: .github/hooks is click-only until measured whether a CLI KOLONİ starts runs hooks
    # from it; open it then
    hooks = (".github", "hooks") in itertools.pairwise(names)
    return (
        bool(standing)
        and set(standing) <= STEERS
        and not INSTRUCTION_FILES & set(names[:-1])
        and ".." not in parts
        and not hooks
        and not secret_in_branch(path)
        and names[-1] not in GIT_OWN
    )


def _steers(project: Path, path: str) -> bool:
    parts = re.split(r"[\\/]", path)
    if not steers_named(path):
        return False
    try:
        led = os.path.normcase(str((project / path).resolve()))
        return led == os.path.normcase(str(project.resolve().joinpath(*parts)))
    except (OSError, ValueError, RuntimeError):
        return False


def said_kept(said: str | None) -> str | None:
    """The user's words take_in relied on, as kept: masked, on one line, cut - model text. None
    where nothing of it can be read (blank, or only marks no font draws: a zero-width space)."""
    if not said or not any(unicodedata.category(ch)[0] in "LNPS" for ch in said):
        return None
    line = masking.masked(" ".join(said.split()))
    return line if len(line) <= SAID_MOST else line[: SAID_MOST - 1] + "…"


def red_said(taken: dict) -> str:
    """The fact a take-in on the Orchestrator's reason went in although (`Merge.taken`'s "tests"
    and "moved"), in its own words (`RED_SAID`): its answer, Decided for you, the next agent."""
    said = RED_SAID.get(str(taken.get("tests")), RED_SAID["not_run"])
    return said.format(moved=taken.get("moved") or NO_FILE)


def _unsaved_names(tree: Path) -> list[str]:
    """What a worktree holds that is not committed, by name (`git status`, no filter run): a
    file changed, or new. ["?"] where git does not say: it counts as holding."""
    try:
        exe, _folder = git.repository(tree)
        code, out, _said = git._in(
            tree,
            exe,
            *git.UNASKED,
            "status",
            "--porcelain=v1",
            "-z",
            "--untracked-files=all",
            "--no-renames",
            seconds=git.SHORT_SECONDS,
            **git.UNASKED_ENV,
            **git._no_filters(tree, exe, git.SHORT_SECONDS),
        )
    except (git.Refused, OSError):
        return ["?"]
    if code != 0:
        return ["?"]
    found = out.decode("utf-8", "surrogateescape").split("\0")
    return sorted(entry[3:] for entry in found if len(entry) > 3)


def unsaved_work(copy: copies.Copy) -> str | None:
    """`git.unsaved` of a branch's worktree, KOLONİ's own links in it (`Copy.links`: the project's
    `.venv`, `node_modules`) not counted: git on POSIX sees a link as a file, which a folder's
    pattern (`.venv/`) does not ignore - no work of an agent's. None only where git lists names and
    every one is such a link, still a link on disk (a file an agent put in its place is work); an
    answer with no list (a merge under way, git did not say) stands. For a thread.
    shortcut: where something else is unsaved too, git's count names the links with it."""
    said = git.unsaved(copy.root)
    if said is None or not copy.links:
        return said
    names = _unsaved_names(copy.root)
    own = {path for path in copy.links if copies._is_link(copy.root / path)}
    counted = said.split(" ", 1)[0] == str(len(names))  # (git's count of these very names)
    return None if counted and names and set(names) <= own else said
