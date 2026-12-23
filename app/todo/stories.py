"""To-do's goals and stories: a goal holds stories, a story holds tasks and bugs. A story's state
comes from its tasks; it is done only by the user's word.

(Never imports `app.todo.backlog`, which imports this.)"""

import os
import re
import unicodedata
from collections.abc import Collection, Sequence

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    BacklogTask,
    Goal,
    Run,
    Story,
    now,
)
from app.judge import injection
from app.llm import raw
from app.shell.commands import OutputMask, secret_values
from app.teams.team import quoted
from app.todo import topics

PRIORITIES = ("high", "normal", "low")
# A story's notebook (and a task's of no story, from before 0.2.0): short lines the user reads on
# the page. The Hive keeper's notes on a story it drafted go in (`backlog.add_tree`); what To-do's
# own turns wrote there before 0.2.0 stays. Each at most NOTE_MOST characters, at most
# NOTEBOOK_MOST of them (the newest kept).
NOTE_KINDS = ("decision", "file", "result", "question", "note")
NOTE_MOST, NOTEBOOK_MOST = 200, 20
FIRST_CUT = NOTE_MOST * 20  # (what of a note's words is read at all: `_first_cut`)
# What nobody sees, so a secret may be split with it unseen: what does not print (but
# blanks), and these - variation selectors, the grapheme joiner, Mongolian and Khmer marks, Hangul
# fillers, the blanks Python counts that nobody sees as one (U+001C-001F, U+0085, U+2028-9), and
# what prints as a blank: the braille blank, a null notehead, an object's replacement.
UNSEEN = frozenset(
    map(
        chr,
        [
            *range(0xFE00, 0xFE10),
            *range(0xE0100, 0xE01F0),
            0x034F,
            *range(0x180B, 0x180E),
            0x180F,
            0x16FE4,
            0x17B4,
            0x17B5,
            0x115F,
            0x1160,
            0x3164,
            0xFFA0,
            *range(0x1C, 0x20),
            0x85,
            0x2028,
            0x2029,
            0x2800,
            0x1D159,
            0xFFFC,
        ],
    )
)
# A word, as `_masked_line` hides one whole: what blanks part.
WORD = re.compile(r"\S+")
# What a story is: none of its tasks started; one at work (its own turn: a night's job, its Try
# again); one stuck; all of them done or waiting at "done?" for the user's word (the user is asked);
# closed by the user.
STORY_STATES = ("todo", "running", "stuck", "done?", "done")
# Said where a story's name is of what nobody sees alone (`name_key` ""): a story nobody sees
# on the page, nor can name.
NO_NAME = "a story needs a name you can see"
NO_GOAL_NAME = "a goal needs a name you can see"  # (a goal's too)


class Refused(ValueError):
    """What is wrong with an agent's call, said back to it (`backlog.Refused`)."""


# A turn's statuses once it is over, as `app.agent.TERMINAL` (which this module cannot import).
ENDED = ("completed", "failed", "cancelled", "interrupted")


def at_work(session: Session, task_ids: Collection[str]) -> set[str]:
    """Of `task_ids`, the tasks whose own turn (`Run.task_id`: a night's job, its Try again) is at
    work. What reads a task as worked on: doing is a label the Orchestrator sets, holding
    nothing."""
    working = select(Run.task_id).where(Run.task_id.in_(list(task_ids)), Run.status.not_in(ENDED))
    return {one for one in session.scalars(working) if one}


def story_state(story: Story, tasks: Sequence[BacklogTask], working: Collection[str]) -> str:
    """Its state from its tasks, proposals left out: closed, at work (a task of `working`, those
    whose own turn is: `at_work`), all done or at "done?" (the user's word waits), stuck, or to
    do."""
    if story.closed_at is not None:
        return "done"
    tasks = [task for task in tasks if task.status != "proposed"]
    if not tasks:
        return "todo"
    if any(task.id in working for task in tasks):
        return "running"
    if all(task.status in ("done", "review") for task in tasks):
        return "done?"
    if any(task.status == "blocked" for task in tasks):
        return "stuck"
    return "todo"


