import asyncio
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest
from sqlalchemy import select

import app.main
from app.config import Settings, load_settings
from app.db.models import Role
from app.db.session import upgrade_db
from app.llm.model_client import ModelUnavailable, OwnStop
from app.main import create_app
from app.teams.roles import seed_builtin_roles
from tests.fakes import ScriptedModel
from tests.keyed import OWN, TestClient
from tests.live_lock import pytest_collection_modifyitems as pytest_collection_modifyitems

# The 31 roles 0.2.3 came with.
OF_023 = Path(__file__).parent / "data" / "ready_roles_023.json"

TERMINAL = {"completed", "failed", "cancelled", "interrupted"}


def over(snap) -> bool:
    """Every turn of the chat's snapshot is over - T2: no Ready for you card waits at a recipe's
    end, the turn ends."""
    return all(run["status"] in TERMINAL for run in snap["runs"])


# How much longer the shared waits below last on a CI runner (GitHub sets CI): a ceiling for
# something that does happen, never what a test asserts. Run 42408875343 on windows-latest took
# 60 s for one fresh migration (2 s here) and its 5 s waits ran out with every sub-agent done;
# a slow Linux runner took 63 s for a 60 s wait. A passing test waits no longer for it.
WAIT_SCALE = (10.0 if sys.platform == "win32" else 4.0) if os.environ.get("CI") else 1.0


def scaled(seconds: float) -> float:
    """A wait of `seconds` here, on this runner: at most 3 minutes unless it was already longer,
    so a real failure still fails as itself, not as a part cancelled at its time limit."""
    return min(seconds * WAIT_SCALE, max(seconds, 180.0))


# Every app a test makes would migrate a new database from nothing (about a second, 57
# migrations); one migrated once per run is copied instead. A database that is already
# there (a test of an older one) is still upgraded for real.
_migrated: list[Path] = []


def _upgrade_or_copy(db_path: Path) -> None:
    if db_path.exists():
        upgrade_db(db_path)
        return
    if not _migrated:
        once = Path(tempfile.mkdtemp(prefix="koloni-migrated-")) / "koloni.db"
        upgrade_db(once)
        _migrated.append(once)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(_migrated[0], db_path)


def pytest_unconfigure() -> None:
    """(Each process of a run left its folder in the temp folder: 45 thousand on one machine.)"""
    for once in _migrated:
        shutil.rmtree(once.parent, ignore_errors=True)


def set_settings(client, pid: str | None = None, **values) -> None:
    """Settings as the page saves them (slice 2): the app's to `PATCH /api/settings`, the rest to
    project `pid`'s PATCH - from the app's own page, each answered 200."""
    from app.shapes.schemas_settings import NOT_OWN

    app = {name: value for name, value in values.items() if name in NOT_OWN["project"]}
    rest = {name: value for name, value in values.items() if name not in app}
    if app:
        done = client.patch("/api/settings", json=app, headers=OWN)
        assert done.status_code == 200, done.text
    if rest:
        assert pid is not None, f"no project for {rest}"
        done = client.patch(f"/api/projects/{pid}", json=rest, headers=OWN)
        assert done.status_code == 200, done.text


app.main.upgrade_db = _upgrade_or_copy
# (for a test that makes its own database: the run's migrated one, copied)
migrated_copy = _upgrade_or_copy


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def no_name_lookup_for_a_test_server(monkeypatch):
    """A test's own HTTPServer asks DNS for 127.0.0.1's name when it binds (`getfqdn`): on a
    macOS runner some 35 s each. Its name is never used, so it is not asked."""
    monkeypatch.setattr("http.server.socket.getfqdn", lambda name="": name or "localhost")


@pytest.fixture(autouse=True)
def codex_settings_of_the_test(request, tmp_path, monkeypatch):
    """Codex's own settings are read from a folder of the test's, never this machine's -
    and so are the skills in the user's home (`~/.agents/skills`): home is the test's.

    Not in a live test: there the real Codex runs, and it needs its real home (with this
    in place it would not start at all - every live Codex test failed so, 7 Oct 2026)."""
    if request.node.get_closest_marker("live"):
        return
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)  # (Claude Code's home: `own_names`)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))


