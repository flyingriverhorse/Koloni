"""0.2.3: a model that escaped twice in a tool's arguments still writes letters to the user
(`app/toolbox/spelled.py`). Seen live, a question: "Anlad\\u0131m: hem y\\u00fczdeyi ..."."""

import json

import pytest

from app.llm.model_client import ToolCallRequest
from app.toolbox.spelled import letters, spelled
from tests.conftest import answer_question
from tests.test_chat_flow import text
from tests.test_parallel import until
from tests.test_spawn import begin, call, step

SEEN = r"Anlad\u0131m: hem y\u00fczdeyi hem farklar\u0131 g\u00f6sterecek"
MEANT = "Anladım: hem yüzdeyi hem farkları gösterecek"


@pytest.mark.parametrize(
    ("written", "read"),
    [
        (SEEN, MEANT),
        (r"\ud83d\ude80 haz\u0131r, \u0939\u093f\u0928", "🚀 hazır, हिन"),
        # Code stays as written: a span (of two backticks too), a fence, one left open.
        (r"`[\u0131\u00fc]+` finds \u0131", r"`[\u0131\u00fc]+` finds ı"),
        (r"``a`\u0131`` \u0131", r"``a`\u0131`` ı"),
        ("\\u0131\n```js\n'\\u0131'\n```\n\\u0131", "ı\n```js\n'\\u0131'\n```\nı"),
        ("\\u0131\n~~~\n\\u0131\n", "ı\n~~~\n\\u0131\n"),
        # A lone backtick opens no code.
        (r"a ` and \u0131", "a ` and ı"),
        (r"KOLON\u0130\u2019nin i\u015fi \u2013 \u201cbitti\u201d", "KOLONİ’nin işi – “bitti”"),
        (r"\u0663 \u2077", "٣ ⁷"),
        (r"\u2705 \u26a0\ufe0f \ud83d\udc69\u200d\ud83d\udcbb", "✅ ⚠️ 👩\u200d💻"),
        # Broken, half a pair, ASCII, one not seen, a backslash of its own: as written.
        *((same, same) for same in (r"\u01", r"\u01zz", r"\ud83d!", r"\ude80", r"\u0041")),
        *((same, same) for same in (r"\u000a", r"\u200b", r"a\u200db", r"\u202e", r"\\u0131")),
        # A path, and what else has another backslash in it; the words beside it are read.
        (r"C:\Users\u1234567\report.csv haz\u0131r", r"C:\Users\u1234567\report.csv hazır"),
        *((same, same) for same in (r"\\srv\home\u4711\x", r"\d+\u0131", "plain")),
    ],
)
def test_only_what_is_seen_outside_ascii_and_outside_code_is_turned(written, read):
    assert letters(written) == read


def test_only_what_the_user_reads_and_a_call_that_does_not_parse_is_left_alone():
    asked = json.dumps({"question": SEEN, "options": [SEEN, "No"], "file": r"a\u0131.py"})
    given = json.loads(spelled(ToolCallRequest("1", "ask_user", asked)).arguments)
    assert given == {"question": MEANT, "options": [MEANT, "No"], "file": r"a\u0131.py"}
    named = json.dumps({"source": "ornek.com", "topic": SEEN})  # (its topic is on KOLONİ's line)
    given = json.loads(spelled(ToolCallRequest("1", "learn_source", named)).arguments)
    assert given == {"source": "ornek.com", "topic": MEANT}
    for name, arguments in (("write_file", asked), ("ask_user", asked[:-1])):
        request = ToolCallRequest("1", name, arguments)
        assert spelled(request) is request


def test_the_question_the_plan_and_the_steps_reach_the_page_in_letters(
    make_client, project_dir, wait_run
):
    steps = [{"step": SEEN, "status": "inProgress"}, {"step": "B", "status": "pending"}]
    script = [
        step(call("update_plan", {"steps": steps}, "s1")),
        step(call("ask_user", {"question": SEEN, "options": ["Tamam\\u0131", "Yok"]}, "q1")),
        step(call("agree_first", {"way": "plan", "plan": f"1. {SEEN}\n2. B"}, "p1")),
        text("The plan is on its card."),
    ]
    client, _model = make_client(script)
    cid, run_id = begin(client, project_dir)
    snap = until(client, cid, lambda s: any(q["status"] == "pending" for q in s["questions"]))
    (question,) = snap["questions"]
    assert (question["question"], question["options"]) == (MEANT, ["Tamamı", "Yok"])
    (shown,) = [one for one in snap["tool_calls"] if one["name"] == "update_plan"]
    assert json.loads(shown["arguments"])["steps"][0]["step"] == MEANT
    answer_question(client, cid, "Yok")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["plan"]["text"].startswith(f"1. {MEANT}")
