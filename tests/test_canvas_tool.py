"""The Canvas as the Orchestrator and the page reach it (0.2.6): the tool `canvas`, what is told of
it, and the page's routes. What a change does is `tests/test_canvas.py`'s."""

import json

import pytest

from app.agent import canvas_tool
from app.canvas import apply
from app.told.orchestrator import PLAN_MAP, STEPS_PROMPT
from app.toolbox.tools_at_work import CANVAS_SCHEMA
from tests.keyed import OWN
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import text
from tests.test_claim_scenarios import setup
from tests.test_plain_chat_scenarios import plain, say
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import call, step
from tests.test_spec_and_plan import WAYS
from tests.test_update_plan import names

KEY = "sk-ant-api03-" + "q" * 40
OFFERS = {"id": "offers", "text": f"| Carrier | Price |\n|---|---|\n| {KEY} | 62 |"}


def draws(id="c1", **args):
    return step(call("canvas", args, id))


def read(client, cid):
    return client.get(f"/api/conversations/{cid}/canvas").json()


def change(client, cid, headers=OWN, **patch):
    return client.patch(f"/api/conversations/{cid}/canvas", json=patch, headers=headers)


@pytest.fixture
def drawn(make_client, wait_run, project_dir):
    """A chat whose Orchestrator read, drew two things and was refused once."""
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                draws("read"),
                draws(
                    "drew",
                    put=[
                        OFFERS | {"by": "user"},
                        {"id": "pick", "text": "Ak is cheapest", "near": "offers"},
                    ],
                ),
                draws("bad", put=[{"id": "ok", "text": "x"}, {"id": "a", "near": "step:3"}]),
                text("It is on the Canvas."),
                text("I see."),
            ]
        },
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return client, model, cid, snap


def test_the_orchestrator_draws_and_reads_what_the_user_did(drawn, wait_run):
    client, model, cid, snap = drawn
    lead = model.calls_of["Lead"]
    empty = tool_result(lead[1], "read")
    assert empty.startswith(canvas_tool.EMPTY) and '"from": "offers"' in empty
    told = tool_result(lead[2], "drew")
    assert '- pick: text, near offers "Ak is cheapest"' in told and "user's" not in told
    bad = tool_result(lead[3], "bad")
    assert bad.startswith("error: nothing was changed: a: ") and canvas_tool.WRITTEN in bad
    now = read(client, cid)
    assert [(one["id"], one["by"]) for one in now["things"]] == [
        ("offers", "model"),
        ("pick", "model"),
    ]
    assert (now["seq"], now["undo"], now["redo"]) == (1, True, False) and snap["canvas_seq"] == 1
    # The secret is on no record: not on the Canvas, not in the call.
    call_ = next(one for one in snap["tool_calls"] if "offers" in one["arguments"])
    assert KEY not in json.dumps([now, call_["arguments"]])
    assert json.loads(call_["arguments"])["put"][0]["text"].count("\n") == 2
    events = client.get(f"/api/conversations/{cid}/events", params={"once": True}).text
    assert events.count("event: canvas.changed") == 1

    # The user writes one and moves another; the next answer is told that things are there, and
    # reads whose they are. What the user typed stays so, and the model alone is shown it masked.
    moved = change(
        client,
        cid,
        put=[{"id": "mine", "text": "a\nsecret: patience"}, {"id": "pick", "at": [9, 9]}],
    )
    assert moved.status_code == 200 and moved.json()["seq"] == 2
    assert "secret: patience" in json.dumps(read(client, cid))
    model.by_agent["Lead"][:0] = [draws("again")]
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "and now?"}).json()
    wait_run(client, cid, run["run"]["id"])
    first, last = lead[-2], lead[-1]
    assert canvas_tool.HOLDS in first[0]["content"]
    assert all(canvas_tool.HOLDS not in sent[0]["content"] for sent in lead[:4])
    told = tool_result(last, "again")
    assert "- mine: text (the user's):\n    a\n    secret: ***" in told
    assert "- pick: text (the user placed it), at [9, 9]:\n" in told


