"""How a knowledge's learning is started - by Learn on Memory's sources (`app.api.knowledge_page`)
or by the Orchestrator's learn_source (`app.agent.learn_mixin`) -, and the model it learns with.
How it is learned is `app.memory.knowledge`'s."""

import asyncio

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import memory as kept
from app.api.usage import over_limit, over_month
from app.db.models import Project, ProjectKnowledge, Provider, Role
from app.db.settings_models import app_settings
from app.llm.model_client import ModelUnavailable
from app.llm.providers import NotListed, allowed, ask_own, mode_of, resolved
from app.memory import code_map, knowledge, knows
from app.memory.knowledge import LearnError
from app.teams.team import would_run
from app.workspace.views import Refused

# The learnings at work, held on to until they end.
_learnings: set[asyncio.Task] = set()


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


def learner(
    session: Session, row: ProjectKnowledge, answering: bool = False
) -> tuple[Provider, str | None]:
    """The model it learns (and answers Try it) with: its "learn with", else the model of a role
    that uses it - in full first - as an agent of it would run, with nobody's turn
    (`would_run`), else (`answering`: Try it, one question the user clicked for) what a
    new chat would run on. LearnError says why there is none."""
    chosen = row.learn_with
    try:
        if chosen:
            provider = session.get(Provider, chosen["provider_id"])
            if provider is None:
                raise LearnError("its learn-with model's provider is gone: choose another")
            allowed(provider, chosen["model_id"])
            model = chosen["model_id"]
        elif using := sorted(users(session, row), key=lambda one: one[1] != knows.FULL):
            would = would_run(session, using[0][0], None)
            if would.refused:
                raise LearnError(str(would.refused))
            provider, model = would.provider, would.model_id
        elif answering:
            provider, model, _source = resolved(session, None, None)
            allowed(provider, model)
        else:
            raise LearnError("choose a model it learns with: no role uses it")
    except (NotListed, ModelUnavailable) as exc:  # (OwnStop too: no provider is set up)
        raise LearnError(str(exc)) from None
    over = over_limit(session, provider)
    if over:
        raise LearnError(f"Its model is {over}.")
    return provider, model


def start(
    providers,
    factory,
    session: Session,
    row: ProjectKnowledge,
    project: Project,
    over_budget: bool = False,
) -> asyncio.Task:
    """Learn (again): its sources read and its guide written in the project, in the background; the
    task that does it (`knowledge.failed` says how it went). What its requests spend is on Usage as
    "KOLONİ itself", in KOLONİ's budget - and so it is held over that budget as a new turn is,
    unless the user said to go on over it (`over_budget`). LearnError says why it does not start."""
    root, known = project.root_path, knows.knowledge_of(row)
    if knowledge.is_code(known):
        return _scan(root, known)
    if knowledge.is_notes(known):
        raise LearnError("Project notes are lines you keep in Memory: nothing to learn")
    provider, model = learner(session, row)
    if (over := over_month(session)) and not over_budget:
        raise LearnError(f"KOLONİ is {over}: say to go on over it")
    client = providers.client(provider, model)
    name, key, pid = provider.name, provider.api_key, provider.id
    asked = (name, mode_of(provider))  # (the guide is asked in the background, after this)
    search = knowledge.searching(app_settings(session))  # (the Learn click is their leave too)
    write_in = kept.write_in(session, knowledge.GUIDE_KEPT)
    tree = knowledge.tree_limits(session)  # (as it starts: a change after holds the next one)
    project_id = project.id
    knowledge.begin(root, known)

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
        except LearnError:
            pass  # (said by `knowledge.failed`)
        except ModelUnavailable as exc:
            reason = str(exc).replace(key, "[key]") if key else str(exc)
            knowledge.fail(root, known, f"{name} isn't answering ({reason})")
        except Exception as exc:  # (its kind only: nothing of what was read is repeated)
            knowledge.fail(root, known, f"it stopped ({type(exc).__name__})")
        finally:
            knowledge.end(root, known)

    model_id = model or ""
    return _held(run())


def _scan(root: str, known: dict) -> asyncio.Task:
    """The project's code scanned (`code_map.scan`) in the background, as a learning
    is - no model, nothing spent."""
    knowledge.begin(root, known)

    async def run() -> None:
        try:
            await asyncio.to_thread(code_map.scan, root, known)
        except Refused as exc:
            knowledge.fail(root, known, str(exc))
        except Exception as exc:  # (its kind only, as a learning's)
            knowledge.fail(root, known, f"it stopped ({type(exc).__name__})")
        finally:
            knowledge.end(root, known)

    return _held(run())


def _held(work) -> asyncio.Task:
    """A learning set going, held on to until it ends."""
    task = asyncio.get_running_loop().create_task(work)
    _learnings.add(task)
    task.add_done_callback(_learnings.discard)
    return task
