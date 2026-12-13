import asyncio
import contextlib
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

import app.main
from app.config import Settings, load_settings
from app.db.session import upgrade_db
from app.llm.model_client import ModelUnavailable, OwnStop
from app.main import create_app
from tests.fakes import ScriptedModel
from tests.keyed import OWN, TestClient
from tests.live_lock import pytest_collection_modifyitems as pytest_collection_modifyitems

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
# The app's settings a fixture gives each new database (`app_settings_of_the_test`): SQL run on it
# once it is made - never on one that is there (an app started again keeps what the test set).
_settled: list[str] = []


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
    if _settled:
        with contextlib.closing(sqlite3.connect(db_path)) as conn:
            for sql in _settled:
                conn.execute(sql)
            conn.commit()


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


def ready_recipe(client, name: str) -> dict:
    """Recipe `name` as the list gives it; a ready one a fresh install leaves out (0209 keeps five)
    added first, as More ready recipes adds it."""
    from app.teams.recipes import READY

    if name in READY:
        added = client.post("/api/recipes/ready", json={"names": [name]}, headers=OWN)
        assert added.status_code == 200, added.text
    return next(r for r in client.get("/api/recipes").json()["recipes"] if r["name"] == name)


def named(client, root, command: str, folder: str = ".") -> str:
    """Slice 3b: `command` the test command the Orchestrator named for `folder` of the project
    at `root` (made where it is not yet) - kept as its naming keeps it (`FoundMixin._name_one`):
    never the user's own. The project's id."""
    from app.checked import test_found
    from app.db.models import Project, now

    pid = client.post("/api/projects", json={"root_path": str(root)}).json()["id"]
    entry = {"command": command, "from": "orchestrator", "at": now().isoformat()}
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        project.tests_found = {**project.tests_found, test_found.folder_key(folder): entry}
        session.commit()
    return pid


def naming(make_client, root, command: str, folder: str = "."):
    """`make_client` for a helper that makes its own client: each made with `command` named for
    the project at `root` (`named`)."""

    def make(*args, **more):
        made = make_client(*args, **more)
        named(made[0], root, command, folder)
        return made

    return make


@contextlib.contextmanager
def _settled_with(sql: str):
    _settled.append(sql)
    try:
        yield
    finally:
        _settled.remove(sql)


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


# Slice 48 has the Lead hand code to sub-agents in a new conversation. In these modules the
# Lead's own writes are incidental to what is tested, and come through helpers that cannot
# take the setting without changing what the tests read: there a new conversation starts
# with it off, as all did before.
LEAD_WRITES = {
    # through helpers of earlier acceptance sets, which are not edited
    "test_memory_scenarios",  # memory: a fact backed by what the Lead wrote
    "test_places",  # places under a project's limit, through test_board_scenarios' helpers
    "test_outside_folders_fixes",  # writes outside the project
    "test_board_scenarios",  # the board shows who holds which file
    "test_hardening_scenarios",  # a change that waited, applied through a link
    "test_observer_scenarios",  # what the observer counts as a sign
    "test_outside_folders_scenarios",  # tools in a folder of the project's list
    "test_folders_scenarios",  # a write in a folder to read in only, through slice 41's helpers
    "test_max_agents",  # places: a waiting change holds none
    # through test_chat_flow.start, whose one more PATCH would be one more event in replays
    "test_agent_writes",  # the write tools themselves
    "test_review_fixes",  # a write the disk refuses
    "test_views",  # a page written, then shown
    "test_view_scenarios",  # pages an agent writes, listed beside the chat
    "test_agent_tools",  # tool results in the history
    # what every agent is sent, compared with what it was sent before the memory was built
    "test_memory",
    # Codex's own writes as its Lead, from before a Lead that hands code on was refused them
    "test_codex_app_server_scenarios",
}


