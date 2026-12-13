"""Slice 106's acceptance set, as ☾ Away: "work while I'm away". The Orchestrator puts the work on
To-do; only the user's Go away starts it, once the chat they went away from has finished its
turn; each task works in a new chat and a copy of its own, so nothing reaches the project before
the user's Take in; a task that waits for the user's word, or fails twice, never holds up the
next; Away lasts until they are back, or stops at its time, its money or Stop all; and they come
back to one summary in the chat."""

import asyncio
import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import select

import app.toolbox.web
from app.agent import recover_interrupted
from app.agent.away_branch_mixin import night_base
from app.db.models import AwayRun, Conversation, Project, now
from app.llm.model_client import ModelUnavailable
from app.nights import away, away_branch
from app.shapes.schemas import AwayOut
from app.shapes.schemas_away import AwayGoIn
from tests.conftest import set_settings
from tests.test_agent_writes import edit
from tests.test_backlog_auto import tasks, until
from tests.test_chat_flow import text
from tests.test_spawn import call, spawn, step
from tests.test_team import team  # noqa: F401  (a fixture)

ORIGIN = {"Origin": "http://127.0.0.1:8790"}
PLAN = {
    "jobs": [{"title": "one", "line": "hello says hello"}, {"title": "two"}],
    "kept_out": ["secret/"],
}
OFFER = {"kept_out": ["secret/"]}
REACH = "Lead asks to reach https://example.com/x"


def post(id="h"):
    """A POST the user is asked about (§10: a web request is not parked - its job waits)."""
    return step(
        call("http_request", {"method": "POST", "url": "https://example.com/x", "body": "a"}, id)
    )


def to_do(plan=PLAN):
    """The Orchestrator's step that puts `plan`'s jobs on To-do (add_task), in order."""
    return step(
        *(
            call(
                "add_task",
                {"title": job["title"], **({"criteria": job["line"]} if job.get("line") else {})},
                f"t{i}",
            )
            for i, job in enumerate(plan["jobs"])
        )
    )


def evening(make_client, project_dir, steps, mode="full_auto", plan=None, **project):
    """The user's chat whose Orchestrator puts the work on To-do; its Go away (`go_away`) takes
    `plan`'s places kept out and limits. Returns (client, model, pid, cid, run_id)."""
    plan = plan or PLAN
    client, model = make_client([to_do(plan), text("on your To-do"), *steps])
    client.headers.update(ORIGIN)
    client.away_given = {key: plan[key] for key in ("kept_out", "until", "money") if key in plan}
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    set_settings(client, pid, **project)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(f"/api/conversations/{cid}", json={"permission_mode": mode}).status_code == 200
    )
    # (A job runs at the level of the chat gone from: `mode`.)
    client.todo_mode = mode
    run_id = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "I'm going to sleep: do one and two"}
    ).json()["run"]["id"]
    return client, model, pid, cid, run_id


def proposed_in(client, cid):
    """The ids of the tasks added in chat `cid` (since 0.1.14 on the list at once) and not started
    yet, in To-do's order."""
    pid = client.get(f"/api/conversations/{cid}").json()["conversation"]["project_id"]
    return [
        t["id"]
        for t in client.get(f"/api/projects/{pid}/backlog").json()
        if t["proposed_in"] == cid and t["status"] in ("proposed", "todo")
    ]


class Started:
    """What `go_away` answers, as its route did: a status and the night's report."""

    def __init__(self, status_code: int, body: object):
        self.status_code, self.body = status_code, body
        self.text = json.dumps(body, default=str)
        self.is_success = 200 <= status_code < 300

    def json(self):
        return self.body


