"""What the Agents page leans on (0.2.3): a change moves the fields it sends and no tool beside them,
and a role's latest jobs say what its opener chose."""

import pytest
from sqlalchemy.orm.exc import StaleDataError

from app.config import load_settings
from app.db import clock
from app.db.models import Agent, Role, Run
from app.main import create_app
from app.teams.roles import BUILTIN_ROLES
from tests.fakes import ScriptedModel
from tests.kept_helpers import patch_role
from tests.keyed import TestClient
from tests.test_spawn import role_id

ORIGIN = "http://127.0.0.1:8790"


@pytest.fixture
def client(settings_env):
    app = create_app(load_settings(settings_env), model=ScriptedModel([]))
    with TestClient(app, base_url=ORIGIN) as made:
        made.headers["Origin"] = ORIGIN
        yield made


def listed(client, name):
    return next(role for role in client.get("/api/roles").json() if role["name"] == name)


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "check"},
        {"enabled": False},
        {"tier": "fast"},
        {"max_tokens": 9000},
        {"pick_from": []},
        {"inside_cli": True},
        {"description": "Reads."},
        {
            "context_window": 500
        },  # (an old page's: a role has no number of its own, and none is kept)
    ],
)
def test_no_change_but_its_tools_own_moves_a_roles_tools(client, change):
    before = patch_role(client, "Coder", tools=["read_file", "assess_task"]).json()
    after = patch_role(client, "Coder", **change).json()
    moved = {key for key in after if after[key] != before[key]} - {"updated_at", "off_at"}
    assert moved == set(change) - {"context_window"} and after["tools"] == before["tools"]


def test_a_change_answers_the_role_as_the_list_has_it(client):
    """The page takes a change back only while the list's `updated_at` is the one it answered."""
    changed = patch_role(client, "Coder", kind="check").json()
    assert listed(client, "Coder") == changed
    undone = patch_role(client, "Coder", kind="build").json()
    assert undone["updated_at"] != changed["updated_at"]


def write_off_elsewhere(client):
    """A page's view of the Coder, read before another window took its writing tools away."""
    seen = patch_role(client, "Coder", tools=["read_file", "write_file"]).json()
    patch_role(client, "Coder", tools=["read_file"])
    return seen


def test_a_change_over_an_old_view_of_a_role_is_refused_whole(client):
    seen = write_off_elsewhere(client)
    now = listed(client, "Coder")
    assert now["tools"] == ["read_file"]
    at, stamp = f"/api/roles/{seen['id']}", {"updated_at": seen["updated_at"]}
    whole = {"tools": ["read_file", "write_file", "web_search"], "description": "Mine"}
    for refused in (
        client.patch(at, json=whole, params=stamp),
        client.post(f"{at}/reset", params=stamp),
    ):
        assert refused.status_code == 409 and "changed somewhere else" in refused.json()["detail"]
    assert listed(client, "Coder") == now
    # over the role as it is now, and by a caller that says no time, it goes through
    stamp = {"updated_at": now["updated_at"]}
    assert client.patch(at, json={"tools": ["read_file", "search"]}, params=stamp).is_success
    assert patch_role(client, "Coder", description="Any").is_success
    assert listed(client, "Coder")["tools"] == ["read_file", "search"]


def test_a_refused_change_leaves_the_role_and_its_time(client):
    now = listed(client, "Coder")
    at, stamp = f"/api/roles/{now['id']}", {"updated_at": now["updated_at"]}
    wrong = {"description": "Mine", "tools": ["no_such_tool"]}
    assert client.patch(at, json=wrong, params=stamp).status_code == 422
    assert listed(client, "Coder") == now


def test_a_knowledge_is_not_given_over_an_old_view_of_a_role(client, tmp_path):
    folder = tmp_path / "shop"
    folder.mkdir()
    (folder / "a.md").write_text("a", encoding="utf-8")
    pid = client.post("/api/projects", json={"root_path": str(folder)}).json()["id"]
    known = {"topic": "Shop", "sources": ["a.md"]}
    made = client.post(f"/api/projects/{pid}/knowledge", json=known)
    assert made.is_success, made.text
    seen = write_off_elsewhere(client)
    now = listed(client, "Coder")
    at, stamp = (
        f"/api/knowledge/{made.json()['id']}/roles/{seen['id']}",
        {"updated_at": seen["updated_at"]},
    )
    assert client.put(at, json={"mode": "map"}, params=stamp).status_code == 409
    assert client.delete(at, params=stamp).status_code == 409
    assert listed(client, "Coder") == now
    stamp = {"updated_at": now["updated_at"]}
    assert client.put(at, json={"mode": "map"}, params=stamp).is_success