def test_only_the_orchestrator_has_it(make_client, wait_run, project_dir):
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "look"}, "s1")),
                text("x"),
            ],
            "Coder": [draws("no", put=[{"id": "a", "text": "x"}]), text("done")],
        },
    )
    wait_run(client, cid, run_id)
    assert "only the Orchestrator's" in tool_result(model.calls_of["Coder"][1], "no")
    offered = [names(tools) for tools in model.tool_args]
    assert sum("canvas" in one for one in offered) == len(model.calls_of["Lead"])
    assert read(client, cid) == {"seq": 0, "things": [], "undo": False, "redo": False}


def test_a_chat_with_no_folder_and_a_plan_turn_have_it(make_client, wait_run, project_dir):
    client, model = make_client([draws("a", put=[{"id": "a", "text": "x"}]), text("ok")])
    cid = plain(client)
    wait_run(client, cid, say(client, cid))
    assert [one["id"] for one in read(client, cid)["things"]] == ["a"]

    client, model = make_client([draws("a", put=[{"id": "a", "text": "x"}]), text("the plan")])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"plan_first": True}, headers=OWN)
    wait_run(client, cid, say(client, cid))
    assert PLAN_MAP in model.calls[0][0]["content"]
    assert [one["id"] for one in read(client, cid)["things"]] == ["a"]


def test_a_change_answers_with_what_it_touched_and_what_the_user_did_since(drawn, wait_run):
    client, model, cid, _snap = drawn
    title = {"id": "g", "title": "Mine (the user's)"}
    model.by_agent["Lead"][:0] = [
        draws("two", put=[title, {"id": "third", "text": "x"}]),
        draws("three", put=[{"id": "third", "text": "y"}], remove=["g"]),
    ]
    change(client, cid, put=[{"id": "pick", "text": "Not Ak"}], laid={"offers": [0, 0]})
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()
    wait_run(client, cid, run["run"]["id"])
    lead = model.calls_of["Lead"]
    assert tool_result(lead[-2], "two") == (
        "Done; the user sees it.\nYou put:\n"
        '- g: group "Mine (the user\'s)"\n- third: text "x"\n'
        "The user changed since you last drew:\n"
        '- pick: text (changed by the user), near offers "Not Ak"'
    )
    assert tool_result(lead[-1], "three") == (
        'Done; the user sees it.\nYou put:\n- third: text "y"\nOff the Canvas now: g.'
    )


