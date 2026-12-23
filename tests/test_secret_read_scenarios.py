"""Slice 88's acceptance set: a secret file inside the project is read only past Full auto's judge
(0.2.1; before, on the user's word).

The live scenarios found it (B-35, 23 Oct): out of the project a secret (`.env`, a key file:
`app.workspace.is_secret`) is never opened, but inside the project an agent's `read_file` opened
the project's own `.env` and its values went to the model's provider. The user chose (b): "ask".

Contract:
- `read_file` of a secret file inside the project goes to the judge, each time. `show` of one is
  refused outright: the view never serves a secret.
- Risky: "denied", and none of the file's text is in what the model is sent.
- `search` never looks inside a secret file; its result says how many it left out, so the agent
  can ask to read one.
- `list_dir` still lists a secret file's name (a name is not the secret).
- A file that is not a secret is read as before, with no card.
- Not here: a CLI run Native reads with its own tools, on its own check.
"""

import json

import pytest

from tests.test_chat_flow import text
from tests.test_outside_folders_scenarios import converse, project
from tests.test_spawn import call, step

SECRET = "OPENAI_API_KEY=sk-koloni-test-not-a-real-key"


def tool(name, args, id="t1"):
    return step(call(name, args, id))


@pytest.fixture
def with_secret(project_dir):
    (project_dir / ".env").write_text(SECRET + "\n", encoding="utf-8")
    return project_dir


def sent(model):
    """Everything the model was sent, as one text."""
    return json.dumps(model.calls)


def test_reading_the_projects_env_is_judged_and_its_risky_reads_nothing(
    make_client, wait_run, with_secret
):
    # (0.2.1's k-yol-kartsiz: no card - Full auto's judge, told it is a secret)
    from tests.judged_helpers import LineJudge, judge_on

    client, model = make_client([tool("read_file", {"path": ".env"}), text("ok")])
    judge = judge_on(client, LineJudge(default="risky"))
    cid, run_id = converse(client, project(client, with_secret), mode="full_auto")
    (made,) = wait_run(client, cid, run_id)["tool_calls"]
    assert made["status"] == "denied" and judge.asked == ["read_file .env"]
    assert "sk-koloni-test" not in sent(model)


def test_a_fine_reads_it_and_the_same_read_in_the_answer_is_not_asked_again(
    make_client, wait_run, with_secret
):
    from tests.judged_helpers import LineJudge, judge_on

    client, model = make_client(
        [
            tool("read_file", {"path": ".env"}, "r1"),
            tool("read_file", {"path": ".env"}, "r2"),
            text("ok"),
        ]
    )
    judge = judge_on(client, LineJudge(default="fine"))
    cid, run_id = converse(client, project(client, with_secret), mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert [t["status"] for t in snap["tool_calls"]] == ["succeeded", "succeeded"]
    assert "sk-koloni-test" in sent(model)  # (the read the judge let through)
    assert judge.asked == ["read_file .env"]  # (kept for the answer: asked once)


def test_refused_none_of_it_reaches_the_model(make_client, wait_run, with_secret):
    from tests.judged_helpers import LineJudge, judge_on

    client, model = make_client([tool("read_file", {"path": ".env"}), text("ok")])
    judge_on(client, LineJudge(default="risky"))
    cid, run_id = converse(client, project(client, with_secret), mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["tool_calls"][0]["status"] == "denied"
    assert "sk-koloni-test" not in sent(model)


def test_search_never_looks_inside_a_secret_and_says_it_left_it_out(
    make_client, wait_run, with_secret
):
    client, model = make_client([tool("search", {"pattern": "koloni-test"}), text("ok")])
    cid, run_id = converse(client, project(client, with_secret), mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["tool_calls"][0]["status"] == "succeeded"
    result = model.calls[1][-1]["content"]
    assert "sk-koloni-test" not in result
    assert "secret" in result.lower()  # it says it left one out


def test_a_secret_files_name_is_still_listed(make_client, wait_run, with_secret):
    client, model = make_client([tool("list_dir", {"path": "."}), text("ok")])
    cid, run_id = converse(client, project(client, with_secret), mode="full_auto")
    wait_run(client, cid, run_id)
    listed = model.calls[1][-1]["content"]
    assert ".env" in listed and "sk-koloni-test" not in listed


def test_a_file_that_is_not_a_secret_is_read_with_no_card(make_client, wait_run, with_secret):
    client, model = make_client([tool("read_file", {"path": "hello.py"}), text("ok")])
    cid, run_id = converse(client, project(client, with_secret), mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["tool_calls"][0]["status"] == "succeeded"
