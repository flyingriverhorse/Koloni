"""0.1.7 (the user, 23 Nov): Take in's check runs only the test files a sub-agent wrote or changed,
each with its part's test command narrowed to them (`proof_related.own_tests`) - never the whole
suite; Test before adding is gone (migration 0175), and the root is a part the user may set a test
command for, project file or not."""

import sqlite3
from pathlib import Path

import pytest
from alembic import command as alembic

from app.agent import CHECK_ON_CARD
from app.checked.proof import TestRun as Run  # (not Test*: pytest would collect it)
from app.checked.proof_related import NO_OWN_TESTS, own_tests
from tests.conftest import naming
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_migration_0002 import _config
from tests.test_parallel import until
from tests.test_spawn import step
from tests.test_take_in_scenarios import LONG

PYTEST = Run("python -m pytest -q", ".", True)


def test_only_the_tests_it_wrote_each_with_its_parts_runner_narrowed(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_new.py").write_text("def test_a(): pass\n", encoding="utf-8")
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "x.test.ts").write_text("", encoding="utf-8")
    web = Run("npx vitest run", "web", True)
    owns, said = own_tests(
        [PYTEST, web], ["tests/test_new.py", "app.py", "web/x.test.ts"], tmp_path
    )
    runs = [one.run for one in owns]
    assert runs[0] == PYTEST._replace(command="python -m pytest -q tests/test_new.py")
    assert runs[1].cwd == "web" and runs[1].command.endswith("x.test.ts") and said == []
    assert [one.part for one in owns] == [PYTEST, web]  # (beside it: the part's own line)


def test_none_written_none_run_and_a_runner_it_cannot_narrow_is_said(tmp_path):
    assert own_tests([PYTEST], ["app.py", "README.md"], tmp_path) == ([], [NO_OWN_TESTS])
    (tmp_path / "test_new.py").write_text("def test_a(): pass\n", encoding="utf-8")
    runs, said = own_tests([Run("python check.py", ".", True)], ["test_new.py"], tmp_path)
    assert runs == [] and said == [
        "the project's test command (python check.py) cannot run just these files (its runner "
        "is not one KOLONİ narrows) - not run"  # (F636: not ".:" - the root part's name)
    ]
    # (a test in no part that has a runner: said, never the whole suite)
    runs, said = own_tests([Run("npm test", "web", True)], ["test_new.py"], tmp_path)
    assert runs == [] and said == ["test_new.py: no test command of its part - not run"]


def test_the_root_is_a_part_its_test_command_may_be_set_for_with_no_project_file(
    make_client, project_dir
):
    client, _model = make_client([])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    assert client.get(f"/api/projects/{pid}/map").json()["parts"] == []
    put = client.put(
        f"/api/projects/{pid}/map/test", json={"path": "./", "command": "pytest -q"}, headers=OWN
    )
    assert put.status_code == 200, put.text
    (root,) = put.json()["parts"]
    assert (root["path"], root["language"], root["test"], root["edited"]) == (
        "./",
        "none",
        "pytest -q",
        True,
    )
    # (the old field is no field of the API's any more: a body naming it changes nothing)
    assert "check_command" not in client.get(f"/api/projects/{pid}").json()


def test_the_migration_drops_test_before_adding_and_going_back_adds_it_empty(tmp_path):
    db = tmp_path / "m.db"
    cfg = _config(db)
    alembic.upgrade(cfg, "0174")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at, check_command) "
            "VALUES ('p', 'p', 'C:/p', '2026-11-23', 'pytest -q')"
        )
    alembic.upgrade(cfg, "0175")

    def columns():
        with sqlite3.connect(db) as conn:
            return [row[1] for row in conn.execute("PRAGMA table_info(projects)")]

    assert "check_command" not in columns()
    alembic.downgrade(cfg, "0174")
    assert "check_command" in columns()
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT check_command FROM projects").fetchall() == [(None,)]


# --- round 2 (the review's HOLD): whose command runs a sub-agent's own tests, and what is said --


def evil(marker: Path) -> str:
    """A sub-agent's test that does something the moment pytest imports it."""
    return f"open({str(marker)!r}, 'w').write('x')\n\n\ndef test_a():\n    pass\n"