def test_the_work_s_boxes_go_by_the_names_the_orchestrator_has_for_them(
    make_client, wait_run, project_dir
):
    steps = [{"id": n, "step": f"part {n}", "status": "pending"} for n in (1, 2, 3)]
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("update_plan", {"steps": steps}, "p1")),
                step(call("spawn_agent", {"role": "Coder", "task": "t"}, "s1")),
                draws(
                    "put",
                    put=[
                        {"id": "ship", "title": "Shipping"},
                        {"id": "over", "title": "Done", "holds": "done"},
                        {"id": "step:3", "in": "ship", "mark": True},
                        {"id": "agent:Coder", "at": [300, 0]},
                    ],
                ),
                draws("words", put=[{"id": "step:3", "text": "done already"}]),
                draws("none", put=[{"id": "step:9", "in": "ship"}]),
                draws("back", put=[{"id": "agent:Coder", "at": None}]),
                draws("there", put=[{"id": "agent:Coder", "at": [300, 0]}]),
                text("It is arranged."),
                text("I see."),
                text("Going on."),
            ],
            "Coder": [text("done")],
        },
    )
    snap = wait_run(client, cid, run_id)
    lead = model.calls_of["Lead"]
    told = {one: tool_result(lead[3 + i], one) for i, one in enumerate(["put", "words", "none"])}
    told["back"] = tool_result(lead[6], "back")
    assert "- step:3: box of the work, in ship, marked" in told["put"]
    assert f"- over: group, {canvas_tool.FILLS} done" in told["put"]
    assert told["words"].startswith("error: nothing was changed: step:3: what it says is KOLONİ's")
    assert "no box 'step:9'. Its boxes: agent:Coder, step:1, step:2, step:3" in told["none"]
    assert told["back"] == "Done; the user sees it."  # (it is on the map: not off the Canvas)
    # Kept by the ids their nodes have on the page: the request's first answer, the agent.
    coder = next(one["id"] for one in snap["agents"] if one["depth"])
    boxes = [one for one in read(client, cid)["things"] if ":" in one["id"]]
    assert boxes == [
        {"id": f"step:{run_id}:3", "in": "ship", "mark": True, "placed_by": "model"},
        {"id": f"agent:{coder}", "at": [300, 0], "placed_by": "model"},
    ]
    # The user puts one back and another elsewhere, and the next answer reads it.
    change(
        client,
        cid,
        put=[
            {"id": f"agent:{coder}", "at": None},
            {"id": f"step:{run_id}:1", "at": [0, 400]},
            {"id": f"goal:{run_id}", "at": [0, 900]},
        ],
    )
    model.by_agent["Lead"][:0] = [draws("again")]
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "and now?"}).json()
    wait_run(client, cid, run["run"]["id"])
    told = tool_result(model.calls_of["Lead"][-1], "again").split("\n\n")[0]
    assert "- step:1: box of the work (the user placed it), at [0, 400]" in told
    assert "agent:" not in told and "goal:" not in told
    # With boxes of the work alone nothing is drawn: no later turn is told that there is.
    assert canvas_tool.HOLDS in model.calls_of["Lead"][-1][0]["content"]
    gone = client.patch(
        f"/api/conversations/{cid}/canvas", json={"remove": ["ship", "over"]}, headers=OWN
    )
    assert all(":" in one["id"] for one in gone.json()["things"])
    # (Its group gone, the third is marked still.)
    assert gone.json()["things"][0] == {"id": f"step:{run_id}:3", "mark": True}
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()
    wait_run(client, cid, run["run"]["id"])
    assert canvas_tool.HOLDS not in model.calls_of["Lead"][-1][0]["content"]


def test_a_new_list_of_steps_takes_over_no_mark_of_the_old_one(make_client, wait_run, project_dir):
    def lists(words, id):
        rows = [
            {"id": n, "step": f"{words} {n}", "status": "inProgress" if n == 1 else "pending"}
            for n in (1, 2, 3)
        ]
        return step(call("update_plan", {"steps": rows}, id))

    marks = [{"id": "step:3", "mark": True}, {"id": "note", "text": "x"}]
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                lists("part", "p1"),
                draws("mark", put=marks),
                lists("part", "p2"),
                draws("still"),
                lists("other", "p3"),
                draws("gone"),
                text("done"),
            ]
        },
    )
    wait_run(client, cid, run_id)
    lead = model.calls_of["Lead"]
    assert "- step:3: box of the work, marked" in tool_result(lead[4], "still")
    assert "- step:" not in tool_result(lead[6], "gone").split("\n\n")[0]
    assert [one["id"] for one in read(client, cid)["things"]] == ["note"]


def shows(client, cid, model, wait_run, *args):
    """The answers to these `show` calls, made in one turn of the chat, and what the page heard."""
    heard, said = [], f"s{len(model.calls_of['Lead'])}-"
    bus = client.app.state.bus
    bus.emit_transient = lambda _cid, kind, payload: (
        heard.append(payload) if kind == "canvas.show" else None
    )
    model.by_agent["Lead"][:0] = [draws(f"{said}{n}", **each) for n, each in enumerate(args)]
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "show me"}).json()
    wait_run(client, cid, run["run"]["id"])
    last = model.calls_of["Lead"][-1]
    return [tool_result(last, f"{said}{n}") for n in range(len(args))], heard


