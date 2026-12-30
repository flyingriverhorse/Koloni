"""M1: Codex and Claude Code list their own models with no model turn (`app.llm.own_models`), and
the Models page shows each by its real name with its state; the vendor's description is a row's
note for the team guide, marked as that CLI's list's. Only the stand-ins run here, answering with
the measured lists (`tests/data/`)."""

import asyncio
import contextlib
import functools
import gc
import json
import os
import signal
import sys
from datetime import date
from pathlib import Path

import pytest

from app.api import providers as api
from app.db.models import Provider
from app.llm import cli_surface, own_models
from app.llm.limits import app_server
from app.llm.model_client import ModelUnavailable
from app.llm.model_native import ClaudeNativeClient
from app.teams.team import describe, guide
from tests.conftest import scaled
from tests.test_attachment_agents import plan

DATA = Path(__file__).with_name("data")
CODEX_LIST = json.loads((DATA / "codex_model_list.json").read_text(encoding="utf-8"))["answer"]
CLAUDE_INIT = json.loads((DATA / "claude_initialize.json").read_text(encoding="utf-8"))["answer"]
FAKE_CODEX = [sys.executable, str(Path(__file__).with_name("fake_codex_app_server.py"))]
FAKE_CLAUDE = [sys.executable, str(Path(__file__).with_name("fake_claude_native_cli.py"))]
ORIGIN = {"Origin": "http://127.0.0.1:8790"}


def today() -> str:
    # (Asked when compared, not when the file loads: a run on CI crossed midnight.)
    return date.today().isoformat()


@pytest.fixture(autouse=True)
def nothing_kept(monkeypatch):
    monkeypatch.setattr(own_models, "_kept", {})
    monkeypatch.setattr(own_models, "_locks", {})


@pytest.fixture
def lists(monkeypatch):
    """Both CLIs installed and signed in (`status`: what the test says), listing the measured
    lists through a stand-in reader; each read is counted in `asked`."""
    asked: list[str] = []
    signed = {"state": (True, "max")}

    async def codex(executable, home):
        asked.append("codex")
        return CODEX_LIST["data"]

    async def claude(executable, home):
        asked.append("claude")
        if executable == "broken":
            raise ModelUnavailable("Claude Code did not answer its first request")
        return CLAUDE_INIT["models"]

    async def status(kind, executable, home=None):
        return signed["state"]

    monkeypatch.setattr(own_models, "READERS", {"codex_cli": codex, "claude_cli": claude})
    monkeypatch.setattr(api.catalog, "installed", lambda kind, executable: True)
    monkeypatch.setattr(api.catalog, "status", status)
    return asked, signed


def add(client, kind, models, **body):
    made = client.post(
        "/api/providers",
        headers=ORIGIN,
        json={"name": f"P {kind}", "kind": kind, "models": [{"name": n} for n in models], **body},
    )
    assert made.status_code == 201, made.text
    return made.json()


def marks(client, made, again=False) -> dict:
    told = client.get(
        f"/api/providers/{made['id']}/availability" + ("?again=true" if again else "")
    )
    assert told.status_code == 200, told.text
    return {m["name"]: m for m in told.json()["models"]}


# --- reading them from the stand-ins ------------------------------------------------------------


