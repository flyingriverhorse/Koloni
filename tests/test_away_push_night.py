"""☾ Away push (0.1.9-0.1.11): the night's last cases - an ask held while something else waits, each job of a night, a turn that did not complete, no origin.
Split from test_away_push.py (file size); the helpers are imported from there."""

import pytest

from app.agent.away_branch_mixin import (
    NIGHT_OVER,
    NO_ORIGIN,
    NO_WORK,
    NOT_PUSHED,
    OTHERS_FIRST,
    PUSH_WAITS,
)
from app.llm.model_client import ModelUnavailable
from tests.test_agent_writes import edit, write
from tests.test_away_branch_scenarios import (
    MORNING,
    lead_record,
    repo,  # noqa: F401  (a fixture)
)
from tests.test_away_park import chat, run
from tests.test_away_push import (
    PUSH_IT,
    STEPS,
    answer,
    asked_night,
    git_asks,
    git_calls,
    judged_by,
    koloni_said,
    on_origin,
    push_records,
    push_through,
    waits_unpushed,
)
from tests.test_away_waiting import decide, waiting
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_git_view import run as git_run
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
