"""R, second round (the review's probes, the main session's rule): a drop against the project's last
green run - fewer tests run, more skipped - is "not this turn's change" only where that is shown;
anything the turn may have done is its own, as before R: a command that may write (in a recipe's
copy too, `git rm && git commit`, `git mv`), a test file edited with a skip or an xfail, a removal
of another turn's whose suite ended after its answer. A fake model and a scripted executor."""

import subprocess
import sys
import time

import pytest
from sqlalchemy import select

from app.agent import before_mixin, stronger_mixin
from app.db.models import Project
from tests.conftest import scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_before_scenarios import CALC_TESTS, PYTEST, passing, second_turn
from tests.test_proof_end_scenarios import begin, run

pytestmark = pytest.mark.no_po

ONE_LEFT = "def test_one():\n    pass\n"
DROP = "Tests went from 48 to 47 (1 removed)"
NOT_OURS = before_mixin.NOT_OURS.format(said=DROP)


def rows_of(snap, run_id):
    return [
        r
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == run_id
        for r in m["checked"]
    ]


def said(rows):
    return [(r["text"], r["state"]) for r in rows]


def settled(client, cid, run_id):
    """Its Checked rows once none is running (a suite gone on after the answer has ended)."""
    deadline = time.monotonic() + scaled(20)
    while True:
        rows = rows_of(client.get(f"/api/conversations/{cid}").json(), run_id)
        if rows and not any(r["state"] == "running" for r in rows):
            return rows
        assert time.monotonic() < deadline, said(rows)
        time.sleep(0.05)


def green(client):
    with client.app.state.session_factory() as session:
        (tests_green,) = session.scalars(select(Project.tests_green)).all()
    return [one["ran"] for one in (tests_green or {}).values()]


def git(root, *args):
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=scaled(60),
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)


def committed(root):
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")


def held_drop(make_client, wait_run, project_dir, in_git=False):
    """A recipe's copy whose work drops a test (48 to 47) and is held for it, its turn over:
    (client, model, chat, turn, its Checked rows)."""
    # (Probe A: the recipe's Coder, in its copy, runs a script that rewrites tests/test_calc.py
    # with one test of two, and fixes calc.py by a tool. Before: "not this turn's change", taken
    # in, the green state 47. Now sent back, and held after its round: why, said.)
    from tests.test_chat_teams_scenarios import OWN, teams_of
    from tests.test_recipe_run_scenarios import made
    from tests.test_recipes_scenarios import graph
    from tests.test_recipes_scenarios import step as part
    from tests.test_spawn import spawn

    (project_dir / "tests").mkdir(exist_ok=True)
    (project_dir / "tests" / "test_calc.py").write_text(CALC_TESTS, encoding="utf-8")
    if in_git:
        committed(project_dir)
    client, model = make_client(
        {
            "Lead": [
                write("a.py", "x = 1\n"),
                text("done"),
                spawn("Coder", "fix it", "c1"),
                *[text(f"done {i}") for i in range(4)],
            ],
            "Coder": [
                run("python regen_tests.py", "k1"),
                write("calc.py", "x = 2\n", "w3"),
                text("fixed"),
            ],
            "Coder 2": [text("nothing to change")],
        },
        executor=ScriptedExecutor(
            [
                passing(48),
                Script(["ok\n"], writes={"tests/test_calc.py": ONE_LEFT}),
                *[passing(47)] * 8,
            ]
        ),
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    wait_run(client, cid, run_id)
    recipe = made(
        client,
        "Just fix it",
        {
            **graph([part("fix", "Fix it", {"role": "Coder"})], [("start", "fix"), ("fix", "end")]),
            "checks": {"tests": True, "review": False},
        },
    )
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={
            "spawn_approval": "never",
            "teams_mode": "manual",
            "teams": [{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
        },
        headers=OWN,
    )
    assert patched.status_code == 200, patched.text
    second = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "fix"}, headers=OWN
    ).json()["run"]["id"]
    return client, model, cid, second, rows_of(wait_run(client, cid, second), second)


@pytest.mark.parametrize("in_git", [False, True], ids=["plain", "git"])
def test_a_command_in_a_recipes_copy_that_rewrites_a_test_file_is_the_turns(
    make_client, wait_run, project_dir, in_git
):
    client, _model, _cid, _second, rows = held_drop(make_client, wait_run, project_dir, in_git)
    assert (DROP, "failed") in said(rows) and (NOT_OURS, "note") not in said(rows), said(rows)
    # (the counts alone failing after its round: not taken in, and why - "removed", Fix it's words)
    (held,) = [r for r in rows if r["kind"] == "not_taken"]
    assert held["reason"] == "removed", held
    assert held["text"] == f"Not taken in: {stronger_mixin.TESTS_REMOVED}", held
    assert (project_dir / "calc.py").exists() is False and green(client) == [48]


def kept_green(client):
    with client.app.state.session_factory() as session:
        (tests_green,) = session.scalars(select(Project.tests_green)).all()
    return next(iter(tests_green.values()))


