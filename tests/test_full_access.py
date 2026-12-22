"""Full access (0.2.1's `k-tam-erisim`): a second permission level above Full auto, picked per chat
from the app's own page - no judge, no card, no push question, KOLONİ's file tools open what Full
auto never opens. Its gates (who may raise a chat to it, when, and where it never starts), the judge
it skips in THAT chat only, and the push that goes without the question while a secret KOLONİ knows
still stops it. The limits it keeps and a CLI's own tools: `test_full_access_kept.py`."""

import pytest
from sqlalchemy import select

from app import levels
from app.agent.risk_judge_mixin import JUDGE_OFF
from app.api.conversations import ABOVE_SHOWN, LEVEL_WHILE_NATIVE
from app.db.judge_models import JudgedRead
from app.db.models import Conversation, Run
from app.levels import ELEVATED, NOT_JUDGED
from app.nights.decisions import _read_row, _went_on
from app.toolbox.tools_at_work import GIT_ASKED, GIT_FULL_ACCESS
from tests.fakes import Script
from tests.keyed import NO_ORIGIN, OWN
from tests.test_agent_commands import HARMS, cmd
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go, said
from tests.test_judge_scenarios import judged, judging  # noqa: F401  (a fixture)
from tests.test_mcp_scenarios import LONG, calls, events, give, server
from tests.test_outside_read_full_auto import read
from tests.test_push_judge import commit, pushed  # noqa: F401  (a fixture)
from tests.test_push_leave import origin_has
from tests.test_spawn import begin, call, step
from tests.test_take_in_scenarios import needs_git
from tests.test_web_tool_scenarios import Net, results, setup

FULL = "full_access"


def chat(client, project_dir, headers=OWN, **body):
    """A project and a chat made in it (`body`: what the page picked), as the server made it."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    made = client.post(f"/api/projects/{pid}/conversations", json=body or None, headers=headers)
    assert made.status_code == 201, made.text
    return pid, made.json()


def level(client, cid, mode, headers=OWN):
    return client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": mode}, headers=headers
    )


def elevated(monkeypatch):
    monkeypatch.setattr(levels, "elevated", lambda: True)


# --- the gates --------------------------------------------------------------------------------


def native_provider(client):
    made = client.post(
        "/api/providers", json={"name": "Native", "kind": "claude_cli", "mode": "native"}
    )
    assert made.status_code == 201, made.text
    return made.json()


def test_raising_a_chat_to_full_access_is_the_app_s_own_page_s_alone(make_client, project_dir):
    """Gate 1: a command an agent runs against the app's address says nothing of where it is
    from - it may lower a chat, never raise it."""
    client, _ = make_client([])
    _pid, made = chat(client, project_dir)
    for headers in (NO_ORIGIN, {"Origin": "http://evil.example"}):
        refused = level(client, made["id"], FULL, headers)
        assert refused.status_code == 403, refused.text
    raised = level(client, made["id"], FULL)
    assert (raised.status_code, raised.json()["permission_mode"]) == (200, FULL)
    lowered = level(client, made["id"], "full_auto", NO_ORIGIN)
    assert (lowered.status_code, lowered.json()["permission_mode"]) == (200, "full_auto")


def test_a_new_chat_asked_at_full_access_from_no_page_starts_at_full_auto(make_client, project_dir):
    """Gate 1 and 4: a new chat - Settings saying Full access, the request too - made by a
    request that says nothing of where it is from starts at Full auto; from the page, as asked."""
    client, _ = make_client([])
    assert client.patch("/api/settings", json={"new_chat_mode": FULL}, headers=OWN).is_success
    pid, own = chat(client, project_dir, permission_mode=FULL)
    assert own["permission_mode"] == FULL
    for body in (None, {"permission_mode": FULL}):
        made = client.post(f"/api/projects/{pid}/conversations", json=body, headers=NO_ORIGIN)
        assert made.json()["permission_mode"] == "full_auto", made.text


@pytest.mark.parametrize(("start", "to"), [("full_auto", FULL), (FULL, "full_auto")])
def test_no_level_change_while_a_cli_works_with_its_own_tools(make_client, project_dir, start, to):
    """Gate 2: its CLI's session holds the level it began at - either way, 409 until it stops."""
    client, _ = make_client([])
    _pid, made = chat(client, project_dir, permission_mode=start)
    client.app.state.runner._native[made["id"]] = 1
    try:
        held = level(client, made["id"], to)
        assert (held.status_code, held.json()["detail"]) == (409, LEVEL_WHILE_NATIVE)
    finally:
        client.app.state.runner._native.pop(made["id"])
    assert level(client, made["id"], to).json()["permission_mode"] == to


