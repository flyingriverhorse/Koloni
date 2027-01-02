"""B-205: the Orchestrator said the work was done when it was not in the project.

Contract:
- What a sub-agent wrote before it failed is on record: its opener is told what it wrote, and its
  work waits on its card. (Until 0.2.1 a recipe's agents shared one copy, and the agent a Try
  again opened went on from it.)
- At a working turn's end KOLONİ says where its work is, from the records - not the model's words:
  a "landed" message ("In the project: ...", "Not in the project yet: ...", "Nothing reached the
  project."), after the Lead's answer. The Lead is told what Take in put in the project.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.agent import merge as merging
from app.db.models import Agent, FileChange, now
from tests.conftest import over
from tests.kept_helpers import by_call
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_dal_takim import on_branch, repo  # noqa: F401  (`repo`: a fixture)
from tests.test_decisions import chat
from tests.test_parallel import until
from tests.test_spawn import begin, call, spawn, step
from tests.test_take_in_scenarios import LONG, edit, needs_git
from tests.test_take_in_tool import take
from tests.test_work_page import Turn, file, wrote


def landed(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "landed"]


def test_its_opener_is_told_what_a_failed_agent_wrote_and_its_work_waits(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (a git project: the Coder works on a branch of its own)
    project_dir = repo
    client, _model = make_client(
        {
            "Lead": [spawn("Coder", "build", "c1"), text("it failed")],
            "Coder": [step(write("a.py", "a = 1\n")), RuntimeError("its model broke")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = until(client, cid, over, timeout=LONG)
    # Its opener is told from the record what the failed one wrote (K-kanit's line).
    ((status, said),) = by_call(snap)
    assert status == "failed" and 'wrote 1 ("a.py")' in said, said
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert not (project_dir / "a.py").exists()
    assert landed(snap) and landed(snap)[0].startswith("Not in the project yet: a.py"), landed(snap)


def test_a_rejected_card_says_nothing_reached_the_project(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    from tests.test_board_scenarios import ORIGIN
    from tests.test_copy_scenarios import one

    client, _model, cid, run_id = one(
        make_client,
        repo,
        [step(write("notes.txt", "A")), text("A done")],
        permission_mode="full_auto",
    )
    snap = until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"], LONG)
    client.headers["Origin"] = ORIGIN
    assert client.post(f"/api/merges/{snap['merges'][0]['id']}/reject").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert landed(snap) == ["Nothing reached the project."]


def test_a_lead_that_writes_in_the_project_itself_is_said_in_it_and_a_plain_answer_is_not(
    make_client, wait_run, project_dir
):
    from tests.test_spawn import begin

    client, _model = make_client(
        {"Lead": [step(write("b.py", "b = 1\nc = 2\n")), text("written"), text("just words")]}
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert landed(snap) == ["In the project: b.py (+2 −0)."]
    posted = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "and?"},
        headers={"Origin": "http://127.0.0.1:8790"},
    ).json()
    snap = wait_run(client, cid, posted["run"]["id"])
    assert len(landed(snap)) == 1  # (a turn that changed no file: nothing said)


def test_work_that_comes_to_wait_after_its_answer_ended_is_named_under_that_answer(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # G110 (live): a background agent the Orchestrator did not wait for ended after the answer
    # that opened it; the line under that answer stayed "Nothing reached the project." and no line
    # ever said its work waited on its card. The same line is said anew - one line an answer.
    from tests.conftest import Gate
    from tests.test_background_spawn import bg

    lead_on, coder_on = Gate(), Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), lead_on.step(text("at work")), text("read")],
            "Coder": [step(write("a.py", "a = 1\n")), coder_on.step(text("A done"))],
        }
    )
    cid, run_id = begin(client, repo, mode="full_auto")
    lead_on.wait_partial()
    coder_on.wait_partial()  # (its write on record, in its copy: nothing in the project)
    lead_on.release()
    snap = wait_run(client, cid, run_id)
    assert landed(snap) == ["Nothing reached the project."], landed(snap)
    coder_on.release()
    snap = until(client, cid, lambda s: landed(s) != ["Nothing reached the project."], LONG)
    (line,) = landed(snap)
    assert line.startswith("Not in the project yet: a.py waits on its card"), line


def test_work_whose_first_write_came_after_its_answer_ended_gets_the_line_that_answer_lacked(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (review of G110: "open the Coder in the background, answer at once" - the answer ended with
    # no line, as nothing had happened yet; the Coder's work then came to wait on its card and
    # still no line said so)
    from tests.conftest import Gate
    from tests.test_background_spawn import bg

    coder_on = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("at work"), text("read")],
            "Coder": [coder_on.step(step(write("a.py", "a = 1\n"))), text("A done")],
        }
    )
    cid, run_id = begin(client, repo, mode="full_auto")
    coder_on.wait_partial()  # (nothing written yet)
    snap = wait_run(client, cid, run_id)
    assert landed(snap) == [], landed(snap)
    coder_on.release()
    snap = until(client, cid, lambda s: landed(s) != [], LONG)
    (line,) = landed(snap)
    assert line.startswith("Not in the project yet: a.py waits on its card"), line
    (note,) = [one for one in snap["messages"] if one["role"] == "landed"]
    assert note["run_id"] == run_id  # (under that answer)


def test_a_foreground_agents_work_is_not_said_to_wait_while_its_answer_still_runs(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (review of G110's late line: in every chat with a sub-agent, its work came to wait as the
    # Coder ended, and "Not in the project yet: a.py waits on its card ..." stood
    # under an answer still running - while the Orchestrator was about to take it in)
    from tests.conftest import Gate

    lead_on = Gate()
    client, _model = make_client(
        {
            "Lead": [
                spawn("Coder", "do A", "s1"),
                lead_on.step(step(call("take_in", {"agent": "Coder"}, "t1"))),
                text("done"),
            ],
            "Coder": [step(write("a.py", "a = 1\n")), text("A done")],
        }
    )
    cid, run_id = begin(client, repo, mode="full_auto")
    lead_on.wait_partial()  # (the Coder has ended; the Lead's answer still runs)
    assert landed(client.get(f"/api/conversations/{cid}").json()) == []
    lead_on.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert landed(snap) == ["In the project: a.py (+1 −0)."], landed(snap)


def test_an_agent_that_changed_nothing_after_its_answer_leaves_its_line_as_it_was(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    project_dir = repo  # (a branch of its own: it outlives its answer)
    from tests.conftest import Gate
    from tests.test_background_spawn import bg

    coder_on = Gate()
    client, _model = make_client(
        {
            "Lead": [
                step(write("b.py", "b = 1\n"), bg("Coder", "look", "s1")),
                text("ok"),
                text("ok"),
            ],
            "Coder": [coder_on.step(text("nothing to change"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert landed(snap) == ["In the project: b.py (+1 −0)."], landed(snap)
    coder_on.release()
    snap = until(
        client,
        cid,
        lambda s: (
            len(s["runs"]) >= 2
            and all(r["status"] not in ("running", "queued") for r in s["runs"])
            and all(a["status"] not in ("running", "waiting", "queued") for a in s["agents"])
        ),
        LONG,
    )
    assert landed(snap) == ["In the project: b.py (+1 −0)."], landed(snap)


def test_files_waiting_are_named_up_to_three_and_the_rest_counted():
    from app.agent.merge import _named

    assert [_named(["a.py"]), _named(["a.py", "b.py"]), _named(["a.py", "b.py", "c.py"])] == [
        "a.py",
        "a.py and b.py",
        "a.py, b.py and c.py",
    ]
    assert _named(["a", "b", "c", "d", "e"]) == "a, b, c and 2 more"


def test_work_waiting_on_a_card_is_said_with_no_button_of_it():
    """F636: the line named another button than its card showed."""
    from types import SimpleNamespace

    from app.agent.merge import landed

    def card(path, branch=None, taken=None):
        one = {"path": path, "state": "ready", "kind": "modify"}
        return SimpleNamespace(
            status="interrupted",
            branch=branch,
            taken=taken,
            files=[one],
            decided_at=None,
            commit=None,
            kept_in="x",
        )

    class Found(list):
        def all(self):
            return self

    def said(*merges):
        answers = iter([Found(), Found(merges)])  # (the turn's file changes: none; its merges)
        found = SimpleNamespace(
            scalars=lambda _query: next(answers), get=lambda *_: None, execute=lambda _query: []
        )
        return landed(found, "run")

    branch = {"name": "koloni/coder-3f2a91"}
    waits = {"waits": True}
    assert said(card("a.py", branch, waits)) == (
        "Not in the project yet: a.py waits on its card on Work."
    )
    assert said(card("a.py", branch, waits), card("b.py", branch, waits)) == (
        "Not in the project yet: a.py and b.py wait on their card on Work."
    )
    assert said(card("a.py")) == "Not in the project yet: a.py waits on its card on Work."


def test_a_file_changed_back_is_not_in_the_project_and_a_command_there_is_said(
    make_client, wait_run, project_dir
):
    from tests.fakes import Script, ScriptedExecutor
    from tests.test_spawn import begin

    client, _model = make_client(
        {
            "Lead": [
                step(call("read_file", {"path": "hello.py"}, "r")),
                step(write("hello.py", "print('yo')\n")),
                step(write("hello.py", "print('hi')\n", id="w2")),
                step(call("run_command", {"command": "python make.py"}, "rc")),
                text("all done"),
            ]
        },
        executor=ScriptedExecutor([Script(["made\n"])]),
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert [c["status"] for c in snap["commands"]] == ["exited"]
    # (A change on record reached the project and was changed back: said so - "no file change on
    # record reached it" would not be true; what the command wrote is on no record.)
    assert landed(snap) == ["Nothing of this answer is in the project now: hello.py changed back."]


def test_a_changed_file_that_is_gone_since_is_said_deleted(make_client, wait_run, project_dir):
    """Live (2 Jan 2027): "In the project: … and gecici-word.js: +3 −2", which a command deleted."""
    steps = [
        step(call("read_file", {"path": "hello.py"}, "r")),
        step(write("hello.py", "print('yo')\n")),
        step(write("new.py", "x = 1\n", id="w2")),
        text("all done"),
    ]
    client, _model = make_client({"Lead": steps})
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    for name in ("hello.py", "new.py"):
        (project_dir / name).unlink()
    with client.app.state.session_factory() as session:
        said = merging.landed(session, run_id)
    assert said == "In the project: hello.py (deleted)."  # (made and gone: as never there)


@pytest.mark.parametrize(
    ("touched", "command", "expected"),
    [
        (
            ["hello.py", ".koloni/k1/c.py"],
            False,
            ["Nothing of this answer is in the project now: hello.py changed back."],
        ),
        ([".KOLONI/k1/c.py"], False, []),
        ([".koloni/k1/c.py"], True, []),
    ],
)
def test_the_orchestrators_own_files_under_koloni_taken_back_are_not_named(
    make_client, wait_run, project_dir, touched, command, expected
):
    from tests.fakes import Script, ScriptedExecutor

    steps = []
    for i, path in enumerate(touched):
        file = project_dir / path
        if not file.exists():
            file.parent.mkdir(parents=True)
            file.write_text("print('hi')\n", newline="\n")
        steps += [
            step(call("read_file", {"path": path}, f"r{i}")),
            step(write(path, "print('yo')\n", id=f"a{i}")),
            step(write(path, "print('hi')\n", id=f"b{i}")),
        ]
    if command:
        steps.append(step(call("run_command", {"command": "python make.py"}, "rc")))
    client, _model = make_client(
        {"Lead": [*steps, text("all done")]},
        executor=ScriptedExecutor([Script(["made\n"])]),
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert [c["status"] for c in snap["file_changes"]] == ["applied"] * (2 * len(touched))
    assert landed(snap) == expected


def test_a_document_under_koloni_is_said_under_its_answer_and_a_scratch_file_is_not(
    make_client, wait_run, project_dir
):
    made = step(write(".koloni/k1/c.py", "c = 1\n"), write(".koloni/specs/c.md", "c\n", id="d"))
    client, _model = make_client({"Lead": [made, text("written")]})
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert landed(snap) == ["In the project: .koloni/specs/c.md (+1 −0)."]
    change = next(c for c in snap["file_changes"] if c["path"].endswith("c.md"))
    assert client.post(f"/api/file-changes/{change['id']}/revert").status_code == 200
    assert landed(client.get(f"/api/conversations/{cid}").json()) == [
        "Nothing of this answer is in the project now: .koloni/specs/c.md changed back."
    ]


def test_what_went_in_is_read_from_first_record_to_last_and_named_three_with_one_total():
    from app.agent.merge import _in_the_project, _went_in
    from app.db.models import FileChange
    from app.workspace import sha256_text

    def rec(path, before, after, kind="modify", after_from=None, sha=None):
        return FileChange(
            path=path,
            kind=kind,
            before_content=before,
            after_content=after,
            after_sha=sha or sha256_text(after),
            after_from=after_from,
            status="applied",
        )

    went = _went_in(
        [
            rec("made.py", None, "x\n", "create"),
            rec("made.py", "x\n", "", "delete"),  # made, deleted
            rec("back.py", "a\n", "b\n"),
            rec("back.py", "b\n", "a\n"),  # changed back
            rec("gone.py", "a\n", "", "delete"),
            rec(
                "logo.png", None, "(2 KB, image: logo.png as you sent it)", "create", "k1", "f" * 64
            ),
            rec("a.py", "a\n", "a\nb\nc\n"),
            rec("b.py", None, "1\n", "create"),
        ]
    )
    assert went == {"gone.py": "deleted", "logo.png": "binary", "a.py": (2, 0), "b.py": (1, 0)}
    assert _in_the_project(went) == (
        "In the project: gone.py (deleted), logo.png (binary), a.py and 1 more: +3 −0 in all."
    )
    assert _in_the_project({"server.py": (1, 1)}) == "In the project: server.py (+1 −1)."
    # (A merge file with no count - a branch's 31st, a mode-only change - is named, not counted.)
    assert _in_the_project({"a.py": (1, 1), "big.txt": None}) == (
        "In the project: a.py and big.txt: +1 −1 in all."
    )
    assert _in_the_project({"big.txt": None}) == "In the project: big.txt."


EDITED = "In the project: lines.txt (+{} −{})."


@needs_git
@pytest.mark.parametrize(
    "coder, own, line",
    [
        ("TWO", ("three", "3"), EDITED.format(2, 2)),  # merged, then edited elsewhere in it
        ("TWO", ("TWO", "2"), EDITED.format(1, 1)),  # ... and on the very line: counted once
        ("TWO", None, EDITED.format(1, 1)),
        (None, ("three", "3"), EDITED.format(1, 1)),
        (
            "TWO",
            ("TWO", "two"),
            "Nothing of this answer is in the project now: lines.txt changed back.",
        ),
    ],
)
def test_a_file_merged_and_then_edited_counts_what_the_whole_answer_put_in(
    make_client,
    wait_run,
    repo,  # noqa: F811
    coder,
    own,
    line,
):
    """K72 (live): the line gave only the Orchestrator's own edit after its take_in."""
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [*([step(edit("two", coder))] if coder else []), text("A done")],
        then=[*([take()] if coder else []), *([step(edit(*own, id="o"))] if own else [])],
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert landed(snap) == [line], snap["tool_calls"]


