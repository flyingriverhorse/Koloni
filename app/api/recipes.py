"""Recipes: KOLONİ's own, the ready ones among them, and a folder's own in its
`.koloni/recipes/`. Each is saved only when it can run (`app.recipes.problems`), only from the
app's own page; a ready one is copied, never changed, and may be deleted and added again.
"Or write it" asks a balanced model (else the Lead's) once for a draft and saves nothing."""

from pathlib import Path as FsPath

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, literal_column, select, update
from sqlalchemy.orm import Session

from app.api.asking import NO_MODEL as NO_MODEL
from app.api.asking import ask_in_turn, askers, chat_of
from app.api.deps import get_session, require_own_origin
from app.db.models import (
    ConversationTeam,
    Project,
    Recipe,
    Team,
    now,
)
from app.shapes.schemas import (
    RecipeAgents,
    RecipeDraftIn,
    RecipeDraftOut,
    RecipeGraph,
    RecipeIn,
    RecipeName,
    RecipeOut,
    RecipesOut,
)
from app.teams import recipe_run, recipes
from app.teams.roles import LEAD, list_roles
from app.workspace.views import DEVICES, Refused

router = APIRouter(tags=["recipes"])
OWN = [Depends(require_own_origin)]
# A folder's recipe by its file's name (`recipes.file_name`): nothing else reaches the disk.
File = Path(pattern=f"^{recipes.FILE_NAME.pattern}$", max_length=60)


def agents_of(graph: RecipeGraph) -> RecipeAgents | None:
    """How many agents its run opens, from the drawing alone (`recipe_run.drawn`); None where
    its way leads nowhere - a folder's file is read, never checked to run (`_ahead` and `strip`
    find no arrow on)."""
    slots = recipe_run.slot_map(graph, recipe_run.drawn)
    try:
        return RecipeAgents(least=recipe_run.least(graph, slots), most=recipe_run.cap(graph, slots))
    except StopIteration:
        return None


def _out(recipe: Recipe) -> RecipeOut:
    """A saved recipe as the page is told of it."""
    graph = RecipeGraph.model_validate(recipe.graph)
    return RecipeOut(
        id=recipe.id, name=recipe.name, ready=recipe.ready, graph=graph, agents=agents_of(graph)
    )


def _ready(name: str) -> RecipeOut:
    """A ready recipe not here, drawn as it would be added: no row, so no id."""
    graph = RecipeGraph.model_validate(recipes.READY[name])
    return RecipeOut(id="", name=name, ready=True, graph=graph, agents=agents_of(graph))


def _checked(session: Session, body: RecipeIn, request: Request) -> dict:
    """The graph as it is kept, once it can run; else a 422 that says where it cannot."""
    found = recipes.problems(session, body.graph, request.app.state.providers)
    # Two steps of one name: which one is meant would not be told. Checked as it is
    # saved only - one saved before still runs.
    names = [step.name.casefold() for step in body.graph.steps]
    found += [
        {
            "loc": ["body", "graph"],
            "type": "recipe",
            "at": step.id,
            "msg": f"Two steps are named {step.name}: give each its own name",
        }
        for step in body.graph.steps
        if step.name and names.count(step.name.casefold()) > 1
    ]  # (none: said apart)
    if found:
        raise HTTPException(422, found)
    return body.graph.model_dump(mode="json", by_alias=True)


def _recipe(session: Session, recipe_id: str) -> Recipe:
    """The saved recipe row to change, or 404; 409 for a ready one: save a copy to change it
    (a ready one may be deleted: `delete_recipe` does not ask this)."""
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(404, "recipe not found")
    if recipe.ready:
        raise HTTPException(409, f"{recipe.name} is a ready recipe: save a copy to change it")
    return recipe


def _free(session: Session, name: str, recipe: Recipe | None = None) -> None:
    """409 where another recipe already has this name, compared case-insensitively."""
    other = session.scalar(select(Recipe).where(func.lower(Recipe.name) == name.lower()))
    if other is not None and other is not recipe:
        raise HTTPException(409, f"there is already a recipe named {other.name}")