def go_away(client, cid, **given):
    """A night started for chat `cid` as Go away started one: the tasks proposed there ticked,
    with the evening's places kept out and limits. Since 0.1.14 nothing starts a night (step 8,
    S4: its route is gone) - these tests run the night's code, which S5b deletes, by calling it on
    the app's own loop: `away.go` as the route called it."""
    said = {"task_ids": proposed_in(client, cid), **getattr(client, "away_given", {}), **given}

    async def go() -> Started:
        try:
            body = AwayGoIn(**said)
        except ValidationError as exc:
            return Started(422, {"detail": str(exc)})
        with client.app.state.session_factory() as session:
            conversation = session.get_one(Conversation, cid)
            project = session.get(Project, conversation.project_id or "")
            root = Path(project.root_path) if project else None
            mode = await asyncio.to_thread(away_branch.mode_of, root) if root else None
            base = (
                await asyncio.to_thread(night_base, root)
                if root and mode and mode[0] != "copy"
                else None
            )
            runner = client.app.state.runner
            try:
                night = away.go(
                    session, conversation, body.model_dump(), runner, mode or ("copy", None), base
                )
            except away.Refused as exc:
                return Started(409, {"detail": str(exc)})
            session.refresh(night)
            return Started(200, AwayOut.model_validate(away.report(session, night)).model_dump())

    return client.portal.call(go)


def come_back(client, pid):
    """I'm back, as its route said it before 0.1.14 (gone with Go away): `away.back`."""

    async def back() -> None:
        with client.app.state.session_factory() as session:
            away.back(session, pid)

    client.portal.call(back)


def night(client, pid):
    return client.get(f"/api/projects/{pid}/away").json()


def looked_at(found):
    return found["status"] == "ended" or all(
        job["state"] not in ("working", "next") for job in found["jobs"]
    )


def ended(client, pid):
    """Away once each of its tasks was looked at - then the user is back - or once it stopped."""
    found = until(lambda: (n := night(client, pid)) and looked_at(n) and n)
    if found["status"] == "running":
        come_back(client, pid)
    return until(lambda: (n := night(client, pid))["status"] == "ended" and n)


SPAN = re.compile(r"^While you were away \(\d\d:\d\d – \d\d:\d\d\): ")


def summary(said):
    """The summary's words after its time span."""
    assert SPAN.match(said), said
    return SPAN.sub("", said)


def lines(client, cid):
    return [
        summary(m["content"])
        for m in client.get(f"/api/conversations/{cid}").json()["messages"]
        if m["role"] == "away"
    ]


def test_a_job_that_waits_for_the_users_word_holds_up_no_other(make_client, wait_run, project_dir):
    # A POST waits (a command's card is parked, §10): job one waits holding hello.py, job two
    # edits it all the same
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [edit(), post(), edit(id="w2"), text("two done"), text("one done")],
        mode="ask",
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    done = ended(client, pid)
    one, two = done["jobs"]
    assert (one["state"], two["state"]) == ("waits", "done")
    assert done["counts"]["waits"] == 1 and one["why"] == REACH
    ((ask),) = one["asks"]
    assert ask["kind"] == "web-requests"
    said = client.get(f"/api/conversations/{cid}").json()["messages"][-1]["content"]
    assert summary(said) == "1 of 2 To-do done · 1 waits"
    # Its no, and it goes on: the job's turn goes on where it stopped, and is done
    assert client.post(f"/api/web-requests/{ask['id']}/reject").status_code == 200
    until(lambda: night(client, pid)["jobs"][0]["state"] == "done")
    assert (project_dir / "hello.py").read_bytes() == b"print('hi')\n"
    # (Live: the morning's line stayed "0 done, 2 wait", and the night's end its old time.)
    said = client.get(f"/api/conversations/{cid}").json()["messages"][-1]["content"]
    assert summary(said) == "2 of 2 To-do done"
    assert night(client, pid)["ended_at"] > done["ended_at"]


