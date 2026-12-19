"""Helpers many tests share, moved here from the team and recipe tests when those went (0.2.1)."""

import json
import sys
from pathlib import Path

import pytest

from app.config import load_settings
from app.main import create_app
from app.toolbox import web
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_copilot_agent import HEADLESS, SERVER
from tests.test_spawn import call, names, role_id
from tests.test_tier_scenarios import ORIGIN

# What the app's own page sends (`require_own_origin`).
OWN = {"Origin": ORIGIN}
# A reason one sentence long, for a tier or a pick.
WHY = "a two-line fix, the test already exists"
# A candidates' measure command, and the script it runs: the longer a.py, the better; a file
# saying "bad" is a measure that fails.
MEASURE = "python measure.py"
SCRIPT = (
    "import sys\nsaid = open('a.py', encoding='utf-8').read()\n"
    "sys.exit(1) if 'bad' in said else print('measuring', '\\n', len(said))\n"
)
# Steps enough for an agent that only answers.
FILL = [text("ok")] * 8


def docs(project_dir):
    """Two pages of docs in the project, for an expert to learn from."""
    (project_dir / "docs").mkdir()
    (project_dir / "docs" / "api.md").write_text("pay(amount) takes a payment", encoding="utf-8")
    (project_dir / "docs" / "users.md").write_text("user_id() says who it is", encoding="utf-8")


def by_call(snap):
    """Each spawn call's (status, result), in order."""
    return [(t["status"], t["result"]) for t in snap["tool_calls"] if t["name"] == "spawn_agent"]


def asked(snap):
    """The chat's first question still waiting for its answer; None: none waits."""
    return next((q for q in snap["questions"] if q["status"] == "pending"), None)


def answer(client, question, word):
    """The user's answer to a question card, from the app's own page."""
    said = client.post(
        f"/api/questions/{question['id']}/answer", json={"answer": word}, headers=OWN
    )
    assert said.status_code == 200, said.text


def offered_to(model, name):
    """The tools offered at the first step of the agent of this name."""
    at = next(
        i
        for i, sent in enumerate(model.calls)
        if f"Your name here is {name}." in str(sent[0]["content"])
    )
    return names(model.tool_args[at] or [])


def fake_search(monkeypatch, *urls):
    """Web search answered with `urls`, no network; what was asked, in order."""
    asked: list[dict] = []

    async def results(query, search_url, order, spent=None, agy=False, paid=True):
        asked.append({"query": query, "paid": paid})
        return "Fake", [{"title": u, "url": u, "snippet": ""} for u in urls], ""

    monkeypatch.setattr(web, "results", results)
    return asked


def agent(snap, name):
    """The agent of a snapshot by its name."""
    return next(a for a in snap["agents"] if a["name"] == name)


def spawn(role, tier=None, why=None, id="s1"):
    """The Orchestrator's spawn_agent of `role`, with a tier and why where given."""
    more = {key: value for key, value in (("tier", tier), ("why", why)) if value is not None}
    return call("spawn_agent", {"role": role, "task": "do the thing", **more}, id)


def patch_role(client, name, **body):
    """A role changed from the app's own page."""
    return client.patch(
        f"/api/roles/{role_id(client, name)}", json=body, headers={"Origin": ORIGIN}
    )


# The stand-in CLIs a test runs instead of the real ones (no process of the user's).
CODEX = [sys.executable, str(Path(__file__).parent / "fake_codex_app_server.py")]
AGY = [sys.executable, str(Path(__file__).parent / "fake_agy_cli.py")]


@pytest.fixture
def clis(settings_env, tmp_path):
    """An app whose Lead is scripted and that has the stand-in Codex, Copilot and agy (reading),
    each with a plan of its own; `make.record(name)` reads what that CLI wrote down."""
    from app.llm.model_agy import AgyClient
    from app.llm.model_native import CodexNativeClient, CopilotNativeClient

    opened, plans = [], {}

    def plan(name, script, **more):
        record, told = tmp_path / f"{name}-record.json", tmp_path / f"{name}-plan.json"
        told.write_text(
            json.dumps({"record": str(record), "script": script, **more}), encoding="utf-8"
        )
        plans[name] = record
        return str(told)

    def make(lead, codex=(), copilot=(), agy=(), fast=()):
        clients = {
            "Codex": CodexNativeClient(
                launcher=CODEX, timeout=30, env={"FAKE_CLI_PLAN": plan("Codex", list(codex))}
            ),
            "Copilot": CopilotNativeClient(
                None,
                "qwen-local",
                timeout=30,
                launcher=HEADLESS,
                env={"FAKE_CLI_PLAN": plan("Copilot", list(copilot))},
                base_url=SERVER["base_url"],
                api_key=SERVER["api_key"],
                options=SERVER["options"],
            ),
            "agy": AgyClient(
                None,
                "gemini-asked",
                timeout=30,
                launcher=AGY,
                env={"FAKE_AGY_PLAN": plan("agy", list(agy))},
            ),
            "Fast": ScriptedModel(list(fast), model_id="quick"),
        }
        app = create_app(
            load_settings(settings_env), model=ScriptedModel(lead, model_id="big"), clients=clients
        )
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        client.headers["Origin"] = OWN["Origin"]  # (Copilot's model server is the page's)
        made_ = {}
        for body in (
            {"name": "Codex", "kind": "codex_cli", "mode": "native"},
            {"name": "Copilot", "kind": "copilot_cli", "mode": "native", **SERVER},
            {"name": "agy", "kind": "agy_cli", "mode": "reads", "default_model": "gemini-asked"},
            {
                "name": "Fast",
                "kind": "openai_compat",
                "base_url": "http://127.0.0.1:9/v1",
                "default_model": "quick",
            },
        ):
            answer_ = client.post("/api/providers", json=body)
            assert answer_.status_code == 201, answer_.text
            made_[body["name"]] = answer_.json()
        return client, made_

    make.record = lambda name: json.loads(plans[name].read_text(encoding="utf-8"))
    make.plan = plan  # (a CLI's plan again, before its run)
    yield make
    for client in opened:
        client.__exit__(None, None, None)


def on(client, providers, provider, *roles):
    for role in roles:
        assert (
            client.patch(
                f"/api/roles/{role_id(client, role)}",
                json={"provider_id": providers[provider]["id"]},
            ).status_code
            == 200
        )


def kept_at_close(settings_env, project_dir):
    """A git project's turn whose Coder's finished work waits on its kept card when the app is
    closed: notes.txt written on its branch; the conversation's id."""
    from tests.test_claim_scenarios import write
    from tests.test_parallel import until
    from tests.test_spawn import step
    from tests.test_take_in_scenarios import LONG

    app_ = create_app(
        load_settings(settings_env),
        model=ScriptedModel(
            {
                "Lead": [
                    step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
                    text("done"),
                ],
                "Coder": [step(write("notes.txt", "A")), text("A")],
            }
        ),
    )
    with TestClient(app_, base_url=ORIGIN) as client:
        client.headers["Origin"] = ORIGIN
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        settings = {"permission_mode": "full_auto", "spawn_approval": "never"}
        assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
        client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
        until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"], 3 * LONG)
    return cid
