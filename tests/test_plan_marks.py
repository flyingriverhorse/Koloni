"""The boxes of an approved plan's document (0.2.4): KOLONİ sets them by the request's list, on the
lines it made of the plan's steps and on nothing else, and no agent is credited with it."""

import json
import os
from datetime import date
from types import SimpleNamespace

import pytest

from app.agent import plan_document
from app.agent.plan_document import ADDED, LEFT_OUT, as_document
from app.agent.words import approved_work
from app.workspace import koloni
from app.workspace.project_view import ProjectView
from app.workspace.views import Refused
from tests.conftest import Gate
from tests.test_agree_first import PLAN
from tests.test_background_spawn import bg, tool_result
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import a_repository, until_true  # noqa: F401  (a fixture)
from tests.test_plan_document import DESIGN, approve, documents, lines_of
from tests.test_plan_first_scenarios import planned
from tests.test_plan_list import SIX, calling, lists, row
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, call, step
from tests.test_spec_and_plan import OWN
from tests.test_wake_scenarios import settled, woken_one

FOUR = "1. **Add** it\n2. Look\n3. Try\n4. Look"
MARKED, ITS_OWN = "KOLONİ marks its steps there from update_plan", "Only you mark it"


def kept(project_dir):
    """The one document's text, its line ends as they are."""
    (path,) = (project_dir / ".koloni" / "plans").glob("*.md")
    return path.read_bytes().decode()


def update(own, *steps):
    return step(call("update_plan", {"steps": list(steps)}, own))


# --- the text ---------------------------------------------------------------------------------


@pytest.mark.parametrize("end", ["\n", "\r\n"])
def test_only_the_boxes_of_its_steps_are_set(project_dir, end):
    approved = (
        f"Why.\n\n{FOUR}\n\n{LEFT_OUT[0]}\n- 3. Try\n\n{ADDED[0]}\n- a button\n\n"
        "## Details\n\n- [ ] 1. **Add** it, by hand\n- [ ] not a step"
    )
    path = koloni.write_new(str(project_dir), "plans", "day-a", as_document(approved))
    file = project_dir / path
    was = file.read_text(encoding="utf-8")
    file.write_bytes(was.replace("\n", end).encode())
    plan_document.mark(str(project_dir), "plans/day-a.md", approved, {1, 3, 4, 5}, [])
    now = was.replace("- [ ] 1. **Add** it\n", "- [x] 1. **Add** it\n")
    now = now.replace("- [ ] 4. Look", "- [x] 4. Look").replace("- [ ] a", "- [x] a")
    assert now.count("- [x]") == 3 and file.read_bytes().decode() == now.replace("\n", end)
    # A step taken back to work: its box is empty again.
    plan_document.mark(str(project_dir), "plans/day-a.md", approved, set(), [])
    assert file.read_bytes().decode() == was.replace("\n", end)


def test_a_line_somebody_reworded_or_took_out_is_left_alone(project_dir):
    approved = "1. A\n2. B\n3. C\n4. D"
    path = koloni.write_new(str(project_dir), "plans", "day-a", as_document(approved))
    file = project_dir / path
    file.write_bytes(b"mine\n- [X] 1. A\n- [ ] 2. B, better\n- [ ] 4. D\n- [ ] 5. new")
    plan_document.mark(str(project_dir), "plans/day-a.md", approved, {2, 3, 4}, [])
    assert file.read_bytes() == b"mine\n- [ ] 1. A\n- [ ] 2. B, better\n- [x] 4. D\n- [ ] 5. new"
    file.write_bytes(b"\xff\xfe")
    with pytest.raises(UnicodeDecodeError):
        plan_document.mark(str(project_dir), "plans/day-a.md", approved, {1}, [])
    file.unlink()
    with pytest.raises(Refused, match="gone"):
        plan_document.mark(str(project_dir), "plans/day-a.md", approved, {1}, [])
    assert not file.exists()


def test_what_an_editor_saves_while_the_swap_is_refused_is_kept(project_dir, monkeypatch):
    """Windows refuses to replace a file that is open: each try reads it again."""
    approved = "1. A\n2. B"
    path = koloni.write_new(str(project_dir), "plans", "day-a", as_document(approved))
    file, tries = project_dir / path, []

    def replace(temp, target):
        tries.append(target)
        if len(tries) == 1:
            file.write_bytes(file.read_bytes() + b"my note\n")
            raise PermissionError(13, "open elsewhere")
        os.replace(temp, target)

    monkeypatch.setattr(koloni, "os", SimpleNamespace(name="nt", path=os.path, replace=replace))
    plan_document.mark(str(project_dir), "plans/day-a.md", approved, {1}, [])
    assert file.read_bytes() == b"- [x] 1. A\n- [ ] 2. B\nmy note\n" and len(tries) == 2