@pytest.mark.parametrize("word", ["approve", "reject"])
def test_only_the_users_take_in_of_the_held_drop_moves_the_green_count(
    make_client, wait_run, project_dir, word
):
    # (0.1.14: the count of the last green run moves on the user's own word alone - Take in
    # anyway on the row that held the work for its drop; Discard leaves it, as an agent's
    # sentence always does now)
    from tests.test_chat_teams_scenarios import OWN

    client, model, cid, _second, rows = held_drop(make_client, wait_run, project_dir)
    (held,) = [r for r in rows if r["kind"] == "not_taken"]
    assert held["reason"] == "removed" and held["merge_id"], held
    done = client.post(f"/api/merges/{held['merge_id']}/{word}", headers=OWN)
    assert done.status_code == 200, done.text
    kept = kept_green(client)
    if word == "reject":
        assert kept["ran"] == 48 and "taken_in" not in kept, kept
        return
    assert (kept["ran"], kept["skipped"]) == (47, 0), kept
    assert kept["taken_in"] == {"by": "user", "merge": held["merge_id"], "from": [48, 0]}, kept
    # (a later turn of the project at 47 is green against 47)
    model.by_agent["Lead"] = [write("b.py", "y = 1\n", "w9"), text("added b")]
    third = client.post(f"/api/conversations/{cid}/messages", json={"content": "add b"}).json()
    later = said(rows_of(wait_run(client, cid, third["run"]["id"]), third["run"]["id"]))
    assert any(text_.startswith("Tests passed") for text_, _state in later), later
    assert not any(text_.startswith("Tests went") for text_, _state in later), later


class GitExecutor(ScriptedExecutor):
    """Runs a `git …` line for real (each part of `&&`), in its folder; scripts for the rest."""

    async def start(self, command_id, command, cwd, copy=None, links=None, secrets=None, env=None):
        if command.startswith("git "):
            for part in command.split(" && "):
                git(cwd, *part.split()[1:])
        return await super().start(command_id, command, cwd, copy, links, secrets, env)


@pytest.mark.parametrize(
    "line",
    [
        "git rm -q tests/test_old.py && git commit -qm drop",  # (a committed deletion: no "D")
        "git mv tests/test_old.py tests/old_helpers.py",  # (a rename to a file that is no test)
        "python tidy_tests.py",  # (probe B: rewrites a test file the turn also edited by a tool)
    ],
    ids=["committed_rm", "git_mv", "rewrites_an_edited_file"],
)
def test_a_command_in_the_project_that_takes_a_test_away_is_the_turns(
    make_client, wait_run, project_dir, line
):
    (project_dir / "tests").mkdir(exist_ok=True)
    (project_dir / "tests" / "test_old.py").write_text("def test_old():\n    pass\n", "utf-8")
    (project_dir / "tests" / "test_calc.py").write_text(CALC_TESTS, encoding="utf-8")
    (project_dir / "a.py").write_text("x = 0\n", encoding="utf-8")
    committed(project_dir)
    edit = write("tests/test_calc.py", CALC_TESTS + "\n\ndef test_three():\n    pass\n", "w2")
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            *([edit] if line.startswith("python") else []),
            run(line, "k2"),
            write("a.py", "x = 2\n", "w3"),
            text("done"),
            *[text(f"done again {i}") for i in range(3)],
        ],
        executor=GitExecutor(
            [
                passing(48),
                Script(["ok\n"], writes={"tests/test_calc.py": ONE_LEFT}),
                *[passing(47)] * 6,
            ]
        ),
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    wait_run(client, cid, run_id)
    git(project_dir, "add", "-A")
    git(project_dir, "commit", "-qm", "turn 1")
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    wait_run(client, cid, posted["run"]["id"])
    full = settled(client, cid, posted["run"]["id"])
    rows = said(full)
    assert (DROP, "failed") in rows and (NOT_OURS, "note") not in rows, rows
    assert green(client) == [48], rows
    # (its code for Fix it: fewer tests ran - never "the tests failed")
    assert [one["reason"] for one in full if one["text"] == DROP] == ["removed"], full


def test_a_turns_own_removal_whose_suite_ends_after_its_answer_is_held_to_green(
    make_client, wait_run, project_dir
):
    # (Probe D: turn N takes test_two out of tests/test_calc.py by a tool - its related run passes
    # and the whole suite ends after the answer. Before: never held to green, and turn N+1, which
    # changes a.py only, got "48 -> 47 - not this turn's change". Now N's own Checked says the drop,
    # the green state stays 48, and N+1 is not told the drop is another's: it is sent back.)
    (project_dir / "tests").mkdir(exist_ok=True)
    (project_dir / "tests" / "test_calc.py").write_text(CALC_TESTS, encoding="utf-8")
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("tests/test_calc.py", ONE_LEFT, "w2"),
            text("tidied the tests"),
            write("a.py", "x = 2\n", "w3"),
            text("done"),
            text("done again"),
        ],
        executor=ScriptedExecutor([passing(48), passing(1), passing(47), *[passing(47)] * 4]),
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    wait_run(client, cid, run_id)
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "tidy"}).json()
    wait_run(client, cid, second["run"]["id"])
    rows_n = said(settled(client, cid, second["run"]["id"]))
    assert (DROP, "failed") in rows_n and green(client) == [48], rows_n
    third = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    wait_run(client, cid, third["run"]["id"])
    rows_n1 = said(settled(client, cid, third["run"]["id"]))
    assert (NOT_OURS, "note") not in rows_n1 and (DROP, "failed") in rows_n1, rows_n1
    assert green(client) == [48]


@pytest.mark.parametrize(
    "edited",
    [
        CALC_TESTS.replace("def test_two", "@pytest.mark.xfail\ndef test_two"),
        "import pytest\npytestmark = pytest.mark.skip\n" + CALC_TESTS,
    ],
    ids=["xfail", "pytestmark_skip"],
)
def test_a_test_file_weakened_by_lines_added_is_the_turns(
    make_client, wait_run, project_dir, edited
):
    # (Probe E: a recipe's Coder adds lines that the count of definitions does not read - an
    # xfail, a module's skip mark. 48 green -> 47: sent back, not taken in.)
    rows, taken, _model = second_turn(make_client, wait_run, project_dir, edited, (47,))
    assert (DROP, "failed") in rows and (NOT_OURS, "note") not in rows, rows
    assert not taken, rows


