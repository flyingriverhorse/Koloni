"""An approved plan or design as a document of the project (0.2.3): written by KOLONİ at Approve,
as it was approved - never before, never after a Reject, over no file and through no link; a write
that fails stops no work. And what the work is told of it."""

import json
import os
import re
import sys
from pathlib import Path

import pytest

from app.agent import plan_document
from app.agent.plan_document import ADDED, LEFT_OUT, as_document, stem, title
from app.agent.words import approved_work
from app.api import runs
from app.told.orchestrator import APPROVED, APPROVED_DESIGN
from app.workspace import koloni
from app.workspace.views import Refused
from tests.test_agree_first import CARD, PLAN, said_by
from tests.test_chat_flow import text
from tests.test_native_agent import native_app, start  # noqa: F401  (a fixture)
from tests.test_plain_chat_scenarios import say
from tests.test_plan_first_scenarios import planned
from tests.test_spawn import begin, call, spawn, step
from tests.test_spec_and_plan import OWN, SAID, switch
from tests.test_take_in_scenarios import needs_git, ready

GENERIC = ("Context", "Goal", "Steps:", "Overview", "**Summary**")
DAY = r"\d{4}-\d\d-\d\d"
DESIGN = {**CARD, "details": "Why: asked.\n\nDone when\n1. It exports", "name": "CSV dışa aktarım"}


def documents(project_dir):
    """What `.koloni/` holds but its .gitignore: each file's path, the day left out, and its text."""
    top = project_dir / ".koloni"
    return {
        re.sub(DAY, "DAY", one.relative_to(top).as_posix()): one.read_text(encoding="utf-8")
        for one in top.rglob("*")
        if one.is_file() and one.name != ".gitignore"
    }


def approve(client, run_id, **body):
    done = client.post(f"/api/runs/{run_id}/plan/approve", json=body, headers=OWN)
    assert done.status_code == 200, done.text
    return done.json()["run_id"]


def lines_of(snap, role="koloni"):
    return [one["content"] for one in snap["messages"] if one["role"] == role]


# --- the text ---------------------------------------------------------------------------------


def test_the_heads_are_the_ones_the_page_writes():
    page = Path(__file__).parents[1] / "frontend" / "src" / "chat" / "planText.ts"
    source = page.read_text(encoding="utf-8")
    end = "the user left them out:"
    assert f"'{end}'" in source and [f"'{one}'" in source for one in ADDED] == [True]
    for head in LEFT_OUT:
        assert f"`{head.replace(end, '${LEFT_OUT}')}`" in source


@pytest.mark.parametrize(
    ("plan", "called"),
    [
        ("# Gift cards\n\nBuyers can pay with one.\n\n1. a\n2. b", "Gift cards"),
        ("## Plan: **Gift** `cards`\n1. a\n2. b", "Gift cards"),
        ("Buyers can pay with one.\n\n## Hediye kartı\n\nwhy\n\n1. a\n2. b", "Hediye kartı"),
        # Nothing here says what the plan is about: its document goes by the request's words.
        ("Buyers can pay with one.\n\n1. a\n2. b", ""),
        ("Buyers can pay with one.\n\n## Adımlar\n\n1. a\n2. b", ""),
        ("# Plan\n\n1. a\n2. b", ""),
        ("# Plan: Overview\n\n1. a\n2. b", ""),
        *((f"# {one}\n\nwhy\n\n## Gift cards\n\n1. a\n2. b", "") for one in GENERIC),
        # Only a whole word at its start with a mark after it is the kind: the rest is its name.
        ("# Design - Gift cards\n1. a\n2. b", "Gift cards"),
        ("# Login page redesign\n1. a\n2. b", "Login page redesign"),
        ("# Redesign: the login page\n1. a\n2. b", "Redesign: the login page"),
        ("# Port C# to F#\n1. a\n2. b", "Port C# to F#"),
        ("# Pricing plan\n1. a\n2. b", "Pricing plan"),
        ("# Plan-first mode\n1. a\n2. b", "Plan-first mode"),
        ("## Step 1: Add it\n## Step 2: Try", ""),
        ("```\n# a comment\n```\n1. a\n2. b\n\n## Details\n\n# Files", ""),
    ],
)
def test_a_plan_is_called_by_its_first_heading(plan, called):
    assert title(plan) == called


