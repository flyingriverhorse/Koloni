"""How a knowledge's learning is started - by Learn on Memory's sources (`app.api.knowledge_page`)
or by the Orchestrator's learn_source (`app.agent.learn_mixin`) -, the model it learns with, what
kind of source was named (`source_of`) and how a learning is taken back (`take_out`). How it is
learned is `app.memory.knowledge`'s."""

import asyncio
import contextlib
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import memory as kept
from app.api.usage import over_limit, over_month
from app.db.models import Project, ProjectKnowledge, Provider, Role, Run
from app.db.settings_models import app_settings
from app.llm.model_client import ModelUnavailable
from app.llm.providers import NotListed, allowed, ask_own, mode_of, resolved
from app.memory import code_map, knowledge, knows
from app.memory.knowledge import LearnError
from app.teams.team import would_run
from app.workspace import home_of, koloni, project_files
from app.workspace.views import Refused

# The learnings at work, held on to until they end.
_learnings: set[asyncio.Task] = set()
KINDS = (
    knowledge.CODE,
    knowledge.KOLONI_GUIDE,
    knowledge.REPO,
    knowledge.LOCAL,
    knowledge.RESEARCH,
    knowledge.NOTES,
)
# An address typed without its https:// (docs.python.org, example.com/docs).
_HOST = re.compile(r"(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#]\S*)?", re.IGNORECASE)
TOPIC_MOST = 40  # characters (`Knowledge.topic`)


def named(text: str, root: str) -> str | None:
    """A source said outright, as it is kept: one with its kind written (in lower case, as all that
    looks at a kind has it); a full http(s) address - a repository of GitHub's, or a folder of one,
    as a repository -; what is there in the project at `root`; a path outside it, as a folder on
    this computer. None for anything else. `knowledge.checked` checks it after. Nothing outside the
    project is looked at here: that is let through first (`LearnMixin`)."""
    text = home_of(text.strip())
    for kind in (*KINDS, "http://", "https://"):
        if text.casefold().startswith(kind):
            text = kind + text[len(kind) :]
    if text.startswith(KINDS):
        return text
    if knowledge._is_url(text):
        page = urlsplit(text).path.strip("/").split("/")[2:]
        if not page or page[0] == "tree":
            with contextlib.suppress(ValueError):
                return f"{knowledge.REPO} {knowledge.repo_address(text)}"
        return text
    top = os.path.abspath(root)
    full = os.path.abspath(os.path.join(top, text))
    if Path(full).is_relative_to(top):
        return Path(full).relative_to(top).as_posix() if os.path.lexists(full) else None
    outside = os.path.isabs(text) or text.startswith(("..", "/", "\\"))
    return f"{knowledge.LOCAL} {full}" if outside else None


def source_of(text: str, root: str) -> str:
    """What was typed on the page, as a source is kept: one said outright (`named`), else what it
    looks like - the user sees there what became of it: an address without its https://, a path
    that is not there, a topic to research."""
    if found := named(text, root):
        return found
    text = home_of(text.strip())
    # (notes.md is a file that is not there, not a site in Moldova)
    if _HOST.fullmatch(text) and not text.casefold().endswith(".md"):
        return named(f"https://{text}", root) or text
    if re.search(r"\s", text) or not re.search(r"[/\\]|\.md$", text):
        return f"{knowledge.RESEARCH} {text}"
    return text


def topic_of(source: str, root: str) -> str:
    """A name for a source (`source_of`) nobody gave one: a site's host and the page it starts at, a
    repository's or a path's own name, a topic to research as it was asked."""
    if source == knowledge.CODE:
        return "This project's code"
    if source == knowledge.KOLONI_GUIDE:
        return "KOLONİ guide"
    if knowledge._is_url(source):
        parts = urlsplit(source)
        page = unquote(parts.path.rstrip("/").rpartition("/")[2]).removesuffix(".html")
        name = f"{(parts.hostname or '').removeprefix('www.')} {page}".strip()
    elif knowledge._is_research(source):
        name = source[len(knowledge.RESEARCH) :].strip()
    else:
        path = re.split(r"[/\\]", source.rstrip("/\\"))[-1].strip()
        name = Path(root).name if path in ("", ".") else path
    name = " ".join(name.split())
    return (
        name if len(name) <= TOPIC_MOST else name[: TOPIC_MOST + 1].rsplit(" ", 1)[0][:TOPIC_MOST]
    )


def known_as(session: Session, project_id: str, known: dict) -> ProjectKnowledge | None:
    """The project's knowledge (or every project's) of the one source of `known`: it is learned
    again, not added a second time. LearnError where another source's keeps its guide in the folder
    its topic names."""
    rows = session.scalars(
        select(ProjectKnowledge)
        .where(
            or_(ProjectKnowledge.project_id.is_(None), ProjectKnowledge.project_id == project_id)
        )
        .order_by(ProjectKnowledge.created_at)
    ).all()
    source, where = knowledge._same(known["sources"][0]), knowledge.folder_of(known)
    for row in rows:
        if source in map(knowledge._same, row.sources):
            return row
    for row in rows:
        if knowledge.folder_of(knows.knowledge_of(row)) == where:
            raise LearnError(
                f"{row.topic} is what was learned from {', '.join(row.sources)}: give this source "
                "another topic"
            )
    return None