def goal_progress(states: Sequence[str]) -> tuple[int, int]:
    """How many of a goal's stories are done (closed by the user), of how many."""
    return sum(state == "done" for state in states), len(states)


def _its_projects(query):
    """`query` of task rows held to those of their story's project: a row of another project that
    names the story (its id on a row is no key) is none of its tasks."""
    return query.join(Story, Story.id == BacklogTask.story_id).where(
        BacklogTask.project_id == Story.project_id
    )


def tasks_of(session: Session, story_id: str) -> list[BacklogTask]:
    """A story's tasks as the To-do list orders them: by priority, then by their place."""
    rank = case({p: i for i, p in enumerate(PRIORITIES)}, value=BacklogTask.priority)
    query = select(BacklogTask).where(BacklogTask.story_id == story_id)
    return list(session.scalars(_its_projects(query).order_by(rank, BacklogTask.position)))


def _next_position(session: Session, model: type[Goal] | type[Story], project_id: str) -> int:
    """The place after the project's last goal (or story); 0 for its first."""
    last = session.scalar(select(func.max(model.position)).where(model.project_id == project_id))
    return 0 if last is None else last + 1


def add_goal(session: Session, project_id: str, title: str, created_by: str) -> Goal:
    """A new goal of the project, after its others; Refused where its name is of what nobody sees
    alone (`NO_GOAL_NAME`)."""
    if not name_key(title):
        raise Refused(NO_GOAL_NAME)
    goal = Goal(
        project_id=project_id,
        title=title,
        position=_next_position(session, Goal, project_id),
        created_by=created_by,
    )
    session.add(goal)
    session.flush()
    return goal


def add_story(
    session: Session, project_id: str, title: str, goal_id: str | None, created_by: str
) -> Story:
    """A new story of the project, after its others, under `goal_id` (None: no goal), with an empty
    notebook."""
    story = Story(
        project_id=project_id,
        goal_id=goal_id,
        title=title,
        position=_next_position(session, Story, project_id),
        notes=[],
        created_by=created_by,
    )
    session.add(story)
    session.flush()
    return story


def of_project(session: Session, model: type[Goal] | type[Story], project_id: str, id: str) -> bool:
    """Whether `id` is a goal (or a story) of this project: a link never crosses projects."""
    found = session.get(model, id)
    return found is not None and found.project_id == project_id


def shown(story: Story, tasks: Sequence[BacklogTask]) -> bool:
    """Whether To-do shows it: not one an agent opened that holds only its proposals yet."""
    return story.created_by != "agent" or any(task.status != "proposed" for task in tasks)


def renumber(session: Session, model: type[Goal] | type[Story], project_id: str, moved=None, to=0):
    """The project's goals (or stories) numbered 0, 1, ... in their order - `moved` put before
    the one that has the place `to` now (after them all if none has)."""
    others = [
        one
        for one in session.scalars(
            select(model).where(model.project_id == project_id).order_by(model.position)
        )
        if one is not moved
    ]
    if moved is not None:
        at = next((i for i, one in enumerate(others) if one.position >= to), len(others))
        others.insert(at, moved)
    for i, one in enumerate(others):
        one.position = i


STORY_FIELDS = ("id", "goal_id", "title", "position", "notes", "created_by", "closed_at")


def story_row(story: Story, tasks: Sequence[BacklogTask], working: Collection[str]) -> dict:
    """A story as `StoryOut`: with its state from these tasks of it (`story_state`)."""
    return {
        **{key: getattr(story, key) for key in STORY_FIELDS},
        "state": story_state(story, tasks, working),
    }


def goal_row(goal: Goal, states: Sequence[str]) -> dict:
    """A goal as `GoalOut`: with the count of its shown stories (`states`) and of those done."""
    done, all_ = goal_progress(states)
    return {
        **{key: getattr(goal, key) for key in ("id", "title", "position", "created_by")},
        "stories_done": done,
        "stories_all": all_,
    }