def test_a_plan_turns_document_is_named_by_the_plan_not_by_the_request(
    make_client, wait_run, project_dir
):
    """K179: "let customers keep a..." named the document of a plan for gift cards."""
    client, _model = make_client([text(f"# Gift cards\n\n{PLAN}"), text("Done.")])
    asked = "let customers keep a balance they can pay with"
    cid, run_id = begin(client, project_dir, plan_first="plan", content=asked)
    wait_run(client, cid, run_id)
    wait_run(client, cid, approve(client, run_id))
    assert list(documents(project_dir)) == ["plans/DAY-gift-cards.md"]


@pytest.mark.parametrize("left_out", LEFT_OUT)
def test_steps_are_boxes_one_left_out_is_struck_and_the_users_lines_are_theirs(left_out):
    approved = (
        "Karanlık bir sayfanız olacak.\n\n1. **Renkler** — koyu\n2. Bir düğme\n   (üstte)\n3) Dene\n\n"
        f"{left_out}\n- 2. Bir düğme\n\n"
        f"{ADDED[0]}\n- telefona da bak\n\n"
        "## Details\n\n1. theme.ts\n2. app.ts"
    )
    assert as_document(approved) == (
        "Karanlık bir sayfanız olacak.\n\n- [ ] 1. **Renkler** — koyu\n- ~~2. Bir düğme~~\n"
        "   (üstte)\n- [ ] 3) Dene\n\n"
        f"{left_out}\n- 2. Bir düğme\n\n"
        f"{ADDED[0]}\n- [ ] telefona da bak\n\n"
        "## Details\n\n1. theme.ts\n2. app.ts"
    )


@pytest.mark.parametrize(
    ("approved", "kept"),
    [
        ("One sentence is the plan.", "One sentence is the plan."),
        (
            "## Step 1: Add it\nwhy\n## Step 2 — Try",
            "- [ ] Step 1: Add it\nwhy\n- [ ] Step 2 — Try",
        ),
        ("```\n1. code\n```\n1. a\r\n2. b", "```\n1. code\n```\n- [ ] 1. a\n- [ ] 2. b"),
        # A longer fence holds shorter ones: it is over at one as long.
        (
            "````md\n```\n1. code\n```\n## Details\n````\n1. a\n2. b",
            "````md\n```\n1. code\n```\n## Details\n````\n- [ ] 1. a\n- [ ] 2. b",
        ),
        # (the model's own line that ends as the page's head does strikes nothing)
        (
            "1. a\n2. b\n\nKept, though the user left them out:\n- 2. b",
            "- [ ] 1. a\n- [ ] 2. b\n\nKept, though the user left them out:\n- 2. b",
        ),
        # (two lists are no one list of steps, and nothing says which is: as they were written)
        ("1. a\n2. b\n\nor\n\n1. c", "1. a\n2. b\n\nor\n\n1. c"),
        ("- a\n- b", "- a\n- b"),
    ],
)
def test_what_is_no_one_list_of_steps_stays_as_it_is(approved, kept):
    assert as_document(approved) == kept


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("Işıklı İstanbul için ÇOK güzel şey, evet", "isikli-istanbul-icin-cok-guzel-sey"),
        ("../../etc: CON* <a|b>?\n", "etc-con-a-b"),
        ("暗いモードを追加", "暗いモードを追加"),
        ("тёмная тема", "тёмная-тема"),
        ("x" * 90, "x" * 40),
        ("🙂 …", ""),
    ],
)
def test_a_name_is_safe_on_every_system_in_any_language(said, name):
    assert stem(said) == name


# --- at Approve -------------------------------------------------------------------------------


