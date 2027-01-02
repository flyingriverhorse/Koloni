"""What an agent's model writes right now (`app/llm/writing_now.py`): the file's name and its lines
so far, out of the pieces a CLI streams, and nothing else of them."""

import json

import pytest

from app.llm import raw
from app.llm.model_native import ClaudeNativeClient, CodexNativeClient
from app.llm.writing_now import WritingNow
from tests.test_attachment_agents import FAKE_CLAUDE, FAKE_CODEX, plan, record
from tests.test_backlog_auto import until
from tests.test_cli_live import lived
from tests.test_session_agent import session_app, start  # noqa: F401  (a fixture)

PAGE = '<p class="a">\n  C:\\new\\night "path": "no.txt"\n</p>\n'


def event(kind: str, parent: str | None = None, **more) -> dict:
    return {
        "type": "stream_event",
        "event": {"type": kind, "index": 0, **more},
        "parent_tool_use_id": parent,
    }


def begins(name: str | None = None, kind: str = "tool_use", parent: str | None = None) -> dict:
    block = {"type": kind, **({"id": "t", "name": name, "input": {}} if name else {})}
    return event("content_block_start", parent, content_block=block)


def piece(text: str, parent: str | None = None) -> dict:
    return event(
        "content_block_delta", parent, delta={"type": "input_json_delta", "partial_json": text}
    )


def called(name: str, arguments: dict, size: int = 3) -> list[dict]:
    """A call as its pieces come, its content cut anywhere."""
    text = json.dumps(arguments)
    return [begins(name), *(piece(text[i : i + size]) for i in range(0, len(text), size))]


@pytest.fixture
def told():
    """What is told of a list of events, every count of it."""

    async def tell(events: list[dict]) -> list[dict | None]:
        said = []

        async def keep(kind, item):
            assert kind == item["type"] == "live"
            said.append(item["now"])

        reads = WritingNow(keep)
        for one in events:
            assert await reads.claude(json.dumps(one).encode() + b"\n")
        return said

    return tell


@pytest.mark.anyio
@pytest.mark.parametrize("size", [1, 2, 3, 7, 1000])
async def test_a_file_being_written_is_told_by_its_name_and_lines_and_never_its_content(told, size):
    arguments = {"file_path": "C:\\work\\pages\\nobet.html", "content": PAGE}
    said = await told([*called("Write", arguments, size), event("content_block_stop")])
    assert said[0] == {"tool": "claude__Write", "origin": "cli", "arguments": "{}"}
    assert said[-1] is None
    assert json.loads(said[-2]["arguments"]) == {"file_path": "nobet.html"}
    assert said[-2]["lines"] == PAGE.count("\n")  # (not the `\n` of C:\new)
    words = json.dumps(said)
    assert "night" not in words and "no.txt" not in words and "pages" not in words


@pytest.mark.anyio
async def test_a_command_is_told_by_its_description_and_kolonis_own_tool_as_it_is(told):
    line = {"command": "curl https://a.example", "description": "Fetch the\nlist"}
    said = await told(called("Bash", line))
    assert json.loads(said[-1]["arguments"])["description"].split() == ["Fetch", "the", "list"]
    assert "curl" not in json.dumps(said)
    said = await told(called("mcp__koloni__write_file", {"path": "a/b.md", "content": "x\ny\n"}))
    assert said[-1] == {
        "tool": "write_file",
        "origin": "koloni",
        "arguments": '{"path": "b.md"}',
        "lines": 2,
    }
    # (A description of any other tool's may be what it writes.)
    said = await told(called("mcp__notes__add", {"description": "all of a letter"}))
    assert said == [{"tool": "claude__mcp__notes__add", "origin": "cli", "arguments": "{}"}]
    # (Of an edit the old lines would be counted too.)
    said = await told(called("Edit", {"file_path": "b.md", "old_string": "x\ny\n"}))
    assert "lines" not in said[-1]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "command, name",
    [
        ("cat > page.html <<'EOF'\na\nb\nEOF", "page.html"),
        ('mkdir -p "web" && cat > "C:\\w\\page.html" <<EOF\na\nb\nEOF', "page.html"),
        ("cd web && cat <<'EOF' > sub/page.html\na\nb\nEOF", "page.html"),
        ("cat > $OUT <<'EOF'\na\nb\nEOF", None),
        ("echo a\necho b\necho c > page.html", None),
        ("grep x a && python - <<'EOF'\nopen('page.html')\nEOF", None),
    ],
)
@pytest.mark.parametrize("tool", ["Bash", "mcp__koloni__run_command"])
async def test_a_command_that_writes_a_file_is_told_by_it_where_its_beginning_says_so(
    told, tool, command, name
):
    said = await told(called(tool, {"command": command}))
    assert json.loads(said[-1]["arguments"]) == ({"path": name} if name else {})
    # (A file's lines are those after the one that names it.)
    assert said[-1]["lines"] == command.count("\n") - bool(name)


