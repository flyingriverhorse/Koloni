"""The charts of a chat's Canvas (0.2.6): what of a file is drawn, where it is looked for, and what
stays once it is gone (`app.canvas_chart`)."""

import json
import os
import threading
import time
from pathlib import Path

import pytest

from app import canvas_chart
from app.canvas import NotTaken, apply
from app.db.models import Conversation, Project
from tests.conftest import scaled
from tests.test_background_spawn import tool_result
from tests.test_canvas_tool import change, draws
from tests.test_chat_flow import text
from tests.test_claim_scenarios import git_project, setup
from tests.test_plain_chat_scenarios import plain, say
from tests.test_spawn import call, step

LOSS = {"file": "log/loss.csv", "as": "line", "x": "epoch", "y": ["train", "held_out"]}


def held(data, whole=True, **chart):
    """What is drawn of a file that holds `data`."""
    of = {"file": "a.csv", "as": "line", "y": ["y"]} | chart
    return canvas_chart._held(of, data.encode() if isinstance(data, str) else data, whole)


@pytest.mark.parametrize(
    "file, data",
    [
        ("a.csv", "x, y\n1,0.5\n2,\n3,nan\n4,none\n5,0\n"),
        ("a.csv", "x;y\r\n1;0,5\r\n2;\r\n3;inf\r\n4;-\r\n5;0\r\n"),
        ("a.tsv", "x\ty\n1\t0.5\n2\n3\tNaN\n4\t \n5\t0\n"),
        (
            "a.jsonl",
            '{"x": 1, "y": 0.5}\n{"x": 2}\nnot json\n[1]\n{"x": 3, "y": NaN}\n'
            '{"x": 4, "y": true}\n{"x": 5, "y": 0}\n',
        ),
    ],
)
def test_a_cell_with_no_number_is_a_gap_and_never_0(file, data):
    got = held(data, file=file, x="x")
    assert got["rows"] == [[1, 0.5], [2, None], [3, None], [4, None], [5, 0]]
    assert (got["total"], got["missing"]) == (5, [])
    json.dumps(got, allow_nan=False)


@pytest.mark.parametrize(
    "data, rows, passed",
    [
        ("y\n0,45\n0,31\n7\n", [[1, 7]], 2),
        ("x,y\n1,1,234\n2,5\n", [[2, 5]], 1),
        ("x,y\n1,5,\n2,\n", [[1, 5], [2, None]], 0),  # (a last comma: nothing is left over)
        ("x,y\n1,1_000\n", [[1, None]], 0),
    ],
)
def test_no_number_is_drawn_that_is_not_in_the_file(data, rows, passed):
    got = held(data, x="x") if data.startswith("x") else held(data)
    assert (got["rows"], got["passed"]) == (rows, passed)


def test_a_secret_in_a_file_is_masked_before_it_is_kept():
    key = "ghp_" + "a1B2c3D4" * 5
    row = f"{key},{'w' * (canvas_chart.MOST_WORDS - 10)} {key}\n"
    drawn = held(f"x,y,{key}\n{row}", **{"as": "table"}, x="x", y=["y", "z"])
    line = held(f"x,y\n{key},1\n", x="x")
    assert len(drawn["rows"][0]) == 3 and line["rows"][0][1] == 1 and len(drawn["columns"]) == 3
    assert "ghp_" not in json.dumps([drawn, line])


def test_a_half_written_last_line_waits_until_it_is_whole():
    half = held("x,y\n1,5\n2,7", whole=False, x="x")
    assert half["rows"] == [[1, 5]] and half["open"]
    assert held("x,y\n1,5\n2,71\n", whole=False, x="x")["rows"] == [[1, 5], [2, 71]]
    assert held("x,y\n1,5\n2,7", x="x")["rows"] == [[1, 5], [2, 7]]
    assert held("x,", whole=False)["rows"] == held("")["rows"] == []


def test_a_file_as_windows_writes_it_is_read():
    for data in ("\ufeffx,y\r\n1,5\r\n".encode(), "x,y\r\n1,5\r\n".encode("utf-16")):
        assert held(data, x="x")["rows"] == [[1, 5]]


def test_a_long_line_keeps_rows_of_the_file_and_its_last_as_it_grows():
    def drawn(n):
        return held("y\n" + "".join(f"{i * 3}\n" for i in range(1, n + 1)))

    many = drawn(5001)
    assert many["total"] == 5001 and 200 <= len(many["rows"]) <= canvas_chart.MOST_POINTS
    assert all(y == x * 3 for x, y in many["rows"])
    assert many["rows"][0][0] == 1 and many["rows"][-1][0] == 5001
    assert {x for x, _ in many["rows"][:-1]} <= {x for x, _ in drawn(5050)["rows"]}
    assert len(drawn(400)["rows"]) <= canvas_chart.MOST_POINTS


