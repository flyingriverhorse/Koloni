"""A role's name is taken where any role's reads the same - its casefold or its `name_key` (case,
"ſ", "ß", ligatures, full-width letters, the Turkish i's, a decomposed letter): no path makes a
second one, so a spelling opens the one role it reads as, never a twin of it. A role is looked up
by casefold, never coarser - the sites after the lookup compare casefolded."""

import pytest
from sqlalchemy import select

from app.agent.summary import _of_name
from app.db.models import Agent, Role
from app.teams.roles import find_role, name_key
from tests.test_candidates_chat import chat, sent, spawns
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_spawn import call, step

pytestmark = pytest.mark.usefixtures("kept_roles")

TOOLS = ["read_file", "write_file", "run_command"]

# (the role there, a name that reads as it)
TWINS = [
    ("Docs writer", "Docſ writer"),  # (ſ: U+017F, built-in)
    ("Tesster", "Teßter"),
    ("fixer", "ﬁxer"),  # (the fi ligature)
    ("Coder", "Ｃoder"),  # (full-width C, built-in)
    ("Kit", "Kit"),  # (the Kelvin sign)
    ("Çevirmen", "çevirmen"),
    ("Çevirmen", "ÇEVİRMEN"),  # (dotted capital I)
    ("Çevirmen", "Çevırmen"),  # (dotless i)
    ("Çevirmen", "Çevirmen"),  # (C and a combining cedilla)
]
BUILT_IN = {"Docs writer", "Coder"}


def role_body(name):
    return {"name": name, "description": "d", "instructions": "", "tools": ["read_file"]}


def held_apart(session) -> None:
    """No two roles share a casefold or a `name_key`."""
    names = list(session.scalars(select(Role.name)))
    assert len({name_key(n) for n in names}) == len({n.casefold() for n in names}) == len(names), [
        n for n in names if sum(name_key(m) == name_key(n) for m in names) > 1
    ]


def all_apart(client) -> None:
    with client.app.state.runner._factory() as session:
        held_apart(session)


@pytest.mark.parametrize(("there", "twin"), TWINS, ids=[ascii(t) for _r, t in TWINS])
def test_the_page_makes_and_renames_no_twin(client, there, twin):
    if there not in BUILT_IN:
        assert client.post("/api/roles", json=role_body(there)).status_code == 201
    made = client.post("/api/roles", json=role_body(twin))
    assert made.status_code == 409, made.text
    assert made.json()["detail"] == f"there is already a role named {there}"
    other = client.post("/api/roles", json=role_body("Zed")).json()
    renamed = client.patch(f"/api/roles/{other['id']}", json={"name": twin})
    assert renamed.status_code == 409 and there in renamed.json()["detail"], renamed.text
    all_apart(client)


