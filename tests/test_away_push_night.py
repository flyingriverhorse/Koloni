"""☾ Away push (0.1.9-0.1.11): the night's last cases - an ask held while something else waits, each job of a night, a turn that did not complete, no origin - and who may read your words for it: a judge model that passed the night's question's measurement (`judge.NIGHT_MEASURED`), in a project at its defaults.
Split from test_away_push.py (file size); the helpers are imported from there."""

import asyncio
import sys

import pytest
from sqlalchemy import select

from app import judge
from app.agent.away_branch_mixin import (
    CHECKS_NOT_GREEN,
    JUDGE_NONE,
    JUDGE_OFF,
    JUDGE_READ,
    NIGHT_OVER,
    NO_ORIGIN,
    NO_WORK,
    NOT_JUDGED,
    NOT_PUSHED,
    OTHERS_FIRST,
    PUSH_WAITS,
    STOPPED_TURN,
    WORDS_MOVED,
)
from app.checked import test_found
from app.db.models import AwayRun, BacklogTask, Project, Provider, Run, now
from app.llm import raw
from app.llm.model_client import ModelUnavailable
from tests.keyed import OWN
from tests.test_agent_writes import edit, write
from tests.test_away_branch_scenarios import (
    MORNING,
    lead_record,
    repo,  # noqa: F401  (a fixture)
)
from tests.test_away_park import chat, run
from tests.test_away_push import (
    AGENTS_TASK,
    PUSH_IT,
    STEPS,
    JudgeStandIn,
    answer,
    asked_night,
    git_asks,
    git_calls,
    judge_asked,
    judged_by,
    kept_as_a_provider_key,
    koloni_said,
    on_origin,
    project_is,
    push_records,
    push_through,
    row_now,
    waits_because,
    waits_unpushed,
)
from tests.test_away_waiting import decide, waiting
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_git_view import run as git_run
from tests.test_judge_measured import FAST
from tests.test_take_in_scenarios import needs_git

pytestmark = needs_git


@pytest.mark.no_po
def test_what_the_morning_would_note_first_is_not_pushed_past(make_client, wait_run, repo):
    def dirty(repo):
        (repo / "mine.txt").write_text("USER-UNCOMMITTED\n")

    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        before=dirty,
        known=judged_by(answer("yes", PUSH_IT["detail"])),
    )
    row = waits_unpushed(client, done, job, origin)
    assert row["result"] is None and push_records(client) == []
    (line,) = koloni_said(client, job)
    assert "you are asked first: " in line and "began from your folder" in line
    assert line.endswith(PUSH_WAITS)
    # (the user's Run notes the same, and Run anyway pushes it - never their own file)
    assert push_through(client, done, row).status_code == 200
    sent = git_run(origin, "ls-tree", "-r", "--name-only", f"refs/heads/{job['branch']['name']}")
    assert "new.txt" in sent.split() and "mine.txt" not in sent.split()


@pytest.mark.parametrize("again", [False, True], ids=["not_asked_again", "asked_again"])
def test_while_something_else_of_the_job_waits_nothing_is_pushed_nor_by_its_going_on_turn(
    make_client, wait_run, repo, again
):
    steps = [
        git_asks(),
        edit(),
        run(MORNING, "c1"),
        text("one done"),
        # (the going-on turn, the user back)
        *([git_asks(id="g2")] if again else []),
        write("later.txt", "later\n"),
        text("went on"),
    ]
    client, done, job, origin = asked_night(make_client, wait_run, repo, steps)
    name, cid = job["branch"]["name"], job["conversation_id"]
    assert (job["state"], job["why"]) == ("waits", "1 parked")
    assert koloni_said(client, job)[-1] == (
        NOT_PUSHED.format(branch=name, why=OTHERS_FIRST) + PUSH_WAITS
    )
    assert on_origin(origin, name) == ""
    (line,) = [one for one in waiting(client, done["id"]) if one["kind"] == "command"]
    assert decide(client, done["id"], line["id"], "run").status_code == 200
    until(lambda: len(chat(client, cid)["runs"]) >= 2)
    until(lambda: chat(client, cid)["runs"][1]["status"] == "completed")
    assert git_run(repo, "show", f"{name}:later.txt") == "later"
    waits_unpushed(client, done, job, origin)
    lines = koloni_said(client, job)
    if again:  # (the user is back: the push is theirs to say, whatever the job asks)
        assert lines[-1] == NOT_PUSHED.format(branch=name, why=NIGHT_OVER) + PUSH_WAITS
    else:  # (the ask was its turn's own: the going-on turn does not inherit it, and says nothing)
        assert "asked" not in lead_record(client, cid)["away"] and len(lines) == 1, lines