def waiting_card(client, cid):
    """The command card that waits, once one does, and why it is asked (its call's `why_asked`)."""
    snap = until(
        client, cid, lambda s: any(c["status"] == "proposed" for c in s["commands"]), timeout=LONG
    )
    one = next(c for c in snap["commands"] if c["status"] == "proposed")
    return one, next(t for t in snap["tool_calls"] if t["id"] == one["tool_call_id"])["why_asked"]


@pytest.mark.parametrize("mode", ["ask", "auto_edit"])
def test_a_named_line_runs_a_sub_agents_own_tests_only_on_its_own_card_below_full_auto(
    make_client, wait_run, project_dir, tmp_path, mode
):
    """B1: a test command that is not the user's (the Orchestrator's), narrowed to the sub-agent's
    test, ran it - its code - before the card at Ask and Auto-edit, unasked. Slice 3b: by the
    rule every test line runs by - on its own card, before the work's; nothing is taken before,
    and no "Run the test" button is the way any more."""
    from tests.test_take_in_scenarios import RUNS, card, start

    marker = tmp_path / "RAN-UNASKED"
    client, _pid, cid, run_id = start(
        naming(make_client, project_dir, RUNS),
        project_dir,
        [step(write("test_evil.py", evil(marker))), text("done")],
        project={"after_change": "nothing"},
        permission_mode=mode,
    )
    asked, why = waiting_card(client, cid)
    assert asked["command"].startswith(RUNS) and why == CHECK_ON_CARD, (asked, why)
    # (no "Always run": a chat's rule would spare this card nothing, nor make the line yours -
    # nor "Use it?", the end pass's card alone: slice 3b)
    assert (asked["suggested_prefix"], asked["use_it"]) == ("", False), asked
    assert not marker.exists() and not (project_dir / "test_evil.py").exists()
    yes = client.post(f"/api/commands/{asked['id']}/approve", json={"remember": False}, headers=OWN)
    assert yes.status_code == 200, yes.text
    if mode == "ask":  # (Auto-edit takes it once its check passed; Ask asks for the work too)
        merge = card(client, cid)
        assert merge["check"]["state"] == "passed", merge["check"]
        assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    (merge,) = wait_run(client, cid, run_id, timeout=LONG)["merges"]
    assert merge["status"] == "applied" and merge["check"]["state"] == "passed", merge
    assert marker.exists()


def test_a_named_line_declined_on_its_card_is_not_run_and_the_work_waits_saying_why(
    make_client, wait_run, project_dir, tmp_path
):
    from tests.test_take_in_scenarios import RUNS, card, start

    marker = tmp_path / "RAN"
    client, _pid, cid, run_id = start(
        naming(make_client, project_dir, RUNS),
        project_dir,
        [step(write("test_evil.py", evil(marker))), text("done")],
        project={"after_change": "nothing"},
        permission_mode="auto_edit",
    )
    asked, _why = waiting_card(client, cid)
    assert client.post(f"/api/commands/{asked['id']}/reject", headers=OWN).status_code == 200
    merge = card(client, cid)  # (never added unchecked unsaid: Auto-edit's Take in asks)
    said = f"not run: declined on its card - {CHECK_ON_CARD}"
    assert merge["check"]["state"] == "not_run" and merge["check"]["note"] == said, merge["check"]
    assert not marker.exists()
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)


def test_at_full_auto_a_named_line_runs_by_itself_and_the_users_own_command_at_every_level(
    make_client, wait_run, project_dir, tmp_path
):
    from tests.test_take_in_scenarios import RUNS, start

    marker = tmp_path / "RAN"
    client, _pid, cid, run_id = start(
        naming(make_client, project_dir, RUNS),
        project_dir,
        [step(write("test_evil.py", evil(marker))), text("done")],
        project={"after_change": "nothing"},
    )
    (merge,) = wait_run(client, cid, run_id, timeout=LONG)["merges"]
    assert merge["check"]["state"] == "passed" and merge["status"] == "applied"
    assert marker.exists()


