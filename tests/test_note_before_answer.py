"""What KOLONİ tells an agent before its first answer (`_nudge`: a candidate's note) stays where it
was told: after its task, before that answer. Seen in CI, 26 Dec 2026: it went last at every step,
so a model took it for the newest word after each result of its own and wrote its file for ever."""

from app.agent import candidates_plans, chat_candidates
from app.llm.model_cli import since_its_last_word
from tests.conftest import Gate
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_candidates import back, chat, opened, send
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_plan_candidates import PLAN, asked, opens_two, planning
from tests.test_spawn import begin, call, step
from tests.test_take_in_scenarios import needs_git


def told_at(calls, words):
    """Where `words` stand in each step's messages."""
    return [[at for at, one in enumerate(sent) if one["content"] == words] for sent in calls]


@needs_git
def test_a_candidates_note_stays_after_its_task(make_client, wait_run, project_dir):
    gates = [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [opened(2), text("at work"), text("one back"), text("two back")],
            **{
                name: [
                    step(write("a.py", "x" * size, id="w1")),
                    step(write("b.py", "x" * size, id="w2")),
                    gate.step(text("built")),
                ]
                for name, size, gate in (("Coder", 5, gates[0]), ("Coder 2", 9, gates[1]))
            },
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 60)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    for name in ("Coder", "Coder 2"):
        # (system, its task, the note; then its answers and their results)
        assert told_at(model.calls_of[name], chat_candidates.LEARNED) == [[2]] * 3
        assert [one[-1]["role"] for one in model.calls_of[name]] == ["user", "tool", "tool"]
        # A CLI's session it goes on in has read it: it is not sent again.
        assert since_its_last_word(model.calls_of[name][-1]) == []


def test_a_plan_candidates_note_stays_after_its_task(make_client, wait_run, project_dir):
    (project_dir / "a.py").write_text("x\n", encoding="utf-8")
    reads = [step(call("read_file", {"path": "a.py"}, f"r{at}")) for at in (1, 2)]
    client, model = make_client(
        {
            "Lead": [opens_two(), text(PLAN)],
            "Coder": [*reads, text("PLAN A")],
            "Coder 2": [text("PLAN B")],
        }
    )
    cid = planning(client, project_dir)
    wait_run(client, cid, asked(client, cid), 60)
    assert told_at(model.calls_of["Coder"], candidates_plans.TOLD) == [[2]] * 3
    assert [one[-1]["role"] for one in model.calls_of["Coder"]] == ["user", "tool", "tool"]


def test_an_orchestrators_note_stays_in_the_turn_it_was_told_in(
    make_client, wait_run, project_dir, monkeypatch
):
    (project_dir / "a.py").write_text("x\n", encoding="utf-8")
    reads = [step(call("read_file", {"path": "a.py"}, f"r{at}")) for at in (1, 2)]
    client, model = make_client({"Lead": [text("first answer"), *reads, text("done")]})
    runner = client.app.state.runner
    cid, run_id = begin(client, project_dir, mode="full_auto", content="one")
    wait_run(client, cid, run_id, 30)
    steps = runner._steps

    async def told(ctx, info):
        runner._nudge(ctx, "KOLONİ: a word.")
        return await steps(ctx, info)

    monkeypatch.setattr(runner, "_steps", told)
    done = client.post(f"/api/conversations/{cid}/messages", json={"content": "two"})
    wait_run(client, cid, done.json()["run"]["id"], 30)
    for sent in model.calls_of["Lead"][1:]:
        words = [str(one["content"]) for one in sent]
        assert words.count("KOLONİ: a word.") == 1
        at = words.index("KOLONİ: a word.")
        assert at > words.index("first answer") and words[at - 1].endswith("two"), words
    assert [one[-1]["role"] for one in model.calls_of["Lead"][1:]] == ["user", "tool", "tool"]