@pytest.mark.anyio
async def test_what_was_half_written_goes_as_its_cli_asks_the_model_again():
    said = []

    async def keep(_kind, item):
        said.append(item["now"])

    reads = WritingNow(keep)
    for one in called("Write", {"file_path": "a.md", "content": "x\n"}):
        await reads.claude(json.dumps(one).encode())
    again = {"type": "system", "subtype": "api_retry", "attempt": 1}
    assert not await reads.claude(json.dumps(again).encode())  # (a line of its stream still)
    assert said[-1] is None and said[-2]
    await reads.codex("item/agentMessage/delta", {"delta": "Hel"})
    await reads.codex("error", {"willRetry": True})
    assert said[-2:] == [{"does": "says"}, None]


@pytest.mark.anyio
async def test_it_thinks_says_and_an_agent_of_its_own_is_not_it(told):
    assert await told(
        [
            begins(kind="thinking"),
            event("content_block_stop"),
            begins(kind="text"),
            event("content_block_delta", delta={"type": "text_delta", "text": "Hello"}),
            begins("Write", parent="toolu_1"),
            piece('{"file_path": "its.md"', parent="toolu_1"),
            event("message_stop"),
        ]
    ) == [{"does": "thinks"}, None, {"does": "says"}, None]
    # Anything odd in it is no reason to stop a run.
    odd = [event("content_block_delta"), {"type": "stream_event"}, {**begins(), "event": [1]}]
    assert await told(odd) == []


@pytest.mark.anyio
async def test_any_other_line_is_left_to_who_reads_it():
    reads = WritingNow(None)  # ty: ignore[invalid-argument-type]
    for line in (b'{"type": "assistant", "text": "\\"stream_event\\""}', b'"stream_event" {', b""):
        assert not await reads.claude(line)


@pytest.mark.anyio
async def test_codex_says_that_it_thinks_writes_its_words_and_which_file_its_patch_has_come_to():
    said = []

    async def keep(_kind, item):
        said.append(item["now"])

    reads = WritingNow(keep)
    one = {"path": "C:\\w\\a.py", "kind": {"type": "update"}, "diff": "secret words"}
    two = {"path": "/w/b.py", "kind": {"type": "add"}, "diff": "secret words"}
    await reads.codex("item/started", {"item": {"type": "reasoning"}})
    await reads.codex("item/completed", {"item": {"type": "reasoning"}})
    await reads.codex("item/agentMessage/delta", {"delta": "Hel"})
    await reads.codex("item/agentMessage/delta", {"delta": "lo"})
    await reads.codex("item/started", {"item": {"type": "fileChange", "changes": [one]}})
    await reads.codex("item/fileChange/patchUpdated", {"changes": [one, two]})
    await reads.codex("item/fileChange/patchUpdated", {"changes": None})
    await reads.codex("item/completed", {"item": {"type": "fileChange"}})
    assert said == [
        {"does": "thinks"},
        None,
        {"does": "says"},
        {"tool": "edit_file", "origin": "koloni", "arguments": '{"path": "a.py"}'},
        {"tool": "write_file", "origin": "koloni", "arguments": '{"path": "b.py"}'},
        None,
    ]


@pytest.mark.anyio
async def test_a_native_run_asks_for_the_pieces_tells_them_and_keeps_none_of_them(
    tmp_path, monkeypatch
):
    kept = []
    monkeypatch.setattr("app.llm.model_native.feed", lambda *line: kept.append(line))
    script = [{"emit": one} for one in called("Write", {"file_path": "a.md", "content": PAGE}, 20)]
    client = ClaudeNativeClient(launcher=FAKE_CLAUDE, **plan(tmp_path, [*script, {"say": "done"}]))
    items = [one["now"] for one in await lived(client, tmp_path) if "now" in one]
    assert {"file_path": "a.md"} in [json.loads(one["arguments"]) for one in items if one]
    assert "--include-partial-messages" in record(tmp_path)["argv"]
    assert kept and "stream_event" not in str(kept)


@pytest.mark.anyio
async def test_a_codex_run_tells_it_thinks(tmp_path):
    client = CodexNativeClient(launcher=FAKE_CODEX, **plan(tmp_path, [{"say": "done"}]))
    said = [one["now"] for one in await lived(client, tmp_path) if "now" in one]
    assert said == [{"does": "thinks"}, None]


def test_a_page_hears_it_while_it_is_written_and_no_record_has_it(
    session_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    go = tmp_path / "go"
    written = called("mcp__koloni__write_file", {"path": "x/nobet.html", "content": PAGE}, 20)
    client, provider, _ = session_app(
        [*({"emit": one} for one in written), {"wait_for": str(go)}, {"say": "done"}]
    )
    sent, emit = [], client.app.state.bus.emit_transient

    def watch(conversation_id, kind, payload):
        if kind == "agent.live":
            sent.append(payload)
        return emit(conversation_id, kind, payload)

    client.app.state.bus.emit_transient = watch
    cid, run_id = start(client, project_dir, provider)
    # (A slow machine tells it in several: the tool first, its file in a later one.)
    named = {"tool": "write_file", "arguments": '{"path": "nobet.html"}'}.items()
    until(lambda: any(named <= (one.get("now") or {}).items() for one in [*sent]))
    go.touch()
    snap = wait_run(client, cid, run_id)
    assert not sent[-1].get("now")
    (agent,) = snap["agents"]
    assert "stream_event" not in str(raw.read(agent["id"])) and not snap["tool_calls"]
