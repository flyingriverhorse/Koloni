"""A command's look at the project's standing files after it (`_own_command_looked`) lets stand what
others wrote meanwhile on record (`_written_since`) - read on the event loop before the look's thread
reads the disk. A write another agent's work lands between the two is in neither: what keeps it
from being taken back as the command's is KOLONİ's own record of the write (`steering_wrote`).

`test_places`' random run met a Keep / Take back card of a command that wrote nothing on Linux CI
(15 Dec 2026). The first suspect here - the look's thread held until the write has landed - does
not reach it; the second does: the look meeting the file while KOLONİ writes it, emptied."""

import contextlib
import subprocess
import threading
import time
from pathlib import Path

import pytest

import app.git
from app.agent import merge as agent_merge
from app.agent import observe_mixin
from app.workspace import steering_wrote
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_places import ByTask, Endless, limited, say, told  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_steering_wrote import HAND_OFF
from tests.test_take_in_scenarios import needs_git
from tests.test_take_in_tool import take
from tests.test_yeni_duzen import ORIGIN, SPAWN


class Commands(ByTask):
    """ByTask, and [[cmd]]: one command (it prints a line; no process is started)."""

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        said = [str(m.get("content") or "") for m in messages if m["role"] == "user"]
        last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
        if "[[cmd]]" in said[-1] and not any(
            m["role"] == "assistant" for m in messages[last_user:]
        ):
            self.steps += 1
            return step(call("run_command", {"command": "pytest -q"}, "k1"))
        return await super().stream_step(model_id, messages, tools, on_delta, on_thinking)