def test_two_windows_that_write_at_once_are_told_apart(client):
    """Both read the role before either wrote: the second write changes nothing."""
    with client.app.state.session_factory() as one, client.app.state.session_factory() as other:
        first, second = (s.get(Role, role_id(client, "Coder")) for s in (one, other))
        was = first.updated_at
        first.tools = ["read_file"]
        one.commit()
        assert first.updated_at > was  # (also within one tick of the clock)
        second.tools = [*second.tools, "web_search"]
        with pytest.raises(StaleDataError):
            other.commit()
    assert listed(client, "Coder")["tools"] == ["read_file"]


def test_every_role_there_is_can_be_changed_and_deleted(client):
    """Those a migration wrote by itself too: the UPDATE finds a role by the time it is kept with."""
    for role in client.get("/api/roles").json():
        stamp = {"updated_at": role["updated_at"]}
        at = f"/api/roles/{role['id']}"
        assert client.patch(at, json={"description": "Mine"}, params=stamp).is_success, role["name"]
        if not role["builtin"]:
            assert client.delete(at).status_code == 204, role["name"]
    assert all(role["builtin"] for role in client.get("/api/roles").json())


def test_the_time_of_a_change_is_later_within_one_tick(monkeypatch):
    tick = clock.now()
    monkeypatch.setattr(clock, "now", lambda: tick)
    assert tick < clock.later(tick) < clock.later(clock.later(tick))


def test_the_last_tool_is_not_taken_away(client):
    assert patch_role(client, "Coder", tools=["read_file"]).status_code == 200
    assert patch_role(client, "Coder", tools=[]).status_code == 422
    assert listed(client, "Coder")["tools"] == ["read_file"]


def test_a_reset_gives_a_role_the_tools_it_came_with_and_no_other(client):
    came = listed(client, "Reviewer")
    patch_role(client, "Reviewer", tools=["read_file", "spawn_agent"], kind="write")
    reset = client.post(f"/api/roles/{role_id(client, 'Reviewer')}/reset").json()
    assert set(reset["tools"]) == set(came["tools"]) == set(BUILTIN_ROLES["Reviewer"].tools)
    assert reset["kind"] == came["kind"] and reset["mcp"] == [] and reset["skills"] == []


def test_a_roles_latest_jobs_say_its_level_its_name_and_whether_its_model_was_chosen(client):
    cid = client.post("/api/conversations", json={}).json()["id"]
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        for agent_id, more in (
            ("told", {"chosen": True, "chosen_why": "small", "effort": "low", "job": "Read it"}),
            ("untold", {}),
        ):
            told = dict(id=agent_id, run_id=run.id, role_name="Coder", name="Coder", tools=[])
            session.add(Agent(**told, depth=1, status="completed", **more))
        session.commit()
    jobs = client.get(f"/api/roles/{role_id(client, 'Coder')}/jobs").json()["jobs"]
    said = {j["id"]: (j["chosen"], j["chosen_why"], j["effort"], j["job"]) for j in jobs}
    # (Nothing on record of the second: said as it is, not filled in.)
    assert said == {"told": (True, "small", "low", "Read it"), "untold": (False, None, None, None)}


def test_a_number_said_with_no_model_named_is_the_defaults(client):
    """Read under the provider's default model (`window_said`), so it is kept there too."""
    model = "qwen"
    made = {"name": "My server", "kind": "openai_compat", "base_url": "http://127.0.0.1:9/v1"}
    answer = client.post("/api/providers", json={**made, "default_model": model})
    assert answer.is_success, answer.text
    provider = answer.json()
    asked = {"provider_id": provider["id"], "model_id": " ", "context_window": 32768}
    assert client.put("/api/model-windows", json=asked).status_code == 204

    def said():
        rows = client.get("/api/model-windows").json()
        return {r["model_id"]: r["said_by_you"] for r in rows if r["provider_id"] == provider["id"]}

    assert said() == {model: 32768}
    assert client.put("/api/model-windows", json={**asked, "context_window": None}).is_success
    assert said() == {model: None}