def test_a_message_sent_from_a_box_that_showed_full_auto_is_refused_in_a_full_access_chat(
    make_client, project_dir
):
    """Gate 3: the chat was raised meanwhile (another tab) - nothing is taken."""
    client, model = make_client([text("never")])
    _pid, made = chat(client, project_dir, permission_mode=FULL)
    sent = client.post(
        f"/api/conversations/{made['id']}/messages",
        json={"content": "rm -rf build", "shown_level": "full_auto"},
        headers=OWN,
    )
    said_ = ABOVE_SHOWN.format(now="Full access", shown="Full auto")
    assert (sent.status_code, sent.json()["detail"]) == (409, said_)
    assert model.calls == []


def test_full_access_is_refused_where_koloni_runs_elevated(make_client, project_dir, monkeypatch):
    """KOLONİ as administrator (root): every way to Full access says why; a default saved before
    starts a new chat at Full auto; the page is told (`elevated`)."""
    client, _ = make_client([])
    assert client.patch("/api/settings", json={"new_chat_mode": FULL}, headers=OWN).is_success
    elevated(monkeypatch)
    pid, made = chat(client, project_dir)
    assert made["permission_mode"] == "full_auto"
    asked = client.post(
        f"/api/projects/{pid}/conversations", json={"permission_mode": FULL}, headers=OWN
    )
    assert (asked.status_code, asked.json()["detail"]) == (409, ELEVATED)
    raised = level(client, made["id"], FULL)
    assert (raised.status_code, raised.json()["detail"]) == (409, ELEVATED)
    setting = client.patch("/api/settings", json={"new_chat_mode": FULL}, headers=OWN)
    assert (setting.status_code, setting.json()["detail"]) == (409, ELEVATED)
    assert client.get("/api/settings").json()["elevated"] is True
    provider = client.get("/api/providers").json()[0]
    row = client.patch(
        f"/api/providers/{provider['id']}", json={"options": {"level": FULL}}, headers=OWN
    )
    assert row.status_code == 422 and ELEVATED in row.text


def test_a_providers_default_is_read_once_as_the_user_opens_a_chat_on_its_model(
    make_client, project_dir
):
    """CLI plan §5a: a provider's own Full access starts a chat the user opens from the page on its
    model (over Settings' Full auto); never one made from no page; the chat's own word after."""
    client, _ = make_client([])
    provider = native_provider(client)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    saved = client.patch(
        f"/api/providers/{provider['id']}", json={"options": {"level": FULL}}, headers=OWN
    )
    assert saved.status_code == 200 and saved.json()["options"] == {"level": FULL}, saved.text
    body = {"provider_id": provider["id"]}
    own = client.post(f"/api/projects/{pid}/conversations", json=body, headers=OWN).json()
    assert own["permission_mode"] == FULL
    elsewhere = client.post(f"/api/projects/{pid}/conversations", json=body, headers=NO_ORIGIN)
    assert elsewhere.json()["permission_mode"] == "full_auto"
    lowered = level(client, own["id"], "full_auto")
    again = client.patch(
        f"/api/conversations/{own['id']}", json={"provider_id": provider["id"]}, headers=OWN
    )
    assert lowered.is_success and again.json()["permission_mode"] == "full_auto"
    # (another of its settings saved: the row keeps its word; Full auto is a word of its own)
    kept = client.patch(f"/api/providers/{provider['id']}", json={"options": {}}, headers=OWN)
    assert kept.json()["options"] == {"level": FULL}, kept.text
    off = client.patch(
        f"/api/providers/{provider['id']}", json={"options": {"level": "full_auto"}}, headers=OWN
    )
    assert off.json()["options"] == {"level": "full_auto"}, off.text
    wrong = client.patch(
        f"/api/providers/{provider['id']}", json={"options": {"level": "auto"}}, headers=OWN
    )
    assert wrong.status_code == 422