def test_a_plan_leaves_its_document_once_approved(make_client, wait_run, project_dir):
    client, _model = make_client([text(f"{PLAN}\n\n## Details\n\nexport.py"), text("Done.")])
    cid, run_id, snap = planned(client, project_dir, wait_run, "add an export")
    assert not (project_dir / ".koloni").exists() and not snap["runs"][0]["plan"].get("design")
    work = approve(client, run_id)
    snap = wait_run(client, cid, work)
    boxes = "- [ ] 1. Add the export\n- [ ] 2. Test it\n\n## Details\n\nexport.py\n"
    assert documents(project_dir) == {"plans/DAY-add-an-export.md": boxes}
    (path,) = (project_dir.resolve() / ".koloni" / "plans").iterdir()
    (sent,) = [
        m["content"] for m in snap["messages"] if m["run_id"] == work and m["role"] == "user"
    ]
    whole = f"{PLAN}\n\n## Details\n\nexport.py"
    assert sent == approved_work(whole, False, str(path)) and str(path) in sent
    assert "Done when" not in sent and sent.endswith(f"The approved plan:\n{whole}")
    # The chat says where it is; it is no agent's change, so nothing says one made it.
    assert [re.sub(DAY, "DAY", one) for one in lines_of(snap)] == [
        "The approved plan is in the project: .koloni/plans/DAY-add-an-export.md"
    ]
    assert snap["file_changes"] == [] and lines_of(snap, "landed") == []


def test_a_design_is_asked_on_the_card_and_kept_with_its_steps(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [
                text("For whom? I would say everyone."),
                step(call("agree_first", DESIGN, "a")),
                text("It is on its card."),
                spawn("Coder", "do step 1"),
                text("Done."),
            ],
            "Coder": [text("Built.")],
        }
    )
    cid, run_id = begin(client, project_dir, plan_first="spec", content="an export")
    wait_run(client, cid, run_id)
    asked = say(client, cid, "everyone")
    plan = wait_run(client, cid, asked)["runs"][-1]["plan"]
    assert (plan["design"], plan["status"]) == (True, "proposed")
    assert not (project_dir / ".koloni").exists()
    # (the chat's choice changed meanwhile: it was approved as a design all the same)
    assert switch(client, cid, "off").status_code == 200
    told = f"{PLAN}\n\n{LEFT_OUT[0]}\n- 2. Test it\n\n{ADDED[0]}\n- a button too"
    assert switch(client, cid, "spec").status_code == 200
    work = approve(client, asked, text=told)
    snap = wait_run(client, cid, work)
    ((name, kept),) = documents(project_dir).items()
    assert name == "specs/DAY-csv-disa-aktarim.md"
    assert kept.startswith("- [ ] 1. Add the export\n- ~~2. Test it~~\n")
    assert kept.endswith(f"{ADDED[0]}\n- [ ] a button too\n")
    (sent,) = [
        m["content"] for m in snap["messages"] if m["run_id"] == work and m["role"] == "user"
    ]
    assert APPROVED_DESIGN.endswith("The approved design:\n") and sent.endswith(told)
    assert ".koloni/plans/" in sent and "Done when" in sent
    # Its work is not told to agree on a design first; an answer to another message is.
    leads = [one[0]["content"] for one in model.calls_of["Lead"]]
    assert [SAID in one for one in leads] == [True, True, True, False, False]