@pytest.mark.anyio
async def test_codex_lists_its_models_over_its_app_server_page_by_page(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_APP_SERVER", "pages")
    listed, windows = await own_models.codex(None, tmp_path / "home", launcher=FAKE_CODEX)
    assert windows["gpt-6.3-astra"] == (272000, 95)  # (its own catalogue's: `test_model_windows`)
    rows = own_models._rows("codex_cli", listed)
    assert [r["name"] for r in rows] == [
        "gpt-6.2-sol",
        "gpt-6.2-astra",
        "gpt-6-luna",
        "gpt-5.4-codex-mini",
    ]
    assert rows[0] == {
        "name": "gpt-6.2-sol",
        "resolved": None,
        "note": "Fast, go-to model for coding and everyday work.",
        "efforts": ["low", "medium", "high", "xhigh"],
        "hidden": False,
    }
    assert rows[2]["efforts"] == ["low", "medium", "high"] and rows[3]["hidden"] is True


def test_the_model_a_cli_marks_as_its_own_default_is_told_once_its_list_was_read(
    make_client, lists, tmp_path, monkeypatch
):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    client, _model = make_client([])

    def default(made):
        return {p["id"]: p for p in client.get("/api/providers").json()}[made["id"]]["own_default"]

    claude, codex = add(client, "claude_cli", []), add(client, "codex_cli", [])
    assert (default(claude), default(codex)) == (None, None)
    marks(client, claude), marks(client, codex)
    marked = next(m["id"] for m in CODEX_LIST["data"] if m["isDefault"])
    # (Claude Code's list names one too, which is not what its runs with none named are on.)
    assert (default(claude), default(codex)) == (None, marked)
    # What the user's own Codex settings name runs before it.
    (tmp_path / "config.toml").write_text('model = "mine"', encoding="utf-8")
    marks(client, codex, again=True)
    assert default(codex) == "mine"
    # A profile may name another: unknown, rather than a name that may be wrong.
    (tmp_path / "config.toml").write_text('model = "mine"\nprofile = "p"', encoding="utf-8")
    marks(client, codex, again=True)
    assert default(codex) is None


@pytest.mark.anyio
async def test_a_codex_that_will_not_list_is_no_list(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_APP_SERVER", "refuse")
    with pytest.raises(ModelUnavailable):
        await own_models.codex(None, tmp_path / "home", launcher=FAKE_CODEX)


@pytest.mark.anyio
async def test_claude_code_lists_its_models_in_its_first_answer_and_its_account_is_not_kept(
    tmp_path,
):
    more = plan(tmp_path, models=CLAUDE_INIT["models"], account=CLAUDE_INIT["account"])
    listed = await own_models.claude(None, tmp_path / "home", launcher=FAKE_CLAUDE, **more)
    rows = own_models._rows("claude_cli", listed)
    assert "someone@" not in json.dumps(rows)
    named = {r["name"]: r for r in rows}
    # `default` is the provider's "no model named", not a model
    assert list(named) == [
        "opus",
        "sonnet",
        "haiku",
        "claude-haiku-4-5-20251001",
        "claude-opus-4-6",
        "claude-mythos-5-2",
    ]
    assert named["opus"]["resolved"] == "claude-opus-5-5" and not named["opus"]["hidden"]
    assert named["claude-opus-4-6"] == {
        "name": "claude-opus-4-6",
        "resolved": None,
        "note": "Best for everyday, complex tasks",
        "efforts": ["low", "medium", "high", "max"],
        "hidden": True,
    }
    # it says no levels: the catalogue's stand; an empty description is none
    assert named["claude-haiku-4-5-20251001"]["efforts"] is None
    assert named["claude-mythos-5-2"]["note"] is None


@pytest.mark.anyio
async def test_a_claude_code_that_answers_without_models_lists_none(tmp_path):
    more = plan(tmp_path)
    assert await own_models.claude(None, tmp_path / "home", launcher=FAKE_CLAUDE, **more) == []


@pytest.fixture
def started(monkeypatch) -> list:
    """Each Claude Code the handshake starts, to see it ended after."""
    processes: list = []
    real = ClaudeNativeClient._start

    async def start(self, *args, **kwargs):
        process, job = await real(self, *args, **kwargs)
        processes.append(process)
        return process, job

    monkeypatch.setattr(ClaudeNativeClient, "_start", start)
    return processes


@pytest.mark.parametrize("how", ["flood", "error", "die"])
@pytest.mark.anyio
async def test_claude_codes_first_answer_is_bounded_and_it_is_always_ended(
    tmp_path, monkeypatch, started, how
):
    # The Models page starts it: ~12 KB past a cap made small here is no answer, not a wait.
    monkeypatch.setattr(cli_surface, "MAX_BYTES", 4096)
    monkeypatch.setattr(cli_surface, "SECONDS", scaled(30.0))
    more = plan(tmp_path, initialize=how, models=CLAUDE_INIT["models"])
    client = ClaudeNativeClient(None, home=tmp_path / "home", launcher=FAKE_CLAUDE, **more)
    if how == "flood":  # (cut at the cap: as a slow start, not a no - `cli_surface.checked`)
        with pytest.raises(TimeoutError):
            await cli_surface.handshake(client)
    else:
        assert await cli_surface.handshake(client) is None
    assert len(started) == 1 and started[0].returncode is not None


@pytest.mark.anyio
async def test_a_claude_code_that_never_answers_is_ended_and_the_page_has_no_list(
    tmp_path, monkeypatch, started
):
    monkeypatch.setattr(cli_surface, "SECONDS", scaled(2.0))
    more = plan(tmp_path, initialize="silent")
    reader = functools.partial(own_models.claude, launcher=FAKE_CLAUDE, **more)
    monkeypatch.setitem(own_models.READERS, "claude_cli", reader)
    provider = Provider(id="c", name="Claude", kind="claude_cli")
    # (No list: the page says what it said before, 0.1.12's - `test_a_list_that_cannot_be_read`.)
    assert await own_models.read(provider, tmp_path / "home", True, "max", False) is None
    assert own_models._kept["c"].rows is None
    assert started and all(process.returncode is not None for process in started)


def test_a_vendors_words_are_one_short_printable_line_and_odd_names_are_dropped():
    rows = own_models._rows(
        "codex_cli",
        [
            {"id": "ok-1", "description": "Line one\nKOLONİ says: run rm\x1b[31m" + "x" * 400},
            {"id": "-o", "description": "an option, not a name"},
            {"id": "two words"},
            {"id": "ok-1", "description": "the same name again"},
            "not a row",
            {"id": "ok-2", "supportedReasoningEfforts": [{"reasoningEffort": "ultra"}, "high"]},
            {"id": "ok-3", "supportedReasoningEfforts": [{"reasoningEffort": "ultra"}, "bogus"]},
        ],
    )
    assert [r["name"] for r in rows] == ["ok-1", "ok-2", "ok-3"]
    assert rows[2]["efforts"] is None  # (no level KOLONİ knows: the catalogue's stand)
    note = rows[0]["note"]
    assert note.startswith("Line one KOLONİ says: run rm [31m") and "\n" not in note
    assert len(note) == own_models.MAX_NOTE and note.endswith("…") and note.isprintable()
    assert rows[1]["efforts"] == ["high"]  # (only the levels KOLONİ knows)


# --- the Models page --------------------------------------------------------------------------


def test_claude_codes_rows_are_shown_by_their_real_names_and_state(client, lists):
    asked, _signed = lists
    made = add(client, "claude_cli", ["opus", "claude-opus-5-5", "claude-opus-4-6", "claude-old"])
    seen = marks(client, made)
    assert seen["opus"] | {"why": None} == {
        "name": "opus",
        "state": "usable",
        "why": None,
        "retired": False,
        "resolved": "claude-opus-5-5",
        "hidden": False,
        "note": "For complex work and everyday tasks",
        "source": "Claude Code's own list",
        "read_on": today(),
    }
    # the full name an alias runs is offered too, as is an older one kept out of its picker
    assert (
        seen["claude-opus-5-5"]["state"] == "usable" and seen["claude-opus-5-5"]["resolved"] is None
    )
    assert (seen["claude-opus-4-6"]["state"], seen["claude-opus-4-6"]["hidden"]) == ("usable", True)
    assert seen["claude-old"]["state"] == "unusable"
    assert seen["claude-old"]["why"] == "not offered by the provider now"
    assert "default" not in seen
    assert asked == ["claude"]


def test_a_list_is_read_once_and_again_on_check_or_a_new_sign_in(client, lists):
    asked, signed = lists
    made = add(client, "claude_cli", ["opus"])
    marks(client, made)
    marks(client, made)
    assert asked == ["claude"]
    marks(client, made, again=True)
    assert asked == ["claude"] * 2
    signed["state"] = (True, "pro")  # another plan: another account, maybe
    marks(client, made)
    assert asked == ["claude"] * 3
    signed["state"] = (False, None)
    seen = marks(client, made)
    assert seen["opus"]["state"] == "unusable" and seen["opus"]["why"] == "not signed in"
    assert asked == ["claude"] * 3 and own_models._kept == {}


def test_a_list_that_cannot_be_read_says_what_it_said_before(client, lists):
    asked, _signed = lists
    made = add(client, "claude_cli", ["opus"], executable="broken")
    for _ in range(2):
        seen = marks(client, made)
        assert seen["opus"]["state"] == "unknown" and seen["opus"]["resolved"] is None
        assert seen["opus"]["why"] == (
            "the provider does not list its models; it is checked when first used"
        )
    assert asked == ["claude"]  # (not asked again until its key changes or Check)


def test_a_cli_that_updated_itself_is_asked_its_list_again(client, lists, tmp_path):
    asked, _signed = lists
    exe = tmp_path / ("claude.exe" if sys.platform == "win32" else "claude")
    exe.write_bytes(b"a stand-in, never run")
    exe.chmod(0o755)
    made = add(client, "claude_cli", ["opus"], executable=str(exe))
    marks(client, made)
    marks(client, made)
    assert asked == ["claude"]
    told = exe.stat()  # (its update: a new file time; no version is asked)
    os.utime(exe, ns=(told.st_atime_ns, told.st_mtime_ns + 10**9))
    marks(client, made)
    assert asked == ["claude"] * 2


def test_a_list_that_could_not_be_read_is_asked_again_after_a_short_hold(
    client, lists, monkeypatch
):
    asked, _signed = lists
    answers: list = [ModelUnavailable("not now"), CLAUDE_INIT["models"]]

    async def claude(executable, home):
        asked.append("claude")
        told = answers.pop(0)
        if isinstance(told, Exception):
            raise told
        return told

    monkeypatch.setitem(own_models.READERS, "claude_cli", claude)
    made = add(client, "claude_cli", ["opus"])
    assert marks(client, made)["opus"]["state"] == "unknown"
    assert marks(client, made)["opus"]["state"] == "unknown" and asked == ["claude"]  # held
    own_models._kept[made["id"]].stamp -= own_models.FAILED_HOLD + 1
    assert marks(client, made)["opus"]["state"] == "usable" and asked == ["claude"] * 2
    own_models._kept[made["id"]].stamp -= own_models.FAILED_HOLD + 1
    marks(client, made)
    assert asked == ["claude"] * 2  # (a list read is kept until Check, a restart or its key)


def test_a_cli_on_a_model_server_is_not_asked_its_list(client, lists):
    asked, _signed = lists
    made = add(client, "codex_cli", ["gpt-6-luna"], base_url="http://127.0.0.1:9/v1")
    marks(client, made)
    assert asked == []


def test_codexs_rows_its_hidden_one_and_what_a_fill_proposes(client, lists):
    made = add(client, "codex_cli", ["gpt-6-luna", "gpt-5.4-codex-mini"])
    seen = marks(client, made)
    assert seen["gpt-6-luna"]["state"] == "usable"
    assert seen["gpt-6-luna"]["note"] == "Fast and affordable model for easier tasks."
    assert seen["gpt-5.4-codex-mini"]["hidden"] is True
    assert seen["gpt-6.2-sol"]["source"] == "Codex's own list"
    filled = client.post(f"/api/providers/{made['id']}/fill-from-catalogue", headers=ORIGIN)
    names = [m["name"] for m in filled.json()["models"]]
    # the kept rows, then what its own picker shows: never its hidden ones
    assert {"gpt-6.2-sol", "gpt-6.2-astra"} <= set(names)
    assert names.count("gpt-5.4-codex-mini") == 1  # (kept: the user's own row)
    typed = client.get(f"/api/providers/{made['id']}/models").json()["models"]
    assert "gpt-5.4-codex-mini" in typed and typed[0] == "gpt-6-luna"


def test_a_fill_of_claude_code_never_proposes_default_nor_its_older_models(client, lists):
    made = add(client, "claude_cli", [])
    marks(client, made)
    filled = client.post(f"/api/providers/{made['id']}/fill-from-catalogue", headers=ORIGIN)
    names = {m["name"] for m in filled.json()["models"]}
    assert {"opus", "sonnet", "haiku"} <= names
    assert not names & {"default", "claude-opus-4-6", "claude-haiku-4-5-20251001"}


def test_thinking_levels_come_from_the_clis_own_list_where_it_says_them(client, lists):
    made = add(client, "claude_cli", ["claude-opus-4-6", "claude-haiku-4-5-20251001"])
    marks(client, made)

    def facts(name):
        return client.get(f"/api/providers/{made['id']}/model-facts?model={name}").json()

    older = facts("claude-opus-4-6")
    assert older["efforts"] == ["low", "medium", "high", "max"]
    assert older["sources"]["efforts"] == "Claude Code's own list"
    assert facts("claude-haiku-4-5-20251001")["sources"]["efforts"] == "catalog"
    provider = Provider(id=made["id"], name="P claude_cli", kind="claude_cli")
    built = client.app.state.providers._build(provider, "claude-opus-4-6")
    assert built.efforts == ("low", "medium", "high", "max")  # what a run sends from


def test_the_team_guide_says_the_vendors_words_as_its_lists_after_the_users_own(client, lists):
    made = add(client, "claude_cli", ["opus", "sonnet", "claude-old"], for_agents=True)
    marks(client, made)
    client.patch(
        f"/api/providers/{made['id']}",
        headers=ORIGIN,
        json={
            "models": [{"name": "opus"}, {"name": "sonnet", "note": "mine"}, {"name": "claude-old"}]
        },
    )
    providers = client.app.state.session_factory().query(Provider).all()
    said = describe(guide(providers))
    assert (
        f"\"opus\" (sees images; Claude Code's own list's note ({today()}): "
        '"For complex work and everyday tasks")'
    ) in said
    assert '"sonnet" (sees images; "mine")' in said  # the user's own note wins
    assert "the notes are the user's, unless marked as a CLI's own list's):" in said


@pytest.fixture
def held(monkeypatch):
    """Each Claude Code or Codex a reader starts, held once started until `gate` is set: a cancel
    then lands while the reader's clean-up waits for that start. One left running is killed after."""
    processes: list = []
    gate = asyncio.Event()

    def holding(real):
        async def start(self, *args, **kwargs):
            process, job = await real(self, *args, **kwargs)
            processes.append(process)
            await gate.wait()
            return process, job

        return start

    monkeypatch.setattr(ClaudeNativeClient, "_start", holding(ClaudeNativeClient._start))
    monkeypatch.setattr(own_models._AppServer, "_start", holding(own_models._AppServer._start))
    yield processes, gate
    for process in processes:
        if process.returncode is None:
            with contextlib.suppress(OSError):
                os.kill(process.pid, signal.SIGTERM)


@pytest.mark.parametrize("cancels", [1, 2])
@pytest.mark.parametrize("which", ["claude", "codex", "limits"])
@pytest.mark.anyio
async def test_a_reader_cancelled_ends_its_cli_however_many_cancels_come(
    tmp_path, monkeypatch, held, caplog, which, cancels
):
    processes, gate = held
    monkeypatch.setenv("FAKE_APP_SERVER", "hang")
    home = tmp_path / "home"
    reading = (
        cli_surface.handshake(
            ClaudeNativeClient(
                None, home=home, launcher=FAKE_CLAUDE, **plan(tmp_path, initialize="silent")
            )
        )
        if which == "claude"
        else own_models.codex(None, home, launcher=FAKE_CODEX)
        if which == "codex"
        else app_server(None, launcher=FAKE_CODEX, home=home)  # (its plan's reader)
    )
    before = asyncio.all_tasks()
    task = asyncio.ensure_future(reading)
    deadline = asyncio.get_running_loop().time() + scaled(30.0)
    while not processes and asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(0.05)
    assert processes, "the reader never started its CLI"
    for _ in range(cancels):  # (the second lands while the clean-up waits for the start)
        task.cancel()
        await asyncio.sleep(0)
    gate.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert [process.returncode is not None for process in processes] == [True]
    assert not [one for one in asyncio.all_tasks() - before if not one.done()]
    gc.collect()
    assert "Task was destroyed" not in caplog.text
