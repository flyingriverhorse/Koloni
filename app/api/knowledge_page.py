"""A project's Sources page - its knowledge (and every project's), which roles use it
and how (a role's Knowledge tab), Learn, a question asked of it, the pages it read and copying a
guide. How it is learned is `app.knowledge`'s; `app.api.roles` reads and learns an expert's by
these. Every change is the user's, from the app's own page (`require_own_origin`): what KOLONİ
fetches for a knowledge, and what a learning or an answer spends, is the user's to start."""

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import ValidationError
from sqlalchemy import literal_column, or_, select
from sqlalchemy.orm import Session

from app import memory as kept
from app.api.deps import Seen, check_seen, get_session, require_own_origin
from app.api.usage import over_limit, over_month
from app.config import is_local
from app.db.models import Flag, Project, ProjectKnowledge, Provider, Role
from app.db.settings_models import app_settings
from app.llm.model_client import ModelUnavailable
from app.llm.providers import (
    CLI_KINDS,
    DASHED,
    NotListed,
    allowed,
    ask_own,
    dashed,
    mode_of,
    resolved,
)
from app.memory import code_map, kept_pages, knowledge, knows
from app.shapes.schemas import (
    Knowledge,
    KnowledgeCopyIn,
    KnowledgeOut,
    KnowledgeStateOut,
    KnowledgeUser,
    KnowsIn,
    Learned,
    LearnIn,
    RoleOut,
    TreeLimits,
    TryIn,
    TryOut,
)
from app.shapes.schemas_memory import KnowledgePageOut, KnowledgePageText
from app.teams import roles
from app.teams.team import would_run
from app.workspace import koloni
from app.workspace.views import Refused

router = APIRouter(prefix="/api", tags=["knowledge"])
OWN = [Depends(require_own_origin)]

# The learnings at work, held on to until they end.
_learnings: set[asyncio.Task] = set()


def project_of(session: Session, project_id: str) -> Project:
    """The project row, or 404."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


def row_in(session: Session, knowledge_id: str, project_id: str) -> ProjectKnowledge:
    """The knowledge, where it is seen from this project: its own or every project's."""
    row = session.get(ProjectKnowledge, knowledge_id)
    if row is None or row.project_id not in (None, project_id):
        raise HTTPException(404, "knowledge not found")
    return row


def users(
    session: Session, row: ProjectKnowledge, *, all_chats: bool = False
) -> list[tuple[Role, str]]:
    """The roles that use it, and how, by their names."""
    query = select(Role).order_by(Role.name)
    if not all_chats:
        query = query.where(Role.chat_id.is_(None))
    return [
        (role, one["mode"])
        for role in session.scalars(query)
        for one in role.knows or []
        if one["knowledge_id"] == row.id
    ]


def state(root: str, known: dict) -> KnowledgeStateOut:
    """The knowledge's state in the project at `root`: whether it is learning, stale or failed, what
    it learned, its guide and folder, and any version warning and requests."""
    # First: a learning that ended between its files' read and this would read "over, nothing
    # learned" (the page polls in one thread while the learning ends in another).
    learning = knowledge.learning(root, known)
    raw = knowledge.learned(root, known)
    try:
        record = Learned.model_validate(raw or {})
    except ValidationError:  # (none, or one written by hand that is not its shape)
        record = None
    return KnowledgeStateOut(
        learning=learning,
        stale=knowledge.stale(root, known, raw),
        failed=knowledge.failed(root, known),
        learned=record,
        guide=knowledge.guide(root, known),
        folder=f"{koloni.FOLDER}/{knowledge.folder_of(known)}/",
        version_warning=knowledge.version_warning(raw),
        requests=knowledge.requests(raw),
    )


def priced(session: Session, row: ProjectKnowledge, root: str) -> KnowledgeStateOut:
    """Its state, with what its next learning that adds to the guide costs at most - priced as
    `learn` prices it, without asking the model (a provider's default by its name). It also says
    what Try it answers on, before the user asks, as `learner` finds it.
    shortcut: learn's and copy's answers carry no estimate - the page reads it again a second
    later; price them there too if the gap shows."""
    known = knows.knowledge_of(row)
    found = state(root, known)
    if knowledge.is_code(known):  # (answered from the scan: no model)
        return found
    try:
        provider, model = learner(session, row)
    except HTTPException as exc:
        found.answers_refused = str(exc.detail)  # pyrefly: ignore[unnecessary-type-conversion]  # (a detail: any JSON)
        return found
    found.answers_on = f"{provider.name} · {model or 'its own default model'}"
    found.per_token = (
        provider.kind not in CLI_KINDS and not is_local(provider.base_url) and not provider.plan
    )
    if knowledge.is_notes(known):
        return found
    model = model or provider.default_model
    price = knowledge.price_of(session, provider, model) if model else None
    found.estimate = knowledge.estimate(known, knowledge.learned(root, known), price)
    return found