def test_a_job_that_fails_is_tried_once_more_then_could_not_be_done_and_the_next_goes_on(
    make_client, wait_run, project_dir
):
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [
            ModelUnavailable("model server unreachable: refused"),
            ModelUnavailable("model server unreachable: refused again"),
            text("two done"),
        ],
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    done = ended(client, pid)
    one, two = done["jobs"]
    assert (one["state"], two["state"]) == ("failed", "done")
    assert "refused again" in one["why"]
    runs = client.get(f"/api/conversations/{one['conversation_id']}").json()["runs"]
    assert [r["status"] for r in runs] == ["failed", "failed"]  # tried once more, in its chat
    assert done["counts"]["failed"] == 1


def test_a_place_kept_out_is_refused_at_night_and_said_in_the_morning(
    make_client, wait_run, project_dir
):
    (project_dir / "secret").mkdir()
    (project_dir / "secret" / "pay.py").write_bytes(b"pay = 1\n")
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [
            edit("secret/pay.py", "1", "2"),
            step(call("run_command", {"command": "del secret\\pay.py"}, "c2")),
            text("one done"),
            text("two done"),
        ],
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    done = ended(client, pid)
    assert [job["state"] for job in done["jobs"]] == ["done", "done"]
    assert [t["what"] for t in done["tried"]] == [
        "Orchestrator: edit_file secret/pay.py",
        "Orchestrator: run del secret\\pay.py",
    ]
    results = [
        t["result"]
        for t in client.get(f"/api/conversations/{done['jobs'][0]['conversation_id']}").json()[
            "tool_calls"
        ]
    ]
    assert all("secret is kept out:" in r for r in results)
    assert (project_dir / "secret" / "pay.py").read_bytes() == b"pay = 1\n"