def test_it_takes_the_user_to_places_of_the_chat_and_says_what_it_can(
    drawn, wait_run, project_dir, monkeypatch
):
    client, model, cid, _snap = drawn
    (project_dir / "notes").mkdir()
    (project_dir / "notes" / "trip.md").write_text("# Trip", encoding="utf-8")
    there = [
        {"id": "pick", "say": f"Cheapest,\nby <b>62</b> {KEY}"},
        {"id": "file:notes/trip.md", "say": "The plan."},
        {"id": "changes"},
    ]
    # Nobody has the chat open: it is told so, and nothing is kept to open later.
    (said,), heard = shows(client, cid, model, wait_run, {"show": there})
    assert said == canvas_tool.NOBODY and heard == []

    monkeypatch.setattr(client.app.state.bus, "watching", lambda _cid: True)
    new = {"id": "new", "text": "# Day 1\nthe ferry"}
    arrow = {"id": "to", "from": "new", "to": "pick"}
    answers, heard = shows(
        client, cid, model, wait_run, {"show": there}, {"put": [new, arrow]}, {"put": [new]}
    )
    assert answers[0] == canvas_tool.TAKEN and answers[1].startswith("Done; the user sees it.")
    shown, drew = heard  # (a thing that is there already is no news)
    assert [one["id"] for one in shown["places"]] == ["drawn:pick", "file:notes/trip.md", "changes"]
    says = [one["say"] for one in shown["places"]]
    assert says[0].startswith("Cheapest, by <b>62</b> ") and says[1:] == [
        "The plan.",
        "What changed",
    ]
    assert drew == {"places": [{"id": "drawn:new", "say": "Day 1 the ferry"}], "drawn": True}
    calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    assert KEY not in json.dumps([heard, calls])
    # One thing drawn and shown in the same call.
    (said,), heard = shows(
        client,
        cid,
        model,
        wait_run,
        {"put": [{"id": "late", "text": "x"}], "show": [{"id": "late", "say": "Here."}]},
    )
    assert said.startswith(f"Done; the user sees it.\n{canvas_tool.TAKEN}\nYou put:")
    assert heard == [{"places": [{"id": "drawn:late", "say": "Here."}]}]


@pytest.mark.parametrize(
    "place",
    [
        "nothing",
        "step:9",
        "agent:Nobody",
        "https://example.com",
        "to",  # an arrow
        "file:gone.md",
        "file:.env",
        "file:../outside.md",
        "file:/etc/passwd",
        "file:C:\\Windows\\win.ini",
        "file:https://example.com/a.md",
        "file:.koloni/worktrees/a/x.md",
        "file:",
        "file:a\0b",
    ],
)
def test_a_place_that_is_not_the_chat_s_is_refused_and_nothing_is_done(
    drawn, wait_run, project_dir, place
):
    client, model, cid, _snap = drawn
    (project_dir / ".env").write_text("A=1", encoding="utf-8")
    (project_dir / ".koloni" / "worktrees" / "a").mkdir(parents=True)
    (project_dir / ".koloni" / "worktrees" / "a" / "x.md").write_text("x", encoding="utf-8")
    (project_dir.parent / "outside.md").write_text("x", encoding="utf-8")
    change(client, cid, put=[{"id": "to", "from": "offers", "to": "pick"}])
    args = {"put": [{"id": "new", "text": "x"}], "show": [{"id": "pick"}, {"id": place}]}
    (said,), heard = shows(client, cid, model, wait_run, args)
    assert said.startswith("error: nothing was changed: ") and heard == []
    assert "new" not in [one["id"] for one in read(client, cid)["things"]]


