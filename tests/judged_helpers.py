"""What the tests of a command judged at Full auto share (0.2.1: no command card): an app whose judge
is a model K1 measured (`measured`), a judge put on an app made elsewhere (`judge_on`), a command's
record of the judge as kept (`looked`), every provider's window read as used (`windows_full`), and
a folder link made and taken away (`link`, `unlink`). Kept here, out of the judge's own test files,
so a file that only uses them does not hang on those files' imports."""

import os
import sys
from datetime import UTC, datetime, timedelta

import pytest

from app.config import load_settings
from app.db.models import Command
from app.main import create_app
from tests.fakes import ScriptedExecutor, ScriptedModel
from tests.keyed import OWN, TestClient

BRANCH = "feature/login"  # (`test_push_judge.pushed`'s)
FORCE = f"git push --force-with-lease origin {BRANCH}"
NAMES = {"claude_cli": "Claude", "codex_cli": "Codex"}


def judge_on(client, steps, kind="claude_cli", model="haiku"):
    """A judge for an app made by any fixture: a provider of `kind` whose fast `model` is the Fast
    tier's first, its client a scripted model saying `steps` - so KOLONİ's own path to the judge
    (`_risk_judging`, `_risk_asked`, the record) runs. The scripted judge."""
    judged = ScriptedModel(steps, model_id=model)
    made = client.post(
        "/api/providers",
        headers=OWN,
        json={
            "name": NAMES[kind],
            "kind": kind,
            "for_agents": True,
            "default_model": model,
            "models": [{"name": model, "tier": "fast"}],
        },
    )
    assert made.status_code == 201, made.text
    client.app.state.providers.named[NAMES[kind]] = judged
    return judged


@pytest.fixture
def measured(settings_env):
    """`judging`, its judge a model K1 measured (Claude Code's haiku; or `kind` / `model`), the
    Fast tier's first - a scripted model stands in for it."""
    opened = []

    def make(lead_steps, judge_steps, scripts, kind="claude_cli", model="haiku"):
        lead = ScriptedModel(lead_steps)
        executor = ScriptedExecutor(scripts)
        app = create_app(load_settings(settings_env), model=lead, executors=executor.factory)
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        return client, lead, judge_on(client, judge_steps, kind, model), executor

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def looked(client, command_id):
    """A command's record of the judge as kept (its "looked": no field the page reads)."""
    with client.app.state.session_factory() as session:
        return session.get_one(Command, command_id).judged


def windows_full(client, full=None, credits=None):
    """Every provider's window as KOLONİ read it all used (`limits.last`, its reset an hour off) -
    while `full["on"]`, where given - its account's `credits` as Codex says them, where given. A
    reading: never a reason not to ask the judge (0.1.13)."""
    limits = client.app.state.runner.providers.limits
    last, later = limits.last, datetime.now(UTC) + timedelta(hours=1)
    window = {"name": None, "minutes": 300, "used_percent": 100, "resets_at": later, "stale": False}

    def read(provider):
        if full is None or full["on"]:
            return {"read_at": datetime.now(UTC), "windows": [window], "credits": credits}
        return last(provider)

    limits.last = read


def link(at, target):
    """A link the user made: a junction on Windows (no rights needed), a symlink elsewhere."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(at))
    else:
        os.symlink(target, at, target_is_directory=True)


def unlink(at):
    """The link alone taken away - never what it leads to."""
    os.rmdir(at) if sys.platform == "win32" else os.unlink(at)
