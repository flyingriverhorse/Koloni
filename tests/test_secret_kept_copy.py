"""k-sir-fix-it: a kept copy keeps what it held when it is kept again (`_keep_copy`: the value of
an earlier turn is gone from memory). The real runner's methods on a real copy; made-up values, no
model."""

from app.agent.ctx import Ctx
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
