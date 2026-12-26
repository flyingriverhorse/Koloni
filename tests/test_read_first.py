"""write_file over a file that is there and that the agent has not read in this answer is refused.
Seen live, 26 Dec 2026: an Orchestrator read a file in one answer, other chats added to it, and in
its next answer it wrote the whole file from what it remembered: their work was gone, silently."""

from app.agent import NOT_AS_READ, NOT_READ
from app.agent.claims_mixin import JUST_READ, PART_READ, shown_through
from tests.test_agree_first import said_by
from tests.test_chat_flow import text
from tests.test_claim_scenarios import calls, git_project, write
from tests.test_claims import edit, hello, one, read, said_first, start
from tests.test_plain_chat_scenarios import say
from tests.test_spawn import call, spawn, step
from tests.test_take_in_scenarios import needs_git

UNREAD = ("failed", NOT_READ.format(path="hello.py"))
WRITTEN = ("succeeded", "applied: hello.py (+1 -1)")


def whole(line, id, path="hello.py"):
    return step(write(path, line, id))


def test_what_was_added_since_an_earlier_answer_is_not_written_over(
    make_client, wait_run, project_dir
):
    client, _model, cid = one(
        make_client,
        project_dir,
        [
            read("hello.py", "r1"),
            text("Here is the design."),
            whole("print('mine')\n", "w1"),
            read("hello.py", "r2"),
            whole("print('theirs')\nprint('mine')\n", "w2"),
            whole("print('again')\n", "w3"),  # (its own by now: no second look)
            text("Done."),
        ],
    )
    wait_run(client, cid, start(client, cid))
    (project_dir / "hello.py").write_text("print('theirs')\n", encoding="utf-8")  # another chat's
    snap = wait_run(client, cid, say(client, cid, "go on"))
    refused, *made = said_by(snap, "write_file")
    assert refused == UNREAD and [status for status, _ in made] == ["succeeded"] * 2
    assert hello(project_dir) == "print('again')\n"


def test_a_new_file_and_an_empty_one_are_written_with_no_look(make_client, wait_run, project_dir):
    (project_dir / "empty.py").write_text("", encoding="utf-8")
    client, _model, cid = one(
        make_client,
        project_dir,
        [whole("a\n", "w1", "new.py"), whole("b\n", "w2", "empty.py"), text("Done.")],
    )
    snap = wait_run(client, cid, start(client, cid))
    assert [status for status, _ in calls(snap, "Lead", "write_file")] == ["succeeded"] * 2


def test_one_gone_since_it_was_read_is_a_new_file(make_client, wait_run, project_dir):
    """Told to read it again, the agent could not: there is nothing to read."""

    async def gone(on_delta):
        (project_dir / "hello.py").unlink()
        return whole("print('new')\n", "w1")

    client, _model, cid = one(make_client, project_dir, [read("hello.py"), gone, text("Done.")])
    snap = wait_run(client, cid, start(client, cid))
    assert calls(snap, "Lead", "write_file")[0][0] == "succeeded"
    assert hello(project_dir) == "print('new')\n"


def test_an_edit_is_no_reading_of_the_whole_file(make_client, wait_run, project_dir):
    """An edit is made on what the file holds now and shows nothing of the rest."""
    client, _model, cid = one(
        make_client,
        project_dir,
        [
            edit("'hi'", "'hello'", "e1"),
            whole("print('mine')\n", "w1"),
            read("hello.py"),
            edit("'hello'", "'hey'", "e2"),
            whole("print('mine')\n", "w2"),
            text("Done."),
        ],
    )
    snap = wait_run(client, cid, start(client, cid))
    assert calls(snap, "Lead", "write_file") == [UNREAD, WRITTEN]


def test_an_edit_does_not_hide_what_another_changed_since_the_reading(
    make_client, wait_run, project_dir
):
    async def changed(on_delta):
        (project_dir / "hello.py").write_text("print('hi')\ntheirs = 1\n", encoding="utf-8")
        return edit("'hi'", "'hello'", "e1")

    client, _model, cid = one(
        make_client,
        project_dir,
        [read("hello.py"), changed, whole("print('mine')\n", "w1"), text("Done.")],
    )
    snap = wait_run(client, cid, start(client, cid))
    ((status, said),) = calls(snap, "Lead", "write_file")
    assert (status, said) == ("failed", NOT_AS_READ.format(path="hello.py"))
    assert "theirs = 1" in hello(project_dir)


@needs_git
def test_in_its_copy_a_sub_agent_reads_it_once_however_it_names_it(
    make_client, wait_run, project_dir, monkeypatch
):
    """By its full path in the copy too, as MCP servers' tools are given it."""
    git_project(project_dir, monkeypatch)

    async def by_full_path(on_delta):
        (copy,) = filter(None, client.app.state.runner._copies.values())
        return read(str(copy.root / "hello.py"), "r1")

    client, _model, cid = one(
        make_client,
        project_dir,
        {
            "Lead": [spawn("Coder"), text("Done.")],
            "Coder": [
                whole("print('mine')\n", "w1"),
                by_full_path,
                whole("print('mine')\n", "w2"),
                text("Done."),
            ],
        },
    )
    snap = wait_run(client, cid, start(client, cid), 30)
    assert [said_first(one) for one in calls(snap, "Coder", "write_file")] == [UNREAD, WRITTEN]


