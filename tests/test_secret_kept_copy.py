"""k-sir-fix-it: a kept copy keeps what it held when it is kept again (`_keep_copy`: the value of an earlier turn is gone from memory); and
Take in's check neither runs nor names a test file it refuses for a secret (`_own_runs`). The real
runner's methods on a real copy; made-up values, no model."""

from types import SimpleNamespace

from app.agent import merge
from app.agent.ctx import Ctx
from app.db.models import Project
from app.shell.commands import spellings_of
from app.workspace import copies

EARLIER = "made-up-earlier-value-4411"
NEW = "made-up-fix-it-value-7788"
OLD_FILE = f"old-{EARLIER}.txt"


def kept(project, runtime, held=()):
    """A copy worked in and kept as `_keep_copy` keeps one: its links gone, `held` on record."""
    made = copies.make(project, runtime, copies.free(runtime, "probe"))
    (made.root / "plain.txt").write_text("two\n", encoding="utf-8")
    for path in held:
        (made.root / path).write_text("x\n", encoding="utf-8")
    made.secret_held = tuple(held)
    copies.unlink(runtime, made.name)
    made.save()
    return made


def forget(runner, ctx):
    for one in (runner._copies, runner._ctxs):
        one.pop(ctx.agent_id, None)
    for one in (runner._secrets_given,):
        one.pop(ctx.run_id, None)


def test_a_copy_kept_again_with_values_of_its_turn_keeps_what_it_held_before(client, project_dir):
    # (a job's going-on turn binds `secrets` - `_as_away_branch` -, and a canary alone makes them
    # not empty: the earlier turn's held paths were written over by this turn's finds)
    runner = client.app.state.runner
    runtime = runner.settings.runtime_root
    made = kept(project_dir, runtime, held=(OLD_FILE,))
    loaded = copies.load(project_dir, runtime, made.name)
    loaded.secrets = lambda: spellings_of([NEW])
    (loaded.root / "cfg.py").write_text(f"KEY = '{NEW}'\n", encoding="utf-8")
    ctx = Ctx("r-kept-again", "c", str(project_dir), "lead-kept-again", "Lead", (), 0)
    runner._copies[ctx.agent_id], runner._ctxs[ctx.agent_id] = loaded, ctx
    try:
        runner._keep_copy(ctx.agent_id, "the turn ended")
    finally:
        forget(runner, ctx)
    again = copies.load(project_dir, runtime, made.name)
    assert {OLD_FILE, "cfg.py"} <= set(again.secret_held), again.secret_held
    shown = "".join(one.path + diff for one, diff in merge.kept_work(again, "lead"))
    assert EARLIER not in shown and "plain.txt" in shown, shown


def test_take_ins_check_neither_runs_nor_names_a_test_file_it_refuses(client, project_dir):
    runner = client.app.state.runner
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "__init__.py").write_text("", encoding="utf-8")
    made = copies.make(
        project_dir,
        runner.settings.runtime_root,
        copies.free(runner.settings.runtime_root, "probe"),
    )
    made.secrets = lambda: spellings_of([NEW])
    made.secret_held = (f"tests/test_{EARLIER}.py",)
    names = [f"tests/test_{EARLIER}.py", f"tests/test_{NEW}.py", "tests/test_plain.py"]
    for name in names:
        (made.root / name).write_text("def test_a():\n    assert True\n", encoding="utf-8")
    try:
        for mine in ({"./": "python -m pytest -q"}, {}):  # (narrowed, and none to run: named)
            with client.app.state.session_factory() as session:
                session.get_one(Project, pid).test_commands = mine
                session.commit()
            owns, said = runner._own_runs(SimpleNamespace(cid=cid), made, {}, {}, names)
            told = " ".join([*(one.run.command for one in owns), *said])
            assert EARLIER not in told and NEW not in told, told
            assert "test_plain.py" in told, told
    finally:
        copies.remove(runner.settings.runtime_root, made.name)