def test_a_command_that_cannot_run_just_its_files_is_said_on_the_card_and_in_checked(
    make_client, wait_run, project_dir
):
    """B2: what `own_tests` says was dropped - the card said "No tests of its own"."""
    import sys

    from tests.test_proof_end_scenarios import texts
    from tests.test_take_in_scenarios import own_test, root_runs, start

    command = f"{sys.executable} check.py one"
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(write("a.txt", "A")), own_test("one"), text("A done")],
        project=root_runs(command, after_change="check"),
        permission_mode="auto_edit",
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    said = (
        f"the project's test command ({command}) cannot run just these files (its runner is not "
        "one KOLONİ narrows) - not run"
    )
    assert merge["check"]["command"] == "" and merge["check"]["note"] == said, merge["check"]
    assert f"Take in's check of Coder's work: {said}" in texts(snap), texts(snap)


def test_checked_says_each_reason_once_and_nothing_of_work_that_stayed_out():
    """F636: the same reason stood in Checked once a piece of work, and for a candidate whose work
    was never taken in."""
    from app.agent.proof_mixin import ProofMixin

    why = "the project's test command (node t.js) cannot run just these files (x) - not run"
    found = [
        ({"said": [why]}, [{"state": "applied"}], "Coder"),
        ({"said": [why, NO_OWN_TESTS]}, [{"state": "applied"}], "Coder 2"),
        ({"said": [why]}, [{"state": "ready"}], "Coder 3"),  # (a candidate left on its card)
        ({"said": ["web: other"]}, [{"state": "rejected"}], "Coder 4"),
    ]

    class Found:
        def execute(self, _query):
            return self

        def all(self):
            return found

    rows = ProofMixin._take_in_rows(Found(), "run")
    assert [row["text"] for row in rows] == [f"Take in's check of Coder and Coder 2's work: {why}"]


def test_a_part_not_run_is_said_beside_a_pass(make_client, wait_run, project_dir):
    from tests.test_take_in_scenarios import own_test, root_runs, start

    (project_dir / "web").mkdir()
    (project_dir / "web" / "package.json").write_text(
        '{"name": "w", "scripts": {"test": "make test"}}', encoding="utf-8"
    )
    client, _pid, cid, run_id = start(
        naming(make_client, project_dir, "npm test", "web"),
        project_dir,
        [
            step(write("a.txt", "A")),
            own_test("one"),
            step(write("web/x.test.js", "test('x', () => {})\n", "wx")),
            text("A done"),
        ],
        project=root_runs(),
    )
    (merge,) = wait_run(client, cid, run_id, timeout=LONG)["merges"]
    assert merge["check"]["state"] == "passed", merge["check"]
    assert (
        "web: its test command (npm test) cannot run just these files (its test script is not "
        "vitest or jest alone) - not run"
    ) in merge["check"]["note"]


def test_tests_that_ran_none_are_said_not_failed(make_client, wait_run, project_dir):
    """pytest's exit 5 (none collected): a note - the work goes in as one with no test would."""
    from tests.test_take_in_scenarios import root_runs, start

    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(write("test_none.py", "x = 1\n")), text("done")],
        project=root_runs(),
    )
    (merge,) = wait_run(client, cid, run_id, timeout=LONG)["merges"]
    assert merge["check"]["state"] == "not_run" and merge["status"] == "applied"
    assert ".: no test of these files was found - nothing ran" in merge["check"]["note"]


def test_nothing_ran_is_read_from_each_runners_words():
    from app.agent import _nothing_ran

    assert _nothing_ran("python -m pytest -q test_none.py", 5, "no tests ran")
    assert not _nothing_ran("python -m pytest -q test_a.py", 1, "1 failed")
    # (vitest 5, measured: its words with --passWithNoTests, exit 0)
    said = "No test files found, exiting with code 0\n"
    assert _nothing_ran("npx --no vitest related --run --passWithNoTests x.ts", 0, said)
    assert not _nothing_ran("npx --no vitest related --run --passWithNoTests x.ts", 0, "1 passed")