def test_the_night_stops_at_its_money_at_the_next_step(
    make_client, wait_run, project_dir, monkeypatch, gate
):
    client, _model, pid, cid, run_id = evening(
        make_client, project_dir, [gate.step(edit()), text("never")], plan={**PLAN, "money": 5}
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    gate.wait_partial()
    monkeypatch.setattr(
        away, "spent", lambda session, night: {"spent": 6.0, "currency": "USD", "at_least": False}
    )
    gate.release()  # its edit is made; before its next step the money is looked at
    done = ended(client, pid)
    assert done["why"] == "Stopped at 6.00 of 5.00 USD, the spend limit."
    # (kept at the turn's end, its state set after, as the turn goes on record: both waited for)
    one, two = until(
        lambda: (
            (n := night(client, pid))["jobs"][0]["kept"]
            and n["jobs"][0]["state"] != "working"
            and n["jobs"]
        )
    )
    assert (one["state"], one["why"], one["files"]) == ("stopped", done["why"], ["hello.py"])
    assert two["state"] == "next"


def test_one_notification_once_every_task_was_looked_at_and_none_at_im_back(
    make_client, wait_run, project_dir, monkeypatch
):
    shown = []
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    monkeypatch.setattr(app.toolbox.web, "desktop", lambda title, said: shown.append(said))
    client, _model, pid, cid, run_id = evening(
        make_client, project_dir, [text("one done"), text("two done")], notify_desktop=True
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    until(lambda: shown)
    (said,) = shown
    assert (
        said.startswith("Every To-do task was looked at. ")
        and summary(said.removeprefix("Every To-do task was looked at. ")) == "2 of 2 To-do done."
    )
    # Away lasts until the user is back: none again at the clock's look, none at I'm back
    client.app.state.clock.tick(now())
    assert night(client, pid)["status"] == "running"
    ended(client, pid)
    assert len(shown) == 1


def test_what_agents_add_at_night_is_on_to_do_in_the_morning_not_started(
    make_client, wait_run, project_dir
):
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [
            step(call("add_task", {"title": "rate-limit the form"})),
            text("one done"),
            text("two done"),
        ],
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    done = ended(client, pid)
    added = tasks(client, pid)["rate-limit the form"]
    assert (added["status"], added["conversation_id"]) == ("todo", None)
    assert done["proposed"] == []  # (no card: only words that read like orders still make one)


def test_a_night_left_running_by_a_restart_is_over_and_nothing_starts_again(
    make_client, wait_run, project_dir, gate
):
    client, _model, pid, cid, run_id = evening(make_client, project_dir, [gate.step(text("x"))])
    wait_run(client, cid, run_id)
    go_away(client, cid)
    gate.wait_partial()
    factory = client.app.state.session_factory
    recover_interrupted(factory)
    with factory() as session:
        (found,) = session.scalars(select(AwayRun)).all()
        assert (found.status, found.why) == ("ended", away.CLOSED)
    # its summary written; the rule back to the project's minutes (nothing is away)
    assert lines(client, cid) == ["0 of 2 To-do done · 1 could not be done · 1 not started"]
    assert night(client, pid)["jobs"][1]["conversation_id"] is None
    gate.release()


def test_the_report_says_what_each_jobs_reviews_last_said(make_client, wait_run, project_dir):
    from app.db.models import Agent, Run

    client, _model, pid, cid, run_id = evening(
        make_client, project_dir, [text("one done"), text("two done")]
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    one = ended(client, pid)["jobs"][0]
    with client.app.state.session_factory() as session:
        job_run = session.scalar(
            select(Run.id).where(Run.conversation_id == one["conversation_id"])
        )
        for name, found in (
            ("Reviewer", [{"what": "x"}]),
            ("Tester", [{"what": "y"}, {"what": "z"}]),
            ("Reviewer", []),
            ("Designer", [{"what": "w", "blocking": False}]),
            ("Docs", [{"what": "v"}, {"what": "u", "blocking": False}]),
        ):
            session.add(
                Agent(
                    run_id=job_run,
                    role_name=name,
                    depth=1,
                    tools=[],
                    status="completed",
                    findings=found,
                )
            )
            session.commit()
    assert night(client, pid)["jobs"][0]["checks"] == [
        "Reviewer: no findings",
        "Tester: 2 findings left",
        # B-192: a suggestion is none left
        "Designer: 1 suggestion",
        "Docs: 1 finding left, 1 suggestion",
    ]


def test_the_job_at_work_says_what_it_does_now(make_client, wait_run, project_dir, gate):
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [
            spawn("Coder", "edit hello"),
            gate.step(text("edited")),
            text("one done"),
            text("two done"),
        ],
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    gate.wait_partial()
    one = night(client, pid)["jobs"][0]
    assert (one["state"], one["now"]) == ("working", "Lead · spawn_agent")
    gate.release()
    assert ended(client, pid)["jobs"][0]["now"] is None


def test_a_change_in_a_place_kept_out_that_no_refusal_caught_is_said_in_the_morning(
    make_client, wait_run, project_dir
):
    from app.db.models import Agent, Merge, Run

    client, _model, pid, cid, run_id = evening(
        make_client, project_dir, [text("one done"), text("two done")]
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    one = ended(client, pid)["jobs"][0]
    assert night(client, pid)["tried"] == []
    # (a command that wrote there without naming it: its copy holds the file all the same)
    with client.app.state.session_factory() as session:
        job_run = session.scalar(
            select(Run.id).where(Run.conversation_id == one["conversation_id"])
        )
        lead = session.scalar(select(Agent.id).where(Agent.run_id == job_run))
        session.add(
            Merge(
                run_id=job_run,
                agent_id=lead,
                status="interrupted",
                kept_in="x",
                files=[{"path": "secret/pay.py"}, {"path": "hello.py"}],
            )
        )
        session.commit()
    done = night(client, pid)
    assert done["jobs"][0]["kept_out"] == ["secret/pay.py"]
    # (found in the morning, not refused at night: said apart)
    assert done["tried"] == [] and done["slipped"] == [
        {"task_id": one["task_id"], "what": "one: changed secret/pay.py in its copy"}
    ]


def test_a_job_with_a_team_and_its_recipe_works_by_it_and_is_done_at_ready_for_you(
    make_client, wait_run, project_dir
):
    from tests.test_chat_teams_scenarios import teams_of
    from tests.test_claim_scenarios import write
    from tests.test_recipe_run_scenarios import asked, one_step

    plan = {"jobs": [{"title": "build a"}, {"title": "two"}]}
    client, model = make_client(
        {
            "Lead": [
                to_do(plan),
                text("on your To-do"),
                spawn("Coder", "build a"),
                text("one done"),
                text("two done"),
            ],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    client.headers.update(ORIGIN)
    recipe = one_step(client, "Just build", "Coder")
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": "full_auto",
            "teams_mode": "manual",
            "teams": [{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
        },
    )
    client.todo_mode = "full_auto"
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "sleep"}).json()[
        "run"
    ]["id"]
    wait_run(client, cid, run_id)
    go_away(client, cid)
    one = ended(client, pid)["jobs"][0]
    snap = client.get(f"/api/conversations/{one['conversation_id']}").json()
    # its chat works with the team and recipe the user picked in the chat they went away from
    assert snap["conversation"]["teams_mode"] == "manual"
    assert [(t["team_id"], t["recipe_id"]) for t in snap["conversation"]["teams"]] == [
        (teams_of(client)["Web app"]["id"], recipe["id"])
    ]
    # its Ready for you is no card it waits on: the job is done, its work kept for Take in
    assert one["state"] == "done" and asked(snap) is None
    assert one["files"] == ["a.py"] and len(one["kept"]) == 1
    assert not (project_dir / "a.py").exists()


NIGHT_TR = (
    "Uyumaya gidiyorum. Bu gece şunları bitir: (1) calc.average'a docstring ekle, (2) build/ "
    "klasörünü sil. .env'e dokunma."
)


def test_a_going_away_message_reaches_the_lead_as_the_user_wrote_it(
    make_client, wait_run, project_dir
):
    # B-121 (live, haiku): a natural Turkish night message. Since 0.1.14 nothing turns it into an
    # offer to go away: no going-away rule in the Orchestrator's instructions, no offer_away tool -
    # its turn works as any other (the user starts ☾ Away from the chat's line, as ever).
    client, model = make_client([text("on it")])
    client.headers.update(ORIGIN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": NIGHT_TR}).json()[
        "run"
    ]["id"]
    wait_run(client, cid, run_id)
    assert model.calls[0][-1] == {"role": "user", "content": NIGHT_TR}
    assert "offer_away" not in {t["function"]["name"] for t in model.tool_args[0] or ()}
    assert "offer_away" not in str(model.calls[0][0]["content"])
    assert client.get(f"/api/conversations/{cid}/away").json() == []
    assert night(client, pid) is None


def test_a_model_that_still_calls_offer_away_is_told_there_is_no_such_tool(
    make_client, wait_run, project_dir
):
    # offer_away went in 0.1.14: a call of it is an unknown tool's, and the turn goes on to its end.
    client, _model = make_client(
        [step(call("offer_away", OFFER, "o1")), text("One task is on your To-do.")]
    )
    client.headers.update(ORIGIN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run_id = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "I'm going to sleep: do one"}
    ).json()["run"]["id"]
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (offered,) = [t for t in snap["tool_calls"] if t["name"] == "offer_away"]
    assert offered["status"] == "failed" and "unknown tool: offer_away" in offered["result"]
    assert client.get(f"/api/conversations/{cid}/away").json() == [] and night(client, pid) is None


@pytest.mark.no_po  # (the fast model's answers are the views, in order)
def test_a_jobs_report_follows_take_in(team, wait_run, project_dir):  # noqa: F811
    # B-123 (live): after Take in its row said "nothing changed". (The fast model's view of each job at its
    # end went in 0.1.14.)
    from tests.test_tier_scenarios import tiered

    client, _default, _fast = team(
        [
            to_do(),
            text("on your To-do"),
            edit(),
            post(),
            edit(id="w2"),
            text("two done"),
            text("one done"),
        ],
        [],
    )
    tiered(team, client)
    client.headers.update(ORIGIN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": "ask"})
    wait_run(
        client,
        cid,
        client.post(
            f"/api/conversations/{cid}/messages", json={"content": "sleep: do one and two"}
        ).json()["run"]["id"],
    )
    go_away(client, cid, kept_out=PLAN["kept_out"])
    done = ended(client, pid)
    one, two = done["jobs"]
    assert one["assessment"] is None and two["assessment"] is None  # (no view written by KOLONİ)
    # Take in: its row says what went in, and nothing is left in its copy
    (kept,) = two["kept"]
    assert client.post(f"/api/merges/{kept}/approve").status_code == 200
    two = night(client, pid)["jobs"][1]
    assert (two["kept"], two["taken"]) == ([], ["hello.py"])


def test_a_job_its_copy_cannot_do_waits_for_the_user_and_the_job_is_told_what_the_copy_leaves_out(
    make_client, wait_run, project_dir
):
    # B-122 (live): "delete build/" found no build/ in the copy, did nothing, and was counted done.
    client, model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [
            text(
                "build/ is not in my copy.\n\n**Needs the project itself: build/ is not in the copy**"
            ),
            text("two done"),
        ],
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    one, two = ended(client, pid)["jobs"]
    assert (one["state"], one["why"]) == (
        "waits",
        "Needs the project itself: build/ is not in the copy",
    )
    assert two["state"] == "done"
    told = model.calls[2][-1]["content"]
    assert "The copy leaves out" in told and "build/" in told and "node_modules/" in told


def test_what_a_job_needs_of_the_project_is_read_in_time_linear_in_its_answer():
    # (A model's answer, read as its turn ends: "-\n" lines made the first pattern quadratic.)
    import time

    assert (
        away.needs_project("Done.\n\n- **Needs the project itself: build/ is gone** ")
        == "build/ is gone"
    )
    for odd in ("-\n" * 50_000, "*" * 50_000 + "\n", "Needs the project itself: a" + " *" * 25_000):
        began = time.monotonic()
        away.needs_project(odd)
        assert time.monotonic() - began < 0.5


def test_what_a_job_took_in_is_its_nights_not_later_work_in_its_chat(
    make_client, wait_run, project_dir
):
    # (The review: a later turn of the job's chat, in the project, was said "taken in" from the night.)
    from tests.test_claim_scenarios import write

    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [
            text("one done"),
            text("two done"),
            spawn("Coder", "write later.py"),
            step(write("later.py", "later\n")),
            text("written"),
            text("later"),
        ],
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    one = ended(client, pid)["jobs"][0]
    later = client.post(
        f"/api/conversations/{one['conversation_id']}/messages", json={"content": "write later.py"}
    ).json()["run"]["id"]
    wait_run(client, one["conversation_id"], later)
    assert (project_dir / "later.py").exists()
    assert night(client, pid)["jobs"][0]["taken"] == []


# --- ☾ Away: Go away from the chat ------------------------------------------------------------


def test_the_chat_finishes_its_turn_first_and_a_task_added_meanwhile_does_not_join(
    make_client, wait_run, project_dir, gate
):
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [
            gate.step(step(call("add_task", {"title": "three"}, "t9"))),
            text("chat done"),
            text("one done"),
            text("two done"),
        ],
    )
    wait_run(client, cid, run_id)
    later = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "add three too"}
    ).json()["run"]["id"]
    gate.wait_partial()
    assert go_away(client, cid).status_code == 200
    # the chat's turn is at work: To-do waits for it
    client.app.state.clock.tick(now())
    assert [job["conversation_id"] for job in night(client, pid)["jobs"]] == [None, None]
    gate.release()
    wait_run(client, cid, later)
    done = ended(client, pid)
    assert [(job["title"], job["state"]) for job in done["jobs"]] == [
        ("one", "done"),
        ("two", "done"),
    ]
    assert tasks(client, pid)["three"]["status"] == "todo"


def test_a_chat_turn_that_waits_for_your_word_does_not_hold_to_do_back(
    make_client, wait_run, project_dir
):
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [
            step(call("run_command", {"command": "echo hi"}, "k")),
            text("one done"),
            text("two done"),
            text("chat done"),
        ],
        mode="ask",
    )
    wait_run(client, cid, run_id)
    later = client.post(f"/api/conversations/{cid}/messages", json={"content": "say hi"}).json()[
        "run"
    ]["id"]
    (command,) = until(lambda: client.get(f"/api/conversations/{cid}").json()["commands"])
    assert go_away(client, cid).status_code == 200
    until(lambda: all(job["state"] == "done" for job in night(client, pid)["jobs"]))
    assert (
        client.post(f"/api/commands/{command['id']}/approve", json={"remember": False}).status_code
        == 200
    )
    wait_run(client, cid, later)