def out(session: Session, row: ProjectKnowledge, root: str) -> KnowledgeOut:
    """A knowledge as the page shows it: its sources, the roles that use it and its state."""
    known = knows.knowledge_of(row)
    return KnowledgeOut(
        id=row.id,
        project_id=row.project_id,
        knowledge=Knowledge.model_validate(known),
        used_by=[
            KnowledgeUser.model_validate({"role_id": role.id, "name": role.name, "mode": mode})
            for role, mode in users(session, row)
        ],
        state=priced(session, row, root),
    )


def checked(session: Session, sent: Knowledge, root: str) -> dict:
    """A knowledge as it is kept (`app.knowledge.checked`), sent by the user for the project at
    `root` (a folder on this machine is theirs alone to add); HTTPException 422 says why not."""
    if sent.learn_with is not None and session.get(Provider, sent.learn_with.provider_id) is None:
        raise HTTPException(422, "unknown provider")
    if sent.learn_with is not None and dashed(sent.learn_with.model_id):
        raise HTTPException(422, DASHED)
    try:
        return knowledge.checked(sent.model_dump(), by_user=True, root=root)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.get("/projects/{project_id}/knowledge", response_model=list[KnowledgeOut])
def list_knowledge(project_id: str, session: Session = Depends(get_session)):
    """The project's knowledge and every project's, oldest first - not the Project notes,
    which are Memory's (`project_notes`)."""
    project = project_of(session, project_id)
    return [
        out(session, row, project.root_path)
        for row in session.scalars(
            select(ProjectKnowledge)
            .where(
                or_(
                    ProjectKnowledge.project_id.is_(None), ProjectKnowledge.project_id == project_id
                )
            )
            .order_by(ProjectKnowledge.created_at, literal_column("knowledge.rowid"))
        )
        if not knowledge.is_notes(knows.knowledge_of(row))
    ]


@router.post(
    "/projects/{project_id}/knowledge",
    response_model=KnowledgeOut,
    status_code=201,
    dependencies=OWN,
)
def add_knowledge(project_id: str, body: Knowledge, session: Session = Depends(get_session)):
    """Add a knowledge to the project; 422 says why not."""
    project = project_of(session, project_id)
    row = added(session, project_id, body)
    session.commit()
    return out(session, row, project.root_path)


def added(session: Session, project_id: str, body: Knowledge) -> ProjectKnowledge:
    """A knowledge of the project, added (not committed); HTTPException 422 says why not."""
    known = checked(session, body, project_of(session, project_id).root_path)
    if taken := knows.folder_taken(session, project_id, known):
        raise HTTPException(422, taken)
    row = ProjectKnowledge(project_id=project_id, **knows.columns_of(known))
    session.add(row)
    session.flush()
    return row


