"""A message the user said aloud (Talk; `MessageIn.by_voice`): it is marked, on record as it was
heard, and the Orchestrator is told so wherever it reads it - as a turn's message, sent into a CLI's
turn, on a KOLONİ result, and as the answer to its question."""

from datetime import datetime

from app.agent import push_words
from app.agent.words import BY_VOICE
from app.judge.push_ask import Said
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_question_typed_answer import WORDS, send, snap_of, waiting
from tests.test_questions import ask
from tests.test_send_now import now
from tests.test_send_now_cli import TOLD, WORD, started
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import begin
from tests.test_spoken_scenarios import start
from tests.test_steer_at_work import ECHOES, at_work

NOTE = f"\n\n{BY_VOICE}"


def timeline(client, cid) -> list[tuple[str, bool, bool]]:
    """The user's words as the push question reads them: each text, whether it may ask, and
    whether it is marked as said aloud."""
    with client.app.state.session_factory() as session:
        return [(one.text, one.asks, one.aloud) for one in push_words.timeline(session, cid)]


def test_a_spoken_message_is_marked_and_the_orchestrator_told(make_client, wait_run, project_dir):
    client, model, cid = start(make_client, project_dir, {"Lead": [text("done"), text("again")]})
    path = f"/api/conversations/{cid}/messages"
    sent = client.post(path, json={"content": "run the test", "by_voice": True}).json()
    assert sent["message"]["by_voice"] is True and sent["message"]["content"] == "run the test"
    wait_run(client, cid, sent["run"]["id"])
    typed = client.post(path, json={"content": "and typed"}).json()
    assert typed["message"]["by_voice"] is False
    snap = wait_run(client, cid, typed["run"]["id"])
    assert [m["by_voice"] for m in snap["messages"] if m["role"] == "user"] == [True, False]

    asked = [m for m in model.calls_of["Lead"][1] if m["role"] == "user"]
    assert [m["content"] for m in asked] == [f"run the test{NOTE}", "and typed"]
    # (the mark is KOLONİ's own, not an answer's blocks: none go to the model with it)
    assert not any("blocks" in m for m in asked)


def test_the_push_question_knows_what_was_said_aloud(make_client, wait_run, project_dir):
    client, _model, cid = start(make_client, project_dir, {"Lead": [text("done"), text("again")]})
    for body in ({"content": "push it", "by_voice": True}, {"content": "and typed"}):
        sent = client.post(f"/api/conversations/{cid}/messages", json={**body, "pasted": []})
        wait_run(client, cid, sent.json()["run"]["id"])
    # (it may ask as a typed word does: no gate, a fact for the judge)
    assert timeline(client, cid) == [("push it", True, True), ("and typed", True, False)]


def test_the_request_a_plans_work_carries_stays_marked_as_said_aloud():
    at = datetime(2026, 12, 23)
    row = ("m", "asked", "push it", [], "push it", "completed", at, True, False, True)
    work = ("w", "work", "push it", [], "the plan", "running", at, False, True, None)
    words = [Said(True, "push it")]
    items, planned = push_words._once(
        [(at, "w", words, work), (at, "m", push_words._aloud(words, True), row)], {"work"}
    )
    assert planned == ["asked"]
    assert [parts for _at, _id, parts, _row in items] == [[Said(True, "push it", aloud=True)]]


def test_a_spoken_word_into_a_clis_turn(claude_app, wait_run, project_dir):  # noqa: F811
    client, provider, _model = claude_app(
        [{"say": "working"}, {"await_steer": 10}, {"say": "done"}], version=ECHOES
    )
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    assert now(client, cid, WORD, by_voice=True).json()["message"]["by_voice"] is True
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (line,) = claude_app.record()["steered"]
    assert line["message"]["content"] == TOLD + NOTE


def test_a_spoken_word_on_a_koloni_result(session_app, wait_run, project_dir, tmp_path):  # noqa: F811
    go = tmp_path / "go"
    client, provider, _default = session_app(
        [{"wait_for": str(go)}, {"call": "list_dir", "args": {"path": "."}}, {"say": "done"}]
    )
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: s["agents"] and s["agents"][0]["status"] == "running")
    now(client, cid, WORD, by_voice=True)
    go.write_text("", encoding="utf-8")
    wait_run(client, cid, run_id, timeout=30)
    (listed,) = [r["content"][0]["text"] for r in session_app.record()["results"]]
    assert listed.endswith(TOLD + NOTE), listed


def test_a_spoken_answer_to_the_question(make_client, wait_run, project_dir):
    client, model = make_client([ask(), text("finalWord it is.")])
    cid, run_id = begin(client, project_dir)
    waiting(client, cid)
    assert send(client, cid, by_voice=True).json()["message"] is None
    (question,) = snap_of(client, cid)["questions"]
    assert question["answer"] == WORDS  # (on record as it was heard)
    wait_run(client, cid, run_id)
    assert model.calls[1][-1]["content"] == f"The user answered: {WORDS}{NOTE}"
    assert timeline(client, cid)[-1] == (WORDS, True, True)  # (its question is never marked)
    assert [one[2] for one in timeline(client, cid)[:-1]] == [False] * (
        len(timeline(client, cid)) - 1
    )
