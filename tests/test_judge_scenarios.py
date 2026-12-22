"""The scenario helpers of KOLONİ's judges at Full auto: an app whose Fast tier's first model is a
scripted judge (`judging`), a chat begun at a level with the user's rules and preferences
(`begin`), its one command refused (`refused_one`). (K-yargıç's check of the user's words, whose scenarios
this file held, is gone in 0.2.0: Full auto's judge's are in tests/test_full_auto_judge*.py.)"""

import re
from pathlib import Path

import pytest

from app.config import load_settings
from app.main import create_app
from tests.fakes import ScriptedExecutor, ScriptedModel
from tests.keyed import OWN, TestClient
from tests.test_chat_flow import not_the_users
from tests.test_spawn import spawn  # noqa: F401  (others take it from here)
from tests.test_team import ADDRESS, SECRET

RULE = "You may delete build/ and dist/."
APP = Path(__file__).resolve().parents[1] / "app"


@pytest.fixture
def judging(settings_env):
    """An app whose Lead is a scripted model on Local, whose commands are scripted, and whose
    Fast tier's first model is another scripted model, "quick" on Fast: the judge."""
    opened = []

    def make(lead_steps, judge_steps, scripts):
        lead, judge = ScriptedModel(lead_steps), ScriptedModel(judge_steps, model_id="quick")
        executor = ScriptedExecutor(scripts)
        app = create_app(
            load_settings(settings_env),
            model=lead,
            executors=executor.factory,
            clients={"Fast": judge},
        )
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        made = client.post(
            "/api/providers",
            headers=OWN,
            json={
                "name": "Fast",
                "kind": "openai_compat",
                "base_url": ADDRESS,
                "api_key": SECRET,
                "for_agents": True,
                "default_model": "quick",
                "models": [{"name": "quick", "tier": "fast"}],
            },
        )
        assert made.status_code == 201, made.text
        return client, lead, judge, executor

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def judged(judging, verdicts):  # noqa: F811
    """A `make_client` whose app has Full auto's judge - a scripted model answering `verdicts` -
    and where the judge is found once it is made (`held["judge"]`)."""
    held = {}

    def make(steps, **_more):
        client, lead, judge, _ = judging(steps, verdicts, [])
        held["judge"] = judge
        return client, lead

    return make, held


def begin(
    client,
    project_dir,
    content,
    *,
    mode="full_auto",
    rules=None,
    preferences=None,
    origin=OWN,
    provider=None,
    risky=None,
):
    """A project (`risky`: gone in 0.2.1 - a "risky" is always refused; read nowhere), the user's
    rules and preferences saved,
    a chat at `mode` (its Lead on `provider`, where given) and its first message - sent from the
    app's own page unless `origin` says else (None: not the user's - `not_the_users`)."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    del risky
    if rules is not None:
        assert (
            client.put(f"/api/projects/{pid}/rules", json={"rules": rules}, headers=OWN).status_code
            == 200
        )
    if preferences is not None:
        assert (
            client.put("/api/preferences", json={"text": preferences}, headers=OWN).status_code
            == 200
        )
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": mode,
            **({"provider_id": provider["id"]} if provider else {}),
        },
        headers=OWN,
    )
    if origin is None:  # (0.1.11: a chat above Ask takes a message from no page but the app's)
        return pid, cid, not_the_users(client, cid, content)
    # (as the app's page sends it since 0.2.0: what of it was pasted - here nothing)
    run = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": content, "pasted": []},
        headers=origin,
    ).json()["run"]
    return pid, cid, run["id"]


def refused_one(client, cid, run_id, wait_run):
    """The turn's one command, refused (0.2.1: no card waits), once the turn is over."""
    (refused,) = wait_run(client, cid, run_id)["commands"]
    assert refused["status"] == "refused", refused
    return refused


# shortcut: the old name, for a file the sibling branch re-aims (`test_removed_old_shapes`) - take
# it out once no file imports it.
carded = refused_one


def where(pattern):
    return sorted(
        path.relative_to(APP).as_posix()
        for path in APP.rglob("*.py")
        if re.search(pattern, path.read_text(encoding="utf-8"))
    )


def test_only_the_users_own_page_writes_what_the_judges_go_by():
    # (The user's own message is the one whose turn `_users_own_message` marks by_user: from the
    # app's own page. Their rules and preferences change only through the Memory page's routes.)
    assert where(r"run\.by_user\s*=|Run\([^)]*by_user") == ["api/conversations.py"]
    # (11 Dec: a suggestion's This project and a kept line's Move / Remove write them too, in
    # `preference_words` - called only by the Memory page's routes, never by an agent's tool)
    assert where(r"\bchange_rules\(") == ["memory/__init__.py", "memory/preference_words.py"]
    assert where(r"\bchange_preferences\(") == [
        "api/memory.py",
        "memory/__init__.py",
        "memory/preference_words.py",
    ]
    rules_by_words = r"preference_words\.(?:save_rules|add_to_rules|move|remove|undo|keep_anyway)\("
    assert where(rules_by_words) == ["api/memory.py"]
    # (by any name: an import of a rules writer, or the folder's file written from elsewhere)
    writers = r"\b(?:save_rules|add_to_rules|_rules_with|_take_out)\b"
    assert where(writers) == ["api/memory.py", "memory/preference_words.py", "workspace/koloni.py"]
    assert where(r"from app\.memory\.preference_words import|import preference_words as") == []
    assert where(r"(?<!class )UserPreferences\(") == ["memory/__init__.py"]
    assert where(r"\bproject\.rules\b[^=\n]*=(?!=)") == ["memory/__init__.py"]


def judged_by_local(client, cli):
    """The default provider's model (the scripted one) is the Fast tier's first: the judge."""
    local = next(p for p in client.get("/api/providers").json() if p["id"] != cli["id"])
    assert (
        client.patch(
            f"/api/providers/{local['id']}",
            headers=OWN,
            json={
                "models": [{"name": local["default_model"] or "big-model", "tier": "fast"}],
                "for_agents": True,
            },
        ).status_code
        == 200
    )


def command_statuses(client):
    """Every status a command is given on the bus from now on."""
    statuses, emit = [], client.app.state.bus.emit

    def watch(conversation_id, run_id, kind, payload):
        if kind in ("command.created", "command.updated"):
            statuses.append(payload["status"])
        return emit(conversation_id, run_id, kind, payload)

    client.app.state.bus.emit = watch
    return statuses