def test_each_way_draws_its_own_part_of_the_file():
    rows = "".join(f"day {i},{i},{i if i % 5 == 0 else ''}\n" for i in range(1, 33))
    data = "day,a,b\n" + rows
    # The numbers: each column's last, which may stand in an older row.
    assert held(data, **{"as": "numbers"}, x="day", y=["a", "b"])["rows"] == [
        ["day 30", 30, 30],
        ["day 32", 32, None],
    ]
    bars = held(data, **{"as": "bars"}, x="day", y=["a"])["rows"]
    assert len(bars) == 24 and bars[0] == ["day 9", 9]
    table = held(data, **{"as": "table"}, x="day", y=["a", "b"])["rows"]
    assert len(table) == 12 and table[-1] == ["day 32", "32", None]
    words = held("day;said\n1;Ak, Dere\n", **{"as": "table"}, y=["said"])
    assert words["rows"] == [[1, "Ak, Dere"]]


def test_a_wrong_column_is_said_with_those_there_are():
    got = held("epoch,loss\n1,2\n2,1\n", x="round", y=["loss", "acc"])
    assert got["missing"] == ["round", "acc"] and got["columns"] == ["epoch", "loss"]
    assert got["rows"] == [[1, 2, None], [2, 1, None]]


@pytest.mark.parametrize(
    "chart",
    [
        "a.csv",
        {"file": "a.csv", "as": "pie", "y": ["a"]},
        {"file": "a.csv", "as": ["line"], "y": ["a"]},
        {"file": "a.csv", "as": "line", "y": []},
        {"file": "a.csv", "as": "line", "y": list("abcde")},
        {"file": "a.csv", "as": "bars", "y": ["a", "b"]},
        {"file": "a.csv", "as": "line", "y": [1]},
        {"file": "a.py", "as": "line", "y": ["a"]},
        {"as": "line", "y": ["a"]},
        {"file": "a.csv", "as": "line", "y": ["a"], "rows": [[1, 2]]},
    ],
)
def test_what_is_no_chart_is_refused(chart):
    with pytest.raises(NotTaken, match="c: "):
        apply({}, {"put": [{"id": "c", "chart": chart}]}, "model")


# --- Where the file is looked for --------------------------------------------------------


@pytest.fixture
def chart(client, tmp_path):
    """`look` at one chart of a chat, among these folders: the project, then the agents'."""
    with client.app.state.session_factory() as session:
        session.add(project := Project(name="p", root_path=str(tmp_path)))
        session.flush()
        session.add(chat := Conversation(title="t", project_id=project.id))
        session.commit()

        def look(*among, over=None, **also):
            places = [(None if i == 0 else f"a{i}", root) for i, root in enumerate(among)]
            return canvas_chart.look(session, chat.id, "c", LOSS | also, places, over=over)

        look.cid, look.sessions = chat.id, client.app.state.session_factory
        yield look


def wrote(root, rows, ago=100.0, file="log/loss.csv"):
    """A log of so many rows in a folder, written `ago` seconds ago."""
    path = root / file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("epoch,train,held_out\n" + "".join(f"{i},{i},\n" for i in range(1, rows + 1)))
    os.utime(path, (time.time() - ago,) * 2)
    return path


def test_the_newest_is_drawn_and_stays_when_its_copy_goes(chart, tmp_path):
    project, one, two = (tmp_path / name for name in ("p", "one", "two"))
    for root in (project, one, two):
        root.mkdir()
    none = chart(project, one)
    assert none["rows"] == [] and none["read_at"] is none["why"] is None
    wrote(project, 2, ago=5000)
    assert (chart(project, one)["total"], chart(project, one)["owner"]) == (2, None)
    wrote(one, 3, ago=300)
    assert (chart(project, one)["total"], chart(project, one)["owner"]) == (3, "a1")
    # Another's of the same name, a little newer: no going back and forth. Much newer: that one.
    wrote(two, 4, ago=290)
    assert chart(project, one, two)["owner"] == "a1"
    wrote(two, 5, ago=100)
    assert (chart(project, one, two)["total"], chart(project, one, two)["owner"]) == (5, "a2")
    # Its copy gone: the older files that are left take nothing from it.
    left = chart(project, one)
    assert (left["total"], left["owner"], left["why"]) == (5, "a2", None) and left["read_at"]
    # Written in the project since, it is read there.
    wrote(project, 6, ago=50)
    assert (chart(project, one)["total"], chart(project, one)["owner"]) == (6, None)


