"""A CLI nobody signed in to, or that ends in another error of its own: its answer ends at once as
failed, with the CLI's words as the reason and not as an answer. Stand-ins only, in the shape
measured on Claude Code 2.1.356 with an empty CLAUDE_CONFIG_DIR (22 Dec 2026): an assistant message
with `error`, a result with `is_error`, and a process that lives on until its stdin is closed."""

import json

import pytest

from app.config import load_settings
from app.db.models import Provider
from app.llm.limits import Limits, classify
from app.llm.model_cli import ClaudeCliClient
from app.llm.model_client import ModelUnavailable
from app.llm.model_native import ClaudeNativeClient, CodexNativeClient
from app.llm.model_session import ClaudeSessionClient
from app.main import create_app
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_claude_native import FAKE as FAKE_NATIVE
from tests.test_claude_native import start
from tests.test_limits import FAKE_CODEX
from tests.test_limits_scenarios import ORIGIN
from tests.test_model_cli import FAKE as FAKE_STEP
from tests.test_model_cli import MESSAGES
from tests.test_model_session import FAKE as FAKE_SESSION
from tests.test_model_session import run as run_session
from tests.test_spawn import call, role_id, step

pytestmark = pytest.mark.anyio

LOGIN = "Not logged in · Please run /login"
NO_BEARER = "unexpected status 401 Unauthorized: Missing bearer or basic authentication in header"
# Far under the clients' own silence limit: what ends the answer is the CLI's last word, not that.
SILENCE = 300


@pytest.fixture
def cli_app(settings_env, tmp_path):
    """An app with one provider whose CLI is a stand-in that follows a plan."""
    opened = []

    def make(kind, launcher, built, lead=(), **plan):
        path = tmp_path / "plan.json"
        path.write_text(
            json.dumps({"record": str(tmp_path / "r.json"), "script": [], **plan}), "utf-8"
        )
        cli = built(launcher=launcher, timeout=SILENCE, env={"FAKE_CLI_PLAN": str(path)})
        app = create_app(
            load_settings(settings_env), model=ScriptedModel(list(lead)), clients={"CLI": cli}
        )
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        client.headers["Origin"] = ORIGIN
        made = client.post("/api/providers", json={"name": "CLI", "kind": kind, "mode": "native"})
        return client, made.json()

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def answers(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "assistant" and m["content"]]