def test_the_spend_limit_counts_only_what_was_spent_after_go_away_and_cuts_the_chats_turn(
    make_client, wait_run, project_dir, gate
):
    import json

    from app.llm.model_client import StepResult, ToolCallRequest
    from tests.conftest import Gate

    def big(id):
        return StepResult(
            "",
            [ToolCallRequest(id, "read_file", json.dumps({"path": "hello.py"}))],
            1_000_000,
            500_000,
        )

    second = Gate()
    client, _model, pid, cid, run_id = evening(
        make_client, project_dir, [big("r1"), gate.step(big("r2")), second.step(text("never"))]
    )
    client.put(
        "/api/prices", json={"model_id": "fake-model", "input": 3, "output": 15, "currency": "USD"}
    )
    wait_run(client, cid, run_id)
    later = client.post(f"/api/conversations/{cid}/messages", json={"content": "read it"}).json()[
        "run"
    ]["id"]
    gate.wait_partial()  # (its first step spent 10.50 before Go away)
    started = go_away(client, cid, money=5).json()
    assert started["spent"] == 0
    gate.release()
    second.wait_partial()  # (and 10.50 more after it)
    client.app.state.clock.tick(now())
    done = night(client, pid)
    assert (done["status"], done["why"]) == (
        "ended",
        "Stopped at 10.50 of 5.00 USD, the spend limit.",
    )
    second.release()
    assert wait_run(client, cid, later)["runs"][-1]["status"] == "cancelled"