def test_a_providers_own_full_auto_goes_over_settings_full_access(make_client, project_dir):
    client, _ = make_client([])
    provider = native_provider(client)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    assert client.patch("/api/settings", json={"new_chat_mode": FULL}, headers=OWN).is_success

    def starts(level=None):
        if level:
            body = {"options": {"level": level}}
            row = client.patch(f"/api/providers/{provider['id']}", json=body, headers=OWN)
            assert row.json()["options"] == {"level": level}, row.text
        made = client.post(
            f"/api/projects/{pid}/conversations", json={"provider_id": provider["id"]}, headers=OWN
        )
        return made.json()["permission_mode"]

    assert provider["options"] is None and starts() == FULL  # (none chosen: Settings')
    for level_ in ("full_auto", FULL, "full_auto"):
        assert starts(level_) == level_
    assert client.patch(
        "/api/settings", json={"new_chat_mode": "full_auto"}, headers=OWN
    ).is_success
    assert starts() == "full_auto" and starts(FULL) == FULL
    # ("Same as Settings": the kept level is removed)
    row = f"/api/providers/{provider['id']}"
    gone = client.patch(row, json={"options": {"level": None}}, headers=OWN)
    assert gone.json()["options"] is None and starts() == "full_auto", gone.text


@pytest.mark.parametrize("first", [True, False])
def test_a_kept_level_counts_only_while_its_provider_runs_native(make_client, project_dir, first):
    """A session's provider and an API model's: Settings' says; the level stays kept, and counts
    again on Native."""
    client, _ = make_client([])
    provider = client.get("/api/providers").json()[0] if first else native_provider(client)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    row = f"/api/providers/{provider['id']}"
    changed = {"options": {"level": FULL}, **({} if first else {"mode": "session"})}
    assert client.patch(row, json=changed, headers=OWN).is_success

    def starts():
        body = {"provider_id": provider["id"]}
        url = f"/api/projects/{pid}/conversations"
        return client.post(url, json=body, headers=OWN).json()["permission_mode"]

    assert starts() == "full_auto"
    saved = client.patch(row, json={"options": {}}, headers=OWN)
    assert saved.json()["options"] == {"level": FULL}, saved.text
    if not first:
        assert client.patch(row, json={"mode": "native"}, headers=OWN).is_success
        assert starts() == FULL


def test_a_provider_at_full_access_is_still_saved_where_koloni_runs_elevated(
    make_client, monkeypatch
):
    client, _ = make_client([])
    row = f"/api/providers/{client.get('/api/providers').json()[0]['id']}"
    assert client.patch(row, json={"options": {"level": FULL}}, headers=OWN).is_success
    elevated(monkeypatch)
    for body in ({"options": {}}, {"base_url": "http://127.0.0.1:9/v1"}):
        saved = client.patch(row, json=body, headers=OWN)
        assert saved.is_success and saved.json()["options"] == {"level": FULL}, saved.text


# --- no judge, in THAT chat only ----------------------------------------------------------------


def second_chat(client, pid, mode):
    made = client.post(
        f"/api/projects/{pid}/conversations", json={"permission_mode": mode}, headers=OWN
    ).json()
    run = client.post(
        f"/api/conversations/{made['id']}/messages", json={"content": "go on"}, headers=OWN
    ).json()["run"]
    return made["id"], run["id"]


@pytest.mark.judge
def test_a_command_full_autos_judge_would_look_at_runs_unjudged_in_a_full_access_chat(
    judging,  # noqa: F811
    wait_run,
    project_dir,
):
    """The command judge: skipped in the Full access chat, its record "not judged: Full access";
    a Full auto chat beside it is judged as ever."""
    client, _lead, judge, executor = judging(
        [cmd(HARMS), text("done"), cmd(HARMS, id="k2"), text("done")],
        [said("risky", "It deletes.")],
        [Script([])],
    )
    pid, cid, run_id = go(client, project_dir, "clean the build", mode=FULL)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and judge.calls == [], ran
    assert (ran["judged"]["verdict"], ran["judged"]["why"]) == ("off", NOT_JUDGED)
    other, run2 = second_chat(client, pid, "full_auto")
    (beside,) = wait_run(client, other, run2)["commands"]
    assert beside["status"] == "refused" and len(judge.calls) == 1, beside
    assert [one[0] for one in executor.started] == [HARMS]