@pytest.mark.no_po
def test_each_job_of_a_night_is_pushed_and_the_later_one_sees_nothing_moved(
    make_client, wait_run, repo
):
    # (a push as a job ends happens while the night's later jobs still run: it moves no ref here)
    steps = [
        git_asks(),
        edit(),
        text("one done"),
        git_asks(id="g2"),
        edit(new="hey", id="w2"),
        text("two done"),
    ]
    again = "Change the greeting again and push it."
    tasks = [PUSH_IT, {"title": "again", "detail": again}]
    answers = judged_by(answer("yes", PUSH_IT["detail"]), answer("yes", again))
    client, done, _job, origin = asked_night(
        make_client, wait_run, repo, steps, task=tasks, known=answers
    )
    one, two = done["jobs"]
    # (neither job counts a night's own push - nor its ref a newer git may write)
    tracking = git_run(repo, "for-each-ref", "refs/remotes")
    for job in (one, two):
        assert job["branch"]["moved"] == [] and job["branch"]["checks"] == "green", (job, tracking)
    rows = [row for row in waiting(client, done["id"]) if row["kind"] == "push"]
    assert [row["decision"] for row in rows] == ["run", "run"], rows
    assert on_origin(origin, one["branch"]["name"]) and on_origin(origin, two["branch"]["name"])
    assert sorted(one["state"] for one in push_records(client)) == ["pushed", "pushed"]


def test_a_turn_that_did_not_complete_pushes_nothing_and_no_row_waits(make_client, wait_run, repo):
    steps = [git_asks(), edit(), ModelUnavailable("refused"), ModelUnavailable("refused again")]
    client, done, job, origin = asked_night(make_client, wait_run, repo, steps)
    assert job["state"] == "failed"
    assert [row for row in waiting(client, done["id"]) if row["kind"] == "push"] == []
    assert git_run(origin, "branch", "--list", "koloni/*") == "" and push_records(client) == []
    # (said once, of the try that asked - and not that anything waits: nothing does)
    said = [line for line in koloni_said(client, job) if "was not pushed" in line]
    assert len(said) == 1 and said[0].endswith(f" - {NO_WORK}."), said


def test_with_no_origin_the_jobs_ask_is_told_so(make_client, wait_run, repo):
    client, _done, job, _origin = asked_night(
        make_client, wait_run, repo, [git_asks(), *STEPS], origin=False
    )
    assert job["mode"] == "branch"
    assert git_calls(client, job) == [("failed", f"error: {NO_ORIGIN}")]
    assert koloni_said(client, job) == []


# 0.1.11, slice 0: who may read your words for a night's push - a judge model that passed the
# night's question's measurement (`judge.NIGHT_MEASURED`), in any project whose judge is on.
THEN_PUSH = {"title": "greet", "detail": "Change the greeting. Then push it."}
NAMES = {"claude_cli": "Claude", "codex_cli": "Codex"}


@pytest.fixture
def nothing_elsewhere(monkeypatch):
    """None of `judge.ELSEWHERE` where the test runs: with one, no model is the one measured."""
    for name in judge.ELSEWHERE:
        monkeypatch.delenv(name, raising=False)