@pytest.mark.parametrize(
    "ends, failure",
    [
        ({"signed_out": True}, "signed_out"),
        ({"script": [{"fail": LOGIN, "error": "authentication_failed"}]}, "signed_out"),
        (
            {"script": [{"fail": "Credit balance is too low", "error": "billing_error"}]},
            "credits_exhausted",
        ),
        ({"script": [{"fail": "There's an issue with the model", "error": "x"}]}, "other"),
        ({"script": [{"fail": "it failed, with no message before it"}]}, "other"),
    ],
)
def test_claude_codes_last_word_ends_its_answer_though_it_lives_on(
    cli_app, wait_run, project_dir, ends, failure
):
    client, claude = cli_app("claude_cli", FAKE_NATIVE, ClaudeNativeClient, **ends)
    cid, run_id = start(client, project_dir, claude, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    (lead,) = snap["agents"]
    assert (lead["status"], lead["failure"]) == ("failed", failure), lead["error"]
    said = LOGIN if failure == "signed_out" else ends["script"][0]["fail"]
    assert snap["runs"][-1]["error"].endswith(f"Claude Code reported an error: {said}")
    assert answers(snap) == []


def test_a_sign_in_that_ends_in_the_middle_keeps_what_was_said_before(
    cli_app, wait_run, project_dir
):
    script = [{"say": "Half of it."}, {"fail": "OAuth expired", "error": "authentication_failed"}]
    client, claude = cli_app("claude_cli", FAKE_NATIVE, ClaudeNativeClient, script=script)
    cid, run_id = start(client, project_dir, claude, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["agents"][0]["failure"] == "signed_out"
    assert answers(snap) == ["Half of it."]


ERROR = {
    "type": "assistant",
    "error": "max_output_tokens",
    "message": {"id": "m", "content": [{"type": "text", "text": "It was too long."}]},
}


def test_an_error_it_goes_on_after_is_said_with_its_answer(cli_app, wait_run, project_dir):
    script = [{"emit": ERROR}, {"say": "Shorter."}]
    client, claude = cli_app("claude_cli", FAKE_NATIVE, ClaudeNativeClient, script=script)
    cid, run_id = start(client, project_dir, claude, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    assert answers(snap) == ["It was too long.\n\nShorter."]


def test_a_sub_agent_on_a_cli_nobody_signed_in_to_fails_so_and_its_lead_goes_on(
    cli_app, wait_run, project_dir
):
    lead = [step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")), text("done")]
    client, claude = cli_app("claude_cli", FAKE_NATIVE, ClaudeNativeClient, lead, signed_out=True)
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": claude["id"]})
    cid, run_id = start(client, project_dir, None, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    coder = next(agent for agent in snap["agents"] if agent["parent_agent_id"])
    assert (coder["status"], coder["failure"]) == ("failed", "signed_out"), coder["error"]
    assert snap["runs"][-1]["status"] == "completed"


def test_codex_never_signed_in_is_said_so_on_its_agent(cli_app, wait_run, project_dir):
    client, codex = cli_app(
        "codex_cli", FAKE_CODEX, CodexNativeClient, script=[{"error": NO_BEARER}]
    )
    cid, run_id = start(client, project_dir, codex, "full_auto")
    (lead,) = wait_run(client, cid, run_id, timeout=60)["agents"]
    assert (lead["status"], lead["failure"]) == ("failed", "signed_out"), lead["error"]


@pytest.mark.parametrize("goes_on", [False, True])
async def test_as_a_session_too_its_words_are_the_reason_and_not_an_answer(tmp_path, goes_on):
    plan = tmp_path / "plan.json"
    failed = {**ERROR, "error": "authentication_failed"}
    last = {"say": "Shorter."} if goes_on else {"result_error": "It was too long."}
    script = [{"emit": failed}, last]
    plan.write_text(json.dumps({"record": str(tmp_path / "r.json"), "script": script}), "utf-8")
    client = ClaudeSessionClient(
        timeout=20, launcher=FAKE_SESSION, env={"FAKE_CLI_PLAN": str(plan)}
    )
    if goes_on:
        _result, said, _calls = await run_session(client)
        assert "".join(said) == "It was too long.\n\nShorter."
        return
    with pytest.raises(ModelUnavailable, match="reported an error: It was too long") as stopped:
        await run_session(client)
    assert classify(stopped.value) == ("signed_out", None)


async def test_as_one_run_per_step_too(tmp_path):
    plan = tmp_path / "plan.json"
    told = {"mode": "reported_error", "assistant_error": "authentication_failed"}
    plan.write_text(json.dumps({"record": str(tmp_path / "r.json"), **told}), "utf-8")
    client = ClaudeCliClient(timeout=20, launcher=FAKE_STEP, env={"FAKE_CLI_PLAN": str(plan)})

    async def on_delta(_text):
        pass

    with pytest.raises(ModelUnavailable) as stopped:
        await client.stream_step(None, MESSAGES, [], on_delta)
    assert classify(stopped.value) == ("signed_out", None)


@pytest.mark.parametrize("kind", ["claude_cli", "codex_cli", "copilot_cli"])
def test_a_model_server_of_your_own_that_refuses_its_key_is_no_sign_in_of_the_clis(kind):
    refused = ModelUnavailable(f"Codex reported an error: {NO_BEARER}")
    server = "http://127.0.0.1:8080/v1"
    assert Limits().why(Provider(kind=kind, base_url=server), refused) == ("other", None)
    assert Limits().why(Provider(kind=kind, base_url=None), refused) == ("signed_out", None)
