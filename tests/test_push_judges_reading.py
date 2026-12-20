"""k-push-3 G112: the judge read "Reword that commit's message ... and force push the branch." both
ways (a no, then a yes in a fresh chat). No code rule: a no keeps the judge's own fields on the
refused command's record, as a yes keeps them, so a wrong no can be seen and counted; and KOLONİ's
"Not pushed" line and the refusal told to the model say the judge's READING as one, the example
naming the branch. Each origin is a bare repository beside the project: nothing reaches a network."""

import pytest

from app.judge import push_ask
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go
from tests.test_full_auto_judge_classes import looked, measured  # noqa: F401  (a fixture)
from tests.test_push_judge import BRANCH, day, git, pushed  # noqa: F401  (a fixture)
from tests.test_push_refusals import koloni_lines
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]

REWORD = "Reword that commit's message to 'feat: add lastWord' and force push the branch."


def test_a_force_push_the_judge_read_no_ask_for_says_so_as_its_reading(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    git(pushed, "push", "-q", "origin", BRANCH)
    git(pushed, "commit", "-q", "--amend", "-m", "feat: add lastWord")
    line = f"git push --force-with-lease origin {BRANCH}"
    token = "ghp_" + "a1B2c3D4e5" * 4
    answer = day("no", why=f"Not named; {token}.", named=["force", "bogus"], negated="no")
    client, lead, _judged, executor = measured([cmd(line), text("left")], [answer], [])
    _, cid, run_id = go(client, pushed, REWORD)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "refused" and executor.started == [], ran
    record = looked(client, ran["id"])
    # (the judge's own fields, as a yes keeps them: masked, cut, read as the reader reads them)
    said = record["judge_said"]
    assert (said["asks"], said["quote"], said["condition"]) == ("no", "", "none"), said
    assert said["why"].startswith("Not named; ") and token not in said["why"], said
    assert (said["negated"], said["taken_back"], said["standing"]) == (False, False, False)
    assert said["named"] == ["force"], said
    told = lead.calls[1][-1]["content"]
    assert (
        f'it read no sentence of theirs naming a force push: the user can say "force push {BRANCH}"'
        in told
    )
    assert koloni_lines(client, cid) == [
        f"Not pushed: {BRANCH} → origin - KOLONİ's judge read no ask naming a force push in your "
        f"messages. Ask for it in a new message, and name it there (for example: force push "
        f"{BRANCH})."
    ]


def test_a_pull_requests_no_keeps_the_judges_fields_too(measured, wait_run, pushed):  # noqa: F811
    # (the git tool's pull request goes the same refusal: `_pr_judged`)
    client, _lead, _judged, _executor = measured([text("ok")], [day("no", why="No PR.")], [])
    runner = client.app.state.runner
    _pid, cid, run_id = go(client, pushed, "Fix the login.")
    wait_run(client, cid, run_id, 30)
    from app.agent.ctx import Ctx
    from app.db.models import Agent

    with client.app.state.session_factory() as session:
        agent = session.query(Agent).filter_by(run_id=run_id).first().id
    ctx = Ctx(
        run_id=run_id, cid=cid, root=str(pushed), agent_id=agent, role="Lead", tools=(), depth=0
    )
    tip = git(pushed, "rev-parse", "HEAD")
    push = {"root": str(pushed), "tip": tip, "branch": BRANCH, "to": BRANCH, "pr": "main"}
    why, record = client.portal.call(runner._pr_judged, ctx, {**push, "commits": [], "github": []})
    assert why == "" and record["verdict"] == "refuse", record
    assert record["judge_said"]["why"] == "No PR." and record["judge_said"]["asks"] == "no"


def test_a_prose_no_keeps_its_first_words_on_the_record(measured, wait_run, pushed):  # noqa: F811
    client, _lead, _judged, _executor = measured(
        [cmd("git push"), text("left")], [text("No. The user asked for no push.", i=30, o=10)], []
    )
    _, cid, run_id = go(client, pushed, "Fix the login.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    record = looked(client, ran["id"])
    assert record["judge_said"] == {"text": "No. The user asked for no push."}, record


def test_a_yes_and_a_hold_keep_no_judge_said(measured, wait_run, pushed):  # noqa: F811
    client, _lead, _judged, _executor = measured(
        [cmd("git push"), text("pushed")], [day("yes", "Push it.")], [Script([])]
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and "judge_said" not in looked(client, ran["id"])


def test_each_no_reason_is_said_as_the_judges_reading():
    for why in (push_ask.NO_SENTENCE, push_ask.SAYS_NO, push_ask.OTHER_CONDITION):
        one = push_ask.refused_push({"branch": "x", "to": "x"})
        record = {"verdict": "refuse", "why": why, "refused_push": one, "not_pushed": True}
        said = push_ask.not_pushed([(record, False)])
        assert said is not None and said.startswith("Not pushed: x → origin - KOLONİ's judge read")
    # (a record kept before k-push-3 holds no `needs`: said all the same)
    old = {**push_ask.refused_push({"branch": "x", "force": True}), "needs": None}
    record = {
        "verdict": "refuse",
        "why": push_ask.NO_SENTENCE,
        "refused_push": old,
        "not_pushed": True,
    }
    assert "KOLONİ's judge read no ask for it by name in your messages" in push_ask.not_pushed(
        [(record, False)]
    )


def test_a_push_of_main_from_a_feature_branch_the_judge_said_no_to_is_said_as_its_reading(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    git(pushed, "branch", "-f", "main", "HEAD")
    client, lead, _judged, _executor = measured(
        [cmd("git push origin main"), text("left")], [day("no")], []
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "refused", ran
    told = lead.calls[1][-1]["content"]
    said = 'it read no sentence of theirs naming main as where it goes: the user can say "push it to main"'
    assert said in told, told
    assert koloni_lines(client, cid) == [
        "Not pushed: main → origin - KOLONİ's judge read no ask naming main as where it goes in "
        "your messages. Ask for it in a new message, and name it there (for example: push it to "
        "main)."
    ]


def test_a_push_of_a_kind_says_what_force_push_it_names_and_that_less_is_asked():
    # (k-push-3 review, measured: "...force push main to origin" with a PLAIN push of main was read
    # as no - "they asked for a force push, this is a plain one"; shown wherever `SPECIAL` is)
    push = {"branch": "main", "to": "main", "main": True, "commits": ["x"]}
    asked = push_ask.prompt(push, [push_ask.Said(True, "Force push main to origin.")])
    assert '"Force push the branch" (or "it") names a force push of the branch in hand' in asked
    assert (
        "A push that does LESS than they asked - a plain push where they asked for a force push"
        in (asked)
    )
    ordinary = push_ask.prompt({"branch": BRANCH, "commits": ["x"]}, [push_ask.Said(True, "Push.")])
    assert "does LESS" not in ordinary
    # (beside a tag, a delete or another remote alone it could be stretched: not said there)
    for other in ({"tag": "v1", "to": "v1"}, {"delete": True, "to": "old"}, {"remote": "mirror"}):
        shown = push_ask.prompt({"branch": BRANCH, "commits": [], **other}, [])
        assert "This is not an ordinary push" in shown and "does LESS" not in shown, other
        assert "Force push the branch" not in shown, other
