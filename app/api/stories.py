"""To-do's goals and stories, for the user: read them, add, change and
delete them. Every change here is the user's own, from the app's own page
(`require_own_origin`): an agent's command against the app's address writes none. Reading is
open. A link never crosses projects; deleting a goal or a story keeps what was under it."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.agent import announce
from app.api.deps import get_session, require_own_origin
from app.db.models import (
    Agent,
    BacklogTask,
    Conversation,
    Goal,
    Message,
    Project,
    Run,
    Story,
    now,
)
from app.shapes.schemas import (
    GoalIn,
    GoalOut,
    GoalPatch,
    StoryIn,
    StoryOut,
    StoryPatch,
    TodoTreeOut,
)
from app.shapes.serialize import message_out
from app.teams.team import quoted
from app.todo import backlog, stories

router = APIRouter(prefix="/api", tags=["backlog"])
OWN = [Depends(require_own_origin)]
OTHER_GOAL = "a story's goal is one of its project"
TAKEN = "the project has a story of this name already: “{title}”"


def _project(session: Session, project_id: str) -> Project:
    """The project row, or 404."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


def _goal(session: Session, goal_id: str) -> Goal:
    """The goal row, or 404."""
    goal = session.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(404, "goal not found")
    return goal


def _story(session: Session, story_id: str) -> Story:
    """The story row, or 404."""
    story = session.get(Story, story_id)
    if story is None:
        raise HTTPException(404, "story not found")
    return story


def _told(request: Request, project_id: str) -> None:
    """Tell the project's page that its To-do list changed."""
    announce(
        request.app.state.session_factory, request.app.state.bus, project_id, "backlog.changed"
    )


def _title(title: str) -> str:
    """A title, trimmed; 422 where it is empty."""
    if not (title := title.strip()):
        raise HTTPException(422, "a title is needed")
    return title


def _seen_title(title: str, no_name: str = stories.NO_NAME) -> str:
    """A story's or a goal's title, trimmed; 422 (`no_name`) where it is empty or made only of
    characters nobody sees."""
    if not stories.name_key(title := _title(title)):
        raise HTTPException(422, no_name)
    return title


def _story_out(session: Session, story: Story) -> dict:
    """A story as the page is told of it, with its tasks."""
    tasks = stories.tasks_of(session, story.id)
    return stories.story_row(story, tasks, stories.at_work(session, [task.id for task in tasks]))


@router.get("/projects/{project_id}/stories", response_model=TodoTreeOut)
async def read_tree(project_id: str, session: Session = Depends(get_session)):
    """The project's goals, stories and tasks as a tree."""
    return stories.tree(session, _project(session, project_id).id)


@router.post(
    "/projects/{project_id}/goals", response_model=GoalOut, status_code=201, dependencies=OWN
)
async def add_goal(
    project_id: str, body: GoalIn, request: Request, session: Session = Depends(get_session)
):
    """Add a goal of the user's own; 422 for a title nobody can see."""
    title = _seen_title(body.title, stories.NO_GOAL_NAME)
    goal = stories.add_goal(session, _project(session, project_id).id, title, "user")
    session.commit()
    _told(request, project_id)
    return stories.goal_row(goal, [])


@router.patch("/goals/{goal_id}", response_model=GoalOut, dependencies=OWN)
async def change_goal(
    goal_id: str, body: GoalPatch, request: Request, session: Session = Depends(get_session)
):
    """Rename a goal or move it to a position."""
    goal = _goal(session, goal_id)
    if body.title is not None:
        goal.title = _seen_title(body.title, stories.NO_GOAL_NAME)
    if body.position is not None:
        stories.renumber(session, Goal, goal.project_id, goal, body.position)
    session.commit()
    _told(request, goal.project_id)
    return stories.goal_row(goal, stories.goal_states(session, goal))


@router.delete("/goals/{goal_id}", status_code=204, dependencies=OWN)
async def delete_goal(goal_id: str, request: Request, session: Session = Depends(get_session)):
    """Delete a goal; its stories stay, with no goal."""
    goal = _goal(session, goal_id)
    session.execute(update(Story).where(Story.goal_id == goal.id).values(goal_id=None))
    session.delete(goal)
    session.flush()
    stories.renumber(session, Goal, goal.project_id)
    session.commit()
    _told(request, goal.project_id)
    return Response(status_code=204)


@router.post(
    "/projects/{project_id}/stories", response_model=StoryOut, status_code=201, dependencies=OWN
)
async def add_story(
    project_id: str, body: StoryIn, request: Request, session: Session = Depends(get_session)
):
    """Add a story of the user's own, in a goal of the project or none; 422 for an empty title, a
    title the project's stories have already, or another project's goal."""
    project = _project(session, project_id)
    if body.goal_id is not None and not stories.of_project(session, Goal, project.id, body.goal_id):
        raise HTTPException(422, OTHER_GOAL)
    title = _seen_title(body.title)
    if found := stories.taken(session, project.id, title):
        raise HTTPException(422, TAKEN.format(title=found.title))
    story = stories.add_story(session, project.id, title, body.goal_id, "user")
    session.commit()
    _told(request, project_id)
    return _story_out(session, story)