@pytest.fixture(autouse=True)
def lead_writes_before_slice_48(request):
    if request.module.__name__.rpartition(".")[2] not in LEAD_WRITES:
        yield
        return
    # (the app's, every chat's since slice 2: set in each new database the test's app makes)
    with _settled_with("UPDATE app_settings SET lead_work = 'itself'"):
        yield


# Full auto's judge (0.1.9) is on in a new project: at Full auto every command no read nor ordinary
# would ask the judge's model - in a test, a scripted one's steps, or its line that none is there. It
# stands aside (gives back what was found before it) but where a test is marked `judge`.
@pytest.fixture(autouse=True)
def judge_only_where_marked(request, monkeypatch):
    if request.node.get_closest_marker("judge") is not None:
        return
    from app.agent.risk_judge_mixin import RiskJudgeMixin

    async def not_judged(_self, _ctx, _command, _cwd, _root, found, **_more):
        return found

    monkeypatch.setattr(RiskJudgeMixin, "_risk_judged", not_judged)


# Kanıtlı bitiş (S1): after a turn that changed code the app runs the project's tests and writes a
# "checked" message under the answer - on by default, in every module's tests too. Off only where a
# module counts the messages, commands or model steps of such turns in an order the end check
# changes (END_CHECK_OFF); in NOTHING_AFTER a project starts on Nothing (its fake executor has no
# run for a test command a part's test files may have).
END_CHECK_OFF: set[str] = set()
NOTHING_AFTER = {"test_copy_part"}
# Slice 3a: with no test command known, the end check asks the Orchestrator once which command
# runs the project's tests (`FoundMixin._ask_named`) - in a test, a step of the scripted Lead more
# in every turn that changes code and has none, which no script has left. Off everywhere; on in a
# test by its own fixture (`test_found_scenarios`' `asks`). The naming itself - run_checks'
# `tests`, the answer read - is never switched off.
NAME_ON: set[str] = set()
# S3: a big or security-touching change is looked over at a turn's end by a Reviewer agent - in a
# test, a scripted agent more (and its row) in every turn that writes much. On only where tested.
REVIEW_ON = {
    "test_proof_review_scenarios",
    "test_recipe_cost_scenarios",
    "test_small_work_scenarios",
    "test_proof_until_scenarios",
    "test_look_where_scenarios",
    "test_before_gates_scenarios",
    "test_checks_passes_scenarios",
    "test_candidates_review",
}
# S7: a failing run is run again alone and on the old code, and a pass is held to the last green
# state - in a test, runs of the scripted executor more. On only where tested.
BEFORE_ON = {
    "test_checks_on_asking_before",
    "test_checks_red_inputs",
    "test_proof_before_scenarios",
    "test_before_gates_scenarios",
    "test_proof_drop_scenarios",
}
# S2: a turn's rows about its tests (new ones, one removed) - in a test, rows more in every turn
# that changes code. On only where tested.
ASK_ON = {
    "test_proof_test_ask_scenarios",
    "test_recipe_cost_scenarios",
    "test_small_work_scenarios",
    "test_checks_passes_scenarios",
}
# S5a: a turn that wrote documents, diagrams, data or slides gets KOLONİ's file checks - in a test,
# their rows in every such turn, and a step of the scripted Lead more where one fails. On only
# where tested.
KINDS_ON = {
    "test_proof_kinds_scenarios",
    "test_checks_red_inputs",
    "test_proof_pages",
    "test_proof_config",
    "test_proof_scripts",
    "test_proof_style",
}
# S5b: a turn that wrote a page or a component is looked at in KOLONİ's own browser - in a test, a
# browser started (a real one where no stand-in is named) and rows. On only where tested.
PAGES_ON = {"test_proof_pages"}


async def _none(*_args, **_more):
    return None


async def _empty(*_args, **_more):
    return []


async def _as_it_was(self, ctx, held, failed):
    self._failing_seen(ctx, held, failed)  # (S7 off: the failures and the user's words still read)
    return failed