@pytest.mark.judge
@pytest.mark.parametrize("step_of", ["read", "write"])
def test_a_file_step_outside_runs_unjudged_said_on_its_row_and_on_decided_for_you(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    step_of,
):
    """The file tools' funnel (`OutsideMixin._judged`): the outside read's judge and the command
    judge of a write, both skipped; its row and Decided for you say "not judged: Full access"."""
    other = tmp_path / "other"
    other.mkdir()
    (other / "notes.md").write_text("plan\n", encoding="utf-8")
    one = read(other / "notes.md") if step_of == "read" else write(str(other / "a.md"), "x\n")
    client, _lead, judge, _ = judging([one, text("done"), one, text("done")], [said("risky")], [])
    pid, cid, run_id = go(client, project_dir, "use the other folder", mode=FULL)
    snap = wait_run(client, cid, run_id)
    (made,) = snap["tool_calls"]
    assert made["status"] == "succeeded" and judge.calls == [], made
    assert made["why_asked"].endswith(NOT_JUDGED), made
    with client.app.state.session_factory() as session:
        (row,) = session.scalars(select(JudgedRead)).all()
        decided = _read_row(row, None, cid, "t")
    assert decided.why == NOT_JUDGED and decided.who == "orchestrator"
    other_cid, run2 = second_chat(client, pid, "full_auto")
    (beside,) = wait_run(client, other_cid, run2)["tool_calls"]
    assert beside["status"] in ("denied", "failed") and len(judge.calls) == 1, beside


