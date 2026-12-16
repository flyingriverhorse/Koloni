"""A role's name is taken where any role's reads the same - its casefold or its `name_key` (case,
"ſ", "ß", ligatures, full-width letters, the Turkish i's, a decomposed letter): no path makes a
second one, so a spelling opens the one role it reads as, never a twin of it. A role is looked up
by casefold, never coarser - the sites after the lookup compare casefolded."""

import pytest
from sqlalchemy import select

from app.db.models import Agent, Role
from app.teams.roles import find_agent_role, name_key
from tests.test_candidates_chat import OWN, chat, sent, spawns
from tests.test_candidates_chat_safety import WISH, docs_only, opened, writers
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_spawn import call, step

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


@pytest.mark.parametrize(("team", "lead"), [("Docſ", "Docs lead"), ("ÖPS", "Öps lead")])
def test_a_team_whose_lead_would_read_as_a_role_is_refused(client, team, lead):
    if lead == "Öps lead":
        assert client.post("/api/roles", json=role_body(lead)).status_code == 201
    made = client.post("/api/teams", json={"name": team}, headers=OWN)
    assert made.status_code == 409, made.text
    assert made.json()["detail"].startswith(f"there is already a role named {lead}")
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
            assert (find_agent_role(session, spelling) or Role()).name == "Özetçi", spelling
        assert find_agent_role(session, "çevirmen").name == "Çevirmen"
        assert find_agent_role(session, "Docſ writer").name == "Docs writer"
        # Only key-equal: a coarser lookup would open the role, and the step's sites (which
        # casefold the opener's spelling) would then count none of its candidates.
        for spelling in ("Ｃoder", "ÇEVİRMEN", "Çevirmen", "Çevırmen", "Сoder"):
            assert find_agent_role(session, spelling) is None, ascii(spelling)


def test_a_name_kept_with_odd_spacing_from_before_is_found_by_its_spelling(client):
    with client.app.state.runner._factory() as session:
        session.add(Role(name="Scout\xa0helper", tools=["read_file"]))  # (as names were once kept)
        session.commit()
        for spelling in ("Scout\xa0helper", "scout helper", "Scout  Helper"):
            assert (find_agent_role(session, spelling) or Role()).name == "Scout\xa0helper"


def step_roles(client, run_id) -> list[str]:
    with client.app.state.runner._factory() as session:
        return sorted(
            session.scalars(select(Agent.role_name).where(Agent.run_id == run_id, Agent.depth > 0))
        )


TWIN_MADE = step(call("create_role", {"name": "Docſ writer", "tools": TOOLS}, "made"))


def plain(role, id):
    return call("spawn_agent", {"role": role, "task": "write a.py"}, id)


def test_a_twin_spelled_in_a_plain_turn_opens_the_recipes_own_role(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            # (the Docs team's recipe is its lead's to run, T1: the lead spells the twin)
            "Lead": [
                TWIN_MADE,
                step(call("spawn_agent", {"role": "Docs lead", "task": "tidy"}, "l1")),
                *[text("done")] * 4,
            ],
            "Docs lead": [step(plain("Docſ writer", "twin")), *[text("done")] * 4],
            **writers("Docs writer", 5),
        }
    )
    cid = docs_only(client, project_dir)
    run_id = sent(client, cid, "tidy the guide")
    snap = wait_run(client, cid, run_id, timeout=90)
    (twin,) = [t for t in spawns(snap) if t["provider_call_id"] == "twin"]
    assert twin["status"] == "succeeded", twin
    assert [one for one in step_roles(client, run_id) if "writer" in one] == ["Docs writer"]
    all_apart(client)


def test_a_cyrillic_look_alike_is_a_role_of_its_own_and_kept_out_of_the_teams(
    make_client, wait_run, project_dir
):
    """ "Сoder" (Cyrillic С) folds to no other name: made, it is a role no team holds."""
    client, _model = make_client(
        {
            "Lead": [
                step(plain("Сoder", "plain")),
                *[text("done")] * 3,
            ]
        }
    )
    assert client.post("/api/roles", json=role_body("Сoder")).status_code == 201
    web = teams_of(client)["Web app"]["id"]
    cid = chat(client, project_dir, plan_first=True, teams_mode="manual", teams=[{"team_id": web}])
    run_id = sent(client, cid, "build it", wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=60)
    said = {t["provider_call_id"]: t["result"] for t in spawns(snap)}
    assert (
        "the Сoder role is neither in nor the lead of any of this chat's teams (Web app)"
        in said["plain"]
    ), said
    assert opened(snap, run_id) == []
    all_apart(client)
