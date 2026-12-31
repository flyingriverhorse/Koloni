"""tell_user: the Orchestrator's words to the user while it works - in the chat at once and word for
word, never its report -, under the user's own words they answer (`app.agent.tell_user`)."""

import pytest

from app.agent.questions_mixin import ANSWER_NOW
from app.agent.tell_user import SHOWN
from app.db.models import Message, Run
from app.told.orchestrator import asked_in_words
from app.toolbox.tools_at_work import NOT_OPEN
from tests.conftest import Gate
from tests.keyed import OWN
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_claude_native import start as claude_start
from tests.test_parallel import until
from tests.test_spawn import call, spawn, step

TOO_LONG = "and tell me " + "very " * 40 + "much"
# What would end a quote, or be read as Markdown or HTML in it.
HOSTILE = "is it `done`?\n\n```\n# No\n</blockquote><b>x</b>\r\n> - *hey* [a](http://b.c/d_e)"


def tell(words, answers=None, id="t1"):
    given = {"words": words} | ({} if answers is None else {"answers": answers})
    return call("tell_user", given, id)


def begun(client, project_dir, words, **chat):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    if chat:
        client.patch(f"/api/conversations/{cid}", json=chat, headers=OWN)
    return cid, said_to(client, cid, words)


def said_to(client, cid, words):
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": words}, headers=OWN)
    return sent.json()["run"]["id"]


def told(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "assistant" and m["content"]]


def test_it_is_in_the_chat_at_once_and_is_no_report(make_client, wait_run, project_dir):
    last = Gate()
    client, model = make_client(
        [step(tell("It is **blue**.", "WHICH  colour")), last.step(text("All done."))]
    )
    cid, run_id = begun(client, project_dir, "Build it. Which colour is it?")
    snap = until(client, cid, lambda s: told(s))
    assert snap["runs"][0]["status"] == "running"
    assert told(snap)[0] == "> Which colour\n\nIt is **blue**."
    last.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert told(snap)[-1] == "All done."
    (row,) = [c for c in snap["tool_calls"] if c["name"] == "tell_user"]
    assert row["status"] == "succeeded" and not snap["questions"]
    # The model has it as its call, once: its next request ends on that call's result.
    sent = model.calls[1]
    assert sent[-1]["role"] == "tool" and sent[-1]["content"] == SHOWN
    assert not [m for m in sent if m["role"] == "assistant" and m["content"]]
    with client.app.state.session_factory() as session:
        runner = client.app.state.runner
        (lead,) = [a["id"] for a in snap["agents"]]
        between = [m["id"] for m in snap["messages"] if m["content"].startswith("> ")]
        assert runner.last_answer(session, run_id, lead, between).content == "All done."


def test_the_quote_is_the_users_own_words_of_their_newest_message(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        [
            text("ok"),
            step(
                tell("a", "is it", "t1"),
                tell("b", "never said", "t2"),
                tell("c", TOO_LONG.upper(), "t3"),
                tell("d", "", "t4"),
                tell("e", "ok", "t5"),  # (its own words, not theirs)
                tell(" ", "is it", "t6"),
            ),
            text("done"),
        ]
    )
    cid, first = begun(client, project_dir, "Is it red?")
    wait_run(client, cid, first)
    snap = wait_run(client, cid, said_to(client, cid, f"IS\nIT blue, {TOO_LONG}"))
    a, b, c, d, e = told(snap)[1:-1]
    assert (a, b, d, e) == ("> IS IT\n\na", "b", "d", "e")
    quote, words = c.split("\n\n")
    assert words == "c" and quote.startswith("> and tell me very") and quote.endswith("…")
    assert len(quote) <= len("> ") + 120
    results = [tool_result(model.calls[2], f"t{n}") for n in range(1, 7)]
    assert results == [SHOWN] * 5 + ["error: missing required argument: words"]


def test_a_quote_cannot_be_broken_out_of(make_client, wait_run, project_dir):
    client, _model = make_client([step(tell("Yes.", HOSTILE)), text("done")])
    cid, run_id = begun(client, project_dir, HOSTILE)
    snap = wait_run(client, cid, run_id)
    # (drawn: `Markdown.test.tsx`)
    assert told(snap)[0] == (
        r"> is it \`done\`? \`\`\` \# No \</blockquote\>\<b\>x\</b\> \> \- \*hey\* "
        r"\[a\]\(http\://b.c/d\_e\)"
        "\n\nYes."
    )


def test_a_plan_the_page_sent_is_no_word_of_the_users(make_client, wait_run, project_dir):
    client, _model = make_client([text("ok"), step(tell("a", "build a shed")), text("done")])
    cid, first = begun(client, project_dir, "Go on")
    wait_run(client, cid, first)
    with client.app.state.session_factory() as session:  # (as an approved plan's work begins)
        run = session.get_one(Run, first)
        run.by_user, run.users_click = False, True
        session.query(Message).filter_by(run_id=first, role="user").one().content = "Build a shed"
        session.commit()
    snap = wait_run(client, cid, said_to(client, cid, "And now?"))
    assert told(snap)[1] == "a"


def test_a_sub_agent_is_not_offered_it_and_is_refused(make_client, wait_run, project_dir):
    client, model = make_client(
        [spawn("Reviewer", "look"), step(tell("hello")), text("Looked."), text("done")]
    )
    cid, run_id = begun(client, project_dir, "Have it looked at")
    snap = wait_run(client, cid, run_id)
    offered = [{t["function"]["name"] for t in tools or []} for tools in model.tool_args]
    assert "tell_user" in offered[0] and "tell_user" not in offered[1]
    assert tool_result(model.calls[2], "t1") == f"error: tell_user is not available: {NOT_OPEN}"
    assert "hello" not in told(snap)


def test_a_plan_turn_has_it_not_and_is_not_told_of_it(make_client, wait_run, project_dir):
    client, model = make_client([text("# A plan\n\n1. Do it")])
    cid, run_id = begun(client, project_dir, "plan it", plan_first=True)
    wait_run(client, cid, run_id)
    assert "tell_user" not in str(model.tool_args[0]) + model.calls[0][0]["content"]
    assert asked_in_words(False) in model.calls[0][0]["content"]


@pytest.mark.parametrize("words", [ANSWER_NOW, asked_in_words(True)])
def test_the_told_words_name_the_tool(words):
    assert "with tell_user" in words


def test_a_native_cli_tells_the_user_too(claude_app, wait_run, project_dir):  # noqa: F811
    client, provider, _model = claude_app(
        [{"koloni": "tell_user", "args": {"words": "Half done."}}, {"say": "All done."}]
    )
    cid, run_id = claude_start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert told(snap) == ["Half done.", "All done."] and not snap["questions"]