@pytest.mark.judge
def test_a_send_runs_unjudged_in_a_full_access_chat(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    net = Net(monkeypatch, {"example.com": (200, "text/plain", "ok")})
    monkeypatch.setattr("app.toolbox.web.resolve", lambda host: ["93.184.216.34"])
    make, held = judged(judging, [said("risky")])
    sent = {"method": "POST", "url": "https://example.com/hook", "body": "{}"}
    client, _m, _pid, cid = setup(
        make,
        project_dir,
        [step(call("http_request", sent, "p")), text("done")],
        permission_mode=FULL,
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    snap = wait_run(client, cid, run["id"])
    assert results(snap, "http_request")[0][0] == "succeeded" and held["judge"].calls == []
    assert snap["tool_calls"][0]["why_asked"].endswith(NOT_JUDGED)
    assert [one[0] for one in net.asked] == ["POST"]


@pytest.mark.judge
def test_an_mcp_call_and_a_skill_go_unjudged_in_a_full_access_chat(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    from tests.test_ag_judged import skill_folder

    folder = skill_folder(tmp_path)
    make, held = judged(judging, [said("risky")])
    client, _ = make(
        [
            step(call("fake__echo", {"text": "hi"}, "m1")),
            step(call("add_skill", {"folder": str(folder), "roles": ["Coder"]}, "s1")),
            text("done"),
        ]
    )
    _made, record, _ = server(client, tmp_path)
    give(client, "Lead", "fake")
    cid, run_id = begin(client, project_dir, mode=FULL)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert calls(snap)["fake__echo"][0] == "succeeded" and held["judge"].calls == []
    assert [e["arguments"] for e in events(record, "call")] == [{"text": "hi"}]
    (added,) = [t for t in snap["tool_calls"] if t["name"] == "add_skill"]
    assert added["status"] == "succeeded" and added["why_asked"].endswith(NOT_JUDGED), added


def test_only_an_answer_the_user_started_goes_at_full_access(make_client, project_dir):
    """3 of the fix round: in a Full access chat only the user's own answer - their message, Send
    again (`by_user`), an approved plan's work (what they typed: `Message.typed`) - goes at Full
    access. A woken answer, a click's (Change, redo), a To-do task's, an unattended one, the
    user's own once its Orchestrator went on without them (`when_away`: a question "went_on"), an
    agent that outlives its answer (`_answer_over`), a turn over: at Full auto. Settings' switch
    is its own; the level is read anew at each step (gate 5)."""
    from app.db.models import Agent, Message, Question

    client, _ = make_client([])
    _pid, made = chat(client, project_dir, permission_mode=FULL)
    cid = made["id"]
    runner = client.app.state.runner
    starters = {
        "message": ({"by_user": True}, None),
        "plan's work": ({"users_click": True}, "run the tests"),
        "woken": ({"woken": True}, None),
        "click": ({"users_click": True}, None),
        "task": ({"task_id": "t1"}, None),
        "unattended": ({"unattended": True}, None),
        "went on": ({"by_user": True}, None),
        "over": ({"by_user": True, "status": "completed"}, None),
        "outlived": ({"by_user": True}, None),
    }
    with client.app.state.session_factory() as session:
        ids = {}
        for name, (fields, typed) in starters.items():
            run = Run(conversation_id=cid, **fields)
            session.add(run)
            session.flush()
            words = Message(conversation_id=cid, run_id=run.id, role="user", content="go")
            words.typed = typed
            session.add(words)
            ids[name] = run.id
        lead = Agent(run_id=ids["went on"], role_name="Lead", tools=[])
        session.add(lead)
        session.flush()
        asked = Question(run_id=ids["went on"], agent_id=lead.id, question="Which?", options=[])
        asked.status = "went_on"
        session.add(asked)
        session.commit()
    runner._answer_over.add(ids["outlived"])

    class At:
        def __init__(self, run_id):
            self.cid, self.run_id = cid, run_id

    try:
        said_ = {name: runner._not_judged(At(run)) for name, run in ids.items()}
        runner._todo_turns.add(ids["message"])
        in_todo = runner._not_judged(At(ids["message"]))
    finally:
        runner._answer_over.discard(ids["outlived"])
        runner._todo_turns.discard(ids["message"])
    assert said_ == {
        name: NOT_JUDGED if name in ("message", "plan's work") else "" for name in starters
    }, said_
    assert in_todo == ""
    assert client.patch("/api/settings", json={"full_auto_judge": False}, headers=OWN).is_success
    assert runner._not_judged(At(ids["woken"])) == JUDGE_OFF
    with client.app.state.session_factory() as session:
        session.get_one(Conversation, cid).permission_mode = "full_auto"
        session.commit()
    assert runner._not_judged(At(ids["message"])) == JUDGE_OFF


# --- the push: no question; a secret KOLONİ knows still stops it ------------------------------


@needs_git
@pytest.mark.judge
def test_a_push_goes_with_no_question_in_a_full_access_chat(judging, wait_run, pushed):  # noqa: F811
    client, _lead, judge, executor = judging([cmd("git push"), text("pushed")], [], [Script([])])
    _, cid, run_id = go(client, pushed, "tidy the login page", mode=FULL)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and judge.calls == [], ran
    assert ran["judged"]["unjudged"] == NOT_JUDGED and ran["judged"]["verdict"] == "fine"
    assert origin_has(pushed) and executor.started == []  # (KOLONİ's pinned push: its own)
    assert _went_on(ran["judged"], "push") == NOT_JUDGED


@needs_git
@pytest.mark.judge
def test_a_known_secret_in_what_a_full_access_push_sends_still_stops_it(
    judging,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    token = "ghp_" + "a1B2c3D4e5" * 4
    monkeypatch.setenv("PUSH_TEST_TOKEN", token)
    commit(pushed, "settings.py", f"TOKEN = '{token}'\n")
    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [], [])
    _, cid, run_id = go(client, pushed, "push it", mode=FULL)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert (ran["status"], executor.started, judge.calls) == ("refused", [], []), ran
    assert "holds a secret" in ran["judged"]["why"], ran


def test_the_git_tools_words_at_full_access_say_nothing_looks_at_a_push():
    """The one model-facing sentence that changes: the git tool's last, in a Full access chat."""
    from app.toolbox.tools_at_work import GIT_FULL_ACCESS_SCHEMA, GIT_SCHEMA

    asked = GIT_SCHEMA["function"]["description"]
    full = GIT_FULL_ACCESS_SCHEMA["function"]["description"]
    assert asked.endswith(GIT_ASKED) and full == asked.replace(GIT_ASKED, GIT_FULL_ACCESS)
    assert GIT_FULL_ACCESS_SCHEMA["function"]["parameters"] == GIT_SCHEMA["function"]["parameters"]


@needs_git
@pytest.mark.judge
def test_a_to_do_tasks_own_turn_in_a_full_access_chat_is_asked_the_push_question(
    judging,  # noqa: F811
    pushed,  # noqa: F811
):
    """Gate 4 at work, on a To-do task's own turn as KOLONİ started one until 0.2.0 (nothing starts
    one today: such a turn kept from before): at Full auto in a Full access chat - asked."""
    from app.judge import push_ask
    from tests.test_push_leave import day
    from tests.test_todo_chat import do_in_chat, ended

    client, _lead, judge, executor = judging([cmd("git push"), text("done")], [day("no")], [])
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert level(client, cid, FULL).is_success
    task_id = client.post(
        f"/api/projects/{pid}/backlog", json={"title": "ship the login"}, headers=OWN
    ).json()["id"]
    client.headers.update(OWN)
    do_in_chat(client, pid, [task_id], cid)
    ended(client, cid, 1)
    (ran,) = client.get(f"/api/conversations/{cid}").json()["commands"]
    assert ran["status"] == "refused" and executor.started == [], ran
    (asked,) = [one[0]["content"] for one in judge.calls]
    assert push_ask.STARTED_FACT.format(what="a To-do task's work") in asked


@needs_git
@pytest.mark.judge
def test_a_force_push_goes_with_no_question_in_a_full_access_chat(judging, wait_run, pushed):  # noqa: F811
    """No question means no kind held for want of one (a force push, at Full auto with no judge
    model, is refused); the lease and the pin stay."""
    from tests.test_push_judge import BRANCH

    line = f"git push --force-with-lease origin {BRANCH}"
    client, _lead, judge, _executor = judging([cmd(line), text("pushed")], [], [Script([])])
    _, cid, run_id = go(client, pushed, "tidy the login page", mode=FULL)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and judge.calls == [], ran
    assert ran["judged"]["unjudged"] == NOT_JUDGED
    assert origin_has(pushed)


def test_a_plan_approved_or_a_message_sent_again_from_a_box_that_showed_full_auto_is_refused(
    make_client, wait_run, project_dir, tmp_path
):
    """Gate 3 through its other carriers: a plan's approval and Send again (`shown_level`)."""
    from app.main import create_app
    from tests.fakes import ScriptedModel
    from tests.keyed import TestClient
    from tests.test_message_origin import PLAN, over
    from tests.test_recovery import queued_then_restarted

    client, model = make_client([text(PLAN)])
    _pid, made = chat(client, project_dir, permission_mode=FULL)
    cid = made["id"]
    assert client.patch(
        f"/api/conversations/{cid}", json={"plan_first": True}, headers=OWN
    ).is_success
    body = {"content": "run the tests", "shown_level": FULL}
    planned = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN)
    planned = planned.json()["run"]["id"]
    wait_run(client, cid, planned)
    over(client, planned)
    approved = client.post(
        f"/api/runs/{planned}/plan/approve", json={"shown_level": "full_auto"}, headers=OWN
    )
    assert approved.status_code == 409 and "Full access" in approved.text, approved.text
    assert len(model.calls) == 1

    settings, factory = queued_then_restarted(tmp_path)
    with factory() as session:
        session.get_one(Conversation, "c").permission_mode = FULL
        session.commit()
    with TestClient(
        create_app(settings, model=ScriptedModel([])), base_url="http://127.0.0.1:8790"
    ) as again_client:
        again = again_client.post(
            "/api/runs/r2/send", json={"shown_level": "full_auto"}, headers=OWN
        )
        assert again.status_code == 409 and "Full access" in again.text, again.text


def test_a_questions_answer_from_a_box_that_showed_full_auto_is_refused_in_a_full_access_chat(
    make_client, project_dir
):
    """Gate 3 on its last carrier: an answer to a question card (`shown_level`, as a plan's pick
    is) - refused while the chat is above what the box showed; taken at the level it is at."""
    from tests.conftest import asks_user
    from tests.test_agent_writes import wait_status

    client, _model = make_client([asks_user(), text("done")])
    _pid, made = chat(client, project_dir, permission_mode=FULL)
    cid = made["id"]
    client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}, headers=OWN)
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    url = f"/api/questions/{question['id']}/answer"
    refused = client.post(url, json={"answer": "yes", "shown_level": "full_auto"}, headers=OWN)
    assert refused.status_code == 409 and "Full access" in refused.text, refused.text
    taken = client.post(url, json={"answer": "yes", "shown_level": FULL}, headers=OWN)
    assert taken.status_code == 200, taken.text