@pytest.fixture(autouse=True)
def no_secret_variable_of_this_machine(request, monkeypatch):
    """This machine's secret variables (a CLI's own session token, say) are not a test's: a
    command's result names those held back from it (slice 103). A test that needs one sets
    it. Not in a live test: the real CLIs sign in by theirs."""
    from app.shell.commands import held_back

    if request.node.get_closest_marker("live"):
        return
    for name in held_back(os.environ):
        monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def not_elevated(monkeypatch):
    """KOLONİ is not taken to run as administrator (root) in a test: CI's Linux may run as root,
    which refuses Full access (`app.levels.elevated`). A test of that sets it."""
    from app import levels

    monkeypatch.setattr(levels, "elevated", lambda: False)


@pytest.fixture(autouse=True)
def user_data_of_the_test(tmp_path, monkeypatch):
    """Where working copies go when the runtime root is inside a repository: a folder of
    the test's, never this machine's per-user data folder."""
    from app.workspace import copies

    monkeypatch.setattr(copies, "_user_data", lambda: tmp_path / "user-data")


@pytest.fixture(autouse=True)
def no_search_is_waited_for(monkeypatch):
    """A built-in search that was told to wait in one test is not left alone in the next:
    that wait is kept for the whole process (`app.web`)."""
    from app.toolbox import web

    monkeypatch.setattr(web, "_ddg_waits_until", 0.0)


@pytest.fixture(autouse=True)
def no_file_manager_or_program_is_started(monkeypatch):
    """Show in folder and Open (`app.workspace.opening`) never really start Explorer or a
    program in a test: a test that wants them stands them in."""
    from app.workspace import opening

    def refused(*args, **kwargs):
        raise AssertionError("a test reached app.workspace.opening without standing it in")

    monkeypatch.setattr(opening, "popen", refused)
    monkeypatch.setattr(opening, "startfile", refused)


@pytest.fixture(autouse=True)
def no_computer_is_kept_awake(monkeypatch):
    """No test asks the system to stay awake, nor starts what does (`app.awake`): it refuses."""
    from app import awake

    def refused(*args, **kwargs):
        raise OSError("not in a test")

    monkeypatch.setattr(awake, "_tell_windows", lambda state: 0)
    monkeypatch.setattr(awake, "_start", refused)


@pytest.fixture(autouse=True)
def no_computer(monkeypatch):
    """No test uses the computer it runs on: the computer_* tools are not there, on Windows as on
    Linux. A test of them stands a helper in (`tests.computer_fake.computer`)."""
    from app.computer import base

    monkeypatch.setattr(base, "SYSTEMS", ())
    monkeypatch.delenv(base.FAKE, raising=False)


# Full auto's judge (0.1.9) is on in a new project: at Full auto every command no read nor ordinary
# would ask the judge's model - in a test, a scripted one's steps, or its line that none is there. It
# stands aside (0.2.1: nothing decided, the command runs - KOLONİ's code limits still hold, they
# come before it: `_limited`) but where a test is marked `judge`.
@pytest.fixture(autouse=True)
def judge_only_where_marked(request, monkeypatch):
    if request.node.get_closest_marker("judge") is not None:
        return
    from app.agent.risk_judge_mixin import RiskJudgeMixin

    async def not_judged(_self, _ctx, _command, _cwd, _root, _context=(), **_more):
        return None

    # (kept for `turn_helpers.judge_says`, which puts the real gate back before a stand-in model)
    monkeypatch.setattr(
        RiskJudgeMixin, "real_risk_judged", RiskJudgeMixin._risk_judged, raising=False
    )
    monkeypatch.setattr(RiskJudgeMixin, "_risk_judged", not_judged)


# 0.2.0: a project added that is in no git repository is made one, with its first commit. Off but
# in its own tests: every other test's project folder stays as it made it (and no test's git
# reads the machine's own settings for it).
FIRST_COMMIT_ON = ("test_first_commit",)


def _no_first_commit(monkeypatch):
    from app.api import projects

    monkeypatch.setattr(projects, "FIRST_ON_ADD", False)


# Each switch: the modules it is on in, and what turns it off elsewhere.
SWITCHES = ((FIRST_COMMIT_ON, _no_first_commit),)


@pytest.fixture(autouse=True)
def no_real_server(monkeypatch):
    """A test never serves for real: `app.main.serve` unpatched fails it at once (two tests that
    patched `uvicorn.run` after `run` moved to `serve` served forever - CI's part sat at 98%)."""
    import app.main

    def refused(*_args, **_more):
        raise AssertionError("a test started a real server: patch app.main.serve")

    monkeypatch.setattr(app.main, "serve", refused)