def _project(session: Session, project_id: str) -> Project:
    """The project row, or 404."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


@router.get("/api/recipes", response_model=RecipesOut)
def list_recipes(
    request: Request,
    project_id: str | None = None,
    conversation_id: str | None = None,
    session: Session = Depends(get_session),
):
    """KOLONİ's own, the ready ones first; with a project, its folder's own after them. Also
    whom "Or write it" asks (`writer`) and the recipes that could not be read (`broken`)."""
    kept = session.scalars(
        select(Recipe).order_by(
            Recipe.ready.desc(), Recipe.created_at, literal_column("recipes.rowid")
        )
    ).all()
    found, broken = [], []
    for recipe in kept:
        # (One saved before that no longer reads - a Room step of 0.1.9 past the step limit as
        # a group, say - is said, as a folder's broken file is; the rest are listed all the same.)
        try:
            found.append(_out(recipe))
        except ValidationError as exc:
            broken.append(f"{recipe.name} is not read - {exc.errors()[0]['msg']}")
    if project_id is not None:
        project = _project(session, project_id)
        files, more = recipes.folder_recipes(project.root_path)
        found += [_folder_out(project, file, one) for file, one in files]
        broken += more
    can = askers(
        session,
        request.app.state.providers,
        "balanced",
        chat_of(session, conversation_id, project_id),
    )
    return RecipesOut(
        recipes=found,
        ready_gone=[_ready(name) for name in recipes.ready_gone(session)],
        broken=broken,
        writer={
            "why": can if isinstance(can, str) else None,
            "asks": None if isinstance(can, str) else can[0][2],
        },
    )


@router.post("/api/recipes", response_model=RecipeOut, status_code=201, dependencies=OWN)
def create_recipe(body: RecipeIn, request: Request, session: Session = Depends(get_session)):
    """Save a recipe, once it can run (422 says where it cannot); 409 for a name already taken."""
    _free(session, body.name)
    recipe = Recipe(name=body.name, graph=_checked(session, body, request))
    session.add(recipe)
    session.commit()
    return _out(recipe)


@router.put("/api/recipes/{recipe_id}", response_model=RecipeOut, dependencies=OWN)
def change_recipe(
    recipe_id: str, body: RecipeIn, request: Request, session: Session = Depends(get_session)
):
    """Change a saved recipe; 409 for a ready one (save a copy) or a name already taken; 422
    where it cannot run."""
    recipe = _recipe(session, recipe_id)
    _free(session, body.name, recipe)
    graph = _checked(session, body, request)
    recipe.name, recipe.graph, recipe.updated_at = body.name, graph, now()
    session.commit()
    return _out(recipe)


@router.delete("/api/recipes/{recipe_id}", status_code=204, dependencies=OWN)
def delete_recipe(recipe_id: str, session: Session = Depends(get_session)):
    """Delete a saved recipe, a ready one too (`bring_back` adds it again); no team or chat keeps
    it as its recipe - a chat's row runs by its team's default, a run under way by its own copy.
    shortcut: a project's New chats' teams and an away night's job still name it and quietly run
    the team's default; say so on the Project page and the night's card once a user is caught out
    by it."""
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(404, "recipe not found")
    # (As the foreign key would: said here too, whatever the connection's settings.)
    session.execute(
        update(Team).where(Team.default_recipe_id == recipe.id).values(default_recipe_id=None)
    )
    session.execute(
        update(ConversationTeam)
        .where(ConversationTeam.recipe_id == recipe.id)
        .values(recipe_id=None)
    )
    session.delete(recipe)
    session.commit()
    return Response(status_code=204)


class ReadyIn(BaseModel):
    # The ready recipes to add, by name; None: each one not here.
    names: list[RecipeName] | None = Field(None, max_length=len(recipes.READY))


class ReadyAdded(BaseModel):
    added: list[str]
    # Each name asked for that was not added: a sentence that says why.
    skipped: dict[str, str]


@router.post("/api/recipes/ready", response_model=ReadyAdded, dependencies=OWN)
def bring_back_ready(body: ReadyIn | None = None, session: Session = Depends(get_session)):
    """Add the ready recipes named (none named: each not here) whose name is free, drawn as today;
    422 for a name that is no ready recipe."""
    names = body.names if body else None
    unknown = [name for name in names or [] if name not in recipes.READY]
    if unknown:
        raise HTTPException(
            422, f"{', '.join(unknown)}: not a ready recipe. Ready: {', '.join(recipes.READY)}"
        )
    added, skipped = recipes.bring_back(session, names)
    return ReadyAdded(added=added, skipped=skipped)


def _in_folder(project: Project, file: str, body: RecipeIn | None) -> None:
    """Write (or, with None, delete) the folder's recipe file; its refusal is the HTTP error."""
    try:
        recipes.write_file(project.root_path, file, body)
    except Refused as refused:
        raise HTTPException(refused.status, str(refused)) from None