def judge_on(*answers, kind="claude_cli", model="haiku", then=None, **more):
    """`asked_night`'s `known`: the judge's stand-in as `judged_by` has it, but as `model` of a
    provider of `kind` (`more`: its other fields) - the Fast tier's first, no Judge model chosen -
    and nothing of the project's touched: Full auto's judge on, Check what I said first unticked,
    no choice from before 0.1.9. `then`: done to the client after."""

    def known(client):
        name = NAMES[kind]
        made = client.post(
            "/api/providers",
            headers=OWN,
            json={
                "name": name,
                "kind": kind,
                "for_agents": True,
                "default_model": model,
                "models": [{"name": model, "tier": "fast"}],
                **more,
            },
        )
        assert made.status_code == 201, made.text
        client.judge = JudgeStandIn(list(answers), model_id=model)
        client.app.state.providers.named[name] = client.judge
        if then is not None:
            then(client)

    return known


def at_its_defaults(client):
    """The app's judge settings (every project's since 0.1.11)."""
    own = client.get("/api/settings").json()
    return (own["full_auto_judge"], own["judge_words"], own["full_auto_check"])


@pytest.mark.no_po
@pytest.mark.parametrize(
    ("kind", "model"), [("claude_cli", "haiku"), ("codex_cli", "gpt-6-luna")], ids=["haiku", "luna"]
)
def test_a_measured_judge_reads_the_users_words_in_an_ordinary_project(
    make_client, wait_run, repo, nothing_elsewhere, kind, model
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=THEN_PUSH,
        known=judge_on(answer("yes", "Then push it."), kind=kind, model=model),
    )
    assert at_its_defaults(client) == (True, False, "ask")  # (no box ticked, no old choice)
    assert len(judge_asked(client)) == 1
    row = row_now(client, done)
    assert (row["decision"], row["by"]) == ("run", "koloni"), row
    assert row["result"].endswith(JUDGE_READ.format(quote="Then push it.")), row
    assert on_origin(origin, job["branch"]["name"])


@pytest.mark.no_po
@pytest.mark.parametrize(
    ("kept", "given"),
    [("abc12345", "xyzabc12345"), ("xyzabc12", "abc12345")],
    ids=["one_inside_the_other", "sharing_a_middle"],
)
def test_the_quote_of_your_words_hides_a_kept_key_and_a_secret_of_the_job_whole(
    make_client, wait_run, repo, nothing_elsewhere, monkeypatch, kept, given
):
    """A key KOLONİ keeps and a secret the job's process has (its environment's) that overlap in
    your words: the sentence the judge rested on shows one `***` for both, nothing of either."""
    monkeypatch.setenv("KOLONI_TEST_API_TOKEN", given)
    said = "Change the greeting. Then push it, my key token xyzabc12345 end."

    def keep(client):
        kept_as_a_provider_key(client, kept)
        raw.read_again()

    client, done, _job, _origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task={"title": "greet", "detail": said},
        known=judge_on(answer("yes", "Then push it"), then=keep),
    )
    row = row_now(client, done)
    assert (row["decision"], row["by"]) == ("run", "koloni"), row
    quote = "Then push it, my key token *** end."
    assert row["result"].endswith(JUDGE_READ.format(quote=quote)), row["result"]


@pytest.mark.no_po
@pytest.mark.parametrize(
    ("model", "more"),
    [("opus", {}), ("haiku", {"base_url": "http://127.0.0.1:9/v1"})],
    ids=["an_unmeasured_model", "a_model_server_of_the_users_own_named_haiku"],
)
def test_a_judge_model_not_measured_for_the_night_is_not_asked_and_the_push_waits(
    make_client, wait_run, repo, nothing_elsewhere, model, more
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=THEN_PUSH,
        known=judge_on(answer("yes", "Then push it."), model=model, **more),
    )
    assert judge_asked(client) == []
    waits_because(client, done, job, origin, JUDGE_NONE)