def tree(session: Session, project_id: str) -> dict:
    """The project's goals and stories in their order, as `TodoTreeOut`: its shown stories
    (`shown`), and the goals of the user's or over a shown story."""
    by_story: dict[str, list[BacklogTask]] = {}
    for task in session.scalars(
        select(BacklogTask).where(
            BacklogTask.project_id == project_id, BacklogTask.story_id.is_not(None)
        )
    ):
        by_story.setdefault(task.story_id or "", []).append(task)
    working = at_work(session, [task.id for tasks in by_story.values() for task in tasks])
    stories = [
        story_row(story, by_story.get(story.id, []), working)
        for story in session.scalars(
            select(Story).where(Story.project_id == project_id).order_by(Story.position)
        )
        if shown(story, by_story.get(story.id, []))
    ]
    goals = [
        goal_row(goal, states)
        for goal in session.scalars(
            select(Goal).where(Goal.project_id == project_id).order_by(Goal.position)
        )
        # (nor a goal an agent opened over such stories alone)
        if (states := [one["state"] for one in stories if one["goal_id"] == goal.id])
        or goal.created_by != "agent"
    ]
    return {"goals": goals, "stories": stories}


def told(session: Session, project_id: str) -> dict[str, dict]:
    """By story id, what a task's row says of its story (`BacklogTaskOut`): its title and goal's,
    and who opened each - "agent" for one an agent's proposal would make, the user's not yet."""
    goals = {
        goal.id: goal for goal in session.scalars(select(Goal).where(Goal.project_id == project_id))
    }
    out: dict[str, dict] = {}
    for story in session.scalars(select(Story).where(Story.project_id == project_id)):
        goal = goals.get(story.goal_id or "")
        out[story.id] = {
            "story_title": story.title,
            "story_by": story.created_by,
            "goal_title": goal.title if goal else None,
            "goal_by": goal.created_by if goal else None,
        }
    return out


def goal_states(session: Session, goal: Goal) -> list[str]:
    """The states of a goal's shown stories."""
    return [
        story_state(story, tasks, at_work(session, [task.id for task in tasks]))
        for story in session.scalars(select(Story).where(Story.goal_id == goal.id))
        if shown(story, tasks := tasks_of(session, story.id))
    ]


BLANK_LOOKING = frozenset("\u2800\u3164\uffa0\u115f\u1160")


def name_key(title: str) -> str:
    """A story's or a goal's name as two are told apart: whatever its case, and the Turkish İ and ı
    as an i (casefold, as `lower()`, makes İ an i with a dot of its own): LOGİN, LOGIN, login and
    logın are one name. In any Unicode form (NFKC: a decomposed é, a fullwidth letter), what nobody
    sees left out, its blanks one space, as the page shows them. "" for a name of what nobody sees
    alone: none (`NO_NAME`)."""
    # (what shows as a blank - a braille blank, a Hangul filler - is a blank, not left out)
    shown = "".join(" " if ch.isspace() or ch in BLANK_LOOKING else ch for ch in title)
    plain = "".join(ch for ch in unicodedata.normalize("NFKC", shown) if not _unseen(ch))
    dotted = " ".join(plain.split()).casefold().replace("ı", "i")
    return dotted.replace("i\N{COMBINING DOT ABOVE}", "i")


def taken(session: Session, project_id: str, title: str, but: str | None = None) -> Story | None:
    """The project's story - open or closed, any but `but` - of this title, whatever its case.
    A story's name is one in its project: an agent names a story by it (`story_named`), so two
    that differ only by case would leave which one it means to chance."""
    key = name_key(title)
    return next(
        (
            story
            for story in session.scalars(select(Story).where(Story.project_id == project_id))
            if story.id != but and name_key(story.title) == key
        ),
        None,
    )


def not_closable(session: Session, story: Story) -> int:
    """How many of a story's tasks (proposals left out) are not done: closed only at none."""
    return sum(task.status not in ("done", "proposed") for task in tasks_of(session, story.id))