def test_a_swap_that_is_always_refused_leaves_nothing_behind(project_dir, monkeypatch):
    approved = "1. A\n2. B"
    path = koloni.write_new(str(project_dir), "plans", "day-a", as_document(approved))
    was, wrote = (project_dir / path).read_bytes(), dict(koloni.WROTE)

    def refused(_temp, _target):
        raise PermissionError(13, "open elsewhere")

    monkeypatch.setattr(koloni, "os", SimpleNamespace(name="nt", path=os.path, replace=refused))
    with pytest.raises(Refused, match="could not be written"):
        plan_document.mark(str(project_dir), "plans/day-a.md", approved, {1}, [])
    assert [one.name for one in (project_dir / path).parent.iterdir()] == ["day-a.md"]
    assert (project_dir / path).read_bytes() == was and wrote == koloni.WROTE


# --- who is told to mark it -------------------------------------------------------------------


def test_who_marks_it_is_said_once():
    for plan, design, koloni_does in [
        (PLAN, False, True),
        (PLAN, True, True),  # (of a design's, "Done when" stays the Orchestrator's)
        ("Rename it.", False, False),  # (no steps, no list)
        ("Rename it.", True, False),
    ]:
        told = approved_work(plan, design, "/p/.koloni/plans/a.md")
        assert (MARKED in told, ITS_OWN in told) == (koloni_does, not koloni_does), plan
        assert ('do not change it, but for "Done when"' in told) is (design and koloni_does)


@pytest.mark.parametrize("may_open", [True, False])
def test_koloni_marks_the_document_also_for_an_orchestrator_that_opens_no_agents(
    make_client, wait_run, project_dir, may_open
):
    answers = [text(PLAN), update("u", row(1, "completed")), text("Done.")]
    client, model = make_client(answers)
    if not may_open:
        (lead,) = [one for one in client.get("/api/roles").json() if one["name"] == "Lead"]
        tools = [one for one in lead["tools"] if one != "spawn_agent"]
        done = client.patch(f"/api/roles/{lead['id']}", json={"tools": tools}, headers=OWN)
        assert done.status_code == 200, done.text
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    snap = wait_run(client, cid, work := approve(client, run_id))
    (told,) = [
        m["content"] for m in snap["messages"] if m["run_id"] == work and m["role"] == "user"
    ]
    assert MARKED in told and ITS_OWN not in told
    offered = {one["function"]["name"] for one in model.tool_args[-1]}
    assert "update_plan" in offered and ("spawn_agent" in offered) is may_open
    assert lists(snap, work) and "- [x] 1." in kept(project_dir)


# --- while the work goes on -------------------------------------------------------------------


def test_the_boxes_follow_the_list_also_in_an_answer_a_report_wakes(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [
                text("1. A\n2. B\n3. C"),
                step(
                    call(
                        "update_plan",
                        {
                            "steps": [
                                row(1, "completed", step="A"),
                                row(2, "inProgress", step="B"),
                                row(3, "left_out", step="C", why="no need"),
                            ]
                        },
                        "p1",
                    ),
                    bg("Coder", "do B", "s1"),
                ),
                text("Coder is at work on it"),
                # (a finding on the first step: back to work)
                update(
                    "p2",
                    row(1, "inProgress", step="A", why="the test fails"),
                    row(2, "completed", step="B"),
                    row(4, "completed", step="a button too"),
                ),
                text("B is in."),
            ],
            "Coder": [gate.step(text("B done"))],
        }
    )
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    work = approve(client, run_id, text=f"1. A\n2. B\n3. C\n\n{ADDED[0]}\n- a button too")
    wait_run(client, cid, work)
    theirs = f"\n\n{ADDED[0]}\n- [%s] a button too\n"
    assert kept(project_dir) == "- [x] 1. A\n- [ ] 2. B\n- [ ] 3. C" + theirs % " "
    until_true(lambda: work in client.app.state.runner._answer_over)
    gate.release()
    woken_one(client, cid, 30)
    snap = settled(client, cid, 30)
    assert kept(project_dir) == "- [ ] 1. A\n- [x] 2. B\n- [ ] 3. C" + theirs % "x"
    assert snap["file_changes"] == [] and lines_of(snap, "landed") == []


def test_a_designs_document_is_marked_too(make_client, wait_run, tmp_path):
    """(Seen live, 28 Dec 2026: haiku ticked all seven boxes in the design's document, as it was
    told, and the chat's own list and map said "none done" of finished work.)"""
    (project := tmp_path / "plans" / "app").mkdir(parents=True)  # (a folder of that name is none)
    answers = [step(call("agree_first", DESIGN, "a")), text("On its card.")]
    client, _model = make_client([*answers, update("u", row(1, "completed")), text("Done.")])
    cid, run_id = begin(client, project, plan_first="spec", content="an export")
    wait_run(client, cid, run_id)
    snap = wait_run(client, cid, work := approve(client, run_id))
    assert [one["status"] for one in lists(snap, work)[-1]["steps"]][0] == "completed"
    ((name, kept_there),) = documents(project).items()
    assert name.startswith("specs/") and "- [x] 1." in kept_there and kept_there.count("[x]") == 1