@pytest.fixture(autouse=True)
def switches_where_they_fit(request, monkeypatch):
    module = request.module.__name__.rpartition(".")[2]
    for on, off in SWITCHES:
        if module not in on:
            off(monkeypatch)


@pytest.fixture(autouse=True)
def no_catalogue_of_the_users(monkeypatch, tmp_path):
    """A catalog.local.json the user keeps in the checkout is not a test's."""
    from app.llm import catalog

    monkeypatch.setattr(catalog, "LOCAL", tmp_path / "no-catalog.local.json")


@pytest.fixture(autouse=True)
def models_dev_is_never_reached(monkeypatch):
    """A catalogue downloaded in a test - an app started without KOLONI_CATALOGUE_REFRESH=0
    keeps it fresh - is refused here, never fetched; a test that needs an answer puts in its
    own."""
    import httpx2

    from app.llm import models_dev

    def refused(request):
        raise httpx2.ConnectError("a test reached models.dev without standing it in")

    monkeypatch.setattr(models_dev, "_transport", httpx2.MockTransport(refused))


@pytest.fixture(autouse=True)
def registries_and_osv_are_never_reached(monkeypatch):
    """npm, PyPI and osv.dev (slice 92) are refused here, never asked, and osv.dev's answers
    are not kept from one test to the next; a test that needs an answer puts in its own."""
    from app.extensions import package_look

    def refused(url, limit, body=None):
        raise AssertionError(f"a test reached {url} without standing it in")

    monkeypatch.setattr(package_look, "fetch", refused)
    monkeypatch.setattr(package_look, "_checked", {})


@pytest.fixture(autouse=True)
def claude_is_never_run_to_read_its_limits(monkeypatch):
    """Claude Code asked for its limits, or Read now's short turn, would start the real claude: a
    test that wants either stands it in. Not a ModelUnavailable, which a Read now would take for a failed reading."""
    import app.llm.limits

    async def refused(executable, timeout, home=None):
        raise AssertionError("a test reached app.llm.limits.claude_turn without standing it in")

    monkeypatch.setattr(app.llm.limits, "claude_turn", refused)

    # Nor the real Codex, Claude Code, agy or Copilot, which a look at their limits reads in the background, nor
    # Copilot asked whether it is signed in (a provider's check): not known, as unstarted.
    async def unread(*args, **more):
        raise ModelUnavailable("a test reached a CLI's own word on its plan without standing it in")

    monkeypatch.setattr(app.llm.limits, "app_server", unread)
    monkeypatch.setattr(app.llm.limits, "claude_usage", unread)
    monkeypatch.setattr(app.llm.limits, "agy_quota", unread)
    monkeypatch.setattr(app.llm.limits, "copilot_quota", unread)
    monkeypatch.setattr(app.llm.limits, "copilot_signed_in", unread)


@pytest.fixture(autouse=True)
def no_real_cli_searches_or_reads_a_page(monkeypatch):
    """A web search goes to a CLI first (0.2.0) and a page is read through one: a test's Claude
    Code, Codex or Copilot provider would start the real CLI. One that wants it gives it a launcher
    (`fake_cli.py`); without one it is a CLI that could not be started."""
    from app.llm import model_cli

    def command(self):
        if not self._launcher:
            raise OwnStop("a test reached a real CLI's web search or page read")
        return super(model_cli._Searches, self)._command()

    # (`_Reads` is one of them.)
    monkeypatch.setattr(model_cli._Searches, "_command", command, raising=False)


@pytest.fixture(autouse=True)
def no_cli_is_found_off_path(monkeypatch):
    """Nor in this machine's registry or the user's home: a test of that gives the places."""
    from app.executors import host

    monkeypatch.setattr(host, "_later_folders", lambda: iter(()))


@pytest.fixture
def settings_env(tmp_path: Path) -> dict[str, str]:
    return {
        "KOLONI_RUNTIME_ROOT": str(tmp_path / "runtime"),
        "KOLONI_MCP_HOME": str(tmp_path / "mcp-home"),  # never the user's own (97)
        "KOLONI_MODEL_BASE_URL": "http://127.0.0.1:9/v1",
        "KOLONI_DETECT_CLI": "0",  # what is installed on this machine is not the test's business
        "KOLONI_CATALOGUE_REFRESH": "0",  # no download at the start
        # Never this machine's llama-server or graphics card (slice 64): a test gives its own.
        "KOLONI_LOCAL_SERVER": str(tmp_path / "no-llama-server.exe"),
        "KOLONI_NVIDIA_SMI": str(tmp_path / "no-nvidia-smi"),
    }