def _the_one[T: (Goal, Story)](rows: Sequence[T], title: str, what: str) -> T | None:
    """Of `rows` in their order, the one of this name: of exactly this title, else the one whose
    name is this title's (`name_key`). Refused where several are and none is exactly it (two names
    an older store told apart, "Batch  Alpha" and "Batch Alpha"): which one is meant is the agent's
    to say, never the first's by chance."""
    if exact := [row for row in rows if row.title == title]:
        return exact[0]
    key = name_key(title)
    if len(near := [row for row in rows if name_key(row.title) == key]) > 1:
        names = ", ".join(quoted(row.title) for row in near)
        raise Refused(f"{len(near)} {what} match this name: {names} - give the exact one")
    return near[0] if near else None


def story_named(session: Session, project_id: str, title: str) -> Story | None:
    """The project's open story of this title, whatever its case (`_the_one`); None if none."""
    query = select(Story).where(Story.project_id == project_id, Story.closed_at.is_(None))
    return _the_one(list(session.scalars(query.order_by(Story.position))), title, "stories")


def story_of(session: Session, story_id: str | None, project_id: str | None) -> Story | None:
    """The story of this id where it is one of the project's; None else (a story's id on a
    task or a topic is no key: it may be gone, or another project's)."""
    story = session.get(Story, story_id) if story_id else None
    return story if story is not None and story.project_id == project_id else None


def open_story(session: Session, story_id: str | None, project_id: str) -> Story | None:
    """The story of this id where it is one of the project's, and not closed; None else (a
    story's id on a topic or a task is no key: it may be gone)."""
    story = story_of(session, story_id, project_id)
    return story if story is not None and story.closed_at is None else None


def adopt(session: Session, story_id: str | None, project_id: str) -> None:
    """A proposal's story added by the user's word: it, and its goal where an agent opened it,
    are the user's from then on - kept though its tasks go, as one the user made. A story of
    another project (its id on a task row is no key) is none."""
    story = story_of(session, story_id, project_id)
    if story is None:
        return
    story.created_by = "user"
    goal = session.get(Goal, story.goal_id) if story.goal_id else None
    if goal is not None:
        goal.created_by = "user"


def drop_if_empty(session: Session, story: Story) -> None:
    """A story an agent opened goes once none of its tasks is left (its proposals turned down),
    and its goal, where an agent's, once no story is left under it. The user's stay."""
    if story.created_by != "agent" or session.scalar(
        select(BacklogTask.id).where(BacklogTask.story_id == story.id).limit(1)
    ):
        return
    goal = session.get(Goal, story.goal_id) if story.goal_id else None
    session.delete(story)
    session.flush()
    renumber(session, Story, story.project_id)
    if (
        goal is not None
        and goal.created_by == "agent"
        and session.scalar(select(Story.id).where(Story.goal_id == goal.id).limit(1)) is None
    ):
        session.delete(goal)
        session.flush()
        renumber(session, Goal, goal.project_id)


def masked(text: str, pass_env: str | None) -> str:
    """With the secrets KOLONİ knows hidden, and what the project passes its commands
    (`Project.pass_env`) too, whatever their names."""
    passed = [
        os.environ[name.strip()]
        for name in (pass_env or "").split(",")
        if len(os.environ.get(name.strip(), "")) >= raw.MIN_SECRET
    ]
    return OutputMask([*secret_values(os.environ), *passed]).hide(text)  # (KOLONİ's too: one pass)


def _said(text: object, pass_env: str | None) -> str | None:
    """A note's words as the notebook keeps and gives them: on one line, masked, then cut to
    NOTE_MOST (a secret cut first would no longer be seen); None for none. Cut to NOTE_MOST * 20
    first (`_first_cut`)."""
    return _masked_line(str(text or ""), pass_env)[:NOTE_MOST] or None