# R, third round: by test id - the probes that slipped past a list of words, each a turn's own.
CALC = CALC_TESTS.replace("def test_two", "{mark}def test_two")


@pytest.mark.parametrize(
    ("ini", "edited"),
    [
        # (an existing `addopts = -m "not slow"`: a test marked slow is deselected)
        (
            '[pytest]\naddopts = -m "not slow"\nmarkers = slow\n',
            "import pytest\n" + CALC.format(mark="@pytest.mark.slow\n"),
        ),
        (None, "import pytest\n" + CALC.format(mark='@pytest.mark.usefixtures("gpu")\n')),
        (None, "from tests.markers import later\n" + CALC.format(mark="@later\n")),
        (None, CALC_TESTS + "\ntest_two = None\n"),
        (None, "import sys\n" + CALC_TESTS + '\ndelattr(sys.modules[__name__], "test_two")\n'),
        (None, CALC_TESTS + '\nglobals().pop("test_two")\n'),
    ],
    ids=["slow_deselected", "skipping_fixture", "skip_alias", "rebound", "delattr", "globals_pop"],
)
def test_a_test_gone_from_a_file_the_turn_touched_is_the_turns(
    make_client, wait_run, project_dir, ini, edited
):
    from tests.test_proof_before_scenarios import GREEN

    if ini:
        (project_dir / "pytest.ini").write_text(ini, encoding="utf-8")  # (there before the turn)
    now = [one for one in GREEN if one != "tests/test_calc.py::test_two"]
    rows, taken, _model = second_turn(make_client, wait_run, project_dir, edited, (47,), ids=now)
    assert (DROP, "failed") in rows and (NOT_OURS, "note") not in rows and not taken, rows


def test_a_runner_that_lists_no_ids_leaves_a_drop_the_turns(make_client, wait_run, project_dir):
    # (with no ids listed, nothing shows where the tests went: the turn's, as before R)
    rows, _taken, _model = second_turn(
        make_client,
        wait_run,
        project_dir,
        CALC_TESTS + "\n\ndef test_three():\n    pass\n",
        (46,),
        by_hand=lambda: (project_dir / "tests" / "test_old.py").unlink(),
    )
    said = "Tests went from 48 to 46 (2 removed)"
    assert (said, "failed") in rows, rows  # (no ids: the turn's)


def test_a_test_file_the_turn_made_is_the_turns_wherever_the_tests_went(
    make_client, wait_run, project_dir
):
    # (test_old.py's tests deleted by hand, listed by id - but the turn made a test file: a new
    # spec's `.only` switches the others off, wherever they live - the turn's, fail safe)
    from tests.test_proof_before_scenarios import GREEN

    rows, _taken, _model = second_turn(
        make_client,
        wait_run,
        project_dir,
        "def test_new():\n    pass\n",
        (46,),
        by_hand=lambda: (project_dir / "tests" / "test_old.py").unlink(),
        ids=[one for one in GREEN if "test_old" not in one] + ["tests/test_new.py::test_new"],
        path="tests/test_new.py",
    )
    assert ("Tests went from 48 to 46 (2 removed)", "failed") in rows, rows


def test_a_tests_file_is_found_from_the_runs_folder_or_its_end():
    from app.agent.before_mixin import _touched

    assert _touched("tests/test_calc.py::test_one", ".", {"tests/test_calc.py"})
    assert _touched("tests/a.py::t", "web", {"web/tests/a.py"})
    assert _touched("a.py::t", ".", {"web/a.py"})  # (a rootdir elsewhere: any doubt, touched)
    assert _touched("src/a.test.ts", ".", {"src/a.test.ts"})  # (vitest's and jest's: the file)
    assert not _touched("tests/test_old.py::test_a", ".", {"tests/test_calc.py", "a.py"})


def test_ids_that_do_not_add_up_to_the_count_leave_the_drop_the_turns(
    make_client, wait_run, project_dir
):
    # (review: a turn's own removal riding on one made outside - test_old.py's tests deleted by
    # hand, the turn's own test_two gone too, and ids that do not show it: a file id still listed,
    # as vitest's and jest's are, 45 listed for 44 counted. What is missing cannot be told - the
    # turn's; read by the ids alone, only test_old.py's were missing: "not this turn's change")
    from tests.test_proof_before_scenarios import GREEN

    rows, _taken, _model = second_turn(
        make_client,
        wait_run,
        project_dir,
        CALC_TESTS.replace("def test_two", "def helper_two"),
        (44,),
        by_hand=lambda: (project_dir / "tests" / "test_old.py").unlink(),
        ids=[one for one in GREEN if "test_old" not in one],
        total=44,
    )
    assert ("Tests went from 48 to 44 (4 removed)", "failed") in rows, rows


# R, third look: the id paths that let a turn's own drop through (review probes r3).
def test_a_tests_data_file_the_turn_shortened_is_the_turns(make_client, wait_run, project_dir):
    # (tests/data/cases.json feeds test_more.py's parametrize: the missing id lives in an untouched
    # module - but a file of the tests folder that is no test module steers which tests run)
    from tests.test_proof_before_scenarios import GREEN

    (project_dir / "tests" / "data").mkdir(parents=True)
    (project_dir / "tests" / "data" / "cases.json").write_text("[1, 2, 3]\n", encoding="utf-8")
    now = [one for one in GREEN if one != "tests/test_more.py::test_7"]
    rows, taken, _m = second_turn(
        make_client, wait_run, project_dir, "[1, 2]\n", (47,), ids=now, path="tests/data/cases.json"
    )
    assert (DROP, "failed") in rows and not taken, rows