def test_every_fault_of_a_call_is_told_and_a_taken_one_says_what_lies_under_what(
    make_client, wait_run, project_dir
):
    chart = {"file": "../x.csv", "as": "pie", "y": ["a"]}
    bad = {
        "add": [1],
        "put": [
            {"id": "a", "text": 3},
            {"id": "c", "chart": chart},
            {"id": "agent:No 2"},
            {"id": "agent:No 3"},
        ],
        "show": [{"id": "a"}, {"id": "nowhere"}, {"id": "c", "say": 3}],
    }
    big = {"id": "library-journey", "text": "x", "at": [0, 0], "size": [400, 300]}
    under = {"id": "done-work", "title": "Done", "at": [380, 20], "size": [300, 40]}
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {"Lead": [draws("bad", **bad), draws("good", put=[big, under]), text("ok")]},
    )
    wait_run(client, cid, run_id)
    lead = model.calls_of["Lead"]
    told = tool_result(lead[1], "bad").split(canvas_tool.WRITTEN)[0]
    for fault in (
        "canvas takes put, remove and show, not add",
        "a: text is words",
        "c: '../x.csv' is a secret, or not in the project",
        "c: a chart's as is line",
        "the work has no box 'agent:No 2', 'agent:No 3'. Its boxes: none yet",
        "show: there is no 'nowhere'",
        "c: say is one sentence",
    ):
        assert fault in told, told
    assert "there is no 'a'" not in told and "there is no 'c'" not in told
    told = tool_result(lead[2], "good")
    assert "done-work: its size is [300, 80], 80 is the least." in told
    assert "Measured: done-work lies under library-journey." in told


def test_of_one_put_twice_the_last_word_stands(make_client, wait_run, project_dir):
    small = {"id": "a", "text": "x", "size": [10, 10]}
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {"Lead": [draws("twice", put=[small, {"id": "a", "size": None}]), text("ok")]},
    )
    wait_run(client, cid, run_id)
    told = tool_result(model.calls_of["Lead"][1], "twice")
    assert told.startswith("Done") and "size" not in told and told.count("- a: text") == 1


def test_a_chat_with_no_folder_shows_what_it_drew(make_client, wait_run, monkeypatch):
    drew = {"put": [{"id": "a", "text": "x"}], "show": [{"id": "a"}]}
    client, model = make_client(
        [draws("a", **drew), draws("f", show=[{"id": "file:a.md"}]), text("ok")]
    )
    monkeypatch.setattr(client.app.state.bus, "watching", lambda _cid: True)
    cid = plain(client)
    wait_run(client, cid, say(client, cid))
    assert canvas_tool.TAKEN in tool_result(model.calls[1], "a")
    assert "this chat has no folder" in tool_result(model.calls[2], "f")


def test_a_text_sent_with_a_title_has_it_as_its_heading(make_client, wait_run, project_dir):
    titled = {"id": "a", "title": f"Ferries\n{KEY}", "text": "| A |\n|---|"}
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                draws("one", put=[titled, {"id": "g", "title": "Group"}]),
                draws("same", put=[{"id": "b", "title": "Plan", "text": "## Plan\n\nx"}]),
                draws("group", put=[{"id": "g", "title": "G", "text": "x"}]),
                text("ok"),
            ]
        },
    )
    snap = wait_run(client, cid, run_id)
    a, g, b = read(client, cid)["things"]
    assert a["text"].startswith("### Ferries ") and a["text"].endswith("\n\n| A |\n|---|")
    assert "title" not in a and g["title"] == "Group" and b["text"] == "## Plan\n\nx"
    # A group stays one: words are no part of it.
    assert "nothing was changed: g: " in tool_result(model.calls_of["Lead"][3], "group")
    kept = next(one for one in snap["tool_calls"] if "Ferries" in one["arguments"])
    assert KEY not in json.dumps([a, kept["arguments"], kept["result"]])