@pytest.fixture
def settings(settings_env) -> Settings:
    return load_settings(settings_env)


@pytest.fixture
def project_dir(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    root.mkdir()
    (root / "hello.py").write_bytes(b"print('hi')\n")
    return root


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def kept_roles(monkeypatch):
    """The roles KOLONİ came with before 0.2.4 beside its seven, as roles of the user's own - as one
    they had changed is after migration 0262 - for a test that needs a kind those have none of (a
    Planner that reads and opens agents, a Translator that writes and runs nothing)."""

    def seed(session):
        seed_builtin_roles(session)
        there = {one.casefold() for one in session.scalars(select(Role.name))}
        for name, came in json.loads(OF_023.read_text("utf-8")).items():
            if name.casefold() not in there:
                tools = [one for one in came.pop("tools") if one != "create_role"]
                session.add(Role(name=name, tools=tools, **came))
        session.commit()

    monkeypatch.setattr("app.main.seed_builtin_roles", seed)


@pytest.fixture
def client(app):
    with TestClient(app, base_url="http://127.0.0.1:8790") as c:
        yield c


@pytest.fixture
def make_client(settings_env):
    """Build an app around a ScriptedModel; returns (client, model)."""
    opened: list[TestClient] = []

    def make(steps, tools_supported: bool = True, executor=None):
        model = ScriptedModel(steps, tools_supported=tools_supported)
        app = create_app(
            load_settings(settings_env),
            model=model,
            executors=executor.factory if executor else None,
        )
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        return client, model

    yield make
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def wait_run():
    # A ceiling, not a pace: it waits for a state, so 20 s costs time only to a test already
    # failing - and a CLI started as a process of its own (1-2 s alone) went past 5 s under load.
    def wait(client, conversation_id: str, run_id: str, timeout: float = 20.0) -> dict:
        timeout = scaled(timeout)
        deadline = time.monotonic() + timeout
        while True:
            snap = client.get(f"/api/conversations/{conversation_id}").json()
            run = next(r for r in snap["runs"] if r["id"] == run_id)
            if run["status"] in TERMINAL:
                return snap
            if time.monotonic() > deadline:
                raise AssertionError(f"run still {run['status']} after {timeout}s")
            time.sleep(0.02)

    return wait


class Gate:
    """Holds a scripted model step open until the test releases it."""

    def __init__(self):
        self._released = threading.Event()
        self._partial_seen = threading.Event()

    def step(self, result, partial: str | None = None):
        async def held(on_delta):
            if partial is not None:
                await on_delta(partial)
            self._partial_seen.set()
            while not self._released.is_set():
                await asyncio.sleep(0.01)
            await on_delta(result.content)  # a real client only returns text it streamed
            return result

        return held

    def wait_partial(self) -> None:
        assert self._partial_seen.wait(scaled(5)), "the model step never started"

    def release(self) -> None:
        self._released.set()

    @property
    def released(self) -> bool:
        return self._released.is_set()


@pytest.fixture
def gate():
    g = Gate()
    yield g
    g.release()


@pytest.fixture
def this_python_first(monkeypatch):
    """`python` through the shell is the one running these tests (as
    `test_way_evidence._this_python_first`): at Full auto a test line or a measure runs
    unasked, and the first `python` on PATH may be another (a CI runner's own, the Store's alias)."""
    here = str(Path(sys.executable).parent)
    monkeypatch.setenv("PATH", os.pathsep.join([here, os.environ.get("PATH", "")]))


def asks_user(id: str = "q1", question: str = "Go on?"):
    """A scripted step: the model's question to the user (`ask_user`). Its turn waits on it
    (`waiting_approval`) until `answer_question` - a hold that is no permission card."""
    import json

    from app.llm.model_client import StepResult, ToolCallRequest

    return StepResult(
        "", [ToolCallRequest(id, "ask_user", json.dumps({"question": question}))], 1, 1
    )


def answer_question(client, cid: str, answer: str = "yes") -> dict:
    """The one question chat `cid` waits on, answered from the app's own page: the question."""
    (question,) = [
        q
        for q in client.get(f"/api/conversations/{cid}").json()["questions"]
        if q["status"] == "pending"
    ]
    said = client.post(
        f"/api/questions/{question['id']}/answer", json={"answer": answer}, headers=OWN
    )
    assert said.status_code == 200, said.text
    return question