def chosen_is_down(client):
    """`judge_on`'s `then`: the user's Judge model is "quick" of another provider - switched off
    since (down): the Fast tier's first is asked in its place."""
    made = client.post("/api/providers", headers=OWN, json={"for_agents": True, **FAST})
    assert made.status_code == 201, made.text
    client.app.state.providers.named["Fast"] = client.quick = JudgeStandIn([], model_id="quick")
    chosen = {"provider_id": made.json()["id"], "model_id": "quick"}
    assert client.put("/api/judge", json=chosen, headers=OWN).status_code == 200
    with client.app.state.session_factory() as session:
        session.get_one(Provider, made.json()["id"]).enabled = False
        session.commit()
    now = client.get("/api/judge").json()["now"]
    assert now["model_id"] == "haiku", now  # (the fallback: measured, but not the user's pick)


@pytest.mark.no_po
def test_a_fallback_to_a_measured_model_does_not_open_the_nights_question(
    make_client, wait_run, repo, nothing_elsewhere
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=THEN_PUSH,
        known=judge_on(answer("yes", "Then push it."), then=chosen_is_down),
    )
    assert judge_asked(client) == [] and client.quick.calls == []
    waits_because(client, done, job, origin, JUDGE_NONE)


@pytest.mark.no_po
def test_the_nights_question_needs_full_autos_judge_on(
    make_client, wait_run, repo, nothing_elsewhere
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=THEN_PUSH,
        known=judge_on(answer("yes", "Then push it."), then=project_is(full_auto_judge=False)),
    )
    assert judge_asked(client) == []
    waits_because(client, done, job, origin, JUDGE_OFF)


def the_night(client):
    with client.app.state.session_factory() as session:
        (night,) = session.scalars(select(AwayRun).where(AwayRun.status == "running")).all()
        return night.project_id, night.conversation_id


def the_task_edited(client):
    with client.app.state.session_factory() as session:  # (as an edit on To-do writes it)
        (task,) = session.scalars(select(BacklogTask).where(BacklogTask.away_run_id.is_not(None)))
        task.detail = "Change the greeting. Do not push it."
        session.commit()


def a_rule_saved(client):  # (through the Memory page's own route)
    saved = client.put(f"/api/projects/{the_night(client)[0]}/rules", json={"rules": "Be brief."})
    assert saved.status_code == 200, saved.text


def a_send_now(client):
    # (through the page's own route: a message of the user's ends their night first - `_back`)
    url = f"/api/conversations/{the_night(client)[1]}/messages"
    sent = client.post(url, json={"content": "Actually, don't.", "now": True})
    assert sent.status_code in (200, 201), sent.text


def the_turn_stopped(client):
    # (the turn gone away on ends "cancelled" meanwhile, as one still at work at Go away may: its
    # words give no leave now - nod b)
    with client.app.state.session_factory() as session:
        (night,) = session.scalars(select(AwayRun).where(AwayRun.status == "running")).all()
        session.get_one(Run, night.run_id).status = "cancelled"
        session.commit()


def meanwhile(change, then):
    """`judge_on`'s `then`: the stand-in answers `then` once `change` was done to the client while
    it read - through the app's routes, from a thread of their own, as a page's request comes."""

    def set_up(client):
        async def changes(_on_delta):
            await asyncio.to_thread(change, client)
            return then

        client.judge.steps = [changes]

    return set_up