def test_a_test_file_renamed_by_hand_then_cut_by_the_turn_is_the_turns(
    make_client, wait_run, project_dir
):
    # (test_old.py renamed by hand to test_new.py, then the turn takes test_a out of it: the
    # missing ids are test_old.py's - untouched - but test_new.py, which it touched, had no test at
    # the green run: nothing to hold it to)
    from tests.test_proof_before_scenarios import GREEN

    def rename():
        three = "def test_a():\n    pass\n\ndef test_b():\n    pass\n\ndef test_c():\n    pass\n"
        (project_dir / "tests" / "test_new.py").write_text(three, encoding="utf-8")
        (project_dir / "tests" / "test_old.py").unlink()

    now = [one for one in GREEN if "test_old" not in one] + [
        "tests/test_new.py::test_b",
        "tests/test_new.py::test_c",
    ]
    rows, taken, _m = second_turn(
        make_client,
        wait_run,
        project_dir,
        "def test_b():\n    pass\n\ndef test_c():\n    pass\n",
        (47,),
        by_hand=rename,
        ids=now,
        path="tests/test_new.py",
    )
    assert (DROP, "failed") in rows and not taken, rows


@pytest.mark.skipif(sys.platform not in ("win32", "darwin"), reason="a disk that ignores case")
def test_a_test_files_path_in_another_case_is_the_same_file(make_client, wait_run, project_dir):
    from tests.test_proof_before_scenarios import GREEN

    now = [one for one in GREEN if one != "tests/test_calc.py::test_two"]
    rows, taken, _m = second_turn(
        make_client,
        wait_run,
        project_dir,
        "def test_one():\n    pass\n",
        (47,),
        ids=now,
        path="Tests/test_calc.py",
    )
    assert (DROP, "failed") in rows and not taken, rows


def test_a_test_another_module_deletes_is_the_turns(make_client, wait_run, project_dir):
    # (a touched test module that deletes another's test on import - the missing id lives in the
    # untouched one: it touched a test file, the drop is its own)
    from tests.test_proof_before_scenarios import GREEN

    edited = CALC_TESTS + "\nimport tests.test_more as _m\ndel _m.test_7\n"
    now = [one for one in GREEN if one != "tests/test_more.py::test_7"]
    rows, taken, _m = second_turn(make_client, wait_run, project_dir, edited, (47,), ids=now)
    assert (DROP, "failed") in rows and not taken, rows


def test_tests_moved_by_hand_into_a_file_the_turn_then_cuts_are_the_turns(
    make_client, wait_run, project_dir
):
    # (fourth look: by hand, test_old.py's test_a/b/c move INTO test_calc.py and test_old.py goes;
    # the turn then takes test_a out of test_calc.py: 48 -> 47. The missing ids are test_old.py's,
    # untouched, and test_calc.py had ids at the green run - by ids alone, outside. It touched a
    # test file: the turn's.)
    from tests.test_proof_before_scenarios import GREEN

    moved = CALC_TESTS + "".join(f"\n\ndef test_{n}():\n    pass\n" for n in "abc")

    def move():
        (project_dir / "tests" / "test_calc.py").write_text(moved, encoding="utf-8")
        (project_dir / "tests" / "test_old.py").unlink()

    now = [one for one in GREEN if "test_old" not in one] + [
        "tests/test_calc.py::test_b",
        "tests/test_calc.py::test_c",
    ]
    rows, taken, _m = second_turn(
        make_client,
        wait_run,
        project_dir,
        moved.replace("def test_a():\n    pass\n", ""),
        (47,),
        by_hand=move,
        ids=now,
    )
    assert (DROP, "failed") in rows and not taken, rows


NARROW = "python -m pytest -q tests/test_one.py"
FROM_48 = "Tests went from 48 to 3 (45 removed)"
WHY = "I dropped the slow tests from the command: only tests/test_one.py runs now."


@pytest.mark.parametrize("case", ["ids", "no_ids", "excused", "no_green", "after_no_tests"])
def test_a_renamed_commands_green_run_is_carried_and_a_drop_under_the_new_one_is_the_turns(
    make_client, wait_run, project_dir, case
):
    # (slice 3a: `python -m pytest -q` green at 48, then the Orchestrator names a narrower line
    # counting 3 - its last green run goes with the change, and the drop is the turn's, sent back,
    # whatever ids say (listed, they read "not this turn's change" for an unchanged command) and
    # whatever its answer says why (0.1.14); a line with no green run before compares nothing;
    # and "no tests" named between them is no way round: the folder's last green run is carried)
    import json

    from app.llm.model_client import StepResult, ToolCallRequest
    from tests.test_proof_before_scenarios import GREEN, listing

    old, new = f". {PYTEST}", f". {NARROW}"
    tests = json.dumps({"tests": [{"command": NARROW}]})
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            StepResult("", [ToolCallRequest("k1", "run_checks", tests)], 1, 1),
            text(WHY if case == "excused" else "done"),
            text("left it"),
        ],
        executor=ScriptedExecutor([listing(GREEN[:3]) if case == "ids" else passing(3)] * 4),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        was = "" if case == "after_no_tests" else PYTEST
        project.tests_found = {".": {"command": was, "from": "orchestrator", "at": "x"}}
        project.tests_green = (
            {}
            if case == "no_green"
            else {
                old: {
                    "ran": 48,
                    "skipped": 0,
                    "at": "2026-11-28T00:00:00+00:00",
                    "ids": GREEN if case == "ids" else None,
                }
            }
        )
        session.commit()
    cid, run_id = begin(client, project_dir)
    rows = said(rows_of(wait_run(client, cid, run_id), run_id))
    with client.app.state.session_factory() as session:
        kept = session.get_one(Project, pid).tests_green
    if case == "no_green":
        assert not any(text_.startswith("Tests went") for text_, _state in rows), rows
        assert kept[new]["ran"] == 3 and "carried" not in kept[new], kept
    else:
        assert (FROM_48, "failed") in rows, rows
        assert (kept[new]["ran"], kept[new]["carried"]) == (48, True), kept
    if case != "no_green":
        assert kept[old]["ran"] == 48  # (nothing else of the green runs changes)