def test_the_projects_own_file_in_a_copy_is_the_projects(chart, tmp_path):
    (one := tmp_path / "one").mkdir()
    wrote(tmp_path, 2, ago=500)
    wrote(one, 2, ago=100)
    assert chart(tmp_path, one)["owner"] is None


def test_it_is_read_again_only_when_it_has_changed(chart, tmp_path, monkeypatch):
    path, reads = wrote(tmp_path, 2), []
    real = canvas_chart.project_files.bytes_of
    monkeypatch.setattr(
        canvas_chart.project_files, "bytes_of", lambda *a: reads.append(a) or real(*a)
    )
    assert [chart(tmp_path)["total"] for _ in range(3)] == [2, 2, 2] and len(reads) == 1
    # Another column: another chart, never the other's numbers.
    assert chart(tmp_path, y=["held_out"])["rows"][0] == [1, None] and len(reads) == 2
    # A last line with no line break: read once the file rests, or its writer is done.
    path.write_text("epoch,train\n1,1\n2,2\n3,3")
    os.utime(path, (time.time() - 2 * canvas_chart.AT_REST,) * 2)
    assert chart(tmp_path)["total"] == 3
    (project := tmp_path / "p").mkdir()
    half = wrote(tmp_path / "one", 1)
    half.write_text("epoch,train\n1,1\n2,2")
    for over in (None, "a2"):  # (a2: another agent's work is over, not this one's)
        open_ = chart(project, tmp_path / "one", over=over)
        assert (open_["total"], open_["open"]) == (1, True)
    done = chart(project, tmp_path / "one", over="a1")
    assert (done["total"], done["open"]) == (2, False)


def test_a_file_past_256_kb_is_read_and_one_past_5_mb_keeps_what_was_read(chart, tmp_path):
    row = "1,2,\n"
    path = wrote(tmp_path, 1)
    path.write_text("epoch,train,held_out\n" + row * 100_000)
    assert path.stat().st_size > 256 * 1024 and chart(tmp_path)["total"] == 100_000
    path.write_text("epoch,train,held_out\n" + row * 1_100_000)
    big = chart(tmp_path)
    assert big["total"] == 100_000 and "5 MB" in big["why"]


def test_a_slow_read_of_one_chart_holds_no_other_up(chart, tmp_path, monkeypatch):
    wrote(tmp_path, 2)
    reads, go, real = threading.Event(), threading.Event(), canvas_chart._held

    def slow(*args):
        reads.set()
        go.wait(scaled(30))
        return real(*args)

    monkeypatch.setattr(canvas_chart, "_held", slow)
    of, among = {"file": "log/loss.csv", "as": "line", "y": ["train"]}, [(None, tmp_path)]
    got = []

    def other():
        with chart.sessions() as session:
            got.append(canvas_chart.look(session, chart.cid, "slow", of, among)["total"])

    thread = threading.Thread(target=other)
    thread.start()
    try:
        assert reads.wait(scaled(10))
        monkeypatch.setattr(canvas_chart, "_held", real)
        seen = []
        quick = threading.Thread(target=lambda: seen.append(chart(tmp_path)["total"]))
        quick.start()
        quick.join(scaled(10))
        assert seen == [2] and got == []
    finally:
        go.set()
        thread.join()
    assert got == [2]


@pytest.mark.parametrize("name", [".koloni", "KOLONI~1"])
def test_no_copys_file_is_read_as_the_projects(chart, tmp_path, monkeypatch, name):
    """Nor by the short name Windows gives the folder (said here on every system)."""
    wrote(tmp_path, 3, file=f"{name}/copies/a.csv")
    real = Path.resolve
    monkeypatch.setattr(
        Path, "resolve", lambda *a, **k: Path(str(real(*a, **k)).replace("KOLONI~1", ".koloni"))
    )
    got = chart(tmp_path, file=f"{name}/copies/a.csv")
    assert got["rows"] == [] and got["why"] == canvas_chart.NOT_OPENED