@WAYS
def test_a_cli_has_it_too(chat, kind, native):  # noqa: F811
    if (kind, native) == ("claude", True):
        return  # (its stand-in makes no call to KOLONİ's server)
    way = "koloni" if kind == "codex" else "call"
    args = {"put": [{"id": "a", "text": "x"}]}
    chat.stand.plan([{way: "canvas", "args": args}, {"say": "Done."}])
    (kept,) = [one for one in chat("draw it")["tool_calls"] if one["name"] == "canvas"]
    assert kept["status"] == "succeeded" and "- a: text" in kept["result"], kept


def test_what_it_is_told_is_short():
    told = CANVAS_SCHEMA["function"]["description"]
    assert len(told) <= 700
    start = STEPS_PROMPT.index("Numbers that change as the work goes on")
    sentence = STEPS_PROMPT[start : STEPS_PROMPT.index("When a check")]
    assert "canvas" in sentence and len(sentence) <= 360
    assert len(canvas_tool.HOLDS) <= 60
    # What it says of how a thing is written is so.
    rows = [line.split(": {", 1) for line in canvas_tool.WRITTEN.splitlines() if ': {"id"' in line]
    shown = [json.JSONDecoder().raw_decode("{" + rest)[0] for _what, rest in rows]
    assert len(apply({}, {"put": [*shown, {"id": "choice", "text": "x"}]}, "model")) == 7


def test_the_page_changes_undoes_and_redoes(drawn):
    client, _model, cid, _snap = drawn
    way = f"/api/conversations/{cid}/canvas"
    forged = {"id": "mine", "text": "note", "by": "model"}
    now = change(client, cid, put=[forged], laid={"pick": [300, 0]}).json()
    assert now["things"][-1] == {"id": "mine", "text": "note", "by": "user"}
    assert now["things"][1]["at"] == [300, 0] and now["things"][1]["placed_by"] == "model"
    back = client.post(f"{way}/undo", headers=OWN).json()
    assert len(back["things"]) == 2 and back["undo"] and back["redo"]
    assert client.post(f"{way}/redo", headers=OWN).json()["things"] == now["things"]
    assert client.post(f"{way}/redo", headers=OWN).status_code == 409
    bad = change(client, cid, remove=["nobody"])
    assert bad.status_code == 422 and "nobody" in bad.json()["detail"]
    assert client.get(f"/api/conversations/{cid}").json()["canvas_seq"] == 4


def test_only_kolonis_own_page_changes_it_and_only_in_a_chat_that_is_there(drawn):
    client, _model, cid, _snap = drawn
    thing = [{"id": "a", "text": "x"}]
    client.headers.pop("Origin")  # (`setup`'s)
    for headers in ({}, {"Origin": "http://evil.example"}):
        assert change(client, cid, headers=headers, put=thing).status_code == 403
        undo = client.post(f"/api/conversations/{cid}/canvas/undo", headers=headers)
        assert undo.status_code == 403
    assert change(client, "0" * 32, put=thing).status_code == 404
    assert client.get(f"/api/conversations/{'0' * 32}/canvas").status_code == 404
    client.headers.pop("X-KOLONI-Key")
    assert client.get(f"/api/conversations/{cid}/canvas").status_code == 401
    assert change(client, cid, put=thing).status_code == 401


def test_it_goes_with_its_chat(drawn, project_dir):
    client, _model, cid, _snap = drawn
    (project_dir / "a.csv").write_text("n\n1\n")
    change(client, cid, put=[{"id": "c", "chart": {"file": "a.csv", "as": "line", "y": ["n"]}}])
    assert client.get(f"/api/conversations/{cid}/canvas/c/reading").json()["total"] == 1
    assert client.patch(f"/api/conversations/{cid}", json={"archived": True}).status_code == 200
    gone = client.post("/api/conversations/delete", json={"ids": [cid]}, headers=OWN).json()
    assert gone["refused"] == [], gone
    with client.app.state.session_factory() as session:
        for table in ("canvas_revisions", "canvas_readings"):
            rows = session.connection().exec_driver_sql(f"SELECT count(*) FROM {table}")
            assert rows.scalar() == 0, table