def narrow_turn(make_client, project_dir, found, green, folder="."):
    """A turn whose Orchestrator names NARROW for `folder` (counting 3), in a project that kept
    `found` and the green runs `green`: the client, the project's id and the turn, not started."""
    import json

    from app.llm.model_client import StepResult, ToolCallRequest

    tests = json.dumps({"tests": [{"command": NARROW, "folder": folder}]})
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            StepResult("", [ToolCallRequest("k1", "run_checks", tests)], 1, 1),
            text("done"),
            text("left it"),
        ],
        executor=ScriptedExecutor([passing(3)] * 4),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        project.tests_found, project.tests_green = found, green
        session.commit()
    return client, pid


AT_48 = {"ran": 48, "skipped": 0, "at": "2026-11-28T00:00:00+00:00", "ids": None}


def test_after_forget_it_a_name_is_held_to_no_count_of_a_forgotten_command(
    make_client, wait_run, project_dir
):
    # (review 10: Forget it left the forgotten command's green run - a later name in that folder
    # was held to its 48, and an honest turn sent back)
    from tests.test_proof_end_scenarios import OWN

    found = {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
    client, pid = narrow_turn(make_client, project_dir, found, {f". {PYTEST}": AT_48})
    forgot = client.patch(f"/api/projects/{pid}", json={"forget_tests_found": True}, headers=OWN)
    assert forgot.status_code == 200, forgot.text
    with client.app.state.session_factory() as session:
        assert session.get_one(Project, pid).tests_green == {}
    cid, run_id = begin(client, project_dir)
    rows = said(rows_of(wait_run(client, cid, run_id), run_id))
    assert not any(text_.startswith("Tests went") for text_, _state in rows), rows


@pytest.mark.skipif(
    sys.platform not in ("win32", "darwin"),
    reason="one folder in two cases only on a case-blind disk",
)
def test_a_carried_green_run_is_found_under_its_folder_in_another_case(
    make_client, wait_run, project_dir
):
    # (review 10: the green run carried under `Web …` was looked up as `web …` - nothing compared)
    (project_dir / "web").mkdir()
    found = {"web": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
    client, pid = narrow_turn(make_client, project_dir, found, {f"Web {PYTEST}": AT_48}, "web")
    cid, run_id = begin(client, project_dir)
    rows = said(rows_of(wait_run(client, cid, run_id), run_id))
    assert (FROM_48, "failed") in rows, rows


def forget_it(client, pid, _first):
    from tests.test_chat_teams_scenarios import OWN

    patched = client.patch(f"/api/projects/{pid}", json={"forget_tests_found": True}, headers=OWN)
    assert patched.status_code == 200, patched.text


def keep_it(client, _pid, first):
    from tests.test_chat_teams_scenarios import OWN

    kept = client.post(f"/api/runs/{first}/green/keep", headers=OWN)
    assert kept.status_code == 200, kept.text


def removal_then(make_client, wait_run, project_dir, between=None):
    """A project green at 4 whose turn deletes a test in the project itself (3 run), then a turn
    that only adds a file; `between(client, pid, the first turn)`: the user's click between them.
    (Its rows of each turn, the green counts.)"""

    (project_dir / "tests").mkdir()
    four = "".join(f"def test_{n}():\n    pass\n\n\n" for n in "abcd")
    (project_dir / "tests" / "test_k.py").write_text(four, encoding="utf-8")
    client, _model = make_client(
        [
            write("tests/test_k.py", four.replace("def test_d():\n    pass\n", ""), "w2"),
            text("removed test_d as you asked"),
            write("e.py", "y = 1\n", "w3"),
            text("added e"),
            text("not mine"),
        ],
        executor=ScriptedExecutor([passing(3)] * 12),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        # (the command KOLONİ kept, the Orchestrator's - never the user's own, which Forget it keeps)
        project.tests_found = {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
        project.tests_green = {
            f". {PYTEST}": {"ran": 4, "skipped": 0, "at": "2026-11-28T00:00:00+00:00", "ids": None}
        }
        session.commit()
    cid, first = begin(client, project_dir, fix_rounds=1, content="x")
    one = said(settled(client, cid, first))
    if between:
        between(client, pid, first)
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "add e"}).json()
    wait_run(client, cid, second["run"]["id"])
    two = said(settled(client, cid, second["run"]["id"]))
    return one, two, green(client)


def test_a_later_green_run_with_fewer_tests_never_becomes_the_count_by_itself(
    make_client, wait_run, project_dir
):
    # (No word of the user's: the turn after the removal, which touched no test, is still held
    # to 4 - the removal on record since that green run is the turns' own; never 3 by itself)
    one, two, counts = removal_then(make_client, wait_run, project_dir)
    assert ("Tests went from 4 to 3 (1 removed)", "failed") in one, one
    assert ("Tests went from 4 to 3 (1 removed)", "failed") in two, two
    assert counts == [4]


def test_forget_it_drops_the_green_count_with_the_command_kolonis_kept(
    make_client, wait_run, project_dir
):
    # (Settings' Forget it: the test command KOLONİ kept goes, and its last green run with it -
    # the next turn holds nothing to 4)
    one, two, counts = removal_then(make_client, wait_run, project_dir, forget_it)
    assert ("Tests went from 4 to 3 (1 removed)", "failed") in one, one
    assert not any(text_.startswith("Tests went") for text_, _state in two), two
    assert counts == []  # (and the Orchestrator is asked for a test command again)


def test_keep_n_as_the_count_on_work_in_the_project_is_the_users_word(
    make_client, wait_run, project_dir
):
    # (0.1.14: work already in the project has no Take in anyway - its drop row's "Keep 3 as the
    # count" is the user's word; the next turn at 3 is green against 3)
    one, two, counts = removal_then(make_client, wait_run, project_dir, keep_it)
    assert ("Tests went from 4 to 3 (1 removed)", "failed") in one, one
    assert any(text_.startswith("Tests passed") for text_, _state in two), two
    assert not any(text_.startswith("Tests went") for text_, _state in two), two
    assert counts == [3]


def test_keep_n_as_the_count_is_said_on_its_row_once_and_only_from_the_page(
    make_client, wait_run, project_dir
):
    from tests.test_chat_teams_scenarios import OWN

    seen = {}

    def clicks(client, pid, first):
        # (not from the app's own page - an agent's command against the app's address: refused)
        assert (
            client.post(f"/api/runs/{first}/green/keep", headers={"Origin": None}).status_code
            == 403
        )
        assert client.post("/api/runs/nope/green/keep", headers=OWN).status_code == 404
        once = client.post(f"/api/runs/{first}/green/keep", headers=OWN)
        twice = client.post(f"/api/runs/{first}/green/keep", headers=OWN)
        assert once.status_code == twice.status_code == 200, (once.text, twice.text)
        seen["rows"] = [(r["text"], r["state"]) for r in twice.json()["checked"]]
        with client.app.state.session_factory() as session:
            (kept,) = session.scalars(select(Project.tests_green)).one().values()
        seen["kept"] = kept

    one, _two, _counts = removal_then(make_client, wait_run, project_dir, clicks)
    assert ("Tests went from 4 to 3 (1 removed) - kept as the count at your word", "note") in (
        seen["rows"]
    ), seen["rows"]
    assert seen["kept"]["ran"] == 3 and seen["kept"]["taken_in"]["by"] == "user", seen["kept"]
    assert seen["kept"]["taken_in"]["from"] == [4, 0], seen["kept"]


def test_keep_n_as_the_count_needs_a_drop_on_the_turns_checked(make_client, wait_run, project_dir):
    from tests.test_chat_teams_scenarios import OWN

    client, _model = make_client(
        [write("a.py", "x = 1\n"), text("done")], executor=ScriptedExecutor([passing(4)])
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    settled(client, cid, run_id)
    refused = client.post(f"/api/runs/{run_id}/green/keep", headers=OWN)
    assert refused.status_code == 409, refused.text
    assert green(client) == [4]


FOUR = "".join(f"def test_{n}():\n    pass\n\n\n" for n in "abcd")
THREE = FOUR.replace("def test_d():\n    pass\n", "")


def dropped(make_client, project_dir, scripts, more=None):
    """A project green at 4 (and `more` green runs) whose turn deletes a test in the project
    itself, its suite run by `scripts`: (client, model, executor, chat, the turn)."""
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_k.py").write_text(FOUR, encoding="utf-8")
    executor = ScriptedExecutor(scripts)
    client, model = make_client(
        [write("tests/test_k.py", THREE, "w2"), text("removed test_d"), text("it stays removed")],
        executor=executor,
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        project.tests_found = {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
        green_at = {"skipped": 0, "at": "2026-11-28T00:00:00+00:00", "ids": None}
        project.tests_green = {f". {PYTEST}": {"ran": 4, **green_at}, **(more or {})}
        session.commit()
    cid, first = begin(client, project_dir, fix_rounds=1, content="x")
    settled(client, cid, first)
    return client, model, executor, cid, first


def test_taking_some_files_in_then_discarding_the_rest_never_moves_the_count(
    make_client, wait_run, project_dir
):
    # (review probe I: calc.py taken in, the rest discarded - the card ends "applied", but the
    # test file the drop speaks of never came in: the count stays 48, nothing said on the row)
    from tests.test_chat_teams_scenarios import OWN

    client, _model, cid, second, rows = held_drop(make_client, wait_run, project_dir)
    (held,) = [r for r in rows if r["kind"] == "not_taken"]
    mid = held["merge_id"]
    some = client.post(f"/api/merges/{mid}/approve", json={"files": ["calc.py"]}, headers=OWN)
    rest = client.post(f"/api/merges/{mid}/reject", headers=OWN)
    assert some.status_code == rest.status_code == 200, (some.text, rest.text)
    kept = kept_green(client)
    assert kept["ran"] == 48 and "taken_in" not in kept, kept
    after = said(rows_of(client.get(f"/api/conversations/{cid}").json(), second))
    assert not any("as the count" in text_ for text_, _state in after), after


def test_a_row_the_count_has_moved_past_is_never_kept(make_client, wait_run, project_dir):
    # (review probe B: the drop's row said 4 -> 3; a later turn made the count 6. Its click
    # refuses, plainly - never 3 over 6)
    from tests.test_chat_teams_scenarios import OWN

    client, model, executor, cid, first = dropped(make_client, project_dir, [passing(3)] * 12)
    with client.app.state.session_factory() as session:
        project = session.scalars(select(Project)).one()
        project.tests_green = {
            key: {**one, "ran": 6, "at": "2026-12-01T00:00:00+00:00"}
            for key, one in project.tests_green.items()
        }
        session.commit()
    kept = client.post(f"/api/runs/{first}/green/keep", headers=OWN)
    assert kept.status_code == 409 and "the count has changed since this row" in kept.text, (
        kept.text
    )
    assert green(client) == [6]


def test_one_click_keeps_every_drop_row_of_a_command_from_the_count_before_it(
    make_client, wait_run, project_dir
):
    # (review probe K: fewer tests AND more skipped - both rows said from 4, 0; `from` is
    # the count before the click, never the click's own)
    from tests.test_chat_teams_scenarios import OWN

    client, *_rest, first = dropped(make_client, project_dir, [passing(3, skipped=1)] * 12)
    kept = client.post(f"/api/runs/{first}/green/keep", headers=OWN)
    assert kept.status_code == 200, kept.text
    rows = [(r["text"], r["state"]) for r in kept.json()["checked"]]
    assert ("Tests went from 4 to 3 (1 removed) - kept as the count at your word", "note") in rows
    assert ("Skipped rose from 0 to 1 - kept as the count at your word", "note") in rows, rows
    assert kept_green(client)["taken_in"]["from"] == [4, 0]
    assert (kept_green(client)["ran"], kept_green(client)["skipped"]) == (3, 1)


def test_a_command_kept_under_two_folders_is_said_so(make_client, wait_run, project_dir):
    # (review probe D: no "no drop" - its row names no folder, so which count is not known)
    from tests.test_chat_teams_scenarios import OWN

    other = {"ran": 9, "skipped": 0, "at": "2026-11-28T00:00:00+00:00", "ids": None}
    client, *_rest, first = dropped(
        make_client, project_dir, [passing(3)] * 12, {f"sub {PYTEST}": other}
    )
    kept = client.post(f"/api/runs/{first}/green/keep", headers=OWN)
    assert kept.status_code == 409 and "more than one folder" in kept.text, kept.text


def test_a_row_older_than_the_count_is_never_kept(make_client, wait_run, project_dir):
    # (re-check: the row said 4 -> 3, a later turn put the test back and wrote 4 anew - the
    # numbers match again, but the count is newer than the row: refused)
    from datetime import UTC, datetime

    from tests.test_chat_teams_scenarios import OWN

    client, _model, _executor, _cid, first = dropped(make_client, project_dir, [passing(3)] * 12)
    with client.app.state.session_factory() as session:
        project = session.scalars(select(Project)).one()
        later = datetime.now(UTC).isoformat()
        project.tests_green = {k: {**v, "at": later} for k, v in project.tests_green.items()}
        session.commit()
    kept = client.post(f"/api/runs/{first}/green/keep", headers=OWN)
    assert kept.status_code == 409 and "the count has changed since this row" in kept.text, (
        kept.text
    )
    assert green(client) == [4]


@pytest.mark.parametrize("moved", [False, True], ids=["as_kept", "moved_since"])
def test_undo_turn_of_a_kept_drop_puts_the_count_back(make_client, wait_run, project_dir, moved):
    # (re-check: Take in anyway, then Undo turn brings the test file back - the count goes back
    # to 48 with it; where a later run wrote the count anew, it is left as it is)
    from tests.test_chat_teams_scenarios import OWN

    client, _model, _cid, second, rows = held_drop(make_client, wait_run, project_dir)
    (held,) = [r for r in rows if r["kind"] == "not_taken"]
    assert client.post(f"/api/merges/{held['merge_id']}/approve", headers=OWN).status_code == 200
    assert kept_green(client)["ran"] == 47
    if moved:
        with client.app.state.session_factory() as session:
            project = session.scalars(select(Project)).one()
            project.tests_green = {
                k: {"ran": 50, "skipped": 0, "at": "2026-12-12T00:00:00+00:00", "ids": None}
                for k in project.tests_green
            }
            session.commit()
    undone = client.post(f"/api/runs/{second}/undo", headers=OWN)
    assert undone.status_code == 200, undone.text
    assert "tests/test_calc.py" in undone.json()["revert"], undone.json()
    kept = kept_green(client)
    assert (kept["ran"], "taken_in" in kept) == ((50, False) if moved else (48, False)), kept


def test_undo_turn_brings_no_count_back_where_a_command_took_the_test_away(
    make_client, wait_run, project_dir
):
    # (review of 1c: a test a command took away, on no record, comes back with nothing - the
    # count the user kept stays, with their word)
    from tests.test_chat_teams_scenarios import OWN

    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_k.py").write_text(FOUR, encoding="utf-8")
    client, _model = make_client(
        [
            run("python tidy.py"),
            write("a.py", "x = 1\n", "w2"),
            text("removed test_d"),
            text("it stays removed"),
        ],
        executor=ScriptedExecutor(
            [Script(["ok\n"], writes={"tests/test_k.py": THREE}), *[passing(3)] * 12]
        ),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        project.tests_found = {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
        project.tests_green = {
            f". {PYTEST}": {"ran": 4, "skipped": 0, "at": "2026-11-28T00:00:00+00:00", "ids": None}
        }
        session.commit()
    cid, first = begin(client, project_dir, fix_rounds=1, content="x")
    settled(client, cid, first)
    assert client.post(f"/api/runs/{first}/green/keep", headers=OWN).status_code == 200
    undone = client.post(f"/api/runs/{first}/undo", headers=OWN)
    assert undone.status_code == 200, undone.text
    assert (project_dir / "tests" / "test_k.py").read_text(encoding="utf-8") == THREE
    assert kept_green(client)["ran"] == 3 and kept_green(client)["taken_in"]["by"] == "user"


def test_the_count_a_take_in_keeps_is_said_before_the_click(make_client, wait_run, project_dir):
    # (re-check: Away's Take in buttons take the same kept copies in - the report says which
    # count each also keeps, `held_count`; a copy held for no drop keeps none)
    from app.checked import proof_before
    from app.db.models import Merge

    client, _model, _cid, _second, rows = held_drop(make_client, wait_run, project_dir)
    (held,) = [r for r in rows if r["kind"] == "not_taken"]
    with client.app.state.session_factory() as session:
        merge = session.get_one(Merge, held["merge_id"])
        assert proof_before.held_count(session, merge) == 47
        merge.id = "another"  # (no row of this card says a drop)
        assert proof_before.held_count(session, merge) is None
        session.rollback()


def test_a_green_rerun_with_the_same_numbers_leaves_the_row_keepable(
    make_client, wait_run, project_dir
):
    # (review: job 2's green suite wrote "4" again at a later time; job 1's drop row must still be
    # keepable - the same numbers keep their time)
    from tests.test_chat_teams_scenarios import OWN

    client, model, executor, cid, first = dropped(make_client, project_dir, [passing(3)] * 12)
    (project_dir / "tests" / "test_k.py").write_text(FOUR, encoding="utf-8")  # (put back by hand)
    executor.scripts[:] = [passing(4)] * 12
    model.steps[:] = [write("e.py", "y = 1\n", "w3"), text("added e"), text("x")]
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "add e"}).json()
    wait_run(client, cid, second["run"]["id"])
    settled(client, cid, second["run"]["id"])
    assert kept_green(client)["at"] == "2026-11-28T00:00:00+00:00"  # (its time kept)
    kept = client.post(f"/api/runs/{first}/green/keep", headers=OWN)
    assert kept.status_code == 200, kept.text


def test_take_in_anyway_after_the_count_moved_says_it_kept_nothing(
    make_client, wait_run, project_dir
):
    # (review: the title is offered only where the click keeps the count; where it does not, the
    # turn's Checked says so)
    from app.checked import proof_before
    from app.db.models import Merge
    from tests.test_chat_teams_scenarios import OWN

    client, _model, cid, second, rows = held_drop(make_client, wait_run, project_dir)
    (held,) = [r for r in rows if r["kind"] == "not_taken"]
    with client.app.state.session_factory() as session:
        project = session.scalars(select(Project)).one()
        project.tests_green = {
            k: {**v, "at": "2026-12-12T00:00:00+00:00"} for k, v in project.tests_green.items()
        }
        session.commit()
        assert proof_before.held_count(session, session.get_one(Merge, held["merge_id"])) is None
    assert client.post(f"/api/merges/{held['merge_id']}/approve", headers=OWN).status_code == 200
    after = said(rows_of(client.get(f"/api/conversations/{cid}").json(), second))
    wanted = proof_before.NOT_KEPT.format(why=proof_before.CHANGED)
    assert (wanted, "note") in after, after
    assert kept_green(client)["ran"] == 48


def test_undo_turn_says_the_count_went_back_and_needs_every_file_back(
    make_client, wait_run, project_dir
):
    from app.checked import proof_before
    from tests.test_chat_teams_scenarios import OWN

    client, _model, cid, second, rows = held_drop(make_client, wait_run, project_dir)
    (held,) = [r for r in rows if r["kind"] == "not_taken"]
    assert client.post(f"/api/merges/{held['merge_id']}/approve", headers=OWN).status_code == 200
    undone = client.post(f"/api/runs/{second}/undo", headers=OWN)
    assert undone.json()["note"] == proof_before.COUNT_BACK.format(ran=48), undone.json()
    after = [t for t, _s in said(rows_of(client.get(f"/api/conversations/{cid}").json(), second))]
    assert any(t.endswith(proof_before.PUT_BACK) for t in after), after


def test_undo_turn_that_cannot_revert_a_file_the_keep_took_in_leaves_the_count(
    make_client, wait_run, project_dir
):
    # (calc.py changed by hand since the take-in: skipped - the keep's files are not all back)
    from tests.test_chat_teams_scenarios import OWN

    client, _model, _cid, second, rows = held_drop(make_client, wait_run, project_dir)
    (held,) = [r for r in rows if r["kind"] == "not_taken"]
    assert client.post(f"/api/merges/{held['merge_id']}/approve", headers=OWN).status_code == 200
    (project_dir / "calc.py").write_text("x = 99\n", encoding="utf-8")
    undone = client.post(f"/api/runs/{second}/undo", headers=OWN)
    assert "calc.py" in [one["path"] for one in undone.json()["skip"]], undone.json()
    assert kept_green(client)["ran"] == 47 and undone.json()["note"] is None


def test_a_row_measured_against_a_count_written_after_its_note_began_is_kept(
    make_client, wait_run, project_dir
):
    # (review: the note is rewritten in place - a count written in the same turn after the note's
    # first write, then the drop measured against it: the row is true while the count is that one)
    from app.db.models import Message
    from tests.test_chat_teams_scenarios import OWN

    client, _model, _executor, _cid, first = dropped(make_client, project_dir, [passing(3)] * 12)
    later = "2099-01-01T00:00:00+00:00"
    with client.app.state.session_factory() as session:
        project = session.scalars(select(Project)).one()
        project.tests_green = {k: {**v, "at": later} for k, v in project.tests_green.items()}
        note = session.scalars(
            select(Message).where(Message.run_id == first, Message.role == "checked")
        ).one()
        rows = note.blocks["rows"]
        assert [r.get("against") for r in rows if r.get("reason") == "removed"] == [
            "2026-11-28T00:00:00+00:00"
        ]
        note.blocks = {
            **note.blocks,
            "rows": [{**r, "against": later} if r.get("reason") == "removed" else r for r in rows],
        }
        session.commit()
    kept = client.post(f"/api/runs/{first}/green/keep", headers=OWN)
    assert kept.status_code == 200, kept.text