def test_asked_with_way_spec_where_it_is_on_a_plan_is_the_design(
    make_client, wait_run, project_dir
):
    """A model that says "spec" of its design, told already how it goes, is not told it again."""
    odd = {**DESIGN, "way": "spec", "name": 7}  # (no name: the document goes by their words)
    ways = [step(call("agree_first", odd, one)) for one in ("a", "b")]
    client, _model = make_client([*ways, text("On its card."), text("Done.")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    (first, _), (second, _) = said_by(snap)
    assert (first, second) == ("succeeded", "succeeded")
    assert snap["runs"][0]["plan"]["design"] is True
    wait_run(client, cid, approve(client, run_id))
    assert list(documents(project_dir)) == ["specs/DAY-please-check-my-greeting.md"]


def test_turned_down_or_refused_nothing_is_written(make_client, wait_run, project_dir):
    client, _model = make_client([text(PLAN), text(PLAN), text("Hello.")])
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    assert client.post(f"/api/runs/{run_id}/plan/reject", json={}, headers=OWN).status_code == 200
    older = say(client, cid, "again")
    wait_run(client, cid, older)
    assert switch(client, cid, "off").status_code == 200
    wait_run(client, cid, say(client, cid, "hello"))
    late = client.post(f"/api/runs/{older}/plan/approve", json={}, headers=OWN)
    assert late.status_code == 409 and not (project_dir / ".koloni").exists()


def test_one_that_stopped_waiting_while_it_was_written_is_taken_back(
    make_client, wait_run, project_dir, monkeypatch
):
    client, _model = make_client([text(PLAN)])
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    written = plan_document.written

    def rejected_meanwhile(*args):
        done = written(*args)
        assert documents(project_dir)
        with client.app.state.session_factory() as session:
            from app.db.models import Run

            run = session.get_one(Run, run_id)
            run.plan = {**run.plan, "status": "rejected"}
            session.commit()
        return done

    monkeypatch.setattr(plan_document, "written", rejected_meanwhile)
    late = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN)
    assert late.status_code == 409 and not (project_dir / ".koloni").exists()
    assert len(client.get(f"/api/conversations/{cid}").json()["runs"]) == 1


def test_a_secret_in_it_is_masked_and_the_work_gets_the_plan_as_it_was(
    make_client, wait_run, project_dir
):
    key = "sk-" + "a1B2" * 10
    client, _model = make_client([text(PLAN), text("Done.")])
    cid, run_id, _snap = planned(client, project_dir, wait_run, f"{key} is the key")
    wait_run(client, cid, approve(client, run_id, text=f"{PLAN}\n3. Use {key}"))
    ((name, kept),) = documents(project_dir).items()
    assert key not in kept and "3. Use ***" in kept
    assert "a1b2" not in name


@pytest.mark.parametrize(
    ("line", "kept"),
    [
        ("Read the token: os.environ['GITHUB_TOKEN']", None),
        ("password: Optional[str]", None),
        ("secret = hashlib.sha256(x)", None),
        ("api_key=settings.api_key", None),
        ("token: refreshToken rotation", None),
        ("API_KEY=abcd1234efgh5678", "API_KEY=***"),
        ("Set API_KEY=abcd1234efgh5678.", "Set API_KEY=***."),
        ("token:config.API_KEY=abcd1234efgh5678", "token:config.API_KEY=***"),
        ('"password": "hunter2hunter2"', '"password": "***"'),
        ("redis://u:pw@h/0", "redis://u:***@h/0"),
        ("ghp_" + "a1" * 18, "***"),
    ],
)
def test_a_literal_secret_is_hidden_and_code_that_names_one_stays(project_dir, line, kept):
    path = plan_document.write(str(project_dir), f"1. {line}", "a", False, [])
    said = (project_dir / path).read_text(encoding="utf-8")
    assert said == f"- [ ] 1. {kept or line}\n"


def test_a_work_that_could_not_start_leaves_no_document(
    make_client, wait_run, project_dir, monkeypatch
):
    client, _model = make_client([text(PLAN), text("Done.")])
    cid, run_id, _snap = planned(client, project_dir, wait_run)

    def broken(*_args):
        assert documents(project_dir)
        raise RuntimeError("no turn")

    with monkeypatch.context() as patched:
        patched.setattr(runs, "start_work", broken)
        with pytest.raises(RuntimeError, match="no turn"):
            client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN)
    assert not (project_dir / ".koloni").exists()
    wait_run(client, cid, approve(client, run_id))  # (still proposed: approved again)
    assert len(documents(project_dir)) == 1