@router.get("/knowledge-limits", response_model=TreeLimits)
def tree_limits(session: Session = Depends(get_session)):
    """The most files and MB a repository or a folder may hold to be learned."""
    files, size = knowledge.tree_limits(session)
    return {"max_files": files, "max_mb": size // 2**20}


@router.put("/knowledge-limits", response_model=TreeLimits, dependencies=OWN)
def set_tree_limits(body: TreeLimits, session: Session = Depends(get_session)):
    """The most files and MB a repository or a folder on this machine may hold to be learned, in
    every project - the user's to say; a learning at work keeps the ones it started with."""
    for name, value in ((knowledge.FILES_FLAG, body.max_files), (knowledge.MB_FLAG, body.max_mb)):
        if value is not None:
            session.merge(Flag(name=name, value=str(value)))
    session.commit()
    return tree_limits(session)


@router.get("/knowledge/{knowledge_id}", response_model=KnowledgeOut)
def get_knowledge(knowledge_id: str, project_id: str, session: Session = Depends(get_session)):
    """One knowledge, as seen from the project `project_id`; 404 if it is not there."""
    project = project_of(session, project_id)
    return out(session, row_in(session, knowledge_id, project_id), project.root_path)


def change(session: Session, row: ProjectKnowledge, body: Knowledge, root: str) -> None:
    """Its sources and how it is learned; its topic names its folder, and stays."""
    known = checked(session, body, root)
    if knowledge.folder_of(known) != knowledge.folder_of(knows.knowledge_of(row)):
        raise HTTPException(422, "a topic names its folder: add a knowledge for another topic")
    for name, value in {**knows.columns_of(known), "topic": row.topic}.items():
        setattr(row, name, value)


@router.put("/knowledge/{knowledge_id}", response_model=KnowledgeOut, dependencies=OWN)
def put_knowledge(
    knowledge_id: str, project_id: str, body: Knowledge, session: Session = Depends(get_session)
):
    """Its sources and how it is learned - in every project, for every project's; not while it
    learns (its learning reads what it was). A repository's code kept here goes where it is a
    repository's no more."""
    project = project_of(session, project_id)
    row = row_in(session, knowledge_id, project_id)
    was = knows.knowledge_of(row)
    if knowledge.learning(project.root_path, was):
        raise HTTPException(409, "it is learning: change it once it is done")
    change(session, row, body, project.root_path)
    if not knowledge.is_repo(knows.knowledge_of(row)):
        forgotten(project.root_path, was)  # (before it is saved: a 409 here changes nothing)
    session.commit()
    return out(session, row, project.root_path)


def forgotten(root: str, known: dict) -> None:
    """`knowledge.forget`; HTTPException 409 where what it keeps could not be deleted."""
    try:
        knowledge.forget(root, known)
    except OSError as exc:
        raise HTTPException(
            409, f"its kept code could not all be deleted ({exc.strerror or exc})"
        ) from None


@router.delete("/knowledge/{knowledge_id}", status_code=204, dependencies=OWN)
def delete_knowledge(knowledge_id: str, project_id: str, session: Session = Depends(get_session)):
    """Gone from the page and from the roles that used it; its guide stays in the folder - a
    repository's clone goes.
    shortcut: the clone of this project's folder only - one of every project's knowledge learned
    in another project stays there; delete it in each if that is missed."""
    project = project_of(session, project_id)
    row = row_in(session, knowledge_id, project_id)
    known = knows.knowledge_of(row)
    if knowledge.learning(project.root_path, known):
        raise HTTPException(409, "it is learning: delete it once it is done")
    forgotten(project.root_path, known)
    for role, _mode in users(session, row, all_chats=True):
        role.knows = [one for one in role.knows if one["knowledge_id"] != row.id]
    session.delete(row)
    session.commit()
    return Response(status_code=204)


def use(session: Session, role: Role, row: ProjectKnowledge, mode: str | None) -> None:
    """A role uses it so (None: no more): in full (an expert, in it alone where it applies:
    `knows.one_expertise`) or as a map. Used, its lookup tile is ticked - and learn, in full - for
    the user to untick on its Tools tab: those tiles work only for a role that uses a knowledge."""
    if mode == knows.FULL:
        knows.one_expertise(session, role, row)
    was = role.knows or []
    # (only as it is newly used, or newly in full: a tile the user unticked since stays so)
    before = next((one["mode"] for one in was if one["knowledge_id"] == row.id), None)
    ticked = [roles.LOOKUP] if mode is not None and before is None else []
    ticked += [roles.LEARN] if mode == knows.FULL and before != knows.FULL else []
    role.tools = [*role.tools, *(one for one in ticked if one not in role.tools)]
    if mode is None:
        role.knows = [one for one in was if one["knowledge_id"] != row.id]
    elif any(one["knowledge_id"] == row.id for one in was):  # (in its place)
        role.knows = [
            {**one, "mode": mode} if one["knowledge_id"] == row.id else one for one in was
        ]
    else:
        role.knows = [*was, {"knowledge_id": row.id, "mode": mode}]


def _role(session: Session, role_id: str) -> Role:
    """The role row, or 404."""
    role = session.get(Role, role_id)
    if role is None or role.chat_id is not None:
        raise HTTPException(404, "role not found")
    return role


@router.put("/knowledge/{knowledge_id}/roles/{role_id}", response_model=RoleOut, dependencies=OWN)
def use_knowledge(
    knowledge_id: str,
    role_id: str,
    body: KnowsIn,
    seen: Seen = None,
    session: Session = Depends(get_session),
):
    """Make a role use a knowledge in the mode `mode`; 422 where the role cannot, 409 where it was
    changed since `updated_at`."""
    role = _role(session, role_id)
    check_seen(role, seen)
    use(session, role, _any_row(session, knowledge_id), body.mode)
    session.commit()
    return role


@router.delete(
    "/knowledge/{knowledge_id}/roles/{role_id}", response_model=RoleOut, dependencies=OWN
)
def stop_using(
    knowledge_id: str, role_id: str, seen: Seen = None, session: Session = Depends(get_session)
):
    """Make a role stop using a knowledge; 409 where it was changed since `updated_at`."""
    role = _role(session, role_id)
    check_seen(role, seen)
    use(session, role, _any_row(session, knowledge_id), None)
    session.commit()
    return role


def _any_row(session: Session, knowledge_id: str) -> ProjectKnowledge:
    """The knowledge row of any project, or 404."""
    row = session.get(ProjectKnowledge, knowledge_id)
    if row is None:
        raise HTTPException(404, "knowledge not found")
    return row


def learner(session: Session, row: ProjectKnowledge) -> tuple[Provider, str | None]:
    """The model it learns (and answers a question) with: its "learn with", else the model of a
    role that uses it - in full first - as an agent of it would run, with nobody's turn
    (`would_run`), else the Orchestrator's: what a new chat would run on. HTTPException 409 says
    why there is none."""
    chosen = row.learn_with
    try:
        if chosen:
            provider = session.get(Provider, chosen["provider_id"])
            if provider is None:
                raise HTTPException(409, "its learn-with model's provider is gone: choose another")
            allowed(provider, chosen["model_id"])
            model = chosen["model_id"]
        elif using := sorted(users(session, row), key=lambda one: one[1] != knows.FULL):
            would = would_run(session, using[0][0], None)
            if would.refused:
                raise HTTPException(409, str(would.refused))
            provider, model = would.provider, would.model_id
        else:
            provider, model, _source = resolved(session, None, None)
            allowed(provider, model)
    except (NotListed, ModelUnavailable) as exc:  # (OwnStop too: no provider is set up)
        raise HTTPException(409, str(exc)) from None
    over = over_limit(session, provider)
    if over:
        raise HTTPException(409, f"Its model is {over}.")
    return provider, model


def start_learning(
    request: Request,
    session: Session,
    row: ProjectKnowledge,
    project: Project,
    over_budget: bool = False,
) -> KnowledgeStateOut:
    """Learn (again): its sources read and its guide written in the project, in the background -
    the page reads how it went. What its requests spend is on Usage as "KOLONİ itself", in
    KOLONİ's budget - and so it is held over that budget as a new turn is, unless the
    user said to go on over it (`over_budget`)."""
    root, known = project.root_path, knows.knowledge_of(row)
    if knowledge.is_code(known):
        return scanning(root, known)
    if knowledge.is_notes(known):
        raise HTTPException(409, "Project notes are lines you keep in Memory: nothing to learn")
    provider, model = learner(session, row)
    if (over := over_month(session)) and not over_budget:
        raise HTTPException(409, f"KOLONİ is {over}: say to go on over it")
    client = request.app.state.providers.client(provider, model)
    name, key, pid = provider.name, provider.api_key, provider.id
    asked = (name, mode_of(provider))  # (the guide is asked in the background, after this)
    factory = request.app.state.session_factory
    search = knowledge.searching(app_settings(session))  # (the Learn click is their leave too)
    write_in = kept.write_in(session, knowledge.GUIDE_KEPT)
    tree = knowledge.tree_limits(session)  # (as it starts: a change after holds the next one)
    project_id = project.id
    try:
        knowledge.begin(root, known)
    except knowledge.LearnError as exc:
        raise HTTPException(409, str(exc)) from None

    async def ask(messages: list[dict]):
        return await ask_own(
            factory, asked, client, model_id, messages, project_id, **knowledge.most_written(client)
        )

    async def run() -> None:
        nonlocal model_id
        try:
            model_id = model or (await client.info()).model_id
            # (Priced by the model that answers: a provider's default is known only now.)
            with factory() as priced:
                price = knowledge.price_of(priced, priced.get_one(Provider, pid), model_id)
            await knowledge.learn(
                root,
                known,
                ask,
                price,
                f"{name} · {model_id}",
                search,
                write_in=write_in,
                tree=tree,
            )
        except knowledge.LearnError:
            pass  # (said by `knowledge.failed`)
        except ModelUnavailable as exc:
            reason = str(exc).replace(key, "[key]") if key else str(exc)
            knowledge.fail(root, known, f"{name} isn't answering ({reason})")
        except Exception as exc:  # (its kind only: nothing of what was read is repeated)
            knowledge.fail(root, known, f"it stopped ({type(exc).__name__})")
        finally:
            knowledge.end(root, known)

    model_id = model or ""
    task = asyncio.get_running_loop().create_task(run())
    _learnings.add(task)
    task.add_done_callback(_learnings.discard)
    return state(root, known)


def scanning(root: str, known: dict) -> KnowledgeStateOut:
    """The project's code scanned (`code_map.scan`) in the background, as a learning
    is - no model, nothing spent."""
    try:
        knowledge.begin(root, known)
    except knowledge.LearnError as exc:
        raise HTTPException(409, str(exc)) from None

    async def run() -> None:
        try:
            await asyncio.to_thread(code_map.scan, root, known)
        except Refused as exc:
            knowledge.fail(root, known, str(exc))
        except Exception as exc:  # (its kind only, as a learning's)
            knowledge.fail(root, known, f"it stopped ({type(exc).__name__})")
        finally:
            knowledge.end(root, known)

    task = asyncio.get_running_loop().create_task(run())
    _learnings.add(task)
    task.add_done_callback(_learnings.discard)
    return state(root, known)


@router.post(
    "/knowledge/{knowledge_id}/learn",
    response_model=KnowledgeOut,
    status_code=202,
    dependencies=OWN,
)  # (a request the user pays for)
async def learn(
    knowledge_id: str, body: LearnIn, request: Request, session: Session = Depends(get_session)
):
    """Learn (again), in the background (202): its sources read and its guide written in the
    project, spending on Usage as "KOLONİ itself"; a code map is scanned instead, with no model.
    The page reads how it went. 409 while it learns already, for Project notes, where no model
    can learn it or its model is over its provider's limit, and where KOLONİ is over its monthly
    budget unless `over_budget` is set."""
    project = project_of(session, body.project_id)
    row = row_in(session, knowledge_id, body.project_id)
    start_learning(request, session, row, project, body.over_budget)
    return out(session, row, project.root_path)


@router.post("/knowledge/{knowledge_id}/try", response_model=TryOut, dependencies=OWN)
async def try_it(
    knowledge_id: str, body: TryIn, request: Request, session: Session = Depends(get_session)
):
    """A question answered as an expert in it would, from its guide in the project and the parts
    of its pages a search for the question's words finds (`knowledge.looked_up`: no tool, nothing
    outside its folder), on the model it learns with (Usage: "KOLONİ itself")."""
    project = project_of(session, body.project_id)
    row = row_in(session, knowledge_id, body.project_id)
    known = knows.knowledge_of(row)
    if knowledge.is_code(known):  # (answered from the scan itself - no model)
        if await asyncio.to_thread(code_map.graph, project.root_path) is None:
            raise HTTPException(409, "its code is not scanned in this project yet: Scan first")
        found = await asyncio.to_thread(code_map.lookup, project.root_path, body.question)
        return TryOut(
            answer="\n\n".join(f"**{where}**\n\n```\n{part}\n```" for where, part in found)
            or "The scan has nothing of it: name a function, a class or a file."
        )
    if knowledge.guide(project.root_path, known) is None:
        raise HTTPException(409, "it has learned nothing in this project yet: Learn first")
    provider, model = learner(session, row)
    client = request.app.state.providers.client(provider, model)
    asked = (provider.name, mode_of(provider))
    messages = await asyncio.to_thread(knowledge.asked_of, project.root_path, known, body.question)
    try:
        model = model or (await client.info()).model_id
        said, _answer = await ask_own(
            request.app.state.session_factory, asked, client, model, messages, project.id
        )
    except ModelUnavailable as exc:
        reason = str(exc).replace(provider.api_key, "[key]") if provider.api_key else str(exc)
        raise HTTPException(502, f"{provider.name} isn't answering ({reason})") from None
    return TryOut(answer=said)


@router.get("/knowledge/{knowledge_id}/pages", response_model=list[KnowledgePageOut])
def list_pages(
    knowledge_id: str,
    project_id: str,
    find: str = Query("", max_length=200),
    session: Session = Depends(get_session),
):
    """The pages its last learning read, each by its place in `learned.pages` with its title;
    `find`: only those with these words in their address or their text."""
    project = project_of(session, project_id)
    known = knows.knowledge_of(row_in(session, knowledge_id, project_id))
    return [
        KnowledgePageOut(at=at, title=title)
        for at, title in kept_pages.pages(project.root_path, known, find)
    ]


@router.get("/knowledge/{knowledge_id}/pages/{at}", response_model=KnowledgePageText)
def read_page(knowledge_id: str, at: int, project_id: str, session: Session = Depends(get_session)):
    """The text KOLONİ kept of one page its last learning read, named by its place in
    `learned.pages` and never by a path; `text` is None where none was kept (a copied guide)."""
    project = project_of(session, project_id)
    known = knows.knowledge_of(row_in(session, knowledge_id, project_id))
    found = kept_pages.page(project.root_path, known, at)
    if found is None:
        raise HTTPException(404, "page not found")
    return KnowledgePageText(source=found[0], text=found[1])


GUIDE_THERE = "there is a guide there already"  # (the page asks, and sends replace)


@router.post(
    "/knowledge/{knowledge_id}/copy", response_model=KnowledgeStateOut, dependencies=OWN
)  # (it writes into a project)
def copy_knowledge(
    knowledge_id: str, body: KnowledgeCopyIn, session: Session = Depends(get_session)
):
    """Its guide into another of the user's projects (`copy`)."""
    project = project_of(session, body.project_id)
    to = project_of(session, body.to_project_id)
    there = copy(session, row_in(session, knowledge_id, body.project_id), project, to, body.replace)
    return state(to.root_path, knows.knowledge_of(there))


def _roles_follow(
    session: Session, row: ProjectKnowledge, target: ProjectKnowledge, to: Project
) -> None:
    """Make the roles that use `row` use `target` too, in the same way, where `target` is
    another row and a role does not use it yet. A role that uses `row` in full but is already
    an expert of another knowledge in the project `to` uses `target` as a map: a copy does not
    change what a role is an expert in there."""
    if target is not row:  # (its roles know it there too, as an expert's guide followed it)
        there_already = {role.id for role, _mode in users(session, target)}
        for role, mode in users(session, row):
            if role.id not in there_already:
                # (A copy does not change what a role is an expert in there: Map where it is one.)
                full_there = mode == knows.FULL and knows.used_here(
                    session, role, to.id, knows.FULL
                )
                use(session, role, target, knows.MAP_MODE if full_there else mode)


def copy(
    session: Session, row: ProjectKnowledge, project: Project, to: Project, replace: bool
) -> ProjectKnowledge:
    """Its guide, and what its learning says of it - not the pages read, other people's - into
    another of the user's projects, deleting the pages its learning there kept. A project's
    knowledge is added there too (same topic, sources and users), where that project has none of
    its folder; every project's is there already. A guide there already is replaced only where
    `replace` says so. Returns the knowledge as it is there."""
    root, there = project.root_path, to.root_path
    if Path(root).resolve() == Path(there).resolve():
        raise HTTPException(422, "that is the project it was learned in")
    known = knows.knowledge_of(row)
    if knowledge.is_code(known):
        raise HTTPException(422, "a scan of the code is of its own project: scan it there")
    if knowledge.is_notes(known):
        raise HTTPException(422, "Project notes are of their own project's work")
    if knowledge.is_repo(known):  # (its guide names files of its clone, which stays here)
        raise HTTPException(
            422, "a repository or a folder is read in its own project: learn it there"
        )
    # (A learning at work in either would write its own over the copy, or copy half of one.)
    if knowledge.learning(root, known) or knowledge.learning(there, known):
        raise HTTPException(409, "it is learning in one of the two projects: copy once it is done")
    if knowledge.guide(root, known) is None:
        raise HTTPException(409, "it has no guide in this project to copy")
    if knowledge.guide(there, known) is not None and not replace:
        raise HTTPException(409, f"{GUIDE_THERE}: replace it, and the pages read there?")
    target = (
        row
        if row.project_id is None
        else next(
            (
                one
                for one in session.scalars(
                    select(ProjectKnowledge).where(
                        or_(
                            ProjectKnowledge.project_id.is_(None),
                            ProjectKnowledge.project_id == to.id,
                        )
                    )
                )
                if knowledge.folder_of(knows.knowledge_of(one)) == knowledge.folder_of(known)
            ),
            None,
        )
    )
    if target is None:
        target = ProjectKnowledge(project_id=to.id, **knows.columns_of(known))
        session.add(target)
        session.flush()
    _roles_follow(session, row, target, to)
    try:
        if not knowledge.copy_to(root, there, known):
            raise HTTPException(409, "it has no guide in this project to copy")
    except Refused as exc:
        raise HTTPException(exc.status, str(exc)) from None
    session.commit()
    return target