@pytest.mark.parametrize("file", [".env.csv/../.env", "../out.csv", "secrets/../../out.csv"])
def test_nothing_outside_the_project_is_read(chart, tmp_path, file):
    (project := tmp_path / "p").mkdir()
    for path in (tmp_path / "out.csv", project / ".env"):
        path.write_text("epoch,train\n1,1\n")
    got = chart(project, file=file)
    assert got["rows"] == [] and got["why"] == canvas_chart.NOT_OPENED


def test_a_link_or_a_second_name_is_not_read(chart, tmp_path):
    (project := tmp_path / "p").mkdir()
    out = wrote(tmp_path, 3, file="out.csv")
    os.link(out, project / "hard.csv")
    assert chart(project, file="hard.csv")["rows"] == []
    try:
        (project / "link.csv").symlink_to(out)
    except OSError:
        return  # (Windows, without the right to make one)
    got = chart(project, file="link.csv")
    assert got["rows"] == [] and got["why"] == canvas_chart.NOT_OPENED


# --- As the Orchestrator and the page reach it -------------------------------------------


def reading(client, cid, thing="loss"):
    return client.get(f"/api/conversations/{cid}/canvas/{thing}/reading")


def test_what_an_agent_wrote_in_its_copy_stands_after_the_copy(
    make_client, wait_run, project_dir, monkeypatch
):
    """The page never looked while the Coder worked; git ignores the file, so nothing of it is
    taken in: the chart has it all the same."""
    git_project(project_dir, monkeypatch)
    (project_dir / ".gitignore").write_text("log/\n")
    log = "epoch,train,held_out\n1,0.9,\n2,0.5,0.7"
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                draws("drew", put=[{"id": "loss", "chart": LOSS | {"title": "Loss"}}]),
                step(
                    call(
                        "spawn_agent", {"role": "Coder", "task": "train", "background": False}, "s"
                    )
                ),
                text("Done."),
            ],
            "Coder": [
                step(call("write_file", {"path": "log/loss.csv", "content": log}, "w")),
                text("Trained."),
            ],
        },
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    told = tool_result(model.calls_of["Lead"][1], "drew")
    assert "chart, line of train, held_out in log/loss.csv (its file is not there yet)" in told
    assert not (project_dir / "log").exists(), snap["tool_calls"]
    got = reading(client, cid).json()
    assert got["rows"] == [[1, 0.9, None], [2, 0.5, 0.7]], (got, snap["tool_calls"])
    assert got["whose"] == "Coder" and got["read_at"]


def test_the_orchestrator_is_told_what_kolonis_look_found(make_client, wait_run, project_dir):
    wrote(project_dir, 3)
    (project_dir / "one.csv").write_text("loss\n0,45\n7\n")
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                draws(
                    "drew",
                    put=[
                        # (Its whole path, as some models write it.)
                        {"id": "a", "chart": LOSS | {"file": str(project_dir / "log/loss.csv")}},
                        {"id": "b", "chart": LOSS | {"y": ["acc"]}},
                        {"id": "c", "chart": {"file": "one.csv", "as": "line", "y": ["loss"]}},
                    ],
                ),
                draws("secret", put=[{"id": "x", "chart": LOSS | {"file": "secrets/.env.csv"}}]),
                draws("out", put=[{"id": "x", "chart": LOSS | {"file": "../out.csv"}}]),
                draws("read"),
                text("Done."),
            ]
        },
    )
    wait_run(client, cid, run_id)
    lead = model.calls_of["Lead"]
    told = tool_result(lead[1], "drew")
    assert "- a: chart, line of train, held_out in log/loss.csv (3 rows read)" in told
    assert "no column acc, it has: epoch, train, held_out" in told
    assert "(1 rows read; 1 more passed over: more cells than the header has)" in told
    assert "not in the project" in tool_result(lead[3], "out")
    assert "(3 rows read)" in tool_result(lead[4], "read")
    things = client.get(f"/api/conversations/{cid}/canvas").json()["things"]
    assert things[0]["chart"] == LOSS and len(things) == 3, tool_result(lead[2], "secret")
    assert reading(client, cid, "nobody").status_code == 404


def test_a_chat_with_no_folder_has_no_chart(make_client, wait_run):
    client, model = make_client({"Lead": [draws("d", put=[{"id": "a", "chart": LOSS}]), text("x")]})
    cid = plain(client)
    wait_run(client, cid, say(client, cid))
    assert "this chat has no folder" in tool_result(model.calls_of["Lead"][1], "d")
    assert change(client, cid, put=[{"id": "loss", "chart": LOSS}]).status_code == 200
    assert reading(client, cid).json()["rows"] == []