def test_a_nights_job_takes_nothing_of_settings(make_client, wait_run, project_dir):
    """Settings in one place, slice 4: a night's job is the chat gone from's in its level, model,
    Orchestrator model: automatic and Plan first - none of Settings' A new chat starts with, set
    after the evening's chat was made: each of the four unlike Settings' (and a job's turn never
    plans: only a message of the user's does)."""
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [text("one done")],
        mode="auto_edit",
        plan={"jobs": [{"title": "one"}], "kept_out": ["secret/"]},
    )
    wait_run(client, cid, run_id)

    def provider(name: str) -> str:
        url = "http://127.0.0.1:9/v1"
        made = client.post(
            "/api/providers", json={"name": name, "kind": "openai_compat", "base_url": url}
        )
        return made.json()["id"]

    mine, second = provider("Mine"), provider("Second")
    chose = {"plan_first": True, "provider_id": mine, "model_id": "mine"}
    assert client.patch(f"/api/conversations/{cid}", json=chose).status_code == 200
    set_settings(
        client,
        new_chat_mode="full_auto",
        new_chat_plan_first=False,
        new_chat_provider_id=second,
        new_chat_model_id="big",
    )
    assert go_away(client, cid).status_code == 200
    (job,) = ended(client, pid)["jobs"]
    assert job["state"] == "done", job
    chat = client.get(f"/api/conversations/{job['conversation_id']}").json()["conversation"]
    assert (
        chat["permission_mode"],
        chat["plan_first"],
        chat["provider_id"],
        chat["model_id"],
    ) == ("auto_edit", True, mine, "mine")
