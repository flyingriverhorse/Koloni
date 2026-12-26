"""F799 (live, 25 Dec 2026): answers of two chats at work Native in one project folder each counted
the other's files as their own work ("In the project: run1.log"), a stopped answer that wrote
nothing too. A file the CLI did not say it wrote, while another chat's could have, is said as one
not known whose (`told_changes.BESIDE`)."""

import pytest
from sqlalchemy import select

from app.agent.merge import BESIDE_LANDED
from app.db.models import FileChange
from app.llm.told_changes import TOLD
from tests.conftest import scaled
from tests.test_beside_readers import at_work
from tests.test_chat_flow import text
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_view import run
from tests.test_native_agent import native_app, start  # noqa: F401  (a fixture)
from tests.test_native_copies import changes
from tests.test_parallel import until
from tests.test_spawn import call, spawn, step
from tests.test_take_in_scenarios import needs_git
from tests.test_work_landed_scenarios import landed

LONG = scaled(60)


def two(native_app, project_dir, first, second):  # noqa: F811
    """Two chats of one project: the first at work - it said "Looking." and waits for its `go` -
    as the second begins."""
    client, provider, _ = native_app(first)
    one = start(client, project_dir, provider)
    at_work(client, one[0])
    native_app.rescript(second)
    return client, one, start(client, project_dir, provider)


def waits(go, *then):
    return [{"say": "Looking."}, {"wait_for": str(go)}, *then, {"say": "Done."}]


def test_what_the_other_chats_answer_wrote_is_not_this_ones(native_app, wait_run, project_dir):  # noqa: F811
    go = project_dir.parent / "go"
    client, one, other = two(
        native_app, project_dir, waits(go), [{"write": "b.py", "content": "b = 1\n"}]
    )
    wrote = wait_run(client, *other, timeout=LONG)
    assert landed(wrote) == ["In the project: b.py (+1 −0)."]
    go.touch()  # (the one that wrote is over by now: nobody else is there as this one looks)
    snap = wait_run(client, *one, timeout=LONG)
    assert landed(snap) == [f"{BESIDE_LANDED}: b.py (+1 −0)."], changes(snap)


@pytest.mark.parametrize("other_ends", ["first", "last"])
def test_a_commands_file_is_nobodys_only_while_another_chat_is_at_work(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    other_ends,
):
    """An edit's writer is told by its own words; a command's file may be either's."""
    go, seen, end = (project_dir.parent / name for name in ("go", "seen", "end"))
    tests = {"run": "pytest > run1.log", "output": "", "exit": 0, "touches": {"run1.log": "ok\n"}}
    edit = {"write": "a.py", "content": "a = 1\n"}
    second = waits(end) if other_ends == "last" else [{"say": "Done."}]
    client, one, other = two(
        native_app, project_dir, waits(go, edit, {"wait_for": str(seen)}, tests), second
    )
    if other_ends == "last":
        at_work(client, other[0])
    else:
        wait_run(client, *other, timeout=LONG)
    go.touch()
    # (looked at since the other began: only what the command does after it is asked about here)
    until(client, one[0], lambda s: changes(s), timeout=LONG)
    seen.touch()
    snap = wait_run(client, *one, timeout=LONG)
    end.touch()
    assert landed(wait_run(client, *other, timeout=LONG)) == (
        [f"{BESIDE_LANDED}: a.py and run1.log: +2 −0 in all."] if other_ends == "last" else []
    )
    assert landed(snap) == [
        f"In the project: a.py (+1 −0). {BESIDE_LANDED}: run1.log (+1 −0)."
        if other_ends == "last"
        else "In the project: a.py and run1.log: +2 −0 in all."
    ]
    with client.app.state.session_factory() as session:
        mine = select(FileChange.origin).where(FileChange.run_id == one[1])
        assert session.scalar(mine.where(FileChange.path == "a.py")) == TOLD


@needs_git
def test_what_the_other_chat_did_to_git_is_not_said_of_this_ones_cli(
    native_app,  # noqa: F811
    wait_run,
    repo,  # noqa: F811
):
    """F799-2, F801-5: the worktree KOLONİ opened for the other chat's agent was "Codex opened a
    worktree ... Not reported." here, and the other's commit was said as this answer's."""
    (repo / "lib.txt").write_text("one\ntwo\n", encoding="utf-8")
    run(repo, "add", "lib.txt")
    run(repo, "commit", "-qm", "lib")
    (repo / "lib.txt").write_text("one\ntwo\nthe user's\n", encoding="utf-8")
    go = repo.parent / "go"
    mine = {"write": "lib.txt", "content": "ONE\ntwo\nthe user's\n"}
    client, provider, _ = native_app(
        [mine, *waits(go)],
        default_steps={
            "Lead": [
                step(call("git", {"action": "stage", "paths": ["lib.txt"]}, "g1")),
                step(call("git", {"action": "commit", "message": "Theirs"}, "g2")),
                step(call("git", {"action": "branch", "name": "side", "new": True}, "g3")),
                spawn("Coder", "make a file", "c1"),
                text("It waits."),
            ],
            "Coder": [step(call("write_file", {"path": "c.py", "content": "c\n"}, "w")), text("k")],
        },
    )
    cid, run_id = start(client, repo, provider)
    at_work(client, cid)
    api = client.get("/api/providers").json()[0]
    other = start(client, repo, api)
    seen = wait_run(client, *other, timeout=LONG)
    git = [one["result"] for one in seen["tool_calls"] if one["name"] == "git"]
    assert [one.split()[0] for one in git] == ["Staged", "Committed", "Made"], git
    until(client, other[0], lambda s: s["merges"], timeout=LONG)
    assert "side" in run(repo, "branch", "--show-current")
    assert "koloni/coder" in run(repo, "worktree", "list")
    go.touch()
    wait_run(client, cid, run_id, timeout=LONG)
    # (said once the answer is over)
    told = lambda s: any(m["role"] == "git" for m in s["messages"])  # noqa: E731
    snap = until(client, cid, told, timeout=LONG)
    said = [m["content"] for m in snap["messages"] if m["role"] in ("git", "koloni")]
    assert said == ["The project was switched to branch side during this answer (it was on main)."]