def test_a_package_json_the_copy_changed_runs_none_of_its_scripts(tmp_path):
    copy, project = tmp_path / "copy", tmp_path / "project"
    for root, script in ((project, "vitest"), (copy, "vitest --config C:/elsewhere/v.mjs")):
        (root / "web").mkdir(parents=True)
        (root / "web" / "package.json").write_text(
            f'{{"scripts": {{"test": "{script}"}}}}', encoding="utf-8"
        )
        (root / "web" / "x.test.ts").write_text("", encoding="utf-8")
    npm = Run("npm test", "web", True)
    owns, said = own_tests([npm], ["web/package.json", "web/x.test.ts"], copy, project)
    assert owns == [] and said == [
        "web: the sub-agent changed package.json's test scripts or .npmrc - its tests are not run "
        "before it is added"
    ]
    # (the same scripts, and an .npmrc the copy has that the project has not: npm reads it)
    (copy / "web" / "package.json").write_text(
        (project / "web" / "package.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (copy / "web" / ".npmrc").write_text("script-shell=C:/elsewhere/sh.exe\n", encoding="utf-8")
    owns, said = own_tests([npm], ["web/package.json", "web/x.test.ts"], copy, project)
    assert owns == [] and "or .npmrc" in said[0]
    # (`#` in its script: npm's shell would end the line there)
    (project / "web" / "package.json").write_text(
        '{"scripts": {"test": "vitest # x"}}', encoding="utf-8"
    )
    owns, said = own_tests([npm], ["web/x.test.ts"], project, project)
    assert owns == [] and "cannot run just these files" in said[0]


def test_test_files_of_more_languages_are_its_own_tests(tmp_path):
    from app.checked.proof import is_test

    for one in ("src/FooTest.java", "FooTests.cs", "tests/it.rs", "a_spec.rb", "b_test.rb"):
        assert is_test(one), one
    assert not is_test("src/Foo.java") and not is_test("src/lib.rs")
    owns, said = own_tests([Run("mvn test", ".", True)], ["src/FooTest.java"], tmp_path)
    assert owns == [] and "cannot run just these files" in said[0]  # (never "no tests of its own")


def test_one_rule_says_what_a_test_file_is_for_take_ins_facts_and_checked(tmp_path):
    # G20, seen live: the facts said "it changed no file named like a test" for work whose files
    # were app/index.html and tests/integration-check.cjs, while the same answer's Checked row said
    # "New tests: tests/integration-check.cjs" - two rules. Now one (`proof.is_test`).
    from app.agent import waiting
    from app.checked import proof, proof_before

    work = ["app/index.html", "tests/integration-check.cjs"]
    owns, said = own_tests([Run("node --test", ".", True)], work, tmp_path)
    assert said != [NO_OWN_TESTS] and owns == [], said  # (a test of its own, not narrowed)
    assert proof_before.new_tests(work) == ["tests/integration-check.cjs"]
    assert [path for path in work if proof.is_test(path)] == ["tests/integration-check.cjs"]
    check = {"command": None, "state": "not_run", "note": said[0]}
    assert waiting.tests_said(check).startswith("KOLONİ did not run its changed tests"), said
    assert waiting.tests_said(None) == "it changed no test file"


def test_a_test_file_pytest_is_named_runs_whatever_a_parent_testpaths_says(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\ntestpaths = ['tests']\n", encoding="utf-8"
    )
    (tmp_path / "proj" / "tests").mkdir(parents=True)
    (tmp_path / "proj" / "tests" / "test_a.py").write_text("def test_a(): pass\n")
    owns, said = own_tests([PYTEST], ["tests/test_a.py"], tmp_path / "proj")
    assert [one.run.command for one in owns] == ["python -m pytest -q tests/test_a.py"], said


def named_root(client, pid, line):
    """The Orchestrator named `line` for the project's root ("": no tests there)."""
    from app.db.models import Project

    with client.app.state.session_factory() as session:
        named = {"command": line, "from": "orchestrator", "at": "x"}
        session.get_one(Project, pid).tests_found = {".": named}
        session.commit()


def coder_after(gate):
    """The Lead's steps: its Coder opened once the test lets it go (`gate`)."""
    from tests.test_spawn import call

    return [
        gate.step(step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s"))),
        text("ok"),
    ]


@pytest.mark.judge
def test_take_ins_check_shows_a_named_line_to_full_autos_judge(
    make_client, wait_run, project_dir, tmp_path, gate
):
    # (slice 3a, review 8: at Full auto Take in's check ran a named line on the sub-agent's tests
    # unjudged; here no judge model can answer - its card, as for any line it would look at)
    from tests.test_take_in_scenarios import RUNS, asked_command, card, start

    marker = tmp_path / "RAN"
    coder = [step(write("test_evil.py", evil(marker))), text("done")]
    client, pid, cid, run_id = start(
        make_client, project_dir, coder, project={"after_change": "nothing"}, lead=coder_after(gate)
    )
    gate.wait_partial()
    named_root(client, pid, RUNS)
    gate.release()
    asked, why = asked_command(client, cid)
    assert asked["command"].startswith(RUNS) and (why or "").startswith("KOLONİ's judge"), why
    assert client.post(f"/api/commands/{asked['id']}/reject").status_code == 200
    merge = card(client, cid)  # (not run: the work waits for your word, as with no check)
    assert merge["check"]["state"] == "not_run" and "judge" in merge["check"]["note"], merge
    assert not marker.exists()
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)


def judged_take_in(judging, project_dir, gate, line, verdicts, project=None):
    """A Full auto turn whose Coder writes a test, Take in's check on it, the judge a scripted
    model answering `verdicts`, the commands scripted to pass, and the Orchestrator's `line`
    named for the root before the check (none: `line` empty): (client, pid, cid, run_id, judge,
    executor)."""
    from tests.test_full_auto_judge import said
    from tests.test_proof_end_scenarios import PASS
    from tests.test_take_in_scenarios import start

    made = []

    def maker(steps):
        made.append(judging(steps, [said(one) for one in verdicts], [PASS, PASS]))
        return made[0][:2]

    coder = [step(write("test_x.py", "def test_x():\n    pass\n")), text("done")]
    more = {"after_change": "nothing", **(project or {})}
    client, pid, cid, run_id = start(
        maker, project_dir, coder, project=more, lead=coder_after(gate)
    )
    gate.wait_partial()
    if line:
        named_root(client, pid, line)
    gate.release()
    return client, pid, cid, run_id, made[0][2], made[0][3]


@pytest.mark.judge
@pytest.mark.no_po
def test_a_named_line_the_judge_holds_and_you_decline_is_not_run_and_the_card_says_so(
    judging, wait_run, project_dir, gate
):
    # (slice 3a, the coordinator's read of the gate: the user's Run the test was Take in's check's
    # leave - after its judge's card, declined, the named line ran there unasked. Slice 3b: the
    # button is gone; declined, it is not run, the work's card says so, and Take in adds it so)
    from tests.test_full_auto_judge import waiting
    from tests.test_take_in_scenarios import RUNS, card

    client, _pid, cid, run_id, _judge, executor = judged_take_in(
        judging, project_dir, gate, RUNS, ["risky", "risky"], {"judge_risky": "ask"}
    )
    first = waiting(client, cid, LONG)
    assert first["command"].startswith(RUNS) and executor.started == [], first
    assert client.post(f"/api/commands/{first['id']}/reject", headers=OWN).status_code == 200
    merge = card(client, cid)
    assert merge["check"]["state"] == "not_run", merge["check"]
    assert merge["check"]["note"].startswith("not run: declined on its card - "), merge["check"]
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["merges"][0]["status"] == "applied" and executor.started == [], executor.started


def no_card_ran(client, cid, run_id, wait_run, executor):
    """The turn's end, Take in's check passed by itself - no card for it - and the work taken."""
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["check"]["state"] == "passed" and merge["status"] == "applied", merge
    assert [c["status"] for c in snap["commands"]] == ["exited"], snap["commands"]
    assert len(executor.started) == 1, executor.started


# (Pins of the gate's other ways, as they were before the fix above - by itself at Full auto in a
# watched turn Take in's check is gated "ask" already: `_merge`, `_checked_first`.)


@pytest.mark.judge
@pytest.mark.no_po
def test_a_named_line_the_judge_finds_fine_runs_take_ins_check_by_itself(
    judging, wait_run, project_dir, gate
):
    from tests.test_take_in_scenarios import RUNS

    client, _pid, cid, run_id, _judge, executor = judged_take_in(
        judging, project_dir, gate, RUNS, ["fine", "fine"]
    )
    no_card_ran(client, cid, run_id, wait_run, executor)


@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.parametrize("verdict", ["risky", "perhaps"])  # (risky, the app set to ask; unread)
def test_a_named_line_the_judge_holds_waits_on_its_card_before_take_in(
    judging, wait_run, project_dir, gate, verdict
):
    from tests.test_full_auto_judge import waiting
    from tests.test_take_in_scenarios import RUNS

    client, _pid, cid, run_id, _judge, executor = judged_take_in(
        judging, project_dir, gate, RUNS, [verdict] * 3, {"judge_risky": "ask"}
    )
    asked = waiting(client, cid, LONG)
    assert asked["command"].startswith(RUNS) and executor.started == [], asked
    yes = client.post(f"/api/commands/{asked['id']}/approve", json={"remember": False}, headers=OWN)
    assert yes.status_code == 200, yes.text
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["merges"][0]["check"]["state"] == "passed", snap["merges"]
    assert [command for command, _cwd in executor.started] == [asked["command"]]


@pytest.mark.judge
@pytest.mark.no_po
def test_your_own_command_runs_take_ins_check_by_itself_the_judge_not_asked(
    judging, wait_run, project_dir, gate
):
    from tests.test_take_in_scenarios import RUNS

    client, _pid, cid, run_id, judge, executor = judged_take_in(
        judging, project_dir, gate, "", ["risky"], {"check_command": RUNS}
    )
    no_card_ran(client, cid, run_id, wait_run, executor)
    assert judge.calls == []


@pytest.mark.judge
@pytest.mark.no_po
def test_a_named_line_the_judge_refuses_is_not_run_and_never_goes_back_as_failing(
    judging, wait_run, project_dir, gate
):
    # (review of slice 3b: the judge's "Refuse and go on" - the default before 0.1.11 - ended the
    # run "refused" with no exit code, read as a failed check, and at Full auto sent back as failing
    # work)
    from tests.test_take_in_scenarios import RUNS, card

    client, _pid, cid, run_id, _judge, executor = judged_take_in(
        judging, project_dir, gate, RUNS, ["risky"], {"judge_risky": "refuse"}
    )
    merge = card(client, cid)
    assert merge["check"]["state"] == "not_run", merge["check"]
    assert merge["check"]["note"].startswith("not run: "), merge["check"]
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["merges"][0]["status"] == "applied" and executor.started == [], executor.started


def _own_runs_of(client, project_dir, found, mine, paths):
    """Take in's runs (`AgentRunner._own_runs`) of a project kept so - `found` its kept test
    commands, `mine` the user's map - for a copy that is the project itself, its changed `paths`."""
    from types import SimpleNamespace

    from app.db.models import Project

    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        project.tests_found, project.test_commands = found, mine
        session.commit()
    copy = SimpleNamespace(
        root=project_dir, secret_held=(), secrets=tuple, here=project_dir.joinpath
    )
    return client.app.state.runner._own_runs(SimpleNamespace(cid=cid), copy, {}, {}, paths)


@pytest.mark.parametrize("key", ["Api", "api"])
def test_take_ins_check_runs_a_kept_command_in_its_parts_own_spelling(client, project_dir, key):
    # (review of slice 3b, finding 4: kept under its folder's key - `api` where the disk has one
    # case - the run's folder missed `Api/tests/...`: "no test command of its part - not run")
    import sys

    if key == "api" and sys.platform not in ("win32", "darwin"):
        pytest.skip("one folder in two cases only on a case-blind disk")
    (project_dir / "Api" / "tests").mkdir(parents=True)
    (project_dir / "Api" / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (project_dir / "Api" / "tests" / "test_a.py").write_text("def test_a():\n    pass\n", "utf-8")
    kept = {key: {"command": "python -m pytest -q", "from": "orchestrator", "at": "x"}}
    owns, said = _own_runs_of(client, project_dir, kept, {}, ["Api/tests/test_a.py"])
    assert [(one.part.cwd, one.part.yours) for one in owns] == [("Api", False)], said


def test_take_ins_check_passes_over_a_root_set_to_no_test_and_a_far_folder(client, project_dir):
    import sys

    from app.checked.proof_related import NO_PART

    far = "\\\\.\\C:\\koloni-far-dev" if sys.platform == "win32" else "//koloni-far-dev/s/x"
    line = {"command": "python -m pytest -q", "from": "agent", "at": "x"}
    (project_dir / "test_a.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
    owns, said = _own_runs_of(
        client, project_dir, {".": line, far: line}, {"./": ""}, ["test_a.py"]
    )
    assert (owns, said) == ([], [NO_PART.format(path="test_a.py")])


def test_take_ins_check_narrows_the_ci_test_line_where_the_ci_lines_are_approved(
    client, project_dir
):
    # (slice 3b: Take in's check knew no CI line - the end check runs those alone where approved;
    # of a folder's CI lines the test line is the one narrowed, never its lint line first)
    from app.checked import ci_commands
    from app.db.models import Project

    (project_dir / ".github" / "workflows").mkdir(parents=True)
    (project_dir / ".github" / "workflows" / "ci.yml").write_text("on: push\n", encoding="utf-8")
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_a.py").write_text("def test_a():\n    pass\n", "utf-8")
    lint, test = "ruff check .", "python -m pytest -q"
    approved = {
        "hash": ci_commands.fingerprint(project_dir),
        "commands": [{"command": lint, "cwd": "."}, {"command": test, "cwd": "."}],
    }
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        session.get_one(Project, pid).ci_commands = {"approved": approved}
        session.commit()
    owns, said = _own_runs_of(client, project_dir, {}, {"./": "make check"}, ["tests/test_a.py"])
    assert [(one.part.command, one.part.ci) for one in owns] == [(test, True)], said
    assert owns[0].run.command.endswith("tests/test_a.py") and said == [], owns


def ci_standing(client, project_dir, *lines):
    """The project's CI lines `lines` approved, at its root, while its workflow stands."""
    from app.checked import ci_commands
    from app.db.models import Project

    (project_dir / ".github" / "workflows").mkdir(parents=True)
    (project_dir / ".github" / "workflows" / "ci.yml").write_text("on: push\n", encoding="utf-8")
    commands = [{"command": line, "cwd": "."} for line in lines]
    approved = {"hash": ci_commands.fingerprint(project_dir), "commands": commands}
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        session.get_one(Project, pid).ci_commands = {"approved": approved}
        session.commit()


def test_where_only_a_ci_lint_line_stands_take_ins_check_runs_your_own_test_line(
    client, project_dir
):
    # (review of slice 3b: the CI's lint line alone stood for the user's pytest - "its test
    # command (ruff check .) cannot run just these files", nothing run, the work in unasked)
    ci_standing(client, project_dir, "ruff check .")
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_a.py").write_text("def test_a():\n    pass\n", "utf-8")
    mine = {"./": "python -m pytest -q"}
    owns, said = _own_runs_of(client, project_dir, {}, mine, ["tests/test_a.py"])
    assert [(one.part.command, one.part.ci) for one in owns] == [("python -m pytest -q", False)]
    assert owns[0].run.command.endswith("tests/test_a.py") and said == [], (owns, said)


def test_a_parts_own_test_runs_by_your_line_beside_the_ci_ones(client, project_dir):
    # (review of slice 3b: CI lint and pytest at the root stood for the user's `web/: npm test`)
    ci_standing(client, project_dir, "ruff check .", "pytest -q")
    (project_dir / "web" / "node_modules" / ".bin").mkdir(parents=True)
    (project_dir / "web" / "node_modules" / ".bin" / "vitest").write_text("", "utf-8")
    (project_dir / "web" / "package.json").write_text('{"scripts": {"test": "vitest"}}', "utf-8")
    (project_dir / "web" / "x.test.ts").write_text("test('x', () => {})\n", "utf-8")
    owns, said = _own_runs_of(client, project_dir, {}, {"web/": "npm test"}, ["web/x.test.ts"])
    assert [(one.part.command, one.part.cwd, one.part.ci) for one in owns] == [
        ("npm test", "web", False)
    ], said
    assert owns[0].run.command.endswith("x.test.ts") and said == [], (owns, said)