def test_a_role_renamed_to_another_case_of_its_own_name_is_no_twin(client):
    mine = client.post("/api/roles", json=role_body("Çevirmen")).json()
    renamed = client.patch(f"/api/roles/{mine['id']}", json={"name": "ÇEVİRMEN"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "ÇEVİRMEN", renamed.text
    all_apart(client)


def test_an_agents_create_role_of_a_twin_is_refused_and_makes_nothing(
    make_client, wait_run, project_dir
):
    made = [
        step(call("create_role", {"name": twin, "tools": TOOLS}, f"made{n}"))
        for n, (_there, twin) in enumerate(TWINS)
    ]
    client, _model = make_client({"Lead": [*made, text("done")]})
    for there in sorted({there for there, _twin in TWINS} - BUILT_IN):
        assert client.post("/api/roles", json=role_body(there)).status_code == 201
    with client.app.state.runner._factory() as session:
        before = set(session.scalars(select(Role.name)))
    cid = chat(client, project_dir)
    snap = wait_run(client, cid, sent(client, cid, "make the roles"), timeout=60)
    said = {t["provider_call_id"]: t for t in snap["tool_calls"] if t["name"] == "create_role"}
    for n, (there, _twin) in enumerate(TWINS):
        one = said[f"made{n}"]
        assert one["status"] == "failed", one
        assert f"there is already a role named {there}" in one["result"], one["result"]
    with client.app.state.runner._factory() as session:
        assert set(session.scalars(select(Role.name))) == before
        held_apart(session)


def test_a_role_is_found_by_its_casefold_and_by_nothing_coarser(client):
    for name in ("Özetçi", "Çevirmen"):
        assert client.post("/api/roles", json=role_body(name)).status_code == 201
    with client.app.state.runner._factory() as session:
        # (A non-ASCII capital: SQLite's lower() is ASCII only, so "Özetçi" was found by nothing.)
        for spelling in ("Özetçi", "özetçi", "ÖZETÇI", " Özetçi "):
            assert (find_role(session, spelling) or Role()).name == "Özetçi", spelling
        assert find_role(session, "çevirmen").name == "Çevirmen"
        assert find_role(session, "Docſ writer").name == "Docs writer"
        # Only key-equal: a coarser lookup would open the role, and the sites after it (which
        # casefold the opener's spelling) would then count none of its agents.
        for spelling in ("Ｃoder", "ÇEVİRMEN", "Çevirmen", "Çevırmen", "Сoder"):
            assert find_role(session, spelling) is None, ascii(spelling)


def test_a_name_kept_with_odd_spacing_from_before_is_found_by_its_spelling(client):
    with client.app.state.runner._factory() as session:
        session.add(Role(name="Scout\xa0helper", tools=["read_file"]))  # (as names were once kept)
        session.commit()
        for spelling in ("Scout\xa0helper", "scout helper", "Scout  Helper"):
            assert (find_role(session, spelling) or Role()).name == "Scout\xa0helper"


def step_roles(client, run_id) -> list[str]:
    with client.app.state.runner._factory() as session:
        return sorted(
            session.scalars(select(Agent.role_name).where(Agent.run_id == run_id, Agent.depth > 0))
        )


TWIN_MADE = step(call("create_role", {"name": "Docſ writer", "tools": TOOLS}, "made"))


def plain(role, id):
    return call("spawn_agent", {"role": role, "task": "write a.py"}, id)


def test_a_twin_spelled_in_a_plain_turn_opens_the_role_it_reads_as(
    make_client, wait_run, project_dir
):
    # (Till 0.2.1 a team's lead spelled it at its recipe's step.)
    client, _model = make_client(
        {
            "Lead": [TWIN_MADE, step(plain("Docſ writer", "twin")), *[text("done")] * 4],
            "Docs writer": [step(write("a.py", "x" * 5, id="d0")), text("written")],
        }
    )
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "tidy the guide")
    snap = wait_run(client, cid, run_id, timeout=90)
    (twin,) = [t for t in spawns(snap) if t["provider_call_id"] == "twin"]
    assert twin["status"] == "succeeded", twin
    assert [one for one in step_roles(client, run_id) if "writer" in one] == ["Docs writer"]
    all_apart(client)


def test_a_cyrillic_look_alike_is_a_role_of_its_own(make_client, wait_run, project_dir):
    """ "Сoder" (Cyrillic С) folds to no other name: made, it is a role of its own, opened as
    itself - never the Coder."""
    client, _model = make_client(
        {"Lead": [step(plain("Сoder", "plain")), *[text("done")] * 3], "Сoder": [text("built")]}
    )
    assert client.post("/api/roles", json=role_body("Сoder")).status_code == 201
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "build it")
    snap = wait_run(client, cid, run_id, timeout=60)
    (plain_spawn,) = spawns(snap)
    assert plain_spawn["status"] == "succeeded", plain_spawn["result"]
    assert step_roles(client, run_id) == ["Сoder"]
    all_apart(client)


def test_a_role_named_orchestrator_is_found_before_the_top_agent():
    """The top agent is "Lead" on record, and called the Orchestrator."""
    lead, theirs = Agent(name="Lead"), Agent(name="Orchestrator")
    assert _of_name(iter([lead, theirs]), " orchestrator") is theirs
    assert _of_name(iter([lead]), "Orchestrator") is lead
    assert _of_name(iter([lead, theirs]), "Lead") is lead
