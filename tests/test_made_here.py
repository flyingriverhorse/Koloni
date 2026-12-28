"""What KOLONİ's record knows of a file a line that harms names - an agent of this chat wrote it, in
this same work - told to Full auto's judge as a fact (`app.agent.made_here`): it refused an agent
three times the deletion of a page that agent had written only to look at (28 Dec 2026)."""

import json

import pytest

from app.agent.made_here import named_in
from app.judge import risk_judge
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_candidates_chat import sent
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go, said
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
RECORD = "KOLONİ's record: these files were not there before the user's last message"
PAGE = "<p>a look</p>\n"


@pytest.fixture
def made(tmp_path):
    (tmp_path / "public").mkdir()
    (tmp_path / "public" / "look.html").write_bytes(PAGE.replace("\n", "\r\n").encode())
    return {"public/look.html": PAGE, "public/gone.html": PAGE}


@pytest.mark.parametrize(
    ("line", "cwd"),
    [
        ("rm public/look.html", "."),
        ("Remove-Item -LiteralPath 'public\\look.html'; git status", "."),
        ("npm test\nrm ./public/look.html", "."),
        ("rm look.html", "public"),
    ],
)
def test_a_file_the_line_names_as_the_agent_left_it_is_known(made, tmp_path, line, cwd):
    assert named_in(line, made, tmp_path, cwd) == ["public/look.html"]


@pytest.mark.parametrize(
    "line",
    [
        "rm -r public",  # (the folder, which holds more)
        "rm public/gone.html",  # (not there)
        "rm public/look.html.bak",
        "rm other/public/look.html ../public/look.html /srv/public/look.html",
        "cd other && rm public/look.html",
        "git -C other rm public/look.html",
        "rm public/*",
    ],
)
def test_another_place_or_name_is_not(made, tmp_path, line):
    assert named_in(line, made, tmp_path, ".") == []


def test_one_changed_since_is_not(made, tmp_path):
    (tmp_path / "public" / "look.html").write_text("mine now", encoding="utf-8")
    assert named_in("rm public/look.html", made, tmp_path, ".") == []


def asked_of(judging, wait_run, project_dir, script, *, more=None):
    """The judge's last question, after the turn(s) of `script` in one chat."""
    client, _lead, judge, _executor = judging(
        script, [said("risky", "x")] * 4, [Script([]) for _ in range(4)]
    )
    _, cid, run_id = go(client, project_dir, "show the old price beside the new one")
    wait_run(client, cid, run_id)
    if more:
        wait_run(client, cid, sent(client, cid, more))
    return judge.calls[-1][0]["content"]


def test_the_judge_is_told_of_the_page_an_agent_wrote_and_now_deletes(
    judging,
    wait_run,
    project_dir,
):
    steps = [write("look.html", PAGE), cmd("rm look.html", id="k1"), text("done")]
    prompt = asked_of(judging, wait_run, project_dir, steps)
    assert RECORD in prompt and json.dumps(["look.html"]) in prompt
    assert risk_judge.GUIDANCE["made"] in prompt


def test_it_is_told_nothing_of_a_file_that_was_there_or_came_before_the_users_last_message(
    judging, wait_run, project_dir
):
    (project_dir / "look.html").write_text("the user's\n", encoding="utf-8")
    steps = [write("look.html", PAGE), cmd("rm look.html", id="k1"), text("done")]
    assert RECORD not in asked_of(judging, wait_run, project_dir, steps)


def test_nor_of_one_an_earlier_message_asked_for(judging, wait_run, project_dir):
    steps = [write("report.html", PAGE), text("done"), cmd("rm report.html", id="k1"), text("ok")]
    assert RECORD not in asked_of(judging, wait_run, project_dir, steps, more="tidy up")