def test_merges_and_own_changes_of_a_file_are_one_net_change_or_added_up(client, tmp_path):
    from app.agent.merge import landed as said_of

    pid_cid = chat(client, tmp_path / "shop")

    def told(*events, branch=True):
        """An answer whose events touch a.py in turn: a merge (its branch's own two texts, its
        count) or a change of the Orchestrator's own (two texts)."""
        with client.app.state.session_factory() as session:
            turn, start = Turn(session, pid_cid[1]), now()
            for n, (was, after, *count) in enumerate(events):
                at = start + timedelta(seconds=n)
                agent = session.get_one(Agent, turn.lead)
                over = {}
                if count:
                    agent = turn.agent(f"Coder {n}")
                    one = file("a.py", "applied", kind="changed", additions=count[0], deletions=0)
                    turn.merge(
                        agent,
                        "applied",
                        files=[one],
                        decided_at=at,
                        branch={"name": "koloni/x"} if branch else None,
                    )
                    over = {"decided_at": at, "status": "merged" if branch else "applied"}
                over |= {"before_content": was, "after_content": after, "kind": "modify"}
                session.add(wrote(agent, "a.py", created_at=at, after_sha=str(n), **over))
            session.commit()
            (tmp_path / "shop" / "a.py").write_text(events[-1][1], encoding="utf-8", newline="")
            return said_of(session, turn.run)

    line = "In the project: a.py (+{} −0)."
    assert told(("a\n", "a\nb\n"), ("a\nb\n", "a\nb\nc\n", 1)) == line.format(2)
    # two branches one after the other, then an edit
    two = [("a\n", "a\nb\n", 1), ("a\nb\n", "a\nb\nc\n", 1)]
    assert told(*two, ("a\nb\nc\n", "a\nb\nc\nd\n")) == line.format(3)
    # a merge between two of its own: their net change has it
    own = [("a\n", "a\nb\n"), ("a\nb\n", "a\nb\nc\n", 1), ("a\nb\nc\n", "a\nb\nc\nd\n")]
    assert told(*own) == line.format(3)
    # the branch began elsewhere (the project had moved on): added up
    assert told(("a\n", "a\nb\n", 1), ("z\na\nb\n", "z\na\nb\nc\n")) == line.format(2)
    # its own change taken back to what the merge left: the merge's stands
    back = [("a\nb\n", "a\nb\nc\n"), ("a\nb\nc\n", "a\nb\n")]
    assert told(("a\n", "a\nb\n", 1), *back) == line.format(1)
    # a copy taken in file by file: its records are in the project already, never counted twice
    assert told(("a\n", "a\nb\n", 1), branch=False) == line.format(1)


def test_a_file_whose_merge_has_no_count_is_not_given_the_last_changes_alone():
    """A branch's 31st file has no count: with the Orchestrator's own +1 after it the whole is not
    known, and "+1 −0" would be a wrong whole."""
    at = datetime(2026, 12, 26, tzinfo=UTC)
    own = FileChange(kind="edit", before_content="a\n", after_content="a\nb\n")
    uncounted = merging._Took(at, None, None)
    assert merging._both("a.txt", [own], [uncounted], [(1, 0)], []) == {"a.txt": None}
    assert merging._both("a.txt", [own], [uncounted], ["deleted"], []) == {"a.txt": "deleted"}