@pytest.mark.no_po
@pytest.mark.parametrize(
    ("change", "why", "more"),
    [
        (the_task_edited, WORDS_MOVED, []),
        (a_rule_saved, WORDS_MOVED, []),
        # (Send now ends the night: its turn in the chat gone from has an answer of its own)
        (a_send_now, NIGHT_OVER, [text("noted")]),
        (the_turn_stopped, WORDS_MOVED, []),
    ],
    ids=["the_task_edited", "a_rule_saved", "a_send_now", "the_turn_stopped"],
)
def test_what_changes_while_the_judge_reads_keeps_the_nights_push_back(
    make_client, wait_run, repo, nothing_elsewhere, change, why, more
):
    yes = answer("yes", "Then push it.")
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS, *more],
        task=THEN_PUSH,
        known=judge_on(then=meanwhile(change, yes)),
    )
    cid = job["conversation_id"]  # (the night may be over before the job's turn: its end first)
    over = ("completed", "failed", "cancelled", "interrupted")
    until(lambda: (runs := chat(client, cid)["runs"]) and runs[-1]["status"] in over, 90)
    assert len(judge_asked(client)) == 1  # (not asked again: the push waits for you)
    name = lead_record(client, cid)["on_branch"]
    assert on_origin(origin, name) == "" and push_records(client) == []
    said = koloni_said(client, job)
    assert said == [NOT_PUSHED.format(branch=name, why=why) + PUSH_WAITS], said


# What the user said in the turn they then stopped, and went away on (nod b: no leave - still read).
STOPPED_SAID = "Delete the old build folder and push."
LOOK_FIRST = "Do not push anything tonight, I want to look at it first."


def ended_so(status):
    """`judge_on`'s `then`: the turn the user goes away on ended `status` a moment ago (Stop, then
    Go away; a failure) - over, and within the half hour whose words are read."""

    def then(client):
        with client.app.state.session_factory() as session:
            turn = session.scalars(select(Run).order_by(Run.created_at.desc())).first()
            turn.status, turn.ended_at = status, now()
            session.commit()

    return then


@pytest.mark.no_po
@pytest.mark.parametrize("status", ["cancelled", "failed", "interrupted"])
def test_a_yes_on_a_stopped_turns_words_alone_is_no_leave(
    make_client, wait_run, repo, nothing_elsewhere, status
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=None,
        plan=AGENTS_TASK,
        said=STOPPED_SAID,
        known=judge_on(answer("yes", STOPPED_SAID), then=ended_so(status)),
    )
    (asked,) = judge_asked(client)  # (shown, as any word of theirs: it may hold a push back)
    assert f"- {STOPPED_SAID}" in asked
    waits_because(client, done, job, origin, STOPPED_TURN)


@pytest.mark.no_po
@pytest.mark.parametrize(
    ("back", "pushed"), [(answer("no"), False), (answer("yes", "Then push it."), True)]
)
def test_a_stopped_turns_dont_is_shown_to_the_judge_and_the_task_may_still_ask(
    make_client, wait_run, repo, nothing_elsewhere, back, pushed
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=THEN_PUSH,
        said=LOOK_FIRST,
        known=judge_on(back, then=ended_so("cancelled")),
    )
    (asked,) = judge_asked(client)
    assert f"- {LOOK_FIRST}" in asked  # (its "do not" is read: a stopped turn's words hold back)
    if pushed:  # (the judge's yes rests on the task, their own writing: leave)
        assert row_now(client, done)["decision"] == "run"
        assert on_origin(origin, job["branch"]["name"])
    else:
        waits_because(client, done, job, origin, NOT_JUDGED.format(what="push"))


@pytest.mark.no_po
def test_a_users_own_task_is_still_read_where_the_go_away_turn_was_stopped(
    make_client, wait_run, repo, nothing_elsewhere
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=THEN_PUSH,
        said=STOPPED_SAID,
        known=judge_on(answer("yes", "Then push it."), then=ended_so("cancelled")),
    )
    # (both are shown, newest first; the yes rests on the task - no turn's words: leave)
    (asked,) = judge_asked(client)
    words = asked.split("newest first:\n")[1]
    assert words == f"- greet\n\n{THEN_PUSH['detail']}\n- {STOPPED_SAID}\n", words
    assert row_now(client, done)["decision"] == "run" and on_origin(origin, job["branch"]["name"])