def _no_name(monkeypatch):
    """The end's question for a test command, not asked: a scripted model has no step left for
    it (`NAME_ON`)."""
    from app.agent.found_mixin import FoundMixin

    monkeypatch.setattr(FoundMixin, "_ask_named", lambda *_args, **_more: None)


def _no_before(monkeypatch):
    from app.agent.before_mixin import BeforeMixin

    monkeypatch.setattr(BeforeMixin, "_proof_before", _as_it_was)
    monkeypatch.setattr(BeforeMixin, "_after_pass", _none)


def _no_review(monkeypatch):
    from app.agent.review_mixin import ReviewMixin

    monkeypatch.setattr(ReviewMixin, "_proof_review", _none)


def _no_ask(monkeypatch):
    from app.agent.test_ask_mixin import TestAskMixin

    monkeypatch.setattr(TestAskMixin, "_test_rows", lambda *_args, **_more: [])


def _no_kinds(monkeypatch):
    from app.agent.kinds_mixin import KindsMixin

    monkeypatch.setattr(KindsMixin, "_proof_kinds", _none)
    monkeypatch.setattr(KindsMixin, "_kinds_left", lambda *_args, **_more: [])


def _no_pages(monkeypatch):
    from app.agent.kinds_mixin import KindsMixin

    async def no_pages(*_args, **_more):
        return []

    monkeypatch.setattr(KindsMixin, "_pages", no_pages)


def _no_gate(monkeypatch):
    from app.agent.proof_mixin import ProofMixin

    monkeypatch.setattr(ProofMixin, "_proof_left", _none)
    monkeypatch.setattr(ProofMixin, "_say_checked", lambda *_args, **_more: None)


# 0.1.14: every Orchestrator takes an agent's work in itself, with take_in (`take_in_gates.ON`).
# The suite's older modules pin KOLONİ's own way in of 0.1.13, which recipe, To-do, story and ☾ Away
# turns keep until their slices: the switch is off there. On in these: the take_in modules, and the
# ways T1 leaves as they were (recipes, Away nights, To-do and story turns, Ready for you, Undo).
TAKE_IN_EVERY = (
    "test_recipe_run_scenarios",
    "test_recipe_run_choices",  # (out of test_recipe_run_scenarios, its size: T1b)
    "test_recipe_runs_under_its_lead",
    "test_recipes_scenarios",
    "test_backlog_auto",
    "test_backlog_scenarios",
    "test_story_branch",
)
TAKE_IN_ON = (
    "test_take_in_tool",
    "test_take_in_review",
    "test_take_in_branch",
    "test_take_in_branch_review",
    "test_checks_on_asking_scenarios",
    "test_checks_on_asking_before",
    "test_checks_red_inputs",
    *TAKE_IN_EVERY,
)


def _no_take_in(monkeypatch):
    from app.agent import take_in_gates

    monkeypatch.setattr(take_in_gates, "ON", False)


# 0.1.14: a project added that is in no git repository is made one, with its first commit. Off but
# in its own tests: every other test's project folder stays as it made it (and no test's git
# reads the machine's own settings for it).
FIRST_COMMIT_ON = ("test_first_commit",)


def _no_first_commit(monkeypatch):
    from app.api import projects

    monkeypatch.setattr(projects, "FIRST_ON_ADD", False)


# T1 (`k-tarif-lider`): a recipe's row is run by its team's lead, one team in the chat too. The
# suite's older tests script the Orchestrator running a one-team row: the old way stays on for them
# (`ORCHESTRATOR_RUNS_ROW`), and is off only in these modules and in a test that asks for
# `lead_runs_row`. T1b (`k-tarif-test`) moves the rest, and the switch goes.
LEAD_RUNS_ROW = ("test_recipe_runs_under_its_lead",)


def _orchestrator_runs_row(monkeypatch):
    from app.agent import chat_rows_mixin

    monkeypatch.setattr(chat_rows_mixin, "ORCHESTRATOR_RUNS_ROW", True)