def test_a_list_in_other_words_and_with_no_ids_is_refused(make_client, wait_run, project_dir):
    """(Seen live, 28 Dec 2026: haiku sent the approved six so, twice, past the words beside each
    result: twelve steps, "6 of 12 done", and no box of the document ticked.)"""
    own = [{"step": "Do A", "status": "completed"}, {"step": "Do B", "status": "completed"}]
    ids = [row(1, "completed", step="A"), row(2, "completed", step="B")]
    client, model = make_client(
        [text("1. A\n2. B"), update("u", *own), update("v", *ids), text("Done.")]
    )
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    snap = wait_run(client, cid, work := approve(client, run_id))
    refused = tool_result(model.calls[-1], "u")
    assert "your steps have no ids" in refused and "\n1. A (pending)\n2. B (pending)\n" in refused
    assert [one["status"] for one in snap["tool_calls"] if one["name"] == "update_plan"] == [
        *("succeeded", "failed", "succeeded")
    ]
    assert lists(snap, work)[-1] == {"steps": ids}
    assert kept(project_dir) == "- [x] 1. A\n- [x] 2. B\n"


def test_a_document_that_is_gone_fails_no_call_and_is_not_made_again(
    make_client, wait_run, project_dir, caplog
):
    held = Gate()
    client, model = make_client(
        [text(PLAN), held.step(update("u", row(1, "completed"))), text("Done.")]
    )
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    work = approve(client, run_id)
    (path,) = (project_dir / ".koloni" / "plans").glob("*.md")
    path.unlink()
    held.release()
    snap = wait_run(client, cid, work)
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    assert "Plan shown to the user" in tool_result(model.calls[-1], "u")
    assert not [one for one in documents(project_dir) if one.startswith("plans/")]
    assert "a plan's document was not marked" in caplog.text


@pytest.mark.parametrize("kind", ["codex"])
@pytest.mark.parametrize("native", [True])
def test_a_clis_own_plan_marks_it_and_is_credited_with_no_mark(
    chat,  # noqa: F811
    kind,
    wait_run,
    project_dir,
    monkeypatch,
):
    """Not even where the box of a second step is set while a look has read the first's."""
    chat.stand.plan([calling(kind, "agree_first", way="plan", plan=SIX)])
    run_id = chat("do six things, a plan first")["runs"][-1]["id"]
    looked, seen = ProjectView.changes, []

    def meanwhile(view):
        found = looked(view)
        for path, _old, new in found:
            if path.startswith(".koloni/plans/") and "- [x] 1." in (new or "") and not seen:
                seen.append(path)
                plan_document.mark(str(project_dir), path[len(".koloni/") :], SIX, {1, 2}, [])
        return found

    monkeypatch.setattr(ProjectView, "changes", meanwhile)
    own = [{"step": "Part 1", "status": "completed"}, {"step": "Part 2", "status": "inProgress"}]
    chat.stand.plan([{"plan": own}, {"write": "a.py", "content": "a\n"}, {"say": "Done."}])
    work = approve(chat.client, run_id)
    snap = wait_run(chat.client, chat.cid, work, 30.0)
    assert seen, json.dumps(snap["tool_calls"])[:2000]
    assert kept(project_dir).startswith("- [x] 1. Part 1\n- [x] 2. Part 2\n- [ ] 3. Part 3\n")
    assert [one["path"] for one in snap["file_changes"]] == ["a.py"]


@pytest.mark.parametrize("kind", ["codex"])
@pytest.mark.parametrize("native", [True])
def test_a_cli_that_undoes_a_mark_is_credited_with_it(chat, kind, wait_run, project_dir):  # noqa: F811
    chat.stand.plan([calling(kind, "agree_first", way="plan", plan=SIX)])
    run_id = chat("do six things")["runs"][-1]["id"]
    done = [{"id": 1, "step": "Part 1", "status": "completed"}]
    path = f".koloni/plans/{date.today().isoformat()}-{plan_document.stem('do six things')}.md"
    undo = {"write": path, "content": f"{as_document(SIX)}\n"}
    chat.stand.plan([calling(kind, "update_plan", steps=done), undo, {"say": "Done."}])
    work = approve(chat.client, run_id)
    snap = wait_run(chat.client, chat.cid, work, 30.0)
    assert "[x]" not in kept(project_dir)
    assert [one["path"] for one in snap["file_changes"]] == [path]