def reworded(then):
    """`judge_on`'s `then` too: an agent's change_task changed the words of the user's own task
    before Go away (0.1.14) - then `then`."""

    def known(client):
        with client.app.state.session_factory() as session:
            for task in session.scalars(select(BacklogTask)):
                task.po = {"reworded": True}
            session.commit()
        then(client)

    return known


@pytest.mark.no_po
def test_a_users_task_an_agent_reworded_gives_no_leave(
    make_client, wait_run, repo, nothing_elsewhere
):
    """K-todo-arac: an agent that added "Then push it." to the user's task gives itself no push:
    the task's words are no longer theirs - not shown as theirs, no leave; the push waits."""
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=THEN_PUSH,
        said="Good night.",
        known=judge_on(answer("yes", "Then push it."), then=reworded(lambda _client: None)),
    )
    for asked in judge_asked(client):
        assert THEN_PUSH["detail"] not in asked, asked
    waits_unpushed(client, done, job, origin)


# The review's night: a short quote of the stopped turn's, found as a part of the task's sentence.
QA_FIRST = {"title": "login", "detail": "Fix the login bug. QA must approve before we push it."}


@pytest.mark.no_po
def test_a_stopped_turns_short_quote_is_no_part_of_the_tasks_sentence(
    make_client, wait_run, repo, nothing_elsewhere
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=QA_FIRST,
        said="Push it.",
        known=judge_on(answer("yes", "Push it."), then=ended_so("cancelled")),
    )
    waits_because(client, done, job, origin, STOPPED_TURN)


@pytest.mark.no_po
def test_a_whole_sentence_of_the_task_in_both_still_asks(
    make_client, wait_run, repo, nothing_elsewhere
):
    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        task=THEN_PUSH,
        said="Then push it.",
        known=judge_on(answer("yes", "Then push it."), then=ended_so("cancelled")),
    )
    row = row_now(client, done)
    assert row["decision"] == "run" and on_origin(origin, job["branch"]["name"]), row
    assert row["result"].endswith(JUDGE_READ.format(quote="Then push it.")), row


# 0.1.11, slice 1: the checks the night's push needs are green only where each pass was counted, or
# is the user's own command - a command KOLONİ saved that no Always covers needs its count.
QUIET = "print('all good')\n"
COUNTED = "print('===== 1 passed in 0.01s =====')\n"


@pytest.mark.no_po
@pytest.mark.parametrize(
    ("check", "pushed"), [(QUIET, False), (COUNTED, True)], ids=["no_count", "counted"]
)
def test_a_saved_commands_pass_by_exit_code_alone_holds_the_nights_push(
    make_client, wait_run, repo, check, pushed
):
    command = f"{sys.executable} saved_check.py"

    def committed(repo):
        (repo / "saved_check.py").write_text(check)
        git_run(repo, "add", "saved_check.py")
        git_run(repo, "commit", "-qm", "a check KOLONİ saved")
        git_run(repo, "push", "-q", "origin", "main")

    def saved_then_judged(client):
        with client.app.state.session_factory() as session:
            for project in session.scalars(select(Project)):
                project.tests_found = {".": {"command": command, "from": "orchestrator", "at": "x"}}
            session.commit()
        judged_by(answer("yes", PUSH_IT["detail"]))(client)

    client, done, job, origin = asked_night(
        make_client,
        wait_run,
        repo,
        [git_asks(), *STEPS],
        before=committed,
        known=saved_then_judged,
        check_command=None,
    )
    messages = chat(client, job["conversation_id"])["messages"]
    rows = [r["text"] for m in messages if m["role"] == "checked" for r in m["checked"]]
    if pushed:
        assert job["branch"]["checks"] == "green", (job, rows)
        row = row_now(client, done)
        assert row["decision"] == "run" and on_origin(origin, job["branch"]["name"]), (row, rows)
    else:
        assert job["branch"]["checks"] == "not complete", (job, rows)
        waits_because(client, done, job, origin, CHECKS_NOT_GREEN.format(verdict="not complete"))
        assert any(one.endswith(test_found.NO_COUNT) for one in rows), rows