def pages_read(root: str, known: dict) -> tuple[int, int] | None:
    """How many of how many pages the learning at work has read; None where that is not known: only
    a site with a list of its pages says how many it has."""
    at_work = knowledge._learning.get(knowledge._key(root, known), {})
    return at_work.get("pages") if len(known["sources"]) == 1 else None


def stamp(root: str, row: ProjectKnowledge) -> str:
    """How a knowledge stands - its row, its guide and what its learning wrote down of itself -, to
    tell later whether anybody changed it or learned it again."""
    known = knows.knowledge_of(row)
    where = f"{koloni.FOLDER}/{knowledge.folder_of(known)}"
    texts = [
        koloni._text(root, f"{where}/{one}")[0] for one in (knowledge.GUIDE, knowledge.LEARNED)
    ]
    return hashlib.sha256(json.dumps([known, *texts], sort_keys=True).encode()).hexdigest()


def take_out(root: str, known: dict) -> None:
    """What a learning wrote in its folder goes; what else is in there stays. Refused or OSError
    where a file could not be deleted: its guide goes last, so that it can be tried again.
    shortcut: a repository's scan at work in its thread as it was stopped may write its graph after
    this; wait for the thread if one is seen left."""
    where = knowledge.folder_of(known)
    folder = project_files._where(Path(root).resolve(), f"{koloni.FOLDER}/{where}")
    for name in (knowledge.PAGES, knowledge.SECTIONS, knowledge.KEPT):
        knowledge._removed_tree(folder / name)
    for name in (".gitignore", code_map.GRAPH, knowledge.LEARNED, knowledge.GUIDE):
        koloni.write(root, f"{where}/{name}", None)
    with contextlib.suppress(OSError):  # (something of the user's in it)
        folder.rmdir()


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
    session: Session, row: ProjectKnowledge, answering: bool = False, lead: dict | None = None
) -> tuple[Provider, str | None]:
    """The model it learns (and answers Try it) with: its "learn with", else the model of a role
    that uses it - in full first - as an agent of it would run, with nobody's turn
    (`would_run`), else that of the Orchestrator asked to learn it (`lead`, written as a "learn
    with" is), else (`answering`: Try it, one question the user clicked for) what a new chat would
    run on. LearnError says why there is none."""
    using = sorted(users(session, row), key=lambda one: one[1] != knows.FULL)
    chosen = row.learn_with or (None if using else lead)
    try:
        if chosen:
            provider = session.get(Provider, chosen["provider_id"])
            if provider is None:
                raise LearnError("its learn-with model's provider is gone: choose another")
            allowed(provider, chosen["model_id"])
            model = chosen["model_id"]
        elif using:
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
    run_id: str | None = None,
    lead: dict | None = None,
    extend: bool = True,
) -> asyncio.Task:
    """Learn (again): its sources read and its guide written in the project, in the background; the
    task that does it (`knowledge.failed` says how it went). What its requests spend is on Usage as
    "KOLONİ itself", in KOLONİ's budget - and so it is held over that budget as a new turn is,
    unless the user said to go on over it (`over_budget`). `run_id`: the answer that asked for it
    (learn_source), whose message what it spends counts to, and `lead`: that Orchestrator's model
    (`learner`). `extend`: as `knowledge.learn` has it. LearnError says why it does not start."""
    root, known = project.root_path, knows.knowledge_of(row)
    if knowledge.is_code(known):
        return _scan(root, known)
    if knowledge.is_notes(known):
        raise LearnError("Project notes are lines you keep in Memory: nothing to learn")
    provider, model = learner(session, row, lead=lead)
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
        with factory() as now:  # (its chat may be deleted since)
            chat = now.scalar(select(Run.id).where(Run.id == run_id)) if run_id else None
        whose = {"run_id": chat} if chat else {"project_id": project_id}
        most = knowledge.most_written(client)
        return await ask_own(factory, asked, client, model_id, messages, **whose, **most)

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
                extend=extend,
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

    model_id = model or ""
    return _held(run(), root, known)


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

    return _held(run(), root, known)


def _held(work, root: str, known: dict) -> asyncio.Task:
    """A learning set going, held on to until it ends. (Its end is said here, not in `work`: one
    stopped before its first step runs nothing of it, and would stand as learning for good.)"""
    task = asyncio.get_running_loop().create_task(work)
    _learnings.add(task)
    task.add_done_callback(_learnings.discard)
    task.add_done_callback(lambda _over: knowledge.end(root, known))
    return task
