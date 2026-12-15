"""A command's look at the project's standing files after it (`_own_command_looked`) lets stand what
others wrote meanwhile on record (`_written_since`) - read on the event loop before the look's thread
reads the disk. A write another agent's work lands between the two is in neither: what keeps it
from being taken back as the command's is KOLONİ's own record of the write (`steering_wrote`).

`test_places`' random run met a Keep / Take back card of a command that wrote nothing on Linux CI
(15 Dec 2026); this window - the look's thread held until the write has landed - was the first
suspect, and does not reach it."""

import threading
import time

from app.agent import observe_mixin
from tests.test_places import ByTask, Endless, limited, say, told  # noqa: F401  (a fixture)
from tests.test_spawn import call, step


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
    looking, go = threading.Event(), threading.Event()
    real = observe_mixin._put_back

    def held(root, before, *more):
        if "AGENTS.md" not in before:  # (only the command's look: AGENTS.md is not there yet)
            looking.set()
            go.wait(30)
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
    assert looking.wait(30), "the command's look never started"
    # A Coder writes AGENTS.md (the Orchestrator hands code on); it lands on the user's yes.
    second = say(client, writing, "[[spawn 1 write AGENTS.md]]")
    written = _landed(client, writing, project_dir / "AGENTS.md")
    go.set()
    wait_run(client, writing, second)
    asked = _asked_or_over(client, commanding)
    assert asked == [], (asked, (project_dir / "AGENTS.md").read_text(), written)
    wait_run(client, commanding, first)
    assert (project_dir / "AGENTS.md").read_text() == written


def _landed(client, cid, path):
    """`path` once on disk, every card on the way said yes to: what it holds."""
    for _ in range(600):
        if path.exists():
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