def _folder_out(project: Project, file: str, body: RecipeIn) -> RecipeOut:
    """A folder's recipe as the page is told of it."""
    return RecipeOut(
        id=file,
        name=body.name,
        ready=False,
        graph=body.graph,
        project_id=project.id,
        file=file,
        agents=agents_of(body.graph),
    )


def _there(project: Project, file: str) -> bool:
    # (A broken one's too: never written over by another recipe. `file` is letters, digits
    # and dashes alone, `File`.)
    """Whether the folder has a recipe file by this name (a broken one too)."""
    return (FsPath(project.root_path) / recipes.FOLDER / f"{file}.json").exists()


@router.post(
    "/api/projects/{project_id}/recipes",
    response_model=RecipeOut,
    status_code=201,
    dependencies=OWN,
)
def create_folder_recipe(
    project_id: str, body: RecipeIn, request: Request, session: Session = Depends(get_session)
):
    """Kept in the folder's `.koloni/recipes/`, in git with it, under a file named after it."""
    project = _project(session, project_id)
    file = recipes.file_name(body.name)
    if not file:
        raise HTTPException(
            422,
            "a recipe kept in the folder needs a letter or a digit in "
            "its name: its file is named after it",
        )
    if DEVICES.fullmatch(file):
        raise HTTPException(
            422,
            f"“{file}” is a name Windows keeps for a device, and the "
            "folder's file is named after the recipe: give it another name",
        )
    _checked(session, body, request)
    if _there(project, file):
        raise HTTPException(
            409, f"this folder already has a recipe in {recipes.FOLDER}/{file}.json"
        )
    _in_folder(project, file, body)
    return _folder_out(project, file, body)


@router.put("/api/projects/{project_id}/recipes/{file}", response_model=RecipeOut, dependencies=OWN)
def change_folder_recipe(
    project_id: str,
    body: RecipeIn,
    request: Request,
    file: str = File,
    session: Session = Depends(get_session),
):
    """shortcut: a recipe renamed keeps its file's name; rename the file too if that confuses
    someone reading the folder."""
    project = _project(session, project_id)
    _checked(session, body, request)
    if not _there(project, file):
        raise HTTPException(404, "recipe not found")
    _in_folder(project, file, body)
    return _folder_out(project, file, body)


@router.delete("/api/projects/{project_id}/recipes/{file}", status_code=204, dependencies=OWN)
def delete_folder_recipe(
    project_id: str, file: str = File, session: Session = Depends(get_session)
):
    """Delete a recipe kept in the folder; 404 if it is not there."""
    project = _project(session, project_id)
    if not _there(project, file):
        raise HTTPException(404, "recipe not found")
    _in_folder(project, file, None)
    return Response(status_code=204)


@router.post(
    "/api/recipes/draft", response_model=RecipeDraftOut, dependencies=OWN
)  # a request the user pays for: their click
async def draft_recipe(
    body: RecipeDraftIn, request: Request, session: Session = Depends(get_session)
):
    """A balanced model (else the Lead's) asked once, with no tools, to draw the user's
    sentence as a recipe: the draft is shown on the board, and saved only when the user saves
    it.
    shortcut: not held back by KOLONİ's monthly budget, only by the provider's own limit; hold it
    there too if recipes are drafted often. What it spends is on Usage as "KOLONİ itself", and
    counts toward that provider's limits and KOLONİ's budget."""
    # The first balanced model: a recipe's graph is more than a line of words
    # - the next where one does not answer, then the Lead's.
    can = askers(
        session, request.app.state.providers, "balanced", chat_of(session, body.conversation_id)
    )
    if isinstance(can, str):
        raise HTTPException(409, can)
    roles = [role.name for role in list_roles(session) if not (role.builtin and role.name == LEAD)]
    question = recipes.draw_question(session, body.text, roles)
    provider, said, model_id = await ask_in_turn(
        request,
        session,
        can,
        [
            {"role": "system", "content": recipes.DRAW},
            # Said again over the sentence, which stands under it as data: a CLI's own rules tell it
            # to do what the user's turn asks.
            {"role": "user", "content": question},
        ],
    )
    try:
        drawn = recipes.drafted(said)
    except ValueError as exc:
        raise HTTPException(
            502, f"the model's answer is not a recipe: {exc}. Asking again may help."
        ) from None
    return RecipeDraftOut(
        name=drawn.name, graph=drawn.graph, provider_name=provider.name, model_id=model_id
    )
