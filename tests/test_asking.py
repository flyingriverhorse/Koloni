"""Whom KOLONİ's own small requests from the page ask (`app.api.asking`: the To-do draft): the
chat the page is open on, the newest chat's model of the project asking alone, and never a model
that may not run. Moved here from the recipe draft's tests when recipes went (0.2.1)."""

from app.api.asking import _newest_chats, askers, chat_of
from app.db import models
from tests.test_team import team  # noqa: F401  (a fixture)


def chat_on(client, project_dir, provider_id, model):
    """A chat whose model picker chose `provider_id` · `model`: its project's id and its id."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    changed = client.patch(
        f"/api/conversations/{cid}", json={"provider_id": provider_id, "model_id": model}
    )
    assert changed.status_code == 200, changed.text
    return pid, cid


def ran_on(session, cid, provider, model):
    """A turn of the chat whose Orchestrator ran on `provider` · `model`."""
    session.add(models.Run(id="r1", conversation_id=cid, status="completed"))
    session.flush()
    session.add(
        models.Agent(
            id="a1",
            run_id="r1",
            role_name="Orchestrator",
            tools=[],
            provider_name=provider,
            model_id=model,
        )
    )
    session.commit()


def test_the_chat_asked_is_the_pages_own_and_of_its_project(team, project_dir):  # noqa: F811
    client, _default, _fast = team([], [])
    _pid, cid = chat_on(client, project_dir, team.providers["Fast"]["id"], "deep")
    with client.app.state.session_factory() as session:
        assert chat_of(session, cid, "another") is None and chat_of(session, "gone") is None
        assert chat_of(session, cid) is not None and chat_of(session, None) is None


def test_a_projects_request_asks_only_its_own_chats_newest_model(team, project_dir):  # noqa: F811
    """The newest chat's model, where a project asks, is one of its own chats' - its text goes to
    no model only another project's chat used."""
    client, _default, _fast = team([], [])
    pid, cid = chat_on(client, project_dir, team.providers["Fast"]["id"], "deep")
    with client.app.state.session_factory() as session:
        ran_on(session, cid, "Fast", "deep")
        assert _newest_chats(session, pid)[1] == "deep"
        assert _newest_chats(session) is not None  # (no project: any chat's)
        assert _newest_chats(session, "another") is None


def test_a_model_that_may_not_run_is_never_asked(team, project_dir):  # noqa: F811
    """Review of k-qoder-sil: the newest chat's Orchestrator ran on a provider that may not run
    now - a Qoder one of before 0.1.8, switched off for good - so it is asked nothing."""
    client, _default, _fast = team([], [])
    _pid, cid = chat_on(client, project_dir, team.providers["Fast"]["id"], "deep")
    with client.app.state.session_factory() as session:
        session.add(models.Provider(id="q", name="Qoder", kind="qoder_cli", enabled=False))
        ran_on(session, cid, "Qoder", "Qwen3.8-Flash")
        assert _newest_chats(session)[0].name == "Qoder"  # (it is the newest chat's)
        asked = askers(session, client.app.state.providers, "balanced")
        assert isinstance(asked, list) and asked, asked
        assert "Qoder" not in [provider.name for provider, _model, _label in asked]