@pytest.fixture
def lead_runs_row(monkeypatch):
    """A test moved to T1's way in a module the old way is still on in: its recipe's lead runs it."""
    from app.agent import chat_rows_mixin

    monkeypatch.setattr(chat_rows_mixin, "ORCHESTRATOR_RUNS_ROW", False)


@pytest.fixture
def orchestrator_runs_row(lead_runs_row, monkeypatch):
    """A test of a module moved to the lead whose subject T2 (`k-tarif-dal`) deletes - the recipe's
    end gate, Ready for you, its own copy: the old way, the Orchestrator running a one-team row,
    till then (after `lead_runs_row`, which the module asks for)."""
    from app.agent import chat_rows_mixin

    monkeypatch.setattr(chat_rows_mixin, "ORCHESTRATOR_RUNS_ROW", True)


# Each switch of the end check: the modules it is on in, and what turns it off elsewhere.
SWITCHES = (
    (LEAD_RUNS_ROW, _orchestrator_runs_row),
    (FIRST_COMMIT_ON, _no_first_commit),
    (TAKE_IN_ON, _no_take_in),
    (NAME_ON, _no_name),
    (BEFORE_ON, _no_before),
    (REVIEW_ON, _no_review),
    (ASK_ON, _no_ask),
    (KINDS_ON, _no_kinds),
    (PAGES_ON, _no_pages),
)


@pytest.fixture(autouse=True)
def no_real_server(monkeypatch):
    """A test never serves for real: `app.main.serve` unpatched fails it at once (two tests that
    patched `uvicorn.run` after `run` moved to `serve` served forever - CI's part sat at 98%)."""
    import app.main

    def refused(*_args, **_more):
        raise AssertionError("a test started a real server: patch app.main.serve")

    monkeypatch.setattr(app.main, "serve", refused)


@pytest.fixture(autouse=True)
def end_check_where_it_fits(request, monkeypatch):
    module = request.module.__name__.rpartition(".")[2]
    for on, off in SWITCHES:
        if module not in on:
            off(monkeypatch)
    if module in END_CHECK_OFF:
        _no_gate(monkeypatch)
    # 0.1.10: Pages are off unless ticked - where they are tested, on as before (their own tests
    # tick nothing: `test_checked_defaults` says what a project has).
    if module in PAGES_ON:
        from app.checked import proof

        monkeypatch.setattr(proof, "OFF_UNLESS_TICKED", ())
    if module not in NOTHING_AFTER:
        yield
        return
    # (the app's since slice 3: Nothing in each new database the test's app makes)
    with _settled_with("UPDATE app_settings SET after_change = 'nothing'"):
        yield


@pytest.fixture(autouse=True)
def no_catalogue_of_the_users(monkeypatch, tmp_path):
    """A catalog.local.json the user keeps in the checkout is not a test's."""
    from app.llm import catalog

    monkeypatch.setattr(catalog, "LOCAL", tmp_path / "no-catalog.local.json")


@pytest.fixture(autouse=True)
def google_is_never_reached(monkeypatch):
    """What `app.speech` asks of Google is answered by a stand-in that takes any key and has
    no sound; a test that needs another answer puts in its own."""
    import httpx2

    from app.toolbox import speech

    answer = httpx2.MockTransport(lambda request: httpx2.Response(200, json={"models": []}))
    monkeypatch.setattr(speech, "_transport", answer)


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
    """Read now's short Claude Code turn would start the real claude: a test that wants it
    stands it in. Not a ModelUnavailable, which a Read now would take for a failed reading."""
    import app.llm.limits

    async def refused(executable, timeout, home=None):
        raise AssertionError("a test reached app.llm.limits.claude_turn without standing it in")

    monkeypatch.setattr(app.llm.limits, "claude_turn", refused)

    # Nor the real agy or Copilot, which a look at their limits reads in the background, nor
    # Copilot asked whether it is signed in (a provider's check): not known, as unstarted.
    async def unread(*args):
        raise ModelUnavailable("a test reached agy's or Copilot's quota without standing it in")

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