def test_a_disk_that_fails_stops_no_work(make_client, wait_run, project_dir, monkeypatch):
    client, _model = make_client([text(PLAN), text("Done.")])
    cid, run_id, _snap = planned(client, project_dir, wait_run)

    def fails(*_args):
        raise OSError(5, "Input/output error", str(project_dir))

    monkeypatch.setattr(koloni, "write_new", fails)
    snap = wait_run(client, cid, approve(client, run_id))
    (line,) = lines_of(snap)
    assert line.endswith("its work goes on: Input/output error")
    assert snap["runs"][-1]["status"] == "completed"


@pytest.mark.parametrize("way", ["link", "file"])
def test_one_that_cannot_be_written_stops_no_work(
    make_client, wait_run, project_dir, tmp_path, way
):
    client, _model = make_client([text(PLAN), text("Done.")])
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    if way == "file":
        (project_dir / ".koloni").write_text("mine", encoding="utf-8")
    else:
        linked(outside, project_dir / ".koloni")
    snap = wait_run(client, cid, work := approve(client, run_id))
    assert list(outside.iterdir()) == []
    (line,) = lines_of(snap)
    assert line.startswith(
        "The approved plan was not written into the project, and its work goes on"
    )
    (sent,) = [
        m["content"] for m in snap["messages"] if m["run_id"] == work and m["role"] == "user"
    ]
    assert sent == APPROVED + PLAN and snap["runs"][-1]["status"] == "completed"


def linked(to, at):
    if sys.platform == "win32":  # (a junction needs no special rights)
        import _winapi

        _winapi.CreateJunction(str(to), str(at))
    else:
        os.symlink(to, at, target_is_directory=True)


def test_no_file_is_written_over_and_a_gone_folder_is_not_made_again(project_dir, tmp_path):
    first = koloni.write_new(str(project_dir), "plans", "day-a", "one")
    (project_dir / ".koloni" / "plans" / "day-a-2.md").write_text("theirs", encoding="utf-8")
    third = koloni.write_new(str(project_dir), "plans", "day-a", "three")
    assert (first, third) == (".koloni/plans/day-a.md", ".koloni/plans/day-a-3.md")
    assert documents(project_dir) == {
        "plans/day-a.md": "one\n",
        "plans/day-a-2.md": "theirs",
        "plans/day-a-3.md": "three\n",
    }
    with pytest.raises(Refused, match="the folder is gone"):
        koloni.write_new(str(tmp_path / "gone"), "plans", "day-a", "one")
    assert not (tmp_path / "gone").exists()


def test_a_message_instead_of_the_click_brings_the_card_again(make_client, wait_run, project_dir):
    more = {**DESIGN, "plan": f"{PLAN}\n3. A button"}
    client, model = make_client(
        [
            *(step(call("agree_first", DESIGN, "a")), text("On its card.")),
            *(step(call("agree_first", more, "b")), text("On its card again.")),
        ]
    )
    cid, run_id = begin(client, project_dir, plan_first="spec")
    wait_run(client, cid, run_id)
    again = say(client, cid, "also add a button")
    runs = wait_run(client, cid, again)["runs"]
    assert [(one["plan"]["status"], one["plan"]["design"]) for one in runs] == [
        ("proposed", True),
        ("proposed", True),
    ]
    # (the first design stands in what it is sent, so it can make it anew)
    assert "Add the export" in json.dumps(model.calls[2])
    late = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN)
    assert late.status_code == 409 and not (project_dir / ".koloni").exists()


@needs_git
def test_a_cli_at_work_did_not_write_it(native_app, wait_run, project_dir):  # noqa: F811
    """Found new by the look at the project a native CLI's work ends with, it is KOLONİ's write."""
    ready(project_dir)
    client, provider, _ = native_app(
        [{"koloni": "agree_first", "args": CARD}, {"say": "On its card."}],
    )
    cid, run_id = start(client, project_dir, provider, mode="full_access")
    wait_run(client, cid, run_id)
    snap = wait_run(client, cid, approve(client, run_id))
    assert documents(project_dir) and snap["file_changes"] == []
    assert lines_of(snap, "landed") == []