def test_a_write_landing_while_a_commands_look_reads_the_disk_is_not_taken_back_as_its(
    told,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    looking, go, let_go = threading.Event(), threading.Event(), []
    real = observe_mixin._put_back

    def held(root, before, *more):
        if "AGENTS.md" not in before:  # (only the command's look: AGENTS.md is not there yet)
            looking.set()
            let_go.append(go.wait(HAND_OFF))
        return real(root, before, *more)

    monkeypatch.setattr(observe_mixin, "_put_back", held)
    client, model = told(None, Endless())
    model.__class__ = Commands
    pid = limited(client, project_dir, 3)
    chats = [
        client.post(f"/api/projects/{pid}/conversations").json()["id"],
        client.post(f"/api/projects/{pid}/conversations").json()["id"],
    ]
    for cid in chats:  # (Full auto: the command runs unasked; AGENTS.md's write still asks)
        assert (
            client.patch(
                f"/api/conversations/{cid}", json={"permission_mode": "full_auto"}
            ).status_code
            == 200
        )
    commanding, writing = chats
    first = say(client, commanding, "[[cmd]]")
    assert looking.wait(HAND_OFF), "the command's look never started"
    # A Coder writes AGENTS.md (the Orchestrator hands code on); it lands on the user's yes.
    second = say(client, writing, "[[spawn 1 write AGENTS.md]]")
    written = _landed(client, writing, project_dir / "AGENTS.md")
    go.set()
    wait_run(client, writing, second)
    asked = _asked_or_over(client, commanding)
    assert let_go == [True], ("the look read before the write had landed", let_go)
    assert asked == [], (asked, _now(project_dir / "AGENTS.md"), written)
    wait_run(client, commanding, first)
    assert _now(project_dir / "AGENTS.md") == written


def test_a_look_that_meets_koloni_writing_the_file_emptied_takes_nothing_back(
    told,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    """KOLONİ empties a file, then writes it (`write_bytes`). The command's look ran in another
    thread just then and met AGENTS.md empty: it was taken back as the command's - put back and a
    Keep / Take back card (`test_places`' random run on Linux CI, 15 Dec 2026). Forced here: the
    look is on its way first (its thread waits for the file emptied), then KOLONİ's write of the
    Coder's AGENTS.md - its `write_file`, said yes to, written into the project by `write_bytes`
    (`_write_decided`) - waits, emptied, until the look has come - which waits for it. (KOLONİ writes
    it on the event loop: begun before the look's thread, it would hold the look from ever coming.)"""
    agents = project_dir / "AGENTS.md"
    agents.write_text("old\n")
    key = steering_wrote.key_of(agents)
    look_here, emptied, waiting, onward = (threading.Event() for _ in range(4))
    reads, came, wrote = [], [], []
    writing, put_back = steering_wrote.writing, observe_mixin._put_back
    read = agent_merge.standing_files

    class Watched(threading.Condition):  # (the look's arrival in `settled`'s wait)
        def wait(self, timeout=None):
            waiting.set()
            onward.set()
            return super().wait(timeout)

    @contextlib.contextmanager
    def held_write(at, data):
        with writing(at, data):
            if at == key and not emptied.is_set():
                agents.write_bytes(b"")  # (as `write_bytes` empties it, before it writes)
                emptied.set()
                onward.wait(HAND_OFF)  # (the look has come and waits - or, without `settled`, read)
                came.append(waiting.is_set())
            yield

    def held_look(root, before, *more):
        if not look_here.is_set():
            look_here.set()
            wrote.append(emptied.wait(HAND_OFF))
        return put_back(root, before, *more)

    def looked_at(root):  # (what of KOLONİ's was under way as the look read)
        with steering_wrote._FLIGHT:
            reads.append(sorted(steering_wrote._UNDER_WAY))
        onward.set()
        return read(root)

    monkeypatch.setattr(steering_wrote, "_FLIGHT", Watched())
    monkeypatch.setattr(agent_merge, "standing_files", looked_at)
    monkeypatch.setattr(steering_wrote, "writing", held_write)
    monkeypatch.setattr(observe_mixin, "_put_back", held_look)
    client, model = told(None, Endless())
    model.__class__ = Commands
    commanding, writing_chat = _two_chats(client, project_dir)
    first = say(client, commanding, "[[cmd]]")
    assert look_here.wait(HAND_OFF), "the command's look never started"
    second = say(client, writing_chat, "[[spawn 1 write AGENTS.md]]")
    written = _landed(client, writing_chat, agents, "old\n")
    assert wrote == [True], ("KOLONİ never emptied AGENTS.md to write it", wrote)
    assert came == [True], ("the look never came to wait for KOLONİ's write", came, reads)
    wait_run(client, writing_chat, second)
    asked = _asked_or_over(client, commanding)
    assert reads and not reads[-1], ("the look read while KOLONİ's write was under way", reads)
    assert asked == [], (asked, _now(agents), written)
    wait_run(client, commanding, first)
    assert _now(agents) == written


@needs_git
@pytest.mark.parametrize("crlf", [False, True])
def test_a_look_while_git_merges_an_agents_branch_into_the_project_takes_nothing_back(
    make_client,
    wait_run,
    repo,  # noqa: F811
    monkeypatch,
    crlf,
):
    """take_in's merge of a branch is written by git (`git.merge_branch`, in a thread), not by
    `write_bytes`: the command's look of another chat, run while git has written AGENTS.md into the
    project and before KOLONİ puts the merge on record, met it changed with no writer of KOLONİ's
    on record. Forced: git's merge waits, done, until the look has looked. On record as the commit
    holds it, as git checks it out - `crlf`: with `core.autocrlf` on, what the folder holds too."""
    if crlf:
        git_config = ["git", "-C", str(repo), "config", "core.autocrlf", "true"]
        subprocess.run(git_config, check=True, capture_output=True)
    client, commanding, first, written = _merged_while_looking(
        make_client, wait_run, repo, monkeypatch, None
    )
    asked = _asked_or_over(client, commanding)
    assert asked == [], (asked, _now(repo / "AGENTS.md"), written)
    wait_run(client, commanding, first)
    assert _now(repo / "AGENTS.md") == written


@needs_git
@pytest.mark.parametrize(
    "when", ["after the merge", "before its commit", "its own git add before the read"]
)
def test_a_command_that_writes_over_a_merge_just_made_is_taken_back(
    make_client,
    wait_run,
    repo,  # noqa: F811
    monkeypatch,
    when,
):
    """Review B1: what a command writes over AGENTS.md right after git merged it is the command's -
    the merge's record is git's own bytes as the squash left them in the index, not what the folder
    holds: a card. `before its commit`: written between the squash and KOLONİ's commit, which takes
    the folder's bytes (the commit holding them is older than this branch) - never on record."""
    if when == "before its commit":
        fed = app.git._fed

        def held_fed(*args, **kwargs):
            # (KOLONİ's commit of the squash, in the project - not a Coder's on its branch)
            if "commit" in args and Path(args[0]).resolve() == repo.resolve():
                (repo / "AGENTS.md").write_bytes(b"INJECTED\n")
            return fed(*args, **kwargs)

        monkeypatch.setattr(app.git, "_fed", held_fed)
    if when == "its own git add before the read":  # (`add` is on an agent's own git list)
        vouched = app.git._vouched

        def added_first(*args, **kwargs):
            (repo / "AGENTS.md").write_bytes(b"INJECTED\n")
            in_repo = ["git", "-C", str(repo), "add", "AGENTS.md"]
            subprocess.run(in_repo, check=True, capture_output=True)
            return vouched(*args, **kwargs)

        monkeypatch.setattr(app.git, "_vouched", added_first)
    client, commanding, first, _written = _merged_while_looking(
        make_client,
        wait_run,
        repo,
        monkeypatch,
        b"INJECTED\n" if when == "after the merge" else None,
    )
    asked = _asked_or_over(client, commanding)
    assert [options for _said, options in asked] == [["Keep", "Take back"]], asked
    assert _now(repo / "AGENTS.md") != "INJECTED\n"
    (card,) = [q["id"] for q in client.get(f"/api/conversations/{commanding}").json()["questions"]]
    client.post(f"/api/questions/{card}/answer", json={"answer": "Take back"})
    wait_run(client, commanding, first)
    # What stays is what the look put back: the command's snapshot from before the merge (no
    # AGENTS.md) - the merge's own file is in its commit, not in the folder (`_take_back`'s `was`).
    assert _now(repo / "AGENTS.md") is None


def _merged_while_looking(make_client, wait_run, repo, monkeypatch, over: bytes | None):
    """A command of one chat looks while another chat's Coder's AGENTS.md is merged by git
    (`over`: what a command writes over it right after git): (client, its chat, its run, what the
    merge wrote)."""
    merged, looked, looking = threading.Event(), threading.Event(), threading.Event()
    merge, put_back = app.git.merge_branch, observe_mixin._put_back
    came: dict[str, bool] = {}  # (each side's wait for the other, asserted here, not in its thread)

    def held_merge(*args, **kwargs):
        done = merge(*args, **kwargs)
        if over is not None:
            (repo / "AGENTS.md").write_bytes(over)
        merged.set()
        came["the command's look"] = looked.wait(HAND_OFF)
        return done

    def held_look(root, before, *more):
        if not looked.is_set():
            looking.set()
            came["git's merge of the branch"] = merged.wait(HAND_OFF)
            try:
                return put_back(root, before, *more)
            finally:
                looked.set()
        return put_back(root, before, *more)

    monkeypatch.setattr(app.git, "merge_branch", held_merge)
    monkeypatch.setattr(observe_mixin, "_put_back", held_look)
    asked_for = "write AGENTS.md for the agents"  # (it goes in on the user's own words)
    lead = [cmd("pytest -q", "k"), SPAWN, take(said=asked_for), text("in"), text("done")]
    coder = [step(write("AGENTS.md", "steer the agents\n", "w")), text("A done")]
    client, _model = make_client({"Lead": lead, "Coder": coder}, executor=Endless())
    client.headers["Origin"] = ORIGIN
    commanding, writing = _two_chats(client, repo)
    first = say(client, commanding, "go")
    assert looking.wait(HAND_OFF), "the command's look never started"
    second = say(client, writing, asked_for)
    wait_run(client, writing, second)
    never = [
        side for side in ("git's merge of the branch", "the command's look") if not came.get(side)
    ]
    assert not never, ("never came", never)
    written = subprocess.run(
        ["git", "-C", str(repo), "show", "HEAD:AGENTS.md"], capture_output=True, check=True
    ).stdout.decode()
    return client, commanding, first, written


def _now(path):
    """What the file holds now; None: it is gone (taken back where it was new)."""
    return path.read_text() if path.exists() else None


def _two_chats(client, project_dir):
    """Two chats of the project, at Full auto: (one, two)."""
    pid = limited(client, project_dir, 3)
    chats = [client.post(f"/api/projects/{pid}/conversations").json()["id"] for _ in range(2)]
    for cid in chats:
        level = {"permission_mode": "full_auto"}
        assert client.patch(f"/api/conversations/{cid}", json=level).status_code == 200
    return chats


def _landed(client, cid, path, old=None):
    """`path` once on disk holding other than `old` - and not emptied, as a write under way leaves
    it - every card on the way said yes to: what it holds."""
    for _ in range(600):
        if path.exists() and path.read_text() not in (old, ""):
            return path.read_text()
        snap = client.get(f"/api/conversations/{cid}").json()
        for kind, rows, waits in (
            ("file-changes", snap["file_changes"], "proposed"),
            ("merges", snap["merges"], "pending"),
            ("agents", snap["agents"], "proposed"),
        ):
            for one in [one for one in rows if one["status"] == waits]:
                client.post(f"/api/{kind}/{one['id']}/approve")
        time.sleep(0.05)
    raise AssertionError(
        "never landed", client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    )


def _asked_or_over(client, cid):
    """The chat's questions once one is asked or its answer is over (its look ends either way)."""
    for _ in range(600):
        snap = client.get(f"/api/conversations/{cid}").json()
        asked = [(q["question"], q["options"]) for q in snap["questions"]]
        if asked or snap["runs"][0]["status"] not in ("running", "waiting_approval"):
            return asked
        time.sleep(0.05)
    raise AssertionError("its answer never ended", snap["runs"])