@router.patch("/stories/{story_id}", response_model=StoryOut, dependencies=OWN)
async def change_story(
    story_id: str, body: StoryPatch, request: Request, session: Session = Depends(get_session)
):
    """Change a story: its title, goal (null takes it out of its goal), position, or close and
    reopen it. 422 for a title nobody can see or one another story of the project has, or
    another project's goal. A story is closed only once each of its tasks is done (409); where
    its work waits on a git branch, closing it starts a turn in that branch's chat that merges
    the branch or opens a pull request (409 while that chat is at work), and the story is done
    once that went in."""
    story = _story(session, story_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("title") is not None:
        title = _seen_title(changes["title"])
        if found := stories.taken(session, story.project_id, title, but=story.id):
            raise HTTPException(422, TAKEN.format(title=found.title))
        story.title = title
    if "goal_id" in changes:  # (null takes it out of its goal)
        goal_id = changes["goal_id"]
        if goal_id is not None and not stories.of_project(session, Goal, story.project_id, goal_id):
            raise HTTPException(422, OTHER_GOAL)
        story.goal_id = goal_id
    if (
        changes.get("closed")
        and story.closed_at is None
        and (left := stories.not_closable(session, story))
    ):
        raise HTTPException(
            409, f"a story is closed once each of its tasks is done: {left} of them are not"
        )
    if changes.get("closed") and story.closed_at is None:
        if not _close(request, session, story):  # (no branch waits: done at once)
            story.closed_at = now()
    elif changes.get("closed") is not None:
        story.closed_at = (story.closed_at or now()) if changes["closed"] else None
    if changes.get("position") is not None:
        stories.renumber(session, Story, story.project_id, story, changes["position"])
    session.commit()
    _told(request, story.project_id)
    return _story_out(session, story)


CLOSE_STORY = "Close the story {title}"
CHAT_AT_WORK = "its chat is at work: close the story once that turn is over"
BRANCH_STAYS = "The story {title} was deleted; its work stays on its branch {branch} in git."


def branch_of(session: Session, story_id: str) -> tuple[Run, str] | None:
    """The turn of the story's that last left its work on a git branch, and that branch's name
    (`stories.branch_lead`); None where none waits."""
    lead = stories.branch_lead(session, story_id)
    agent = session.get(Agent, lead) if lead else None
    run = session.get(Run, agent.run_id) if agent else None
    held = (agent.copy or {}) if agent else {}
    branch = held.get("on_branch") or held.get("left_on")
    return (run, branch) if run is not None and branch else None


def _close(request: Request, session: Session, story: Story) -> bool:
    """Close the story, where its work waits on its git branch (`stories.branch_lead`): a turn of
    the chat its last task ran in, in that topic, that runs no model - KOLONİ checks the branch and
    merges it, or opens a pull request (the project's `finish_way`); the story is done once it
    went in, and where the check did not pass its last task is stuck with why
    (`AgentRunner._close_story`). Whether such a turn started; 409 while that chat is at work."""
    found = branch_of(session, story.id)
    run = found[0] if found else None
    chat = session.get(Conversation, run.conversation_id) if run else None
    if run is None or chat is None:  # (a chat holding a story's branch is not deleted)
        return False
    if session.scalar(
        select(Run.id)
        .where(Run.conversation_id == chat.id, Run.status.not_in(backlog.ENDED))
        .limit(1)
    ):
        raise HTTPException(409, CHAT_AT_WORK)
    runner = request.app.state.runner
    backlog.say(
        session,
        chat,
        CLOSE_STORY.format(title=quoted(story.title)),
        request.app.state.bus,
        lambda run_id: runner.close_story(run_id, story.id),
        topic_id=run.topic_id,
    )
    return True


@router.delete("/stories/{story_id}", status_code=204, dependencies=OWN)
async def delete_story(story_id: str, request: Request, session: Session = Depends(get_session)):
    """Delete a story; its tasks stay, with no story. Its git branch is not deleted with it: the
    chat it is in is told, for git to merge or drop."""
    story = _story(session, story_id)
    # (Its branch is not deleted with it: said in the chat it is in, for git to merge or drop.)
    if (found := branch_of(session, story.id)) is not None:
        run, branch = found
        said = Message(
            conversation_id=run.conversation_id,
            run_id=run.id,
            role="koloni",
            content=BRANCH_STAYS.format(title=quoted(story.title), branch=branch),
        )
        session.add(said)
        session.flush()
    session.execute(
        update(BacklogTask).where(BacklogTask.story_id == story.id).values(story_id=None)
    )
    session.delete(story)
    session.flush()
    stories.renumber(session, Story, story.project_id)
    session.commit()
    if found is not None:  # (once committed: the event is written by a session of its own)
        request.app.state.bus.emit(said.conversation_id, None, "message.created", message_out(said))  # pyrefly: ignore[unbound-name]  # (set when found)
    _told(request, story.project_id)
    return Response(status_code=204)