def test_a_file_in_another_folder_the_chat_works_in_is_read_first_too(
    make_client, wait_run, project_dir, tmp_path
):
    other = tmp_path / "other"
    other.mkdir()
    (other / "b.py").write_text("theirs\n", encoding="utf-8")
    path = str(other / "b.py")
    client, _model, cid = one(
        make_client,
        project_dir,
        [whole("mine\n", "w1", path), read(path), whole("mine\n", "w2", path), text("Done.")],
    )
    snap = wait_run(client, cid, start(client, cid, also_in=[str(other)]))
    (refused, said), (made, _) = calls(snap, "Lead", "write_file")
    assert (refused, made) == ("failed", "succeeded") and "read it first" in said


def test_an_agent_with_no_read_file_is_not_sent_to_it(make_client, wait_run, project_dir):
    client, _model, cid = one(
        make_client,
        project_dir,
        {
            "Lead": [spawn("Scribe"), text("Done.")],
            "Scribe": [whole("print('mine')\n", "w1"), text("Done.")],
        },
    )
    role = client.post("/api/roles", json={"name": "Scribe", "tools": ["write_file"]})
    assert role.status_code == 201, role.text
    snap = wait_run(client, cid, start(client, cid), 30)
    assert [said_first(one) for one in calls(snap, "Scribe", "write_file")] == [WRITTEN]


def part(id, **args):
    return step(call("read_file", {"path": "hello.py", **args}, id))


def test_a_file_read_in_part_is_not_written_whole(make_client, wait_run, project_dir):
    """The refusal leaves two ways: the rest read, or edit_file."""
    (project_dir / "hello.py").write_text("one\ntwo\nthree\n", encoding="utf-8")
    client, _model, cid = one(
        make_client,
        project_dir,
        [
            part("r1", limit=1),
            whole("mine\n", "w1"),
            part("r2", offset=9),
            whole("mine 2\n", "w2"),
            part("r3", offset=3),  # (a gap: line 2)
            whole("mine 3\n", "w3"),
            edit("three", "THREE"),
            part("r4", limit=2),
            part("r5", offset=3),
            whole("mine\n", "w4"),
            text("Done."),
        ],
    )
    snap = wait_run(client, cid, start(client, cid))
    refused = ("failed", PART_READ.format(path="hello.py"))
    *before, last = said_by(snap, "write_file")
    assert before == [refused] * 3 and last[0] == "succeeded", last
    assert said_by(snap, "edit_file")[0][0] == "succeeded" and hello(project_dir) == "mine\n"


def test_a_line_cut_short_was_not_shown_whole(make_client, wait_run, project_dir):
    (project_dir / "hello.py").write_text("a\n" + "x" * 5000 + "TAIL\n", encoding="utf-8")
    client, _model, cid = one(
        make_client,
        project_dir,
        [read("hello.py", "r1"), whole("mine\n", "w1"), edit("TAIL", "END"), text("Done.")],
    )
    snap = wait_run(client, cid, start(client, cid))
    assert said_by(snap, "write_file") == [("failed", PART_READ.format(path="hello.py"))]
    assert hello(project_dir).endswith("END\n")


def test_how_far_a_reading_shows_a_file():
    said = "     3\tc\n     4\td\n[showing lines 3-4 of {}]\n[the file: LF]"
    assert [shown_through(said.format(9), at) for at in (0, 1, 2, 3, 6)] == [0, 1, 4, 4, 6]
    assert shown_through(said.format(4), 2) is None
    assert shown_through("[no lines at offset 9; the file has 4 lines]", 2) == 2


def test_written_in_the_step_that_reads_it(make_client, wait_run, project_dir):
    """What it writes was composed before the reading was seen: the next step may."""
    client, _model, cid = one(
        make_client,
        project_dir,
        [
            step(call("read_file", {"path": "hello.py"}, "r1"), write("hello.py", "mine\n", "w1")),
            whole("print('hi')\nmine\n", "w2"),
            step(call("read_file", {"path": "hello.py"}, "r2"), write("hello.py", "own\n", "w3")),
            text("Done."),
        ],
    )
    snap = wait_run(client, cid, start(client, cid))
    refused, *made = said_by(snap, "write_file")
    assert refused == ("failed", JUST_READ.format(path="hello.py"))
    assert [status for status, _ in made] == ["succeeded"] * 2  # (its own by then)


def test_with_no_read_file_it_writes_over_its_own_that_another_changed(
    make_client, wait_run, project_dir
):
    async def changed(on_delta):
        (project_dir / "hello.py").write_text("theirs\n", encoding="utf-8")
        return whole("two\n", "w2")

    client, _model, cid = one(
        make_client,
        project_dir,
        {
            "Lead": [spawn("Scribe"), text("Done.")],
            "Scribe": [whole("one\n", "w1"), changed, text("Done.")],
        },
    )
    assert client.post("/api/roles", json={"name": "Scribe", "tools": ["write_file"]}).is_success
    snap = wait_run(client, cid, start(client, cid), 30)
    assert [status for status, _ in calls(snap, "Scribe", "write_file")] == ["succeeded"] * 2
