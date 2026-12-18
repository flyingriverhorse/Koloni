"""k-kucuk-5 (live, 3 of 3): a pull request by word on the card of an agent that WENT ON (told
"this too" in a later turn: card 1 withdrawn, card 2 made) always waited on ".git/config changed
since this work began" with the config untouched - the later turn had no record of the config as
the work began, and none read as changed. Its card now carries the config as the work on its
branch FIRST began (`Copy.config_at`): a change in the first turn, in the pause or in the second
is still held; where none is on record it says so, not "changed"."""

import pytest

from app.agent import PR_CONFIG, PR_CONFIG_UNKNOWN
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_dal_takim import github, on_branch, repo  # noqa: F401  (fixtures)
from tests.test_git_view import run
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import edit, needs_git
from tests.test_take_in_tool import LONG, model_of, result_of, started
from tests.test_take_in_way import said_later, take

pytestmark = needs_git

GO_ON = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
SSH = "ssh -o SendEnv=X"


def went_on(make_client, wait_run, repo, when=None):
    """A Coder on `koloni/fix` finishes (card 1), is told in a later turn to go on (card 1
    withdrawn) and finishes again (card 2); take_in(pull_request) on it. `when`: where git's
    config changes - "first" (its first run), "pause" (between the two), "second" (its second
    run). origin holds no main here: past the config, a pull request waits on origin - no push.
    Returns take_in's answer."""
    first, second = Gate(), Gate()
    coder = [
        step(edit("two", "TWO-agent")),
        first.step(text("A")),
        step(edit("three", "THREE-agent", id="e2")),
        second.step(text("B")),
    ]
    client, cid, run_id = on_branch(make_client, repo, coder)
    started(first)  # (after its worktree is made: the work has begun)
    if when == "first":
        run(repo, "config", "core.sshCommand", SSH)
    first.release()
    wait_run(client, cid, run_id, timeout=LONG)
    if when == "pause":
        run(repo, "config", "core.sshCommand", SSH)
    model_of(client).by_agent["Lead"] += [GO_ON, take("pull_request"), text("ok")]
    run_id = said_later(client, cid, "line three too")
    started(second)
    if when == "second":
        run(repo, "config", "core.sshCommand", SSH)
    second.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["discarded", "kept"], snap["merges"]
    return result_of(model_of(client), "t")


def test_a_card_of_an_agent_that_went_on_is_not_held_for_a_config_that_did_not_change(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    answer = went_on(make_client, wait_run, repo)
    assert answer.startswith("WAITS: "), answer  # (the next hold)
    assert "git's settings" not in answer, answer


@pytest.mark.parametrize("when", ["first", "pause", "second"])
def test_a_config_changed_since_the_work_first_began_holds_the_went_on_card(
    when,
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    answer = went_on(make_client, wait_run, repo, when)
    assert PR_CONFIG in answer, answer
    # (the user looks and presses the card's button: the model is not told to read the file)
    assert "the user looks at them" in answer and "Open pull request" not in answer, answer


def test_a_card_with_no_record_of_the_config_says_so_not_changed(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """Card 1 and its agent's record made before KOLONİ kept git's config with its work (an older
    card): card 2 inherits no record - held all the same, said as it is."""
    from app.db.models import Agent, Merge

    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    with client.app.state.runner._factory() as session:
        (merge,) = session.query(Merge).all()
        merge.branch = {**merge.branch, "config": None}
        agent = session.get_one(Agent, merge.agent_id)
        agent.copy = {key: one for key, one in agent.copy.items() if key != "config"}
        session.commit()
    model = model_of(client)
    model.by_agent["Coder"] += [step(edit("three", "THREE-agent", id="e2")), text("B")]
    model.by_agent["Lead"] += [GO_ON, take("pull_request"), text("ok")]
    wait_run(client, cid, said_later(client, cid, "line three too"), timeout=LONG)
    answer = result_of(model, "t")
    assert PR_CONFIG_UNKNOWN in answer and "changed since" not in answer, answer


def test_a_refused_commits_card_keeps_the_config_for_the_card_after_it(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    monkeypatch,
):
    """The review's probe: git refused KOLONİ's commit on card 1 (`_refused_waits`), whose state
    kept no config; the agent went on and card 2 said "no record" with the config untouched."""
    from app import git

    real, calls = git.commit_branch, []

    def once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise git.Refused("refused once")
        return real(*args, **kwargs)

    monkeypatch.setattr(git, "commit_branch", once)
    coder = [
        step(edit("two", "TWO-agent")),
        text("A"),
        step(edit("three", "THREE-agent", id="e2")),
        text("B"),
    ]
    client, cid, run_id = on_branch(make_client, repo, coder)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (first,) = snap["merges"]
    assert "could not be committed" in (first["branch"]["note"] or ""), first["branch"]
    model_of(client).by_agent["Lead"] += [GO_ON, take("pull_request"), text("ok")]
    snap = wait_run(client, cid, said_later(client, cid, "line three too"), timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["discarded", "kept"], snap["merges"]
    answer = result_of(model_of(client), "t")
    assert answer.startswith("WAITS: ") and "git's settings" not in answer, answer


@pytest.mark.parametrize("changed", [False, True])
def test_a_branch_opened_again_after_a_discard_keeps_the_config_its_work_first_began_with(
    changed,
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """take_in's discard leaves the branch in git; told to go on, its agent opens it again in a new
    worktree (`_left_on`): a change made in the pause is still a change since the work began."""
    coder = [
        step(edit("two", "TWO-agent")),
        text("A"),
        step(edit("three", "THREE-agent", id="e2")),
        text("B"),
    ]
    client, cid, run_id = on_branch(make_client, repo, coder, then=[take("discard", id="d")])
    wait_run(client, cid, run_id, timeout=LONG)
    assert result_of(model_of(client), "d").startswith("DISCARDED"), result_of(
        model_of(client), "d"
    )
    if changed:
        run(repo, "config", "core.sshCommand", SSH)
    model_of(client).by_agent["Lead"] += [GO_ON, take("pull_request"), text("ok")]
    snap = wait_run(client, cid, said_later(client, cid, "line three too"), timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["discarded", "kept"], snap["merges"]
    answer = result_of(model_of(client), "t")
    if changed:
        assert PR_CONFIG in answer, answer
    else:
        assert answer.startswith("WAITS: ") and "git's settings" not in answer, answer


def test_a_go_on_in_the_same_turn_is_not_held_for_its_config_either(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    coder = [
        step(edit("two", "TWO-agent")),
        text("A"),
        step(edit("three", "THREE-agent", id="e2")),
        text("B"),
    ]
    client, cid, run_id = on_branch(make_client, repo, coder, then=[GO_ON, take("pull_request")])
    wait_run(client, cid, run_id, timeout=LONG)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("WAITS: "), answer
    assert "git's settings" not in answer, answer
