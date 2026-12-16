"""16 Dec 2026 (the owner): a drop in tests is a fact, never red - but a push that waits for the
tests ("push it when the tests pass") leaves the machine, so where tests went away in what it
sends it waits for your card, whatever turn, chat or command took them: the test files its commits
removed (read off git) and the drops in a count on record since what they were made on (the
Checked notes' "count" rows) - `push_judge.sent_tests`, `JudgeMixin._drops_on_record`,
`push_ask.says`. A push with nothing gone, or a drop put back, goes on the judge's yes as before.
Each origin is a bare repository beside the project: nothing reaches a network."""

import pytest

from app.agent import take_in_gates
from app.db.models import Conversation, Message, Project, Run
from app.judge import push_ask
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go, said
from tests.test_full_auto_judge_classes import measured  # noqa: F401  (a fixture)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_push_judge import (  # noqa: F401  (a fixture)
    BRANCH,
    card,
    card_says,
    commit,
    git,
    pushed,
    sent_on_word,
)
from tests.test_push_leave import day, day_on  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]

WAITS = "Push it when the tests pass."
KEY = ". python -m pytest -q"


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def on_record(holder, was, now, current=None, at=None):
    """The Lead's first step: an earlier answer of this chat on record - its Checked note says
    `was` → `now` ("count", as `BeforeMixin._green` writes it; its pass at `at`, unsaid: none
    kept) - and the project's last passing run of the suite is `current` (unsaid: `now`); then the
    push."""

    async def step(_on_delta):
        runner = holder[0].app.state.runner
        with runner._factory() as session:
            chat = session.query(Conversation).one()
            earlier = Run(conversation_id=chat.id, status="completed", by_user=True)
            session.add(earlier)
            session.flush()
            drop = {"key": KEY, "what": "ran", "was": was, "now": now, **({"at": at} if at else {})}
            row = {
                "kind": "count",
                "state": "note",
                "text": f"{was} → {now}: drop",
                "command": "python -m pytest -q",
                "started_at": None,
                "counts": None,
                "count": drop,
            }
            session.add(
                Message(
                    conversation_id=chat.id,
                    run_id=earlier.id,
                    role="checked",
                    content=row["text"],
                    blocks={"rows": [row]},
                )
            )
            project = session.get_one(Project, chat.project_id)
            ran = now if current is None else current
            project.tests_green = {KEY: {"ran": ran, "skipped": 0, "at": "x", "ids": None}}
            session.commit()
        return cmd("git push")

    return step


def answered(measured, holder, first):  # noqa: F811
    """A Full auto chat whose Lead pushes (`first`, then a word); the judge finds it fine and the
    day's question reads "push it when the tests pass" as asking for it, on the tests."""
    client, _lead, judged, executor = measured(
        [first, text("x")], [said("fine"), day("yes", WAITS, condition="tests")], []
    )
    holder.append(client)
    return client


def test_a_drop_an_earlier_answer_recorded_holds_a_push_that_waits_for_the_tests(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
):
    # (a later turn: this answer ran no run_checks, the count fell in an earlier one - 196 to 184)
    holder: list = []
    client = answered(measured, holder, on_record(holder, 196, 184))
    _pid, cid, run_id = go(client, pushed, WAITS)
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    why = card_says(client, cid, asked)
    assert why.startswith(push_ask.TESTS_WENT.split("{")[0]), why
    assert "196 → 184: 12 fewer tests ran than at the last passing run" in why, why
    assert not sent_on_word(pushed)


def test_a_test_file_a_command_removed_in_what_the_push_sends_holds_it(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
):
    # (git sees it, whoever cut it: committed on origin, then removed by a command and committed)
    (pushed / "tests").mkdir()
    commit(pushed, "tests/test_old.py", "def test_old():\n    pass\n", "a test")
    git(pushed, "push", "-q", "origin", BRANCH)
    git(pushed, "rm", "-q", "tests/test_old.py")
    git(pushed, "commit", "-q", "-m", "drop the old test")
    client = answered(measured, [], cmd("git push"))
    _pid, cid, run_id = go(client, pushed, WAITS)
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    why = card_says(client, cid, asked)
    assert "test files removed in the commits this push sends: 1 file" in why, why
    assert "tests/test_old.py" in why and not sent_on_word(pushed), why


@pytest.mark.parametrize("case", ["nothing went", "a drop put back"])
def test_a_push_with_nothing_gone_goes_on_the_judges_yes(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    case,
):
    # (the control: no drop, no removed file - and a drop whose count came back, 196 → 184 then
    # 196 again: the push goes as before)
    holder: list = []
    first = on_record(holder, 196, 196) if case == "a drop put back" else cmd("git push")
    client = answered(measured, holder, first)
    _pid, cid, run_id = go(client, pushed, WAITS)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and sent_on_word(pushed), ran


def test_a_wanted_drop_pushed_in_its_turn_holds_no_later_push(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
):
    # (the review: a wanted drop, 196 → 184, committed and pushed in its turn - its note is written
    # at the answer's end, after that commit; the next push, which only adds tests (190), is read by
    # the pass's own time, before that commit: no card)
    git(pushed, "push", "-q", "origin", BRANCH)  # (the first push: the drop's commit is on origin)
    (pushed / "tests").mkdir()
    commit(pushed, "tests/test_new.py", "def test_new():\n    pass\n", "add tests")
    holder: list = []
    first = on_record(holder, 196, 184, current=190, at="2000-01-01T00:00:00+00:00")
    client = answered(measured, holder, first)
    _pid, cid, run_id = go(client, pushed, WAITS)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and sent_on_word(pushed), ran


def test_a_git_read_that_fails_holds_the_push(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (the review: a log git does not answer never reads as "it sends nothing")
    from app import git as app_git
    from app.judge import push_judge

    def failing(root, exe, *args, **more):
        return (
            (1, b"", b"")
            if "log" in args and "--name-status" in args
            else real(root, exe, *args, **more)
        )

    real = app_git._in
    monkeypatch.setattr(app_git, "_in", failing)
    with pytest.raises(app_git.Refused):
        push_judge.sent_tests(pushed, "HEAD")
    client = answered(measured, [], cmd("git push"))
    _pid, cid, run_id = go(client, pushed, WAITS)
    card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert not sent_on_word(pushed)


def test_a_moved_test_is_no_removal_and_a_name_in_any_script_is_read(pushed):  # noqa: F811
    # (the review: `--no-renames` read a moved test as removed; git quoted "test_ş.py" and the test
    # file's name was missed)
    from app.judge import push_judge

    (pushed / "tests").mkdir()
    commit(pushed, "tests/test_a.py", "def test_a():\n    pass\n", "a")
    (pushed / "tests" / "test_ş.py").write_text("def test_s():\n    pass\n", encoding="utf-8")
    commit(pushed, "tests/test_b.py", "def test_b():\n    pass\n", "b and ş")
    git(pushed, "push", "-q", "origin", BRANCH)
    git(pushed, "mv", "tests/test_a.py", "tests/test_moved.py")
    git(pushed, "rm", "-q", "tests/test_ş.py")
    git(pushed, "mv", "tests/test_b.py", "helper_b.py")
    git(pushed, "commit", "-q", "-m", "move, drop, demote")
    sent = push_judge.sent_tests(pushed, "HEAD")
    assert sorted(sent.removed) == ["tests/test_b.py", "tests/test_ş.py"], sent