def _orders(came: object, line: str) -> list[str]:
    """The rules of `injection.scan` (every rule) a note's words
    break - as they came, before `one_line` makes a zero-width or soft hyphen a space that splits a
    phrase, and as kept, where the cut ends a phrase. A mark, never a refusal (k-sozler)."""
    return sorted({*injection.scan(str(came or "")[:FIRST_CUT]), *injection.scan(line)})


def _unseen(ch: str) -> bool:
    """Whether nobody sees `ch`: one of `UNSEEN`, or a character that neither prints nor is a
    blank."""
    return ch in UNSEEN or not (ch.isprintable() or ch.isspace())


def _first_cut(text: str) -> str:
    """The text cut to FIRST_CUT (masking a long line costs more than its length: a 128 KB one took
    seconds), and, where it was longer, the word the cut falls in gone whole, with what nobody sees
    in it: a secret's head cut off there is no longer seen as one, and the padding one_line takes
    out would bring it into the note."""
    if len(text) <= FIRST_CUT:
        return text
    keep = FIRST_CUT
    while keep and (_unseen(text[keep - 1]) or not text[keep - 1].isspace()):
        keep -= 1
    return text[:keep]


def _beside_unseen(cut: str, word: re.Match) -> bool:
    """Whether a word of the text spaced (`_masked_line`) stood right next to what nobody sees."""
    return any(map(_unseen, cut[max(word.start() - 1, 0) : word.start()] + cut[word.end() :][:1]))


def _masked_line(text: str, pass_env: str | None) -> str:
    """The text (`_first_cut`) on one line, masked. Where what nobody sees (`_unseen`) is in it, a
    secret may be split by it into parts that are each no secret: the text is masked with each such
    character a plain space (`Bearer`, a private key's lines and `password:` are seen as ever), and
    a word next to one is hidden whole, so no part of a split secret is kept. An emoji family, or a
    Persian word, joined by one shows as `***` so.
    shortcut: a secret split by a blank anybody sees (a space, a line's end) or written with letters
    that only look like its own is not found - masking knows a secret's letters."""
    cut = _first_cut(text)
    if not any(map(_unseen, cut)):
        return masked(topics.one_line(cut), pass_env)
    spaced = "".join(" " if _unseen(ch) else ch for ch in cut)
    beside = {word[0] for word in WORD.finditer(spaced) if _beside_unseen(cut, word)}
    out = masked(topics.one_line(spaced), pass_env)
    # (a word another mask already cut into - `***` in it - may hold a split secret's half: whole)
    return WORD.sub(
        lambda word: raw.HIDDEN if word[0] in beside or raw.HIDDEN in word[0] else word[0], out
    )


def cut_note(text: object) -> str | None:
    """A note of the Hive keeper's draft as the page shows it: masked, then cut to NOTE_MOST (a
    secret cut first would no longer be seen); None for none. It is marked where it reads like
    orders as it is added (`add_notes`): the user may change it before then."""
    if not isinstance(text, str):
        return None
    return _masked_line(text, None).strip()[:NOTE_MOST] or None


def _notes(story: Story) -> list:
    """Its notebook's rows - none where what is stored is no list."""
    return story.notes if isinstance(story.notes, list) else []


def add_notes(
    story: Story,
    notes: Sequence[tuple[str, str]],
    by: str,
    pass_env: str | None = None,
) -> int:
    """`notes` ((kind, text)) put in a story's notebook by `by`: an unknown kind is a result; each
    as `_said` keeps it, an empty one left out, one that reads like orders kept with the rules it
    breaks (`injection`: `_orders`, shown with it); the newest NOTEBOOK_MOST kept. How many went
    in."""
    at = now().isoformat()
    added = []
    for kind, text in notes:
        if (said := _said(text, pass_env)) is None:
            continue
        kind = kind if kind in NOTE_KINDS else "result"
        orders = _orders(text, said)
        added.append(
            {
                "kind": kind,
                "text": said,
                "by": by,
                "at": at,
                **({"injection": orders} if orders else {}),
            }
        )
    if added:
        story.notes = [*_notes(story), *added][-NOTEBOOK_MOST:]  # (replaced whole)
    return len(added)
